from __future__ import annotations

import math
from collections import Counter, defaultdict
from statistics import median
from typing import Sequence

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from codejudge.core.db import get_db
from codejudge.core.enums import SubmissionStatus, Verdict
from codejudge.core.models import Batch, Problem, RunResult, Submission, User

from ..deps import get_current_user

router = APIRouter(prefix="/stats", tags=["stats"])


def _percentile(values: Sequence[int], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil(percentile * len(ordered)) - 1)
    return float(ordered[index])


@router.get("/summary")
def summary(
    batch_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, object]:
    query = db.query(Submission).filter(Submission.user_id == user.id)
    if batch_id is not None:
        batch = db.query(Batch).filter(Batch.id == batch_id).first()
        if batch is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found")
        if batch.user_id != user.id and user.role != "admin":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
        if user.role == "admin":
            query = db.query(Submission).filter(Submission.batch_id == batch.id)
        else:
            query = query.filter(Submission.batch_id == batch.id)
    items = query.with_entities(Submission.status, Submission.verdict).all()
    verdicts = {verdict: 0 for verdict in ("AC", "WA", "TLE", "MLE", "RE", "CE", "PENDING", "RUNNING", "ERROR")}
    for item in items:
        verdict = item.verdict if item.status == "COMPLETED" and item.verdict else item.status
        verdicts[verdict] = verdicts.get(verdict, 0) + 1

    results = (
        query.filter(Submission.status == SubmissionStatus.COMPLETED.value)
        .join(RunResult, RunResult.submission_id == Submission.id)
        .with_entities(RunResult.wall_ms, RunResult.cpu_ms, RunResult.memory_kb)
        .all()
    )
    wall_times = [result.wall_ms for result in results]
    cpu_times = [result.cpu_ms for result in results]
    memory_values = [result.memory_kb for result in results]
    passed = verdicts["AC"]
    completed_count = sum(item.status == SubmissionStatus.COMPLETED.value for item in items)
    return {
        "total": len(items),
        "completed": completed_count,
        "pass_rate": (passed / completed_count * 100) if completed_count else 0.0,
        "verdicts": verdicts,
        "median_time_ms": float(median(wall_times)) if wall_times else None,
        "p95_time_ms": _percentile(wall_times, 0.95),
        "median_cpu_ms": float(median(cpu_times)) if cpu_times else None,
        "p95_cpu_ms": _percentile(cpu_times, 0.95),
        "median_memory_kb": float(median(memory_values)) if memory_values else None,
        "p95_memory_kb": _percentile(memory_values, 0.95),
    }


PASS_AT_K = (1, 5, 10)


def _pass_at_k(samples: int, correct: int, k: int) -> float:
    """Unbiased pass@k estimator from the Codex paper: 1 - C(n - c, k) / C(n, k)."""
    if samples - correct < k:
        return 1.0
    return 1.0 - math.comb(samples - correct, k) / math.comb(samples, k)


@router.get("/models")
def compare_models(
    dataset: str | None = Query(default=None, max_length=32),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[dict[str, object]]:
    """Compare the caller's graded submissions by model, best pass rate first.

    Only COMPLETED submissions count, so cancelled work and infrastructure errors never
    lower a model's score. pass@k averages over problems with at least k samples.
    Pass ``dataset`` to compare on one benchmark; scores across benchmarks do not mix.
    """
    graded: tuple[ColumnElement[bool], ...] = (
        Submission.user_id == user.id,
        Submission.model_name.isnot(None),
        Submission.status == SubmissionStatus.COMPLETED.value,
    )
    if dataset is not None:
        graded += (Submission.problem_id.in_(select(Problem.id).where(Problem.dataset == dataset)),)
    verdicts: dict[str, Counter[str]] = defaultdict(Counter)
    problems: dict[str, dict[int, Counter[str]]] = defaultdict(lambda: defaultdict(Counter))
    for model_name, problem_id, verdict, count in (
        db.query(
            Submission.model_name, Submission.problem_id, Submission.verdict, func.count(Submission.id)
        )
        .filter(*graded)
        .group_by(Submission.model_name, Submission.problem_id, Submission.verdict)
    ):
        verdicts[model_name][verdict] += count
        problems[model_name][problem_id][verdict] += count

    accepted_times: dict[str, list[int]] = defaultdict(list)
    for model_name, max_time_ms in (
        db.query(Submission.model_name, Submission.max_time_ms)
        .filter(*graded, Submission.verdict == Verdict.AC.value, Submission.max_time_ms.isnot(None))
    ):
        accepted_times[model_name].append(max_time_ms)

    rows: list[dict[str, object]] = []
    for model_name, counts in verdicts.items():
        total = sum(counts.values())
        samples = [(sum(item.values()), item[Verdict.AC.value]) for item in problems[model_name].values()]
        pass_at: dict[str, float | None] = {}
        for k in PASS_AT_K:
            scores = [_pass_at_k(n, correct, k) for n, correct in samples if n >= k]
            pass_at[str(k)] = sum(scores) / len(scores) * 100 if scores else None
        times = accepted_times[model_name]
        rows.append(
            {
                "model_name": model_name,
                "total": total,
                "problems": len(samples),
                "pass_rate": counts[Verdict.AC.value] / total * 100,
                "pass_at": pass_at,
                "verdicts": dict(counts),
                "median_accepted_ms": float(median(times)) if times else None,
            }
        )
    return sorted(rows, key=lambda row: (-float(str(row["pass_rate"])), str(row["model_name"])))
