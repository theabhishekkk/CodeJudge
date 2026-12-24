from __future__ import annotations

import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from codejudge.bench import datasets
from codejudge.core.db import Base
from codejudge.core.models import Problem, TestCase as Case
from codejudge.worker.tasks import FUNCTION_HARNESS
from scripts.import_benchmarks import import_tasks

HUMANEVAL_ROW = {
    "task_id": "HumanEval/0",
    "prompt": 'import math\n\ndef helper(x):\n    return x + 1\n\ndef target(x):\n    """Add two."""\n',
    "entry_point": "target",
    "canonical_solution": "    return helper(x) + 1\n",
    "test": "def check(candidate):\n    assert candidate(1) == 3\n",
}
MBPP_ROW = {
    "task_id": 7,
    "prompt": "Write a function to square a number.",
    "code": "import math\r\ndef square(x):\r\n  return x * x",
    "test_imports": ["import math"],
    "test_list": ["assert math.isclose(square(2), 4)", "assert square(3) == 9"],
}


def test_loads_both_dataset_formats(tmp_path: Path) -> None:
    humaneval_path = tmp_path / "h.jsonl.gz"
    with gzip.open(humaneval_path, "wt", encoding="utf-8") as handle:
        handle.write(json.dumps(HUMANEVAL_ROW) + "\n")
    mbpp_path = tmp_path / "m.json"
    mbpp_path.write_text(json.dumps([MBPP_ROW]), encoding="utf-8")

    [humaneval] = datasets.load("humaneval", humaneval_path)
    [mbpp] = datasets.load("mbpp", mbpp_path)

    assert humaneval.tests[0].endswith("check(target)\n")
    assert humaneval.public_tests == 0
    # Not ``math.isclose``: the tested function is the one the reference solution defines.
    assert (mbpp.external_id, mbpp.entry_point) == ("MBPP/7", "square")
    assert mbpp.tests[1] == "import math\nassert square(3) == 9\n"
    assert "square(3)" not in mbpp.prompt


def test_download_rejects_a_modified_file(tmp_path: Path) -> None:
    source = datasets.SOURCES["mbpp"]
    (tmp_path / source.filename).write_bytes(b"[]")
    assert hashlib.sha256(b"[]").hexdigest() != source.sha256

    with pytest.raises(ValueError, match="SHA-256"):
        datasets.download("mbpp", tmp_path)


@pytest.mark.parametrize(
    "response",
    [
        "Sure!\n```python\ndef target(x):\n    return helper(x) + 1\n```\nHope it helps.",
        "```\ndef target(x):\n    return helper(x) + 1\n```",
        "```python\ndef target(x):\n    return helper(x) + 1",  # cut off by the token limit
        "<think>def target(x): no</think>```py\ndef target(x):\n    return x + 2\n```",
        "    return helper(x) + 1\n",
        "return helper(x) + 1",
        "```python\ndef target(x):\n    return x + 2\n```\nExample:\n```python\nassert False\n```",
    ],
)
def test_assembled_responses_run(response: str) -> None:
    program = datasets.assemble_solution(HUMANEVAL_ROW["prompt"], "target", response)
    namespace: dict[str, object] = {}
    exec(program, namespace)

    assert namespace["target"](1) == 3  # type: ignore[operator]
    assert "helper" in namespace and "math" in namespace


def _run_harness(tmp_path: Path, solution: str, test: str) -> tuple[int, str]:
    solution_path = tmp_path / "solution.py"
    solution_path.write_text(solution, encoding="utf-8")
    harness = FUNCTION_HARNESS.read_text(encoding="utf-8")
    assert harness.count('"/code/solution.py"') == 1
    harness_path = tmp_path / "main.py"
    harness_path.write_text(harness.replace('"/code/solution.py"', repr(str(solution_path))), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(harness_path)],
        input=json.dumps({"test": test, "token": "TOKEN"}),
        capture_output=True, text=True, timeout=30, check=False,
    )
    return result.returncode, result.stdout


@pytest.mark.parametrize(
    ("solution", "passed", "crashed"),
    [
        ("def f(x):\n    print('noise', x)\n    return x + 1", True, False),
        ("def f(x):\n    return x", False, False),
        ("def f(x):\n    raise ValueError", False, True),
        ("def f(x) return x", False, True),
        ("import sys\nsys.exit(0)", False, False),
        ("import os\ndef f(x):\n    os._exit(0)", False, False),
        ("if __name__ == '__main__':\n    raise RuntimeError\ndef f(x):\n    return x + 1", True, False),
        ("from dataclasses import dataclass\n@dataclass\nclass P:\n    x: 'int'\ndef f(x):\n    return P(x).x + 1", True, False),
    ],
)
def test_harness_passes_only_when_every_assertion_holds(
    tmp_path: Path, solution: str, passed: bool, crashed: bool
) -> None:
    exit_code, output = _run_harness(tmp_path, solution, "assert f(1) == 2\nassert f(2) == 3\n")

    assert output == ("TOKEN" if passed else "")
    assert (exit_code != 0) is crashed


def test_import_is_repeatable() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    tasks = [datasets._humaneval_task(HUMANEVAL_ROW), datasets._mbpp_task(MBPP_ROW)]
    with Session(engine) as db:
        assert import_tasks(db, tasks) == 2
        assert import_tasks(db, tasks) == 0
        mbpp = db.query(Problem).filter_by(dataset="mbpp").one()
        visibility = [case.is_hidden for case in db.query(Case).filter_by(problem_id=mbpp.id).order_by(Case.ordinal)]
    assert visibility == [False, True]
    engine.dispose()
