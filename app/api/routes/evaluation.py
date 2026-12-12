from __future__ import annotations

from fastapi import APIRouter

from app.evaluation.evaluator import get_summary, run_evaluation
from app.services.store import list_evaluation_runs

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])


@router.get("/summary")
def summary():
    return get_summary()


@router.post("/run")
def run(limit: int | None = None):
    # limit is optional for quicker demo runs
    run = run_evaluation(limit=limit)
    return {"ok": True, "run": run}


@router.get("/runs")
def runs(limit: int = 10):
    return {"runs": list_evaluation_runs(limit=limit)}
