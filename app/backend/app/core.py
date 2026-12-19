"""Database transactions, Redis sessions and durable events shared by the API and worker."""

import hashlib
import os
import secrets
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import redis
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, Request
from sqlalchemy import JSON, DateTime, Index, Integer, String, create_engine, event, inspect, select
from sqlalchemy.ext.mutable import MutableDict
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from .settings import APP_ID

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
COOKIE = f"{APP_ID}_session"
SESSION_SECONDS = 60 * 60 * 24 * 7


def utcnow():
    return datetime.now(timezone.utc)


def setting(key):
    value = os.getenv(key)
    if not value:
        raise RuntimeError(f"请配置环境变量 {key}")
    return value


@lru_cache
def engine():
    url = setting("DATABASE_URL")
    return create_engine(url, pool_pre_ping=True)


@lru_cache
def cache():
    return redis.Redis.from_url(
        setting("REDIS_URL"), decode_responses=True, socket_connect_timeout=3, socket_timeout=3
    )


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(128), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(40), index=True)
    status: Mapped[str] = mapped_column(String(20), default="active")
    password_hash: Mapped[str] = mapped_column(String(220))
    profile: Mapped[dict] = mapped_column(MutableDict.as_mutable(JSON), default=dict)
    session_epoch: Mapped[int] = mapped_column(Integer, default=1)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


@event.listens_for(User, "before_update")
def revoke_on_account_change(mapper, connection, user):
    changes = inspect(user).attrs
    if changes.password_hash.history.has_changes() or changes.status.history.has_changes():
        user.session_epoch += 1
        if user.status.lower() == "active":
            user.failed_attempts = 0
            user.locked_until = None


# Optional phone numbers must also identify a single login principal.
Index(
    "uq_users_login_phone",
    User.profile["phone"].as_string(),
    unique=True,
    postgresql_where=User.profile["phone"].as_string() != "",
    sqlite_where=User.profile["phone"].as_string() != "",
)


class Outbox(Base):
    __tablename__ = "event_outbox"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    topic: Mapped[str] = mapped_column(String(160), index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class Activity(Base):
    __tablename__ = "event_activity"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    topic: Mapped[str] = mapped_column(String(160), index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


def emit(db: Session, topic: str, payload: dict):
    event = Outbox(id=secrets.token_hex(16), topic=topic, payload=payload)
    db.add(event)
    return event


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 << 20)
    return f"scrypt1${salt.hex()}${key.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, salt, value = encoded.split("$")
        if scheme != "scrypt1":
            return False
        key = hashlib.scrypt(
            password.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=1, maxmem=64 << 20
        )
        return secrets.compare_digest(key, bytes.fromhex(value))
    except ValueError:
        return False


def ensure_user(db: Session, username: str, password: str, name: str, role: str, **profile) -> User:
    user = db.scalar(select(User).where(User.username == username))
    if user is None:
        user = User(
            username=username,
            password_hash=hash_password(password),
            name=name,
            role=role,
            profile=profile,
            status="active",
        )
        db.add(user)
        db.flush()
    return user


def get_db(request: Request) -> Session:
    # The HTTP middleware commits before transmitting response headers.
    if request.state.db is None:
        request.state.db = Session(engine(), expire_on_commit=False)
    return request.state.db


def redis_key(group, value):
    return f"{APP_ID}:{group}:{hashlib.sha256(value.encode()).hexdigest()}"


def optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    record = cache().get(redis_key("session", token))
    if not record:
        return None
    user_id, _, epoch = record.partition(":")
    if not user_id.isdigit():
        return None
    user = db.get(User, int(user_id))
    return (
        user if user and str(user.session_epoch) == epoch and user.status.lower() == "active" else None
    )


def current_user(user: User | None = Depends(optional_user)) -> User:
    if not user:
        raise HTTPException(401, "请先登录")
    return user


def require_roles(*roles):
    def check(user: User = Depends(current_user)):
        if user.role not in roles:
            raise HTTPException(403, "当前角色没有此操作权限")
        return user

    return check


Index(
    "uq_users_contact_email",
    User.profile["email"].as_string(),
    unique=True,
    postgresql_where=User.profile["email"].as_string() != "",
    sqlite_where=User.profile["email"].as_string() != "",
)
