import hashlib
import os
import re
import secrets
from datetime import timedelta, timezone
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import core
from .core import (
    COOKIE,
    SESSION_SECONDS,
    User,
    current_user,
    emit,
    ensure_user,
    get_db,
    redis_key,
    utcnow,
)
from .settings import APP_ID, DEFAULT_ROLE, REGISTER_ROLES

router = APIRouter(tags=["账户"])
PHONE = r"^1[0-9]{10}$"


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=256)


class Registration(Credentials):
    name: str = Field(min_length=2, max_length=100)
    role: str = DEFAULT_ROLE
    profile: dict[str, str] = Field(default_factory=dict)


class Phone(BaseModel):
    phone: str = Field(pattern=PHONE)


class Verification(Phone):
    code: str = Field(pattern=r"^[0-9]{6}$")


def public(user):
    return {key: getattr(user, key) for key in ("id", "username", "name", "role", "status", "profile")}


def secure_cookie():
    return os.getenv("COOKIE_SECURE", "true").lower() not in {"0", "false"}


def issue_session(user, response, request):
    old_token = request.cookies.get(COOKIE)
    token = secrets.token_urlsafe(32)
    with core.cache().pipeline(transaction=True) as pipe:
        if old_token:
            pipe.delete(redis_key("session", old_token))
        pipe.set(
            redis_key("session", token), f"{user.id}:{user.session_epoch}", ex=SESSION_SECONDS
        ).execute()
    response.set_cookie(
        COOKIE,
        token,
        max_age=SESSION_SECONDS,
        httponly=True,
        secure=secure_cookie(),
        samesite="lax",
        path="/",
    )


def check_active(user):
    if user.status.lower() != "active":
        raise HTTPException(403, "账号已停用或锁定，请联系管理员")
    if user.locked_until:
        limit = user.locked_until.replace(tzinfo=timezone.utc)
        if limit > utcnow():
            raise HTTPException(429, "尝试次数过多，请稍后登录")
        user.failed_attempts = 0
        user.locked_until = None


@router.get("/auth/me")
def me(user: User = Depends(current_user)):
    return public(user)


@router.post("/auth/register", status_code=201)
def register(data: Registration, response: Response, request: Request, db: Session = Depends(get_db)):
    name, username = data.name.strip(), data.username.strip()
    if data.role not in REGISTER_ROLES:
        raise HTTPException(403, "该角色由管理员分配")
    if len(name) < 2 or len(username) < 3 or username.startswith("oauth_"):
        raise HTTPException(422, "姓名至少两字，账号至少三位且不能使用保留前缀")
    if len(data.password) < 8:
        raise HTTPException(422, "密码至少八位")
    if APP_ID == "innovation" and not (
        re.search("[A-Za-z]", data.password) and re.search("[0-9]", data.password)
    ):
        raise HTTPException(422, "密码需包含字母和数字")
    profile = {
        k: v.strip()
        for k, v in data.profile.items()
        if k in ("phone", "email", "organization") and v.strip()
    }
    if any(len(v) > 254 for v in profile.values()):
        raise HTTPException(422, "注册资料过长")
    phone = profile.get("phone", "")
    if APP_ID in {"enterprise", "innovation"} and not phone:
        raise HTTPException(422, "请填写手机号")
    if APP_ID == "enterprise" and (
        len(profile.get("organization", "")) < 2 or not profile.get("email")
    ):
        raise HTTPException(422, "请填写所属单位和邮箱")
    if phone and not re.fullmatch(PHONE, phone):
        raise HTTPException(422, "请输入十一位手机号")
    if re.fullmatch(PHONE, username) and username != phone:
        raise HTTPException(422, "使用手机号作为账号时，请填写相同的手机号")
    if "email" in profile and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", profile["email"]):
        raise HTTPException(422, "邮箱格式有误")
    if "email" in profile:
        profile["email"] = profile["email"].lower()
    user = User(
        name=name,
        username=username,
        role=data.role,
        profile=profile,
        status="active",
        password_hash=core.hash_password(data.password),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "账号或联系信息已注册")
    emit(db, "account.registered", {"user_id": user.id, "role": user.role})
    issue_session(user, response, request)
    return public(user)


@router.post("/auth/login")
def login(data: Credentials, response: Response, request: Request, db: Session = Depends(get_db)):
    identifier = data.username.strip()
    condition = User.username == identifier
    if re.fullmatch(PHONE, identifier):
        condition = (User.profile["phone"].as_string() == identifier) | condition
    user = db.scalar(select(User).where(condition).with_for_update())
    if not user:
        raise HTTPException(401, "账号或密码错误")
    check_active(user)
    if not core.verify_password(data.password, user.password_hash):
        user.failed_attempts += 1
        if user.failed_attempts >= 5:
            if APP_ID == "innovation":
                user.status = "locked"
            else:
                user.locked_until = utcnow() + timedelta(minutes=30)
            emit(db, "account.locked", {"user_id": user.id})
        db.commit()  # Failed attempts must survive the error response.
        raise HTTPException(401, "账号或密码错误")
    user.failed_attempts = 0
    user.locked_until = None
    emit(db, "account.login", {"user_id": user.id})
    issue_session(user, response, request)
    return public(user)


@router.post("/auth/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get(COOKIE)
    if token:
        core.cache().delete(redis_key("session", token))
    response.delete_cookie(COOKIE, path="/", secure=secure_cookie(), httponly=True, samesite="lax")
    return {"ok": True}


@router.get("/auth/options")
def options():
    demo = os.getenv("DEMO_CODES") == "1"
    return {
        "oauth": all(
            os.getenv(k)
            for k in (
                "KIMI_AUTH_URL",
                "KIMI_OPEN_URL",
                "KIMI_CLIENT_ID",
                "KIMI_CLIENT_SECRET",
                "KIMI_REDIRECT_URI",
            )
        ),
        "code": demo or bool(os.getenv("SMS_GATEWAY_URL")),
        "demoCodes": demo,
    }


@router.post("/auth/code/request")
def request_code(data: Phone, db: Session = Depends(get_db)):
    opts = options()
    if not opts["code"]:
        raise HTTPException(503, "尚未配置短信服务")
    rc = core.cache()
    if not rc.set(redis_key("sms-limit", data.phone), "1", ex=60, nx=True):
        raise HTTPException(429, "请在一分钟后重试")
    user = db.scalar(select(User).where(User.profile["phone"].as_string() == data.phone))
    result = {"ok": True, "expiresIn": 300}
    if user and user.status.lower() == "active":
        code = f"{secrets.randbelow(10**6):06d}"
        key = redis_key("sms-code", data.phone)
        rc.set(key, code, ex=300)
        if opts["demoCodes"]:
            return {**result, "demoCode": code}
        try:
            headers = {}
            if os.getenv("SMS_GATEWAY_TOKEN"):
                headers["Authorization"] = f"Bearer {os.environ['SMS_GATEWAY_TOKEN']}"
            httpx.post(
                os.environ["SMS_GATEWAY_URL"],
                json={"phone": data.phone, "code": code},
                headers=headers,
                timeout=8,
            ).raise_for_status()
        except httpx.HTTPError:
            rc.delete(key)
            raise HTTPException(502, "短信暂时无法发送")
    return result


@router.post("/auth/code/login")
def code_login(data: Verification, request: Request, response: Response, db: Session = Depends(get_db)):
    value = core.cache().getdel(redis_key("sms-code", data.phone))
    if not value or not secrets.compare_digest(value, data.code):
        raise HTTPException(401, "验证码无效或已过期，请重新获取")
    user = db.scalar(
        select(User).where(User.profile["phone"].as_string() == data.phone).with_for_update()
    )
    if not user:
        raise HTTPException(401, "账号不可用")
    check_active(user)
    user.failed_attempts = 0
    emit(db, "account.login", {"user_id": user.id, "method": "sms"})
    issue_session(user, response, request)
    return public(user)


@router.get("/auth/oauth")
def authorize():
    if not options()["oauth"]:
        raise HTTPException(503, "尚未配置第三方登录")
    state = secrets.token_urlsafe(32)
    core.cache().set(redis_key("oauth-state", state), "1", ex=600)
    query = urlencode(
        {
            "client_id": os.environ["KIMI_CLIENT_ID"],
            "redirect_uri": os.environ["KIMI_REDIRECT_URI"],
            "scope": "profile",
            "response_type": "code",
            "state": state,
        }
    )
    response = RedirectResponse(
        f"{os.environ['KIMI_AUTH_URL'].rstrip('/')}/api/oauth/authorize?{query}", 302
    )
    response.set_cookie(
        f"{COOKIE}_oauth", state, max_age=600, httponly=True, secure=secure_cookie(), samesite="lax"
    )
    return response


@router.get("/oauth/callback")
def oauth_callback(request: Request, code: str, state: str, db: Session = Depends(get_db)):
    expected = request.cookies.get(f"{COOKIE}_oauth", "")
    if (
        not options()["oauth"]
        or not secrets.compare_digest(state.encode(), expected.encode())
        or not core.cache().getdel(redis_key("oauth-state", state))
    ):
        raise HTTPException(400, "无效的第三方登录请求")
    try:
        tokens = (
            httpx.post(
                os.environ["KIMI_AUTH_URL"].rstrip("/") + "/api/oauth/token",
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": os.environ["KIMI_REDIRECT_URI"],
                    "client_id": os.environ["KIMI_CLIENT_ID"],
                    "client_secret": os.environ["KIMI_CLIENT_SECRET"],
                },
                timeout=8,
            )
            .raise_for_status()
            .json()
        )
        info = (
            httpx.get(
                os.environ["KIMI_OPEN_URL"].rstrip("/") + "/v1/users/me/profile",
                headers={"Authorization": "Bearer " + tokens["access_token"]},
                timeout=8,
            )
            .raise_for_status()
            .json()
        )
        if not isinstance(info.get("user_id"), str) or not info["user_id"]:
            raise ValueError("missing provider subject")
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        raise HTTPException(502, "第三方授权失败")
    username = "oauth_" + hashlib.sha256(info["user_id"].encode()).hexdigest()
    user = ensure_user(
        db, username, secrets.token_urlsafe(48), str(info.get("name") or "平台用户")[:100], DEFAULT_ROLE
    )
    check_active(user)
    emit(db, "account.login", {"user_id": user.id, "method": "oauth"})
    response = RedirectResponse("/", 303)
    issue_session(user, response, request)
    response.delete_cookie(f"{COOKIE}_oauth")
    return response
