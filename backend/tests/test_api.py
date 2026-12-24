from __future__ import annotations

import os
import json

import pytest
from pytest import MonkeyPatch
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_URL", "sqlite:///./test.db")
if os.path.exists("test.db"):
    os.remove("test.db")

from fastapi.testclient import TestClient

from codejudge.api.main import app
from codejudge.api.routers import ai as ai_router
from codejudge.api.routers import auth as auth_router
from codejudge.api.schemas import RegisterRequest
from codejudge.api.security import create_access_token
from codejudge.core.db import Base, engine
from codejudge.core.models import Batch, Problem, Submission, TestCase as TestCaseModel, User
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
    assert details.json()["source_code"] == "print(sum(map(int, input().split())))"
    assert details.json()["test_results"] == []

    summary = client.get("/api/stats/summary", headers=headers)
    assert summary.status_code == 200
    assert summary.json()["total"] == 6
    assert summary.json()["verdicts"]["PENDING"] == 6
    assert "median_time_ms" in summary.json()
    assert "p95_memory_kb" in summary.json()


def test_problem_list_shows_metadata_and_only_the_users_own_progress() -> None:
    def register(email: str) -> dict[str, str]:
        response = client.post("/api/auth/register", json={"email": email, "password": "secret123"})
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    headers, other_headers = register("progress@example.com"), register("no-progress@example.com")
    with Session(engine) as db:
        user = db.query(User).filter(User.email == "progress@example.com").one()
        problems = [
            Problem(title=f"Progress {name}", statement="-", difficulty="hard", topic="Graphs")
            for name in ("solved", "attempted", "batch only", "untouched")
        ]
        batch = Batch(user_id=user.id, total=1)
        db.add_all([*problems, batch])
        db.flush()
        for problem, verdict, batch_id in (
            (problems[0], "AC", None),
            (problems[0], "WA", None),
            (problems[1], "WA", None),
            (problems[2], "AC", batch.id),
        ):
            db.add(
                Submission(
                    user_id=user.id, problem_id=problem.id, language_id="python3", source_code="-",
                    status="COMPLETED", verdict=verdict, batch_id=batch_id,
                )
            )
        db.commit()

    def progress(request_headers: dict[str, str]) -> list[str | None]:
        listed = client.get("/api/problems", headers=request_headers).json()
        mine = [item for item in listed if item["title"].startswith("Progress ")]
        assert all((item["difficulty"], item["topic"]) == ("hard", "Graphs") for item in mine)
        return [item["progress"] for item in mine]

    assert progress(headers) == ["solved", "attempted", None, None]
    assert progress(other_headers) == [None] * 4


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


def _register(email: str) -> dict[str, str]:
    response = client.post("/api/auth/register", json={"email": email, "password": "secret123"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_registration_normalizes_email_and_rejects_bad_credentials() -> None:
    _register("Mixed.Case@Example.com")

    duplicate = client.post(
        "/api/auth/register", json={"email": "mixed.case@example.COM", "password": "secret123"}
    )
    assert duplicate.status_code == 400
    for payload in (
        {"email": "not-an-email", "password": "secret123"},
        {"email": "long@example.com", "password": "x" * 73},
        {"email": "nul\x00@example.com", "password": "secret123"},
    ):
        assert client.post("/api/auth/register", json=payload).status_code == 422
    login = client.post(
        "/api/auth/login", json={"email": "MIXED.case@example.com", "password": "secret123"}
    )
    assert login.status_code == 200


def test_login_is_rate_limited_per_account() -> None:
    _register("throttled@example.com")
    bad = {"email": "throttled@example.com", "password": "wrong-password"}
    limit = auth_router.settings.LOGIN_RATE_LIMIT_PER_MINUTE

    assert [client.post("/api/auth/login", json=bad).status_code for _ in range(limit)] == [401] * limit
    blocked = client.post("/api/auth/login", json=bad)
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0


def test_first_user_is_not_promoted_in_production(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr(auth_router.settings, "APP_ENV", "prod")
    test_engine = create_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(test_engine)
    with Session(test_engine) as db:
        auth_router.register(RegisterRequest(email="first@example.com", password="secret123"), db)
        assert db.query(User).one().role == "user"


def test_submission_rejects_text_postgres_cannot_store() -> None:
    headers = _register("nul-source@example.com")
    for extra in ({"source_code": "a\x00b"}, {"model_name": "m" * 256}, {"sample_id": "\x00"}):
        payload = {"problem_id": 1, "source_code": "print(1)", **extra}
        assert client.post("/api/submissions", headers=headers, json=payload).status_code == 422


def test_problem_creation_requires_gradable_tests() -> None:
    with Session(engine) as db:
        db.add(User(email="problem-admin@example.com", password_hash="x", role="admin"))
        db.commit()
        admin = db.query(User).filter_by(email="problem-admin@example.com").one()
        headers = {"Authorization": f"Bearer {create_access_token(admin.id)}"}
    test = {"ordinal": 1, "input": "1", "expected_output": "1"}
    base = {"title": "Echo", "statement": "Echo the input", "tests": [test]}

    assert client.post("/api/problems", headers=headers, json=base).status_code == 200
    for bad in ({"tests": []}, {"tests": [test, test]}, {"time_limit_ms": 0}, {"memory_limit_mb": 1}):
        response = client.post("/api/problems", headers=headers, json={**base, **bad})
        assert response.status_code == 422, bad


def test_model_comparison_ranks_models_and_ignores_ungraded_work() -> None:
    headers = _register("compare@example.com")
    with Session(engine) as db:
        user = db.query(User).filter_by(email="compare@example.com").one()
        problem = Problem(title="Compare", statement="Compare")
        db.add(problem)
        db.flush()
        rows = [("strong", "AC")] * 4 + [("strong", "WA")] + [("weak", "AC")] + [("weak", "CE")] * 3
        db.add_all(
            Submission(
                user_id=user.id, problem_id=problem.id, source_code="x", model_name=model,
                status="COMPLETED", verdict=verdict, max_time_ms=10,
            )
            for model, verdict in rows
        )
        for status in ("ERROR", "CANCELLED", "PENDING"):
            db.add(Submission(user_id=user.id, problem_id=problem.id, source_code="x", model_name="weak", status=status))
        db.commit()

    models = client.get("/api/stats/models", headers=headers).json()

    assert [(row["model_name"], row["total"], row["pass_rate"]) for row in models] == [
        ("strong", 5, 80.0),
        ("weak", 4, 25.0),
    ]
    assert models[0]["pass_at"] == {"1": pytest.approx(80.0), "5": 100.0, "10": None}
    assert models[1]["pass_at"] == {"1": pytest.approx(25.0), "5": None, "10": None}
    assert models[1]["verdicts"] == {"AC": 1, "CE": 3}
    assert client.get("/api/stats/models", headers=_register("nobody@example.com")).json() == []


def test_benchmark_tasks_are_separate_from_the_practice_catalog() -> None:
    headers = _register("benchmark-user@example.com")
    with Session(engine) as db:
        user = db.query(User).filter_by(email="benchmark-user@example.com").one()
        task = Problem(
            title="T/0 f", statement="def f(): ...", dataset="testset", external_id="T/0", entry_point="f"
        )
        practice = Problem(title="Practice", statement="Practice")
        db.add_all([task, practice])
        db.flush()
        db.add_all(
            Submission(
                user_id=user.id, problem_id=problem_id, source_code="x", model_name="m",
                status="COMPLETED", verdict=verdict,
            )
            for problem_id, verdict in ((task.id, "AC"), (practice.id, "WA"))
        )
        db.commit()
        task_id = task.id

    listed = client.get("/api/problems", headers=headers).json()
    [benchmark] = client.get("/api/problems?dataset=testset", headers=headers).json()
    assert task_id not in {row["id"] for row in listed}
    assert (benchmark["external_id"], benchmark["entry_point"]) == ("T/0", "f")
    assert client.get(f"/api/problems/{task_id}", headers=headers).json()["entry_point"] == "f"

    [overall] = client.get("/api/stats/models", headers=headers).json()
    [on_benchmark] = client.get("/api/stats/models?dataset=testset", headers=headers).json()
    assert (overall["total"], on_benchmark["total"], on_benchmark["pass_rate"]) == (2, 1, 100.0)

    payload = {"problem_id": task_id, "language_id": "cpp17", "source_code": "int main(){}"}
    assert client.post("/api/submissions", headers=headers, json=payload).status_code == 422
    response = client.post("/api/batches", headers=headers, json={"items": [payload]})
    assert response.status_code == 422
    assert response.json()["detail"][0]["field"] == "language_id"
