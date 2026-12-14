"""FastAPI dependencies."""
from __future__ import annotations

from typing import Iterator, Optional

from sqlalchemy.orm import Session

from .config import Settings, get_settings
from .database import session_scope


def settings_dep() -> Settings:
    return get_settings()


def db_session() -> Iterator[Optional[Session]]:
    with session_scope() as s:
        yield s
