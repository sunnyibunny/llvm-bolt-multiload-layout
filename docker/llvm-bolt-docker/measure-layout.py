"""Run a fixed paired experiment on two BOLT outputs. Linux host only."""
import argparse
import json
import os
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import tempfile
import hashlib

parser = argparse.ArgumentParser()
parser.add_argument("control", type=Path)
parser.add_argument("candidate", type=Path)
parser.add_argument("out", type=Path)
parser.add_argument("--pairs", type=int, default=12)
parser.add_argument("--perf", default="perf")
parser.add_argument("--inputs", type=Path, default=Path("validated-inputs.txt"))
args = parser.parse_args()
args.out.mkdir(parents=True)
rng = random.Random(2316)
modes = dict(range=6000, point=40000, update=25000, aggregate=2000, mixed=12000)
summary = {}
with tempfile.TemporaryDirectory() as tmp, (args.out/"pairs.jsonl").open("w") as raw:
    db = Path(tmp)/"test.db"
    stat = Path(tmp)/"perf.csv"
    for line in args.inputs.read_text().splitlines():
        seed, hot, width, shape, digest = line.split()
        source = args.inputs.parent/(seed+".db")
        if hashlib.sha256(source.read_bytes()).hexdigest() != digest:
            raise ValueError("database digest mismatch")
        env = dict(os.environ, BOLT_INPUT_SEED=seed, BOLT_HOT_ROWS=hot,
                   BOLT_RANGE_WIDTH=width, BOLT_QUERY_SHAPE=shape)
        for mode, count in modes.items():
            changes = []
            reference = None
            for pair in range(args.pairs):
                order = [args.control, args.candidate]
                rng.shuffle(order)
                cycles = {}
                for exe in order:
                    shutil.copyfile(source, db)
                    run = subprocess.run([args.perf,"stat","-x,","-o",stat,"-e","cycles:u",
                                          "--","taskset","-c","0",exe.resolve(),mode,db,str(count)],
                                         env=env,check=True,capture_output=True)
                    if reference is None:
                        reference = run.stdout
                    if not reference or run.stdout != reference:
                        raise ValueError((seed,mode,pair,run.stdout,reference))
                    cycles[exe] = int(next(row.split(",")[0] for row in stat.read_text().splitlines()
                                           if ",cycles:u," in row))
                a,b = cycles[args.control],cycles[args.candidate]
                raw.write(json.dumps([seed,mode,pair,a,b,order[0]==args.control])+"\n")
                changes.append(100*(b/a-1))
            boot = random.Random(711)
            med = statistics.median
            ci = sorted(med(boot.choices(changes,k=len(changes))) for _ in range(4000))
            summary[seed+"/"+mode] = [med(changes),ci[100],ci[3900]]
            print(seed,mode,summary[seed+"/"+mode],flush=True)
            (args.out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
            raw.flush()
