from __future__ import annotations

import json
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import batch_client
import generate_samples
from codejudge.bench.datasets import BenchmarkTask

TASKS = [
    BenchmarkTask("humaneval", f"HumanEval/{index}", "f", "def f(x):\n", "", (), 0) for index in range(5)
]


@pytest.fixture
def model_server() -> Iterator[tuple[str, list[dict[str, Any]]]]:
    requests: list[dict[str, Any]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            status = 503 if len(requests) == 1 else 200
            body = json.dumps(
                {
                    "choices": [{"message": {"content": "    return x\n"}, "finish_reason": "stop"}],
                    "usage": {"completion_tokens": 4},
                }
            ).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: object) -> None:
            return None

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/v1", requests
    server.shutdown()
    server.server_close()


def test_generation_retries_records_settings_and_resumes(
    model_server: tuple[str, list[dict[str, Any]]], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    url, requests = model_server
    out = tmp_path / "samples.jsonl"
    monkeypatch.setattr(generate_samples, "RETRY_DELAYS_SECONDS", (0, 0))
    monkeypatch.setattr(generate_samples.datasets, "download", lambda *_: tmp_path)
    monkeypatch.setattr(generate_samples.datasets, "load", lambda *_: TASKS[:2])
    monkeypatch.setattr(
        sys, "argv",
        ["generate", "--dataset", "humaneval", "--model", "m", "--out", str(out), "--base-url", url,
         "--samples", "2", "--temperature", "0.8", "--seed", "10"],
    )

    assert generate_samples.run() == 0
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert len(requests) == 5  # four samples and one retry
    assert {(row["task_id"], row["sample_index"], row["seed"]) for row in rows} == {
        ("HumanEval/0", 0, 10), ("HumanEval/0", 1, 11), ("HumanEval/1", 0, 10), ("HumanEval/1", 1, 11),
    }
    assert rows[0]["temperature"] == 0.8

    # Simulate an interruption in the middle of the last line.
    out.write_text(out.read_text(encoding="utf-8")[:-20], encoding="utf-8")
    assert generate_samples.run() == 0
    assert len(requests) == 6
    assert len(generate_samples.finished_samples(out)) == 4


def test_shards_cover_every_task_once() -> None:
    parts = [generate_samples.select_tasks(TASKS, f"{index}/3", None) for index in (1, 2, 3)]

    assert sorted(task.external_id for part in parts for task in part) == [task.external_id for task in TASKS]
    with pytest.raises(ValueError):
        generate_samples.select_tasks(TASKS, "4/3", None)


def test_samples_are_matched_to_imported_problems(tmp_path: Path) -> None:
    class Client:
        def request(self, path: str) -> list[dict[str, object]]:
            assert path == "/problems?dataset=humaneval"
            return [{"id": 42, "external_id": "HumanEval/0", "entry_point": "f", "statement": "def f(x):\n"}]

    path = tmp_path / "samples.jsonl"
    rows = [{"task_id": "HumanEval/0", "completion": "    return x\x00\n"}, {"task_id": "HumanEval/0", "completion": ""}]
    path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")

    items = batch_client.read_benchmark_items(Client(), path, "humaneval")  # type: ignore[arg-type]

    assert [item["sample_id"] for item in items] == ["HumanEval/0#0", "HumanEval/0#1"]
    assert items[0] == {**items[0], "problem_id": 42, "source_code": "def f(x):\n    return x\n"}
    path.write_text(json.dumps({"task_id": "HumanEval/9", "completion": ""}), encoding="utf-8")
    with pytest.raises(ValueError, match="unknown"):
        batch_client.read_benchmark_items(Client(), path, "humaneval")  # type: ignore[arg-type]


def test_prompt_contains_the_task() -> None:
    assert "def f(x):" in generate_samples.build_prompt(TASKS[0])
