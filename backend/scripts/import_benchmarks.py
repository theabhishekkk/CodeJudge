"""Add HumanEval and MBPP to the database. Safe to rerun: existing tasks are kept."""

from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

from sqlalchemy.orm import Session

from codejudge.bench import datasets
from codejudge.core.db import SessionLocal
from codejudge.core.models import Problem, TestCase

# The HumanEval harness allows 3 seconds per task; here it limits CPU time.
TIME_LIMIT_MS = 3000
MEMORY_LIMIT_MB = 512


def import_tasks(db: Session, tasks: list[datasets.BenchmarkTask]) -> int:
    dataset_names = {task.dataset for task in tasks}
    existing = {
        (dataset, external_id)
        for dataset, external_id in db.query(Problem.dataset, Problem.external_id).filter(
            Problem.dataset.in_(dataset_names)
        )
    }
    added = 0
    for task in tasks:
        if (task.dataset, task.external_id) in existing:
            continue
        problem = Problem(
            title=task.title,
            statement=task.prompt,
            time_limit_ms=TIME_LIMIT_MS,
            memory_limit_mb=MEMORY_LIMIT_MB,
            topic=datasets.SOURCES[task.dataset].label,
            dataset=task.dataset,
            external_id=task.external_id,
            entry_point=task.entry_point,
        )
        db.add(problem)
        db.flush()
        for ordinal, test in enumerate(task.tests, start=1):
            db.add(
                TestCase(
                    problem_id=problem.id,
                    ordinal=ordinal,
                    input=test,
                    expected_output="",
                    is_hidden=ordinal > task.public_tests,
                )
            )
        added += 1
    db.commit()
    return added


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("datasets", nargs="*", default=sorted(datasets.SOURCES), metavar="DATASET")
    parser.add_argument("--cache", type=Path, default=Path(tempfile.gettempdir()) / "codejudge-datasets")
    args = parser.parse_args()
    if unknown := set(args.datasets) - set(datasets.SOURCES):
        parser.error(f"unknown dataset: {', '.join(sorted(unknown))}")
    with SessionLocal() as db:
        for name in args.datasets:
            tasks = datasets.load(name, datasets.download(name, args.cache))
            print(f"{datasets.SOURCES[name].label}: {len(tasks)} tasks, {import_tasks(db, tasks)} added")


if __name__ == "__main__":
    main()
