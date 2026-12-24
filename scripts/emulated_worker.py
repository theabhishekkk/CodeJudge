"""A worker whose sandbox only waits. For the coordination experiment; never for grading."""

from __future__ import annotations

import json
import os
import time
from typing import Any

from codejudge.worker import tasks
from codejudge.worker.celery_app import celery_app

SANDBOX_SECONDS = int(os.environ["EMULATED_SANDBOX_MS"]) / 1000


def emulated_sandbox(**kwargs: Any) -> dict[str, Any]:
    time.sleep(SANDBOX_SECONDS)
    return {
        "exit_code": 0,
        "oom_killed": False,
        "outer_watchdog": False,
        "timed_out": False,
        "missing_meta": False,
        "actual_output": json.loads(kwargs["input_text"])["token"],
        "stderr": "",
        "wall_ms": int(SANDBOX_SECONDS * 1000),
        "cpu_ms": 0,
        "memory_kb": 0,
        "concurrent_containers": 1,
    }


tasks.run_sandbox_command = emulated_sandbox

__all__ = ["celery_app"]
