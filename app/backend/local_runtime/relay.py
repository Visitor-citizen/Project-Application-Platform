"""本机事件转发：在 RabbitMQ 缺位时保持 outbox → 活动日志的可靠语义。

与 ``app.worker`` 的差别只在传输层：
``app.worker`` 先 ``basic_publish`` 到 ``innovation.activity`` 队列并等待确认，
再由消费者按事件 ID 幂等写入 ``event_activity``；本机直接用同一个数据库事务
完成“发布确认”（``published_at``）与“消费落库”（``event_activity``），
因此断点续跑、重复投递去重、审计可查等行为与服务器一致。
"""

import logging
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import Activity, Outbox, engine, utcnow
from app.settings import APP_ID

BATCH = 25
IDLE_INTERVAL = 1.0
BUSY_INTERVAL = 0.2
QUEUE = f"{APP_ID}.activity"
log = logging.getLogger("local.relay")


def relay_batch(db: Session) -> int:
    """发布并消费一批待处理事件，返回处理条数。"""
    pending = db.scalars(
        select(Outbox)
        .where(Outbox.published_at.is_(None))
        .order_by(Outbox.created_at, Outbox.id)
        .limit(BATCH)
        .with_for_update(skip_locked=True)
    ).all()
    for event in pending:
        if db.get(Activity, event.id) is None:
            db.add(Activity(id=event.id, topic=event.topic, occurred_at=event.created_at))
        event.published_at = utcnow()
    return len(pending)


def run() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    log.info("本机事件转发已启动：outbox → %s → event_activity", QUEUE)
    while True:
        try:
            with Session(engine()) as db, db.begin():
                count = relay_batch(db)
        except Exception:  # noqa: BLE001 - 与 app.worker 一致：失败后重试，不退出进程
            log.exception("事件转发暂时失败，3 秒后重试")
            time.sleep(3)
            continue
        if count:
            log.info("已转发并落库 %s 条事件", count)
        time.sleep(BUSY_INTERVAL if count else IDLE_INTERVAL)


if __name__ == "__main__":
    run()
