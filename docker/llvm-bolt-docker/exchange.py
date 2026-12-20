"""Enumerate cross-position candidates and apply each plan inside CDSort."""
import argparse
import collections
from pathlib import Path
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument("parent", help="noswap or an earlier candidate basename")
parser.add_argument("prefix")
args = parser.parse_args()
order = Path(args.parent + ".order").read_text().splitlines()
prior = []
if args.parent != "noswap":
    prior = Path(args.parent + ".swaps").read_text().strip().split(",")

heat = collections.Counter()
with open("training/range-multi.fdata") as profile:
    for line in profile:
        fields = line.split()
        if len(fields) != 8 or fields[1] == fields[4]:
            continue
        for name in (fields[1], fields[4]):
            if name in order[:48]:
                heat[name] += int(fields[-1])

seen = set()
for name, _ in heat.most_common(7):
    i = order.index(name)
    for distance in (1, 4, 12, 24):
        j = i + distance if i + distance < min(48, len(order)) else i - distance
        pair = tuple(sorted((i, j)))
        if j < 0 or pair in seen:
            continue
        seen.add(pair)
        candidate = args.prefix + "%02d_%02d" % pair
        plan = ",".join(prior + [order[i] + "=" + order[j]])
        output = Path(candidate + ".order")
        subprocess.run([
            "./llvm-bolt", "workload", "--data=hotupdate22.fdata",
            "--reorder-functions=cdsort", "--reorder-blocks=ext-tsp",
            "--pad-funcs-before=^getPageNormal/1$:16",
            "--cross-position-swaps=" + plan,
            "--generate-function-order=" + str(output), "-o", candidate,
        ], check=True, stdout=subprocess.DEVNULL)
        expected = order.copy()
        expected[i], expected[j] = expected[j], expected[i]
        if output.read_text().splitlines() != expected:
            raise RuntimeError("BOLT order mismatch for " + candidate)
        Path(candidate + ".swaps").write_text(plan + "\n")
