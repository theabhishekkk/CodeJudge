from pathlib import Path

from codejudge.worker.sandbox import _read_stderr


def test_sandbox_uses_bounded_compiler_stderr_from_metadata(tmp_path: Path) -> None:
    stderr = _read_stderr(tmp_path, {"stderr": "compiler error\n" + ("x" * 5000)})

    assert stderr.startswith("compiler error\n")
    assert len(stderr.encode("utf-8")) == 4096


def test_sandbox_prefers_runtime_stderr_file(tmp_path: Path) -> None:
    (tmp_path / "stderr.txt").write_text("runtime error", encoding="utf-8")

    assert _read_stderr(tmp_path, {"stderr": "compiler error"}) == "runtime error"
