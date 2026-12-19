#!/usr/bin/env python3
"""Measure the fixed mixed-profile ablation on the three r21 range inputs."""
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
args = parser.parse_args()
root = Path(__file__).resolve().parent
args.output.mkdir()
rng = random.Random(2316)
env = dict(os.environ, LD_LIBRARY_PATH=str(root / "lib"))
pairs = 64

with tempfile.TemporaryDirectory() as temp:
    work = Path(temp)
    db = work / "test.db"
    stat = work / "perf.csv"
    common = [root / "llvm-bolt", root / "workload", "--data=" + str(root / "profile.fdata"),
              "--reorder-functions=cdsort", "--reorder-blocks=ext-tsp"]
    binaries = {"baseline": root / "baseline", "mixed_no_padding": work / "no-padding",
                "joint": work / "optimized"}
    for label, extra in (
        ("mixed_no_padding", []),
        ("joint", ["--robust-layout-candidates=" + str(root / "manifest.json")]),
    ):
        log = subprocess.run([*common, *extra, "-o", binaries[label]], env=env, check=True,
                             capture_output=True, text=True)
        if label == "joint" and "applied layout padding plan" not in log.stdout + log.stderr:
            raise RuntimeError("BOLT did not apply the frozen plan")
    summary = {}
    with (args.output / "raw.jsonl").open("w") as raw:
        for line in (root / "validated-inputs.txt").read_text().splitlines():
            seed, hot, width, shape, _ = line.split()
            settings = dict(env, BOLT_INPUT_SEED=seed, BOLT_HOT_ROWS=hot,
                            BOLT_RANGE_WIDTH=width, BOLT_QUERY_SHAPE=shape)
            samples = {label: [] for label in binaries}
            expected = None
            for pair in range(pairs):
                order = list(binaries)
                rng.shuffle(order)
                for label in order:
                    shutil.copyfile(root / (seed + ".db"), db)
                    command = [args.perf, "stat", "--no-big-num", "-x,", "-o", stat, "-e", "cycles:u",
                               "--", "taskset", "-c", args.cpu, binaries[label], "range", db, "6000"]
                    output = subprocess.check_output(command, env=settings, text=True)
                    if expected is None:
                        expected = output
                    if output != expected:
                        raise RuntimeError("SQLite output mismatch")
                    counts = [int(row[0]) for row in csv.reader(stat.read_text().splitlines())
                              if len(row) > 2 and row[2] == "cycles:u"]
                    if len(counts) != 1 or counts[0] <= 0:
                        raise RuntimeError("Expected one positive hardware cycle count")
                    cycles = counts[0]
                    samples[label].append(cycles)
                    raw.write(json.dumps(dict(seed=seed, pair=pair, variant=label, cycles=cycles)) + "\n")
                raw.flush()
            summary[seed] = {}
            for numerator, denominator in (("joint", "baseline"), ("mixed_no_padding", "baseline"),
                                           ("joint", "mixed_no_padding")):
                change = [100 * (x / y - 1) for x, y in zip(samples[numerator], samples[denominator])]
                bootstrap = random.Random(711)
                intervals = sorted(statistics.median(bootstrap.choices(change, k=pairs))
                                   for _ in range(4000))
                summary[seed][numerator + "_vs_" + denominator] = [
                    statistics.median(change), intervals[100], intervals[3899]]
            (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
            print(seed, summary[seed], flush=True)
