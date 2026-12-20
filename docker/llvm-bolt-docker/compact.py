from pathlib import Path
import subprocess
names=set()
for line in Path('baseline.fdata').read_text().splitlines():
    row=line.split()
    names.update([row[1],row[4]])
for p in ['guard1','update9','update14','update22','update30']:
    name='compact'+p
    with open(name+'.fdata','w') as out:
        for line in Path(p+'.fdata').read_text().splitlines():
            row=line.split()
            if row[1] in names and row[4] in names:
                print(line,file=out)
    cmd=['./llvm-bolt','workload','--data='+name+'.fdata','--reorder-functions=cdsort','--reorder-blocks=ext-tsp','--multi-workload-layout=training/range-multi.fdata,training/point.fdata,training/update.fdata,training/aggregate-0.fdata,training/mixed-0.fdata','-o',name]
    r=subprocess.run(cmd,check=True,capture_output=True,text=True)
    print(name,[l for l in r.stdout.splitlines() if 'swaps=' in l])
