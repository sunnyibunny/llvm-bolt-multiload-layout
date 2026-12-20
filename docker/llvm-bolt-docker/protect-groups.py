"""Rank group exchanges by protected call distance and emitted addresses."""
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import subprocess

def symbols(path):
    result = {}
    for line in subprocess.check_output(["nm","-nS",path],text=True).splitlines():
        row=line.split()
        if len(row)==4 and row[2] in "tT":
            result[row[3]]=tuple(int(x,16) for x in row[:2])
    return result

def edges(mode):
    counts=Counter()
    for line in Path(f"training/{mode}.fdata").read_text().splitlines():
        r=line.split()
        if r[0]==r[3]=="1" and r[1]!=r[4]:
            counts[r[1],r[4]]+=int(r[-1])
    return counts

def build(order, stem):
    subprocess.run(["./llvm-bolt","workload","--data=hotupdate22.fdata",
                    "--reorder-blocks=ext-tsp","--pad-funcs-before=^getPageNormal/1$:16",
                    *order,"-o",stem],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

root=Path("group-layout")
root.mkdir(exist_ok=True)
build(["--reorder-functions=cdsort","--generate-function-order=group-layout/plain.order"],"group-layout/plain")
order=(root/"plain.order").read_text().splitlines()
base=symbols("group-layout/plain")
protected=Counter()
guard_edges=[]
for mode in ("point","update"):
    for (a,b),count in edges(mode).most_common(12):
        protected[a]+=count
        protected[b]+=count
        guard_edges.append((a,b))
target=edges("range-multi").most_common(40)
def score(seq):
    pos={n:i for i,n in enumerate(seq)}
    cost=lambda a,b:abs(pos[a]-pos[b])
    return sum(n*cost(a,b) for (a,b),n in target if a in pos and b in pos)
def sym(n):
    return n.removesuffix("/1")

options=[]
for width in (1,2):
    for i,j in combinations(range(min(48,len(order))-width),2):
        if j<i+width:
            continue
        a,b=order[i:i+width],order[j:j+width]
        if any(n in protected or sym(n) not in base for n in a+b):
            continue
        def size(g):
            return sum(base[sym(n)][1] for n in g)
        if abs(size(a)-size(b))>64:
            continue
        trial=order.copy()
        trial[i:i+width],trial[j:j+width]=b,a
        options.append((score(trial),width,i,j,trial))
metrics=[]
for width in (1,2):
    for _,w,i,j,trial in sorted(x for x in options if x[1]==width)[:5]:
        name=str(root/f"group{w}-{i}-{j}")
        Path(name+".order").write_text("\n".join(trial)+"\n")
        build(["--reorder-functions=user","--function-order="+name+".order"],name)
        addr=symbols(name)
        shifts={n:addr[sym(n)][0]-base[sym(n)][0] for n in protected if sym(n) in base and sym(n) in addr}
        changes=[abs(shifts[a]-shifts[b]) for a,b in guard_edges if a in shifts and b in shifts]
        metrics.append({"path":name,"width":w,"distance_change":max(changes,default=0),
                        "weighted_shift":sum(abs(d)*protected[n] for n,d in shifts.items()),
                        "target_cost":score(trial)})
(root/"candidates.json").write_text(json.dumps(metrics,indent=2)+"\n")
for width in (1,2):
    group=[m for m in metrics if m["width"]==width]
    if group:
        print(min(group,key=lambda m:(m["distance_change"],m["weighted_shift"],m["target_cost"]))["path"])
