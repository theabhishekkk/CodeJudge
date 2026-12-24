from __future__ import annotations

from pathlib import Path

import pytest

from codejudge.worker import sandbox


def test_stderr_from_metadata_is_bounded_and_storable() -> None:
    stderr = sandbox._metadata_stderr({"stderr": "compiler\x00 error\n" + ("x" * 5000)})

    assert stderr.startswith("compiler error\n")
    assert len(stderr.encode("utf-8")) == 4096
    assert sandbox._metadata_stderr({"stderr": 42}) == ""


def test_sandbox_output_reader_never_follows_links(tmp_path: Path) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("secret", encoding="utf-8")
    link = tmp_path / "stderr.txt"
    try:
        link.symlink_to(secret)
    except OSError:
        pytest.skip("Symlinks are not available on this platform")

    assert sandbox._read_text(secret, limit=100) == "secret"
    assert sandbox._read_text(link, limit=100) == ""
    assert sandbox._read_text(tmp_path, limit=100) == ""
    assert sandbox._read_text(tmp_path / "missing", limit=100) == ""


@pytest.mark.parametrize("contents", ["", "not json", "[1, 2]"])
def test_malformed_metadata_is_treated_as_missing(tmp_path: Path, contents: str) -> None:
    (tmp_path / "meta.json").write_text(contents, encoding="utf-8")

    assert sandbox._read_metadata(tmp_path) == {}


def test_only_virtual_machine_languages_get_a_startup_allowance() -> None:
    limits = {language: sandbox.cpu_limit_ms(language, 1000) for language in sandbox.IMAGES}

    assert limits == {"python3": 1000, "cpp17": 1000, "go": 1000, "rust": 1000, "javascript": 2000, "java": 2000}
