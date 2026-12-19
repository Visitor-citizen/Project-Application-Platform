from typing import Annotated
from uuid import uuid4

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core import User, current_user, emit, get_db, require_roles
from .models import Audit, Notice

DB = Annotated[Session, Depends(get_db)]
Actor = Annotated[User, Depends(current_user)]
Researcher = Annotated[User, Depends(require_roles("RESEARCHER"))]
Consultant = Annotated[User, Depends(require_roles("CONSULTANT"))]
Admin = Annotated[User, Depends(require_roles("ADMIN"))]
Member = Annotated[User, Depends(require_roles("CONSULTANT", "RESEARCHER"))]


def check(condition, message="当前状态不支持此操作", status=409):
    if not condition:
        raise HTTPException(status, message)


def rows(db, model, *filters):
    return db.scalars(select(model).where(*filters).order_by(model.id.desc())).all()


def one(db, model, *filters, lock=False):
    query = select(model).where(*filters)
    if lock:
        query = query.with_for_update()
    result = db.scalar(query)
    check(result is not None, "记录不存在或无权访问", 404)
    return result


def put(db, model, **values):
    obj = model(**values)
    db.add(obj)
    db.flush()
    return obj


def audit(db, user, action, obj):
    uid = uuid4().hex
    resource = obj.__tablename__
    put(
        db,
        Audit,
        actorId=user.id,
        action=action,
        resource=resource,
        resourceId=str(obj.id),
        eventType=action,
        eventId=uid,
        traceId=uid,
    )
    emit(
        db,
        "innovation.activity",
        {
            "eventId": uid,
            "action": action,
            "resource": resource,
            "resourceId": obj.id,
            "actorId": user.id,
        },
    )


def notify(db, uid, title, content, url):
    return put(db, Notice, userId=uid, title=title, content=content, relatedUrl=url)


def must_approved(db, uid):
    user = one(db, User, User.id == uid, User.role == "CONSULTANT", User.status == "active")
    check((user.profile or {}).get("certStatus") == "APPROVED", "咨询师尚未通过资质审核", 403)
    return user


def safe_user(user, private=False):
    fields = (
        "organization",
        "title",
        "researchFields",
        "bio",
        "serviceOnline",
        "certStatus",
        "authStatus",
        "packages",
        "profileCompleteness",
    )
    attrs = {k: v for k, v in (user.profile or {}).items() if k in fields}
    if private:
        attrs["username"] = user.username
        phone = (user.profile or {}).get("phone") or ""
        attrs["phone"] = phone[:3] + "****" + phone[-4:] if len(phone) >= 7 else ""
    return {"id": user.id, "name": user.name, "role": user.role, "status": user.status, **attrs}
