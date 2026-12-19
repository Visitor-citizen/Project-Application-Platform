"""Exercise the real ASGI routes and SQL transactions without network services."""

import base64

import pytest
from fastapi import Depends, Header
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import core
from app.main import app
from app.domain import seed


@pytest.fixture
def site(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    core.Base.metadata.create_all(engine)
    monkeypatch.setenv("DEMO_PASSWORD", "fixture-Credential1")
    monkeypatch.setattr(core, "engine", lambda: engine)
    with Session(engine) as db:
        seed(db)
        db.commit()
        seed(db)

    def as_user(x_user: str = Header(default="researcher"), db: Session = Depends(core.get_db)):
        return db.scalar(select(core.User).where(core.User.username == x_user))

    app.dependency_overrides[core.current_user] = as_user
    with TestClient(app, base_url="https://offline.test") as client:
        yield client
    app.dependency_overrides.pop(core.current_user, None)
    engine.dispose()


def req(client, method, path, username="researcher", data=None, status=200):
    result = client.request(method, "/api" + path, headers={"X-User": username}, json=data)
    assert result.status_code == status, (path, result.text)
    return result.json()


def test_draft_review_submission_and_asset_permissions(site):
    draft = {
        "title": "离线流程测试",
        "content": "研究目标与技术路线，涵盖研究内容和研究基础。",
        "step": 2,
    }
    req(site, "PUT", "/assist/2", data=draft)
    req(site, "POST", "/assist/2/submit", status=409)
    assert req(site, "POST", "/assist/2/review")["preReview"]
    polished = req(site, "POST", "/assist/2/polish")
    assert (
        polished["content"] == draft["content"] and polished["polishedContent"] != polished["content"]
    )
    req(site, "PUT", "/assist/2", data={**draft, "content": "更新后的研究方案正文"})
    req(site, "POST", "/assist/2/submit", status=409)
    req(site, "POST", "/assist/2/review")
    assert req(site, "POST", "/assist/2/submit")["status"] == "SUBMITTED"
    req(site, "POST", "/assist/2/remove", status=409)
    req(site, "GET", "/manage/users", status=403)
    mine = req(
        site, "POST", "/assets", data={"title": "本人的资产", "content": "材料数据", "type": "成果"}
    )
    req(site, "POST", f"/assets/{mine['id']}/reference", "consultant", status=403)
    consultant = next(u for u in req(site, "GET", "/consultants") if u["name"] == "李慧")
    req(site, "POST", f"/assets/{mine['id']}/grant?consultantId={consultant['id']}")
    req(site, "POST", f"/assets/{mine['id']}/reference", "consultant")
    req(site, "POST", f"/assets/{mine['id']}/remove", status=409)


def test_consultation_lifecycle(site):
    consultant = next(u for u in req(site, "GET", "/consultants") if u["name"] == "李慧")
    order = req(
        site,
        "POST",
        "/orders",
        data={
            "consultantId": consultant["id"],
            "serviceType": "申报策略咨询",
            "title": "项目预研",
            "description": "请核对技术路线与目标",
        },
    )
    path = "/orders/" + str(order["id"])
    req(site, "GET", path, "chenyu", status=404)

    def act(action, account="researcher", status=200, **body):
        return req(site, "POST", path + "/" + action, account, body, status)

    act("start", "consultant", 409)
    act("pay")
    act("pay")
    act("start", "consultant")
    act("material", "consultant", content="请补充数据来源")
    act("progress", "consultant", progress=100)
    act("deliver", "consultant", 409, content="完整的预评审意见")
    activity = req(site, "GET", path)["activities"][-2]
    act("provide", activityId=activity["id"], content="数据来源为科研项目公开资料")
    act("deliver", "consultant", content="完整的预评审意见")
    act("revise", content="请细化关键评价标准")
    act("progress", "consultant", progress=100)
    act("deliver", "consultant", content="补充了评价指标和验证方法")
    assert act("accept")["status"] == "COMPLETED"
    act("evaluate", rating=5, content="建议清楚具体")
    act("evaluate", status=409, rating=5, content="重复评价")


def test_qa_file_chat_access_and_admin_import(site):
    qa = req(site, "POST", "/qa")
    path = f"/qa/{qa['id']}"
    upload = {"name": "指南.txt", "data": base64.b64encode("国家自然科学基金".encode()).decode()}
    answer = req(
        site,
        "POST",
        path + "/ask",
        data={"content": "如何申请国家自然科学基金？", "attachment": upload},
    )
    assert answer["citations"]
    file = req(site, "GET", path)[0]["attachmentKey"]
    req(site, "GET", "/files/" + file, "chenyu", status=403)
    res = site.get("/api/files/" + file)
    assert res.content == "国家自然科学基金".encode()
    thread = req(site, "POST", path + "/handoff")["conversationId"]
    msg = req(site, "POST", f"/chat/{thread}", data={"content": "资料已发", "attachment": upload})
    req(site, "GET", f"/chat/{thread}", "chenyu", status=404)
    req(site, "POST", f"/messages/{msg['id']}/recall")
    req(site, "GET", "/files/" + msg["attachmentKey"], status=404)
    req(site, "POST", path + "/archive")
    req(site, "POST", path + "/ask", data={"content": "继续提问"}, status=409)
    req(site, "POST", path + "/remove")
    req(site, "GET", "/files/" + file, status=404)
    header = site.get("/api/manage/projects/template", headers={"X-User": "admin"}).text
    csv = (
        header
        + "DEMO-IMPORT,预研技术验证项目,国家级,研究中心,信息科学,2099-12-31,60000,验证研究方案和协同流程的可行性,具有研究基础,PUBLISHED\n"
    )
    req(site, "POST", "/manage/projects/import", "admin", {"csv": csv + "bad,row\n"}, 422)
    assert all(x["code"] != "DEMO-IMPORT" for x in req(site, "GET", "/projects")["projects"])
    assert req(site, "POST", "/manage/projects/import", "admin", {"csv": csv})["count"] == 1
    assert req(site, "GET", "/manage/logs", "admin")


def test_overview_range_and_project_deadlines(site):
    for period in (7, 30):
        overview = req(site, "GET", f"/manage/overview?days={period}", "admin")
        assert len(overview["trends"]) == period
    req(site, "GET", "/manage/overview?days=14", "admin", status=422)
    req(site, "POST", "/projects/6/collect", status=409)
    req(site, "POST", "/projects/6/subscribe", status=409)
    assert req(site, "POST", "/projects/1/collect")["collected"]
    assert req(site, "POST", "/projects/1/subscribe")["subscribed"]
