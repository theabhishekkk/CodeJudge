"""Reproduce the measurements in the paper on a running CodeJudge stack.

    correctness   Reference solutions must pass, and known-bad programs must fail
    scaling       Throughput with 1 to N single-task workers
    load          Verdict stability: wall-clock limit, CPU-time limit, and confirmed timeouts
    coordination  Capacity of the API, queue, and database with emulated sandboxes
    fault         Kill a worker in the middle of a batch, with and without retries
    models        Grade generated samples and report pass@k

Each command writes raw per-submission data to one JSON file; ``paper/build_results.py``
turns those files into the tables and plots. Use a machine that is otherwise idle.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import platform
import random
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from batch_client import ApiClient, batch_chunks, login_from_environment, poll_batches, read_benchmark_items
from metrics import _model_metrics

from codejudge.bench import datasets  # noqa: E402  (batch_client adds the backend to sys.path)

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path.home() / ".cache" / "codejudge" / "datasets"
KEPT_COLUMNS = (
    "sample_id", "status", "verdict", "wall_ms", "cpu_ms", "memory_kb",
    "attempts", "queued_at", "started_at", "finished_at",
)
BURNER = "x = 0\nfor i in range({iterations}):\n    x = (x * 31 + i) % 1000003\nprint(sum(map(int, input().split())))\n"
BURNER_TARGET_MS = 600
BURNER_LIMIT_MS = 1000


def compose(*arguments: str, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(
        ["docker", "compose", "--profile", "worker", *arguments],
        cwd=ROOT, env={**os.environ, **(env or {})}, capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"docker compose {' '.join(arguments)} failed: {result.stderr[-1000:]}")
    return result.stdout


def start_workers(count: int, **settings: str) -> None:
    """Replace all workers with ``count`` fresh ones that grade one submission at a time."""
    compose("rm", "--stop", "--force", "worker")
    compose(
        "up", "--detach", "--no-deps", "--scale", f"worker={count}", "worker",
        env={"WORKER_CONCURRENCY": "1", "MAX_PARALLEL_CONTAINERS": "64", **settings},
    )
    wait_for_consumers(count)


def wait_for_consumers(count: int) -> None:
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        listing = compose("exec", "-T", "rabbitmq", "rabbitmqctl", "-q", "list_queues", "name", "consumers")
        if f"codejudge\t{count}" in listing.splitlines():
            return
        time.sleep(1)
    raise RuntimeError(f"{count} workers did not start in time")


def submit(client: ApiClient, items: list[dict[str, Any]], name: str) -> list[str]:
    return [
        str(client.request("/batches", payload)["id"])
        for payload in batch_chunks(items, repeats=1, name=name, model_name=None)
    ]


def collect(client: ApiClient, batch_ids: list[str]) -> list[dict[str, Any]]:
    poll_batches(client, batch_ids, interval=1.0)
    rows: list[dict[str, Any]] = []
    for batch_id in batch_ids:
        for row in csv.DictReader(io.StringIO(client.download_export(batch_id).decode("utf-8-sig"))):
            kept: dict[str, Any] = {column: row[column] or None for column in KEPT_COLUMNS}
            for column in ("wall_ms", "cpu_ms", "memory_kb", "attempts"):
                kept[column] = int(kept[column]) if kept[column] is not None else None
            rows.append(kept)
    return rows


def run_batch(client: ApiClient, items: list[dict[str, Any]], name: str) -> list[dict[str, Any]]:
    return collect(client, submit(client, items, name))


def benchmark_items(client: ApiClient, dataset: str, variant: str, limit: int | None) -> list[dict[str, Any]]:
    tasks = datasets.load(dataset, datasets.download(dataset, CACHE))[:limit]
    problem_ids = {row["external_id"]: row["id"] for row in client.request(f"/problems?dataset={dataset}")}
    if not problem_ids:
        raise ValueError(f"{dataset} is not imported; run `make benchmarks` first")
    sources = {
        "reference": lambda task: task.canonical_solution,
        "returns-none": lambda task: f"def {task.entry_point}(*args, **kwargs):\n    return None\n",
        "early-exit": lambda task: f"import os\ndef {task.entry_point}(*args, **kwargs):\n    os._exit(0)\n",
    }
    return [
        {
            "problem_id": problem_ids[task.external_id],
            "language_id": "python3",
            "source_code": sources[variant](task),
            "sample_id": task.external_id,
        }
        for task in tasks
    ]


def correctness(client: ApiClient, args: argparse.Namespace) -> dict[str, Any]:
    start_workers(args.workers)
    runs = []
    for dataset in sorted(datasets.SOURCES):
        for variant in ("reference", "returns-none", "early-exit"):
            rows = run_batch(client, benchmark_items(client, dataset, variant, args.limit), variant)
            unexpected = [row for row in rows if (row["verdict"] == "AC") != (variant == "reference")]
            print(f"{dataset} {variant}: {len(rows)} graded, {len(unexpected)} unexpected", flush=True)
            for row in unexpected:
                print(f"  {row['sample_id']}: {row['verdict'] or row['status']}", flush=True)
            runs.append({"dataset": dataset, "variant": variant, "rows": rows})
    return {"workers": args.workers, "runs": runs}


def scaling(client: ApiClient, args: argparse.Namespace) -> dict[str, Any]:
    items = benchmark_items(client, "humaneval", "reference", args.limit)
    # A random order keeps slow drift of the machine from looking like an effect of scale.
    order = list(args.worker_counts)
    random.Random(args.repeat).shuffle(order)
    runs = []
    for count in order:
        start_workers(count)
        run_batch(client, items[: 2 * count], "warm-up")
        runs.append({"workers": count, "repeat": args.repeat, "rows": run_batch(client, items, "scaling")})
    return {"runs": runs}


def load(client: ApiClient, args: argparse.Namespace) -> dict[str, Any]:
    """Grade one correct program, sized to use 60% of its limit, on an increasingly busy host."""
    problem = next(row for row in client.request("/problems") if row["title"] == "A+B")
    if problem["time_limit_ms"] != BURNER_LIMIT_MS:
        raise ValueError("The A+B problem no longer has the expected time limit")

    def items(iterations: int, count: int) -> list[dict[str, Any]]:
        source = BURNER.format(iterations=iterations)
        return [
            {"problem_id": problem["id"], "language_id": "python3", "source_code": source, "sample_id": f"burn-{i}"}
            for i in range(count)
        ]

    # The work is fixed in loop iterations, not CPU time, so contention can also inflate CPU time.
    start_workers(1)
    trial = 2_000_000
    measured = sorted(row["cpu_ms"] for row in run_batch(client, items(trial, 5), "calibration"))[2]
    iterations = int(trial * BURNER_TARGET_MS / measured)
    order = list(args.worker_counts)
    random.Random(args.repeat).shuffle(order)
    runs = []
    for count in order:
        for confirm in (False, True):
            start_workers(count, CONFIRM_TIMEOUTS=str(confirm).lower())
            run_batch(client, items(iterations, count), "warm-up")
            rows = run_batch(client, items(iterations, args.count), "load")
            runs.append({"workers": count, "repeat": args.repeat, "confirm": confirm, "rows": rows})
    return {"limit_ms": BURNER_LIMIT_MS, "iterations": iterations, "runs": runs}


def coordination(client: ApiClient, args: argparse.Namespace) -> dict[str, Any]:
    """Find where the shared services saturate, using workers that sleep instead of running code.

    One machine cannot show how many worker hosts the queue and database can feed. Emulated
    sandboxes use no CPU, so the number of slots can grow far beyond this host's cores.
    """
    base = benchmark_items(client, "humaneval", "reference", args.limit)
    compose("rm", "--stop", "--force", "worker")
    runs = []
    # The last run repeats the largest size with PostgreSQL's default connection limit.
    for slots, connections in ((8, 300), (16, 300), (32, 300), (64, 300), (128, 300), (128, 100)):
        started = datetime.now(timezone.utc).isoformat()
        compose("up", "--detach", "--wait", "postgres", env={"POSTGRES_MAX_CONNECTIONS": str(connections)})
        # Eight processes at every size, so only the number of slots changes.
        names = [f"emulated-{index}" for index in range(8)]
        try:
            for name in names:
                compose(
                    "run", "--detach", "--no-deps", "--name", name,
                    "--volume", f"{ROOT / 'scripts'}:/experiments:ro", "--env", "PYTHONPATH=/experiments",
                    "--env", f"EMULATED_SANDBOX_MS={args.sandbox_ms}", "worker",
                    "celery", "-A", "emulated_worker:celery_app", "worker", "--loglevel=warning",
                    "--queues=codejudge", "--pool=threads", f"--concurrency={slots // 8}", f"--hostname={name}@%h",
                )
            wait_for_consumers(8)
            # Enough work for about 20 seconds at the ideal rate.
            count = max(len(base), int(slots * 20_000 / args.sandbox_ms))
            items = [{**base[index % len(base)], "sample_id": f"s{index}"} for index in range(count)]
            rows = run_batch(client, items, "coordination")
        finally:
            subprocess.run(["docker", "rm", "--force", *names], check=False, capture_output=True)
        log = subprocess.run(
            ["docker", "compose", "logs", "--since", started, "postgres"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        refused = (log.stdout + log.stderr).count("FATAL:  sorry, too many clients already")
        runs.append(
            {"slots": slots, "max_connections": connections, "refused": refused, "repeat": args.repeat, "rows": rows}
        )
    return {"sandbox_ms": args.sandbox_ms, "runs": runs}


def fault(client: ApiClient, args: argparse.Namespace) -> dict[str, Any]:
    """SIGKILL one of the workers once a quarter of the batch is done."""
    items = benchmark_items(client, "humaneval", "reference", args.limit)
    runs = []
    for attempts in (3, 1):
        start_workers(args.workers, SUBMISSION_MAX_ATTEMPTS=str(attempts))
        batch_ids = submit(client, items, "fault")
        while sum(client.request(f"/batches/{item}")["completed"] for item in batch_ids) < len(items) / 4:
            time.sleep(0.2)
        victim = compose("ps", "--quiet", "worker").split()[0]
        subprocess.run(["docker", "kill", victim], check=True, capture_output=True)
        killed_at = datetime.now(timezone.utc).isoformat()
        rows = collect(client, batch_ids)
        lost = sum(row["status"] != "COMPLETED" for row in rows)
        print(f"max attempts {attempts}: {lost} lost, {sum((row['attempts'] or 0) > 1 for row in rows)} retried", flush=True)
        runs.append({"max_attempts": attempts, "repeat": args.repeat, "killed_at": killed_at, "rows": rows})
    return {"workers": args.workers, "runs": runs}


def models(client: ApiClient, args: argparse.Namespace) -> dict[str, Any]:
    start_workers(args.workers)
    runs = []
    for path in args.samples:
        samples = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        first = samples[0]
        rows = run_batch(client, read_benchmark_items(client, path, first["dataset"]), first["model"])
        metric_rows = [
            {key: "" if value is None else str(value) for key, value in row.items()}
            | {"problem_id": row["sample_id"].rsplit("#", 1)[0]}
            for row in rows
        ]
        metrics = _model_metrics(first["model"], metric_rows)
        print(f"{first['model']} on {first['dataset']}: pass@1 = {metrics['pass_at_1']:.3f}", flush=True)
        runs.append(
            {
                **{key: first[key] for key in ("model", "dataset", "temperature", "top_p", "max_tokens", "prompt_version")},
                "samples": len(samples),
                "truncated": sum(sample["finish_reason"] == "length" for sample in samples),
                "metrics": metrics,
                "rows": rows,
            }
        )
    return {"workers": args.workers, "runs": runs}


def environment() -> dict[str, Any]:
    def output(*command: str) -> str:
        return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False).stdout.strip()

    cpu_info = Path("/proc/cpuinfo")
    models_found = [
        line.split(":", 1)[1].strip()
        for line in (cpu_info.read_text().splitlines() if cpu_info.is_file() else [])
        if line.startswith("model name")
    ]
    return {
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "commit": output("git", "rev-parse", "HEAD"),
        "cpu": models_found[0] if models_found else platform.processor(),
        "cpu_count": os.cpu_count(),
        "memory_mb": os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // 2**20 if hasattr(os, "sysconf") else None,
        "kernel": platform.release(),
        "docker": output("docker", "version", "--format", "{{.Server.Version}}"),
        "github_run": os.environ.get("GITHUB_RUN_ID"),
    }


EXPERIMENTS = {
    "correctness": correctness,
    "scaling": scaling,
    "load": load,
    "coordination": coordination,
    "fault": fault,
    "models": models,
}


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("experiment", choices=tuple(EXPERIMENTS))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--api", default=os.environ.get("CODEJUDGE_API_URL", "http://localhost:8000/api"))
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--worker-counts", type=int, nargs="+", default=[1, 2, 4, 8])
    parser.add_argument("--repeat", type=int, default=1, help="Index of this repetition")
    parser.add_argument("--limit", type=int, help="Use only the first N benchmark tasks")
    parser.add_argument("--count", type=int, default=48, help="Submissions per worker count (load)")
    parser.add_argument("--sandbox-ms", type=int, default=330, help="Emulated sandbox time (coordination)")
    parser.add_argument("--samples", type=Path, nargs="+", default=[], help="Generated sample files (models)")
    parser.add_argument("--check", action="store_true", help="Exit with an error on any wrong verdict (correctness)")
    return parser.parse_args()


def run() -> int:
    args = _arguments()
    client = ApiClient(args.api)
    login_from_environment(client, None, None)
    result = EXPERIMENTS[args.experiment](client, args)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    payload = {"experiment": args.experiment, "environment": environment(), **result}
    args.out.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
    print(f"Wrote {args.out}")
    if args.check:
        return int(
            any(
                (row["verdict"] == "AC") != (item["variant"] == "reference")
                for item in result["runs"]
                for row in item["rows"]
            )
        )
    return 0


if __name__ == "__main__":
    sys.exit(run())
