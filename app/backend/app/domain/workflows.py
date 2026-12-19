from datetime import timedelta
from typing import Literal
from uuid import uuid4
from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from .catalog import PACKAGES
from .common import (
    Consultant,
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
)
from .models import (
    Activity,
    Asset,
    Conversation,
    Draft,
    Message,
    Order,
    Project,
    Recommendation,
    Requirement,
    Service,
    Task,
    now,
)

router = APIRouter()


def open_conversation(db, researcher, consultant):
    # Serialize pair creation before checking the database uniqueness constraint.
    one(db, User, User.id == researcher, lock=True)
    thread = db.scalar(select(Conversation).filter_by(researcherId=researcher, consultantId=consultant))
    return thread or put(db, Conversation, researcherId=researcher, consultantId=consultant)


def available(project):
    check(project.status == "PUBLISHED" and project.deadline > now(), "项目已下架或申报已截止")


@router.get("/assist/{id}")
def workspace(id: int, db: DB, user: Researcher):
    return {
        "project": one(db, Project, Project.id == id),
        "draft": db.scalar(select(Draft).filter_by(userId=user.id, projectId=id)),
        "assets": rows(db, Asset, Asset.ownerId == user.id, Asset.status == "ACTIVE"),
    }


class DraftForm(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    content: str = Field(min_length=2, max_length=100000)
    step: int = Field(default=2, ge=1, le=4)


@router.put("/assist/{id}")
def save_draft(id: int, body: DraftForm, db: DB, user: Researcher):
    project = one(db, Project, Project.id == id, lock=True)
    item = db.scalar(select(Draft).filter_by(userId=user.id, projectId=id).with_for_update())
    if item is None:
        available(project)
        item = put(db, Draft, userId=user.id, projectId=id, **body.model_dump())
    else:
        check(item.status != "SUBMITTED", "已提交申报书已锁定")
        if (item.title, item.content) != (body.title, body.content):
            item.preReview = item.polishedContent = None
        item.title, item.content, item.step = body.title, body.content, body.step
    rec = db.scalar(select(Recommendation).filter_by(userId=user.id, projectId=id))
    if rec:
        rec.applied = True
    audit(db, user, "保存申报草稿", item)
    return item


@router.post("/assist/{id}/{action}")
def process_draft(
    id: int, action: Literal["review", "polish", "submit", "remove"], db: DB, user: Researcher
):
    project = one(db, Project, Project.id == id, lock=True)
    item = one(db, Draft, Draft.userId == user.id, Draft.projectId == id, lock=True)
    if action == "submit" and item.status == "SUBMITTED":
        return item
    check(item.status != "SUBMITTED", "已提交申报书已锁定")
    url = f"/researcher/assist/{id}"
    tasks = rows(db, Task, Task.userId == user.id, Task.type == "申报类", Task.relatedUrl == url)
    if action == "review":
        if item.preReview:
            return item
        sections = ["立项依据", "研究内容", "研究目标", "技术路线", "研究基础", "经费"]
        missing = [s for s in sections if s not in item.content]
        item.preReview = (
            "结构检查 · "
            + f"识别到 {6 - len(missing)}/6 项要素。\n"
            + (
                "建议检查或补充：" + "、".join(missing)
                if missing
                else "六项要素均已出现，请继续核验论证和经费依据。"
            )
        )
        item.step = max(item.step, 3)
        if not any(t.status == "PENDING" for t in tasks):
            put(
                db,
                Task,
                userId=user.id,
                title="查看预评审报告并完善申报书",
                type="申报类",
                relatedUrl=url,
                systemGenerated=True,
            )
    elif action == "polish":
        item.polishedContent = (
            item.content
            + f"\n\n摘要建议稿\n本项目围绕“{item.title}”，拟针对{project.discipline}领域的核心问题开展研究。请结合前期基础补充可核验的研究目标、技术路线与评价指标。"
        )
        item.step = max(item.step, 4)
    elif action == "submit":
        available(project)
        check(bool(item.preReview), "请先完成当前版本的预评审")
        item.status, item.step = "SUBMITTED", 5
        for task in tasks:
            task.status = "COMPLETED"
    else:
        for task in tasks:
            task.status = "IGNORED"
        rec = db.scalar(select(Recommendation).filter_by(userId=user.id, projectId=id))
        if rec:
            rec.applied = False
        db.delete(item)
    audit(
        db,
        user,
        {
            "review": "生成预评审报告",
            "polish": "生成润色版本",
            "submit": "提交申报书",
            "remove": "删除草稿",
        }[action],
        item,
    )
    return {"ok": True} if action == "remove" else item


class OrderForm(BaseModel):
    consultantId: int
    serviceType: str = Field(min_length=2, max_length=80)
    title: str = Field(min_length=2, max_length=255)
    description: str = Field(min_length=5, max_length=10000)
    projectId: int | None = None


def create_order(db, researcher, consultant, service_type, req):
    order = put(
        db,
        Order,
        orderNo="ORD-" + uuid4().hex[:20],
        researcherId=researcher,
        consultantId=consultant,
        amount=req.budget,
        serviceType=service_type,
        requirementId=req.id,
    )
    req.status = "ORDERED"
    thread = open_conversation(db, researcher, consultant)
    put(
        db,
        Message,
        conversationId=thread.id,
        senderId=researcher,
        type="ORDER",
        content=f"咨询需求：{req.title}\n{req.description}",
    )
    thread.lastMessageAt = now()
    return order


@router.post("/orders")
def place_order(body: OrderForm, db: DB, user: Researcher):
    consultant = must_approved(db, body.consultantId)
    prices = (consultant.profile or {}).get("packages", PACKAGES)
    check(body.serviceType in prices, "请选择有效服务套餐", 422)
    if body.projectId:
        one(db, Project, Project.id == body.projectId)
    req = put(
        db,
        Requirement,
        researcherId=user.id,
        consultantId=consultant.id,
        projectId=body.projectId,
        title=body.title,
        description=body.description,
        budget=prices[body.serviceType],
    )
    order = create_order(db, user.id, consultant.id, body.serviceType, req)
    audit(db, user, "创建咨询订单", order)
    notify(db, consultant.id, "收到新的咨询需求", req.title, "/consultant/dashboard")
    return order


@router.get("/orders")
def orders(db: DB, user: Member):
    predicate = Order.consultantId if user.role == "CONSULTANT" else Order.researcherId
    orders = rows(db, Order, predicate == user.id)
    ids = [o.id for o in orders]
    req_ids = [o.requirementId for o in orders]
    result = {
        "orders": orders,
        "services": rows(db, Service, Service.orderId.in_(ids)),
        "requirements": rows(db, Requirement, Requirement.id.in_(req_ids)),
    }
    if user.role == "CONSULTANT":
        result["leads"] = rows(
            db, Requirement, Requirement.consultantId == user.id, Requirement.status == "OPEN"
        )
    return result


@router.post("/leads/{id}/{action}")
def lead_action(id: int, action: Literal["accept", "ignore"], db: DB, user: Consultant):
    req = one(db, Requirement, Requirement.id == id, Requirement.consultantId == user.id, lock=True)
    check(req.status == "OPEN", "线索已处理")
    if action == "accept":
        must_approved(db, user.id)
        order = create_order(db, req.researcherId, user.id, req.title[:80], req)
        notify(db, req.researcherId, "咨询师已接受需求", req.title, "/researcher/orders")
        audit(db, user, "接受线索", order)
        return order
    req.status = "CLOSED"
    audit(db, user, "关闭线索", req)
    return req


def owned_order(db, user, id, lock=False):
    return one(
        db,
        Order,
        Order.id == id,
        (Order.researcherId if user.role == "RESEARCHER" else Order.consultantId) == user.id,
        lock=lock,
    )


@router.get("/orders/{id}")
def timeline(id: int, db: DB, user: Member):
    order = owned_order(db, user, id)
    service = db.scalar(select(Service).filter_by(orderId=id))
    thread = db.scalar(
        select(Conversation).filter_by(researcherId=order.researcherId, consultantId=order.consultantId)
    )
    return {
        "order": order,
        "service": service,
        "requirement": db.get(Requirement, order.requirementId),
        "conversationId": thread.id if thread else None,
        "activities": (
            list(reversed(rows(db, Activity, Activity.projectId == service.id))) if service else []
        ),
    }


class WorkForm(BaseModel):
    content: str = Field(default="", max_length=4000)
    progress: int = Field(default=0, ge=0, le=100)
    rating: int = Field(default=5, ge=1, le=5)
    activityId: int | None = None


@router.post("/orders/{id}/{action}")
def advance_order(
    id: int,
    action: Literal[
        "pay",
        "cancel",
        "start",
        "progress",
        "material",
        "provide",
        "deliver",
        "revise",
        "accept",
        "evaluate",
    ],
    body: WorkForm,
    db: DB,
    user: Member,
):
    order = owned_order(db, user, id, True)
    by_consultant = action in ("start", "progress", "material", "deliver")
    check((user.role == "CONSULTANT") == by_consultant, "此操作仅限订单双方的对应角色", 403)
    start_status = {
        "pay": "PENDING_PAYMENT",
        "cancel": "PENDING_PAYMENT",
        "start": "PAID",
        "progress": "IN_SERVICE",
        "material": "IN_SERVICE",
        "provide": "IN_SERVICE",
        "deliver": "IN_SERVICE",
        "revise": "DELIVERED",
        "accept": "DELIVERED",
        "evaluate": "COMPLETED",
    }
    if action == "pay" and order.status in ("PAID", "IN_SERVICE", "DELIVERED", "COMPLETED"):
        return order
    check(order.status == start_status[action], "订单状态已变化，请刷新")
    if action in ("material", "provide", "deliver", "revise", "evaluate"):
        check(len(body.content.strip()) >= (2 if action == "evaluate" else 5), "请填写完整说明", 422)
    service = db.scalar(select(Service).filter_by(orderId=id))
    title = {
        "pay": "订单已支付",
        "cancel": "取消订单",
        "start": "咨询师已接单",
        "progress": "更新服务进度",
        "material": "请求补充资料",
        "provide": "已补充资料",
        "deliver": "交付服务成果",
        "revise": "申请修改交付",
        "accept": "验收通过",
        "evaluate": "评价服务",
    }[action]
    kind = {
        "pay": "ORDER_PAID",
        "start": "STARTED",
        "progress": "PROGRESS",
        "material": "MATERIAL_REQUEST",
        "provide": "MATERIAL_PROVIDED",
        "deliver": "DELIVERED",
        "revise": "CHANGE_REQUEST",
        "accept": "ACCEPTED",
        "evaluate": "EVALUATED",
    }.get(action)
    if action == "pay":
        order.status, order.paidAt = "PAID", now()
        service = put(
            db,
            Service,
            orderId=id,
            projectName=order.serviceType + "｜" + order.orderNo,
            researcherId=order.researcherId,
            consultantId=order.consultantId,
            deadline=now() + timedelta(days=14),
        )
    elif action == "cancel":
        order.status = "CANCELLED"
        if order.requirementId:
            one(db, Requirement, Requirement.id == order.requirementId).status = "CLOSED"
    elif action == "start":
        must_approved(db, user.id)
        order.status, service.status = "IN_SERVICE", "IN_PROGRESS"
    elif action == "progress":
        service.progress = body.progress
    elif action == "provide":
        activity = one(
            db,
            Activity,
            Activity.projectId == service.id,
            Activity.id == body.activityId,
            Activity.status == "OPEN",
            Activity.kind == "MATERIAL_REQUEST",
            lock=True,
        )
        activity.status, activity.resolvedAt = "RESOLVED", now()
    elif action == "deliver":
        check(service.progress == 100, "请先更新项目进度至 100%")
        check(
            not rows(
                db,
                Activity,
                Activity.projectId == service.id,
                Activity.kind == "MATERIAL_REQUEST",
                Activity.status == "OPEN",
            ),
            "仍有未补充的资料",
        )
        order.status, order.deliverable, order.deliveredAt = "DELIVERED", body.content, now()
        service.status, service.deliverable = "DELIVERED", body.content
        for activity in rows(
            db,
            Activity,
            Activity.projectId == service.id,
            Activity.kind == "CHANGE_REQUEST",
            Activity.status == "OPEN",
        ):
            activity.status, activity.resolvedAt = "RESOLVED", now()
    elif action == "revise":
        order.status, service.status, service.progress = "IN_SERVICE", "IN_PROGRESS", 90
    elif action == "accept":
        order.status, service.status, order.acceptedAt = "COMPLETED", "COMPLETED", now()
    elif action == "evaluate":
        check(order.rating is None, "该订单已评价")
        order.review, order.rating = body.content, body.rating
    if service and kind:
        activity = put(
            db,
            Activity,
            projectId=service.id,
            actorId=user.id,
            kind=kind,
            title=title,
            content=body.content or f"{order.orderNo} · {title}",
            status="OPEN" if action in ("material", "revise") else "INFO",
        )
    destination = order.researcherId if by_consultant else order.consultantId
    researcher_url = f"/researcher/orders?order={id}"
    consultant_url = f"/consultant/console?project={service.id}" if service else "/consultant/dashboard"
    url = researcher_url if by_consultant else consultant_url
    notify(db, destination, title, body.content or order.orderNo, url)
    task_types = {"pay": "项目类", "material": "协同类", "deliver": "验收类", "revise": "协同类"}
    if action in task_types:
        suffix = f" · 材料 {activity.id}" if action == "material" else ""
        put(
            db,
            Task,
            userId=destination,
            type=task_types[action],
            title=f"{title} · {order.orderNo}{suffix}",
            priority="HIGH",
            relatedUrl=url,
            systemGenerated=True,
        )
    close_types = {
        "start": "项目类",
        "provide": "协同类",
        "accept": "验收类",
        "revise": "验收类",
        "deliver": "协同类",
    }
    if action in close_types:
        for task in rows(
            db,
            Task,
            Task.userId == user.id,
            Task.type == close_types[action],
            Task.relatedUrl == (consultant_url if by_consultant else researcher_url),
        ):
            if (
                action != "provide"
                or task.title.endswith(f"材料 {body.activityId}")
                or " · 材料 " not in task.title
            ):
                task.status = "IGNORED" if action == "revise" else "COMPLETED"
    audit(db, user, title, order)
    return order
