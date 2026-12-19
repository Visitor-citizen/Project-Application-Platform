"""Relay committed events through RabbitMQ into an idempotent activity log."""

import json
import logging
import time

import pika
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .core import Activity, Outbox, engine, setting, utcnow
from .settings import APP_ID

QUEUE = f"{APP_ID}.activity"
DEAD_QUEUE = f"{QUEUE}.invalid"
log = logging.getLogger(__name__)


def publish_batch(db, channel):
    pending = db.scalars(
        select(Outbox)
        .where(Outbox.published_at.is_(None))
        .order_by(Outbox.created_at, Outbox.id)
        .limit(25)
        .with_for_update(skip_locked=True)
    ).all()
    for event in pending:
        channel.basic_publish(
            exchange="",
            routing_key=QUEUE,
            mandatory=True,
            properties=pika.BasicProperties(
                delivery_mode=2, message_id=event.id, content_type="application/json"
            ),
            body=json.dumps({"id": event.id, "topic": event.topic}).encode(),
        )
        event.published_at = utcnow()
    return len(pending)


def record_activity(db, event_id):
    # Serializing on the source row also handles simultaneous redelivery.
    event = db.scalar(select(Outbox).where(Outbox.id == event_id).with_for_update())
    if event is None:
        return False
    if db.get(Activity, event_id) is None:
        db.add(Activity(id=event_id, topic=event.topic, occurred_at=event.created_at))
    return True


def consume_batch(channel):
    count = 0
    for _ in range(50):
        method, _, body = channel.basic_get(QUEUE, auto_ack=False)
        if method is None:
            break
        count += 1
        try:
            envelope = json.loads(body)
            event_id = envelope.get("id") if isinstance(envelope, dict) else None
            if not isinstance(event_id, str) or len(event_id) != 32:
                raise ValueError("invalid event ID")
        except (ValueError, UnicodeError):
            channel.basic_reject(method.delivery_tag, requeue=False)
            continue
        with Session(engine()) as db, db.begin():
            valid = record_activity(db, event_id)
        if valid:
            channel.basic_ack(method.delivery_tag)
        else:
            channel.basic_reject(method.delivery_tag, requeue=False)
    return count


def run():
    params = pika.URLParameters(setting("RABBITMQ_URL"))
    params.blocked_connection_timeout = 15
    while True:
        connection = None
        try:
            connection = pika.BlockingConnection(params)
            channel = connection.channel()
            channel.queue_declare(DEAD_QUEUE, durable=True)
            channel.queue_declare(
                QUEUE,
                durable=True,
                arguments={
                    "x-dead-letter-exchange": "",
                    "x-dead-letter-routing-key": DEAD_QUEUE,
                },
            )
            channel.confirm_delivery()
            while True:
                with Session(engine()) as db, db.begin():
                    sent = publish_batch(db, channel)
                received = consume_batch(channel)
                connection.process_data_events(time_limit=0 if sent or received else 1)
        except (pika.exceptions.AMQPError, SQLAlchemyError, OSError):
            log.exception("事件处理暂时失败，稍后重试")
            time.sleep(3)
        finally:
            if connection and connection.is_open:
                connection.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
