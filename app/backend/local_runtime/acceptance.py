"""第 7 节 验收：从外部入口验证门户、深链接、会话、异步事件与权限边界。

用法（在 backend 目录、虚拟环境内）：

    python -m local_runtime.acceptance --base http://127.0.0.1:8080

管理员 / 科研账号默认取 ``DEMO_PASSWORD``（seed-demo 写入的密码），
也可用 ``--admin-password``、``--researcher-password`` 指定。
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import Activity, COOKIE, Outbox, User, engine
from app.domain.models import Draft, Order, Project

RESULTS = []


def record(name, ok, detail=""):
    RESULTS.append({"name": name, "ok": bool(ok), "detail": str(detail)})
    print(("通过  " if ok else "失败  ") + name + (f"  [{detail}]" if detail else ""))
    return ok


def check(name, condition, detail=""):
    return record(name, condition, detail)


def wait_event(user_id, started, timeout=30):
    """等待本次登录写入的 account.login 事件被转发并落库。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        with Session(engine()) as db:
            events = db.scalars(
                select(Outbox)
                .where(Outbox.topic == "account.login")
                .order_by(Outbox.created_at.desc())
                .limit(50)
            ).all()
            for event in events:
                payload = event.payload or {}
                if str(payload.get("user_id")) != str(user_id):
                    continue
                occurred = event.created_at
                if occurred.tzinfo is None:
                    occurred = occurred.replace(tzinfo=timezone.utc)
                if occurred < started:
                    continue
                if event.published_at is None:
                    continue
                if db.get(Activity, event.id) is None:
                    continue
                return event.id
        time.sleep(1)
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default=os.getenv("BASE", "http://127.0.0.1:8080"))
    parser.add_argument("--admin", default=os.getenv("ACCEPT_ADMIN", "admin"))
    parser.add_argument("--admin-password", default=os.getenv("ACCEPT_ADMIN_PASSWORD", ""))
    parser.add_argument("--researcher", default=os.getenv("ACCEPT_RESEARCHER", "researcher"))
    parser.add_argument(
        "--researcher-password", default=os.getenv("ACCEPT_RESEARCHER_PASSWORD", "")
    )
    parser.add_argument("--json", default="")
    parser.add_argument("--insecure", action="store_true", help="允许自签名证书")
    args = parser.parse_args()

    demo_password = os.getenv("DEMO_PASSWORD", "")
    admin_password = args.admin_password or demo_password
    researcher_password = args.researcher_password or demo_password
    if not admin_password:
        print("缺少管理员密码：请设置 DEMO_PASSWORD 或传 --admin-password", file=sys.stderr)
        return 2

    verify = not args.insecure
    with httpx.Client(base_url=args.base, timeout=20, verify=verify, follow_redirects=False) as client:
        health = client.get("/api/health")
        check(
            "健康端点 /api/health",
            health.status_code == 200 and health.json().get("status") == "ok",
            health.text.strip()[:80],
        )

        portal = client.get("/api/portal")
        portal_keys = set(portal.json()) if portal.status_code == 200 else set()
        check(
            "门户接口 /api/portal 含 projects/policies/announcements/consultants",
            portal.status_code == 200
            and {"projects", "policies", "announcements", "consultants"} <= portal_keys,
            f"{portal.status_code} 键={sorted(portal_keys)}",
        )

        deep = client.get("/researcher/home")
        check(
            "前端深链接 /researcher/home 返回 200 text/html",
            deep.status_code == 200 and "text/html" in deep.headers.get("content-type", ""),
            f"{deep.status_code} {deep.headers.get('content-type', '')}",
        )

        anonymous = client.get("/api/auth/me")
        check("未登录会话 /api/auth/me 返回 401", anonymous.status_code == 401, anonymous.status_code)

        docs = client.get("/api/docs")
        spec = client.get("/api/openapi.json")
        check(
            "接口文档 /api/docs 与 /api/openapi.json",
            docs.status_code == 200 and spec.status_code == 200 and bool(spec.json().get("paths")),
            f"{docs.status_code}/{spec.status_code}",
        )

        cross_origin = client.post(
            "/api/auth/login",
            json={"username": args.admin, "password": "x" * 10},
            headers={"Origin": "https://attacker.example"},
        )
        check(
            "跨站来源写请求被拒绝（Origin 校验）",
            cross_origin.status_code == 403,
            cross_origin.status_code,
        )

        started = datetime.now(timezone.utc)
        login = client.post(
            "/api/auth/login", json={"username": args.admin, "password": admin_password}
        )
        body = login.json() if login.status_code == 200 else {}
        check(
            "管理员登录",
            login.status_code == 200 and body.get("role") == "ADMIN",
            f"{login.status_code} role={body.get('role')}",
        )
        check(
            "登录后下发平台会话 Cookie innovation_session",
            COOKIE in client.cookies,
            COOKIE if COOKIE in client.cookies else "缺失",
        )
        me = client.get("/api/auth/me")
        check(
            "会话读取 /api/auth/me",
            me.status_code == 200 and me.json().get("username") == args.admin,
            me.status_code,
        )
        activity = client.get("/api/system/activity?limit=5")
        check(
            "管理端异步活动记录可读 /api/system/activity",
            activity.status_code == 200 and isinstance(activity.json(), list),
            f"{activity.status_code} 条数={len(activity.json()) if activity.status_code == 200 else 0}",
        )

        governance = client.get("/api/manage/governance")
        stats = governance.json() if governance.status_code == 200 else []
        check(
            "业务实体统计 /api/manage/governance",
            governance.status_code == 200 and len(stats) >= 20,
            f"{governance.status_code} 实体={len(stats)}",
        )

        overview = client.get("/api/manage/overview?days=7")
        check("管理看板 /api/manage/overview", overview.status_code == 200, overview.status_code)

        logout = client.post("/api/auth/logout")
        check("退出登录", logout.status_code == 200, logout.status_code)
        check(
            "退出后会话失效",
            client.get("/api/auth/me").status_code == 401,
            client.get("/api/auth/me").status_code,
        )

        researcher_login = client.post(
            "/api/auth/login",
            json={"username": args.researcher, "password": researcher_password},
        )
        check(
            "科研账号登录",
            researcher_login.status_code == 200,
            f"{researcher_login.status_code} {researcher_login.text[:80]}",
        )
        forbidden = client.get("/api/manage/governance")
        check(
            "普通科研账号访问治理接口返回 403",
            forbidden.status_code == 403,
            forbidden.status_code,
        )
        home = client.get("/api/projects")
        check("科研工作台数据 /api/projects", home.status_code == 200, home.status_code)
        client.post("/api/auth/logout")

        event_id = wait_event(body.get("id"), started, timeout=30)
        check(
            "登录事件完成发布与消费（outbox → activity）",
            bool(event_id),
            event_id or "30 秒内未找到已消费事件",
        )

    with Session(engine()) as db:
        counts = {
            "项目": db.scalar(select(func.count()).select_from(Project)),
            "申报书": db.scalar(select(func.count()).select_from(Draft)),
            "订单": db.scalar(select(func.count()).select_from(Order)),
            "用户": db.scalar(select(func.count()).select_from(User)),
        }
    print("业务数据：" + "，".join(f"{k} {v}" for k, v in counts.items()))

    passed = sum(1 for item in RESULTS if item["ok"])
    print(f"\n验收结果：{passed}/{len(RESULTS)} 项通过")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as stream:
            json.dump(
                {
                    "base": args.base,
                    "checkedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
                    "passed": passed,
                    "total": len(RESULTS),
                    "counts": counts,
                    "checks": RESULTS,
                },
                stream,
                ensure_ascii=False,
                indent=2,
            )
        print("明细已写入 " + args.json)
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
