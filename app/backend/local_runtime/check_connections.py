"""第 3 节 连通性检查：PostgreSQL、Redis、事件转发三条真实链路。

服务器版本用 pika 连 RabbitMQ；本机用 ``local_runtime.relay`` 验证 outbox → activity
链路（写一条探针事件、转发、核对活动记录、清理）。业务表尚未创建时（首次部署的
第 3 步早于第 4 步 init-db），事件转发检查会提示在第 4 步之后复核。
"""

import secrets

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import Activity, Outbox, cache, engine, setting
from local_runtime.relay import relay_batch


def main() -> None:
    with engine().connect() as db:
        database, account = db.execute(text("select current_database(), current_user")).one()
    print("PostgreSQL", (database, account))

    print("Redis PING", bool(cache().ping()))

    try:
        probe = Outbox(id=secrets.token_hex(16), topic="system.probe", payload={"probe": True})
        with Session(engine()) as db, db.begin():
            db.add(probe)
        with Session(engine()) as db, db.begin():
            relay_batch(db)
        with Session(engine()) as db:
            delivered = db.get(Activity, probe.id) is not None
            published = db.get(Outbox, probe.id).published_at is not None
        print("事件转发", delivered and published)
        with Session(engine()) as db, db.begin():
            for model in (Activity, Outbox):
                row = db.get(model, probe.id)
                if row:
                    db.delete(row)
    except Exception as exc:  # noqa: BLE001 - 首次部署时表尚未创建
        print("事件转发 待初始化（先执行 init-db）：" + type(exc).__name__)

    print("RABBITMQ_URL 已保留（服务器部署时改用 app.worker）：", setting("RABBITMQ_URL"))


if __name__ == "__main__":
    main()
