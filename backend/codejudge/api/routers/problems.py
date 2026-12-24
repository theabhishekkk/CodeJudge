from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from codejudge.core.db import get_db
from codejudge.core.enums import Verdict
from codejudge.core.models import Problem, Submission, TestCase, User

from ..deps import get_current_admin, get_current_user
from ..schemas import ProblemCreateRequest, ProblemDetailOut, ProblemOut

router = APIRouter(prefix="/problems", tags=["problems"])


@router.get("", response_model=list[ProblemOut])
def list_problems(
    dataset: str | None = Query(default=None, max_length=32),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ProblemOut]:
    """List the practice catalog, or the tasks of one imported benchmark such as ``humaneval``."""
    # Batches hold model output, so only submissions made one at a time count as the user's progress.
    accepted = func.max(case((Submission.verdict == Verdict.AC.value, 1), else_=0))
    progress = {
        problem_id: "solved" if solved else "attempted"
        for problem_id, solved in db.query(Submission.problem_id, accepted)
        .filter(Submission.user_id == user.id, Submission.batch_id.is_(None))
        .group_by(Submission.problem_id)
    }
    return [
        ProblemOut.model_validate(problem).model_copy(update={"progress": progress.get(problem.id)})
        for problem in db.query(Problem).filter(Problem.dataset == dataset).order_by(Problem.id)
    ]


@router.get("/{problem_id}", response_model=ProblemDetailOut)
def get_problem(problem_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict[str, object]:
    problem = db.query(Problem).filter(Problem.id == problem_id).first()
    if problem is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Problem not found")
    samples = (
        db.query(TestCase)
        .filter(TestCase.problem_id == problem.id, TestCase.is_hidden.is_(False))
        .order_by(TestCase.ordinal)
        .all()
    )
    return {
        "id": problem.id,
        "title": problem.title,
        "statement": problem.statement,
        "time_limit_ms": problem.time_limit_ms,
        "memory_limit_mb": problem.memory_limit_mb,
        "difficulty": problem.difficulty,
        "topic": problem.topic,
        "dataset": problem.dataset,
        "external_id": problem.external_id,
        "entry_point": problem.entry_point,
        "sample_tests": [
            {
                "ordinal": sample.ordinal,
                "input": sample.input,
                "expected_output": sample.expected_output,
            }
            for sample in samples
        ],
    }


@router.post("", response_model=ProblemOut)
def create_problem(payload: ProblemCreateRequest, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)) -> Problem:
    problem = Problem(**payload.model_dump(exclude={"tests"}))
    db.add(problem)
    db.flush()
    for tc in payload.tests:
        db.add(TestCase(problem_id=problem.id, ordinal=tc.ordinal, input=tc.input, expected_output=tc.expected_output, is_hidden=tc.is_hidden))
    db.commit()
    db.refresh(problem)
    return problem
