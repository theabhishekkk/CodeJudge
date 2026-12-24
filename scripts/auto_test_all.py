"""End-to-end smoke test against a running stack: API, queue, worker, and real sandboxes.

Submits one batch covering all six languages and every verdict, then checks each result.
Exits non-zero on any mismatch, so it can gate a deployment (``make smoke``).
"""

from __future__ import annotations

import os
import sys
import time

from batch_client import ApiClient

MODEL_NAME = "codejudge-smoke-test"
TIMEOUT_SECONDS = 240
LINK_ATTACK = """import os
for name in ("stderr.txt", "output.txt", "meta.json"):
    try:
        os.unlink("/out/" + name)
        print("unlinked")
    except OSError:
        pass
print(sum(map(int, input().split())))
"""
CASES: tuple[tuple[str, str, str, str], ...] = (
    ("AC", "python", "python3", "print(sum(map(int, input().split())))"),
    ("AC", "cpp", "cpp17", "#include <iostream>\nint main(){long long a,b;std::cin>>a>>b;std::cout<<a+b;}"),
    ("AC", "javascript", "javascript", "const [a,b]=require('fs').readFileSync(0,'utf8').trim().split(/\\s+/).map(Number);console.log(a+b)"),
    ("AC", "java", "java", "import java.util.*;public class Main{public static void main(String[] x){Scanner s=new Scanner(System.in);System.out.println(s.nextLong()+s.nextLong());}}"),
    ("AC", "go", "go", "package main\nimport \"fmt\"\nfunc main(){var a,b int64;fmt.Scan(&a,&b);fmt.Println(a+b)}"),
    ("AC", "rust", "rust", "use std::io::*;fn main(){let mut s=String::new();stdin().read_to_string(&mut s).unwrap();let v:Vec<i64>=s.split_whitespace().map(|x|x.parse().unwrap()).collect();println!(\"{}\",v[0]+v[1]);}"),
    ("AC", "report-files-protected", "python3", LINK_ATTACK),
    ("WA", "wrong-answer", "python3", "print(0)"),
    ("CE", "compile-error", "cpp17", "int main() { return undeclared; }"),
    ("RE", "runtime-error", "python3", "raise SystemExit(3)"),
    ("TLE", "infinite-loop", "python3", "while True: pass"),
    ("MLE", "memory-bomb", "python3", "x = bytearray(1024 * 1024 * 1024)"),
)


def run() -> int:
    client = ApiClient(os.environ.get("CODEJUDGE_API_URL", "http://localhost:8000/api"))
    client.login(
        os.environ.get("CODEJUDGE_EMAIL") or os.environ.get("ADMIN_EMAIL", "admin@example.com"),
        os.environ.get("CODEJUDGE_PASSWORD") or os.environ.get("ADMIN_PASSWORD", "change-me-before-deploy"),
    )
    problems = {item["title"]: item["id"] for item in client.request("/problems")}
    # Faulting in memory is slow on virtualized hosts, so the memory bomb gets a longer limit.
    problem_ids = {"MLE": problems["Prime Counting"]}
    batch = client.request(
        "/batches",
        {
            "name": "Smoke test",
            "model_name": MODEL_NAME,
            "items": [
                {
                    "problem_id": problem_ids.get(expected, problems["A+B"]),
                    "language_id": language,
                    "source_code": source,
                    "sample_id": name,
                }
                for expected, name, language, source in CASES
            ],
        },
    )
    print(f"Submitted batch {batch['id']} with {batch['total']} submissions")
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while (summary := client.request(f"/batches/{batch['id']}"))["status"] == "RUNNING":
        if time.monotonic() > deadline:
            print(f"Timed out; is a worker running? {summary['counts']}", file=sys.stderr)
            return 1
        time.sleep(1)

    items = client.request(f"/batches/{batch['id']}/items?limit=100")["items"]
    results = {item["sample_id"]: item for item in items}
    failures = 0
    for expected, name, language, _source in CASES:
        item = results[name]
        actual = item["verdict"] or item["status"]
        failures += actual != expected
        print(
            f"{'PASS' if actual == expected else 'FAIL'}  {name:<24} {language:<11} "
            f"expected {expected:<4} got {actual:<9} {item['wall_ms'] or 0:>5} ms {item['memory_kb'] or 0:>7} KB"
        )
        if actual != expected:
            print(f"      {item['detail']}")
    if MODEL_NAME not in {row["model_name"] for row in client.request("/stats/models")}:
        print("FAIL  model comparison is missing the smoke-test model")
        failures += 1
    print("All checks passed" if not failures else f"{failures} check(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    try:
        raise SystemExit(run())
    except (RuntimeError, OSError) as exc:
        print(f"Smoke test failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
