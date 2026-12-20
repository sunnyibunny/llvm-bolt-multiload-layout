"""Generate fixed jobs offline. Never infer eligibility for new inputs."""
import json,sys,hashlib,math
from pathlib import Path
root=Path(sys.argv[1])
if hashlib.sha256((root/"inputs.txt").read_bytes()).hexdigest()!="d85fa012e5e08d61a719ee814136304b0f6c8d49493ba0663ae4ad066dbbd1f1":
    raise ValueError("unvalidated inputs")
frozen=json.loads((root/'swap-final/bx02_26-effects.json').read_text())
config=json.loads((root/'swap-final/config.json').read_text())
if config["sha256"]["bx02_26"]!="3399befa370db5153095fad836b79f7e47ee91afb6fbc441f35d90f1dd477972" or config["sha256"]["baseline"]!="3f476fd79c136dda900b50ee672d3850f04f118d389206402f659df345db6068":
    raise ValueError("wrong candidate or baseline")
if hashlib.sha256((root/"swap-final/bx02_26-effects.json").read_bytes()).hexdigest()!="f7fc91989f42f8590a2ea42a6671c7f75d508728bf852df74f144a292924a2b6":
    raise ValueError("unverified results")
def eligible(d):
    if not d or not all(k in d for k in ('baseline','control','replay')):
        return False
    for ref,threshold in [('baseline',-3),('control',-.5),('replay',-.5)]:
        (med,lo,hi),wall=d[ref]
        if not (lo<=med<=hi<0 and med<=threshold and all(map(math.isfinite,[med,lo,hi,*wall]))):
            return False
        if ref=='baseline' and wall[2]>=0:
            return False
    return True
def protected(mode):
    records = [value["baseline"] for key, value in frozen.items() if key.endswith("/" + mode)]
    return (config["pairs"] >= 32 and len(records) == 3
            and all(len(pair) == 2 and all(metric[2] <= 0.5 for metric in pair)
                    for pair in records))

guarded = sys.argv[2:] == ["--guarded"]
if sys.argv[2:] and not guarded:
    raise ValueError("expected --guarded")

jobs=[]
seen=set()
for line in (root/'inputs.txt').read_text().splitlines():
    seed,hot,width,shape,digest=line.split()
    if seed in seen or hashlib.sha256((root/(seed+'.db')).read_bytes()).hexdigest()!=digest:
        raise ValueError(seed)
    seen.add(seed)
    for mode,count in [('range',6000),('point',40000),('update',25000),('aggregate',2000),('mixed',12000)]:
        allow=mode=='range' and config['pairs']>=32 and eligible(frozen.get(seed+'/range'))
        if guarded and mode != "range":
            allow = protected(mode)
        exe='./swap/bx02_26' if allow else './baseline'
        jobs.append(f'{seed} {hot} {width} {shape} {mode} {count} {exe}')
if len(jobs)!=15:
    raise ValueError('incomplete input manifest')
(root / ('guarded.jobs' if guarded else 'jobs')).write_text('\n'.join(jobs)+'\n')
