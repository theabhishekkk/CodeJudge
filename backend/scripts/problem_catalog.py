"""Additional seeded problems, each defined with its own reference solution.

Sample outputs are written by hand. Hidden outputs come from the reference solution, which
``tests/test_problem_catalog.py`` checks against independent brute-force implementations.
"""

from __future__ import annotations

import heapq
import math
import random
from bisect import bisect_left, insort
from collections import Counter, OrderedDict, defaultdict, deque
from dataclasses import dataclass
from itertools import accumulate, groupby
from typing import Callable, Iterable

MOD = 1_000_000_007


@dataclass(frozen=True)
class CatalogProblem:
    title: str
    difficulty: str
    topic: str
    statement: str
    solve: Callable[[str], str]
    samples: tuple[tuple[str, str], ...]
    edges: tuple[str, ...] = ()
    make: Callable[[random.Random, int], str] | None = None
    sizes: tuple[int, ...] = ()
    time_limit_ms: int = 2000
    memory_limit_mb: int = 256

    def hidden_inputs(self) -> list[str]:
        rng = random.Random(self.title)
        generated = [self.make(rng, size) for size in self.sizes] if self.make else []
        return [*self.edges, *generated]

    def tests(self) -> tuple[tuple[str, str, bool], ...]:
        return (
            *((text, output, False) for text, output in self.samples),
            *((text, self.solve(text) + "\n", True) for text in self.hidden_inputs()),
        )


# Parsing and input generation helpers


def _ints(text: str) -> list[int]:
    return [int(token) for token in text.split()]


def _array(text: str) -> list[int]:
    n, *values = _ints(text)
    return values[:n]


def _join(values: Iterable[object], separator: str = " ") -> str:
    return separator.join(map(str, values))


def _lines(*rows: object) -> str:
    return "\n".join(_join(row) if isinstance(row, (list, tuple)) else str(row) for row in rows) + "\n"


def _yes(condition: bool) -> str:
    return "YES" if condition else "NO"


def _nums(rng: random.Random, n: int, low: int, high: int) -> list[int]:
    return [rng.randint(low, high) for _ in range(n)]


def _word(rng: random.Random, n: int, alphabet: str = "abc") -> str:
    return "".join(rng.choices(alphabet, k=n))


def _array_input(low: int, high: int) -> Callable[[random.Random, int], str]:
    return lambda rng, n: _lines(n, _nums(rng, n, low, high))


def _words_input(alphabet: str) -> Callable[[random.Random, int], str]:
    return lambda rng, n: _word(rng, n, alphabet) + "\n"


def _two_words(rng: random.Random, n: int) -> str:
    return _lines(_word(rng, n), _word(rng, max(1, n - rng.randint(0, 3))))


def _edges_input(rng: random.Random, n: int, *, weighted: bool = False, acyclic: bool = False) -> str:
    n = max(2, n)
    pairs: set[tuple[int, int]] = set()
    order = rng.sample(range(1, n + 1), n)
    for _ in range(n * 2 if weighted or acyclic else n):
        a, b = sorted(rng.sample(range(n), 2))
        pairs.add((order[a], order[b]) if acyclic else (a + 1, b + 1))
    if acyclic and rng.random() < 0.3:
        a, b = next(iter(sorted(pairs)))
        pairs.add((b, a))
    rows = [(a, b, rng.randint(1, 100)) if weighted else (a, b) for a, b in sorted(pairs)]
    rng.shuffle(rows)
    return _lines((n, len(rows)), *rows)


def _graph(text: str) -> tuple[int, list[tuple[int, int]]]:
    n, _m, *rest = _ints(text)
    return n, list(zip(rest[::2], rest[1::2]))


def _weighted_graph(text: str) -> tuple[int, list[tuple[int, int, int]]]:
    n, _m, *rest = _ints(text)
    return n, list(zip(rest[::3], rest[1::3], rest[2::3]))


# Reference solutions


def _fizzbuzz(text: str) -> str:
    return _join((("Fizz" * (i % 3 == 0) + "Buzz" * (i % 5 == 0)) or i for i in range(1, int(text) + 1)), "\n")


def _divisor_sum(n: int) -> int:
    return sum(d + (n // d if d * d != n else 0) for d in range(1, math.isqrt(n) + 1) if n % d == 0)


def _caesar(text: str) -> str:
    shift, line = text.rstrip("\n").split("\n")
    k = int(shift)

    def move(c: str) -> str:
        if not c.isalpha():
            return c
        base = ord("a") if c.islower() else ord("A")
        return chr((ord(c) - base + k) % 26 + base)

    return "".join(map(move, line))


def _roman(text: str) -> str:
    values = [dict(I=1, V=5, X=10, L=50, C=100, D=500, M=1000)[c] for c in text.strip()]
    return str(sum(-v if v < following else v for v, following in zip(values, [*values[1:], 0])))


def _to_roman(n: int) -> str:
    result = ""
    symbols = zip((1000, 900, 500, 400, 100, 90, 50, 40, 10, 9, 5, 4, 1), "M CM D CD C XC L XL X IX V IV I".split())
    for value, symbol in symbols:
        result += symbol * (n // value)
        n %= value
    return result


def _majority(text: str) -> str:
    values = _array(text)
    value, count = Counter(values).most_common(1)[0]
    return str(value) if count > len(values) // 2 else "-1"


def _move_zeroes(text: str) -> str:
    values = _array(text)
    kept = [value for value in values if value]
    return _join(kept + [0] * (len(values) - len(kept)))


def _collatz(text: str) -> str:
    n, steps = int(text), 0
    while n != 1:
        n, steps = (3 * n + 1 if n % 2 else n // 2), steps + 1
    return str(steps)


def _triangle(text: str) -> str:
    a, b, c = sorted(_ints(text))
    if a + b <= c:
        return "INVALID"
    return {1: "EQUILATERAL", 2: "ISOSCELES", 3: "SCALENE"}[len({a, b, c})]


def _single_number(text: str) -> str:
    result = 0
    for value in _array(text):
        result ^= value
    return str(result)


def _factorize(n: int) -> list[int]:
    factors, divisor = [], 2
    while divisor * divisor <= n:
        while n % divisor == 0:
            factors.append(divisor)
            n //= divisor
        divisor += 1
    return factors + ([n] if n > 1 else [])


def _trailing_zeroes(text: str) -> str:
    n, total = int(text), 0
    while n:
        n //= 5
        total += n
    return str(total)


def _column_title(text: str) -> str:
    n, title = int(text), ""
    while n:
        n, remainder = divmod(n - 1, 26)
        title = chr(65 + remainder) + title
    return title


def _binomial(text: str) -> str:
    n, k = _ints(text)
    if k > n:
        return "0"
    top = bottom = 1
    for i in range(1, min(k, n - k) + 1):
        top, bottom = top * (n - i + 1) % MOD, bottom * i % MOD
    return str(top * pow(bottom, MOD - 2, MOD) % MOD)


def _totient(text: str) -> str:
    n = int(text)
    for prime in set(_factorize(n)):
        n -= n // prime
    return str(n)


def _subarrays_with_sum(text: str) -> str:
    n, k, *values = _ints(text)
    seen, total, count = Counter({0: 1}), 0, 0
    for value in values[:n]:
        total += value
        count += seen[total - k]
        seen[total] += 1
    return str(count)


def _longest_unique(text: str) -> str:
    last: dict[str, int] = {}
    start = best = 0
    for i, c in enumerate(text.strip()):
        start = max(start, last.get(c, -1) + 1)
        last[c] = i
        best = max(best, i - start + 1)
    return str(best)


def _product_except_self(text: str) -> str:
    values = _array(text)
    before = [1, *accumulate(values, lambda a, b: a * b)]
    after = [1, *accumulate(reversed(values), lambda a, b: a * b)][::-1]
    return _join(before[i] * after[i + 1] for i in range(len(values)))


def _most_water(text: str) -> str:
    heights = _array(text)
    left, right, best = 0, len(heights) - 1, 0
    while left < right:
        best = max(best, (right - left) * min(heights[left], heights[right]))
        if heights[left] < heights[right]:
            left += 1
        else:
            right -= 1
    return str(best)


def _zero_triplets(text: str) -> str:
    counts = Counter(_array(text))
    distinct = sorted(counts)
    total = 0
    for i, a in enumerate(distinct):
        for b in distinct[i:]:
            c = -a - b
            if c < b:
                break
            if c in counts and all(counts[v] >= need for v, need in Counter((a, b, c)).items()):
                total += 1
    return str(total)


def _window_maximum(text: str) -> str:
    n, k, *values = _ints(text)
    window: deque[int] = deque()
    result = []
    for i, value in enumerate(values[:n]):
        while window and values[window[-1]] <= value:
            window.pop()
        window.append(i)
        if window[0] <= i - k:
            window.popleft()
        if i >= k - 1:
            result.append(values[window[0]])
    return _join(result)


def _rain_water(text: str) -> str:
    heights = _array(text)
    left = accumulate(heights, max)
    right = list(accumulate(reversed(heights), max))[::-1]
    return str(sum(min(a, b) - h for a, b, h in zip(left, right, heights)))


def _next_greater(text: str) -> str:
    values = _array(text)
    result, stack = [-1] * len(values), []
    for i, value in enumerate(values):
        while stack and values[stack[-1]] < value:
            result[stack.pop()] = value
        stack.append(i)
    return _join(result)


def _largest_rectangle(text: str) -> str:
    best, stack = 0, []
    for i, height in enumerate([*_array(text), 0]):
        start = i
        while stack and stack[-1][1] >= height:
            start, previous = stack.pop()
            best = max(best, previous * (i - start))
        stack.append((start, height))
    return str(best)


def _kth_largest(text: str) -> str:
    n, k, *values = _ints(text)
    return str(sorted(values[:n], reverse=True)[k - 1])


def _top_k(text: str) -> str:
    n, k, *values = _ints(text)
    ranked = sorted(Counter(values[:n]).items(), key=lambda item: (-item[1], item[0]))
    return _join(value for value, _count in ranked[:k])


def _shortest_subarray(text: str) -> str:
    n, target, *values = _ints(text)
    start = total = 0
    best = n + 1
    for end, value in enumerate(values[:n]):
        total += value
        while total >= target:
            best = min(best, end - start + 1)
            total -= values[start]
            start += 1
    return str(best if best <= n else 0)


def _inversions(text: str) -> str:
    seen: list[int] = []
    total = 0
    for value in reversed(_array(text)):
        total += bisect_left(seen, value)
        insort(seen, value)
    return str(total)


def _rotated_search(text: str) -> str:
    n, target, *values = _ints(text)
    low, high = 0, n - 1
    while low <= high:
        middle = (low + high) // 2
        if values[middle] == target:
            return str(middle)
        if values[low] <= values[middle]:
            if values[low] <= target < values[middle]:
                high = middle - 1
            else:
                low = middle + 1
        elif values[middle] < target <= values[high]:
            low = middle + 1
        else:
            high = middle - 1
    return "-1"


def _rotated_input(rng: random.Random, n: int) -> str:
    values = sorted(rng.sample(range(-5 * n, 5 * n), n))
    pivot = rng.randrange(n)
    target = rng.choice(values) if rng.random() < 0.7 else 5 * n + 1
    return _lines((n, target), values[pivot:] + values[:pivot])


def _spiral(text: str) -> str:
    rows, columns, *values = _ints(text)
    grid = [values[r * columns : (r + 1) * columns] for r in range(rows)]
    result: list[int] = []
    while grid:
        result += grid.pop(0)
        grid = [list(row) for row in zip(*grid)][::-1]
    return _join(result)


def _two_array_median(text: str) -> str:
    n, m, *values = _ints(text)
    merged = sorted(values[: n + m])
    size = len(merged)
    return f"{(merged[(size - 1) // 2] + merged[size // 2]) / 2:.1f}"


def _median_input(rng: random.Random, n: int) -> str:
    m = rng.randint(1, n)
    return _lines((n, m), sorted(_nums(rng, n, -9999, 9999)), sorted(_nums(rng, m, -9999, 9999)))


def _house_robber(text: str) -> str:
    take = skip = 0
    for value in _array(text):
        take, skip = skip + value, max(take, skip)
    return str(max(take, skip))


def _lcs(text: str) -> str:
    a, b = text.split()
    row = [0] * (len(b) + 1)
    for x in a:
        diagonal = 0
        for j, y in enumerate(b, start=1):
            diagonal, row[j] = row[j], diagonal + 1 if x == y else max(row[j], row[j - 1])
    return str(row[-1])


def _edit_distance(text: str) -> str:
    a, b = text.split()
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, start=1):
        diagonal, row[0] = row[0], i
        for j, y in enumerate(b, start=1):
            diagonal, row[j] = row[j], min(diagonal + (x != y), row[j] + 1, row[j - 1] + 1)
    return str(row[-1])


def _knapsack(text: str) -> str:
    n, capacity, *rest = _ints(text)
    best = [0] * (capacity + 1)
    for weight, value in zip(rest[: 2 * n : 2], rest[1 : 2 * n : 2]):
        for space in range(capacity, weight - 1, -1):
            best[space] = max(best[space], best[space - weight] + value)
    return str(best[capacity])


def _knapsack_input(rng: random.Random, n: int) -> str:
    items = [(rng.randint(1, 20), rng.randint(1, 1000)) for _ in range(n)]
    return _lines((n, 5 * n), *items)


def _coin_ways(text: str) -> str:
    n, amount, *coins = _ints(text)
    ways = [1] + [0] * amount
    for coin in coins[:n]:
        for value in range(coin, amount + 1):
            ways[value] = (ways[value] + ways[value - coin]) % MOD
    return str(ways[amount])


def _coin_ways_input(rng: random.Random, n: int) -> str:
    return _lines((n, 12 * n), rng.sample(range(1, 3 * n + 1), n))


def _grid(text: str) -> list[str]:
    return text.split()[2:]


def _grid_input(rng: random.Random, n: int) -> str:
    rows, columns = max(2, n), max(2, n + rng.randint(-1, 1))
    cells = [["#" if rng.random() < 0.2 else "." for _ in range(columns)] for _ in range(rows)]
    cells[0][0] = cells[-1][-1] = "."
    return _lines((rows, columns), *("".join(row) for row in cells))


def _grid_paths(text: str) -> str:
    grid = _grid(text)
    ways = [1] + [0] * (len(grid[0]) - 1)
    for row in grid:
        for j, cell in enumerate(row):
            ways[j] = 0 if cell == "#" else (ways[j] + (ways[j - 1] if j else 0)) % MOD
    return str(ways[-1])


def _equal_partition(text: str) -> str:
    values = _array(text)
    reachable = 1
    for value in values:
        reachable |= reachable << value
    return _yes(sum(values) % 2 == 0 and bool(reachable >> sum(values) // 2 & 1))


def _longest_palindrome(text: str) -> str:
    word = text.strip()
    best = 0
    for center in range(2 * len(word) - 1):
        left, right = center // 2, (center + 1) // 2
        while left >= 0 and right < len(word) and word[left] == word[right]:
            left, right = left - 1, right + 1
        best = max(best, right - left - 1)
    return str(best)


def _decode_ways(text: str) -> str:
    digits = text.strip()
    previous, current = 0, 1
    for i, digit in enumerate(digits):
        following = current if digit != "0" else 0
        if i and 10 <= int(digits[i - 1 : i + 1]) <= 26:
            following += previous
        previous, current = current, following % MOD
    return str(current)


def _matrix_chain(text: str) -> str:
    sizes = _ints(text)[1:]
    n = len(sizes) - 1
    cost = [[0] * n for _ in range(n)]
    for length in range(1, n):
        for i in range(n - length):
            j = i + length
            cost[i][j] = min(
                cost[i][k] + cost[k + 1][j] + sizes[i] * sizes[k + 1] * sizes[j + 1] for k in range(i, j)
            )
    return str(cost[0][-1])


def _word_break(text: str) -> str:
    word, _n, *words = text.split()
    reachable = [True] + [False] * len(word)
    for end in range(1, len(word) + 1):
        reachable[end] = any(word.endswith(w, 0, end) and reachable[end - len(w)] for w in words if len(w) <= end)
    return _yes(reachable[-1])


def _word_break_input(rng: random.Random, n: int) -> str:
    words = sorted({_word(rng, rng.randint(2, 4), "ab") for _ in range(4)})
    text = ""
    while len(text) < n:
        text += rng.choice(words)
    if rng.random() < 0.5:
        text += "c"
    return _lines(text, len(words), words)


def _palindrome_cuts(text: str) -> str:
    word = text.strip()
    n = len(word)
    cuts = list(range(-1, n))
    for center in range(2 * n - 1):
        left, right = center // 2, (center + 1) // 2
        while left >= 0 and right < n and word[left] == word[right]:
            cuts[right + 1] = min(cuts[right + 1], cuts[left] + 1)
            left, right = left - 1, right + 1
    return str(cuts[n])


def _maze(text: str) -> str:
    grid = _grid(text)
    rows, columns = len(grid), len(grid[0])
    distance = {(0, 0): 0}
    queue = deque(distance)
    while queue:
        r, c = queue.popleft()
        for cell in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
            if 0 <= cell[0] < rows and 0 <= cell[1] < columns and grid[cell[0]][cell[1]] == "." and cell not in distance:
                distance[cell] = distance[r, c] + 1
                queue.append(cell)
    return str(distance.get((rows - 1, columns - 1), -1))


def _dijkstra(text: str) -> str:
    n, edges = _weighted_graph(text)
    neighbours: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for a, b, weight in edges:
        neighbours[a].append((b, weight))
        neighbours[b].append((a, weight))
    distance: dict[int, int] = {}
    heap = [(0, 1)]
    while heap:
        length, node = heapq.heappop(heap)
        if node in distance:
            continue
        distance[node] = length
        for other, weight in neighbours[node]:
            if other not in distance:
                heapq.heappush(heap, (length + weight, other))
    return str(distance.get(n, -1))


def _topological_order(text: str) -> str:
    n, edges = _graph(text)
    following: dict[int, list[int]] = defaultdict(list)
    incoming = [0] * (n + 1)
    for a, b in edges:
        following[a].append(b)
        incoming[b] += 1
    ready = [node for node in range(1, n + 1) if not incoming[node]]
    order = []
    while ready:
        node = heapq.heappop(ready)
        order.append(node)
        for other in following[node]:
            incoming[other] -= 1
            if not incoming[other]:
                heapq.heappush(ready, other)
    return _join(order) if len(order) == n else "IMPOSSIBLE"


def _find(parent: list[int], node: int) -> int:
    while parent[node] != node:
        parent[node] = parent[parent[node]]
        node = parent[node]
    return node


def _components(text: str) -> str:
    n, edges = _graph(text)
    parent = list(range(n + 1))
    for a, b in edges:
        a, b = _find(parent, a), _find(parent, b)
        n -= a != b
        parent[a] = b
    return str(n)


def _spanning_tree(text: str) -> str:
    n, edges = _weighted_graph(text)
    parent, total, used = list(range(n + 1)), 0, 0
    for a, b, weight in sorted(edges, key=lambda edge: edge[2]):
        a, b = _find(parent, a), _find(parent, b)
        if a != b:
            parent[a] = b
            total, used = total + weight, used + 1
    return str(total) if used == n - 1 else "-1"


def _bipartite(text: str) -> str:
    n, edges = _graph(text)
    parent = list(range(2 * n + 1))
    for a, b in edges:
        parent[_find(parent, a)] = _find(parent, b + n)
        parent[_find(parent, b)] = _find(parent, a + n)
    return _yes(all(_find(parent, node) != _find(parent, node + n) for node in range(1, n + 1)))


def _tree_diameter(text: str) -> str:
    n, *rest = _ints(text)
    neighbours: dict[int, list[int]] = defaultdict(list)
    for a, b in zip(rest[::2], rest[1::2]):
        neighbours[a].append(b)
        neighbours[b].append(a)

    def farthest(start: int) -> tuple[int, int]:
        seen, queue = {start: 0}, deque([start])
        while queue:
            node = queue.popleft()
            for other in neighbours[node]:
                if other not in seen:
                    seen[other] = seen[node] + 1
                    queue.append(other)
        return node, seen[node]

    return str(farthest(farthest(1)[0])[1])


def _tree_input(rng: random.Random, n: int) -> str:
    return _lines(n, *((rng.randint(max(1, node - 4), node - 1), node) for node in range(2, n + 1)))


def _queens(text: str) -> str:
    full = (1 << int(text)) - 1

    def place(columns: int, left: int, right: int) -> int:
        if columns == full:
            return 1
        total, free = 0, full & ~(columns | left | right)
        while free:
            bit = free & -free
            free ^= bit
            total += place(columns | bit, (left | bit) << 1, (right | bit) >> 1)
        return total

    return str(place(0, 0, 0))


def _intervals(text: str) -> list[tuple[int, int]]:
    values = _ints(text)[1:]
    return list(zip(values[::2], values[1::2]))


def _intervals_input(rng: random.Random, n: int) -> str:
    return _lines(n, *((start, start + rng.randint(1, 50)) for start in _nums(rng, n, 0, 4 * n)))


def _activities(text: str) -> str:
    free, count = -1, 0
    for start, end in sorted(_intervals(text), key=lambda interval: interval[1]):
        if start >= free:
            free, count = end, count + 1
    return str(count)


def _meeting_rooms(text: str) -> str:
    events = sorted(event for start, end in _intervals(text) for event in ((start, 1), (end, -1)))
    return str(max(accumulate(change for _time, change in events)))


def _expression(text: str) -> str:
    """Shunting-yard evaluation of +, -, * and parentheses."""
    values: list[int] = []
    operators: list[str] = []
    rank = {"+": 1, "-": 1, "*": 2}

    def apply() -> None:
        right, left = values.pop(), values.pop()
        values.append({"+": left + right, "-": left - right, "*": left * right}[operators.pop()])

    for is_number, group in groupby(text.replace(" ", "").strip(), str.isdigit):
        if is_number:
            values.append(int("".join(group)))
            continue
        for symbol in group:
            if symbol == "(":
                operators.append(symbol)
            elif symbol == ")":
                while operators[-1] != "(":
                    apply()
                operators.pop()
            else:
                while operators and rank.get(operators[-1], 0) >= rank[symbol]:
                    apply()
                operators.append(symbol)
    while operators:
        apply()
    return str(values[0])


def _expression_input(rng: random.Random, n: int) -> str:
    def build(size: int) -> str:
        if size <= 1:
            return str(rng.randint(0, 99))
        split = rng.randint(1, size - 1)
        # Multiply only small parts, so every intermediate result fits in 64 bits.
        operator = rng.choice("+-*") if size <= 4 else rng.choice("+-")
        body = f"{build(split)} {operator} {build(size - split)}"
        return f"({body})" if rng.random() < 0.6 else body

    return build(n) + "\n"


def _lru(text: str) -> str:
    header, *operations = text.strip().split("\n")
    capacity = int(header.split()[0])
    cache: OrderedDict[str, str] = OrderedDict()
    output = []
    for operation in operations:
        name, key, *value = operation.split()
        if name == "GET":
            output.append(cache.get(key, "-1"))
        else:
            cache[key] = value[0]
        if key in cache:
            cache.move_to_end(key)
        if len(cache) > capacity:
            cache.popitem(last=False)
    return _join(output, "\n")


def _lru_input(rng: random.Random, n: int) -> str:
    capacity = max(1, n // 10)
    keys = 2 * capacity
    rows = [
        ("GET", rng.randint(1, keys)) if rng.random() < 0.5 else ("PUT", rng.randint(1, keys), rng.randint(0, 999))
        for _ in range(n)
    ]
    return _lines((capacity, n + 1), *rows, ("GET", 1))


def _josephus(text: str) -> str:
    n, k = _ints(text)
    survivor = 0
    for size in range(2, n + 1):
        survivor = (survivor + k) % size
    return str(survivor + 1)


def _occurrences(text: str) -> str:
    haystack, pattern = text.split()
    combined = f"{pattern}#{haystack}"
    border = [0] * len(combined)
    for i in range(1, len(combined)):
        length = border[i - 1]
        while length and combined[i] != combined[length]:
            length = border[length - 1]
        border[i] = length + (combined[i] == combined[length])
    return str(border.count(len(pattern)))


def _range_minimum(text: str) -> str:
    n, _q, *rest = _ints(text)
    table = [rest[:n]]
    while 2 ** len(table) <= n:
        half, last = 2 ** (len(table) - 1), table[-1]
        table.append([min(a, b) for a, b in zip(last, last[half:])])
    result = []
    for left, right in zip(rest[n::2], rest[n + 1 :: 2]):
        level = (right - left + 1).bit_length() - 1
        result.append(min(table[level][left - 1], table[level][right - 2**level]))
    return _join(result, "\n")


def _range_minimum_input(rng: random.Random, n: int) -> str:
    queries = [sorted(_nums(rng, 2, 1, n)) for _ in range(n)]
    return _lines((n, n), _nums(rng, n, -(10**6), 10**6), *queries)


def _with_k(low: int, high: int, k_low: int, k_high: int | None = None) -> Callable[[random.Random, int], str]:
    """Array input whose first line is ``n k``; ``k_high=None`` means k may be as large as n."""
    return lambda rng, n: _lines(
        (n, rng.randint(k_low, n if k_high is None else k_high)), _nums(rng, n, low, high)
    )


def _run_length(text: str) -> str:
    return "".join(f"{letter}{len(list(run))}" for letter, run in groupby(text.strip()))


def _pascal(text: str) -> str:
    n = int(text)
    return _join(math.comb(n, k) for k in range(n + 1))


CATALOG: tuple[CatalogProblem, ...] = (
    # Easy
    CatalogProblem(
        "FizzBuzz", "easy", "Math",
        "For every integer from 1 to n print one line: \"Fizz\" if it is divisible by 3, \"Buzz\" if it is divisible by 5, \"FizzBuzz\" if it is divisible by both, and the number itself otherwise.\n\nInput: one integer n.\nOutput: n lines.\nConstraints: 1 ≤ n ≤ 1000.",
        _fizzbuzz, (("5\n", "1\n2\nFizz\n4\nBuzz\n"),), ("1\n", "15\n", "1000\n"),
    ),
    CatalogProblem(
        "Leap Year", "easy", "Math",
        "Decide whether a year is a leap year. A leap year is divisible by 4, except that years divisible by 100 are leap years only if they are also divisible by 400.\n\nInput: one integer y.\nOutput: YES or NO.\nConstraints: 1 ≤ y ≤ 9999.",
        lambda t: _yes(int(t) % 4 == 0 and (int(t) % 100 != 0 or int(t) % 400 == 0)),
        (("2024\n", "YES\n"), ("1900\n", "NO\n")), ("2000\n", "2023\n", "2100\n", "4\n"),
    ),
    CatalogProblem(
        "Perfect Number", "easy", "Math",
        "A number is perfect if it equals the sum of its positive divisors other than itself. Decide whether n is perfect.\n\nInput: one integer n.\nOutput: YES or NO.\nConstraints: 1 ≤ n ≤ 10^9.",
        lambda t: _yes(int(t) > 1 and _divisor_sum(int(t)) == 2 * int(t)),
        (("28\n", "YES\n"), ("12\n", "NO\n")), ("1\n", "6\n", "33550336\n", "999999937\n"),
    ),
    CatalogProblem(
        "Collatz Steps", "easy", "Math",
        "Start from n and repeat until you reach 1: if the number is even, halve it; otherwise multiply it by 3 and add 1. Print how many steps this takes.\n\nInput: one integer n.\nOutput: the number of steps.\nConstraints: 1 ≤ n ≤ 10^6. Intermediate values can exceed 32 bits.",
        _collatz, (("6\n", "8\n"), ("1\n", "0\n")), ("27\n", "837799\n", "999999\n"),
    ),
    CatalogProblem(
        "Count Set Bits", "easy", "Bit Manipulation",
        "Print the number of 1 bits in the binary representation of n.\n\nInput: one integer n.\nOutput: the number of 1 bits.\nConstraints: 0 ≤ n ≤ 10^18.",
        lambda t: str(int(t).bit_count()), (("11\n", "3\n"), ("0\n", "0\n")), ("1023\n", "1000000000000000000\n", "4294967296\n"),
    ),
    CatalogProblem(
        "Integer Square Root", "easy", "Math",
        "Print the largest integer r such that r × r ≤ n.\n\nInput: one integer n.\nOutput: r.\nConstraints: 0 ≤ n ≤ 10^18. Floating-point square roots are not exact enough for the largest values.",
        lambda t: str(math.isqrt(int(t))), (("10\n", "3\n"), ("16\n", "4\n")), ("0\n", "1\n", "999999999999999999\n", "1000000000000000000\n"),
    ),
    CatalogProblem(
        "Triangle Type", "easy", "Math",
        "Classify a triangle by its three side lengths. Print INVALID if no triangle with positive area has these sides. Otherwise print EQUILATERAL (three equal sides), ISOSCELES (exactly two equal sides), or SCALENE.\n\nInput: three integers a, b, c.\nOutput: one word.\nConstraints: 1 ≤ a, b, c ≤ 10^9.",
        _triangle, (("3 4 5\n", "SCALENE\n"), ("1 2 3\n", "INVALID\n")), ("7 7 7\n", "5 8 5\n", "1 1 2\n", "1000000000 1000000000 1\n"),
    ),
    CatalogProblem(
        "Trailing Zeroes in Factorial", "easy", "Math",
        "Print how many zeroes n! ends with.\n\nInput: one integer n.\nOutput: the number of trailing zeroes.\nConstraints: 0 ≤ n ≤ 10^9. Computing the factorial itself is far too slow.",
        _trailing_zeroes, (("5\n", "1\n"), ("25\n", "6\n")), ("0\n", "4\n", "1000000000\n"),
    ),
    CatalogProblem(
        "Pascal's Triangle Row", "easy", "Math",
        "Print row n of Pascal's triangle. Row 0 is \"1\", and every inner number is the sum of the two numbers above it.\n\nInput: one integer n.\nOutput: n + 1 integers separated by spaces.\nConstraints: 0 ≤ n ≤ 60.",
        _pascal, (("4\n", "1 4 6 4 1\n"),), ("0\n", "1\n", "33\n", "60\n"),
    ),
    CatalogProblem(
        "Caesar Cipher", "easy", "Strings",
        "Shift every letter of a message k places forward in the alphabet, wrapping from z to a. Keep upper and lower case, and leave every other character unchanged.\n\nInput: k on the first line, the message on the second.\nOutput: the encrypted message.\nConstraints: 0 ≤ k ≤ 1000; the message has 1 to 1000 printable ASCII characters and starts and ends with a letter.",
        _caesar, (("3\nHello, xyz\n", "Khoor, abc\n"),), ("0\nSame text\n", "26\nZebra\n", "705\nThe quick brown fox jumps over 13 lazy dogs\n"),
    ),
    CatalogProblem(
        "Run-Length Encoding", "easy", "Strings",
        "Compress a word by replacing each run of equal letters with the letter followed by the length of the run.\n\nInput: one word of lowercase letters.\nOutput: the compressed word.\nConstraints: 1 to 10,000 letters.",
        _run_length, (("aaabcc\n", "a3b1c2\n"),), ("z\n", "a" * 1234 + "\n"), _words_input("ab"), (12, 5000),
    ),
    CatalogProblem(
        "Roman to Integer", "easy", "Strings",
        "Convert a Roman numeral to an integer. The symbols are I = 1, V = 5, X = 10, L = 50, C = 100, D = 500, and M = 1000. A smaller symbol directly before a larger one is subtracted, as in IV = 4 and CM = 900.\n\nInput: one valid Roman numeral between 1 and 3999.\nOutput: its value.",
        _roman, (("LVIII\n", "58\n"), ("MCMXCIV\n", "1994\n")), ("I\n", "XLIX\n", "MMMCMXCIX\n", "DCCCXC\n"),
    ),
    CatalogProblem(
        "Pangram Check", "easy", "Strings",
        "Decide whether a sentence contains every letter of the English alphabet at least once, ignoring case.\n\nInput: one line of text.\nOutput: YES or NO.\nConstraints: 1 to 1000 characters.",
        lambda t: _yes(set("abcdefghijklmnopqrstuvwxyz") <= set(t.lower())),
        (("The quick brown fox jumps over the lazy dog\n", "YES\n"), ("Hello world\n", "NO\n")),
        ("ABCDEFGHIJKLMNOPQRSTUVWXYZ\n", "abcdefghijklmnopqrstuvwxy 0123456789\n", "Pack my box with five dozen liquor jugs!\n"),
    ),
    CatalogProblem(
        "Reverse Words", "easy", "Strings",
        "Print the words of a sentence in reverse order, separated by single spaces.\n\nInput: one line with at least one word; words may be separated by several spaces.\nOutput: the words in reverse order.\nConstraints: 1 to 1000 characters.",
        lambda t: _join(reversed(t.split())), (("the sky is blue\n", "blue is sky the\n"),), ("single\n", "  many   spaces here \n", "a b c d e f g\n"),
    ),
    CatalogProblem(
        "Hamming Distance", "easy", "Strings",
        "Print the number of positions at which two words of equal length differ.\n\nInput: two words of lowercase letters, one per line.\nOutput: the number of differing positions.\nConstraints: 1 to 10,000 letters.",
        lambda t: str(sum(a != b for a, b in zip(*t.split()))), (("karolin\nkathrin\n", "3\n"),), ("a\na\n", "ab\nba\n"),
        lambda rng, n: _lines(_word(rng, n), _word(rng, n)), (50, 5000),
    ),
    CatalogProblem(
        "Majority Element", "easy", "Arrays",
        "Print the value that appears more than n / 2 times in an array, or -1 if there is no such value.\n\nInput: n, then n integers.\nOutput: the majority value or -1.\nConstraints: 1 ≤ n ≤ 10,000; 0 ≤ value ≤ 10^9.",
        _majority, (("5\n2 1 2 3 2\n", "2\n"), ("4\n1 1 2 2\n", "-1\n")), ("1\n7\n", _lines(4001, [5] * 2001 + list(range(10, 2010)))), _array_input(0, 1), (9, 5001),
    ),
    CatalogProblem(
        "Move Zeroes", "easy", "Arrays",
        "Move every zero in an array to the end and keep the other values in their original order.\n\nInput: n, then n integers.\nOutput: the rearranged array.\nConstraints: 1 ≤ n ≤ 10,000; |value| ≤ 10^9.",
        _move_zeroes, (("5\n0 1 0 3 12\n", "1 3 12 0 0\n"),), ("1\n0\n", "3\n1 2 3\n"), _array_input(-2, 2), (10, 5000),
    ),
    CatalogProblem(
        "Single Number", "easy", "Bit Manipulation",
        "Every value in an array appears exactly twice, except one that appears once. Print that value.\n\nInput: n (odd), then n integers.\nOutput: the value that appears once.\nConstraints: 1 ≤ n ≤ 10,001; 0 ≤ value ≤ 10^9.",
        _single_number, (("5\n4 1 2 1 2\n", "4\n"),), ("1\n9\n", "3\n0 5 5\n", _lines(5001, [*range(2500), *range(2501)])),
    ),
    # Medium: numbers
    CatalogProblem(
        "Modular Exponentiation", "medium", "Math",
        "Compute a^b mod m.\n\nInput: three integers a, b, m.\nOutput: the remainder.\nConstraints: 0 ≤ a, b ≤ 10^18; 1 ≤ m ≤ 10^9. By definition a^0 = 1, and every number is 0 modulo 1.",
        lambda t: str(pow(*_ints(t))), (("2 10 1000\n", "24\n"), ("3 0 7\n", "1\n")),
        ("5 0 1\n", "0 5 13\n", "123456789012345678 987654321098765432 998244353\n", "1000000000000000000 1000000000000000000 999999937\n"),
        lambda rng, n: _lines((rng.randint(0, n), rng.randint(0, n), rng.randint(1, n))), (1000,),
    ),
    CatalogProblem(
        "Prime Factorization", "medium", "Math",
        "Print the prime factors of n in increasing order. Repeat a factor as many times as it divides n.\n\nInput: one integer n.\nOutput: the prime factors separated by spaces.\nConstraints: 2 ≤ n ≤ 10^12.",
        lambda t: _join(_factorize(int(t))), (("360\n", "2 2 2 3 3 5\n"), ("13\n", "13\n")),
        ("2\n", "999966000289\n", "1099511627776\n", "999999999989\n"), lambda rng, n: f"{rng.randint(2, n)}\n", (10**6,),
    ),
    CatalogProblem(
        "Sum of Divisors", "medium", "Math",
        "Print the sum of all positive divisors of n, including 1 and n.\n\nInput: one integer n.\nOutput: the sum.\nConstraints: 1 ≤ n ≤ 10^12.",
        lambda t: str(_divisor_sum(int(t))), (("12\n", "28\n"),), ("1\n", "36\n", "1000000000000\n", "999999999989\n"),
        lambda rng, n: f"{rng.randint(1, n)}\n", (10**6,),
    ),
    CatalogProblem(
        "Spreadsheet Column Title", "medium", "Math",
        "Spreadsheet columns are named A, B, …, Z, AA, AB, and so on. Print the name of column n.\n\nInput: one integer n.\nOutput: the column name.\nConstraints: 1 ≤ n ≤ 2 × 10^9.",
        _column_title, (("28\n", "AB\n"), ("701\n", "ZY\n")), ("1\n", "26\n", "702\n", "703\n", "2000000000\n"),
        lambda rng, n: f"{rng.randint(1, n)}\n", (10**5,),
    ),
    CatalogProblem(
        "Binomial Coefficient Modulo", "medium", "Math",
        "Print the number of ways to choose k items out of n, modulo 1,000,000,007.\n\nInput: two integers n and k.\nOutput: C(n, k) mod 1,000,000,007.\nConstraints: 0 ≤ n, k ≤ 200,000. The answer is 0 when k > n.",
        _binomial, (("5 2\n", "10\n"), ("3 5\n", "0\n")), ("0 0\n", "1000 1000\n", "200000 100000\n"),
        lambda rng, n: _lines((n, rng.randint(0, n))), (60, 5000),
    ),
    CatalogProblem(
        "Euler's Totient", "medium", "Math",
        "Print how many integers from 1 to n have no common divisor with n other than 1.\n\nInput: one integer n.\nOutput: the count.\nConstraints: 1 ≤ n ≤ 10^12.",
        _totient, (("9\n", "6\n"), ("1\n", "1\n")), ("2\n", "999999999989\n", "1000000000000\n"),
        lambda rng, n: f"{rng.randint(1, n)}\n", (5000,),
    ),
    CatalogProblem(
        "Josephus Problem", "medium", "Math",
        "People numbered 1 to n stand in a circle. Starting from person 1, count k people and remove the k-th; then continue counting from the next person. Print the number of the last person left.\n\nInput: two integers n and k.\nOutput: the survivor.\nConstraints: 1 ≤ n ≤ 100,000; 1 ≤ k ≤ 10^9.",
        _josephus, (("7 3\n", "4\n"),), ("1 5\n", "10 1\n", "100000 999999999\n"), lambda rng, n: _lines((n, rng.randint(1, 2 * n))), (41, 5000),
    ),
    # Medium: arrays and strings
    CatalogProblem(
        "Subarray Sum Equals K", "medium", "Arrays",
        "Print how many contiguous subarrays have a sum of exactly k.\n\nInput: n and k, then n integers.\nOutput: the number of subarrays.\nConstraints: 1 ≤ n ≤ 20,000; |value| ≤ 1000; |k| ≤ 10^7.",
        _subarrays_with_sum, (("3 2\n1 1 1\n", "2\n"),), ("1 0\n0\n", "4 0\n1 -1 1 -1\n"), _with_k(-5, 5, -5, 5), (12, 10000),
    ),
    CatalogProblem(
        "Longest Substring Without Repeats", "medium", "Sliding Window",
        "Print the length of the longest contiguous part of a word in which no letter repeats.\n\nInput: one word of lowercase letters.\nOutput: the length.\nConstraints: 1 to 50,000 letters.",
        _longest_unique, (("abcabcbb\n", "3\n"), ("bbbb\n", "1\n")), ("a\n", "abba\n", "abcdefghijklmnopqrstuvwxyz\n"),
        _words_input("abcdefgh"), (12, 30000),
    ),
    CatalogProblem(
        "Minimum Size Subarray Sum", "medium", "Sliding Window",
        "Print the length of the shortest contiguous subarray whose sum is at least s, or 0 if there is none.\n\nInput: n and s, then n positive integers.\nOutput: the length or 0.\nConstraints: 1 ≤ n ≤ 20,000; 1 ≤ value ≤ 10,000; 1 ≤ s ≤ 10^9.",
        _shortest_subarray, (("6 7\n2 3 1 2 4 3\n", "2\n"), ("3 100\n1 2 3\n", "0\n")), ("1 5\n5\n", "4 10\n1 2 3 4\n"),
        lambda rng, n: _lines((n, rng.randint(1, 4 * n)), _nums(rng, n, 1, 10)), (12, 10000),
    ),
    CatalogProblem(
        "Product of Array Except Self", "medium", "Arrays",
        "For every position print the product of all the other values in the array.\n\nInput: n, then n integers.\nOutput: n products separated by spaces.\nConstraints: 2 ≤ n ≤ 10,000; every product fits in a signed 64-bit integer. The array may contain zeroes.",
        _product_except_self, (("4\n1 2 3 4\n", "24 12 8 6\n"),), ("3\n0 5 2\n", "3\n0 0 7\n", "2\n-3 9\n", _lines(4000, [1, -1] * 2000)),
        _array_input(-3, 3), (12, 30),
    ),
    CatalogProblem(
        "Container With Most Water", "medium", "Two Pointers",
        "Vertical walls stand at positions 0 to n - 1. Choose two of them: the water between them is their distance times the height of the lower wall. Print the largest possible amount.\n\nInput: n, then n heights.\nOutput: the largest amount.\nConstraints: 2 ≤ n ≤ 20,000; 0 ≤ height ≤ 10,000.",
        _most_water, (("9\n1 8 6 2 5 4 8 3 7\n", "49\n"),), ("2\n1 1\n", "2\n0 9\n"), _array_input(0, 10000), (12, 10000),
    ),
    CatalogProblem(
        "Zero-Sum Triplets", "medium", "Two Pointers",
        "Choose three different positions whose values add up to 0. Print how many different sets of values can be chosen this way. Triplets with the same three values count once.\n\nInput: n, then n integers.\nOutput: the number of distinct triplets.\nConstraints: 3 ≤ n ≤ 1000; |value| ≤ 10^6.",
        _zero_triplets, (("6\n-1 0 1 2 -1 -4\n", "2\n"),), ("3\n0 0 0\n", "3\n1 2 3\n", "5\n-2 1 1 1 1\n"), lambda rng, n: _lines(n, _nums(rng, n, -n, n)), (12, 800),
        time_limit_ms=3000,
    ),
    CatalogProblem(
        "Next Greater Element", "medium", "Stacks",
        "For every value in an array print the first larger value to its right, or -1 if there is none.\n\nInput: n, then n integers.\nOutput: n integers separated by spaces.\nConstraints: 1 ≤ n ≤ 20,000; 0 ≤ value ≤ 10^9.",
        _next_greater, (("4\n2 1 2 4\n", "4 2 4 -1\n"),), ("1\n5\n", "3\n3 3 3\n", _lines(5000, list(range(5000, 0, -1)))), _array_input(0, 1000), (12, 10000),
    ),
    CatalogProblem(
        "Kth Largest Element", "medium", "Heaps",
        "Print the k-th largest value in an array. Equal values are counted separately.\n\nInput: n and k, then n integers.\nOutput: the k-th largest value.\nConstraints: 1 ≤ k ≤ n ≤ 20,000; |value| ≤ 10^9.",
        _kth_largest, (("6 2\n3 2 1 5 6 4\n", "5\n"),), ("1 1\n-3\n", "4 3\n7 7 7 1\n"), _with_k(-1000, 1000, 1), (12, 10000),
    ),
    CatalogProblem(
        "Top K Frequent Values", "medium", "Hashing",
        "Print the k most frequent values, from most to least frequent. When two values are equally frequent, print the smaller one first.\n\nInput: n and k, then n integers. The array has at least k different values.\nOutput: k values separated by spaces.\nConstraints: 1 ≤ k ≤ n ≤ 20,000; |value| ≤ 10^9.",
        _top_k, (("6 2\n1 1 1 2 2 3\n", "1 2\n"),), ("1 1\n4\n", "4 2\n9 8 9 8\n"),
        lambda rng, n: _lines((n + 5, rng.randint(1, 5)), _nums(rng, n, -9, 9) + [-2, -1, 0, 1, 2]), (12, 10000),
    ),
    CatalogProblem(
        "Search in Rotated Array", "medium", "Binary Search",
        "A sorted array of different values was rotated: some prefix moved to the end. Print the zero-based index of x, or -1 if it is absent.\n\nInput: n and x, then the n values of the rotated array.\nOutput: the index or -1.\nConstraints: 1 ≤ n ≤ 20,000; |value| ≤ 10^9. Try to solve it in O(log n) after reading the input.",
        _rotated_search, (("7 0\n4 5 6 7 0 1 2\n", "4\n"), ("3 9\n1 2 3\n", "-1\n")), ("1 1\n1\n", "2 1\n3 1\n"), _rotated_input, (12, 30, 5000),
    ),
    CatalogProblem(
        "Spiral Matrix", "medium", "Matrix",
        "Print the values of a matrix in clockwise spiral order, starting at the top-left corner and moving right.\n\nInput: r and c, then r rows of c integers.\nOutput: all values separated by spaces.\nConstraints: 1 ≤ r, c ≤ 100; |value| ≤ 10^9.",
        _spiral, (("3 3\n1 2 3\n4 5 6\n7 8 9\n", "1 2 3 6 9 8 7 4 5\n"),), ("1 4\n1 2 3 4\n", "3 1\n1\n2\n3\n"),
        lambda rng, n: _lines((n, n + 2), *(_nums(rng, n + 2, -99, 99) for _ in range(n))), (5, 40),
    ),
    CatalogProblem(
        "Median of Two Sorted Arrays", "medium", "Binary Search",
        "Print the median of all values in two sorted arrays with exactly one digit after the decimal point. For an even number of values, the median is the mean of the two middle values.\n\nInput: n and m, then the n values of the first array and the m values of the second.\nOutput: the median, for example 2.0 or 2.5.\nConstraints: 1 ≤ n, m ≤ 10,000; |value| ≤ 10^6.",
        _two_array_median, (("2 1\n1 3\n2\n", "2.0\n"), ("2 2\n1 2\n3 4\n", "2.5\n")), ("1 1\n5\n5\n", "1 2\n9\n1 2\n"), _median_input, (12, 5000),
    ),
    CatalogProblem(
        "Pattern Occurrences", "medium", "Strings",
        "Print how many times a pattern occurs in a text. Occurrences may overlap.\n\nInput: the text and the pattern, one per line, in lowercase letters.\nOutput: the number of occurrences.\nConstraints: 1 to 50,000 letters each; the pattern is not longer than the text.",
        _occurrences, (("ababa\naba\n", "2\n"),), ("abc\nd\n", "aaaa\naaaa\n", "a" * 30000 + "\n" + "a" * 15000 + "\n"),
        lambda rng, n: _lines(_word(rng, n, "ab"), _word(rng, 3, "ab")), (12, 20000),
    ),
    CatalogProblem(
        "Longest Palindromic Substring Length", "medium", "Strings",
        "Print the length of the longest contiguous part of a word that reads the same forwards and backwards.\n\nInput: one word of lowercase letters.\nOutput: the length.\nConstraints: 1 to 1000 letters.",
        _longest_palindrome, (("babad\n", "3\n"), ("cbbd\n", "2\n")), ("a\n", "a" * 1000 + "\n", "abacdfgdcaba\n"), _words_input("ab"), (12, 1000),
        time_limit_ms=3000,
    ),
    CatalogProblem(
        "LRU Cache", "medium", "Design",
        "Simulate a cache that holds at most c keys. When a new key does not fit, the least recently used key is removed. Both GET and PUT count as a use of the key.\n\nInput: c and q, then q lines of the form \"PUT key value\" or \"GET key\".\nOutput: for every GET, print the value of the key, or -1 if it is not in the cache.\nConstraints: 1 ≤ c ≤ 1000; 1 ≤ q ≤ 10,000; keys are positive integers; 0 ≤ value ≤ 10^9. There is at least one GET.",
        _lru, (("2 6\nPUT 1 10\nPUT 2 20\nGET 1\nPUT 3 30\nGET 2\nGET 3\n", "10\n-1\n30\n"),),
        ("1 4\nPUT 1 1\nPUT 1 2\nGET 1\nGET 2\n", "2 5\nPUT 1 1\nPUT 2 2\nPUT 1 5\nPUT 3 3\nGET 2\n"), _lru_input, (20, 5000),
    ),
    # Medium: dynamic programming
    CatalogProblem(
        "House Robber", "medium", "Dynamic Programming",
        "Houses in a row hold different amounts of money. You may not take money from two neighbouring houses. Print the largest total you can take.\n\nInput: n, then n amounts.\nOutput: the largest total.\nConstraints: 1 ≤ n ≤ 10,000; 0 ≤ amount ≤ 10^6.",
        _house_robber, (("5\n2 7 9 3 1\n", "12\n"),), ("1\n5\n", "2\n1 9\n", "4\n9 1 1 9\n"), _array_input(0, 1000), (12, 5000),
    ),
    CatalogProblem(
        "Longest Common Subsequence", "medium", "Dynamic Programming",
        "A subsequence keeps the order of letters but may skip some. Print the length of the longest subsequence that two words share.\n\nInput: two words of lowercase letters, one per line.\nOutput: the length.\nConstraints: 1 to 1000 letters each.",
        _lcs, (("abcde\nace\n", "3\n"), ("abc\ndef\n", "0\n")), ("a\na\n",), _two_words, (9, 900), time_limit_ms=3000,
    ),
    CatalogProblem(
        "Edit Distance", "medium", "Dynamic Programming",
        "Print the smallest number of single-letter insertions, deletions, and replacements that turn the first word into the second.\n\nInput: two words of lowercase letters, one per line.\nOutput: the number of edits.\nConstraints: 1 to 800 letters each.",
        _edit_distance, (("horse\nros\n", "3\n"), ("intention\nexecution\n", "5\n")), ("a\na\n", "a\nbbbb\n"), _two_words, (7, 700), time_limit_ms=3000,
    ),
    CatalogProblem(
        "0/1 Knapsack", "medium", "Dynamic Programming",
        "Each item has a weight and a value and can be used at most once. Print the largest total value that fits into a knapsack of capacity w.\n\nInput: n and w, then n lines with the weight and value of an item.\nOutput: the largest total value.\nConstraints: 1 ≤ n ≤ 200; 0 ≤ w ≤ 5000; 1 ≤ weight ≤ 5000; 1 ≤ value ≤ 10^6.",
        _knapsack, (("3 4\n1 15\n3 20\n4 30\n", "35\n"),), ("1 0\n1 5\n", "2 5\n6 100\n5 1\n"), _knapsack_input, (10, 200), time_limit_ms=3000,
    ),
    CatalogProblem(
        "Coin Change Ways", "medium", "Dynamic Programming",
        "Print the number of ways to pay an amount with the given coins, modulo 1,000,000,007. Each coin may be used any number of times, and the order of coins does not matter.\n\nInput: n and the amount, then n different coin values.\nOutput: the number of ways modulo 1,000,000,007.\nConstraints: 1 ≤ n ≤ 100; 0 ≤ amount ≤ 5000; 1 ≤ coin ≤ 5000.",
        _coin_ways, (("3 5\n1 2 5\n", "4\n"),), ("1 3\n2\n", "1 0\n7\n"), _coin_ways_input, (4, 100), time_limit_ms=3000,
    ),
    CatalogProblem(
        "Grid Paths With Obstacles", "medium", "Dynamic Programming",
        "A robot starts in the top-left cell of a grid and moves only right or down. Print the number of paths to the bottom-right cell that avoid obstacles, modulo 1,000,000,007.\n\nInput: r and c, then r rows of c characters: '.' is free and '#' is an obstacle.\nOutput: the number of paths modulo 1,000,000,007.\nConstraints: 1 ≤ r, c ≤ 300; the first and last cells are free.",
        _grid_paths, (("3 3\n...\n.#.\n...\n", "2\n"),), ("1 1\n.\n", "2 2\n.#\n#.\n", _lines((60, 60), *["." * 60] * 60)), _grid_input, (5, 200),
    ),
    CatalogProblem(
        "Equal Subset Partition", "medium", "Dynamic Programming",
        "Decide whether an array can be split into two groups with equal sums.\n\nInput: n, then n positive integers.\nOutput: YES or NO.\nConstraints: 1 ≤ n ≤ 200; 1 ≤ value ≤ 100.",
        _equal_partition, (("4\n1 5 11 5\n", "YES\n"), ("4\n1 2 3 5\n", "NO\n")), ("1\n2\n", "3\n2 2 98\n", "2\n100 100\n"), _array_input(1, 100), (8, 9, 200),
    ),
    CatalogProblem(
        "Decode Ways", "medium", "Dynamic Programming",
        "Letters are encoded as numbers: A = 1, B = 2, …, Z = 26. Print how many ways a string of digits can be decoded, modulo 1,000,000,007. Codes have no leading zeroes, so \"06\" is not a letter.\n\nInput: one string of digits.\nOutput: the number of ways modulo 1,000,000,007.\nConstraints: 1 to 10,000 digits.",
        _decode_ways, (("226\n", "3\n"), ("06\n", "0\n")), ("0\n", "10\n", "100\n", "27\n", "1" * 5000 + "\n"), _words_input("1234"), (12, 5000),
    ),
    CatalogProblem(
        "Word Break", "medium", "Dynamic Programming",
        "Decide whether a text can be split into words from a dictionary. Words may be used more than once.\n\nInput: the text on the first line, the number of words n on the second, and the n words on the third. Everything is in lowercase letters.\nOutput: YES or NO.\nConstraints: 1 to 2000 letters in the text; 1 ≤ n ≤ 50; 1 to 20 letters per word.",
        _word_break, (("leetcode\n2\nleet code\n", "YES\n"), ("catsandog\n5\ncats dog sand and cat\n", "NO\n")),
        ("a\n1\nb\n", "a" * 1500 + "b\n3\na aa aaa\n"), _word_break_input, (10, 11, 12, 1500),
    ),
    # Medium: graphs and greedy
    CatalogProblem(
        "Shortest Path in a Maze", "medium", "Graphs",
        "Move up, down, left, or right through the free cells of a grid. Print the smallest number of moves from the top-left to the bottom-right cell, or -1 if there is no path.\n\nInput: r and c, then r rows of c characters: '.' is free and '#' is a wall.\nOutput: the number of moves or -1.\nConstraints: 1 ≤ r, c ≤ 200; the first and last cells are free.",
        _maze, (("3 3\n..#\n#..\n##.\n", "4\n"), ("2 2\n.#\n#.\n", "-1\n")), ("1 1\n.\n", "5 5\n.....\n####.\n.....\n.####\n.....\n"), _grid_input, (6, 7, 150),
        time_limit_ms=3000,
    ),
    CatalogProblem(
        "Connected Components", "medium", "Graphs",
        "Print the number of connected components in an undirected graph.\n\nInput: n and m, then m lines with the two ends of an edge. Vertices are numbered from 1 to n.\nOutput: the number of components.\nConstraints: 1 ≤ n ≤ 10,000; 0 ≤ m ≤ 20,000.",
        _components, (("5 3\n1 2\n2 3\n4 5\n", "2\n"),), ("1 0\n", "4 0\n", "3 3\n1 2\n2 3\n1 3\n"), _edges_input, (8, 5000),
    ),
    CatalogProblem(
        "Bipartite Check", "medium", "Graphs",
        "Decide whether the vertices of an undirected graph can be coloured with two colours so that every edge joins different colours.\n\nInput: n and m, then m lines with the two ends of an edge. Vertices are numbered from 1 to n; no edge joins a vertex to itself.\nOutput: YES or NO.\nConstraints: 1 ≤ n ≤ 10,000; 0 ≤ m ≤ 20,000.",
        _bipartite, (("4 4\n1 2\n2 3\n3 4\n4 1\n", "YES\n"), ("3 3\n1 2\n2 3\n3 1\n", "NO\n")),
        ("1 0\n", _lines((4000, 4000), *((i, i % 4000 + 1) for i in range(1, 4001))), _lines((3999, 3999), *((i, i % 3999 + 1) for i in range(1, 4000)))),
        _edges_input, (5, 6, 7),
    ),
    CatalogProblem(
        "Tree Diameter", "medium", "Trees",
        "Print the number of edges on the longest path between two vertices of a tree.\n\nInput: n, then n - 1 lines with the two ends of an edge. Vertices are numbered from 1 to n.\nOutput: the length of the longest path.\nConstraints: 1 ≤ n ≤ 10,000.",
        _tree_diameter, (("5\n1 2\n1 3\n3 4\n3 5\n", "3\n"),), ("1\n", "2\n1 2\n", _lines(5000, *((i, i + 1) for i in range(1, 5000)))), _tree_input, (10, 5000),
    ),
    CatalogProblem(
        "Activity Selection", "medium", "Greedy",
        "Print the largest number of activities one person can attend. An activity may start exactly when another ends.\n\nInput: n, then n lines with the start and end time of an activity.\nOutput: the largest number of activities.\nConstraints: 1 ≤ n ≤ 10,000; 0 ≤ start < end ≤ 10^9.",
        _activities, (("4\n1 3\n2 4\n3 5\n0 7\n", "2\n"),), ("1\n0 1\n", "3\n0 100\n1 2\n2 3\n"), _intervals_input, (9, 5000),
    ),
    CatalogProblem(
        "Meeting Rooms", "medium", "Greedy",
        "Print the smallest number of rooms needed to hold all meetings. A room is free again exactly when a meeting ends.\n\nInput: n, then n lines with the start and end time of a meeting.\nOutput: the number of rooms.\nConstraints: 1 ≤ n ≤ 10,000; 0 ≤ start < end ≤ 10^9.",
        _meeting_rooms, (("3\n0 30\n5 10\n15 20\n", "2\n"), ("2\n7 10\n2 4\n", "1\n")), ("1\n3 4\n", "2\n1 5\n5 9\n"), _intervals_input, (9, 5000),
    ),
    # Hard
    CatalogProblem(
        "Sliding Window Maximum", "hard", "Sliding Window",
        "A window of k values slides over an array from left to right, one position at a time. Print the largest value in each window.\n\nInput: n and k, then n integers.\nOutput: n - k + 1 values separated by spaces.\nConstraints: 1 ≤ k ≤ n ≤ 30,000; |value| ≤ 10^9.",
        _window_maximum, (("8 3\n1 3 -1 -3 5 3 6 7\n", "3 3 5 5 6 7\n"),), ("1 1\n4\n", "4 4\n1 2 3 4\n", _lines((20000, 10000), list(range(20000, 0, -1)))),
        _with_k(-1000, 1000, 1), (12, 20000),
    ),
    CatalogProblem(
        "Trapping Rain Water", "hard", "Two Pointers",
        "Bars of width 1 form an elevation map. Print how many units of rain water stay between the bars.\n\nInput: n, then n heights.\nOutput: the amount of water.\nConstraints: 1 ≤ n ≤ 20,000; 0 ≤ height ≤ 100,000.",
        _rain_water, (("12\n0 1 0 2 1 0 1 3 2 1 2 1\n", "6\n"),), ("1\n5\n", "3\n5 0 5\n", "4\n1 2 3 4\n"), _array_input(0, 1000), (12, 10000),
    ),
    CatalogProblem(
        "Largest Rectangle in Histogram", "hard", "Stacks",
        "Print the area of the largest rectangle that fits inside a histogram with bars of width 1.\n\nInput: n, then n bar heights.\nOutput: the largest area.\nConstraints: 1 ≤ n ≤ 20,000; 0 ≤ height ≤ 10^9.",
        _largest_rectangle, (("6\n2 1 5 6 2 3\n", "10\n"),), ("1\n0\n", "3\n4 4 4\n", _lines(10000, list(range(1, 10001)))), _array_input(0, 50), (12, 10000),
    ),
    CatalogProblem(
        "Count Inversions", "hard", "Divide and Conquer",
        "An inversion is a pair of positions i < j with a[i] > a[j]. Print the number of inversions.\n\nInput: n, then n integers.\nOutput: the number of inversions.\nConstraints: 1 ≤ n ≤ 30,000; |value| ≤ 10^9. The answer can exceed 32 bits in larger inputs.",
        _inversions, (("5\n2 4 1 3 5\n", "3\n"),), ("1\n1\n", "3\n2 2 2\n", _lines(20000, list(range(20000, 0, -1)))), _array_input(-1000, 1000), (12, 15000),
    ),
    CatalogProblem(
        "Range Minimum Queries", "hard", "Data Structures",
        "Answer q questions about an array: what is the smallest value between positions l and r, inclusive?\n\nInput: n and q, then n integers, then q lines with l and r.\nOutput: one answer per line.\nConstraints: 1 ≤ n, q ≤ 10,000; 1 ≤ l ≤ r ≤ n; |value| ≤ 10^9.",
        _range_minimum, (("5 3\n4 2 6 1 5\n1 3\n3 5\n5 5\n", "2\n1\n5\n"),), ("1 1\n7\n1 1\n",), _range_minimum_input, (10, 5000),
    ),
    CatalogProblem(
        "Weighted Shortest Path", "hard", "Graphs",
        "Print the length of the shortest path from vertex 1 to vertex n in an undirected weighted graph, or -1 if there is no path.\n\nInput: n and m, then m lines with the two ends and the length of an edge.\nOutput: the length or -1.\nConstraints: 1 ≤ n ≤ 5000; 0 ≤ m ≤ 20,000; 1 ≤ length ≤ 10^6.",
        _dijkstra, (("4 4\n1 2 1\n2 3 2\n3 4 1\n1 4 10\n", "4\n"), ("3 1\n1 2 5\n", "-1\n")), ("1 0\n", "2 2\n1 2 9\n1 2 3\n"),
        lambda rng, n: _edges_input(rng, n, weighted=True), (7, 8, 4000),
    ),
    CatalogProblem(
        "Minimum Spanning Tree", "hard", "Graphs",
        "Choose edges of an undirected weighted graph so that all vertices are connected and the total length is as small as possible. Print that total, or -1 if the graph is not connected.\n\nInput: n and m, then m lines with the two ends and the length of an edge.\nOutput: the smallest total or -1.\nConstraints: 1 ≤ n ≤ 5000; 0 ≤ m ≤ 20,000; 1 ≤ length ≤ 10^6.",
        _spanning_tree, (("4 5\n1 2 1\n2 3 2\n3 4 3\n4 1 4\n1 3 5\n", "6\n"), ("3 1\n1 2 5\n", "-1\n")), ("1 0\n", "2 2\n1 2 9\n1 2 3\n"),
        lambda rng, n: _edges_input(rng, n, weighted=True), (5, 6, 9),
    ),
    CatalogProblem(
        "Topological Order", "hard", "Graphs",
        "Task a must be done before task b for every given pair. Print an order in which all tasks can be done. If there are several, print the lexicographically smallest one: the first task is as small as possible, then the second, and so on. Print IMPOSSIBLE if there is no valid order.\n\nInput: n and m, then m lines with a and b.\nOutput: the tasks separated by spaces, or IMPOSSIBLE.\nConstraints: 1 ≤ n ≤ 5000; 0 ≤ m ≤ 20,000.",
        _topological_order, (("4 3\n4 2\n4 3\n2 1\n", "4 2 1 3\n"), ("2 2\n1 2\n2 1\n", "IMPOSSIBLE\n")), ("1 0\n", "3 0\n", _lines((3000, 2999), *((i + 1, i) for i in range(1, 3000)))),
        lambda rng, n: _edges_input(rng, n, acyclic=True), (6, 7, 3000),
    ),
    CatalogProblem(
        "Matrix Chain Multiplication", "hard", "Dynamic Programming",
        "Matrix i has d[i-1] rows and d[i] columns. Multiplying an a × b matrix by a b × c matrix costs a × b × c. Print the smallest total cost of multiplying all matrices in the given order.\n\nInput: the number of matrices n, then the n + 1 sizes d[0] to d[n].\nOutput: the smallest cost.\nConstraints: 1 ≤ n ≤ 80; 1 ≤ size ≤ 1000.",
        _matrix_chain, (("3\n10 30 5 60\n", "4500\n"),), ("1\n5 6\n", "2\n1 2 3\n"), lambda rng, n: _lines(n, _nums(rng, n + 1, 1, 100)), (6, 80),
    ),
    CatalogProblem(
        "Palindrome Partitioning", "hard", "Dynamic Programming",
        "Cut a word into parts so that every part is a palindrome. Print the smallest number of cuts.\n\nInput: one word of lowercase letters.\nOutput: the number of cuts.\nConstraints: 1 to 1000 letters.",
        _palindrome_cuts, (("aab\n", "1\n"), ("racecar\n", "0\n")), ("z\n", "abcdefgh\n", "a" * 900 + "b\n"), _words_input("abc"), (9, 900), time_limit_ms=3000,
    ),
    CatalogProblem(
        "N-Queens Count", "hard", "Backtracking",
        "Print the number of ways to place n queens on an n × n chessboard so that no two queens share a row, a column, or a diagonal.\n\nInput: one integer n.\nOutput: the number of ways.\nConstraints: 1 ≤ n ≤ 9.",
        _queens, (("4\n", "2\n"),), ("1\n", "2\n", "3\n", "6\n", "8\n", "9\n"), time_limit_ms=3000,
    ),
    CatalogProblem(
        "Expression Evaluator", "hard", "Stacks",
        "Evaluate an arithmetic expression with non-negative integers, +, -, *, and parentheses. Multiplication comes before addition and subtraction; operators of the same rank are applied from left to right. Do not use a built-in evaluator.\n\nInput: one line with a valid expression; spaces may appear between numbers and symbols.\nOutput: the value.\nConstraints: 1 to 10,000 characters; every intermediate result fits in a signed 64-bit integer.",
        _expression, (("2 + 3 * (4 - 1)\n", "11\n"),), ("7\n", "((5))\n", "10 - 4 - 3\n", "2*3-4*5\n"), _expression_input, (8, 9, 800),
    ),
)
