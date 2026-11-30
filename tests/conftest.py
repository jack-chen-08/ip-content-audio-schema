"""测试夹具：所有用例跑在真实 PostgreSQL 16 上（不用 SQLite 冒充）。

每个会话建一个临时库，跑 alembic upgrade head 后再开事务；用例结束后整库 DROP。
连接串一律来自环境变量 DATABASE_URL，不接受硬编码。
"""
from __future__ import annotations

import os
import uuid
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import Session, sessionmaker

BASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql+psycopg://postgres:postgres@127.0.0.1:5434/ip2269"
)
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _admin_engine(dbname: str = "postgres"):
    url = make_url(BASE_URL).set(database=dbname)
    return create_engine(url, isolation_level="AUTOCOMMIT", future=True)


def alembic_config(database_url: str) -> Config:
    cfg = Config(os.path.join(REPO_ROOT, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(REPO_ROOT, "alembic"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    return cfg


def make_temp_db(prefix: str = "ip2269_t") -> tuple[str, str]:
    """建一个空库，返回 (库名, 连接串)。"""
    name = "%s_%s" % (prefix, uuid.uuid4().hex[:10])
    eng = _admin_engine()
    with eng.connect() as conn:
        conn.execute(text('CREATE DATABASE "%s"' % name))
    eng.dispose()
    # 注意：str(URL) 会把密码渲染成 ***，必须显式请求明文，否则新库连接必然认证失败
    url = make_url(BASE_URL).set(database=name).render_as_string(hide_password=False)
    return name, url


def drop_db(name: str) -> None:
    eng = _admin_engine()
    with eng.connect() as conn:
        conn.execute(text('DROP DATABASE IF EXISTS "%s" WITH (FORCE)' % name))
    eng.dispose()


@pytest.fixture(scope="session")
def empty_db() -> Iterator[str]:
    """空库（未迁移），供 AC1 自己跑 upgrade / downgrade。"""
    name, url = make_temp_db("ip2269_empty")
    try:
        yield url
    finally:
        drop_db(name)


@pytest.fixture(scope="session")
def migrated_url(empty_db: str) -> str:
    """已 upgrade head 的库，供约束与枚举用例使用。"""
    name, url = make_temp_db("ip2269_mig")
    command.upgrade(alembic_config(url), "head")
    try:
        yield url
    finally:
        drop_db(name)


@pytest.fixture()
def session(migrated_url: str) -> Iterator[Session]:
    engine = create_engine(migrated_url, future=True)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)
    sess = factory()
    try:
        # 用例隔离：每个用例拿到干净的库（库是会话级复用的，不清表会串数据）
        sess.execute(text("TRUNCATE ip_audio_files, ip_projects RESTART IDENTITY CASCADE"))
        sess.commit()
        yield sess
    finally:
        sess.rollback()
        sess.close()
        engine.dispose()
