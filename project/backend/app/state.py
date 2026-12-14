"""Process-wide startup state shared by the health endpoint and background jobs."""
from typing import Any, Dict

STARTUP: Dict[str, Any] = {"phase": "starting"}
EVAL_JOBS: Dict[str, Dict[str, Any]] = {}
