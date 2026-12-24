"""Generate solutions to HumanEval or MBPP with any OpenAI-compatible model server.

Works with Ollama, vLLM, llama.cpp, and hosted APIs. Output is JSONL with one raw model
response per line and the settings that produced it. Interrupted runs resume: samples that
are already in the output file are skipped. Generation never runs the code.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from codejudge.bench import datasets  # noqa: E402

PROMPT_VERSION = "v1"
HUMANEVAL_INSTRUCTION = (
    "Complete the following Python function. Reply with the complete function, including any "
    "imports it needs, in a single Python code block and nothing else.\n\n```python\n{prompt}```"
)
MBPP_INSTRUCTION = "{prompt}\nReply with the Python code in a single code block and nothing else."
RETRY_DELAYS_SECONDS = (2, 8, 30)


def build_prompt(task: datasets.BenchmarkTask) -> str:
    template = HUMANEVAL_INSTRUCTION if task.dataset == "humaneval" else MBPP_INSTRUCTION
    return template.format(prompt=task.prompt)


def select_tasks(
    tasks: list[datasets.BenchmarkTask], shard: str, limit: int | None
) -> list[datasets.BenchmarkTask]:
    index, count = (int(part) for part in shard.split("/"))
    if not 1 <= index <= count:
        raise ValueError("--shard must look like 1/4")
    return tasks[:limit][index - 1 :: count]


def finished_samples(path: Path) -> set[tuple[str, int]]:
    """Read earlier progress, dropping a last line cut off by an interruption."""
    if not path.is_file():
        return set()
    done, valid = set(), []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        done.add((row["task_id"], row["sample_index"]))
        valid.append(line)
    path.write_text("".join(f"{line}\n" for line in valid), encoding="utf-8")
    return done


def complete(args: argparse.Namespace, prompt: str, seed: int) -> dict[str, Any]:
    payload = {
        "model": args.model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": args.temperature,
        "top_p": args.top_p,
        "max_tokens": args.max_tokens,
        "seed": seed,
        "stream": False,
    }
    headers = {"Content-Type": "application/json"}
    if api_key := os.environ.get("LLM_API_KEY"):
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(
        f"{args.base_url.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
    )
    for delay in (*RETRY_DELAYS_SECONDS, None):
        try:
            with urllib.request.urlopen(request, timeout=args.timeout) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as exc:
            retryable = exc.code == 429 or exc.code >= 500
            if delay is None or not retryable:
                detail = exc.read().decode("utf-8", errors="replace")[:500]
                raise RuntimeError(f"Model server returned HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            if delay is None:
                raise RuntimeError(f"Cannot reach the model server: {exc}") from exc
        time.sleep(delay)
    raise AssertionError("unreachable")


def generate(args: argparse.Namespace, task: datasets.BenchmarkTask, sample_index: int) -> dict[str, Any]:
    seed = args.seed + sample_index
    started = time.monotonic()
    response = complete(args, build_prompt(task), seed)
    choice = response["choices"][0]
    usage = response.get("usage") or {}
    return {
        "task_id": task.external_id,
        "sample_index": sample_index,
        "completion": choice["message"].get("content") or "",
        "finish_reason": choice.get("finish_reason"),
        "model": args.model,
        "dataset": task.dataset,
        "temperature": args.temperature,
        "top_p": args.top_p,
        "max_tokens": args.max_tokens,
        "seed": seed,
        "prompt_version": PROMPT_VERSION,
        "completion_tokens": usage.get("completion_tokens"),
        "latency_s": round(time.monotonic() - started, 3),
    }


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=sorted(datasets.SOURCES), required=True)
    parser.add_argument("--model", required=True, help="Model name as the server knows it")
    parser.add_argument("--out", type=Path, required=True, help="Output .jsonl file")
    parser.add_argument("--base-url", default=os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1"))
    parser.add_argument("--samples", type=int, default=1, help="Samples per task")
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--top-p", type=float, default=0.95)
    parser.add_argument("--max-tokens", type=int, default=512)
    parser.add_argument("--seed", type=int, default=0, help="Sample i uses seed + i")
    parser.add_argument("--parallel", type=int, default=1, help="Concurrent requests")
    parser.add_argument("--timeout", type=float, default=600)
    parser.add_argument("--shard", default="1/1", help="Generate one part of the tasks, such as 2/4")
    parser.add_argument("--limit", type=int, help="Use only the first N tasks")
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "codejudge" / "datasets")
    return parser.parse_args()


def run() -> int:
    args = _arguments()
    try:
        tasks = datasets.load(args.dataset, datasets.download(args.dataset, args.cache))
        selected = select_tasks(tasks, args.shard, args.limit)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        done = finished_samples(args.out)
        pending = [
            (task, index)
            for index in range(args.samples)
            for task in selected
            if (task.external_id, index) not in done
        ]
        print(f"{args.model}: {len(pending)} samples to generate, {len(done)} already done", flush=True)
        with args.out.open("a", encoding="utf-8") as output, ThreadPoolExecutor(args.parallel) as pool:
            futures = [pool.submit(generate, args, task, index) for task, index in pending]
            try:
                for count, future in enumerate(as_completed(futures), start=1):
                    output.write(json.dumps(future.result(), ensure_ascii=False) + "\n")
                    output.flush()
                    if count % 20 == 0 or count == len(futures):
                        print(f"{count}/{len(futures)}", flush=True)
            except BaseException:
                pool.shutdown(wait=False, cancel_futures=True)
                raise
        return 0
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        print(f"Generation failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(run())
