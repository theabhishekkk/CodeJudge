"""Turn the raw experiment data in ``paper/data`` into the paper's numbers, tables, and plots.

Everything numeric in the paper comes from ``paper/generated``, which this script writes, so
the text cannot drift from the data. Standard library only.
"""

from __future__ import annotations

import gzip
import json
import math
import random
import statistics
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
GENERATED = HERE / "generated"
# Two-sided 95% quantiles of Student's t by degrees of freedom.
T_95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262}
DATASET_LABELS = {"humaneval": "HumanEval", "mbpp": "MBPP"}
VARIANT_LABELS = {"reference": "Reference solution", "returns-none": "Returns \\texttt{None}", "early-exit": "Exits early"}
VERDICTS = ("AC", "WA", "RE", "TLE", "MLE")
macros: dict[str, str] = {}


def load(experiment: str) -> list[dict[str, Any]]:
    files = sorted(DATA.glob(f"{experiment}*.json.gz"))
    if not files:
        raise SystemExit(f"No data for {experiment} in {DATA}")
    return [json.loads(gzip.decompress(path.read_bytes())) for path in files]


def seconds(row: dict[str, Any], start: str, end: str) -> float:
    return (datetime.fromisoformat(row[end]) - datetime.fromisoformat(row[start])).total_seconds()


def makespan(rows: list[dict[str, Any]]) -> float:
    start = min(datetime.fromisoformat(row["started_at"]) for row in rows)
    return (max(datetime.fromisoformat(row["finished_at"]) for row in rows) - start).total_seconds()


def interval(values: list[float]) -> tuple[float, float]:
    """Mean and half-width of its 95% t interval."""
    if len(values) < 2:
        return statistics.fmean(values), 0.0
    return statistics.fmean(values), T_95[len(values) - 1] * statistics.stdev(values) / math.sqrt(len(values))


def write(name: str, lines: list[str]) -> None:
    (GENERATED / name).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def correctness() -> None:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    results = load("correctness")
    for result in results:
        for run in result["runs"]:
            grouped[run["dataset"], run["variant"]].extend(run["rows"])
    lines = []
    bad_total = bad_accepted = 0
    for (dataset, variant), rows in grouped.items():
        counts = Counter(row["verdict"] or row["status"] for row in rows)
        cells = " & ".join(str(counts.get(verdict, 0)) for verdict in VERDICTS)
        lines.append(f"{DATASET_LABELS[dataset]} & {VARIANT_LABELS[variant]} & {len(rows)} & {cells} \\\\")
        if variant == "reference":
            key = {"humaneval": "He", "mbpp": "Mbpp"}[dataset]
            macros[f"{key}RefTotal"], macros[f"{key}RefAccepted"] = str(len(rows)), str(counts.get("AC", 0))
        else:
            bad_total += len(rows)
            bad_accepted += counts.get("AC", 0)
        odd = [row for row in rows if (row["verdict"] == "AC") != (variant == "reference")]
        print(dataset, variant, dict(counts), "unexpected:", [(r["sample_id"], r["verdict"], r["cpu_ms"]) for r in odd])
    slowest = [row["cpu_ms"] for row in grouped["mbpp", "reference"] if row["sample_id"] == "MBPP/123"]
    macros["SlowRefMin"], macros["SlowRefMax"] = str(min(slowest)), str(max(slowest))
    print("MBPP/123 cpu", slowest)
    macros["BadTotal"] = f"{bad_total:,}".replace(",", "{,}")
    macros["BadAccepted"] = str(bad_accepted)
    macros["CorrectnessRepeats"] = str(len(results))
    write("correctness.tex", lines)


def scaling() -> None:
    results = load("scaling")
    throughput: dict[int, list[float]] = defaultdict(list)
    speedup: dict[int, list[float]] = defaultdict(list)
    service: dict[int, list[float]] = defaultdict(list)
    program: dict[int, list[float]] = defaultdict(list)
    wrong = total = 0
    for result in results:
        spans = {run["workers"]: makespan(run["rows"]) for run in result["runs"]}
        for run in result["runs"]:
            count, rows = run["workers"], run["rows"]
            throughput[count].append(len(rows) / spans[count] * 60)
            speedup[count].append(spans[1] / spans[count])
            service[count].append(statistics.median(seconds(row, "started_at", "finished_at") * 1000 for row in rows))
            program[count].append(statistics.median(row["wall_ms"] for row in rows))
            wrong += sum(row["verdict"] != "AC" for row in rows)
            total += len(rows)
    table, plot = [], ["workers speedup error"]
    for count in sorted(throughput):
        rate, rate_error = interval(throughput[count])
        gain, gain_error = interval(speedup[count])
        table.append(
            f"{count} & ${rate:.0f} \\pm {rate_error:.0f}$ & ${gain:.2f} \\pm {gain_error:.2f}$ & {gain / count * 100:.0f}\\% & "
            f"{statistics.fmean(service[count]):.0f} & {statistics.fmean(program[count]):.0f} \\\\"
        )
        plot.append(f"{count} {gain:.4f} {gain_error:.4f}")
        word = {1: "One", 2: "Two", 4: "Four", 8: "Eight"}[count]
        macros[f"Throughput{word}"] = f"{rate:.0f}"
        macros[f"Speedup{word}"] = f"{gain:.2f}"
        macros[f"Service{word}"] = f"{statistics.fmean(service[count]):.0f}"
        macros[f"Program{word}"] = f"{statistics.fmean(program[count]):.0f}"
        macros[f"Efficiency{word}"] = f"{gain / count * 100:.0f}"
    ordered = sorted(speedup[2])
    macros["SpeedupTwoLow"], macros["SpeedupTwoFourth"], macros["SpeedupTwoMax"] = (f"{ordered[i]:.1f}" for i in (0, -2, -1))
    macros["OverheadShare"] = f"{(1 - statistics.fmean(program[1]) / statistics.fmean(service[1])) * 100:.0f}"
    macros["ScalingRepeats"] = str(len(results))
    macros["ScalingTotal"] = f"{total:,}".replace(",", "{,}")
    macros["ScalingWrong"] = str(wrong)
    write("scaling.tex", table)
    write("scaling.dat", plot)
    print("scaling", *table, sep="\n  ")
    print("  environments:", Counter((r["environment"]["cpu"], r["environment"]["cpu_count"]) for r in results))


def verdict_stability() -> None:
    results = load("load")
    limit = results[0]["limit_ms"]
    grouped: dict[tuple[int, bool], list[list[dict[str, Any]]]] = defaultdict(list)
    for result in results:
        for run in result["runs"]:
            grouped[run["workers"], run["confirm"]].append(run["rows"])

    def mean(repeats: list[list[dict[str, Any]]], value: Any) -> float:
        return statistics.fmean(value(rows) for rows in repeats)

    def false_timeouts(rows: list[dict[str, Any]]) -> float:
        return sum(row["verdict"] != "AC" for row in rows) / len(rows) * 100

    table, plot = [], ["workers wall cpu confirmed"]
    for count in sorted({workers for workers, _confirm in grouped}):
        plain, confirmed = grouped[count, False], grouped[count, True]
        # What a wall-clock limit would have decided about the very same runs.
        wall_fail = mean(plain, lambda rows: sum(row["wall_ms"] > limit for row in rows) / len(rows) * 100)
        cpu_fail, confirmed_fail = mean(plain, false_timeouts), mean(confirmed, false_timeouts)
        # The rest of the timeouts come from the wall-clock cap that stops sleeping programs.
        over_cpu = mean(plain, lambda rows: sum(row["cpu_ms"] > limit for row in rows) / len(rows) * 100)
        cpu = mean(plain, lambda rows: statistics.median(row["cpu_ms"] for row in rows))
        wall = mean(plain, lambda rows: statistics.median(row["wall_ms"] for row in rows))
        slowdown = mean(confirmed, makespan) / mean(plain, makespan)
        table.append(
            f"{count} & {cpu:.0f} & {wall:.0f} & {wall_fail:.1f} & {cpu_fail:.1f} & {confirmed_fail:.1f} & {slowdown:.2f} \\\\"
        )
        plot.append(f"{count} {wall_fail:.4f} {cpu_fail:.4f} {confirmed_fail:.4f}")
        word = {1: "One", 2: "Two", 4: "Four", 8: "Eight", 16: "Sixteen"}[count]
        for name, value in (("WallFail", wall_fail), ("CpuFail", cpu_fail), ("ConfirmFail", confirmed_fail), ("OverCpu", over_cpu)):
            macros[f"{name}{word}"] = f"{value:.1f}"
        macros[f"LoadCpu{word}"] = f"{cpu:.0f}"
        macros[f"Slowdown{word}"] = f"{slowdown:.2f}"
        per_machine = [round(false_timeouts(rows)) for rows in plain]
        macros[f"CpuFailMin{word}"], macros[f"CpuFailMax{word}"] = str(min(per_machine)), str(max(per_machine))
        print(f"load {count}: over CPU limit {over_cpu:.1f}%, false timeouts per machine {per_machine}")
    macros["LoadPerCell"] = str(sum(len(rows) for rows in grouped[1, True]))
    every = [row for (_count, confirm), repeats in grouped.items() if confirm for rows in repeats for row in rows]
    macros["ConfirmedTotal"] = f"{len(every):,}".replace(",", "{,}")
    macros["ConfirmedWrong"] = str(sum(row["verdict"] != "AC" for row in every))
    write("load.tex", table)
    write("load.dat", plot)
    print("load", *table, sep="\n  ")


def coordination() -> None:
    results = load("coordination")
    grouped: dict[tuple[int, int], list[float]] = defaultdict(list)
    waits: dict[tuple[int, int], list[float]] = defaultdict(list)
    refused: Counter[tuple[int, int]] = Counter()
    retried: Counter[tuple[int, int]] = Counter()
    failed: Counter[tuple[int, int]] = Counter()
    total = 0
    for result in results:
        for run in result["runs"]:
            key = run["slots"], -run["max_connections"]
            grouped[key].append(len(run["rows"]) / makespan(run["rows"]) * 60)
            waits[key].append(statistics.median(seconds(row, "started_at", "finished_at") * 1000 for row in run["rows"]))
            refused[key] += run["refused"]
            retried[key] += sum((row["attempts"] or 0) > 1 for row in run["rows"])
            failed[key] += sum(row["verdict"] != "AC" for row in run["rows"])
            total += len(run["rows"])
    milliseconds = results[0]["sandbox_ms"]
    table = []
    for key, rates in sorted(grouped.items()):
        slots, connections = key[0], -key[1]
        rate, error = interval(rates)
        ideal = slots * 60_000 / milliseconds
        table.append(
            f"{slots} & {connections} & {ideal:.0f} & ${rate:.0f} \\pm {error:.0f}$ & {rate / ideal * 100:.0f}\\% & {refused[key]} & {failed[key]} \\\\"
        )
        print("coordination", key, "median ms", round(statistics.fmean(waits[key])), "retried", retried[key])
        word = {8: "Eight", 16: "Sixteen", 32: "ThirtyTwo", 64: "SixtyFour", 128: "Most"}[slots] + ("" if connections == 300 else "Limited")
        macros[f"CoordRate{word}"] = f"{rate:.0f}"
        macros[f"CoordEfficiency{word}"] = f"{rate / ideal * 100:.0f}"
        macros[f"CoordRefused{word}"], macros[f"CoordRetried{word}"] = str(refused[key]), str(retried[key])
    macros["CoordFailed"], macros["CoordTotal"] = str(sum(failed.values())), f"{total:,}".replace(",", "{,}")
    macros["CoordFactor"] = f"{int(macros['CoordRateMost']) / int(macros['ThroughputFour']):.0f}"
    write("coordination.tex", table)
    print("coordination", *table, f"failed {sum(failed.values())}/{total}", sep="\n  ")


def fault() -> None:
    table = []
    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for result in load("fault"):
        for run in result["runs"]:
            grouped[run["max_attempts"]].append(run)
    for attempts, runs in sorted(grouped.items()):
        lost = [sum(row["status"] != "COMPLETED" for row in run["rows"]) for run in runs]
        retried = [sum((row["attempts"] or 0) > 1 for row in run["rows"]) for run in runs]
        wrong = sum(row["verdict"] not in ("AC", None) for run in runs for row in run["rows"])
        recovery = [
            (datetime.fromisoformat(row["finished_at"]) - datetime.fromisoformat(run["killed_at"])).total_seconds()
            for run in runs for row in run["rows"]
            if (row["attempts"] or 0) > 1 or row["status"] != "COMPLETED"
        ]
        label = "Without retry" if attempts == 1 else "With retry"
        total = sum(len(run["rows"]) for run in runs)
        table.append(
            f"{label} & {len(runs)} & {total} & {sum(retried)} & {sum(lost)} & {wrong} & "
            f"{f'{min(recovery):.0f}--{max(recovery):.0f}' if recovery else '--'} \\\\"
        )
        key = "NoRetry" if attempts == 1 else "Retry"
        macros[f"{key}Lost"] = str(sum(lost))
        macros[f"{key}Retried"] = str(sum(retried))
        macros[f"{key}Kills"] = str(len(runs))
        macros[f"{key}Total"] = str(total)
        if recovery:
            macros[f"{key}RecoveryMin"], macros[f"{key}RecoveryMax"] = f"{min(recovery):.0f}", f"{max(recovery):.0f}"
    write("fault.tex", table)
    print("fault", *table, sep="\n  ")


def models() -> None:
    [result] = load("models")
    table = []
    for run in sorted(result["runs"], key=lambda item: -item["metrics"]["pass_at_1"]):
        metrics = run["metrics"]
        total = metrics["total"]

        def cell(k: int) -> str:
            low, high = metrics[f"pass_at_{k}_low"], metrics[f"pass_at_{k}_high"]
            return f"{metrics[f'pass_at_{k}'] * 100:.1f} [{low * 100:.1f}, {high * 100:.1f}]"

        shares = " & ".join(f"{metrics[f'{verdict}_count'] / total * 100:.1f}" for verdict in ("wa", "re", "tle", "mle"))
        table.append(f"{run['model']} & {total} & {cell(1)} & {cell(5)} & {shares} \\\\")
        print(run["model"], total, "truncated", run["truncated"], {k: v for k, v in metrics.items() if "count" in k})
        key = "".join(part.capitalize() for part in run["model"].split(":")[0].split(".")[0].split("-")) + {"0.5b": "Small", "1.5b": "Large"}.get(run["model"].split(":")[1], "")
        key = "".join(character for character in key if character.isalpha())
        macros[f"{key}PassOne"], macros[f"{key}PassFive"] = f"{metrics['pass_at_1'] * 100:.1f}", f"{metrics['pass_at_5'] * 100:.1f}"
        macros[f"{key}Truncated"] = str(run["truncated"])
    # Paired by problem: both models saw the same tasks, so overlapping intervals say little.
    solved: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    for run in result["runs"]:
        for row in run["rows"]:
            solved[run["model"]][row["sample_id"].rsplit("#", 1)[0]].append(row["verdict"] == "AC")
    first, second = solved["qwen2.5-coder:1.5b"], solved["deepseek-coder:1.3b"]
    differences = [statistics.fmean(first[task]) - statistics.fmean(second[task]) for task in sorted(first)]
    generator = random.Random(0)
    means = sorted(statistics.fmean(generator.choices(differences, k=len(differences))) for _ in range(10_000))
    macros["PairedTasks"] = str(len(differences))
    macros["PairedGain"] = f"{statistics.fmean(differences) * 100:.1f}"
    macros["PairedLow"], macros["PairedHigh"] = f"{means[249] * 100:.1f}", f"{means[9749] * 100:.1f}"
    print("paired difference", macros["PairedGain"], macros["PairedLow"], macros["PairedHigh"])
    macros["ModelErrors"] = str(sum(run["metrics"]["error_count"] for run in result["runs"]))
    macros["ModelSamples"] = f"{sum(run['samples'] for run in result['runs']):,}".replace(",", "{,}")
    write("models.tex", table)
    print("models", *table, sep="\n  ")


def before_fixes() -> None:
    """Two defects that the first experiments revealed, from the data recorded at that time."""
    early = [
        row["cpu_ms"]
        for result in load("before-fixes/load") for run in result["runs"] if not run["confirm"]
        for row in run["rows"] if row["verdict"] == "TLE" and row["wall_ms"] < result["limit_ms"] * 3 + 900
    ]
    macros["EarlyTotal"], macros["EarlyBelow"] = str(len(early)), str(sum(cpu <= 1000 for cpu in early))
    macros["EarlyMargin"] = f"{(1 - min(early) / 1000) * 100:.0f}"
    rows = [
        row for result in load("before-fixes/coordination") for run in result["runs"] if run["slots"] == 128 for row in run["rows"]
    ]
    macros["OldCoordLost"] = str(sum(row["status"] == "ERROR" for row in rows))
    macros["OldCoordTotal"] = f"{len(rows):,}".replace(",", "{,}")
    print("before fixes", {name: macros[name] for name in ("EarlyTotal", "EarlyBelow", "EarlyMargin", "OldCoordLost", "OldCoordTotal")})


def main() -> None:
    GENERATED.mkdir(exist_ok=True)
    correctness()
    scaling()
    verdict_stability()
    coordination()
    fault()
    models()
    before_fixes()
    write("macros.tex", ["% Written by build_results.py. Do not edit."] + [f"\\newcommand{{\\{name}}}{{{value}}}" for name, value in sorted(macros.items())])


if __name__ == "__main__":
    main()
