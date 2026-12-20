"""Bounded offline tuning. Run in the Docker source directory on Linux."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import random
import re
import sqlite3
import subprocess
import sys
import shutil

parser = argparse.ArgumentParser()
parser.add_argument("out", type=Path)
parser.add_argument("--perf", default="perf")
parser.add_argument("--pairs", type=int, default=12)
parser.add_argument("--generate-only", action="store_true")
args = parser.parse_args()
out = args.out.resolve()
out.mkdir(parents=True)
paths = [Path("training")/(name+".fdata") for name in ("range-multi","point","update")]
profiles = []
edges = []
for path in paths:
    counts = Counter()
    calls = Counter()
    for line in path.read_text().splitlines():
        a,src,offset,b,dst,target,miss,n = line.split()
        counts[(a,src,offset,b,dst,target)] += int(n)
        if a == b == "1" and src != dst and not dst.endswith("@PLT"):
            calls[src,dst] += int(n)
    profiles.append(counts)
    total_calls = sum(calls.values())
    edges.append({e:c/total_calls for e,c in calls.items()})

def mix(weights, path):
    combined = Counter()
    for profile,weight in zip(profiles,weights):
        total = sum(profile.values())
        for edge,count in profile.items():
            combined[edge] += count*weight/total
    with path.open("w") as f:
        for edge,value in sorted(combined.items()):
            count = round(value*10000000)
            if count:
                print(*edge,0,count,file=f)

def build(name, profile, refine=False, padding=None):
    order = out/(name+".order")
    cmd = ["./llvm-bolt","workload","--data="+str(profile),"--reorder-functions=cdsort",
           "--reorder-blocks=ext-tsp","--generate-function-order="+str(order),"-o",out/name]
    if refine:
        cmd.append("--multi-workload-layout="+",".join(map(str,paths)))
    if padding:
        cmd.append("--pad-funcs-before="+",".join("^"+re.escape(f)+"$:"+str(n)
                                                 for f,n in padding))
    with (out/(name+".log")).open("w") as log:
        subprocess.run(cmd,stdout=log,stderr=log,check=True)
    return order.read_text().splitlines()

def candidates(order):
    # Rank target functions by incident cross-workload edge disagreement.
    scores = Counter()
    for edge,freq in edges[0].items():
        conflict = max(abs(freq-p.get(edge,0)) for p in edges[1:])
        for name in edge:
            if name in order and order.count(name)==1:
                scores[name] += freq*conflict
    return scores.most_common(2)

weights = [90,3,7]
mix(weights,out/"control.fdata")
if (out/"control.fdata").read_bytes() != Path("profile.fdata").read_bytes():
    raise ValueError("training files did not reproduce the frozen mixed profile")
build("control","profile.fdata")
order = build("refined","profile.fdata",True)
ranked = candidates(order)
(out/"hotspots.json").write_text(json.dumps(ranked,indent=2))
if args.generate_only:
    sys.exit(0)

# Develop on a separate database, never read the validation seeds here.
seed = 291011
db = out/f"{seed}.db"
rng = random.Random(seed)
with sqlite3.connect(db) as con:
    con.executescript("CREATE TABLE records(id INTEGER PRIMARY KEY, category INTEGER NOT NULL, payload TEXT NOT NULL);")
    con.executemany("INSERT INTO records VALUES(?,?,?)",
                    ((i,rng.randrange(1000),f"record-{i:08d}-{rng.getrandbits(64):016x}")
                     for i in range(1,100001)))
    con.executescript("CREATE INDEX records_category_id ON records(category,id); ANALYZE;")
inputs = out/"development.txt"
inputs.write_text(f"{seed} 35000 220 1 {hashlib.sha256(db.read_bytes()).hexdigest()}\n")

def evaluate(name):
    results = out/(name+"-data")
    subprocess.run([sys.executable,"measure-layout.py",out/"control",out/name,results,
                    "--inputs",inputs,"--perf",args.perf,"--pairs",str(args.pairs)],check=True)
    data = json.loads((results/"summary.json").read_text())
    return {k.split("/")[1]:v[2] for k,v in data.items()}

results = {"refined":evaluate("refined")}
for i,mode in enumerate(("point","update"),1):
    risk = max(0,results["refined"][mode]-.5)
    weights[i] *= math.exp(min(1,risk/2))
weights = [100*w/sum(weights) for w in weights]
mix(weights,out/"adaptive.fdata")
order = build("adaptive",out/"adaptive.fdata",True)
results["adaptive"] = evaluate("adaptive")
ranked = candidates(order)
if len(ranked)==2:
    for step in (16,64,128):
        name = "pad"+str(step)
        build(name,out/"adaptive.fdata",True,[(f,step) for f,_ in ranked])
        results[name] = evaluate(name)
eligible = [k for k,r in results.items() if r["range"] < -.5 and
            all(v <= .5 for mode,v in r.items() if mode!="range")]
best = min(eligible,key=lambda k:results[k]["range"],default=None)
(out/"decision.json").write_text(json.dumps(dict(weights=weights,ranked=ranked,
    upper_bounds=results,development_candidate=best),indent=2)+"\n")

# Freeze exactly one development winner. Validation failure ends the search.
selected = "control"
if best is not None:
    validation = out/"validation"
    subprocess.run([sys.executable,"measure-layout.py",out/"control",out/best,validation,
                    "--perf",args.perf,"--pairs","64"],check=True)
    holdout = json.loads((validation/"summary.json").read_text())
    expected = {f"{seed}/{mode}" for seed in ("372011","372012","372013")
                for mode in ("range","point","update","aggregate","mixed")}
    if set(holdout)==expected and all(
        high < -.5 if key.endswith("/range") else high <= .5
        for key,(_,_,high) in holdout.items()
    ):
        selected = best
shutil.copy2(out/selected,out/"selected.tmp")
(out/"selected.tmp").replace(out/"selected")
print("Offline selection:", selected)
