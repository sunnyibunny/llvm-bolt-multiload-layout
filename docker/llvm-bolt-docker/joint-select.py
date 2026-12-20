"""Select a single ELF from development measurements, or retain baseline."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median

p = argparse.ArgumentParser()
p.add_argument("directory", type=Path)
p.add_argument("--matched", action="store_true", help="pair each swap layout with its plain layout")
p.add_argument("--minimum-pairs", type=int, default=12)
args = p.parse_args()
guards = ("point", "update", "aggregate", "mixed")
groups = defaultdict(list)
for seed, mode, _, row in map(json.loads, (args.directory/"raw.jsonl").read_text().splitlines()):
    groups[seed, mode].append(row)
if not groups:
    raise ValueError("empty measurement set")
seeds = sorted({seed for seed, _ in groups})
candidates = sorted(set(next(iter(groups.values()))[0]) - {"baseline", "replay"})
if args.matched:
    candidates = [name for name in candidates if Path(name).name.startswith("swap")]
summary = json.loads((args.directory/"summary.json").read_text())
scores = {}
for candidate in candidates:
    reference = candidate.replace("/swap", "/plain") if args.matched else "replay"
    reasons = []
    range_effects = []
    for seed in seeds:
        for mode in ("range", *guards):
            rows = groups[seed, mode]
            if len(rows) < args.minimum_pairs:
                raise ValueError(f"insufficient samples for {seed}/{mode}")
            cycles, wall = summary[f"{seed}/{mode}"][candidate]
            if mode == "range":
                independent = median(100*(r[candidate][0]/r[reference][0]-1) for r in rows)
                range_effects.append(cycles[0])
                if cycles[0] > -5 or independent > -.5 or cycles[2] >= 0:
                    reasons.append(f"{seed}/{mode}")
            elif max(cycles[2], wall[2]) > .5 or (mode == "update" and cycles[0] > 0):
                reasons.append(f"{seed}/{mode}")
    scores[candidate] = {"rejected": reasons, "worst_range_pct": max(range_effects)}
accepted = [name for name in scores if not scores[name]["rejected"]]
selected = min(accepted, key=lambda name: scores[name]["worst_range_pct"]) if accepted else "baseline"
result = {"selected": selected, "scores": scores}
print(json.dumps(result, indent=2))
