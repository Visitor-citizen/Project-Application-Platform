from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from .common import (
    Admin,
    Actor,
    DB,
    Member,
    Researcher,
    User,
    audit,
    check,
    must_approved,
    notify,
    one,
    put,
    rows,
    safe_user,
)
from .models import (
    Achievement,
    Announcement,
    Asset,
    Config,
    Draft,
    Favorite,
    Notice,
    Order,
    Policy,
    Project,
    QuestionSession,
    Recommendation,
    Task,
    now,
)

router = APIRouter()
PACKAGES = {"申报书预评审": 2000, "申报策略咨询": 3600, "全流程辅导": 6800}


@router.get("/portal")
def portal(db: DB):
    approved = [
        u
        for u in rows(db, User, User.role == "CONSULTANT", User.status == "active")
        if (u.profile or {}).get("certStatus") == "APPROVED"
        and (u.profile or {}).get("serviceOnline", True)
    ]
    ratings = [o.rating for o in rows(db, Order, Order.rating.is_not(None))]
    calls = db.scalar(select(Config.configValue).where(Config.configKey == "qa.callCount"))
    return {
        "qaCalls": int(calls) if str(calls).isdigit() else 0,
        "projects": rows(db, Project, Project.status == "PUBLISHED", Project.deadline > now()),
        "policies": rows(db, Policy),
        "announcements": rows(db, Announcement, Announcement.status == "PUBLISHED"),
        "consultants": len(approved),
        "satisfaction": round(sum(ratings) * 20 / len(ratings), 1) if ratings else 0,
    }


@router.get("/projects")
def projects(db: DB, user: Researcher):
    return {
        "projects": rows(db, Project),
        "recommendations": rows(db, Recommendation, Recommendation.userId == user.id),
        "drafts": rows(db, Draft, Draft.userId == user.id),
    }


class TaskForm(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    type: str = Field(default="自定义", max_length=80)
    priority: Literal["LOW", "MEDIUM", "HIGH"] = "MEDIUM"
    deadline: date | None = None


@router.get("/tasks")
def tasks(db: DB, user: Member):
    return rows(db, Task, Task.userId == user.id, Task.deletedAt.is_(None))


@router.post("/tasks")
def add_task(body: TaskForm, db: DB, user: Researcher):
    data = body.model_dump(exclude={"deadline"})
    deadline = datetime.combine(body.deadline, datetime.min.time()) if body.deadline else None
    task = put(db, Task, userId=user.id, deadline=deadline, **data)
    audit(db, user, "创建待办", task)
    return task


class TaskUpdate(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=100)
    status: Literal["PROCESSING", "COMPLETED", "IGNORED", "PENDING"] | None = None
    priority: Literal["LOW", "MEDIUM", "HIGH"] | None = None


@router.patch("/tasks")
def change_tasks(body: TaskUpdate, db: DB, user: Member):
    items = db.scalars(
        select(Task)
        .where(Task.id.in_(body.ids), Task.userId == user.id, Task.deletedAt.is_(None))
        .with_for_update()
    ).all()
    check(len(items) == len(set(body.ids)), "部分任务不存在", 404)
    check(body.status or body.priority, "请提供状态或优先级", 422)
    for task in items:
        if body.status:
            task.status = body.status
        if body.priority:
            task.priority = body.priority
        audit(db, user, "变更待办", task)
    return {"count": len(items)}


@router.delete("/tasks/{id}")
def delete_task(id: int, db: DB, user: Researcher):
    task = one(db, Task, Task.id == id, Task.userId == user.id, lock=True)
    check(not task.systemGenerated, "系统任务不可删除")
    task.deletedAt = now()
    audit(db, user, "删除待办", task)
    return {"ok": True}


@router.post("/projects/{id}/{action}")
def project_action(
    id: int,
    action: Literal["collect", "subscribe", "interested", "ignore"],
    db: DB,
    user: Researcher,
):
    project = one(db, Project, Project.id == id, lock=True)
    check(project.status == "PUBLISHED" and project.deadline > now(), "项目已下架或申报已截止")
    rec = db.scalar(select(Recommendation).filter_by(projectId=id, userId=user.id))
    if not rec:
        rec = put(
            db, Recommendation, projectId=id, userId=user.id, reason="主动关注的项目", matchScore=50
        )
    if action == "collect":
        rec.collected = not rec.collected
    elif action == "subscribe":
        rec.subscribed = not rec.subscribed
        if rec.subscribed:
            notify(db, user.id, "已订阅项目", project.name, "/researcher/projects")
    else:
        rec.feedback = "INTERESTED" if action == "interested" else "NOT_INTERESTED"
    audit(db, user, "更新项目偏好", rec)
    return rec


class AchievementForm(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    type: str = Field(min_length=1, max_length=60)
    year: int = Field(ge=1900, le=2100)
    description: str = Field(default="", max_length=20000)
    doi: str | None = Field(default=None, max_length=180)


@router.get("/achievements")
def achievements(db: DB, user: Researcher):
    return rows(db, Achievement, Achievement.userId == user.id)


@router.post("/achievements")
@router.put("/achievements/{id}")
def save_achievement(body: AchievementForm, db: DB, user: Researcher, id: int | None = None):
    one(db, User, User.id == user.id, lock=True)
    if body.doi:
        duplicate = db.scalar(
            select(Achievement).where(
                Achievement.userId == user.id,
                Achievement.doi == body.doi,
                Achievement.id != (id or 0),
                Achievement.status == "ACTIVE",
            )
        )
        check(duplicate is None, "DOI 与已有成果重复")
    item = (
        one(db, Achievement, Achievement.id == id, Achievement.userId == user.id)
        if id
        else Achievement(userId=user.id)
    )
    for key, val in body.model_dump().items():
        setattr(item, key, val)
    db.add(item)
    db.flush()
    if id is None:
        put(
            db,
            Asset,
            ownerId=user.id,
            title=item.title,
            type="成果",
            tags=f"{item.type},{item.year}",
            content=item.description or "新归集科研成果",
        )
    audit(db, user, "保存科研成果", item)
    return item


@router.post("/achievements/{id}/{action}")
def change_achievement(
    id: int, action: Literal["remove", "archive", "merge"], db: DB, user: Researcher
):
    item = one(db, Achievement, Achievement.id == id, Achievement.userId == user.id, lock=True)
    if action == "remove":
        check(not item.referenceCount, "已引用成果只能归档")
        item.status = "ARCHIVED"
    elif action == "archive":
        item.status = "ARCHIVED"
    else:
        check(bool(item.doi), "合并需要 DOI")
        for dup in rows(
            db,
            Achievement,
            Achievement.userId == user.id,
            Achievement.id != id,
            Achievement.doi == item.doi,
        ):
            dup.status = "ARCHIVED"
    audit(db, user, "更新成果记录", item)
    return {"ok": True}


class AssetForm(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    type: str = Field(min_length=1, max_length=60)
    tags: str = Field(default="", max_length=255)
    content: str = Field(min_length=2, max_length=20000)


@router.get("/assets")
def assets(db: DB, user: Member):
    own = Asset.ownerId == user.id
    visible = (
        own | ((Asset.authorizedConsultantId == user.id) & (Asset.status == "ACTIVE"))
        if user.role == "CONSULTANT"
        else own
    )
    return rows(db, Asset, visible, Asset.status != "DELETED")


@router.post("/assets")
@router.put("/assets/{id}")
def save_asset(body: AssetForm, db: DB, user: Member, id: int | None = None):
    item = (
        one(db, Asset, Asset.id == id, Asset.ownerId == user.id, Asset.status == "ACTIVE", lock=True)
        if id
        else Asset(ownerId=user.id)
    )
    for key, val in body.model_dump().items():
        setattr(item, key, val)
    db.add(item)
    db.flush()
    audit(db, user, "保存数据资产", item)
    return item


@router.post("/assets/{id}/{action}")
def asset_action(
    id: int,
    action: Literal["grant", "reference", "remove"],
    db: DB,
    user: Member,
    consultantId: int | None = None,
):
    item = one(db, Asset, Asset.id == id, Asset.status == "ACTIVE", lock=True)
    authorized = user.role == "CONSULTANT" and item.authorizedConsultantId == user.id
    check(item.ownerId == user.id or (authorized and action == "reference"), "无权操作数据", 403)
    if action == "reference":
        item.referenceCount += 1
    elif action == "remove":
        check(not item.referenceCount, "已引用数据不可删除")
        item.status = "DELETED"
    else:
        if consultantId:
            must_approved(db, consultantId)
        item.authorizedConsultantId = consultantId
    audit(db, user, "更新数据资产", item)
    return item


@router.get("/consultants")
def consultants(db: DB, user: Researcher):
    return [
        {**safe_user(u), "packages": (u.profile or {}).get("packages", PACKAGES)}
        for u in rows(db, User, User.role == "CONSULTANT", User.status == "active")
        if (u.profile or {}).get("certStatus") == "APPROVED"
    ]


class ProfileForm(BaseModel):
    name: str = Field(min_length=2, max_length=40)
    organization: str = Field(min_length=2, max_length=255)
    title: str = Field(max_length=120)
    researchFields: str = Field(max_length=1000)
    bio: str = Field(max_length=5000)
    serviceOnline: bool = True


@router.put("/profile")
def save_profile(body: ProfileForm, db: DB, user: Member):
    user.name = body.name
    data = body.model_dump(exclude={"name"})
    user.profile = {
        **(user.profile or {}),
        **data,
        "profileCompleteness": 20
        * sum(
            bool(v) for v in (user.name, body.organization, body.title, body.researchFields, body.bio)
        ),
    }
    audit(db, user, "更新个人档案", user)
    return safe_user(user)


@router.post("/profile/verify")
def verify_profile(db: DB, user: Member):
    check(bool((user.profile or {}).get("organization")), "请先填写任职单位")
    field = "certStatus" if user.role == "CONSULTANT" else "authStatus"
    check((user.profile or {}).get(field) != "PENDING", "审核中")
    user.profile = {**user.profile, field: "PENDING"}
    audit(db, user, "提交认证审核", user)
    return safe_user(user)


@router.put("/profile/packages")
def set_packages(body: dict[str, int], db: DB, user: Member):
    check(user.role == "CONSULTANT", "仅限咨询师", 403)
    check(
        set(body) == set(PACKAGES) and all(0 < v <= 1000000 for v in body.values()),
        "套餐价格无效",
        422,
    )
    user.profile = {**(user.profile or {}), "packages": body}
    audit(db, user, "更新咨询报价", user)
    return body


@router.get("/news")
def news(db: DB, user: Researcher):
    return {
        "policies": rows(db, Policy),
        "favorites": [r.policyId for r in rows(db, Favorite, Favorite.userId == user.id)],
    }


@router.post("/news/{id}/favorite")
def favorite(id: int, db: DB, user: Researcher):
    one(db, Policy, Policy.id == id, lock=True)
    fav = db.scalar(select(Favorite).filter_by(userId=user.id, policyId=id))
    if fav:
        db.delete(fav)
    else:
        put(db, Favorite, userId=user.id, policyId=id)
    return {"favorite": fav is None}


@router.get("/notices")
def notices(db: DB, user: Actor):
    return rows(db, Notice, Notice.userId == user.id)


@router.post("/notices/{action}")
def manage_notices(action: Literal["read", "clear"], db: DB, user: Actor, id: int | None = None):
    for item in rows(db, Notice, Notice.userId == user.id, (Notice.id == id) if id else True):
        if action == "clear" and item.isRead:
            db.delete(item)
        elif action == "read":
            item.isRead = True
    return {"ok": True}
