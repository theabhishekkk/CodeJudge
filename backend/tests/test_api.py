from __future__ import annotations

import os
import json

from pytest import MonkeyPatch
from sqlalchemy.orm import Session

os.environ.setdefault("DATABASE_URL", "sqlite:///./test.db")
if os.path.exists("test.db"):
    os.remove("test.db")

from fastapi.testclient import TestClient

from codejudge.api.main import app
from codejudge.api.routers import ai as ai_router
from codejudge.core.db import Base, engine
from codejudge.core.models import Problem, TestCase as TestCaseModel
from codejudge.worker.celery_app import celery_app

Base.metadata.create_all(bind=engine)

client = TestClient(app)


def test_register_login_and_submit(monkeypatch: MonkeyPatch) -> None:
    queued: list[tuple[str, list[str], str, int]] = []
    monkeypatch.setattr(
        celery_app,
        "send_task",
        lambda task_name, args, queue, priority: queued.append((task_name, args, queue, priority)),
    )
    reg = client.post("/api/auth/register", json={"email": "admin@example.com", "password": "secret123"})
    assert reg.status_code == 200, reg.text
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    problem = client.post(
        "/api/problems",
        json={"title": "Sum", "statement": "Add two numbers", "time_limit_ms": 1000, "memory_limit_mb": 128, "tests": [{"ordinal": 1, "input": "1 2\n", "expected_output": "3\n", "is_hidden": False}]},
        headers=headers,
    )
    assert problem.status_code in {200, 201}, problem.text
    samples = client.get("/api/problems/1", headers=headers)
    assert samples.status_code == 200
    assert len(samples.json()["sample_tests"]) == 1
    assert "hidden input" not in samples.text

    submit = client.post(
        "/submissions",
        json={"problem_id": 1, "language_id": "python3", "source_code": "print(sum(map(int, input().split())))"},
        headers=headers,
    )
    assert submit.status_code == 202, submit.text
    assert "id" in submit.json()
    assert queued == [
        ("codejudge.worker.tasks.evaluate_submission", [submit.json()["id"]], "codejudge", 5)
    ]
    for language in ("cpp17", "javascript", "java", "go", "rust"):
        language_submit = client.post(
            "/submissions",
            json={"problem_id": 1, "language_id": language, "source_code": "// solution"},
            headers=headers,
        )
        assert language_submit.status_code == 202, language_submit.text
    assert len(queued) == 6
    details = client.get(f"/submissions/{submit.json()['id']}", headers=headers)
    assert details.status_code == 200
    assert "expected_output" not in details.text
    assert "input" not in details.text

    summary = client.get("/api/stats/summary", headers=headers)
    assert summary.status_code == 200
    assert summary.json()["total"] == 6
    assert summary.json()["verdicts"]["PENDING"] == 6
    assert "median_time_ms" in summary.json()
    assert "p95_memory_kb" in summary.json()


def test_local_ai_coach_is_disabled_by_default(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr(ai_router.settings, "AI_ENABLED", False)
    registration = client.post(
        "/api/auth/register",
        json={"email": "coach-disabled@example.com", "password": "secret123"},
    )
    headers = {"Authorization": f"Bearer {registration.json()['access_token']}"}

    status_response = client.get("/api/ai/status", headers=headers)
    coach_response = client.post(
        "/api/ai/coach",
        headers=headers,
        json={
            "problem_id": 1,
            "mode": "hint",
            "language_id": "python3",
            "source_code": "print(1)",
        },
    )

    assert status_response.status_code == 200
    assert status_response.json()["enabled"] is False
    assert coach_response.status_code == 503


def test_local_ai_coach_sends_only_public_problem_data(
    monkeypatch: MonkeyPatch,
) -> None:
    with Session(engine) as db:
        problem = Problem(
            title="AI coach privacy check",
            statement="Use the public example to add two integers.",
            time_limit_ms=1000,
            memory_limit_mb=128,
        )
        db.add(problem)
        db.flush()
        db.add_all(
            [
                TestCaseModel(
                    problem_id=problem.id,
                    ordinal=1,
                    input="2 3\n",
                    expected_output="5\n",
                    is_hidden=False,
                ),
                TestCaseModel(
                    problem_id=problem.id,
                    ordinal=2,
                    input="SECRET_HIDDEN_INPUT\n",
                    expected_output="SECRET_HIDDEN_OUTPUT\n",
                    is_hidden=True,
                ),
            ]
        )
        db.commit()
        problem_id = problem.id

    registration = client.post(
        "/api/auth/register",
        json={"email": "coach-enabled@example.com", "password": "secret123"},
    )
    headers = {"Authorization": f"Bearer {registration.json()['access_token']}"}
    sent_requests: list[tuple[str, dict[str, object]]] = []

    class MockResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {"message": {"content": "Try tracking the running sum."}}

    class MockAsyncClient:
        def __init__(self, *, timeout: object, trust_env: bool):
            assert trust_env is False

        async def __aenter__(self) -> MockAsyncClient:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(self, url: str, json: dict[str, object]) -> MockResponse:
            sent_requests.append((url, json))
            return MockResponse()

    monkeypatch.setattr(ai_router.settings, "AI_ENABLED", True)
    monkeypatch.setattr(ai_router.settings, "AI_OLLAMA_URL", "http://ollama:11434")
    monkeypatch.setattr(ai_router.httpx, "AsyncClient", MockAsyncClient)
    response = client.post(
        "/api/ai/coach",
        headers=headers,
        json={
            "problem_id": problem_id,
            "mode": "hint",
            "language_id": "python3",
            "source_code": "print(sum(map(int, input().split())))",
            "question": "Can I simplify this?",
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["answer"] == "Try tracking the running sum."
    assert len(sent_requests) == 1
    url, body = sent_requests[0]
    assert url == "http://ollama:11434/api/chat"
    prompt = str(body["messages"])
    assert "Use the public example" in prompt
    assert "2 3" in prompt
    assert "5" in prompt
    assert "SECRET_HIDDEN" not in prompt

    monkeypatch.setattr(ai_router.settings, "AI_OLLAMA_URL", "https://remote.example")
    unsafe_url_response = client.post(
        "/api/ai/coach",
        headers=headers,
        json={
            "problem_id": problem_id,
            "mode": "hint",
            "language_id": "python3",
            "source_code": "print(1)",
        },
    )
    assert unsafe_url_response.status_code == 503


def test_submission_rejects_invalid_utf8_source() -> None:
    with Session(engine) as db:
        problem = Problem(
            title="Invalid UTF-8 source check",
            statement="Submit a source file.",
            time_limit_ms=1000,
            memory_limit_mb=128,
        )
        db.add(problem)
        db.commit()
        problem_id = problem.id

    registration = client.post(
        "/api/auth/register",
        json={"email": "invalid-utf8@example.com", "password": "secret123"},
    )
    headers = {"Authorization": f"Bearer {registration.json()['access_token']}"}
    request_client = TestClient(app)
    payload = json.dumps(
        {
            "problem_id": problem_id,
            "language_id": "python3",
            "source_code": "\ud800",
        }
    ).encode("utf-8")
    response = request_client.post(
        "/api/submissions",
        headers={**headers, "Content-Type": "application/json"},
        content=payload,
    )

    assert response.status_code == 422
    assert "input" not in response.json()["detail"][0]
