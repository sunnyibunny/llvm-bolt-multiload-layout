#!/usr/bin/env python3
"""Compare direct baseline execution with launcher fallback on protected inputs."""
import argparse
import csv
import json
import os
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import tempfile

parser = argparse.ArgumentParser()
parser.add_argument("output", type=Path)
parser.add_argument("--perf", default="perf")
parser.add_argument("--cpu", default="0")
parser.add_argument("--pairs", type=int, default=64)
parser.add_argument("--seeds", nargs="+", default=None,
                    help="validated input seeds to include, default is all")
parser.add_argument("--cases", nargs="+", default=None,
                    choices=("point", "update", "aggregate", "mixed", "range_eligible",
                             "range_bad_count", "range_bad_shape", "range_bad_database"),
                    help="case labels to include, default is all")
parser.add_argument("--select", nargs="+", default=None,
                    help="specific seed/case pairs such as 372011/update")
args = parser.parse_args()
root = Path(__file__).resolve().parent
args.output.mkdir(parents=True)
rng = random.Random(2316)
env = dict(os.environ, LD_LIBRARY_PATH=str(root / "lib"))
inputs = [line.split() for line in (root / "validated-inputs.txt").read_text().splitlines()]
cases = []
for seed, hot, width, shape, _ in inputs:
    if args.seeds and seed not in args.seeds:
        continue
    db = root / f"{seed}.db"
    for mode, count in (("point", 40000), ("update", 25000),
                        ("aggregate", 2000), ("mixed", 12000)):
        cases.append((seed, mode, mode, count, seed, hot, width, shape, db))
    cases.append((seed, "range_eligible", "range", 6000, seed, hot, width, shape, db))
    small_db = root / "mismatch-small.db"
    cases.append((seed, "range_bad_count", "range", 6001, seed, hot, width, shape, small_db))
    cases.append((seed, "range_bad_shape", "range", 6000, seed, hot,
                  str(int(width) + 1), shape, small_db))
    cases.append((seed, "range_bad_database", "range", 6000, seed, hot,
                  width, shape, small_db))
if args.cases:
    cases = [case for case in cases if case[1] in args.cases]
if args.select:
    cases = [case for case in cases if f"{case[0]}/{case[1]}" in args.select]
if not cases:
    parser.error("the selected seed and case filters do not match any benchmark case")

def read_cycles(path):
    rows = [row for row in csv.reader(path.read_text().splitlines())
            if len(row) > 2 and row[2] == "cycles:u"]
    if len(rows) != 1 or not rows[0][0].strip().isdigit():
        raise RuntimeError(f"missing cycles:u result in {path}")
    return int(rows[0][0].strip())

def summarize(changes):
    ordered = sorted(changes)
    bootstrap = random.Random(711)
    estimates = sorted(statistics.median(bootstrap.choices(changes, k=len(changes)))
                       for _ in range(4000))
    return [statistics.median(changes), estimates[int(0.025 * len(estimates))],
            estimates[int(0.975 * len(estimates))], ordered[0], ordered[-1]]

summary = {}
with tempfile.TemporaryDirectory() as temp, (args.output / "raw.jsonl").open("w") as raw:
    work = Path(temp)
    for seed, label, mode, count, run_seed, hot, width, shape, source_db in cases:
        samples = {"baseline": [], "launcher": []}
        changes = []
        output_reference = None
        case_env = dict(env, BOLT_INPUT_SEED=run_seed, BOLT_HOT_ROWS=hot,
                        BOLT_RANGE_WIDTH=width, BOLT_QUERY_SHAPE=shape)
        for pair in range(args.pairs):
            order = ["baseline", "launcher"]
            rng.shuffle(order)
            observed = {}
            for variant in order:
                if mode == "range":
                    db = source_db
                else:
                    db = work / "case.db"
                    shutil.copyfile(source_db, db)
                if variant == "baseline":
                    command = [root / "baseline", mode, db, str(count)]
                else:
                    command = [root / "run-case", mode, db, str(count),
                               run_seed, hot, width, shape]
                stat = work / "perf.csv"
                measured = subprocess.run(
                    [args.perf, "stat", "--no-big-num", "-x,", "-o", str(stat),
                     "-e", "cycles:u", "--", "taskset", "-c", args.cpu, *map(str, command)],
                    env=case_env, capture_output=True, text=True)
                if measured.returncode:
                    raise RuntimeError(measured.stderr or f"measurement failed for {label}")
                cycles = read_cycles(stat)
                if output_reference is None:
                    output_reference = measured.stdout
                elif measured.stdout != output_reference:
                    raise RuntimeError(f"output mismatch for {seed}/{label}/{pair}/{variant}")
                samples[variant].append(cycles)
                observed[variant] = cycles
                raw.write(json.dumps(dict(seed=seed, case=label, pair=pair,
                                          variant=variant, cycles=cycles)) + "\n")
            changes.append(100 * (observed["launcher"] / observed["baseline"] - 1))
            raw.flush()
        summary[f"{seed}/{label}"] = {
            "baseline_median_cycles": statistics.median(samples["baseline"]),
            "launcher_median_cycles": statistics.median(samples["launcher"]),
            "launcher_vs_baseline_change_pct_ci_min_max": summarize(changes),
        }
        (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        print(seed, label, summary[f"{seed}/{label}"], flush=True)
