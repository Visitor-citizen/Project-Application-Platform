"""In-process coverage for authentication, transactions and RabbitMQ delivery boundaries."""

from types import SimpleNamespace
from unittest.mock import Mock

import fakeredis
import pytest
from fastapi.testclient import TestClient
from pika.exceptions import AMQPConnectionError
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import auth, core, worker
from app.core import Activity, Base, Outbox, User
from app.main import app
from app.settings import ADMIN_ROLE, DEFAULT_ROLE


@pytest.fixture
def platform(monkeypatch):
    db_engine = create_engine(
        "sqlite+pysqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(db_engine)
    cache = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr(core, "engine", lambda: db_engine)
    monkeypatch.setattr(core, "cache", lambda: cache)
    monkeypatch.setattr(worker, "engine", lambda: db_engine)
    monkeypatch.setenv("DEMO_CODES", "1")
    with TestClient(app, base_url="https://testserver") as http:
        yield http, db_engine, cache
    db_engine.dispose()


def registration(**kwargs):
    return {
        "name": "测试用户",
        "username": "account_test",
        "password": "test123456",
        "role": DEFAULT_ROLE,
        "profile": {
            "phone": "13900000001",
            "organization": "测试单位",
            "email": "account@example.test",
            "verified": "yes",
        },
        **kwargs,
    }


def test_authentication(platform):
    http, db_engine, cache = platform
    assert http.get("/api/auth/me").status_code == 401
    assert http.post("/api/auth/register", json=registration(role=ADMIN_ROLE)).status_code == 403
    res = http.post("/api/auth/register", json=registration())
    assert res.status_code == 201, res.text
    assert res.json()["profile"]["phone"] == "13900000001"
    assert "verified" not in res.json()["profile"]
    assert "password_hash" not in res.text
    assert "HttpOnly" in res.headers["set-cookie"]
    assert http.get("/api/auth/me").json()["username"] == "account_test"
    assert http.post("/api/auth/register", json=registration(username="another")).status_code == 409
    assert http.get("/api/system/activity").status_code == 403
    token = http.cookies.get(core.COOKIE)
    assert http.post("/api/auth/logout").status_code == 200
    assert not cache.exists(core.redis_key("session", token))
    assert (
        http.post(
            "/api/auth/login", json={"username": "13900000001", "password": "test123456"}
        ).status_code
        == 200
    )
    with Session(db_engine) as db, db.begin():
        db.scalar(select(User)).status = "disabled"
    assert http.get("/api/auth/me").status_code == 401
    with Session(db_engine) as db, db.begin():
        db.scalar(select(User)).status = "active"
    assert http.get("/api/auth/me").status_code == 401


def test_failure_count_and_origin(platform):
    http, db_engine, _ = platform
    assert (
        http.post(
            "/api/auth/register", json=registration(), headers={"Origin": "https://another.test"}
        ).status_code
        == 403
    )
    http.post("/api/auth/register", json=registration())
    for _ in range(5):
        assert (
            http.post(
                "/api/auth/login", json={"username": "account_test", "password": "wrong"}
            ).status_code
            == 401
        )
    assert http.post(
        "/api/auth/login", json={"username": "account_test", "password": "test123456"}
    ).status_code in (403, 429)
    with Session(db_engine) as db:
        assert db.scalar(select(User)).failed_attempts == 5
        assert db.scalar(select(Outbox).where(Outbox.topic == "account.locked"))


def test_verification_code_is_single_use(platform):
    http, _, _ = platform
    http.post("/api/auth/register", json=registration())
    http.post("/api/auth/logout")
    phone = {"phone": "13900000001"}
    first = http.post("/api/auth/code/request", json=phone)
    assert first.status_code == 200, first.text
    assert http.post("/api/auth/code/request", json=phone).status_code == 429
    code = {**phone, "code": first.json()["demoCode"]}
    assert http.post("/api/auth/code/login", json=code).status_code == 200
    assert http.post("/api/auth/code/login", json=code).status_code == 401


def test_failed_session_creation_rolls_back_signup(platform, monkeypatch):
    http, db_engine, _ = platform

    def fail(*args):
        raise core.redis.ConnectionError("unavailable")

    monkeypatch.setattr(auth, "issue_session", fail)
    assert http.post("/api/auth/register", json=registration()).status_code == 503
    with Session(db_engine) as db:
        assert db.scalar(select(func.count()).select_from(User)) == 0
        assert db.scalar(select(func.count()).select_from(Outbox)) == 0


def test_confirm_failure_and_duplicate_delivery(platform):
    _, db_engine, _ = platform
    with Session(db_engine) as db, db.begin():
        event_id = core.emit(db, "business.changed", {"record_id": 1}).id

    channel = Mock()
    channel.basic_publish.side_effect = AMQPConnectionError()
    with pytest.raises(AMQPConnectionError), Session(db_engine) as db, db.begin():
        worker.publish_batch(db, channel)
    with Session(db_engine) as db, db.begin():
        assert db.get(Outbox, event_id).published_at is None
        channel.basic_publish.side_effect = None
        assert worker.publish_batch(db, channel) == 1

    body = channel.basic_publish.call_args.kwargs["body"]
    channel.basic_get.side_effect = [
        (SimpleNamespace(delivery_tag=1), None, body),
        (SimpleNamespace(delivery_tag=2), None, body),
        (SimpleNamespace(delivery_tag=3), None, b"{}"),
        (None, None, None),
    ]
    assert worker.consume_batch(channel) == 3
    assert channel.basic_ack.call_count == 2
    channel.basic_reject.assert_called_once_with(3, requeue=False)
    with Session(db_engine) as db:
        assert db.scalar(select(func.count()).select_from(Activity)) == 1
        assert db.get(Activity, event_id).topic == "business.changed"


def test_oauth_callback_is_browser_bound_and_single_use(platform, monkeypatch):
    from urllib.parse import parse_qs, urlsplit

    http, _, _ = platform
    for key, value in {
        "KIMI_AUTH_URL": "https://auth.example.test",
        "KIMI_OPEN_URL": "https://open.example.test",
        "KIMI_CLIENT_ID": "test-client",
        "KIMI_CLIENT_SECRET": "test-value",
        "KIMI_REDIRECT_URI": "https://testserver/api/oauth/callback",
    }.items():
        monkeypatch.setenv(key, value)
    token_response = Mock()
    token_response.raise_for_status.return_value.json.return_value = {"access_token": "test-access"}
    profile_response = Mock()
    profile_response.raise_for_status.return_value.json.return_value = {
        "user_id": "provider-id",
        "name": "授权用户",
    }
    monkeypatch.setattr(auth.httpx, "post", lambda *args, **kwargs: token_response)
    monkeypatch.setattr(auth.httpx, "get", lambda *args, **kwargs: profile_response)

    redirect = http.get("/api/auth/oauth", follow_redirects=False)
    assert redirect.status_code == 302
    state = parse_qs(urlsplit(redirect.headers["location"]).query)["state"][0]
    assert http.get("/api/oauth/callback", params={"code": "abc", "state": "wrong"}).status_code == 400
    callback = {"code": "abc", "state": state}
    assert http.get("/api/oauth/callback", params=callback, follow_redirects=False).status_code == 303
    assert http.get("/api/auth/me").json()["role"] == DEFAULT_ROLE
    assert http.get("/api/oauth/callback", params=callback).status_code == 400
