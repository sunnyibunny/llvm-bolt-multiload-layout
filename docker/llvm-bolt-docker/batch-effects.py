"""Summarize complete calls in consecutive balanced blocks."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import random
from statistics import median

parser = argparse.ArgumentParser()
parser.add_argument("directory", type=Path)
parser.add_argument("--block", type=int, default=2)
args = parser.parse_args()
if args.block < 2 or args.block % 2:
    parser.error("block size must be positive and even")
groups = defaultdict(list)
for seed, mode, i, row in map(json.loads,(args.directory/"raw.jsonl").read_text().splitlines()):
    group=groups[seed,mode]
    if i!=len(group):
        raise ValueError("nonconsecutive pair numbering")
    group.append(row)
out={}
for (seed,mode), group in groups.items():
    if len(group)%args.block:
        raise ValueError("partial block")
    blocks=[group[i:i+args.block] for i in range(0,len(group),args.block)]
    effects={}
    for variant in sorted(set(group[0])-{"baseline"}):
        values=[]
        for metric in (0,1,3,4):
            ratios=[100*(sum(r[variant][metric] for r in b)/sum(r["baseline"][metric] for r in b)-1) for b in blocks]
            rng=random.Random(711)
            boot=sorted(median(rng.choices(ratios,k=len(ratios))) for _ in range(4000))
            values.append([round(v,4) for v in (median(ratios),boot[100],boot[3900])])
        effects[variant]=values
    out[f"{seed}/{mode}"]={"blocks":len(blocks),"effects":effects}
print(json.dumps(out,indent=2))
