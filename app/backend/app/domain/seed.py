import json
import os
import re
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select, text
from ..core import User, ensure_user
from . import models as m

TABLES = {
    "grantProjects": m.Project,
    "recommendations": m.Recommendation,
    "tasks": m.Task,
    "achievements": m.Achievement,
    "dataAssets": m.Asset,
    "announcements": m.Announcement,
    "policies": m.Policy,
    "qaSessions": m.QuestionSession,
    "qaMessages": m.Answer,
    "requirements": m.Requirement,
    "orders": m.Order,
    "serviceProjects": m.Service,
    "serviceActivities": m.Activity,
    "conversations": m.Conversation,
    "messages": m.Message,
    "drafts": m.Draft,
    "configs": m.Config,
    "alerts": m.Alert,
    "notifications": m.Notice,
    "auditLogs": m.Audit,
}


def seed(db):
    marker = "fixtures.innovation.v1"
    if db.scalar(select(m.Config).where(m.Config.configKey == marker)):
        return
    if any(db.scalar(select(model.id).limit(1)) is not None for model in TABLES.values()):
        raise ValueError("演示数据仅可写入空业务库，已有业务记录。")
    fixtures = json.loads(Path(__file__).with_name("fixtures.json").read_text())
    users = {}
    for raw in fixtures.pop("users"):
        profile = dict(raw)
        old_id, login, name, role = (profile.pop(k) for k in ("id", "account", "name", "businessRole"))
        status = profile.pop("status", "ACTIVE").lower()
        if db.scalar(select(User).where(User.username == login)):
            raise ValueError(f"演示账号 {login} 已存在，请使用独立空库初始化演示场景。")
        user = ensure_user(db, login, os.environ["DEMO_PASSWORD"], name, role, **profile)
        user.status = status
        users[old_id] = user.id
    base = m.now()
    for name, model in TABLES.items():
        for raw in fixtures[name]:
            values = dict(raw)
            for key, value in raw.items():
                if (
                    key
                    in (
                        "researcherId",
                        "ownerId",
                        "userId",
                        "consultantId",
                        "actorId",
                        "senderId",
                        "authorizedConsultantId",
                    )
                    and value is not None
                ):
                    values[key] = users[value]
                elif isinstance(value, str) and (
                    match := re.fullmatch(r"(days|hours)\((-?\d+)\)", value)
                ):
                    values[key] = base + timedelta(**{match[1]: int(match[2])})
                elif key == "configKey" and value.startswith("consultant.package."):
                    values[key] = f"consultant.package.{users[int(value.rsplit('.', 1)[1])]}"
            db.add(model(**values))
        db.flush()
        if db.get_bind().dialect.name == "postgresql":
            # Fixtures preserve original route IDs. Advance each database-managed sequence.
            tab = model.__tablename__
            db.execute(
                text(f"SELECT setval(pg_get_serial_sequence('{tab}', 'id'), MAX(id)) FROM {tab}")
            )
    db.add(m.Config(configKey=marker, configValue="1", description="演示数据版本"))
