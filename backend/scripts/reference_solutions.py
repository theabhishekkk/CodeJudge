"""Trusted reference solutions for the seeded problems.

They verify every hand-written expected output (see ``tests/test_seed_catalog.py``) and
compute the outputs of the additional hidden tests in ``EXTRA_INPUTS``.
"""

from __future__ import annotations

import math
import random
from bisect import bisect_left
from collections import Counter
from itertools import accumulate
from typing import Callable, Sequence

Solution = Callable[[str], str]
MOD = 1_000_000_007


def _ints(text: str) -> list[int]:
    return [int(token) for token in text.split()]


def _array(text: str) -> list[int]:
    values = _ints(text)
    return values[1 : 1 + values[0]]


def _joined(values: Sequence[object]) -> str:
    return " ".join(map(str, values))


def _line(text: str) -> str:
    return text.split("\n")[0]


def _yes_no(condition: bool) -> str:
    return "YES" if condition else "NO"


def _matrix(values: list[int], rows: int, columns: int) -> list[list[int]]:
    return [values[row * columns : (row + 1) * columns] for row in range(rows)]


def _fibonacci(n: int, modulus: int | None = None) -> int:
    a, b = 0, 1
    for _ in range(n):
        a, b = b, (a + b) % modulus if modulus else a + b
    return a


def _count_primes(text: str) -> str:
    n = int(text)
    sieve = bytearray([1]) * (n + 1)
    sieve[:2] = bytes(min(2, n + 1))
    for value in range(2, math.isqrt(n) + 1):
        if sieve[value]:
            sieve[value * value :: value] = bytes(len(range(value * value, n + 1, value)))
    return str(sum(sieve))


def _increasing_subsequence(text: str) -> str:
    tails: list[int] = []
    for value in _array(text):
        position = bisect_left(tails, value)
        tails[position : position + 1] = [value]
    return str(len(tails))


def _nth_distinct(text: str, *, largest: bool) -> str:
    distinct = sorted(set(_array(text)), reverse=largest)
    return str(distinct[1]) if len(distinct) > 1 else "N/A"


def _search(text: str) -> str:
    values, query = _array(text), _ints(text)[-1]
    return str(values.index(query)) if query in values else "-1"


def _brackets(text: str) -> str:
    pairs = {")": "(", "]": "[", "}": "{"}
    stack: list[str] = []
    for character in _line(text):
        if character in "([{":
            stack.append(character)
        elif character in pairs and (not stack or stack.pop() != pairs[character]):
            return "NO"
    return _yes_no(not stack)


def _two_sum(text: str) -> str:
    target = _ints(text)[-1]
    seen: set[int] = set()
    for value in _array(text):
        if target - value in seen:
            return "1"
        seen.add(value)
    return "0"


def _rotate(text: str) -> str:
    n, k, *values = _ints(text)
    shift = k % n if n else 0
    return _joined(values[shift:] + values[:shift])


def _maximum_subarray(text: str) -> str:
    return str(max(accumulate(_array(text), lambda best, value: max(best + value, value))))


def _first_unique(text: str) -> str:
    word = _line(text).strip()
    counts = Counter(word)
    return next((letter for letter in word if counts[letter] == 1), "-1")


def _common_prefix(text: str) -> str:
    words = text.split()[1:]
    if not words:
        return "-"
    low, high = min(words), max(words)
    length = next((i for i, (a, b) in enumerate(zip(low, high)) if a != b), min(len(low), len(high)))
    return low[:length] or "-"


def _transpose(text: str) -> str:
    rows, columns, *values = _ints(text)
    return "\n".join(_joined(column) for column in zip(*_matrix(values, rows, columns)))


def _diagonals(text: str) -> str:
    n, *values = _ints(text)
    grid = _matrix(values, n, n)
    return str(sum(grid[i][i] + (grid[i][n - 1 - i] if i != n - 1 - i else 0) for i in range(n)))


def _coins(text: str) -> str:
    amount = _ints(text)[-1]
    best = [0] + [amount + 1] * amount
    for coin in _array(text):
        for value in range(coin, amount + 1):
            best[value] = min(best[value], best[value - coin] + 1)
    return str(best[amount]) if best[amount] <= amount else "-1"


def _range_sums(text: str) -> str:
    n, *values = _ints(text)
    prefix = [0, *accumulate(values[:n])]
    queries = values[n + 1 :]
    return "\n".join(str(prefix[r + 1] - prefix[left]) for left, r in zip(queries[::2], queries[1::2]))


def _islands(text: str) -> str:
    rows, columns, *values = _ints(text)
    land = {divmod(index, columns) for index, value in enumerate(values[: rows * columns]) if value}
    count = 0
    while land:
        count += 1
        stack = [land.pop()]
        while stack:
            row, column = stack.pop()
            for cell in ((row + 1, column), (row - 1, column), (row, column + 1), (row, column - 1)):
                if cell in land:
                    land.remove(cell)
                    stack.append(cell)
    return str(count)


def _merge_intervals(text: str) -> str:
    values = _ints(text)[1:]
    merged: list[list[int]] = []
    for start, end in sorted(zip(values[::2], values[1::2])):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return "\n".join([str(len(merged)), *map(_joined, merged)])


def _best_trade(text: str) -> str:
    prices = _array(text)
    return str(max((price - low for price, low in zip(prices, accumulate(prices, min))), default=0))


def _rotate_matrix(text: str) -> str:
    n, *values = _ints(text)
    return "\n".join(_joined(row) for row in zip(*reversed(_matrix(values, n, n))))


def _merge_arrays(text: str) -> str:
    n, m, *values = _ints(text)
    return _joined(sorted(values[: n + m]))


def _power_of_two(text: str) -> str:
    n = int(text)
    return _yes_no(n > 0 and n & (n - 1) == 0)


SOLUTIONS: dict[str, Solution] = {
    "A+B": lambda text: str(sum(_ints(text))),
    "Sum of Array": lambda text: str(sum(_array(text))),
    "Reverse String": lambda text: _line(text)[::-1],
    "Fibonacci Modulo": lambda text: str(_fibonacci(int(text), MOD)),
    "Prime Counting": _count_primes,
    "Longest Increasing Subsequence": _increasing_subsequence,
    "Palindrome Check": lambda text: _yes_no(_line(text) == _line(text)[::-1]),
    "Count Even Numbers": lambda text: str(sum(value % 2 == 0 for value in _array(text))),
    "Maximum Element": lambda text: str(max(_array(text))),
    "Second Largest": lambda text: _nth_distinct(text, largest=True),
    "Binary Search": _search,
    "Balanced Brackets": _brackets,
    "Two Sum": _two_sum,
    "Anagram Check": lambda text: _yes_no(sorted(text.split("\n")[0]) == sorted(text.split("\n")[1])),
    "Decimal to Binary": lambda text: f"{int(text):b}",
    "Digit Sum": lambda text: str(sum(map(int, text.strip()))),
    "Product of Two Integers": lambda text: str(math.prod(_ints(text))),
    "Even or Odd": lambda text: "ODD" if int(text) % 2 else "EVEN",
    "Factorial": lambda text: str(math.factorial(int(text))),
    "Greatest Common Divisor": lambda text: str(math.gcd(*_ints(text))),
    "Least Common Multiple": lambda text: str(math.lcm(*_ints(text))),
    "Count Vowels": lambda text: str(sum(letter in "aeiou" for letter in _line(text).lower())),
    "Reverse Array": lambda text: _joined(_array(text)[::-1]),
    "Left Rotate Array": _rotate,
    "Unique Values in Sorted Array": lambda text: _joined(sorted(set(_array(text)))),
    "Missing Number": lambda text: str(sum(range(_ints(text)[0] + 1)) - sum(_array(text))),
    "Maximum Subarray Sum": _maximum_subarray,
    "Climbing Stairs": lambda text: str(_fibonacci(int(text) + 1)),
    "Valid Parentheses": _brackets,
    "Merge Sorted Arrays": _merge_arrays,
    "First Non-Repeating Character": _first_unique,
    "Power of Two": _power_of_two,
    "Longest Common Prefix": _common_prefix,
    "Matrix Transpose": _transpose,
    "Matrix Diagonal Sum": _diagonals,
    "Minimum Coin Change": _coins,
    "Range Sum Queries": _range_sums,
    "Number of Islands": _islands,
    "Merge Intervals": _merge_intervals,
    "Best Time to Buy and Sell": _best_trade,
    "Word Count": lambda text: str(len(_line(text).split())),
    "Rotate Matrix Clockwise": _rotate_matrix,
    "Second Smallest Distinct Value": lambda text: _nth_distinct(text, largest=False),
}


def _build_extra_inputs() -> dict[str, tuple[str, ...]]:
    """Edge cases plus deterministic larger inputs that defeat hard-coded or partial answers."""
    rng = random.Random(20261101)

    def numbers(count: int, low: int, high: int) -> list[int]:
        return [rng.randint(low, high) for _ in range(count)]

    def array(values: Sequence[int], *suffix: int) -> str:
        return "\n".join([str(len(values)), _joined(values), *map(str, suffix)]) + "\n"

    def grid(rows: int, columns: int, low: int, high: int, header: str) -> str:
        return "\n".join([header, *(_joined(numbers(columns, low, high)) for _ in range(rows))]) + "\n"

    ordered = sorted(rng.sample(range(-5000, 5000), 300))
    left, right = sorted(numbers(200, -999, 999)), sorted(numbers(150, -999, 999))
    missing = rng.sample(range(501), 501)
    letters = "".join(rng.choices("abcdefghij", k=200))
    intervals = [(start, start + rng.randint(0, 40)) for start in numbers(80, -1000, 1000)]
    queries = [sorted(rng.sample(range(200), 2)) for _ in range(100)]
    return {
        "Sum of Array": (array(numbers(1000, -10**6, 10**6)),),
        "Reverse String": ("two words\n", letters + "\n"),
        "Fibonacci Modulo": ("2\n", "44\n", "99999\n"),
        "Prime Counting": ("3\n", "7919\n", "200000\n"),
        "Longest Increasing Subsequence": ("4\n2 2 2 2\n", array(numbers(500, -1000, 1000))),
        "Palindrome Check": ("ab\n", "a\n", letters + letters[::-1] + "\n"),
        "Count Even Numbers": ("2\n-3 -4\n", array(numbers(500, -999, 999))),
        "Maximum Element": ("3\n-5 -2 -9\n", array(numbers(500, -(10**9), 10**9))),
        "Second Largest": ("2\n-1 -2\n", array(numbers(500, -(10**6), 10**6))),
        "Binary Search": (array(ordered, ordered[0]), array(ordered, ordered[-1]), array(ordered, 9999)),
        "Balanced Brackets": (")(\n", "(((\n", "{[()()]}[]\n"),
        "Two Sum": ("1\n5\n10\n", "2\n5 5\n10\n", "4\n-3 8 1 2\n5\n"),
        "Anagram Check": ("aab\nabb\n", "abc\nabcd\n", "a\na\n"),
        "Decimal to Binary": ("1\n", "255\n", "1000000007\n"),
        "Digit Sum": ("0\n", "9" * 18 + "\n"),
        "Product of Two Integers": ("0 -5\n", "-100000 -100000\n"),
        "Even or Odd": ("0\n", "7\n", "-4\n"),
        "Factorial": ("1\n", "13\n"),
        "Greatest Common Divisor": ("17 13\n", "1000000000 750000000\n"),
        "Least Common Multiple": ("7 7\n", "1000000 999999\n"),
        "Count Vowels": ("AEIOU aeiou\n", "Hello, World 2026!\n"),
        "Reverse Array": ("1\n-7\n", array(numbers(300, -999, 999))),
        "Left Rotate Array": ("0 5\n\n", "4 0\n1 2 3 4\n", "3 3\n7 8 9\n"),
        "Unique Values in Sorted Array": ("0\n\n", array(sorted(numbers(300, -50, 50)))),
        "Missing Number": ("3\n1 2 3\n", f"500\n{_joined([v for v in missing if v != 250])}\n"),
        "Maximum Subarray Sum": ("1\n7\n", array(numbers(500, -1000, 1000))),
        "Climbing Stairs": ("1\n", "2\n", "90\n"),
        "Valid Parentheses": ("\n", ")\n", "{[]}()\n"),
        "Merge Sorted Arrays": ("2 0\n3 4\n\n", f"200 150\n{_joined(left)}\n{_joined(right)}\n"),
        "First Non-Repeating Character": ("z\n", "aabbc\n", "leetcode\n"),
        "Power of Two": ("1\n", "1023\n", f"{2**40}\n"),
        "Longest Common Prefix": ("0\n", "1\nsolo\n", "3\ntest\ntesting\ntester\n"),
        "Matrix Transpose": ("1 3\n1 2 3\n", grid(12, 7, -99, 99, "12 7")),
        "Matrix Diagonal Sum": ("2\n1 2\n3 4\n", grid(15, 15, -99, 99, "15")),
        "Minimum Coin Change": ("3\n1 3 4\n6\n", "3\n5 7 11\n998\n"),
        "Range Sum Queries": (
            "3\n1 -1 5\n2\n0 1\n0 2\n",
            array(numbers(200, -999, 999), 100) + "\n".join(map(_joined, queries)) + "\n",
        ),
        "Number of Islands": ("1 1\n1\n", "3 3\n1 0 1\n0 1 0\n1 0 1\n", grid(30, 30, 0, 1, "30 30")),
        "Merge Intervals": (
            "3\n5 6\n1 10\n2 3\n",
            f"{len(intervals)}\n" + "\n".join(map(_joined, intervals)) + "\n",
        ),
        "Best Time to Buy and Sell": ("1\n5\n", "2\n1 9\n", array(numbers(500, 1, 10**6))),
        "Word Count": ("one\n", "a b  c   d\n"),
        "Rotate Matrix Clockwise": ("2\n1 2\n3 4\n", grid(12, 12, -99, 99, "12")),
        "Second Smallest Distinct Value": ("1\n5\n", array(numbers(500, -(10**6), 10**6))),
    }


EXTRA_INPUTS = _build_extra_inputs()


def extra_tests(title: str) -> tuple[tuple[str, str, bool], ...]:
    """Additional hidden tests, in the same shape as the hand-written ones in ``seed.py``."""
    solution = SOLUTIONS[title]
    return tuple((text, solution(text) + "\n", True) for text in EXTRA_INPUTS.get(title, ()))
