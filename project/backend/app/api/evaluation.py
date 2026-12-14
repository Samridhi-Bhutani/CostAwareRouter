from __future__ import annotations

import asyncio
import datetime as dt
import uuid

from fastapi import APIRouter, HTTPException
from filelock import FileLock, Timeout
from sqlalchemy import select

from ..database import EvalRun, session_scope
from ..evaluation.datasets import list_datasets, load_evaluation_dataset
from ..evaluation.runner import benchmark_lock, preflight, run_evaluation
from ..router.decide import MODES
from ..schemas.routing import EvalRunBody
from ..state import EVAL_JOBS

router = APIRouter(prefix="/api/eval", tags=["evaluation"])
_active_task: asyncio.Task | None = None


async def _run_locked(body: EvalRunBody, run_id: str, lock: FileLock) -> None:
    try:
        await run_evaluation(body.baselines, body.dataset, body.repeats, body.routing_only, body.limit, run_id)
    finally:
        lock.release()


@router.get("/datasets")
def datasets():
    return {"datasets": list_datasets()}


@router.post("/run")
async def run(body: EvalRunBody):
    global _active_task
    bad = [b for b in body.baselines if b not in MODES]
    if bad:
        raise HTTPException(400, f"Unknown baselines: {bad}")
    if _active_task is not None and not _active_task.done():
        raise HTTPException(409, "An evaluation run is already in progress.")
    try:
        load_evaluation_dataset(body.dataset)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(400, str(exc)) from exc
    lock = benchmark_lock()
    try:
        lock.acquire()
    except Timeout as exc:
        raise HTTPException(409, "An evaluation run is already in progress.") from exc
    try:
        pf = await preflight(body.baselines, body.routing_only)
        if not pf["ok"]:
            raise HTTPException(409, pf["error"])
        run_id = f"eval-{dt.datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}"
        _active_task = asyncio.create_task(_run_locked(body, run_id, lock))
    except BaseException:
        lock.release()
        raise
    return {"run_id": run_id, "status": "RUNNING"}


@router.get("/status/{run_id}")
def status(run_id: str):
    job = EVAL_JOBS.get(run_id)
    if not job:
        raise HTTPException(404, "Unknown run")
    return {k: v for k, v in job.items() if k != "cancel"}


@router.post("/cancel/{run_id}")
def cancel(run_id: str):
    job = EVAL_JOBS.get(run_id)
    if not job:
        raise HTTPException(404, "Unknown run")
    job["cancel"] = True
    return {"run_id": run_id, "status": "CANCELLING"}


@router.get("/results")
def results(include_routing_only: bool = True):
    """Completed runs, newest first. Empty list = no measured results yet."""
    with session_scope() as s:
        if s is None:
            return {"runs": [], "database": "unavailable"}
        stmt = select(EvalRun).order_by(EvalRun.started_at.desc())
        runs = s.scalars(stmt).all()
        out = []
        for r in runs:
            if r.mode == "routing_only" and not include_routing_only:
                continue
            out.append({"run_id": r.run_id, "status": r.status, "mode": r.mode, "dataset": r.dataset,
                        "split": r.split, "baselines": r.baselines, "repeats": r.repeats,
                        "started_at": r.started_at.isoformat(sep=" ", timespec="seconds") if r.started_at else None,
                        "finished_at": r.finished_at.isoformat(sep=" ", timespec="seconds") if r.finished_at else None,
                        "error": r.error, "results": r.results, "environment": r.environment})
    running = [{k: v for k, v in j.items() if k != "cancel"} for j in EVAL_JOBS.values() if j.get("status") == "RUNNING"]
    return {"runs": out, "running": running}
