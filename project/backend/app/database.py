"""SQLAlchemy engine, session and ORM tables for telemetry and evaluation.

MySQL is the intended store. If MySQL cannot be reached and ALLOW_SQLITE_FALLBACK is true,
a local SQLite file is used instead so the application keeps working; /api/health reports
which backend is active, and evaluation runs record it, so results are never silently mixed.
"""
from __future__ import annotations

import datetime as dt
import logging
import threading
from contextlib import contextmanager
from typing import Any, Dict, Iterator, Optional

from sqlalchemy import (JSON, Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text,
                        create_engine, inspect, text)
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

log = logging.getLogger("router.db")


class Base(DeclarativeBase):
    pass


def _now() -> dt.datetime:
    return dt.datetime.now()


class QueryLog(Base):
    __tablename__ = "query_logs"
    id = Column(String(64), primary_key=True)
    run_id = Column(String(64), index=True, nullable=True)
    timestamp = Column(DateTime, default=_now, index=True)
    query = Column(Text, nullable=False)
    decision = Column(String(32), index=True, nullable=False)
    selected_model = Column(String(64), nullable=True)
    model_used = Column(String(64), nullable=True)
    escalated = Column(Boolean, default=False)
    rag_source = Column(String(32), nullable=True)
    routing_reason = Column(Text, nullable=True)
    alternative_route = Column(String(32), nullable=True)
    complexity_score = Column(Float, nullable=True)
    threshold_used = Column(Float, nullable=True)
    routing_ms = Column(Float, nullable=True)
    retrieval_ms = Column(Float, nullable=True)
    generation_ms = Column(Float, nullable=True)
    load_ms = Column(Float, nullable=True)
    prompt_eval_ms = Column(Float, nullable=True)
    total_ms = Column(Float, nullable=True)
    tokens_in = Column(Integer, nullable=True)
    tokens_out = Column(Integer, nullable=True)
    tokens_per_sec = Column(Float, nullable=True)
    peak_ram_mb = Column(Float, nullable=True)
    peak_vram_mb = Column(Float, nullable=True)
    cpu_seconds = Column(Float, nullable=True)
    status = Column(String(32), index=True, nullable=False)
    stop_reason = Column(String(48), nullable=True)
    failure_reason = Column(Text, nullable=True)
    guardrail_triggered = Column(String(128), nullable=True)
    baseline = Column(String(32), index=True, default="full")
    expected_route = Column(String(32), nullable=True)
    validation_status = Column(String(32), nullable=True)
    best_similarity = Column(Float, nullable=True)
    chunks_retrieved = Column(Integer, nullable=True)
    cited_chunk_ids = Column(Text, nullable=True)
    response = Column(Text, nullable=True)
    source = Column(String(16), default="live")   # live | eval  (demo results are never stored)


class TraceStep(Base):
    __tablename__ = "trace_steps"
    id = Column(Integer, primary_key=True, autoincrement=True)
    query_id = Column(String(64), ForeignKey("query_logs.id", ondelete="CASCADE"), index=True)
    run_id = Column(String(64), index=True, nullable=True)
    step_number = Column(Integer, nullable=False)
    phase = Column(String(16), nullable=True)          # PLAN / ACT / OBSERVE / REASSESS / STOP
    step_name = Column(String(160), nullable=False)
    status = Column(String(16), nullable=False)
    duration_ms = Column(Float, nullable=True)
    details = Column(JSON, nullable=True)


class DocumentRecord(Base):
    __tablename__ = "documents"
    id = Column(String(64), primary_key=True)          # sha256 prefix of file bytes
    filename = Column(String(255), nullable=False)
    title = Column(String(255), nullable=True)
    file_type = Column(String(8), nullable=False)
    collection = Column(String(32), nullable=False)    # user_docs | rbi_kb | external_cache
    source_url = Column(Text, nullable=True)
    publisher = Column(String(128), nullable=True)
    publication_date = Column(String(32), nullable=True)
    uploaded_at = Column(DateTime, default=_now)
    size_bytes = Column(Integer, nullable=True)
    chunk_count = Column(Integer, default=0)
    status = Column(String(16), default="PENDING")     # PENDING | INDEXING | INDEXED | FAILED
    error = Column(Text, nullable=True)


class EvalRun(Base):
    __tablename__ = "eval_runs"
    run_id = Column(String(64), primary_key=True)
    started_at = Column(DateTime, default=_now)
    finished_at = Column(DateTime, nullable=True)
    status = Column(String(16), default="RUNNING")     # RUNNING | COMPLETED | FAILED | CANCELLED
    mode = Column(String(16), default="full")          # full (models executed) | routing_only
    dataset = Column(String(128), nullable=True)
    split = Column(String(32), nullable=True)
    baselines = Column(JSON, nullable=True)
    repeats = Column(Integer, default=1)
    config = Column(JSON, nullable=True)
    environment = Column(JSON, nullable=True)
    results = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)


class EvalItem(Base):
    __tablename__ = "eval_items"
    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(64), ForeignKey("eval_runs.run_id", ondelete="CASCADE"), index=True)
    baseline = Column(String(32), index=True)
    repeat = Column(Integer, default=0)
    query_id = Column(String(64))
    query_log_id = Column(String(64), nullable=True)
    expected_route = Column(String(32))
    actual_route = Column(String(32))
    status = Column(String(32))
    route_correct = Column(Boolean)
    numeric_correct = Column(Boolean, nullable=True)
    evidence_supported = Column(Boolean, nullable=True)
    refusal_correct = Column(Boolean, nullable=True)
    large_model_called = Column(Boolean, default=False)
    total_ms = Column(Float, nullable=True)
    routing_ms = Column(Float, nullable=True)
    peak_ram_mb = Column(Float, nullable=True)
    peak_vram_mb = Column(Float, nullable=True)
    cpu_seconds = Column(Float, nullable=True)
    tokens_per_sec = Column(Float, nullable=True)
    answer = Column(Text, nullable=True)


class _DB:
    engine: Optional[Engine] = None
    session_factory: Optional[sessionmaker] = None
    backend: str = "uninitialised"     # mysql | sqlite-fallback | unavailable
    error: Optional[str] = None
    lock = threading.Lock()


DB = _DB()


def _try_engine(url: str, **kwargs) -> Engine:
    engine = create_engine(url, pool_pre_ping=True, future=True, **kwargs)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        engine.dispose()
        raise
    return engine


def _verify_mysql_columns(engine: Engine) -> None:
    """Report missing application tables and columns before enabling ORM sessions."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    missing = []
    for table in Base.metadata.sorted_tables:
        if table.name not in tables:
            missing.append(table.name)
            continue
        existing = {column["name"] for column in inspector.get_columns(table.name)}
        missing.extend(f"{table.name}.{column.name}" for column in table.columns if column.name not in existing)
    if missing:
        raise RuntimeError("Missing MySQL tables or columns: " + ", ".join(missing))


def init_db(force_url: Optional[str] = None) -> str:
    """Connect to provisioned MySQL or initialise local storage."""
    with DB.lock:
        settings = get_settings()
        if DB.engine is not None:
            DB.engine.dispose()
        DB.engine = None
        DB.session_factory = None
        DB.error = None
        engine = None
        if force_url:
            engine = _try_engine(force_url)
            DB.backend = "sqlite" if force_url.startswith("sqlite") else "custom"
        else:
            try:
                url = settings.mysql_url()
                if url.startswith("mysql"):
                    engine = _try_engine(url, connect_args={"connect_timeout": 3})
                else:                       # DATABASE_URL pointing at another engine (e.g. sqlite for tests)
                    engine = _try_engine(url)
                DB.backend = engine.dialect.name
            except Exception as exc:   # noqa: BLE001
                DB.error = f"MySQL unavailable: {exc.__class__.__name__}: {str(exc)[:200]}"
                log.warning(DB.error)
                if settings.allow_sqlite_fallback:
                    engine = _try_engine(settings.sqlite_url())
                    DB.backend = "sqlite-fallback"
                else:
                    DB.backend = "unavailable"
                    DB.engine = None
                    DB.session_factory = None
                    return DB.backend
        if engine.dialect.name == "mysql":
            try:
                _verify_mysql_columns(engine)
            except RuntimeError as exc:
                engine.dispose()
                DB.error = str(exc)
                DB.backend = "unavailable"
                log.warning(DB.error)
                return DB.backend
            except SQLAlchemyError as exc:
                engine.dispose()
                DB.error = f"MySQL schema inspection failed: {exc.__class__.__name__}"
                DB.backend = "unavailable"
                log.warning(DB.error)
                return DB.backend
        else:
            Base.metadata.create_all(engine)
            _add_missing_columns(engine)
        DB.engine = engine
        DB.session_factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
        return DB.backend


def _add_missing_columns(engine: Engine) -> None:
    """Lightweight migration: adds nullable columns that exist in the models but not yet in the database."""
    insp = inspect(engine)
    for table in Base.metadata.sorted_tables:
        if not insp.has_table(table.name):
            continue
        existing = {c["name"] for c in insp.get_columns(table.name)}
        for col in table.columns:
            if col.name in existing or not col.nullable:
                continue
            ddl = col.type.compile(dialect=engine.dialect)
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {col.name} {ddl}"))
            log.info("Added column %s.%s", table.name, col.name)


@contextmanager
def session_scope() -> Iterator[Optional[Session]]:
    """Yields a session (or None when no database is available). Commits on success."""
    if DB.session_factory is None:
        yield None
        return
    session = DB.session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def db_status() -> Dict[str, Any]:
    status: Dict[str, Any] = {"backend": DB.backend, "connected": False, "error": DB.error, "tables": []}
    if DB.engine is None:
        return status
    try:
        with DB.engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        status["connected"] = True
        status["tables"] = sorted(inspect(DB.engine).get_table_names())
        status["dialect"] = DB.engine.dialect.name
    except Exception as exc:   # noqa: BLE001
        status["error"] = str(exc)[:200]
    return status
