from __future__ import annotations

from scripts.seed import PROBLEMS


def test_seeded_problem_catalog_has_unique_titles_and_test_cases() -> None:
    titles = [str(problem["title"]) for problem in PROBLEMS]

    assert len(PROBLEMS) >= 40
    assert len(titles) == len(set(titles))
    for problem in PROBLEMS:
        tests = problem["tests"]
        assert isinstance(tests, tuple)
        assert len(tests) >= 2
        assert all(
            isinstance(input_text, str)
            and isinstance(expected_output, str)
            and isinstance(is_hidden, bool)
            for input_text, expected_output, is_hidden in tests
        )
