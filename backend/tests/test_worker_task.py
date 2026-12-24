from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from pytest import MonkeyPatch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from codejudge.core.db import Base
from codejudge.core.enums import SubmissionStatus
from codejudge.core.models import Batch, Problem, RunResult, Submission, TestCase as Case, User
from codejudge.worker import tasks
from codejudge.worker.sandbox import CompileResult


def test_submission_task_grades_and_upserts_run_results(
    monkeypatch: MonkeyPatch,
    tmp_path: Path,
) -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(tasks, "SessionLocal", test_session_factory)
    monkeypatch.setattr(tasks.settings, "SANDBOX_WORKDIR", str(tmp_path))

    class FakeRedis:
        def set(self, *_: object, **__: object) -> bool:
            return True

        def eval(self, *_: object) -> int:
            return 1

        def close(self) -> None:
            return None

    class FakeDockerClient:
        def close(self) -> None:
            return None

    monkeypatch.setattr(tasks.redis.Redis, "from_url", lambda *_args, **_kwargs: FakeRedis())
    monkeypatch.setattr(tasks.docker, "from_env", lambda: FakeDockerClient())

    def run_sandbox(**kwargs: object) -> dict[str, object]:
        return {
            "exit_code": 0,
            "oom_killed": False,
            "outer_watchdog": False,
            "timed_out": False,
            "missing_meta": False,
            "compile_error": False,
            "actual_output": "3\n",
            "stderr": "",
            "wall_ms": 4,
            "cpu_ms": 2,
            "memory_kb": 256,
            "concurrent_containers": 1,
        }

    monkeypatch.setattr(tasks, "run_sandbox_command", run_sandbox)
    submission_id = str(uuid4())
    cancelled_id = str(uuid4())
    with test_session_factory() as db:
        user = User(email="worker@example.com", password_hash="hash")
        problem = Problem(title="A+B", statement="Add numbers", time_limit_ms=1000)
        db.add_all([user, problem])
        db.flush()
        db.add(Case(problem_id=problem.id, ordinal=1, input="1 2\n", expected_output="3\n"))
        db.flush()
        db.add(
            Submission(
                id=submission_id,
                user_id=user.id,
                problem_id=problem.id,
                language_id="python3",
                source_code="print(sum(map(int, input().split())))",
            )
        )
        db.add(
            Submission(
                id=cancelled_id,
                user_id=user.id,
                problem_id=problem.id,
                language_id="python3",
                source_code="print(1)",
                status=SubmissionStatus.CANCELLED.value,
            )
        )
        db.commit()

    assert tasks.evaluate_submission.run(submission_id) == "AC"
    assert tasks.evaluate_submission.run(submission_id) == "already-completed"
    assert tasks.evaluate_submission.run(cancelled_id) == "cancelled"
    with test_session_factory() as db:
        submission = db.get(Submission, submission_id)
        assert submission is not None
        assert submission.status == "COMPLETED"
        assert submission.verdict == "AC"
        assert submission.started_at is not None
        assert submission.attempts == 1
        assert db.query(RunResult).filter_by(submission_id=submission_id).count() == 1
        result = db.query(RunResult).filter_by(submission_id=submission_id).one()
        task_values = {
            "submission_id": submission_id,
            "test_case_id": result.test_case_id,
            "verdict": "AC",
            "wall_ms": 5,
            "cpu_ms": 2,
            "memory_kb": 300,
            "exit_code": 0,
        }
        tasks._upsert_run_result(db, task_values)
        db.expire_all()
        assert db.query(RunResult).filter_by(submission_id=submission_id).count() == 1
        assert db.query(RunResult).filter_by(submission_id=submission_id).one().wall_ms == 5
        assert db.query(RunResult).filter_by(submission_id=submission_id).one().concurrent_containers == 1

    engine.dispose()


def test_sweeper_republishes_stale_work_marks_lost_workers_and_finalizes_batches(
    monkeypatch: MonkeyPatch,
) -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(tasks, "SessionLocal", test_session_factory)

    class FakeRedis:
        def set(self, *_: object, **__: object) -> bool:
            return True

        def exists(self, *_: object) -> bool:
            return False

        def eval(self, *_: object) -> int:
            return 1

        def close(self) -> None:
            return None

    class ProducerContext:
        def __enter__(self) -> str:
            return "shared"

        def __exit__(self, *_: object) -> None:
            return None

    class FakeDockerClient:
        class Containers:
            def list(self, **_: object) -> list[object]:
                return []

        containers = Containers()

        def close(self) -> None:
            return None

    monkeypatch.setattr(tasks.redis.Redis, "from_url", lambda *_args, **_kwargs: FakeRedis())
    monkeypatch.setattr(tasks.celery_app, "producer_or_acquire", ProducerContext)
    monkeypatch.setattr(tasks.docker, "from_env", lambda: FakeDockerClient())
    monkeypatch.setattr(tasks, "cleanup_workdir", lambda *_: None)
    published: list[dict[str, object]] = []
    monkeypatch.setattr(
        tasks.celery_app,
        "send_task",
        lambda task_name, **kwargs: published.append({"task_name": task_name, **kwargs}),
    )

    now = datetime.now(timezone.utc)
    with test_session_factory() as db:
        user = User(email="sweeper@example.com", password_hash="hash")
        problem = Problem(title="A+B", statement="Add numbers")
        db.add_all([user, problem])
        db.flush()
        active_batch = Batch(user_id=user.id, total=2, status="RUNNING")
        cancelled_batch = Batch(user_id=user.id, total=1, status="RUNNING")
        db.add_all([active_batch, cancelled_batch])
        db.flush()
        batch_pending = Submission(
            id=str(uuid4()),
            user_id=user.id,
            problem_id=problem.id,
            batch_id=active_batch.id,
            language_id="python3",
            source_code="print(1)",
            status=SubmissionStatus.PENDING.value,
            queued_at=now - timedelta(minutes=3),
        )
        lost_running = Submission(
            id=str(uuid4()),
            user_id=user.id,
            problem_id=problem.id,
            batch_id=active_batch.id,
            language_id="python3",
            source_code="print(1)",
            status=SubmissionStatus.RUNNING.value,
            started_at=now - timedelta(seconds=91),
            attempts=3,
        )
        retryable = Submission(
            id=str(uuid4()),
            user_id=user.id,
            problem_id=problem.id,
            batch_id=active_batch.id,
            language_id="python3",
            source_code="print(1)",
            status=SubmissionStatus.RUNNING.value,
            started_at=now - timedelta(seconds=91),
            attempts=1,
        )
        recently_started = Submission(
            id=str(uuid4()),
            user_id=user.id,
            problem_id=problem.id,
            batch_id=active_batch.id,
            language_id="python3",
            source_code="print(1)",
            status=SubmissionStatus.RUNNING.value,
            started_at=now - timedelta(seconds=30),
            attempts=1,
        )
        cancelled_running = Submission(
            id=str(uuid4()),
            user_id=user.id,
            problem_id=problem.id,
            batch_id=cancelled_batch.id,
            language_id="python3",
            source_code="print(1)",
            status=SubmissionStatus.RUNNING.value,
            started_at=now - timedelta(seconds=91),
            attempts=1,
        )
        single_pending = Submission(
            id=str(uuid4()),
            user_id=user.id,
            problem_id=problem.id,
            language_id="python3",
            source_code="print(1)",
            status=SubmissionStatus.PENDING.value,
            queued_at=now - timedelta(minutes=3),
        )
        cancelled_item = Submission(
            id=str(uuid4()),
            user_id=user.id,
            problem_id=problem.id,
            batch_id=cancelled_batch.id,
            language_id="python3",
            source_code="print(1)",
            status=SubmissionStatus.CANCELLED.value,
        )
        db.add_all(
            [
                batch_pending, lost_running, retryable, recently_started,
                cancelled_running, single_pending, cancelled_item,
            ]
        )
        db.commit()
        active_batch_id = active_batch.id
        cancelled_batch_id = cancelled_batch.id
        lost_running_id = lost_running.id

    result = tasks.sweep_submissions.run()

    assert result == {"status": "completed", "republished": 3, "requeued": 1, "failed": 2, "finalized": 1}
    assert {item["task_id"] for item in published} == {batch_pending.id, single_pending.id, retryable.id}
    assert {item["priority"] for item in published} == {1, 5}
    with test_session_factory() as db:
        lost = db.get(Submission, lost_running_id)
        assert lost is not None
        assert lost.status == SubmissionStatus.ERROR.value
        assert "Worker lost" in (lost.detail or "")
        assert db.get(Submission, retryable.id).status == SubmissionStatus.PENDING.value
        assert db.get(Submission, recently_started.id).status == SubmissionStatus.RUNNING.value
        # Retrying would undo the user's cancellation.
        assert db.get(Submission, cancelled_running.id).status == SubmissionStatus.ERROR.value
        assert db.get(Batch, active_batch_id).status == "RUNNING"
        finished_batch = db.get(Batch, cancelled_batch_id)
        assert finished_batch is not None
        assert finished_batch.status == "CANCELLED"
        assert finished_batch.finished_at is not None

    engine.dispose()


def test_compile_failure_is_reported_and_last_submission_closes_the_batch(
    monkeypatch: MonkeyPatch,
    tmp_path: Path,
) -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)

    class Fake:
        def set(self, *_: object, **__: object) -> bool:
            return True

        def eval(self, *_: object) -> int:
            return 1

        def close(self) -> None:
            return None

    monkeypatch.setattr(tasks, "SessionLocal", sessions)
    monkeypatch.setattr(tasks.settings, "SANDBOX_WORKDIR", str(tmp_path))
    monkeypatch.setattr(tasks.redis.Redis, "from_url", lambda *_args, **_kwargs: Fake())
    monkeypatch.setattr(tasks.docker, "from_env", Fake)
    monkeypatch.setattr(
        tasks, "compile_submission", lambda **_: CompileResult(ok=False, stderr="syntax error")
    )
    monkeypatch.setattr(tasks, "run_sandbox_command", lambda **_: pytest.fail("must not run"))
    with sessions() as db:
        user = User(email="ce@example.com", password_hash="hash")
        problem = Problem(title="A+B", statement="Add")
        db.add_all([user, problem])
        db.flush()
        db.add(Case(problem_id=problem.id, ordinal=1, input="1 2", expected_output="3"))
        batch = Batch(user_id=user.id, total=2, status="RUNNING")
        db.add(batch)
        db.flush()
        submissions = [
            Submission(
                user_id=user.id, problem_id=problem.id, batch_id=batch.id, language_id="cpp17", source_code="x"
            )
            for _ in range(2)
        ]
        db.add_all(submissions)
        db.commit()
        batch_id, ids = batch.id, [item.id for item in submissions]

    assert tasks.evaluate_submission.run(ids[0]) == "CE"
    with sessions() as db:
        assert db.get(Batch, batch_id).status == "RUNNING"
        assert db.get(Submission, ids[0]).detail == "compile error: syntax error"
    assert tasks.evaluate_submission.run(ids[1]) == "CE"
    with sessions() as db:
        assert db.get(Batch, batch_id).status == "COMPLETED"
        assert db.get(Batch, batch_id).finished_at is not None
    engine.dispose()


def test_runtime_stderr_is_only_shown_for_public_tests() -> None:
    assert tasks._failure_detail("RE", "Traceback", is_hidden=False) == "runtime error: Traceback"
    assert tasks._failure_detail("RE", "leaked hidden input", is_hidden=True) == "runtime error"


def test_function_problems_run_the_harness_with_a_fresh_token(
    monkeypatch: MonkeyPatch, tmp_path: Path
) -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)

    class Fake:
        def set(self, *_: object, **__: object) -> bool:
            return True

        def eval(self, *_: object) -> int:
            return 1

        def close(self) -> None:
            return None

    monkeypatch.setattr(tasks, "SessionLocal", sessions)
    monkeypatch.setattr(tasks.settings, "SANDBOX_WORKDIR", str(tmp_path))
    monkeypatch.setattr(tasks.redis.Redis, "from_url", lambda *_args, **_kwargs: Fake())
    monkeypatch.setattr(tasks.docker, "from_env", Fake)
    cases: list[dict[str, str]] = []

    def run_sandbox(**kwargs: object) -> dict[str, object]:
        code_dir = Path(str(kwargs["code_path"]))
        assert (code_dir / "solution.py").read_text(encoding="utf-8") == "def f(): return 1"
        assert "solution.py" in (code_dir / "main.py").read_text(encoding="utf-8")
        cases.append(json.loads(str(kwargs["input_text"])))
        return {
            "exit_code": 0, "oom_killed": False, "outer_watchdog": False, "timed_out": False,
            "missing_meta": False, "stderr": "", "wall_ms": 1, "cpu_ms": 1, "memory_kb": 1,
            "concurrent_containers": 1,
            "actual_output": cases[-1]["token"] if len(cases) == 1 else cases[0]["token"],
        }

    monkeypatch.setattr(tasks, "run_sandbox_command", run_sandbox)
    with sessions() as db:
        user = User(email="function@example.com", password_hash="hash")
        problem = Problem(title="f", statement="def f():", entry_point="f")
        db.add_all([user, problem])
        db.flush()
        db.add(Case(problem_id=problem.id, ordinal=1, input="assert f() == 1", expected_output=""))
        submissions = [
            Submission(user_id=user.id, problem_id=problem.id, language_id="python3", source_code="def f(): return 1")
            for _ in range(2)
        ]
        db.add_all(submissions)
        db.commit()
        ids = [item.id for item in submissions]

    # The second run replays the first run's token, which must not be accepted.
    assert [tasks.evaluate_submission.run(submission_id) for submission_id in ids] == ["AC", "WA"]
    assert cases[0]["test"] == "assert f() == 1"
    assert cases[0]["token"] != cases[1]["token"]
    engine.dispose()


def test_timeouts_count_only_when_confirmed_on_an_idle_host(
    monkeypatch: MonkeyPatch, tmp_path: Path
) -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)

    class Fake:
        def set(self, *_: object, **__: object) -> bool:
            return True

        def eval(self, *_: object) -> int:
            return 1

        def close(self) -> None:
            return None

    monkeypatch.setattr(tasks, "SessionLocal", sessions)
    monkeypatch.setattr(tasks.settings, "SANDBOX_WORKDIR", str(tmp_path))
    monkeypatch.setattr(tasks.settings, "MAX_PARALLEL_CONTAINERS", 4)
    monkeypatch.setattr(tasks.redis.Redis, "from_url", lambda *_args, **_kwargs: Fake())
    monkeypatch.setattr(tasks.docker, "from_env", Fake)
    exclusive_runs: list[bool] = []

    def run_sandbox(**kwargs: object) -> dict[str, object]:
        exclusive = bool(kwargs.get("exclusive"))
        exclusive_runs.append(exclusive)
        # "slow" times out only while it shares the host; "stuck" always does.
        source = (Path(str(kwargs["code_path"])) / "main.py").read_text(encoding="utf-8")
        timed_out = source == "stuck" or not exclusive
        return {
            "exit_code": 0, "oom_killed": False, "outer_watchdog": False, "timed_out": timed_out,
            "missing_meta": False, "stderr": "", "wall_ms": 1, "cpu_ms": 600 if exclusive else 1001,
            "memory_kb": 1, "concurrent_containers": 1, "actual_output": "3",
        }

    monkeypatch.setattr(tasks, "run_sandbox_command", run_sandbox)
    with sessions() as db:
        user = User(email="confirm@example.com", password_hash="hash")
        problem = Problem(title="A+B", statement="Add", time_limit_ms=1000)
        db.add_all([user, problem])
        db.flush()
        db.add(Case(problem_id=problem.id, ordinal=1, input="1 2", expected_output="3"))
        submissions = [
            Submission(user_id=user.id, problem_id=problem.id, language_id="python3", source_code=source)
            for source in ("slow", "stuck", "slow")
        ]
        db.add_all(submissions)
        db.commit()
        ids = [item.id for item in submissions]

    assert [tasks.evaluate_submission.run(item) for item in ids[:2]] == ["AC", "TLE"]
    assert exclusive_runs == [False, True, False, True]
    with sessions() as db:
        assert db.query(RunResult).filter_by(submission_id=ids[0]).one().cpu_ms == 600

    monkeypatch.setattr(tasks.settings, "CONFIRM_TIMEOUTS", False)
    assert tasks.evaluate_submission.run(ids[2]) == "TLE"
    assert len(exclusive_runs) == 5
    engine.dispose()


def test_internal_errors_are_retried_until_the_attempts_run_out(
    monkeypatch: MonkeyPatch,
    tmp_path: Path,
) -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(tasks, "SessionLocal", sessions)
    monkeypatch.setattr(tasks.settings, "SANDBOX_WORKDIR", str(tmp_path))

    class FakeRedis:
        def set(self, *_: object, **__: object) -> bool:
            return True

        def eval(self, *_: object) -> int:
            return 1

        def close(self) -> None:
            return None

    def refuse() -> None:
        raise tasks.DockerException("connection refused")

    sent: list[dict[str, object]] = []
    monkeypatch.setattr(tasks.redis.Redis, "from_url", lambda *_args, **_kwargs: FakeRedis())
    monkeypatch.setattr(tasks.docker, "from_env", refuse)
    monkeypatch.setattr(tasks.celery_app, "send_task", lambda _name, **options: sent.append(options))
    submission_id = str(uuid4())
    with sessions() as db:
        user = User(email="retry@example.com", password_hash="hash")
        problem = Problem(title="A+B", statement="Add numbers", time_limit_ms=1000)
        db.add_all([user, problem])
        db.flush()
        db.add(Case(problem_id=problem.id, ordinal=1, input="1 2\n", expected_output="3\n"))
        db.add(
            Submission(
                id=submission_id,
                user_id=user.id,
                problem_id=problem.id,
                language_id="python3",
                source_code="print(3)",
            )
        )
        db.commit()

    for attempt in range(1, tasks.settings.SUBMISSION_MAX_ATTEMPTS):
        assert tasks.evaluate_submission.run(submission_id) == "retrying"
        assert len(sent) == attempt
        with sessions() as db:
            assert db.get(Submission, submission_id).status == SubmissionStatus.PENDING.value
    assert tasks.evaluate_submission.run(submission_id) == "error"
    assert len(sent) == tasks.settings.SUBMISSION_MAX_ATTEMPTS - 1
    assert sent[0]["countdown"] == tasks.RETRY_DELAY_SECONDS
    with sessions() as db:
        submission = db.get(Submission, submission_id)
        assert submission.status == SubmissionStatus.ERROR.value
        assert submission.finished_at is not None
    engine.dispose()
