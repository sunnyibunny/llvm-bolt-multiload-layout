"""Recompute paired effects. A guard passes only when both upper bounds pass."""
import json, random, statistics, sys
from pathlib import Path
def ci(x):
    rng=random.Random(711)
    boot=sorted(statistics.median(rng.choices(x,k=len(x))) for _ in range(4000))
    return [round(v,4) for v in (statistics.median(x),boot[100],boot[3900])]
def compare(rows,v,r):
    return [ci([100*(p[v][j]/p[r][j]-1) for p in rows]) for j in (0,1)]
root=Path(sys.argv[1])
v=sys.argv[2]
groups={}
for seed,m,i,p in map(json.loads,(root/'raw.jsonl').read_text().splitlines()):
    g=groups.setdefault((seed,m),[])
    assert i==len(g)
    g.append(p)
n=json.loads((root/'config.json').read_text())['pairs']
results={}
for (seed,m),rows in groups.items():
    assert len(rows)==n
    key=seed+'/'+m
    refs=['baseline','replay','control'] if m=='range' else ['baseline']
    results[key]={r:compare(rows,v,r) for r in refs}
    print(key,*results[key].values())
assert len(groups)==15
guards=[d['baseline'] for k,d in results.items() if not k.endswith('/range')]
print('guards passed',sum(max(x[2] for x in g)<=.5 for g in guards),'/',len(guards))
(root/(v+'-effects.json')).write_text(json.dumps(results,indent=2)+'\n')
