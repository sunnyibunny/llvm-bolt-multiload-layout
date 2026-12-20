from collections import Counter
import subprocess
from pathlib import Path
heat=Counter()
for line in Path("training/update.fdata").read_text().splitlines():
    a,x,off,b,y,d,m,n=line.split()
    if a==b=="1" and x!=y and not y.endswith("@PLT"):
        heat[y]+=int(n)
import re
for i,(f,n) in enumerate(heat.most_common(3)):
    for pad in (16,64,128,256):
        name=f"shift{i}_{pad}"
        cmd=["./llvm-bolt","workload","--data=hotupdate22.fdata","--reorder-functions=cdsort","--reorder-blocks=ext-tsp","--multi-workload-layout=training/range-multi.fdata,training/point.fdata,training/update.fdata,training/aggregate-0.fdata,training/mixed-0.fdata","--pad-funcs-before=^"+re.escape(f)+"$:"+str(pad),"-o",name]
        subprocess.run(cmd,capture_output=True,check=True)
        print(name,f,n)
