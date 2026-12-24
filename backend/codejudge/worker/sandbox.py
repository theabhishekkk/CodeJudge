from __future__ import annotations

import json
import logging
import math
import os
import stat
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

import docker
import redis
from docker.errors import DockerException, ImageNotFound
from docker.types import Ulimit
from requests.exceptions import ConnectionError as RequestsConnectionError
from requests.exceptions import ReadTimeout

from codejudge.core.config import get_settings

from .capacity import container_semaphore

settings = get_settings()
logger = logging.getLogger(__name__)

META_LIMIT_BYTES = 64 * 1024
OUTPUT_LIMIT_BYTES = 10 * 1024 * 1024
STDERR_LIMIT_BYTES = 4096
RESULT_FILES = ("meta.json", "output.txt", "stderr.txt")
# The tag is bumped whenever the runner contract changes, so a worker never drives a stale image.
IMAGES = {
    "python3": "codejudge-py:2",
    "cpp17": "codejudge-cpp:2",
    "javascript": "codejudge-js:2",
    "java": "codejudge-java:2",
    "go": "codejudge-go:2",
    "rust": "codejudge-rust:2",
}
COMPILE_TIMEOUT_SECONDS = {"cpp17": 20, "java": 30, "go": 60, "rust": 45}
# Node and the JVM spend up to a second of CPU time starting on a busy host, before any submitted
# code runs. Without an allowance, correct solutions fail one-second limits.
STARTUP_ALLOWANCE_MS = {"javascript": 1000, "java": 1000}


def cpu_limit_ms(language: str, time_limit_ms: int) -> int:
    """The problem's limit plus the start-up allowance of the language's virtual machine."""
    return time_limit_ms + STARTUP_ALLOWANCE_MS.get(language, 0)


def wall_limit_ms(time_limit_ms: int) -> int:
    """Generous cap on elapsed time; the problem's limit itself applies to CPU time."""
    return time_limit_ms * 3 + 1000


class SandboxExecutionError(RuntimeError):
    pass


@dataclass(frozen=True)
class CompileResult:
    ok: bool
    stderr: str = ""


@dataclass(frozen=True)
class _ContainerOutcome:
    state: dict[str, Any]
    metadata: dict[str, Any]
    watchdog_fired: bool
    concurrent_containers: int


def needs_compilation(language: str) -> bool:
    return language in COMPILE_TIMEOUT_SECONDS


def _read_text(path: Path, *, limit: int) -> str:
    """Read a sandbox-written file without ever following a link planted by a submission."""
    try:
        if not stat.S_ISREG(os.lstat(path).st_mode):
            return ""
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        return ""
    with os.fdopen(descriptor, "rb") as file:
        return file.read(limit).decode("utf-8", errors="replace")


def _read_metadata(output_dir: Path) -> dict[str, Any]:
    try:
        metadata = json.loads(_read_text(output_dir / "meta.json", limit=META_LIMIT_BYTES))
    except json.JSONDecodeError:
        return {}
    return metadata if isinstance(metadata, dict) else {}


def _metadata_stderr(metadata: dict[str, Any]) -> str:
    stderr = metadata.get("stderr")
    if not isinstance(stderr, str):
        return ""
    # PostgreSQL text columns cannot hold NUL characters.
    encoded = stderr.replace("\x00", "").encode("utf-8", errors="replace")
    return encoded[:STDERR_LIMIT_BYTES].decode("utf-8", errors="replace")


def _prepare_output_dir(path: Path) -> None:
    """Pre-create the report files so the sandbox can write them but not add or replace any."""
    path.mkdir(parents=True, exist_ok=True)
    for name in RESULT_FILES:
        result_file = path / name
        result_file.write_bytes(b"")
        result_file.chmod(0o666)
    path.chmod(0o755)


def _run_container(
    *,
    client: docker.DockerClient,
    redis_client: redis.Redis,
    image: str,
    environment: dict[str, str],
    volumes: dict[str, dict[str, str]],
    output_dir: Path,
    memory_limit_mb: int,
    tmpfs_size_mb: int,
    watchdog_seconds: float,
    labels: dict[str, str],
    exclusive: bool = False,
) -> _ContainerOutcome:
    container = None
    try:
        with container_semaphore.acquire(
            redis_client,
            lease_seconds=max(120, math.ceil(watchdog_seconds) + 20),
            exclusive=exclusive,
        ) as slot:
            container = client.containers.run(
                image=image,
                command=["python3", "/runner/runner.py"],
                detach=True,
                network_disabled=True,
                mem_limit=f"{max(1, memory_limit_mb)}m",
                memswap_limit=f"{max(1, memory_limit_mb)}m",
                nano_cpus=int(settings.SANDBOX_CPUS * 1_000_000_000),
                pids_limit=64,
                read_only=True,
                tmpfs={"/tmp": f"rw,noexec,nosuid,size={tmpfs_size_mb}m"},
                user="65534:65534",
                cap_drop=["ALL"],
                security_opt=["no-new-privileges"],
                ulimits=[Ulimit(name="nofile", soft=256, hard=256)],
                environment={
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "HOME": "/tmp",
                    "TMPDIR": "/tmp",
                    **environment,
                },
                volumes=volumes,
                labels={"codejudge.sandbox": "true", **labels},
                runtime=settings.SANDBOX_RUNTIME or None,
                auto_remove=False,
            )
            concurrent_containers = slot.mark_running()
            watchdog_fired = False
            try:
                container.wait(timeout=watchdog_seconds)
            except (ReadTimeout, RequestsConnectionError):
                watchdog_fired = True
                container.kill()
            container.reload()
            state = container.attrs.get("State", {})
            return _ContainerOutcome(
                state=state,
                metadata=_read_metadata(output_dir),
                watchdog_fired=watchdog_fired,
                concurrent_containers=concurrent_containers,
            )
    except ImageNotFound as exc:
        raise SandboxExecutionError(f"Sandbox image is not built: {image}") from exc
    except DockerException as exc:
        raise SandboxExecutionError("Sandbox container execution failed") from exc
    finally:
        if container is not None:
            try:
                container.remove(force=True)
            except DockerException:
                logger.exception("Could not remove sandbox container %s", container.id)


@contextmanager
def _clients(
    docker_client: docker.DockerClient | None,
    redis_client: redis.Redis | None,
) -> Iterator[tuple[docker.DockerClient, redis.Redis]]:
    client = docker_client or docker.from_env()
    redis_connection = redis_client or redis.Redis.from_url(settings.REDIS_URL)
    try:
        yield client, redis_connection
    finally:
        if docker_client is None:
            client.close()
        if redis_client is None:
            redis_connection.close()


def _image_for(language: str) -> str:
    image = IMAGES.get(language)
    if image is None:
        raise SandboxExecutionError(f"Unsupported language: {language}")
    return image


def compile_submission(
    language: str,
    code_path: str,
    workdir: str,
    submission_id: str,
    docker_client: docker.DockerClient | None = None,
    redis_client: redis.Redis | None = None,
) -> CompileResult:
    """Compile once, in its own container, under compiler limits rather than the problem's."""
    image = _image_for(language)
    if not needs_compilation(language):
        return CompileResult(ok=True)

    build_dir = Path(workdir) / "build"
    output_dir = Path(workdir) / "compile"
    build_dir.mkdir(parents=True, exist_ok=True)
    build_dir.chmod(0o777)
    _prepare_output_dir(output_dir)
    timeout_seconds = COMPILE_TIMEOUT_SECONDS[language]
    with _clients(docker_client, redis_client) as (client, redis_connection):
        outcome = _run_container(
            client=client,
            redis_client=redis_connection,
            image=image,
            environment={
                "RUN_PHASE": "compile",
                "CODE_LANGUAGE": language,
                "COMPILE_TIMEOUT_SECONDS": str(timeout_seconds),
            },
            volumes={
                str(Path(code_path).resolve()): {"bind": "/code", "mode": "ro"},
                str(build_dir.resolve()): {"bind": "/build", "mode": "rw"},
                str(output_dir.resolve()): {"bind": "/out", "mode": "rw"},
            },
            output_dir=output_dir,
            memory_limit_mb=settings.COMPILE_MEMORY_MB,
            tmpfs_size_mb=128,
            watchdog_seconds=timeout_seconds + 5,
            labels={"codejudge.submission": submission_id, "codejudge.phase": "compile"},
        )
    # From here on the sandbox user only ever sees the build directory read-only.
    build_dir.chmod(0o755)
    if outcome.metadata.get("exit_code") == 0:
        return CompileResult(ok=True)
    if outcome.watchdog_fired:
        return CompileResult(ok=False, stderr="compile timed out")
    if outcome.state.get("OOMKilled"):
        return CompileResult(ok=False, stderr="compiler exceeded its memory limit")
    return CompileResult(ok=False, stderr=_metadata_stderr(outcome.metadata) or "compiler failed")


def run_sandbox_command(
    language: str,
    code_path: str,
    input_text: str,
    time_limit_ms: int,
    memory_limit_mb: int,
    workdir: str,
    test_case_id: int,
    submission_id: str,
    docker_client: docker.DockerClient | None = None,
    redis_client: redis.Redis | None = None,
    exclusive: bool = False,
) -> dict[str, Any]:
    """Run one test. Compiled languages must have gone through ``compile_submission`` first.

    ``exclusive`` runs it while no other sandbox is active on this host.
    """
    image = _image_for(language)
    limit_ms = cpu_limit_ms(language, time_limit_ms)
    test_dir = Path(workdir) / "tests" / str(test_case_id)
    input_dir = test_dir / "input"
    output_dir = test_dir / "output"
    input_dir.mkdir(parents=True, exist_ok=True)
    input_dir.chmod(0o755)
    (input_dir / "input.txt").write_text(input_text, encoding="utf-8", newline="")
    (input_dir / "input.txt").chmod(0o644)
    _prepare_output_dir(output_dir)

    volumes = {
        str(input_dir.resolve()): {"bind": "/data", "mode": "ro"},
        str(output_dir.resolve()): {"bind": "/out", "mode": "rw"},
    }
    if needs_compilation(language):
        volumes[str((Path(workdir) / "build").resolve())] = {"bind": "/build", "mode": "ro"}
    else:
        volumes[str(Path(code_path).resolve())] = {"bind": "/code", "mode": "ro"}

    with _clients(docker_client, redis_client) as (client, redis_connection):
        outcome = _run_container(
            client=client,
            redis_client=redis_connection,
            image=image,
            environment={
                "RUN_PHASE": "run",
                "CODE_LANGUAGE": language,
                "TIME_LIMIT_MS": str(limit_ms),
                "WALL_LIMIT_MS": str(wall_limit_ms(limit_ms)),
                "MEMORY_LIMIT_MB": str(memory_limit_mb),
            },
            volumes=volumes,
            output_dir=output_dir,
            memory_limit_mb=memory_limit_mb,
            tmpfs_size_mb=16,
            watchdog_seconds=wall_limit_ms(limit_ms) / 1000 + 5,
            labels={
                "codejudge.submission": submission_id,
                "codejudge.phase": "run",
                "codejudge.test_case": str(test_case_id),
            },
            exclusive=exclusive,
        )
    metadata = outcome.metadata
    return {
        "exit_code": metadata.get("exit_code", outcome.state.get("ExitCode")),
        "oom_killed": bool(outcome.state.get("OOMKilled")) or bool(metadata.get("memory_exhausted")),
        "outer_watchdog": outcome.watchdog_fired,
        "timed_out": bool(metadata.get("timed_out", False)),
        "missing_meta": not metadata,
        "actual_output": _read_text(output_dir / "output.txt", limit=OUTPUT_LIMIT_BYTES),
        "stderr": _metadata_stderr(metadata),
        "wall_ms": int(metadata.get("wall_ms", 0)),
        "cpu_ms": int(metadata.get("cpu_ms", 0)),
        "memory_kb": int(metadata.get("memory_kb", 0)),
        "concurrent_containers": outcome.concurrent_containers,
    }
