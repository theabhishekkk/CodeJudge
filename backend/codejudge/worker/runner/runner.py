"""Entry point inside every sandbox container.

``RUN_PHASE=compile`` builds the submission into ``/build``; ``RUN_PHASE=run`` executes it
once against ``/data/input.txt``. Both write their report to ``/out``. The host creates the
files in ``/out`` ahead of time and keeps the directory itself read-only for this user, so a
submission cannot replace a report with a symlink or fill the host disk with extra files.
"""

from __future__ import annotations

import json
import math
import os
import resource
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

OUTPUT_LIMIT_BYTES = 10 * 1024 * 1024
STDERR_LIMIT_BYTES = 4096
# Room the runner itself and kernel bookkeeping take out of the container's memory limit.
MEMORY_OVERHEAD_KB = 16 * 1024
BUILD_DIR = Path("/build")
OUTPUT_DIR = Path("/out")
HEAP_EXHAUSTED_MARKERS = {
    "java": b"java.lang.OutOfMemoryError",
    "javascript": b"JavaScript heap out of memory",
}
COMPILE_COMMANDS = {
    "cpp17": ["g++", "-std=c++17", "-O2", "-pipe", "/code/main.cpp", "-o", "/build/program"],
    "java": ["javac", "-encoding", "UTF-8", "-d", "/build", "/code/Main.java"],
    "go": ["go", "build", "-p=2", "-o", "/build/program", "/code/main.go"],
    "rust": ["rustc", "--edition=2021", "-O", "/code/main.rs", "-o", "/build/program"],
}


def run_command(language: str, memory_limit_mb: int) -> list[str] | None:
    if language == "python3":
        return [sys.executable, "-B", "/code/main.py"]
    if language == "javascript":
        return ["node", f"--max-old-space-size={memory_limit_mb}", "/code/main.js"]
    if language == "java":
        return [
            "java",
            "-XX:+UseSerialGC",
            "-XX:TieredStopAtLevel=1",
            "-XX:MaxRAMPercentage=70",
            "-Xss16m",
            "-cp",
            "/build",
            "Main",
        ]
    if language in COMPILE_COMMANDS:
        return ["/build/program"]
    return None


def _write_meta(payload: dict[str, Any]) -> None:
    (OUTPUT_DIR / "meta.json").write_text(json.dumps(payload), encoding="utf-8")


def _limit_child_resources() -> None:
    resource.setrlimit(resource.RLIMIT_FSIZE, (OUTPUT_LIMIT_BYTES, OUTPUT_LIMIT_BYTES))
    cpu_seconds = max(1, math.ceil(int(os.environ["TIME_LIMIT_MS"]) / 1000))
    # Only a backstop for endless loops. The kernel counts this limit in scheduler ticks, so on
    # a busy host it can fire while the program is still under its limit. The extra second
    # leaves the verdict to the precise CPU time that run_phase measures afterwards.
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds + 1, cpu_seconds + 2))


def _kill_leftover_processes() -> None:
    """Stop daemons left by the submission so they cannot tamper with its report."""
    if os.getpid() != 1:  # Outside a container, kill(-1) would hit unrelated processes.
        return
    try:
        os.kill(-1, signal.SIGKILL)
    except ProcessLookupError:
        pass


def compile_phase(language: str, timeout_seconds: float) -> int:
    command = COMPILE_COMMANDS.get(language)
    if command is None:
        _write_meta({"exit_code": 1, "stderr": "unsupported language"})
        return 1
    try:
        result = subprocess.run(command, capture_output=True, timeout=timeout_seconds, check=False)
        exit_code, stderr = result.returncode, result.stderr or result.stdout
    except subprocess.TimeoutExpired:
        exit_code, stderr = 1, b"compile timed out"
    _write_meta(
        {
            "exit_code": exit_code,
            "stderr": stderr[:STDERR_LIMIT_BYTES].decode("utf-8", errors="replace"),
        }
    )
    return 0 if exit_code == 0 else 1


def run_phase(language: str, time_limit_ms: int, wall_limit_ms: int, memory_limit_mb: int) -> int:
    """Run one test, limiting CPU time to ``time_limit_ms``.

    CPU time depends far less on how busy the host is than wall time does. The wall limit
    only stops programs that sleep or block.
    """
    command = run_command(language, memory_limit_mb)
    if command is None:
        _write_meta({"exit_code": 1, "stderr": "unsupported language"})
        return 1

    stderr_path = OUTPUT_DIR / "stderr.txt"
    timed_out = False
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.perf_counter()
    try:
        with (
            open("/data/input.txt", "rb") as stdin,
            (OUTPUT_DIR / "output.txt").open("wb") as stdout,
            stderr_path.open("wb") as stderr,
        ):
            process = subprocess.Popen(
                command,
                stdin=stdin,
                stdout=stdout,
                stderr=stderr,
                start_new_session=True,
                preexec_fn=_limit_child_resources,
            )
            try:
                exit_code = process.wait(timeout=wall_limit_ms / 1000)
            except subprocess.TimeoutExpired:
                timed_out = True
                os.killpg(process.pid, signal.SIGKILL)
                exit_code = process.wait()
    except Exception as exc:
        stderr_path.write_text(str(exc)[:STDERR_LIMIT_BYTES], encoding="utf-8")
        exit_code = 1
    elapsed_ms = int((time.perf_counter() - start) * 1000)
    _kill_leftover_processes()

    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu_seconds = after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime
    cpu_ms = max(0, int(cpu_seconds * 1000))
    timed_out = timed_out or exit_code == -signal.SIGXCPU or cpu_ms > time_limit_ms
    with stderr_path.open("rb") as stderr_file:
        stderr_bytes = stderr_file.read(OUTPUT_LIMIT_BYTES)
    memory_kb = max(0, int(after.ru_maxrss))
    marker = HEAP_EXHAUSTED_MARKERS.get(language)
    heap_exhausted = exit_code != 0 and marker is not None and marker in stderr_bytes
    # At the memory ceiling the kernel can burn the CPU limit on reclaim before it kills the
    # program. Memory is the cause, so report that instead of a timeout.
    stalled_at_limit = timed_out and memory_kb >= memory_limit_mb * 1024 - MEMORY_OVERHEAD_KB
    _write_meta(
        {
            "exit_code": exit_code,
            "timed_out": timed_out,
            "memory_exhausted": heap_exhausted or stalled_at_limit,
            "wall_ms": elapsed_ms,
            "cpu_ms": cpu_ms,
            "memory_kb": memory_kb,
            "stderr": stderr_bytes[:STDERR_LIMIT_BYTES].decode("utf-8", errors="replace"),
        }
    )
    return 124 if timed_out else exit_code


def main() -> int:
    language = os.environ.get("CODE_LANGUAGE", "python3")
    if os.environ.get("RUN_PHASE") == "compile":
        return compile_phase(language, float(os.environ.get("COMPILE_TIMEOUT_SECONDS", "30")))
    return run_phase(
        language,
        int(os.environ["TIME_LIMIT_MS"]),
        int(os.environ["WALL_LIMIT_MS"]),
        int(os.environ.get("MEMORY_LIMIT_MB", "256")),
    )


if __name__ == "__main__":
    raise SystemExit(main())
