"""数据库引擎、会话工厂与初始化。

- get_session 是 FastAPI 依赖（async generator yield），不会进 OpenAPI 契约
- init_db 必须幂等：uvicorn --reload 每次代码改动都会重跑 lifespan
- 无种子数据：users（注册是唯一建号入口）、constants（业务数据全走接口）
- SQLite 专属 pragma 挂在 connect 事件上，且只对 sqlite 方言注册，
  切 PostgreSQL（asyncpg）时此分支不会生效
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from . import config
from .models import Base

engine = create_async_engine(config.DATABASE_URL)

# expire_on_commit=False：commit 之后仍可读 ORM 属性构造响应，
# 否则响应阶段访问属性会抛 DetachedInstanceError
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


@event.listens_for(engine.sync_engine, "connect")
def _sqlite_pragma(dbapi_conn, _):
    """SQLite 连接初始化：WAL 提升并发读写，busy_timeout 缓解写锁等待。"""
    if engine.dialect.name != "sqlite":
        return
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI 依赖：每请求一个会话，请求结束自动关闭。"""
    async with SessionLocal() as session:
        yield session


@asynccontextmanager
async def lifespan(_):
    # aiosqlite 不会自建父目录，先保证 data/ 存在
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    await init_db()
    yield
    await engine.dispose()


async def init_db() -> None:
    """建表（幂等：表已存在跳过）。无播种，见模块 docstring。"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
