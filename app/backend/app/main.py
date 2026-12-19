import logging
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from . import auth, domain
from .core import Activity, User, get_db, require_roles
from .settings import ADMIN_ROLE, TITLE

app = FastAPI(title=TITLE, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
logger = logging.getLogger(__name__)


@app.middleware("http")
async def transaction(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method not in {"GET", "HEAD", "OPTIONS"} and origin:
        if urlsplit(origin).netloc.lower() != request.headers.get("host", "").lower():
            return JSONResponse({"detail": "请求来源与平台不一致"}, status_code=403)
    request.state.db = None
    try:
        response = await call_next(request)
        db = request.state.db
        if db is not None:
            await run_in_threadpool(db.commit if response.status_code < 400 else db.rollback)
        return response
    except IntegrityError:
        return JSONResponse({"detail": "记录已存在或数据关联冲突"}, status_code=409)
    except (OperationalError, RedisError):
        logger.exception("数据库或会话服务连接异常")
        return JSONResponse({"detail": "数据或会话服务暂不可用"}, status_code=503)
    finally:
        if request.state.db is not None:
            await run_in_threadpool(request.state.db.close)


@app.get("/api/health", tags=["运行状态"])
def health():
    return {"status": "ok", "service": TITLE}


@app.get("/api/system/activity", tags=["运行状态"])
def activity(
    limit: int = 50, db: Session = Depends(get_db), user: User = Depends(require_roles(ADMIN_ROLE))
):
    rows = db.scalars(
        select(Activity)
        .order_by(Activity.occurred_at.desc(), Activity.id)
        .limit(min(200, max(1, limit)))
    )
    return [
        {"id": row.id, "topic": row.topic, "occurredAt": row.occurred_at, "recordedAt": row.recorded_at}
        for row in rows
    ]


app.include_router(auth.router, prefix="/api")
app.include_router(domain.router, prefix="/api")
