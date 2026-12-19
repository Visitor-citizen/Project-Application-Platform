import base64
import binascii
import re
from datetime import timedelta
from typing import Literal
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, or_, select

from .common import DB, Member, audit, check, notify, one, put, rows
from .models import Alert, Answer, Config, Conversation, File, Message, Policy, QuestionSession, now
from .workflows import open_conversation
from ..core import User

router = APIRouter()


def participant(db, u, id):
    return one(
        db,
        Conversation,
        Conversation.id == id,
        or_(Conversation.researcherId == u.id, Conversation.consultantId == u.id),
    )


@router.get("/chat")
def conversations(db: DB, user: Member):
    threads = rows(
        db,
        Conversation,
        or_(Conversation.researcherId == user.id, Conversation.consultantId == user.id),
    )
    return [
        {
            "id": t.id,
            "title": db.get(User, t.consultantId if user.role == "RESEARCHER" else t.researcherId).name,
            "lastMessageAt": t.lastMessageAt,
        }
        for t in threads
    ]


@router.get("/chat/{id}")
def chat(id: int, db: DB, user: Member):
    participant(db, user, id)
    return list(reversed(rows(db, Message, Message.conversationId == id)))


@router.post("/chat/{id}/read")
def read_chat(id: int, db: DB, user: Member):
    participant(db, user, id)
    for msg in rows(
        db,
        Message,
        Message.conversationId == id,
        Message.senderId != user.id,
        Message.status == "SENT",
    ):
        msg.status = "READ"
    return {"ok": True}


class Upload(BaseModel):
    name: str = Field(min_length=1, max_length=180, pattern=r"^[^\x00-\x1f/\\]+$")
    data: str = Field(min_length=4, max_length=7_000_000)


class Post(BaseModel):
    content: str = Field(default="", max_length=5000)
    attachment: Upload | None = None


def attach(db, user, upload, **parent):
    try:
        raw = base64.b64decode(upload.data, validate=True)
    except (ValueError, binascii.Error):
        check(False, "无效的附件编码", 422)
    check(0 < len(raw) <= 5 * 1024 * 1024, "附件须在 5 MB 以内", 422)
    return put(
        db,
        File,
        ownerId=user.id,
        fileKey=uuid4().hex,
        name=upload.name,
        size=len(raw),
        data=raw,
        **parent,
    )


@router.post("/chat/{id}")
def send_message(id: int, body: Post, db: DB, user: Member):
    thread = participant(db, user, id)
    check(bool(body.content.strip() or body.attachment), "请填写消息或选择附件", 422)
    if any(w in body.content for w in ("代写", "包过", "伪造数据")):
        put(db, Alert, level="MEDIUM", title="敏感沟通内容已拦截", source=f"会话 {id}")
        audit(db, user, "敏感消息拦截", thread)
        return {"blocked": True, "detail": "消息含有禁止的服务内容"}
    item = attach(db, user, body.attachment, conversationId=id) if body.attachment else None
    msg = put(
        db,
        Message,
        conversationId=id,
        senderId=user.id,
        content=body.content or (item.name if item else ""),
        type="FILE" if item else "TEXT",
        attachmentKey=item.fileKey if item else None,
    )
    thread.lastMessageAt = now()
    other = thread.consultantId if user.role == "RESEARCHER" else thread.researcherId
    other_page = "consultant" if user.role == "RESEARCHER" else "researcher"
    notify(db, other, "收到新消息", user.name, f"/{other_page}/chat/{id}")
    return msg


@router.post("/messages/{id}/recall")
def recall(id: int, db: DB, user: Member):
    msg = one(db, Message, Message.id == id, Message.senderId == user.id, lock=True)
    check(now() - msg.createdAt <= timedelta(minutes=2), "仅能撤回两分钟内的消息")
    msg.content, msg.status = "消息已撤回", "RECALLED"
    if msg.attachmentKey:
        db.execute(delete(File).where(File.fileKey == msg.attachmentKey))
        msg.attachmentKey = None
    return msg


@router.get("/files/{key}")
def get_file(key: str, db: DB, user: Member):
    file = one(db, File, File.fileKey == key)
    if file.conversationId:
        participant(db, user, file.conversationId)
    else:
        check(file.ownerId == user.id, "无权下载附件", 403)
    return Response(
        content=file.data,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": "attachment; filename*=UTF-8''" + quote(file.name, safe=""),
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/qa")
def sessions(db: DB, user: Member, archived: bool = False):
    return rows(
        db, QuestionSession, QuestionSession.userId == user.id, QuestionSession.archived == archived
    )


@router.post("/qa")
def create_session(db: DB, user: Member):
    return put(db, QuestionSession, userId=user.id, title="新问答会话")


@router.get("/qa/{id}")
def history(id: int, db: DB, user: Member):
    one(db, QuestionSession, QuestionSession.id == id, QuestionSession.userId == user.id)
    return list(reversed(rows(db, Answer, Answer.sessionId == id)))


@router.post("/qa/{id}/ask")
def ask(id: int, body: Post, db: DB, user: Member):
    session = one(
        db, QuestionSession, QuestionSession.id == id, QuestionSession.userId == user.id, lock=True
    )
    check(not session.archived, "已归档会话只读")
    check(2 <= len(body.content.strip()) <= 2000, "问题需 2 至 2000 字", 422)
    file = attach(db, user, body.attachment, sessionId=id) if body.attachment else None
    put(
        db,
        Answer,
        sessionId=id,
        senderRole="USER",
        content=body.content,
        attachmentKey=file.fileKey if file else None,
        attachmentName=file.name if file else None,
        attachmentSize=file.size if file else None,
    )
    text = body.content
    if file and file.name.lower().endswith((".txt", ".md", ".csv")):
        text += file.data[:36000].decode("utf-8", errors="replace")[:12000]
    tokens = set(re.findall(r"[a-z0-9]+", text.lower()))
    tokens.update(re.findall(r"(?=([\u4e00-\u9fff]{2}))", text))

    def score(policy):
        corpus = policy.title + policy.category + (policy.tags or "") + policy.summary
        return sum(1 for token in tokens if token and token in corpus)

    policies = rows(db, Policy, Policy.expired.is_(False))
    best = max(policies, key=score, default=None)
    matched = best is not None and score(best) > 0
    reply = (
        ("政策库摘录\n" + best.content + "\n\n请按当年度正式指南核验申报条件、截止日期和材料清单。")
        if matched
        else "未匹配到本库政策。请补充主管单位、项目类别或研究领域，或将会话转交咨询师。"
    )
    if session.title == "新问答会话":
        session.title = body.content[:28]
    item = put(
        db,
        Answer,
        sessionId=id,
        senderRole="ASSISTANT",
        content=reply,
        citations=f"{best.title}｜{best.source}" if matched else None,
    )
    calls = db.scalar(select(Config).filter_by(configKey="qa.callCount").with_for_update())
    if calls and calls.configValue.isdigit():
        calls.configValue = str(int(calls.configValue) + 1)
    audit(db, user, "检索政策问答", session)
    return item


@router.post("/qa/{id}/{action}")
def session_action(
    id: int, action: Literal["archive", "restore", "remove", "handoff"], db: DB, user: Member
):
    session = one(
        db, QuestionSession, QuestionSession.id == id, QuestionSession.userId == user.id, lock=True
    )
    if action in ("archive", "restore"):
        session.archived = action == "archive"
    elif action == "remove":
        db.execute(delete(Answer).where(Answer.sessionId == id))
        db.execute(delete(File).where(File.sessionId == id))
        db.delete(session)
    else:
        check(user.role == "RESEARCHER", "仅科研人员可转人工", 403)
        qualified = [
            u
            for u in rows(db, User, User.role == "CONSULTANT", User.status == "active")
            if (u.profile or {}).get("certStatus") == "APPROVED"
        ]
        check(bool(qualified), "暂无认证咨询师")
        thread = open_conversation(db, user.id, qualified[0].id)
        recent = rows(db, Answer, Answer.sessionId == id)[:6]
        put(
            db,
            Message,
            conversationId=thread.id,
            senderId=user.id,
            type="QA_CONTEXT",
            content="问答转人工\n" + "\n".join(m.content for m in reversed(recent))[:1500],
        )
        thread.lastMessageAt = now()
        audit(db, user, "问答转人工", thread)
        return {"conversationId": thread.id}
    audit(db, user, "管理问答会话", session)
    return {"ok": True}


@router.post("/answers/{id}/{feedback}")
def feedback(id: int, feedback: Literal["UP", "DOWN"], db: DB, user: Member):
    msg = one(db, Answer, Answer.id == id, Answer.senderRole == "ASSISTANT")
    one(db, QuestionSession, QuestionSession.id == msg.sessionId, QuestionSession.userId == user.id)
    msg.feedback = feedback
    return msg
