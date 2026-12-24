from __future__ import annotations

import json
import logging
import secrets
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from contextlib import contextmanager
from typing import Any, Iterator
from uuid import uuid4

import docker
import redis
from celery import shared_task
from docker.errors import DockerException
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from codejudge.core.config import get_settings
from codejudge.core.db import SessionLocal
from codejudge.core.enums import BatchStatus, SubmissionStatus, Verdict
from codejudge.core.models import Batch, Problem, RunResult, Submission, TestCase
from codejudge.core.verdict import classify_verdict
from codejudge.worker.celery_app import celery_app

from .sandbox import compile_submission, run_sandbox_command
from .workdir import cleanup_workdir, create_submission_workdir

logger = logging.getLogger(__name__)
settings = get_settings()
WORKER_LEASE_SECONDS = 60
RETRY_DELAY_SECONDS = 5
FUNCTION_HARNESS = Path(__file__).with_name("runner") / "function_harness.py"
LEASE_RENEW_SCRIPT = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
  return redis.call('EXPIRE', KEYS[1], ARGV[2])
end
return 0
"""
LEASE_RELEASE_SCRIPT = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
  return redis.call('DEL', KEYS[1])
end
return 0
"""


def _upsert_run_result(db: Session, values: dict[str, Any]) -> None:
    dialect = db.get_bind().dialect.name
    insert = postgresql_insert if dialect == "postgresql" else sqlite_insert if dialect == "sqlite" else None
    if insert is None:
        result = (
            db.query(RunResult)
            .filter(
                RunResult.submission_id == values["submission_id"],
                RunResult.test_case_id == values["test_case_id"],
            )
            .first()
        )
        if result is None:
            db.add(RunResult(**values))
        else:
            for key, value in values.items():
                if key not in {"submission_id", "test_case_id"}:
                    setattr(result, key, value)
        db.commit()
        return

    update_values = {
        key: value
        for key, value in values.items()
        if key not in {"submission_id", "test_case_id"}
    }
    statement = insert(RunResult).values(**values).on_conflict_do_update(
        index_elements=["submission_id", "test_case_id"],
        set_=update_values,
    )
    db.execute(statement)
    db.commit()


@contextmanager
def _submission_worker_lease(client: redis.Redis, submission_id: str) -> Iterator[bool]:
    key = f"codejudge:submission-worker:{submission_id}"
    token = str(uuid4())
    acquired = bool(client.set(key, token, nx=True, ex=WORKER_LEASE_SECONDS))
    if not acquired:
        yield False
        return

    stopped = threading.Event()
    heartbeat_errors: list[Exception] = []

    def renew_lease() -> None:
        while not stopped.wait(WORKER_LEASE_SECONDS / 3):
            try:
                renewed = client.eval(
                    LEASE_RENEW_SCRIPT,
                    1,
                    key,
                    token,
                    WORKER_LEASE_SECONDS,
                )
                if not renewed:
                    heartbeat_errors.append(RuntimeError("Submission worker lease was lost"))
                    return
            except redis.RedisError as exc:
                heartbeat_errors.append(exc)
                logger.exception("Could not renew worker lease for submission %s", submission_id)
                return

    heartbeat = threading.Thread(target=renew_lease, name="submission-worker-lease", daemon=True)
    heartbeat.start()
    body_error: BaseException | None = None
    try:
        yield True
    except BaseException as exc:
        body_error = exc
        raise
    finally:
        stopped.set()
        heartbeat.join()
        try:
            client.eval(LEASE_RELEASE_SCRIPT, 1, key, token)
        except redis.RedisError:
            logger.exception("Could not release worker lease for submission %s", submission_id)
        if heartbeat_errors and body_error is None:
            raise RuntimeError("Submission worker lease was lost") from heartbeat_errors[0]


def _finalize_batch(db: Session, batch_id: str | None) -> None:
    """Close a batch as soon as its last submission is terminal.

    Every worker commits its own submission before calling this, so whichever commits last
    sees no active rows. The periodic sweeper remains the safety net for lost workers.
    """
    if batch_id is None:
        return
    remaining = {
        status
        for (status,) in db.query(Submission.status)
        .filter(Submission.batch_id == batch_id)
        .distinct()
    }
    if remaining & {SubmissionStatus.PENDING.value, SubmissionStatus.RUNNING.value}:
        return
    cancelled = SubmissionStatus.CANCELLED.value in remaining
    db.execute(
        update(Batch)
        .where(Batch.id == batch_id, Batch.status == BatchStatus.RUNNING.value)
        .values(
            status=BatchStatus.CANCELLED.value if cancelled else BatchStatus.COMPLETED.value,
            finished_at=datetime.now(timezone.utc),
        )
    )
    db.commit()


def _failure_detail(verdict: str, stderr: str, is_hidden: bool) -> str | None:
    if verdict == Verdict.TLE.value:
        return "time limit exceeded"
    if verdict == Verdict.MLE.value:
        return "memory limit exceeded"
    if verdict == Verdict.RE.value:
        # A program can echo its input to stderr, so only show it for public samples.
        return f"runtime error: {stderr}" if stderr and not is_hidden else "runtime error"
    return None


def _run_test(run: dict[str, Any], expected_output: str) -> tuple[dict[str, Any], str]:
    result = run_sandbox_command(**run)
    verdict = classify_verdict(
        oom_killed=result["oom_killed"],
        timed_out=result["timed_out"],
        outer_watchdog=result["outer_watchdog"],
        exit_code=result["exit_code"],
        missing_meta=result["missing_meta"],
        actual_output=result["actual_output"],
        expected_output=expected_output,
    )
    return result, verdict


@shared_task(bind=True, name="codejudge.worker.tasks.evaluate_submission")
def evaluate_submission(self: Any, submission_id: str) -> str:
    db: Session = SessionLocal()
    redis_client = redis.Redis.from_url(settings.REDIS_URL)
    docker_client: docker.DockerClient | None = None
    workdir: Path | None = None
    batch_id: str | None = None
    try:
        with _submission_worker_lease(redis_client, submission_id) as lease_acquired:
            if not lease_acquired:
                return "already-running"

            submission = db.query(Submission).filter(Submission.id == submission_id).first()
            if submission is None:
                return "missing"
            if submission.status == SubmissionStatus.CANCELLED.value:
                return "cancelled"
            if submission.status == SubmissionStatus.COMPLETED.value:
                return "already-completed"
            batch_id = submission.batch_id

            now = datetime.now(timezone.utc)
            started = db.execute(
                update(Submission)
                .where(Submission.id == submission_id)
                .where(
                    Submission.status.in_(
                        (SubmissionStatus.PENDING.value, SubmissionStatus.RUNNING.value)
                    )
                )
                .values(
                    status=SubmissionStatus.RUNNING.value,
                    detail=None,
                    started_at=now,
                    attempts=Submission.attempts + 1,
                )
            )
            if started.rowcount != 1:
                db.rollback()
                return "not-pending"
            db.commit()

            problem = db.query(Problem).filter(Problem.id == submission.problem_id).first()
            if problem is None:
                db.execute(
                    update(Submission)
                    .where(Submission.id == submission_id)
                    .where(Submission.status == SubmissionStatus.RUNNING.value)
                    .values(
                        status=SubmissionStatus.ERROR.value,
                        detail="Problem not found",
                        finished_at=datetime.now(timezone.utc),
                    )
                )
                db.commit()
                _finalize_batch(db, batch_id)
                return "missing-problem"

            tests = (
                db.query(TestCase)
                .filter(TestCase.problem_id == problem.id)
                .order_by(TestCase.ordinal)
                .all()
            )
            if not tests:
                raise RuntimeError("Problem has no test cases")
            # Return the connection to the pool: sandboxes run for seconds, and holding one each
            # would cap the whole fleet at PostgreSQL's connection limit.
            db.expunge_all()
            db.rollback()

            docker_client = docker.from_env()
            workdir = Path(settings.SANDBOX_WORKDIR) / submission_id
            cleanup_workdir(workdir)
            workdir = create_submission_workdir(settings.SANDBOX_WORKDIR, submission_id)
            code_dir = workdir / "code"
            source_filename = {
                "python3": "main.py",
                "cpp17": "main.cpp",
                "javascript": "main.js",
                "java": "Main.java",
                "go": "main.go",
                "rust": "main.rs",
            }.get(submission.language_id)
            if source_filename is None:
                raise RuntimeError(f"Unsupported language: {submission.language_id}")
            sources = {source_filename: submission.source_code}
            if problem.entry_point:
                if submission.language_id != "python3":
                    raise RuntimeError("Function problems support Python only")
                sources = {
                    "main.py": FUNCTION_HARNESS.read_text(encoding="utf-8"),
                    "solution.py": submission.source_code,
                }
            for filename, source in sources.items():
                source_path = code_dir / filename
                source_path.write_text(source, encoding="utf-8")
                source_path.chmod(0o644)

            max_time_ms = 0
            max_memory_kb = 0
            final_verdict = Verdict.AC.value
            final_detail: str | None = None
            compiled = compile_submission(
                language=submission.language_id,
                code_path=str(code_dir),
                workdir=str(workdir),
                submission_id=submission_id,
                docker_client=docker_client,
                redis_client=redis_client,
            )
            if not compiled.ok:
                final_verdict = Verdict.CE.value
                final_detail = f"compile error: {compiled.stderr}"
                tests = []
            for test in tests:
                input_text, expected_output = test.input, test.expected_output
                if problem.entry_point:
                    # A new token each time, so no output can be right by coincidence.
                    expected_output = secrets.token_hex(16)
                    input_text = json.dumps({"test": test.input, "token": expected_output})
                run: dict[str, Any] = {
                    "language": submission.language_id,
                    "code_path": str(code_dir),
                    "input_text": input_text,
                    "time_limit_ms": problem.time_limit_ms,
                    "memory_limit_mb": problem.memory_limit_mb,
                    "workdir": str(workdir),
                    "test_case_id": test.id,
                    "submission_id": submission_id,
                    "docker_client": docker_client,
                    "redis_client": redis_client,
                }
                result, verdict = _run_test(run, expected_output)
                if (
                    verdict == Verdict.TLE.value
                    and settings.CONFIRM_TIMEOUTS
                    and settings.MAX_PARALLEL_CONTAINERS > 1
                ):
                    # Programs that share a physical core slow each other down, and that shows up
                    # as CPU time. Only a timeout on an otherwise idle host is the program's own.
                    result, verdict = _run_test({**run, "exclusive": True}, expected_output)
                wall_ms = int(result["wall_ms"])
                cpu_ms = int(result["cpu_ms"])
                memory_kb = int(result["memory_kb"])
                max_time_ms = max(max_time_ms, wall_ms)
                max_memory_kb = max(max_memory_kb, memory_kb)

                _upsert_run_result(
                    db,
                    {
                        "submission_id": submission_id,
                        "test_case_id": test.id,
                        "verdict": verdict,
                        "wall_ms": wall_ms,
                        "cpu_ms": cpu_ms,
                        "memory_kb": memory_kb,
                        "exit_code": int(result["exit_code"] if result["exit_code"] is not None else -1),
                        "concurrent_containers": int(result["concurrent_containers"]),
                    },
                )

                if verdict != Verdict.AC.value and final_verdict == Verdict.AC.value:
                    final_verdict = verdict
                    final_detail = _failure_detail(verdict, str(result["stderr"]), test.is_hidden)
                    if settings.STOP_ON_FIRST_FAIL:
                        break

            db.execute(
                update(Submission)
                .where(Submission.id == submission_id)
                .where(Submission.status == SubmissionStatus.RUNNING.value)
                .values(
                    status=SubmissionStatus.COMPLETED.value,
                    verdict=final_verdict,
                    detail=final_detail,
                    max_time_ms=max_time_ms,
                    max_memory_kb=max_memory_kb,
                    finished_at=datetime.now(timezone.utc),
                )
            )
            db.commit()
            _finalize_batch(db, batch_id)
            return final_verdict
    except Exception:
        db.rollback()
        logger.exception("Submission evaluation failed for %s", submission_id)
        if _retry_after_error(db, submission_id):
            return "retrying"
        db.execute(
            update(Submission)
            .where(Submission.id == submission_id)
            .where(Submission.status == SubmissionStatus.RUNNING.value)
            .values(
                status=SubmissionStatus.ERROR.value,
                detail="Internal worker error",
                finished_at=datetime.now(timezone.utc),
            )
        )
        db.commit()
        _finalize_batch(db, batch_id)
        return "error"
    finally:
        if workdir is not None:
            cleanup_workdir(workdir)
        if docker_client is not None:
            docker_client.close()
        redis_client.close()
        db.close()


def _retry_after_error(db: Session, submission_id: str) -> bool:
    """Queue a submission again after an infrastructure error, such as a refused connection.

    Grading is idempotent, so one bad moment of a shared service must not cost a result. If the
    message cannot be sent either, the submission stays pending and the sweeper sends it later.
    """
    row = db.query(Submission.batch_id, Submission.attempts).filter(Submission.id == submission_id).first()
    if row is None or row.attempts >= settings.SUBMISSION_MAX_ATTEMPTS or _is_cancelled(db, row.batch_id):
        return False
    requeued = db.execute(
        update(Submission)
        .where(Submission.id == submission_id)
        .where(Submission.status.in_((SubmissionStatus.PENDING.value, SubmissionStatus.RUNNING.value)))
        .values(status=SubmissionStatus.PENDING.value, queued_at=datetime.now(timezone.utc))
    )
    db.commit()
    if requeued.rowcount != 1:
        return False
    try:
        celery_app.send_task(
            "codejudge.worker.tasks.evaluate_submission",
            args=[submission_id],
            task_id=submission_id,
            queue="codejudge",
            priority=1 if row.batch_id else 5,
            countdown=RETRY_DELAY_SECONDS,
        )
    except Exception:
        logger.exception("Could not requeue submission %s; the sweeper will", submission_id)
    return True


def _is_cancelled(db: Session, batch_id: str | None) -> bool:
    if batch_id is None:
        return False
    return (
        db.query(Submission.id)
        .filter(Submission.batch_id == batch_id, Submission.status == SubmissionStatus.CANCELLED.value)
        .first()
        is not None
    )


@shared_task(name="codejudge.worker.tasks.sweep_submissions")
def sweep_submissions() -> dict[str, int | str]:
    redis_client = redis.Redis.from_url(settings.REDIS_URL)
    db: Session = SessionLocal()
    lock_key = "codejudge:sweeper:lock"
    lock_token = str(uuid4())
    acquired = False
    try:
        acquired = bool(redis_client.set(lock_key, lock_token, nx=True, ex=55))
        if not acquired:
            return {"status": "locked", "republished": 0, "requeued": 0, "failed": 0, "finalized": 0}

        now = datetime.now(timezone.utc)
        stale_pending_at = now.timestamp() - settings.BATCH_STALE_PENDING_SECONDS
        stale_pending = (
            db.query(Submission.id, Submission.batch_id)
            .filter(
                Submission.status == SubmissionStatus.PENDING.value,
                Submission.queued_at < datetime.fromtimestamp(stale_pending_at, timezone.utc),
            )
            .order_by(Submission.queued_at)
            .limit(settings.BATCH_MAX_ITEMS)
            .all()
        )
        stale_running_at = now - timedelta(seconds=settings.WORKER_LOST_SECONDS)
        stale_running = (
            db.query(Submission.id, Submission.batch_id, Submission.attempts)
            .filter(
                Submission.status == SubmissionStatus.RUNNING.value,
                Submission.started_at < stale_running_at,
            )
            .all()
        )
        failed_count = 0
        requeued: list[tuple[str, str | None]] = []
        lost_worker_ids: list[str] = []
        for submission_id, batch_id, attempts in stale_running:
            worker_key = f"codejudge:submission-worker:{submission_id}"
            if redis_client.exists(worker_key):
                continue
            # Grading is idempotent, so lost work is simply graded again. The attempt limit
            # stops a submission that keeps taking workers down.
            retry = attempts < settings.SUBMISSION_MAX_ATTEMPTS and not _is_cancelled(db, batch_id)
            outcome: dict[str, Any] = (
                {"status": SubmissionStatus.PENDING.value, "queued_at": now}
                if retry
                else {
                    "status": SubmissionStatus.ERROR.value,
                    "detail": f"Worker lost while grading; gave up after {attempts} attempt(s)",
                    "finished_at": now,
                }
            )
            updated = db.execute(
                update(Submission)
                .where(
                    Submission.id == submission_id,
                    Submission.status == SubmissionStatus.RUNNING.value,
                    Submission.started_at < stale_running_at,
                )
                .values(**outcome)
            )
            if updated.rowcount:
                lost_worker_ids.append(submission_id)
                if retry:
                    requeued.append((submission_id, batch_id))
                else:
                    failed_count += 1

        if lost_worker_ids:
            try:
                docker_client = docker.from_env()
                try:
                    for submission_id in lost_worker_ids:
                        containers = docker_client.containers.list(
                            all=True,
                            filters={
                                "label": [
                                    "codejudge.sandbox=true",
                                    f"codejudge.submission={submission_id}",
                                ]
                            },
                        )
                        for container in containers:
                            try:
                                container.remove(force=True)
                            except DockerException:
                                logger.exception(
                                    "Could not remove orphan sandbox for submission %s",
                                    submission_id,
                                )
                        cleanup_workdir(Path(settings.SANDBOX_WORKDIR) / submission_id)
                finally:
                    docker_client.close()
            except DockerException:
                logger.exception("Could not connect to Docker to clean orphan sandboxes")

        running_batches = db.query(Batch).filter(Batch.status == "RUNNING").all()
        running_batch_ids = [batch.id for batch in running_batches]
        active_batch_ids = {
            batch_id
            for (batch_id,) in (
                db.query(Submission.batch_id)
                .filter(
                    Submission.batch_id.in_(running_batch_ids),
                    Submission.status.in_(
                        (SubmissionStatus.PENDING.value, SubmissionStatus.RUNNING.value)
                    ),
                )
                .distinct()
                .all()
            )
        } if running_batch_ids else set()
        cancelled_batch_ids = {
            batch_id
            for (batch_id,) in (
                db.query(Submission.batch_id)
                .filter(
                    Submission.batch_id.in_(running_batch_ids),
                    Submission.status == SubmissionStatus.CANCELLED.value,
                )
                .distinct()
                .all()
            )
        } if running_batch_ids else set()
        finalized_count = 0
        for batch in running_batches:
            if batch.id in active_batch_ids:
                continue
            batch.status = (
                BatchStatus.CANCELLED.value
                if batch.id in cancelled_batch_ids
                else BatchStatus.COMPLETED.value
            )
            batch.finished_at = now
            finalized_count += 1
        db.commit()

        republished = 0
        to_publish = [*requeued, *stale_pending]
        if to_publish:
            try:
                with celery_app.producer_or_acquire() as producer:
                    for submission_id, batch_id in to_publish:
                        try:
                            celery_app.send_task(
                                "codejudge.worker.tasks.evaluate_submission",
                                args=[submission_id],
                                task_id=submission_id,
                                queue="codejudge",
                                priority=1 if batch_id else 5,
                                producer=producer,
                            )
                            republished += 1
                        except Exception:
                            logger.exception("Could not republish stale submission %s", submission_id)
            except Exception:
                logger.exception("Could not open a producer for stale submissions")
        return {
            "status": "completed",
            "republished": republished,
            "requeued": len(requeued),
            "failed": failed_count,
            "finalized": finalized_count,
        }
    except Exception:
        db.rollback()
        logger.exception("Submission recovery sweep failed")
        raise
    finally:
        db.close()
        if acquired:
            try:
                redis_client.eval(LEASE_RELEASE_SCRIPT, 1, lock_key, lock_token)
            except redis.RedisError:
                logger.exception("Could not release submission recovery lock")
        redis_client.close()
