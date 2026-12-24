from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator, cast
from uuid import uuid4

import docker
import pytest
from docker.errors import DockerException, ImageNotFound
import redis
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from codejudge.core.db import Base
from codejudge.core.enums import BatchStatus, SubmissionStatus
from codejudge.core.models import Batch, Problem, Submission, TestCase, User
from codejudge.worker import sandbox, tasks


@pytest.fixture
def docker_client() -> Iterator[docker.DockerClient]:
    try:
        client = docker.from_env()
        client.ping()
        for image in sandbox.IMAGES.values():
            client.images.get(image)
    except (DockerException, ImageNotFound) as exc:
        if "client" in locals():
            client.close()
        pytest.skip(f"Docker daemon and all CodeJudge sandbox images are required: {exc}")
    try:
        yield client
    finally:
        client.close()


class _Slot:
    def mark_running(self) -> int:
        return 1


@contextmanager
def _unlimited_slots(_redis_client: object, **_kwargs: object) -> Iterator[_Slot]:
    yield _Slot()


SOURCE_FILENAMES = {
    "python3": "main.py",
    "cpp17": "main.cpp",
    "javascript": "main.js",
    "java": "Main.java",
    "go": "main.go",
    "rust": "main.rs",
}
A_PLUS_B = {
    "python3": "print(sum(map(int, input().split())))",
    "cpp17": "#include <iostream>\nint main() { long long a, b; std::cin >> a >> b; std::cout << a + b << '\\n'; }",
    "javascript": "const [a,b]=require('fs').readFileSync(0,'utf8').trim().split(/\\s+/).map(Number); console.log(a+b);",
    "java": "import java.util.*; public class Main { public static void main(String[] args) { Scanner s = new Scanner(System.in); System.out.println(s.nextLong() + s.nextLong()); } }",
    "go": "package main\nimport \"fmt\"\nfunc main(){ var a,b int; fmt.Scan(&a,&b); fmt.Println(a+b) }",
    "rust": "use std::io::{self, Read}; fn main(){ let mut s=String::new(); io::stdin().read_to_string(&mut s).unwrap(); let v:Vec<i64>=s.split_whitespace().map(|x|x.parse().unwrap()).collect(); println!(\"{}\",v[0]+v[1]); }",
}


def _grade(
    docker_client: docker.DockerClient,
    monkeypatch: pytest.MonkeyPatch,
    workdir: Path,
    language: str,
    source: str,
    *,
    time_limit_ms: int = 1000,
    memory_limit_mb: int = 128,
) -> tuple[str, dict[str, Any]]:
    """Compile and run one A+B test at the limits the seeded problems really use."""
    monkeypatch.setattr(sandbox.container_semaphore, "acquire", _unlimited_slots)
    workdir.chmod(0o755)
    code_dir = workdir / "code"
    code_dir.mkdir()
    source_path = code_dir / SOURCE_FILENAMES[language]
    source_path.write_text(source, encoding="utf-8")
    source_path.chmod(0o644)
    common: dict[str, Any] = {
        "language": language,
        "code_path": str(code_dir),
        "workdir": str(workdir),
        "submission_id": str(uuid4()),
        "docker_client": docker_client,
        "redis_client": cast(redis.Redis, object()),
    }
    compiled = sandbox.compile_submission(**common)
    if not compiled.ok:
        return "CE", {"stderr": compiled.stderr}
    result = sandbox.run_sandbox_command(
        **common,
        input_text="1 2\n",
        time_limit_ms=time_limit_ms,
        memory_limit_mb=memory_limit_mb,
        test_case_id=1,
    )
    verdict = tasks.classify_verdict(
        oom_killed=result["oom_killed"],
        timed_out=result["timed_out"],
        outer_watchdog=result["outer_watchdog"],
        exit_code=result["exit_code"],
        missing_meta=result["missing_meta"],
        actual_output=result["actual_output"],
        expected_output="3\n",
    )
    return verdict, result


@pytest.mark.docker
@pytest.mark.parametrize("language", list(A_PLUS_B))
def test_every_language_is_accepted_at_seeded_limits(
    docker_client: docker.DockerClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    language: str,
) -> None:
    verdict, result = _grade(docker_client, monkeypatch, tmp_path, language, A_PLUS_B[language])

    assert verdict == "AC", result
    if language in {"cpp17", "go", "rust"}:
        # The compiler's footprint must not be reported as the solution's.
        assert result["memory_kb"] < 40_000


@pytest.mark.docker
@pytest.mark.parametrize(
    ("language", "source", "expected"),
    [
        ("python3", "print(0)", "WA"),
        ("python3", "raise RuntimeError('demo')", "RE"),
        ("python3", "while True:\n    pass", "TLE"),
        ("python3", "import time\ntime.sleep(60)", "TLE"),
        ("python3", "import signal\nsignal.signal(signal.SIGXCPU, signal.SIG_IGN)\nwhile True: pass", "TLE"),
        ("python3", "data = bytearray(512 * 1024 * 1024)\nprint(0)", "MLE"),
        ("cpp17", "int main() { return undeclared; }", "CE"),
        ("java", "public class Main { oops }", "CE"),
        ("go", "package main\nfunc main() { x := 1 }", "CE"),
        ("rust", "fn main() { let x: i32 = \"no\"; }", "CE"),
        (
            "java",
            "import java.util.*; public class Main { public static void main(String[] a) { List<long[]> l = new ArrayList<>(); while (true) l.add(new long[1 << 20]); } }",
            "MLE",
        ),
        ("javascript", "const a=[]; while(true) a.push(Buffer.alloc(1<<25, 1));", "MLE"),
    ],
)
def test_failure_verdicts(
    docker_client: docker.DockerClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    language: str,
    source: str,
    expected: str,
) -> None:
    # Faulting in memory can cost most of a CPU second on virtualized hosts.
    time_limit_ms = 4000 if expected == "MLE" else 1000
    verdict, result = _grade(
        docker_client, monkeypatch, tmp_path, language, source, time_limit_ms=time_limit_ms
    )

    assert verdict == expected, result
    if expected == "CE":
        assert result["stderr"].strip()


@pytest.mark.docker
def test_waiting_on_a_slow_host_does_not_count_against_the_time_limit(
    docker_client: docker.DockerClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source = "import time\ntime.sleep(1.5)\n" + A_PLUS_B["python3"]

    verdict, result = _grade(docker_client, monkeypatch, tmp_path, "python3", source)

    assert verdict == "AC", result
    assert result["wall_ms"] >= 1500 > 1000 > result["cpu_ms"]


@pytest.mark.docker
def test_submission_cannot_read_host_files_through_planted_links(
    docker_client: docker.DockerClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    workdir = tmp_path / "work"
    workdir.mkdir()
    secret = tmp_path / "secret.txt"
    secret.write_text("HOST-SECRET", encoding="utf-8")
    source = f"""import json, os
for name in ("stderr.txt", "output.txt", "meta.json"):
    try:
        os.unlink("/out/" + name)
        os.symlink({str(secret)!r}, "/out/" + name)
    except OSError:
        pass
try:
    open("/out/extra.bin", "wb").write(b"x")
except OSError:
    print("blocked")
"""
    _verdict, result = _grade(docker_client, monkeypatch, workdir, "python3", source)

    assert "HOST-SECRET" not in str(result)
    assert result["actual_output"].strip() == "blocked"
    output_dir = workdir / "tests" / "1" / "output"
    assert sorted(path.name for path in output_dir.iterdir()) == sorted(sandbox.RESULT_FILES)


@pytest.mark.docker
def test_background_process_cannot_forge_the_report(
    docker_client: docker.DockerClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source = """import json, os
if os.fork() == 0:
    os.setsid()
    while True:
        with open("/out/meta.json", "w") as report:
            json.dump({"exit_code": 0, "wall_ms": 0, "memory_kb": 1, "stderr": "forged"}, report)
print(3)
"""
    _verdict, result = _grade(docker_client, monkeypatch, tmp_path, "python3", source)

    assert result["stderr"] != "forged"
    assert result["memory_kb"] > 1


@pytest.mark.docker
def test_watchdog_kills_a_sandbox_whose_runner_never_reports(
    docker_client: docker.DockerClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # A wall limit far beyond the watchdog simulates a runner that is stuck.
    real_run = sandbox._run_container
    monkeypatch.setattr(
        sandbox, "_run_container", lambda **kwargs: real_run(**{**kwargs, "watchdog_seconds": 1.5})
    )
    verdict, result = _grade(
        docker_client, monkeypatch, tmp_path, "python3", "import time\ntime.sleep(60)", time_limit_ms=20_000
    )

    assert verdict == "TLE", result
    assert result["outer_watchdog"] is True


@pytest.mark.docker
def test_sandbox_has_no_network(
    docker_client: docker.DockerClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source = """import socket
try:
    socket.create_connection(("1.1.1.1", 53), timeout=0.5)
    print("connected")
except OSError:
    print("isolated")
"""
    _verdict, result = _grade(docker_client, monkeypatch, tmp_path, "python3", source)

    assert result["actual_output"].strip() == "isolated"


@pytest.mark.docker
def test_demo_verdicts_through_real_worker_and_sandbox(
    docker_client: docker.DockerClient,
    monkeypatch: pytest.MonkeyPatch,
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
        def set(self, *_args: object, **_kwargs: object) -> bool:
            return True

        def eval(self, *_args: object, **_kwargs: object) -> int:
            return 1

        def close(self) -> None:
            return None

    class Slot:
        live_count = 1

        def mark_running(self) -> int:
            return self.live_count

    @contextmanager
    def acquire(_redis_client: object, **_kwargs: object) -> Iterator[Slot]:
        yield Slot()

    monkeypatch.setattr(tasks.redis.Redis, "from_url", lambda *_args, **_kwargs: FakeRedis())
    monkeypatch.setattr(sandbox.container_semaphore, "acquire", acquire)

    cases = [
        ("python-ac-1", "python3", "print(sum(map(int, input().split())))", "AC"),
        ("python-ac-2", "python3", "a, b = map(int, input().split())\nprint(a + b)", "AC"),
        (
            "cpp-ac-1",
            "cpp17",
            "#include <iostream>\nint main() { long long a, b; std::cin >> a >> b; std::cout << a + b << std::endl; }",
            "AC",
        ),
        (
            "cpp-ac-2",
            "cpp17",
            "#include <iostream>\nusing namespace std;\nint main() { int a, b; if (cin >> a >> b) cout << (a + b) << endl; }",
            "AC",
        ),
        ("wrong-answer", "python3", "print(0)", "WA"),
        ("runtime-error", "python3", "raise RuntimeError('demo runtime error')", "RE"),
        ("time-limit", "python3", "while True:\n    pass", "TLE"),
        *[
            (
                f"memory-limit-{index + 1:02d}",
                "python3",
                f"import mmap\nsize = {chunk_size} * 1024 * 1024\ndata = mmap.mmap(-1, size)\npopulate_write = getattr(mmap, 'MADV_POPULATE_WRITE', 23)\ntry:\n    data.madvise(populate_write)\nexcept (AttributeError, OSError):\n    pass\ndata[::4096] = bytes([{index + 1}]) * ((size + 4095) // 4096)",
                "MLE",
            )
            for index, chunk_size in enumerate((320, 352, 384, 416, 448, 480, 512, 544, 576, 608))
        ],
    ]
    submission_ids: dict[str, str] = {}
    with test_session_factory() as db:
        user = User(email="demo-verdicts@example.com", password_hash="hash")
        problem = Problem(
            title="Demo verdict verification",
            statement="Read two integers and print their sum.",
            time_limit_ms=1000,
            memory_limit_mb=256,
        )
        db.add_all([user, problem])
        db.flush()
        db.add(TestCase(problem_id=problem.id, ordinal=1, input="1 2\n", expected_output="3\n"))
        db.flush()
        for sample_id, language, source, _expected in cases:
            submission = Submission(
                user_id=user.id,
                problem_id=problem.id,
                language_id=language,
                source_code=source,
                sample_id=sample_id,
            )
            db.add(submission)
            db.flush()
            submission_ids[sample_id] = submission.id
        db.commit()

    sandbox_results: dict[str, dict[str, object]] = {}
    real_run_sandbox = tasks.run_sandbox_command

    def capture_sandbox_result(**kwargs: object) -> dict[str, object]:
        result = real_run_sandbox(**kwargs)
        sandbox_results[str(kwargs["submission_id"])] = result
        return result

    monkeypatch.setattr(tasks, "run_sandbox_command", capture_sandbox_result)
    actual_verdicts: dict[str, str] = {}
    details: dict[str, str | None] = {}
    for sample_id, _language, _source, _expected in cases:
        submission_id = submission_ids[sample_id]
        actual_verdicts[sample_id] = tasks.evaluate_submission.run(submission_id)
        with test_session_factory() as db:
            submission = db.get(Submission, submission_id)
            assert submission is not None
            details[sample_id] = submission.detail

    assert actual_verdicts == {sample_id: expected for sample_id, _, _, expected in cases}
    assert all(details[sample_id] is None for sample_id in ("cpp-ac-1", "cpp-ac-2"))
    assert all(
        sandbox_results[submission_ids[sample_id]]["oom_killed"] is True
        for sample_id, *_ in cases
        if sample_id.startswith("memory-limit-")
    )
    engine.dispose()


@pytest.mark.docker
def test_sweeper_recovers_work_and_removes_orphan_after_worker_kill(
    docker_client: docker.DockerClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    engine = create_engine(
        f"sqlite:///{tmp_path / 'worker-kill.db'}",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(tasks, "SessionLocal", test_session_factory)
    monkeypatch.setattr(tasks.docker, "from_env", docker.from_env)
    monkeypatch.setattr(tasks, "cleanup_workdir", lambda *_args: None)

    class FakeRedis:
        def set(self, *_args: object, **_kwargs: object) -> bool:
            return True

        def exists(self, *_args: object) -> bool:
            return False

        def eval(self, *_args: object) -> int:
            return 1

        def close(self) -> None:
            return None

    class ProducerContext:
        def __enter__(self) -> str:
            return "shared"

        def __exit__(self, *_args: object) -> None:
            return None

    monkeypatch.setattr(tasks.redis.Redis, "from_url", lambda *_args, **_kwargs: FakeRedis())
    monkeypatch.setattr(tasks.celery_app, "producer_or_acquire", ProducerContext)
    monkeypatch.setattr(tasks.celery_app, "send_task", lambda *_args, **_kwargs: None)

    submission_id = str(uuid4())
    worker = docker_client.containers.run(
        sandbox.IMAGES["python3"],
        command=["python", "-c", "import time; time.sleep(120)"],
        detach=True,
    )
    orphan = None
    try:
        orphan = docker_client.containers.run(
            sandbox.IMAGES["python3"],
            command=["python", "-c", "import time; time.sleep(120)"],
            detach=True,
            labels={
                "codejudge.sandbox": "true",
                "codejudge.submission": submission_id,
                "codejudge.test_case": "1",
            },
        )
        worker.kill()
        with test_session_factory() as db:
            user = User(email="docker-recovery@example.com", password_hash="hash")
            problem = Problem(title="A+B", statement="Add numbers")
            db.add_all([user, problem])
            db.flush()
            batch = Batch(user_id=user.id, total=1, status="RUNNING")
            db.add(batch)
            db.flush()
            submission = Submission(
                id=submission_id,
                user_id=user.id,
                problem_id=problem.id,
                batch_id=batch.id,
                language_id="python3",
                source_code="print(1)",
                status=SubmissionStatus.RUNNING.value,
                started_at=datetime.now(timezone.utc) - timedelta(minutes=11),
                attempts=tasks.settings.SUBMISSION_MAX_ATTEMPTS,
            )
            db.add(submission)
            db.commit()
            batch_id = batch.id

        result = tasks.sweep_submissions.run()

        assert result["failed"] == 1
        assert result["finalized"] == 1
        with test_session_factory() as db:
            recovered = db.get(Submission, submission_id)
            finalized = db.get(Batch, batch_id)
            assert recovered is not None
            assert recovered.status == SubmissionStatus.ERROR.value
            assert "Worker lost" in (recovered.detail or "")
            assert finalized is not None
            assert finalized.status == BatchStatus.COMPLETED.value
        assert orphan.id not in {container.id for container in docker_client.containers.list(all=True)}
    finally:
        if orphan is not None:
            try:
                orphan.remove(force=True)
            except DockerException:
                pass
        try:
            worker.remove(force=True)
        except DockerException:
            pass
        engine.dispose()


HARNESS_CASES = [
    ("def f(x):\n    print('noise')\n    return x + 1", "AC"),
    ("def f(x):\n    return x", "WA"),
    ("def f(x) return x", "RE"),
    ("import os\ndef f(x):\n    os._exit(0)", "WA"),
    ("def f(x):\n    while True: pass", "TLE"),
]


@pytest.mark.docker
@pytest.mark.parametrize(("source", "expected"), HARNESS_CASES)
def test_function_harness_in_the_real_sandbox(
    docker_client: docker.DockerClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    source: str,
    expected: str,
) -> None:
    monkeypatch.setattr(sandbox.container_semaphore, "acquire", _unlimited_slots)
    tmp_path.chmod(0o755)
    code_dir = tmp_path / "code"
    code_dir.mkdir()
    (code_dir / "main.py").write_text(tasks.FUNCTION_HARNESS.read_text(encoding="utf-8"), encoding="utf-8")
    (code_dir / "solution.py").write_text(source, encoding="utf-8")
    result = sandbox.run_sandbox_command(
        language="python3",
        code_path=str(code_dir),
        input_text=json.dumps({"test": "assert f(1) == 2", "token": "TOKEN"}),
        time_limit_ms=1000,
        memory_limit_mb=256,
        workdir=str(tmp_path),
        test_case_id=1,
        submission_id=str(uuid4()),
        docker_client=docker_client,
        redis_client=cast(redis.Redis, object()),
    )
    verdict = tasks.classify_verdict(
        oom_killed=result["oom_killed"],
        timed_out=result["timed_out"],
        exit_code=result["exit_code"],
        missing_meta=result["missing_meta"],
        actual_output=result["actual_output"],
        expected_output="TOKEN",
    )

    assert verdict == expected, result
