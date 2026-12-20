"""Create five-profile CDSort candidates from matched instrumentation files."""
from collections import Counter
from pathlib import Path
import subprocess
profiles = [Path("training")/(n+".fdata") for n in
            ("range-multi","point","update","aggregate-0","mixed-0")]
tables=[]
for path in profiles:
    counts=Counter()
    for line in path.read_text().splitlines():
        *edge, misses, count=line.split()
        if len(edge)!=6 or int(misses)!=0:
            raise ValueError(line)
        counts[tuple(edge)]+=int(count)
    tables.append((counts,sum(counts.values())))
for guard in (1,2,4,8,12):
    weights=[90-guard,3,7,guard*.75,guard*.25]
    mix=Counter()
    for weight,(counts,total) in zip(weights,tables):
        for e,n in counts.items():
            mix[e]+=n*weight/total
    name="guard"+str(guard)
    with open(name+".fdata","w") as out:
        for edge,x in sorted(mix.items()):
            if round(x*1e7):
                print(*edge,0,round(x*1e7),file=out)
    cmd=["./llvm-bolt","workload","--data="+name+".fdata","--reorder-functions=cdsort",
         "--reorder-blocks=ext-tsp","--multi-workload-layout="+",".join(map(str,profiles)),
         "--generate-function-order="+name+".order","-o",name]
    result=subprocess.run(cmd,check=True,capture_output=True,text=True)
    log=next(l for l in result.stdout.splitlines() if "multi-workload swaps=" in l)
    print(name,weights,log,flush=True)
