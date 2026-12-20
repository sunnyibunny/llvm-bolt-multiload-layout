"""Paired low-contention measurements on Linux. Run from a native filesystem."""
import argparse, hashlib, json, os, random, shutil, statistics, subprocess, tempfile, time
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("out", type=Path)
p.add_argument("variants", nargs="+")
p.add_argument("--cpu",type=int,default=10)
p.add_argument("--perf",default="perf")
p.add_argument("--pairs",type=int,default=16)
p.add_argument("--inputs",type=Path,default=Path("validated-inputs.txt"))
p.add_argument("--modes",nargs="+",default=["range","point","update","aggregate","mixed"])
p.add_argument("--jobs",type=Path,help="fixed/jobs exported from the tested image")
p.add_argument("--range-controls",action="store_true",help="use intermediate comparators only for range")
p.add_argument("--exchange-jobs",action="store_true",help="use the frozen exchange manifest with --jobs")
p.add_argument("--guarded",action="store_true",help="use mode-wide validated assignments")
p.add_argument("--balanced",action="store_true",help="reverse the preceding pair on odd rounds")
p.add_argument("--native",action="store_true",help="use the built-in swap executable in guarded jobs")
p.add_argument("--entry",action="store_true",help="also measure the launcher for point and update")
p.add_argument("--long-diagnostic", type=int, default=1, help="scale point/update iterations for launcher diagnosis")
p.add_argument("--diagnostic-events", action="store_true")
args=p.parse_args()
event_names = ["cycles:u", "duration_time", "context-switches"]
if args.diagnostic_events:
    event_names += ["instructions:u", "task-clock", "page-faults", "cpu-migrations"]
if args.long_diagnostic < 1 or (args.long_diagnostic != 1 and (not args.entry or set(args.modes) - {"point", "update"})):
    p.error("long diagnostic requires --entry and point/update only")
if args.entry and (not args.native or args.variants not in (["baseline","assigned","entry"], ["baseline","assigned","dispatcher","entry"]) or any(m not in ("point","update","aggregate","mixed") for m in args.modes)):
    p.error("--entry requires native guarded protection jobs and baseline assigned [dispatcher] entry")
jobs={}
if args.native and not args.guarded:
    p.error("--native requires --guarded")
if args.guarded and not (args.exchange_jobs and args.jobs):
    p.error("--guarded requires --jobs and --exchange-jobs")
manifest_digest = "07fb9fdb8f546a1cb03344e4e6d9f8926737cecec65ea6087666aeafb8585a2f" if args.guarded else "36171e47b8f34b5507d7a7c2bba7618f3ac198a6742f605fb421c512344d1315"
if args.jobs:
    if args.exchange_jobs and hashlib.sha256(args.jobs.read_bytes()).hexdigest()!=manifest_digest:
        p.error("wrong exchange assignments")
    if args.exchange_jobs and hashlib.sha256(args.inputs.read_bytes()).hexdigest()!="d85fa012e5e08d61a719ee814136304b0f6c8d49493ba0663ae4ad066dbbd1f1":
        p.error("wrong input manifest")
    if not args.entry and args.variants != ["baseline","assigned"]:
        p.error("use baseline assigned for the fixed-job test")
    for line in args.jobs.read_text().splitlines():
        seed,hot,width,shape,mode,count,exe=line.split()
        expected=("./swap/bx02_26" if args.exchange_jobs else "./fixed/shift2_16") if mode=="range" or (args.guarded and mode in ("aggregate","mixed")) else "./baseline"
        key=(seed,hot,width,shape,mode,int(count))
        if exe!=expected or key in jobs:
            raise ValueError(line)
        jobs[key]=Path("swap/native" if args.native and exe=="./swap/bx02_26" else exe)
    if len(jobs)!=15:
        raise ValueError("incomplete jobs")
args.out.mkdir(parents=True)
os.sched_setaffinity(0,{args.cpu})
def activity():
    return [list(map(int,l.split()[1:])) for l in Path("/proc/stat").read_text().splitlines()
            if l.startswith("cpu") and l[3].isdigit()]
def busy(a,b):
    return [round(100*(1-(y[3]-x[3]+y[4]-x[4])/max(1,sum(y)-sum(x))),2) for x,y in zip(a,b)]
start=activity()
time.sleep(2)
initial=busy(start,activity())
print("initial cpu usage",initial,flush=True)
if max(initial[args.cpu],initial[args.cpu^1])>5:
    raise RuntimeError("busy core")
rng=random.Random(2316)
def ci(values):
    boot=random.Random(711)
    samples=sorted(statistics.median(boot.choices(values,k=len(values))) for _ in range(4000))
    return [round(x,4) for x in (statistics.median(values),samples[100],samples[3900])]
summary={}
meta=dict(events=event_names,iteration_multiplier=args.long_diagnostic,cpu=args.cpu,initial=initial,pairs=args.pairs,sha256={v:hashlib.sha256(Path(v).read_bytes()).hexdigest() for v in (["baseline",("swap/native" if args.native else "swap/bx02_26" if args.exchange_jobs else "fixed/shift2_16")] if jobs else args.variants)})
if args.entry:
    meta["launcher_sha256"] = {f: hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in ("run-case.sh", "run-case")}
(args.out/"config.json").write_text(json.dumps(meta,indent=2))
with tempfile.TemporaryDirectory() as tmp,(args.out/"raw.jsonl").open("w") as raw:
    db=Path(tmp)/"test.db"
    for line in args.inputs.read_text().splitlines():
        seed,hot,width,shape,digest=line.split()
        source=args.inputs.parent/(seed+".db")
        if hashlib.sha256(source.read_bytes()).hexdigest()!=digest:
            raise RuntimeError(seed)
        env=dict(os.environ,BOLT_INPUT_SEED=seed,BOLT_HOT_ROWS=hot,BOLT_RANGE_WIDTH=width,BOLT_QUERY_SHAPE=shape)
        for mode in args.modes:
            variants=args.variants if mode=="range" or not args.range_controls else [args.variants[0],args.variants[-1]]
            if args.entry and mode in ("aggregate", "mixed"):
                variants = ["baseline", "assigned"]
            count=dict(range=6000,point=40000,update=25000,aggregate=2000,mixed=12000)[mode]
            if jobs:
                assigned=jobs[seed,hot,width,shape,mode,count]
            count *= args.long_diagnostic
            ref=None
            before=activity()
            pairs=[]
            for i in range(-1,args.pairs):
                order=variants.copy()
                if args.balanced and i >= 0 and i % 2:
                    order = previous_order[::-1]
                else:
                    rng.shuffle(order)
                    previous_order = order
                row={}
                for v in order:
                    shutil.copyfile(source,db)
                    exe=assigned if jobs and v=="assigned" else Path(v)
                    cmd=[str(exe.resolve()),mode,str(db),str(count)]
                    if v=="dispatcher":
                        cmd=[str(Path("run-case").resolve()),mode,str(db),str(count),seed,hot,width,shape]
                    if v=="entry":
                        cmd=[str(Path("run-case.sh").resolve()),mode,str(db),str(count),seed,hot,width,shape]
                    r=subprocess.run([args.perf,"stat","-x,","-e",",".join(event_names),"--",*cmd],
                                     env=env,capture_output=True,check=True,text=True)
                    if ref is None: ref=r.stdout
                    if not ref or ref!=r.stdout: raise RuntimeError((seed,mode,v,r.stdout))
                    events={l.split(",")[2]:float(l.split(",")[0]) for l in r.stderr.splitlines() if l.count(",")>=3}
                    row[v]=[events[k] for k in event_names]
                if i>=0:
                    pairs.append(row)
                    print(json.dumps([seed,mode,i,row]),file=raw,flush=True)
            key=seed+"/"+mode
            summary[key]={"busy":busy(before,activity())}
            for v in variants[1:]:
                summary[key][v]=[ci([100*(x[v][j]/x[args.variants[0]][j]-1) for x in pairs]) for j in (0,1)]
            print(key,summary[key][variants[-1]],flush=True)
            (args.out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
