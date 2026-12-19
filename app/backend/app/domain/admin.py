import csv
import io
import secrets
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select

from ..core import hash_password
from .catalog import AssetForm
from .common import Admin, DB, User, audit, check, must_approved, notify, one, put, rows, safe_user
from .models import (
    Alert,
    Announcement,
    Asset,
    Audit,
    Config,
    Draft,
    Favorite,
    Order,
    Policy,
    Project,
    Recommendation,
    Requirement,
    Service,
    now,
)

router = APIRouter(prefix="/manage")


@router.get("/users")
def users(db: DB, user: Admin):
    return [safe_user(u, private=True) for u in rows(db, User)]


@router.post("/users/{id}/{action}")
def user_action(
    id: int,
    action: Literal["approve", "reject", "enable", "disable", "lock", "reset"],
    db: DB,
    user: Admin,
):
    target = one(db, User, User.id == id, lock=True)
    if action in ("approve", "reject"):
        consultant = target.role == "CONSULTANT"
        field = "certStatus" if consultant else "authStatus"
        value = ("APPROVED" if consultant else "VERIFIED") if action == "approve" else "REJECTED"
        target.profile = {**(target.profile or {}), field: value}
        notify(
            db,
            id,
            "认证审核有更新",
            "审核通过" if action == "approve" else "请修改档案后重新提交",
            f"/{target.role.lower()}/profile",
        )
    elif action == "reset":
        password = secrets.token_urlsafe(15)
        target.password_hash = hash_password(password)
        target.failed_attempts, target.locked_until, target.status = 0, None, "active"
        audit(db, user, "重置账号密码", target)
        return {"temporaryPassword": password}
    else:
        check(target.id != user.id or action == "enable", "不能停用当前管理员")
        target.status = {"enable": "active", "disable": "disabled", "lock": "locked"}[action]
        if action == "enable":
            target.failed_attempts, target.locked_until = 0, None
    audit(db, user, "管理员变更账号", target)
    return safe_user(target, private=True)


class ProjectInput(BaseModel):
    code: str = Field(min_length=3, max_length=64)
    name: str = Field(min_length=4, max_length=255)
    source: str = Field(min_length=2, max_length=160)
    discipline: str = Field(min_length=2, max_length=120)
    level: str = Field(min_length=2, max_length=60)
    funding: int = Field(ge=0, le=1000000000)
    deadline: datetime
    description: str = Field(min_length=10, max_length=10000)
    requirements: str = Field(min_length=4, max_length=10000)
    status: Literal["PUBLISHED", "CLOSED"] = "PUBLISHED"


class PolicyInput(BaseModel):
    title: str = Field(min_length=4, max_length=255)
    summary: str = Field(min_length=6, max_length=3000)
    category: str = Field(min_length=2, max_length=80)
    content: str = Field(min_length=10, max_length=30000)
    source: str = Field(min_length=2, max_length=160)
    tags: str = Field(default="", max_length=255)
    expired: bool = False


class AnnouncementInput(BaseModel):
    title: str = Field(min_length=4, max_length=255)
    content: str = Field(min_length=6, max_length=20000)
    status: Literal["DRAFT", "PUBLISHED", "OFFLINE"] = "DRAFT"


class ManagedAsset(AssetForm):
    ownerId: int
    authorizedConsultantId: int | None = None


CATALOG = {
    "projects": (Project, ProjectInput),
    "policies": (Policy, PolicyInput),
    "announcements": (Announcement, AnnouncementInput),
    "assets": (Asset, ManagedAsset),
}
HEADERS = [
    "项目编号",
    "项目名称",
    "级别",
    "发布单位",
    "学科",
    "截止日期",
    "资助额度",
    "项目简介",
    "申报条件",
    "状态",
]
COLUMNS = [
    "code",
    "name",
    "level",
    "source",
    "discipline",
    "deadline",
    "funding",
    "description",
    "requirements",
    "status",
]


def store(db, user, kind, body, id=None):
    model, schema = CATALOG[kind]
    try:
        values = schema.model_validate(body).model_dump()
    except ValidationError as exc:
        raise HTTPException(
            422, [{"msg": f"{e['loc'][0]} · {e['msg']}"} for e in exc.errors()]
        ) from exc
    if kind == "projects":
        values["deadline"] = values["deadline"].replace(tzinfo=None)
        if values["status"] == "PUBLISHED":
            check(values["deadline"] > now(), "请先延长截止日期再发布")
        check(
            not db.scalar(
                select(Project.id).where(Project.code == values["code"], Project.id != (id or 0))
            ),
            "项目编号已存在",
        )
    if kind == "assets":
        one(
            db,
            User,
            User.id == values["ownerId"],
            User.role.in_(["CONSULTANT", "RESEARCHER"]),
            User.status == "active",
        )
        if values["authorizedConsultantId"]:
            must_approved(db, values["authorizedConsultantId"])
    item = one(db, model, model.id == id, lock=True) if id else model()
    if id and kind == "assets":
        check(item.status == "ACTIVE", "冻结或已删除的资产不可编辑")
    for key, value in values.items():
        setattr(item, key, value)
    db.add(item)
    db.flush()
    if kind == "projects" and item.status == "PUBLISHED":
        for researcher in rows(db, User, User.role == "RESEARCHER", User.status == "active"):
            if not db.scalar(
                select(Recommendation.id).filter_by(userId=researcher.id, projectId=item.id)
            ):
                match = item.discipline in (researcher.profile or {}).get("researchFields", "")
                put(
                    db,
                    Recommendation,
                    userId=researcher.id,
                    projectId=item.id,
                    matchScore=90 if match else 55,
                    reason=(
                        f"研究方向包含{item.discipline}"
                        if match
                        else "已发布项目，可结合研究条件核对适配性"
                    ),
                )
    audit(
        db,
        user,
        "保存"
        + {"projects": "项目", "assets": "数据资产", "policies": "政策", "announcements": "公告"}[kind],
        item,
    )
    return item


@router.get("/content/{kind}")
def content(kind: Literal["projects", "policies", "announcements", "assets"], db: DB, user: Admin):
    return rows(db, CATALOG[kind][0])


@router.post("/content/{kind}")
@router.put("/content/{kind}/{id}")
def edit(
    kind: Literal["projects", "policies", "announcements", "assets"],
    body: dict,
    db: DB,
    user: Admin,
    id: int | None = None,
):
    return store(db, user, kind, body, id)


@router.post("/content/{kind}/{id}/{action}")
def manage(
    kind: Literal["projects", "policies", "announcements", "assets"],
    id: int,
    action: Literal["remove", "freeze", "restore", "unfreeze", "publish", "offline", "expire"],
    db: DB,
    user: Admin,
):
    model = CATALOG[kind][0]
    item = one(db, model, model.id == id, lock=True)
    if kind == "assets":
        allowed = {
            "remove": ("ACTIVE", "DELETED"),
            "freeze": ("ACTIVE", "FROZEN"),
            "restore": ("DELETED", "ACTIVE"),
            "unfreeze": ("FROZEN", "ACTIVE"),
        }
        check(action in allowed and item.status == allowed[action][0], "当前资产状态不支持此操作")
        item.status = allowed[action][1]
    elif action == "remove":
        if kind == "projects":
            check(
                not any(
                    db.scalar(select(t.id).where(t.projectId == id).limit(1))
                    for t in (Draft, Recommendation, Requirement)
                ),
                "项目有关联记录，请下架保留历史",
            )
        if kind == "announcements":
            check(item.status != "PUBLISHED", "请先下线公告")
        if kind == "policies":
            check(
                not db.scalar(select(Favorite.id).filter_by(policyId=id).limit(1)),
                "已被收藏的政策请标记过期",
            )
        db.delete(item)
    elif kind == "policies" and action == "expire":
        item.expired = not item.expired
    elif kind in ("projects", "announcements") and action in ("offline", "publish"):
        if kind == "projects" and action == "publish":
            check(item.deadline > now(), "已截止项目不可发布")
        item.status = (
            "PUBLISHED" if action == "publish" else ("CLOSED" if kind == "projects" else "OFFLINE")
        )
    else:
        check(False, "不支持的操作", 422)
    audit(db, user, "更新内容状态", item)
    return {"ok": True}


class CSVForm(BaseModel):
    csv: str = Field(min_length=1, max_length=1000000)


@router.post("/projects/import")
def import_projects(body: CSVForm, db: DB, user: Admin):
    records = csv.reader(io.StringIO(body.csv.lstrip("\ufeff")))
    check(next(records, None) == HEADERS, "CSV 表头与模板不符", 422)
    count = 0
    for line, row in enumerate(records, 2):
        if not row or not any(row):
            continue
        check(len(row) == len(COLUMNS), f"第 {line} 行列数错误", 422)
        values = dict(zip(COLUMNS, row))
        values["status"] = {
            "已发布": "PUBLISHED",
            "已下架": "CLOSED",
            "发布": "PUBLISHED",
            "关闭": "CLOSED",
        }.get(values["status"], values["status"])
        try:
            store(db, user, "projects", values)
        except HTTPException as exc:
            raise HTTPException(exc.status_code, f"第 {line} 行：{exc.detail}") from exc
        count += 1
    check(count > 0, "至少需要一条项目记录", 422)
    return {"count": count}


@router.get("/projects/template")
def template(user: Admin):
    return Response(
        "\ufeff" + ",".join(HEADERS) + "\n",
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=projects.csv"},
    )


@router.get("/overview")
def overview(db: DB, user: Admin, days: int = 7):
    check(days in (7, 30), "可选择最近 7 天或 30 天", 422)
    users = rows(db, User)
    orders = rows(db, Order)
    events = rows(db, Audit)
    since = now().date() - timedelta(days=days - 1)
    trend = [(since + timedelta(days=i)).isoformat() for i in range(days)]
    counts = dict.fromkeys(trend, 0)
    for event in events:
        key = event.createdAt.date().isoformat()
        if key in counts:
            counts[key] += 1
    return {
        "users": len(users),
        "projects": len(rows(db, Project)),
        "orders": len(orders),
        "paid": sum(o.amount for o in orders if o.status not in ("CANCELLED", "PENDING_PAYMENT")),
        "events": len(events),
        "trends": counts,
        "alerts": rows(db, Alert),
        "configs": [c for c in rows(db, Config) if not c.configKey.startswith("fixtures.")],
        "flow": {
            "咨询需求": len(rows(db, Requirement)),
            "已支付": sum(o.status not in ("CANCELLED", "PENDING_PAYMENT") for o in orders),
            "已交付": sum(o.status in ("DELIVERED", "COMPLETED") for o in orders),
            "已验收": sum(o.status == "COMPLETED" for o in orders),
        },
    }


@router.get("/logs")
def logs(db: DB, user: Admin):
    return db.scalars(select(Audit).order_by(Audit.id.desc()).limit(1000)).all()


@router.get("/logs/export")
def export_logs(db: DB, user: Admin):
    data = io.StringIO()
    writer = csv.writer(data)
    writer.writerow(["时间", "追踪编号", "事件", "资源", "资源编号", "操作人"])
    for r in logs(db, user):
        writer.writerow([r.createdAt, r.traceId, r.action, r.resource, r.resourceId, r.actorId])
    audit(db, user, "导出审计日志", user)
    return Response(
        "\ufeff" + data.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=audit.csv"},
    )


@router.post("/alerts/{id}/resolve")
def resolve(id: int, db: DB, user: Admin):
    item = one(db, Alert, Alert.id == id, lock=True)
    item.status = "RESOLVED"
    audit(db, user, "处置安全告警", item)
    return item


class ConfigValue(BaseModel):
    value: str = Field(min_length=1, max_length=2000)


@router.put("/configs/{id}")
def config(id: int, body: ConfigValue, db: DB, user: Admin):
    item = one(db, Config, Config.id == id, lock=True)
    check(not item.configKey.startswith("fixtures."), "系统保留配置", 403)
    item.configValue = body.value
    audit(db, user, "更新系统配置", item)
    return item
