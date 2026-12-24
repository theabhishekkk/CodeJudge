"""Check the reference solutions of the catalog against independent brute-force versions."""

from __future__ import annotations

import math
import random
from collections import deque
from functools import cache
from itertools import combinations, permutations, product
from typing import Callable

import pytest

from codejudge.core.comparator import compare_outputs
from scripts.problem_catalog import CATALOG, MOD, CatalogProblem, _to_roman

BY_TITLE = {problem.title: problem for problem in CATALOG}
ROUNDS = 40


def _ints(text: str) -> list[int]:
    return [int(token) for token in text.split()]


def _array(text: str) -> list[int]:
    return _ints(text)[1:]


def _keyed(text: str) -> tuple[int, list[int]]:
    _n, k, *values = _ints(text)
    return k, values


def _spans(size: int) -> list[tuple[int, int]]:
    return [(i, j) for i in range(size) for j in range(i + 1, size + 1)]


def _yes(condition: bool) -> str:
    return "YES" if condition else "NO"


def _joined(values: object) -> str:
    return " ".join(map(str, values))  # type: ignore[call-overload]


def _edges(text: str, width: int = 2) -> tuple[int, list[tuple[int, ...]]]:
    n, _m, *rest = _ints(text)
    return n, [tuple(rest[i : i + width]) for i in range(0, len(rest), width)]


def _pairs(text: str) -> list[tuple[int, int]]:
    values = _array(text)
    return list(zip(values[::2], values[1::2]))


def _distances(n: int, edges: list[tuple[int, ...]]) -> list[list[float]]:
    table = [[0 if a == b else math.inf for b in range(n)] for a in range(n)]
    for a, b, *weight in edges:
        length = min(table[a - 1][b - 1], weight[0] if weight else 1)
        table[a - 1][b - 1] = table[b - 1][a - 1] = length
    for k, i, j in product(range(n), repeat=3):
        table[i][j] = min(table[i][j], table[i][k] + table[k][j])
    return table


def _finite(value: float) -> str:
    return "-1" if value == math.inf else str(value)


def _spanning_tree(text: str) -> str:
    n, edges = _edges(text, 3)
    totals = [
        sum(edge[2] for edge in chosen)
        for chosen in combinations(edges, n - 1)
        if max(_distances(n, list(chosen))[0]) < math.inf
    ]
    return str(min(totals, default=-1))


def _topological(text: str) -> str:
    n, edges = _edges(text)
    for order in permutations(range(1, n + 1)):
        if all(order.index(a) < order.index(b) for a, b in edges):
            return _joined(order)
    return "IMPOSSIBLE"


def _maze(text: str) -> str:
    rows, columns, *grid = text.split()
    size = int(rows), int(columns)
    free = [cell for cell in product(range(size[0]), range(size[1])) if grid[cell[0]][cell[1]] == "."]
    edges = [
        (i + 1, j + 1)
        for (i, a), (j, b) in combinations(enumerate(free), 2)
        if abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1
    ]
    return _finite(_distances(len(free), edges)[0][-1])


def _grid_paths(text: str) -> str:
    rows, columns, *grid = text.split()

    @cache
    def walk(r: int, c: int) -> int:
        if r >= int(rows) or c >= int(columns) or grid[r][c] == "#":
            return 0
        return 1 if (r, c) == (int(rows) - 1, int(columns) - 1) else walk(r + 1, c) + walk(r, c + 1)

    return str(walk(0, 0) % MOD)


def _subsequences(word: str) -> set[str]:
    return {"".join(letters) for size in range(len(word) + 1) for letters in combinations(word, size)}


def _edit_distance(text: str) -> str:
    a, b = text.split()

    @cache
    def distance(i: int, j: int) -> int:
        if i == len(a) or j == len(b):
            return len(a) - i + len(b) - j
        if a[i] == b[j]:
            return distance(i + 1, j + 1)
        return 1 + min(distance(i + 1, j + 1), distance(i + 1, j), distance(i, j + 1))

    return str(distance(0, 0))


def _splits(word: str) -> list[list[str]]:
    result = []
    for cuts in product((False, True), repeat=len(word) - 1):
        parts = [word[0]]
        for cut, letter in zip(cuts, word[1:]):
            if cut:
                parts.append(letter)
            else:
                parts[-1] += letter
        result.append(parts)
    return result


def _knapsack(text: str) -> str:
    capacity, rest = _keyed(text)
    items = list(zip(rest[::2], rest[1::2]))
    return str(
        max(
            sum(value for _weight, value in chosen)
            for size in range(len(items) + 1)
            for chosen in combinations(items, size)
            if sum(weight for weight, _value in chosen) <= capacity
        )
    )


def _coin_ways(text: str) -> str:
    amount, coins = _keyed(text)

    @cache
    def ways(left: int, index: int) -> int:
        if left == 0:
            return 1
        if left < 0 or index == len(coins):
            return 0
        return ways(left - coins[index], index) + ways(left, index + 1)

    return str(ways(amount, 0) % MOD)


def _matrix_chain(text: str) -> str:
    def cost(sizes: tuple[int, ...]) -> int:
        if len(sizes) <= 2:
            return 0
        return min(
            sizes[i - 1] * sizes[i] * sizes[i + 1] + cost(sizes[:i] + sizes[i + 1 :]) for i in range(1, len(sizes) - 1)
        )

    return str(cost(tuple(_array(text))))


def _activities(text: str) -> str:
    intervals = _pairs(text)
    return str(
        max(
            size
            for size in range(len(intervals) + 1)
            for chosen in combinations(intervals, size)
            if all(a[1] <= b[0] or b[1] <= a[0] for a, b in combinations(chosen, 2))
        )
    )


def _josephus(text: str) -> str:
    n, k = _ints(text)
    circle = deque(range(1, n + 1))
    while len(circle) > 1:
        circle.rotate(-(k - 1))
        circle.popleft()
    return str(circle[0])


def _lru(text: str) -> str:
    header, *operations = text.strip().split("\n")
    uses: list[tuple[str, str]] = []
    output = []
    for operation in operations:
        name, key, *value = operation.split()
        held = dict(uses)
        if name == "GET":
            output.append(held.get(key, "-1"))
            value = [held[key]] if key in held else []
        if value:
            uses = [use for use in uses if use[0] != key] + [(key, value[0])]
        uses = uses[-int(header.split()[0]) :]
    return "\n".join(output)


def _zero_triplets(text: str) -> str:
    return str(len({tuple(sorted(chosen)) for chosen in combinations(_array(text), 3) if sum(chosen) == 0}))


def _windows(text: str) -> str:
    k, values = _keyed(text)
    return _joined(max(values[i : i + k]) for i in range(len(values) - k + 1))


def _rotated(text: str) -> str:
    target, values = _keyed(text)
    return str(values.index(target) if target in values else -1)


def _median(text: str) -> str:
    values = sorted(_ints(text)[2:])
    while len(values) > 2:
        values = values[1:-1]
    return f"{sum(values) / len(values):.1f}"


def _spiral(text: str) -> str:
    rows, columns, *values = _ints(text)
    seen: set[tuple[int, int]] = set()
    r, c, dr, dc = 0, 0, 0, 1
    result = []
    while len(result) < rows * columns:
        seen.add((r, c))
        result.append(values[r * columns + c])
        following = r + dr, c + dc
        if not (0 <= following[0] < rows and 0 <= following[1] < columns) or following in seen:
            dr, dc = dc, -dr
        r, c = r + dr, c + dc
    return _joined(result)


def _range_minimum(text: str) -> str:
    n, _q, *rest = _ints(text)
    return "\n".join(str(min(rest[a - 1 : b])) for a, b in zip(rest[n::2], rest[n + 1 :: 2]))


def _palindrome(word: str) -> bool:
    return word == word[::-1]


def _column_title(text: str) -> str:
    n, size = int(text) - 1, 1
    while n >= 26**size:
        n, size = n - 26**size, size + 1
    return "".join(chr(65 + n // 26**place % 26) for place in reversed(range(size)))


BRUTE_FORCE: dict[str, Callable[[str], str]] = {
    "Run-Length Encoding": lambda t: "".join(
        f"{t[i]}{j - i}"
        for i, j in _spans(len(t.strip()))
        if len(set(t[i:j])) == 1 and (i == 0 or t[i - 1] != t[i]) and t[j] != t[i]
    ),
    "Majority Element": lambda t: str(next((v for v in _array(t) if _array(t).count(v) * 2 > _ints(t)[0]), -1)),
    "Move Zeroes": lambda t: _joined(sorted(_array(t), key=lambda value: value == 0)),
    "Hamming Distance": lambda t: str(sum(t.split()[0][i] != t.split()[1][i] for i in range(len(t.split()[0])))),
    "Modular Exponentiation": lambda t: str(_ints(t)[0] ** _ints(t)[1] % _ints(t)[2]),
    "Prime Factorization": lambda t: _joined(
        p for p in range(2, int(t) + 1) if all(p % d for d in range(2, math.isqrt(p) + 1))
        for power in range(1, 12) if int(t) % p**power == 0
    ),
    "Sum of Divisors": lambda t: str(sum(d for d in range(1, int(t) + 1) if int(t) % d == 0)),
    "Spreadsheet Column Title": _column_title,
    "Binomial Coefficient Modulo": lambda t: str(math.comb(*_ints(t)) % MOD),
    "Euler's Totient": lambda t: str(sum(math.gcd(i, int(t)) == 1 for i in range(1, int(t) + 1))),
    "Josephus Problem": _josephus,
    "Subarray Sum Equals K": lambda t: str(sum(sum(_keyed(t)[1][i:j]) == _keyed(t)[0] for i, j in _spans(_ints(t)[0]))),
    "Longest Substring Without Repeats": lambda t: str(
        max(j - i for i, j in _spans(len(t.strip())) if len(set(t[i:j])) == j - i)
    ),
    "Minimum Size Subarray Sum": lambda t: str(
        min((j - i for i, j in _spans(_ints(t)[0]) if sum(_keyed(t)[1][i:j]) >= _keyed(t)[0]), default=0)
    ),
    "Product of Array Except Self": lambda t: _joined(
        math.prod(v for j, v in enumerate(_array(t)) if j != i) for i in range(_ints(t)[0])
    ),
    "Container With Most Water": lambda t: str(
        max((j - i) * min(a, b) for (i, a), (j, b) in combinations(enumerate(_array(t)), 2))
    ),
    "Zero-Sum Triplets": _zero_triplets,
    "Next Greater Element": lambda t: _joined(
        next((b for b in _array(t)[i:] if b > a), -1) for i, a in enumerate(_array(t))
    ),
    "Kth Largest Element": lambda t: str(sorted(_keyed(t)[1])[-_keyed(t)[0]]),
    "Top K Frequent Values": lambda t: _joined(
        sorted(sorted(set(_keyed(t)[1])), key=_keyed(t)[1].count, reverse=True)[: _keyed(t)[0]]
    ),
    "Search in Rotated Array": _rotated,
    "Spiral Matrix": _spiral,
    "Median of Two Sorted Arrays": _median,
    "Pattern Occurrences": lambda t: str(
        sum(t.split()[0].startswith(t.split()[1], i) for i in range(len(t.split()[0])))
    ),
    "Longest Palindromic Substring Length": lambda t: str(
        max(j - i for i, j in _spans(len(t.strip())) if _palindrome(t[i:j]))
    ),
    "LRU Cache": _lru,
    "House Robber": lambda t: str(
        max(
            sum(v for v, taken in zip(_array(t), mask) if taken)
            for mask in product((0, 1), repeat=_ints(t)[0])
            if all(a + b < 2 for a, b in zip(mask, mask[1:]))
        )
    ),
    "Longest Common Subsequence": lambda t: str(max(map(len, set.intersection(*map(_subsequences, t.split()))))),
    "Edit Distance": _edit_distance,
    "0/1 Knapsack": _knapsack,
    "Coin Change Ways": _coin_ways,
    "Grid Paths With Obstacles": _grid_paths,
    "Equal Subset Partition": lambda t: _yes(
        any(sum(v if s else -v for v, s in zip(_array(t), mask)) == 0 for mask in product((0, 1), repeat=_ints(t)[0]))
    ),
    "Decode Ways": lambda t: str(
        sum(all(p[0] != "0" and int(p) <= 26 for p in parts) for parts in _splits(t.strip()))
    ),
    "Word Break": lambda t: _yes(any(set(parts) <= set(t.split()[2:]) for parts in _splits(t.split()[0]))),
    "Shortest Path in a Maze": _maze,
    "Connected Components": lambda t: str(
        len({tuple(d < math.inf for d in row) for row in _distances(*_edges(t))})
    ),
    "Bipartite Check": lambda t: _yes(
        any(
            all(colours[a - 1] != colours[b - 1] for a, b in _edges(t)[1])
            for colours in product((0, 1), repeat=_edges(t)[0])
        )
    ),
    "Tree Diameter": lambda t: str(max(map(max, _distances(_ints(t)[0], _pairs(t))))),
    "Activity Selection": _activities,
    "Meeting Rooms": lambda t: str(
        max(sum(a <= time < b for a, b in _pairs(t)) for time in range(max(_array(t))))
    ),
    "Sliding Window Maximum": _windows,
    "Trapping Rain Water": lambda t: str(
        sum(min(max(_array(t)[: i + 1]), max(_array(t)[i:])) - h for i, h in enumerate(_array(t)))
    ),
    "Largest Rectangle in Histogram": lambda t: str(
        max((j - i) * min(_array(t)[i:j]) for i, j in _spans(_ints(t)[0]))
    ),
    "Count Inversions": lambda t: str(sum(a > b for a, b in combinations(_array(t), 2))),
    "Range Minimum Queries": _range_minimum,
    "Weighted Shortest Path": lambda t: _finite(_distances(*_edges(t, 3))[0][-1]),
    "Minimum Spanning Tree": _spanning_tree,
    "Topological Order": _topological,
    "Matrix Chain Multiplication": _matrix_chain,
    "Palindrome Partitioning": lambda t: str(
        min(len(parts) - 1 for parts in _splits(t.strip()) if all(map(_palindrome, parts)))
    ),
    "Expression Evaluator": lambda t: str(eval(t)),  # noqa: S307 - generated digits and operators only
}


def test_every_generated_problem_has_a_brute_force_check() -> None:
    assert set(BRUTE_FORCE) == {problem.title for problem in CATALOG if problem.make}


@pytest.mark.parametrize("title", BRUTE_FORCE)
def test_reference_solution_agrees_with_brute_force(title: str) -> None:
    problem = BY_TITLE[title]
    assert problem.make is not None
    rng = random.Random(7)
    # The first size is always small enough for an exhaustive answer.
    limit = min(problem.sizes[0], 8)
    if title in {"Modular Exponentiation", "Prime Factorization", "Sum of Divisors", "Euler's Totient"}:
        limit = 400
    elif title == "Spreadsheet Column Title":
        limit = 30_000
    outputs = set()
    for _ in range(ROUNDS):
        text = problem.make(rng, rng.randint(3, limit))
        expected = BRUTE_FORCE[title](text)
        assert problem.solve(text) == expected, text
        outputs.add(expected)
    assert len(outputs) > 1


@pytest.mark.parametrize("problem", CATALOG, ids=lambda problem: problem.title)
def test_samples_and_hidden_tests(problem: CatalogProblem) -> None:
    for text, output in problem.samples:
        assert compare_outputs(problem.solve(text), output), text
    tests = problem.tests()
    assert len({text for text, *_rest in tests}) == len(tests)
    assert sum(hidden for *_rest, hidden in tests) >= 3
    assert len({output for _text, output, _hidden in tests}) >= 2
    for _text, output, _hidden in tests:
        for token in output.split():
            if token.lstrip("-").isdigit():
                assert -(2**63) <= int(token) < 2**63
    # Hidden inputs are generated, so they must be identical on every run.
    assert tests == problem.tests()


def test_roman_numerals_round_trip() -> None:
    assert all(BY_TITLE["Roman to Integer"].solve(_to_roman(n)) == str(n) for n in range(1, 4000))
