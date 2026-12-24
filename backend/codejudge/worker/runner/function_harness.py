"""Runs inside the sandbox as ``/code/main.py`` for function-style benchmarks.

HumanEval and MBPP grade a function with assertions instead of comparing printed output.
Standard input carries the assertions and a random token. The token is printed only after
every assertion has passed, so an early exit, a crash, or stray output never counts as a pass.
"""

import io
import json
import os
import sys
import types


def main() -> None:
    case = json.loads(sys.stdin.buffer.read())
    sys.stdin = io.StringIO("")
    report = os.fdopen(os.dup(1), "w", encoding="utf-8")
    # Whatever the solution prints is irrelevant to the verdict.
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)

    with open("/code/solution.py", encoding="utf-8") as handle:
        source = handle.read()
    module = types.ModuleType("solution")
    sys.modules["solution"] = module
    exec(compile(source, "solution.py", "exec"), module.__dict__)
    try:
        exec(compile(case["test"], "tests.py", "exec"), module.__dict__)
    except AssertionError:
        return  # A wrong answer, not a crash: exit normally without the token.
    report.write(case["token"])
    report.close()


main()
