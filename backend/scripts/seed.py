from __future__ import annotations

import os
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from codejudge.api.security import hash_password
from codejudge.core.config import get_settings
from codejudge.core.models import Problem, TestCase, User
from scripts.problem_catalog import CATALOG
from scripts.reference_solutions import extra_tests

settings = get_settings()
engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True)

CORE_PROBLEMS: tuple[dict[str, object], ...] = (
    {
        "title": "A+B",
        "difficulty": "easy",
        "topic": "Math",
        "statement": "Read two integers and print their sum.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (
            ("1 2\n", "3\n", False),
            ("10 20\n", "30\n", False),
            ("-5 7\n", "2\n", True),
            ("1000000000 1000000000\n", "2000000000\n", True),
            ("-1000000000 -1000000000\n", "-2000000000\n", True),
        ),
    },
    {
        "title": "Sum of Array",
        "difficulty": "easy",
        "topic": "Arrays",
        "statement": "Read n followed by n integers and print their sum.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (
            ("0\n\n", "0\n", False),
            ("1\n5\n", "5\n", False),
            ("3\n1 2 3\n", "6\n", True),
            ("5\n-1 0 2 -3 4\n", "2\n", True),
            ("4\n100 200 300 400\n", "1000\n", True),
        ),
    },
    {
        "title": "Reverse String",
        "difficulty": "easy",
        "topic": "Strings",
        "statement": "Reverse a string.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (
            ("abc\n", "cba\n", False),
            ("hello\n", "olleh\n", False),
            ("racecar\n", "racecar\n", True),
            ("a\n", "a\n", True),
            ("CodeJudge\n", "egduJedoC\n", True),
        ),
    },
    {
        "title": "Fibonacci Modulo",
        "difficulty": "easy",
        "topic": "Math",
        "statement": "Print the zero-indexed Fibonacci number F(n) modulo 1000000007.",
        "time_limit_ms": 2000,
        "memory_limit_mb": 128,
        "tests": (
            ("0\n", "0\n", False),
            ("1\n", "1\n", False),
            ("10\n", "55\n", True),
            ("100\n", "687995182\n", True),
            ("100000\n", "911435502\n", True),
        ),
    },
    {
        "title": "Prime Counting",
        "difficulty": "medium",
        "topic": "Math",
        "statement": "Count the prime numbers less than or equal to n.",
        "time_limit_ms": 2000,
        "memory_limit_mb": 128,
        "tests": (
            ("0\n", "0\n", False),
            ("10\n", "4\n", False),
            ("1\n", "0\n", True),
            ("2\n", "1\n", True),
            ("100\n", "25\n", True),
        ),
    },
    {
        "title": "Longest Increasing Subsequence",
        "difficulty": "medium",
        "topic": "Dynamic Programming",
        "statement": "Read n and n integers; print the length of a longest strictly increasing subsequence.",
        "time_limit_ms": 2000,
        "memory_limit_mb": 128,
        "tests": (
            ("0\n\n", "0\n", False),
            ("1\n5\n", "1\n", False),
            ("3\n1 2 3\n", "3\n", True),
            ("3\n3 2 1\n", "1\n", True),
            ("8\n10 9 2 5 3 7 101 18\n", "4\n", True),
        ),
    },
    {
        "title": "Palindrome Check",
        "difficulty": "easy",
        "topic": "Strings",
        "statement": "Read a string and print YES if it is a palindrome, otherwise print NO.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("racecar\n", "YES\n", False), ("hello\n", "NO\n", False), ("Madam\n", "NO\n", True)),
    },
    {
        "title": "Count Even Numbers",
        "difficulty": "easy",
        "topic": "Arrays",
        "statement": "Read n followed by n integers and print how many of them are even.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("5\n1 2 3 4 5\n", "2\n", False), ("3\n-2 0 7\n", "2\n", True)),
    },
    {
        "title": "Maximum Element",
        "difficulty": "easy",
        "topic": "Arrays",
        "statement": "Read n followed by n integers and print the maximum element.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("3\n1 5 2\n", "5\n", False), ("1\n-100\n", "-100\n", True)),
    },
    {
        "title": "Second Largest",
        "difficulty": "easy",
        "topic": "Arrays",
        "statement": "Read n followed by n integers and print the second largest distinct value.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("5\n1 3 3 2 4\n", "3\n", False), ("4\n7 7 7 7\n", "N/A\n", True)),
    },
    {
        "title": "Binary Search",
        "difficulty": "easy",
        "topic": "Binary Search",
        "statement": "Read n, n sorted integers, then a query; print the zero-based index or -1.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("5\n1 3 5 7 9\n7\n", "3\n", False), ("4\n2 4 6 8\n5\n", "-1\n", True)),
    },
    {
        "title": "Balanced Brackets",
        "difficulty": "easy",
        "topic": "Stacks",
        "statement": "Read a bracket-only string and print YES if it is balanced, otherwise NO.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("()[]{ }\n", "YES\n", False), ("([)]\n", "NO\n", True)),
    },
    {
        "title": "Two Sum",
        "difficulty": "easy",
        "topic": "Hashing",
        "statement": "Read n, n integers, and target; print 1 if two distinct elements sum to target.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("4\n2 7 11 15\n9\n", "1\n", False), ("3\n1 2 4\n8\n", "0\n", True)),
    },
    {
        "title": "Anagram Check",
        "difficulty": "easy",
        "topic": "Strings",
        "statement": "Read two strings and print YES if they contain the same characters with equal counts.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("listen\nsilent\n", "YES\n", False), ("hello\nworld\n", "NO\n", True)),
    },
    {
        "title": "Decimal to Binary",
        "difficulty": "easy",
        "topic": "Bit Manipulation",
        "statement": "Read a non-negative decimal integer and print its binary representation.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("10\n", "1010\n", False), ("0\n", "0\n", True)),
    },
    {
        "title": "Digit Sum",
        "difficulty": "easy",
        "topic": "Math",
        "statement": "Read a non-negative integer and print the sum of its decimal digits.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("12345\n", "15\n", False), ("999\n", "27\n", True)),
    },
    {
        "title": "Product of Two Integers",
        "difficulty": "easy",
        "topic": "Math",
        "statement": "Read two integers and print their product.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("3 4\n", "12\n", False), ("-7 6\n", "-42\n", True)),
    },
    {
        "title": "Even or Odd",
        "difficulty": "easy",
        "topic": "Math",
        "statement": "Read an integer and print EVEN if it is even, otherwise print ODD.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("8\n", "EVEN\n", False), ("-3\n", "ODD\n", True)),
    },
    {
        "title": "Factorial",
        "difficulty": "easy",
        "topic": "Math",
        "statement": "Read n (0 <= n <= 20) and print n factorial.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("5\n", "120\n", False), ("0\n", "1\n", True), ("20\n", "2432902008176640000\n", True)),
    },
    {
        "title": "Greatest Common Divisor",
        "difficulty": "easy",
        "topic": "Math",
        "statement": "Read two non-negative integers and print their greatest common divisor. Define gcd(0, 0) as 0.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("24 18\n", "6\n", False), ("0 7\n", "7\n", True), ("0 0\n", "0\n", True)),
    },
    {
        "title": "Least Common Multiple",
        "difficulty": "easy",
        "topic": "Math",
        "statement": "Read two non-negative integers and print their least common multiple. If either is zero, print 0.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("12 18\n", "36\n", False), ("0 9\n", "0\n", True)),
    },
    {
        "title": "Count Vowels",
        "difficulty": "easy",
        "topic": "Strings",
        "statement": "Read one line and print the number of English vowels (a, e, i, o, u), ignoring case.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("CodeJudge\n", "4\n", False), ("rhythm\n", "0\n", True)),
    },
    {
        "title": "Reverse Array",
        "difficulty": "easy",
        "topic": "Arrays",
        "statement": "Read n followed by n integers and print them in reverse order on one line, separated by spaces. Print an empty line when n is zero.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("4\n1 2 3 4\n", "4 3 2 1\n", False), ("0\n\n", "\n", True)),
    },
    {
        "title": "Left Rotate Array",
        "difficulty": "easy",
        "topic": "Arrays",
        "statement": "Read n, k, and n integers. Rotate the array left by k positions (k may exceed n); print the result space-separated. For n=0 print an empty line.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("5 2\n1 2 3 4 5\n", "3 4 5 1 2\n", False), ("3 4\n7 8 9\n", "8 9 7\n", True)),
    },
    {
        "title": "Unique Values in Sorted Array",
        "difficulty": "easy",
        "topic": "Arrays",
        "statement": "Read n and a non-decreasing array. Print its distinct values once each, in sorted order, separated by spaces. Print an empty line when n is zero.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("7\n1 1 2 2 2 4 5\n", "1 2 4 5\n", False), ("4\n3 3 3 3\n", "3\n", True)),
    },
    {
        "title": "Missing Number",
        "difficulty": "easy",
        "topic": "Arrays",
        "statement": "Read n followed by n distinct integers from the range 0..n with exactly one missing. Print the missing value.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("4\n3 0 1 4\n", "2\n", False), ("1\n0\n", "1\n", True)),
    },
    {
        "title": "Maximum Subarray Sum",
        "difficulty": "medium",
        "topic": "Dynamic Programming",
        "statement": "Read n (n >= 1) and n integers. Print the largest sum of any non-empty contiguous subarray.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("9\n-2 1 -3 4 -1 2 1 -5 4\n", "6\n", False), ("3\n-8 -2 -5\n", "-2\n", True)),
    },
    {
        "title": "Climbing Stairs",
        "difficulty": "easy",
        "topic": "Dynamic Programming",
        "statement": "Read n (0 <= n <= 90). Each move climbs 1 or 2 steps. Print the number of distinct ways to reach step n; there is one way for n=0.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("4\n", "5\n", False), ("0\n", "1\n", True), ("10\n", "89\n", True)),
    },
    {
        "title": "Valid Parentheses",
        "difficulty": "easy",
        "topic": "Stacks",
        "statement": "Read a string containing only (), [], and {}. Print YES if brackets are correctly matched and nested, otherwise NO. The empty string is valid.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("()[{}]\n", "YES\n", False), ("([)]\n", "NO\n", True), ("((\n", "NO\n", True)),
    },
    {
        "title": "Merge Sorted Arrays",
        "difficulty": "easy",
        "topic": "Two Pointers",
        "statement": "Read n, m, then two non-decreasing arrays of lengths n and m. Print their merged non-decreasing sequence, space-separated.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("3 4\n1 4 7\n2 3 5 8\n", "1 2 3 4 5 7 8\n", False), ("0 2\n\n-1 6\n", "-1 6\n", True)),
    },
    {
        "title": "First Non-Repeating Character",
        "difficulty": "easy",
        "topic": "Hashing",
        "statement": "Read a lowercase English-letter string. Print its first character that occurs exactly once, or -1 if none exists.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("swiss\n", "w\n", False), ("aabb\n", "-1\n", True)),
    },
    {
        "title": "Power of Two",
        "difficulty": "easy",
        "topic": "Bit Manipulation",
        "statement": "Read a signed integer n and print YES if n is a positive power of two, otherwise print NO.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("1024\n", "YES\n", False), ("0\n", "NO\n", True), ("-8\n", "NO\n", True)),
    },
    {
        "title": "Longest Common Prefix",
        "difficulty": "easy",
        "topic": "Strings",
        "statement": "Read n followed by n lowercase words. Print their longest common prefix, or - if the prefix is empty. If n=0, print -.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("3\nflower\nflow\nflight\n", "fl\n", False), ("2\ndog\nrace\n", "-\n", True)),
    },
    {
        "title": "Matrix Transpose",
        "difficulty": "easy",
        "topic": "Matrix",
        "statement": "Read r, c, then an r-by-c integer matrix. Print its transpose as c rows, with values space-separated.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("2 3\n1 2 3\n4 5 6\n", "1 4\n2 5\n3 6\n", False), ("1 1\n-5\n", "-5\n", True)),
    },
    {
        "title": "Matrix Diagonal Sum",
        "difficulty": "easy",
        "topic": "Matrix",
        "statement": "Read n and an n-by-n integer matrix. Print the sum of both diagonals, counting the center cell only once.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("3\n1 2 3\n4 5 6\n7 8 9\n", "25\n", False), ("1\n-4\n", "-4\n", True)),
    },
    {
        "title": "Minimum Coin Change",
        "difficulty": "medium",
        "topic": "Dynamic Programming",
        "statement": "Read n coin denominations, then amount. Coins may be reused. Print the minimum number of coins needed, or -1 if the amount cannot be made. Amount zero needs zero coins.",
        "time_limit_ms": 2000,
        "memory_limit_mb": 128,
        "tests": (("3\n1 2 5\n11\n", "3\n", False), ("2\n2 4\n7\n", "-1\n", True), ("1\n3\n0\n", "0\n", True)),
    },
    {
        "title": "Range Sum Queries",
        "difficulty": "medium",
        "topic": "Arrays",
        "statement": "Read n, an integer array, q, then q queries l r. For each query print the inclusive sum from zero-based index l to r on its own line.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("5\n2 4 6 8 10\n3\n0 2\n1 3\n4 4\n", "12\n18\n10\n", False), ("1\n-3\n1\n0 0\n", "-3\n", True)),
    },
    {
        "title": "Number of Islands",
        "difficulty": "medium",
        "topic": "Graphs",
        "statement": "Read n, m and an n-by-m grid of 0s and 1s. Count groups of 1s connected horizontally or vertically (not diagonally).",
        "time_limit_ms": 2000,
        "memory_limit_mb": 128,
        "tests": (("4 5\n1 1 0 0 0\n1 1 0 0 1\n0 0 1 0 1\n0 0 0 1 1\n", "3\n", False), ("2 2\n0 0\n0 0\n", "0\n", True)),
    },
    {
        "title": "Merge Intervals",
        "difficulty": "medium",
        "topic": "Greedy",
        "statement": "Read n closed integer intervals. Merge all overlapping intervals, sort by start, then print the number of merged intervals followed by one start end pair per line.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("4\n1 3\n2 6\n8 10\n15 18\n", "3\n1 6\n8 10\n15 18\n", False), ("2\n1 4\n4 5\n", "1\n1 5\n", True)),
    },
    {
        "title": "Best Time to Buy and Sell",
        "difficulty": "easy",
        "topic": "Greedy",
        "statement": "Read n daily prices. Make at most one buy followed by one sell. Print the maximum profit; print 0 if no positive profit is possible.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("6\n7 1 5 3 6 4\n", "5\n", False), ("5\n9 7 4 3 1\n", "0\n", True)),
    },
    {
        "title": "Word Count",
        "difficulty": "easy",
        "topic": "Strings",
        "statement": "Read one line and print the number of whitespace-separated words. An empty or whitespace-only line contains zero words.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("  code judge   practice \n", "3\n", False), ("\n", "0\n", True)),
    },
    {
        "title": "Rotate Matrix Clockwise",
        "difficulty": "medium",
        "topic": "Matrix",
        "statement": "Read n and an n-by-n integer matrix. Print the matrix rotated 90 degrees clockwise.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("3\n1 2 3\n4 5 6\n7 8 9\n", "7 4 1\n8 5 2\n9 6 3\n", False), ("1\n42\n", "42\n", True)),
    },
    {
        "title": "Second Smallest Distinct Value",
        "difficulty": "easy",
        "topic": "Arrays",
        "statement": "Read n and n integers. Print the second smallest distinct value, or N/A if fewer than two distinct values exist.",
        "time_limit_ms": 1000,
        "memory_limit_mb": 128,
        "tests": (("6\n4 1 1 3 2 2\n", "2\n", False), ("3\n5 5 5\n", "N/A\n", True)),
    },
)

PROBLEMS: tuple[dict[str, object], ...] = (
    *CORE_PROBLEMS,
    *(
        {
            "title": problem.title,
            "difficulty": problem.difficulty,
            "topic": problem.topic,
            "statement": problem.statement,
            "time_limit_ms": problem.time_limit_ms,
            "memory_limit_mb": problem.memory_limit_mb,
            "tests": problem.tests(),
        }
        for problem in CATALOG
    ),
)


def seed() -> None:
    admin_password = os.getenv("ADMIN_PASSWORD", "change-me-before-deploy")
    if settings.APP_ENV == "prod" and admin_password.startswith("change-me"):
        raise SystemExit("Set a private ADMIN_PASSWORD before seeding a production database.")
    admin_email = os.getenv("ADMIN_EMAIL", "admin@example.com").lower()
    with Session(engine) as db:
        user = db.query(User).filter(User.email == admin_email).first()
        if user is None:
            db.add(
                User(
                    email=admin_email,
                    password_hash=hash_password(admin_password),
                    role="admin",
                )
            )
        for problem_data in PROBLEMS:
            title = str(problem_data["title"])
            problem = db.query(Problem).filter(Problem.title == title).first()
            if problem is None:
                problem = Problem(
                    title=title,
                    statement=str(problem_data["statement"]),
                    time_limit_ms=int(problem_data["time_limit_ms"]),
                    memory_limit_mb=int(problem_data["memory_limit_mb"]),
                )
                db.add(problem)
            problem.difficulty = str(problem_data["difficulty"])
            problem.topic = str(problem_data["topic"])
            db.flush()
            tests = problem_data["tests"]
            assert isinstance(tests, tuple)
            for ordinal, (input_text, expected_output, is_hidden) in enumerate(
                (*tests, *extra_tests(title)), start=1
            ):
                test_case = (
                    db.query(TestCase)
                    .filter(TestCase.problem_id == problem.id, TestCase.ordinal == ordinal)
                    .first()
                )
                if test_case is None:
                    db.add(
                        TestCase(
                            problem_id=problem.id,
                            ordinal=ordinal,
                            input=input_text,
                            expected_output=expected_output,
                            is_hidden=is_hidden,
                        )
                    )
        db.commit()


if __name__ == "__main__":
    seed()
