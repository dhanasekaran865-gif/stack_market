from __future__ import annotations

from typing import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


def _make_engine(url: str):
    is_sqlite = url.startswith("sqlite")
    connect_args = {"check_same_thread": False, "timeout": 30} if is_sqlite else {}
    engine = create_engine(
        url,
        connect_args=connect_args,
        pool_pre_ping=not is_sqlite,
        future=True,
    )
    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA busy_timeout=30000;")
            cursor.close()
    return engine


settings = get_settings()
engine = _make_engine(settings.DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

demo_engine = _make_engine(settings.DEMO_DATABASE_URL)
DemoSessionLocal = sessionmaker(bind=demo_engine, autoflush=False, autocommit=False, expire_on_commit=False)


def _ensure_sqlite_migrations(target_engine) -> None:
    if target_engine.dialect.name != "sqlite":
        return
    with target_engine.connect() as conn:
        cols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(admins)").fetchall()]
        if "assigned_group_id" not in cols:
            conn.exec_driver_sql("ALTER TABLE admins ADD COLUMN assigned_group_id INTEGER REFERENCES groups(id)")
            conn.commit()


def init_db(target_engine=None) -> None:
    from app import models  # noqa: F401
    eng = target_engine or engine
    Base.metadata.create_all(bind=eng)
    _ensure_sqlite_migrations(eng)


def init_demo_db() -> None:
    from app import models  # noqa: F401
    Base.metadata.create_all(bind=demo_engine)
    _ensure_sqlite_migrations(demo_engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_demo_db() -> Generator[Session, None, None]:
    db = DemoSessionLocal()
    try:
        yield db
    finally:
        db.close()
