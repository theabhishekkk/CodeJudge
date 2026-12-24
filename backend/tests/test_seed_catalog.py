from __future__ import annotations

import pytest

from codejudge.core.comparator import compare_outputs
from scripts.reference_solutions import EXTRA_INPUTS, SOLUTIONS, extra_tests
from scripts.seed import CORE_PROBLEMS, PROBLEMS


def test_seeded_problem_catalog_has_unique_titles_and_test_cases() -> None:
    titles = [str(problem["title"]) for problem in PROBLEMS]

    assert len(PROBLEMS) >= 110
    assert len(titles) == len(set(titles))
    for problem in PROBLEMS:
        assert problem["difficulty"] in {"easy", "medium", "hard"}
        assert problem["topic"]
        tests = problem["tests"]
        assert isinstance(tests, tuple)
        assert len(tests) >= 2
        assert all(
            isinstance(input_text, str)
            and isinstance(expected_output, str)
            and isinstance(is_hidden, bool)
            for input_text, expected_output, is_hidden in tests
        )


@pytest.mark.parametrize("problem", CORE_PROBLEMS, ids=lambda problem: str(problem["title"]))
def test_expected_outputs_agree_with_reference_solution(problem: dict[str, object]) -> None:
    title = str(problem["title"])
    tests = problem["tests"]
    assert isinstance(tests, tuple)
    for input_text, expected_output, _is_hidden in tests:
        assert compare_outputs(SOLUTIONS[title](input_text), expected_output), (input_text, expected_output)


def test_every_problem_has_enough_distinct_hidden_tests() -> None:
    assert set(EXTRA_INPUTS) <= set(SOLUTIONS) == {str(problem["title"]) for problem in CORE_PROBLEMS}
    for problem in CORE_PROBLEMS:
        tests = problem["tests"]
        assert isinstance(tests, tuple)
        combined = (*tests, *extra_tests(str(problem["title"])))
        hidden_outputs = {output.strip() for _input, output, is_hidden in combined if is_hidden}
        assert sum(is_hidden for *_rest, is_hidden in combined) >= 3, problem["title"]
        # A constant answer must never pass every test.
        assert len(hidden_outputs | {output.strip() for _i, output, _h in tests}) >= 2, problem["title"]
        assert len({input_text for input_text, *_rest in combined}) == len(combined), problem["title"]
