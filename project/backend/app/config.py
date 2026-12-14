"""Central configuration.

Precedence (lowest to highest):
  1. Defaults defined here.
  2. backend/calibration.json (written by scripts/calibrate.py), for retrieval thresholds only.
  3. Environment variables / backend/.env (or the repository-root .env).
  4. Runtime overrides set through PUT /api/config (persisted to storage/runtime_config.json).

Nothing in the frontend hard-codes model tags, thresholds or credentials; it reads them
from GET /api/config.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"


def _load_dotenv() -> None:
    """Loads KEY=VALUE pairs from .env files without overriding real environment variables."""
    for candidate in (BACKEND_DIR / ".env", REPO_ROOT / ".env"):
        if not candidate.exists():
            continue
        for raw in candidate.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


_load_dotenv()


def _env(name: str, default: Any) -> Any:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    if isinstance(default, bool):
        return raw.strip().lower() in ("1", "true", "yes", "on")
    if isinstance(default, int) and not isinstance(default, bool):
        return int(raw)
    if isinstance(default, float):
        return float(raw)
    if isinstance(default, list):
        return [x.strip() for x in raw.split(",") if x.strip()]
    return raw


def _calibration() -> Dict[str, Any]:
    path = BACKEND_DIR / "calibration.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


class ComplexityWeights(BaseModel):
    """Weights of the feature-based complexity score s(q) in [0, 100]."""
    base: float = 10.0
    per_word: float = 1.2
    word_cap: float = 25.0
    per_sub_question: float = 10.0
    sub_question_cap: float = 25.0
    per_reasoning_cue: float = 12.0
    reasoning_cap: float = 36.0
    analysis_opening_bonus: float = 20.0
    multi_source: float = 15.0
    numbers: float = 4.0


class Settings(BaseModel):
    # --- Server ---
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: List[str] = ["http://localhost:3000", "http://127.0.0.1:3000",
                               "http://localhost:5173", "http://127.0.0.1:5173"]

    # --- Ollama / models ---
    ollama_host: str = "http://127.0.0.1:11434"
    small_model: str = "qwen2.5:1.5b"
    large_model: str = "qwen2.5:7b"
    temperature: float = 0.0
    seed: int = 42
    keep_alive: str = "10m"
    num_predict: int = 1024
    request_timeout_s: float = 180.0
    connect_timeout_s: float = 3.0

    # --- Routing ---
    complexity_threshold: float = 60.0
    max_retries: int = 1                      # bounded escalation: at most one escalation step
    enable_escalation: bool = True
    complexity_weights: ComplexityWeights = Field(default_factory=ComplexityWeights)

    # --- Retrieval ---
    embedding_model: str = "all-MiniLM-L6-v2"
    allow_tfidf_fallback: bool = True          # only used if MiniLM weights are missing; reported in /api/health
    similarity_threshold: float = 0.28         # chunk acceptance floor
    high_similarity_threshold: float = 0.68    # retrieval alone is enough evidence to route to RAG
    low_similarity_threshold: float = 0.46     # enough when the query also names a document/RBI source
    retrieval_top_k: int = 3
    max_chunks_per_doc: int = 2
    chunk_size: int = 850
    chunk_overlap: int = 90
    short_doc_chunk_size: int = 450
    short_doc_chunk_overlap: int = 50
    short_doc_char_limit: int = 15000
    rows_per_chunk: int = 20

    # --- External official sources ---
    external_sources_enabled: bool = True
    external_fetch_timeout_s: float = 10.0
    external_cache_max_age_days: int = 7       # cache older than this is refreshed when online
    external_offline_only: bool = False        # True = never touch the network, use cache only

    # --- Storage ---
    storage_dir: str = str(BACKEND_DIR / "storage")
    chroma_dir: str = ""
    uploads_dir: str = str(REPO_ROOT / "local_documents" / "uploads")
    rbi_kb_dir: str = str(REPO_ROOT / "local_documents" / "rbi_kb")
    max_upload_mb: int = 25

    # --- Database ---
    database_url: str = ""                     # full SQLAlchemy URL; overrides MYSQL_* when set
    mysql_host: str = "10.3.144.107"
    mysql_port: int = 3306
    mysql_user: str = "router_dev"
    mysql_password: str = ""
    mysql_database: str = "cost_aware_router_dev"
    allow_sqlite_fallback: bool = True         # used for connection failures; reported in /api/health
    store_query_text: bool = True              # set False to log only a hash of each query

    # --- Modes ---
    demo_mode: bool = False

    def resolved_chroma_dir(self) -> str:
        return self.chroma_dir or str(Path(self.storage_dir) / "chroma")

    def external_cache_dir(self) -> str:
        return str(Path(self.storage_dir) / "external_cache")

    def mysql_url(self) -> str:
        if self.database_url:
            return self.database_url
        from urllib.parse import quote_plus
        pw = quote_plus(self.mysql_password) if self.mysql_password else ""
        auth = f"{self.mysql_user}:{pw}" if pw else self.mysql_user
        return f"mysql+pymysql://{auth}@{self.mysql_host}:{self.mysql_port}/{self.mysql_database}?charset=utf8mb4"

    def sqlite_url(self) -> str:
        return f"sqlite:///{Path(self.storage_dir) / 'telemetry.sqlite3'}"


# Fields that PUT /api/config may change at runtime (never credentials or paths).
RUNTIME_MUTABLE = {
    "small_model", "large_model", "temperature", "seed", "keep_alive", "num_predict",
    "complexity_threshold", "max_retries", "enable_escalation",
    "similarity_threshold", "high_similarity_threshold", "low_similarity_threshold",
    "retrieval_top_k", "max_chunks_per_doc",
    "external_sources_enabled", "external_offline_only", "demo_mode",
}

_ENV_MAP = {
    "host": "HOST", "port": "PORT", "cors_origins": "CORS_ORIGINS",
    "ollama_host": "OLLAMA_HOST", "small_model": "SMALL_MODEL", "large_model": "LARGE_MODEL",
    "temperature": "TEMPERATURE", "seed": "SEED", "keep_alive": "OLLAMA_KEEP_ALIVE",
    "num_predict": "NUM_PREDICT", "request_timeout_s": "OLLAMA_TIMEOUT_S",
    "complexity_threshold": "COMPLEXITY_THRESHOLD", "max_retries": "MAX_RETRIES",
    "enable_escalation": "ENABLE_ESCALATION",
    "embedding_model": "EMBEDDING_MODEL", "allow_tfidf_fallback": "ALLOW_TFIDF_FALLBACK",
    "similarity_threshold": "SIMILARITY_THRESHOLD",
    "high_similarity_threshold": "HIGH_SIMILARITY_THRESHOLD",
    "low_similarity_threshold": "LOW_SIMILARITY_THRESHOLD",
    "retrieval_top_k": "RETRIEVAL_TOP_K", "max_chunks_per_doc": "MAX_CHUNKS_PER_DOC",
    "external_sources_enabled": "EXTERNAL_SOURCES_ENABLED",
    "external_offline_only": "EXTERNAL_OFFLINE_ONLY",
    "external_cache_max_age_days": "EXTERNAL_CACHE_MAX_AGE_DAYS",
    "storage_dir": "STORAGE_DIR", "chroma_dir": "CHROMA_DIR", "uploads_dir": "UPLOADS_DIR",
    "rbi_kb_dir": "RBI_KB_DIR",
    "database_url": "DATABASE_URL", "mysql_host": "MYSQL_HOST", "mysql_port": "MYSQL_PORT",
    "mysql_user": "MYSQL_USER", "mysql_password": "MYSQL_PASSWORD",
    "mysql_database": "MYSQL_DATABASE", "allow_sqlite_fallback": "ALLOW_SQLITE_FALLBACK",
    "store_query_text": "STORE_QUERY_TEXT", "demo_mode": "DEMO_MODE",
}

_lock = threading.RLock()
_settings: Optional[Settings] = None
_sources: Dict[str, str] = {}


def _runtime_path(storage_dir: str) -> Path:
    return Path(storage_dir) / "runtime_config.json"


def _build() -> Settings:
    base = Settings()
    values: Dict[str, Any] = base.model_dump()
    sources = {k: "default" for k in values}

    cal = _calibration()
    for key in ("similarity_threshold", "high_similarity_threshold", "low_similarity_threshold",
                "complexity_threshold"):
        if key in cal.get("thresholds", {}):
            values[key] = float(cal["thresholds"][key])
            sources[key] = "calibration.json"

    for field, env_name in _ENV_MAP.items():
        default = values[field]
        val = _env(env_name, None)
        if val is not None:
            values[field] = _env(env_name, default)
            sources[field] = f"env:{env_name}"

    rt = _runtime_path(values["storage_dir"])
    if rt.exists():
        try:
            for key, val in json.loads(rt.read_text(encoding="utf-8")).items():
                if key in RUNTIME_MUTABLE:
                    values[key] = val
                    sources[key] = "runtime (PUT /api/config)"
        except Exception:
            pass

    settings = Settings(**values)
    Path(settings.storage_dir).mkdir(parents=True, exist_ok=True)
    _sources.clear()
    _sources.update(sources)
    return settings


def get_settings() -> Settings:
    global _settings
    with _lock:
        if _settings is None:
            _settings = _build()
        return _settings


def config_sources() -> Dict[str, str]:
    get_settings()
    return dict(_sources)


def update_settings(changes: Dict[str, Any], persist: bool = True) -> Settings:
    """Applies validated runtime changes. Unknown or protected keys raise ValueError."""
    global _settings
    bad = [k for k in changes if k not in RUNTIME_MUTABLE]
    if bad:
        raise ValueError(f"These settings cannot be changed at runtime: {', '.join(sorted(bad))}")
    with _lock:
        current = get_settings().model_dump()
        current.update(changes)
        new = Settings(**current)   # pydantic validates types
        if not (0 <= new.complexity_threshold <= 100):
            raise ValueError("complexity_threshold must be between 0 and 100")
        for k in ("similarity_threshold", "high_similarity_threshold", "low_similarity_threshold"):
            if not (0.0 <= getattr(new, k) <= 1.0):
                raise ValueError(f"{k} must be between 0 and 1")
        if new.max_retries < 0 or new.max_retries > 3:
            raise ValueError("max_retries must be between 0 and 3")
        if persist:
            rt = _runtime_path(new.storage_dir)
            existing = {}
            if rt.exists():
                try:
                    existing = json.loads(rt.read_text(encoding="utf-8"))
                except Exception:
                    existing = {}
            existing.update(changes)
            rt.write_text(json.dumps(existing, indent=2), encoding="utf-8")
        for k in changes:
            _sources[k] = "runtime (PUT /api/config)"
        _settings = new
        return new


def reset_settings_cache() -> None:
    """Used by tests: forces configuration to be rebuilt from env on next access."""
    global _settings
    with _lock:
        _settings = None
