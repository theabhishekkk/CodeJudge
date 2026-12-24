"""Load HumanEval and sanitized MBPP as CodeJudge problems.

Files are downloaded from the authors' repositories and checked against pinned SHA-256
hashes, so every run of an experiment uses byte-identical tasks. Standard library only: the
research scripts import this module without installing the backend.
"""

from __future__ import annotations

import ast
import gzip
import hashlib
import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path

DOWNLOAD_TIMEOUT_SECONDS = 60


@dataclass(frozen=True)
class DatasetSource:
    label: str
    filename: str
    url: str
    sha256: str
    task_count: int


@dataclass(frozen=True)
class BenchmarkTask:
    dataset: str
    external_id: str
    entry_point: str
    prompt: str
    canonical_solution: str
    # Each entry is Python source that raises AssertionError when the solution is wrong.
    tests: tuple[str, ...]
    public_tests: int

    @property
    def title(self) -> str:
        return f"{self.external_id} {self.entry_point}"


SOURCES = {
    "humaneval": DatasetSource(
        label="HumanEval",
        filename="HumanEval.jsonl.gz",
        url="https://raw.githubusercontent.com/openai/human-eval/master/data/HumanEval.jsonl.gz",
        sha256="b796127e635a67f93fb35c04f4cb03cf06f38c8072ee7cee8833d7bee06979ef",
        task_count=164,
    ),
    "mbpp": DatasetSource(
        label="MBPP (sanitized)",
        filename="sanitized-mbpp.json",
        url="https://raw.githubusercontent.com/google-research/google-research/master/mbpp/sanitized-mbpp.json",
        sha256="ca95deaa9a01ef0a6f439f88bcf0dd3db3563d22f22aad6cae04ebb9a8d8c8e9",
        task_count=427,
    ),
}


def download(dataset: str, cache_dir: Path) -> Path:
    """Return the cached dataset file, downloading it when missing. Never trusts a bad hash."""
    source = SOURCES[dataset]
    path = cache_dir / source.filename
    if not path.is_file():
        with urllib.request.urlopen(source.url, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:
            content = response.read()
        _verify(content, source)
        cache_dir.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    else:
        _verify(path.read_bytes(), source)
    return path


def _verify(content: bytes, source: DatasetSource) -> None:
    digest = hashlib.sha256(content).hexdigest()
    if digest != source.sha256:
        raise ValueError(f"{source.filename} has SHA-256 {digest}, expected {source.sha256}")


def load(dataset: str, path: Path) -> list[BenchmarkTask]:
    if dataset == "humaneval":
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            return [_humaneval_task(json.loads(line)) for line in handle if line.strip()]
    if dataset == "mbpp":
        return [_mbpp_task(row) for row in json.loads(path.read_text(encoding="utf-8"))]
    raise ValueError(f"Unknown dataset: {dataset}")


def _humaneval_task(row: dict[str, str]) -> BenchmarkTask:
    return BenchmarkTask(
        dataset="humaneval",
        external_id=row["task_id"],
        entry_point=row["entry_point"],
        prompt=row["prompt"],
        canonical_solution=row["prompt"] + row["canonical_solution"],
        tests=(f"{row['test']}\ncheck({row['entry_point']})\n",),
        public_tests=0,
    )


def _mbpp_task(row: dict[str, object]) -> BenchmarkTask:
    assertions = [str(item) for item in row["test_list"]]  # type: ignore[union-attr]
    imports = "\n".join(str(item) for item in row["test_imports"])  # type: ignore[union-attr]
    code = str(row["code"])
    entry_point = _tested_function(assertions[0], code)
    # The model needs the function's name and signature, so the first assertion is public.
    prompt = f"{row['prompt']}\nYour function must satisfy this example:\n{assertions[0]}\n"
    return BenchmarkTask(
        dataset="mbpp",
        external_id=f"MBPP/{row['task_id']}",
        entry_point=entry_point,
        prompt=prompt,
        canonical_solution=code.replace("\r\n", "\n"),
        tests=tuple(f"{imports}\n{assertion}\n".lstrip() for assertion in assertions),
        public_tests=1,
    )


def _tested_function(assertion: str, code: str) -> str:
    defined = {node.name for node in ast.walk(ast.parse(code)) if isinstance(node, ast.FunctionDef)}
    for node in ast.walk(ast.parse(assertion)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in defined:
            return node.func.id
    raise ValueError(f"No tested function found in: {assertion}")


_FENCE = re.compile(r"```[ \t]*([\w+-]*)[ \t]*\r?\n(.*?)(?:```|\Z)", re.DOTALL)
_THINKING = re.compile(r"<think>.*?</think>", re.DOTALL)


def extract_code(response: str) -> str:
    """Take the code out of a chat response: the fenced blocks if there are any, else all of it."""
    text = _THINKING.sub("", response)
    blocks = _FENCE.findall(text)
    python = [code for language, code in blocks if language.lower() in {"python", "python3", "py"}]
    chosen = python or [code for _language, code in blocks]
    return chosen[0] if chosen else text


def assemble_solution(prompt: str, entry_point: str, response: str) -> str:
    """Turn a model response into a complete program that defines ``entry_point``.

    A response may be a whole function or only its body. HumanEval prompts can also define
    imports and helper functions before the target, which the tests rely on.
    """
    code = extract_code(response)
    signature = re.search(rf"^def {re.escape(entry_point)}\b", prompt, re.MULTILINE)
    if signature is None:
        return code
    if re.search(rf"^(?:async )?def {re.escape(entry_point)}\b", code, re.MULTILINE):
        return prompt[: signature.start()] + code
    first_line = next((line for line in code.splitlines() if line.strip()), "")
    if first_line and not first_line[0].isspace():
        code = "\n".join(f"    {line}" if line.strip() else line for line in code.splitlines())
    return prompt + code
