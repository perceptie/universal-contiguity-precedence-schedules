"""Read-only Linux /proc observation of live children of this campaign's pinned lanes."""
import json
import os
from pathlib import Path
import time

ROOT=Path(__file__).resolve().parent

def snapshot():
    found=[]
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        try:
            argv=(proc/"cmdline").read_bytes().split(b"\0")
            if str(ROOT/"campaign.py").encode() not in argv:
                continue
            records=[]
            for t in (proc/"task").iterdir():
                fields=(t/"stat").read_text().split(") ",1)[1].split()
                records.append(dict(tid=int(t.name),comm=(t/"comm").read_text().strip(),state=fields[0],
                                    utime=int(fields[11]),stime=int(fields[12]),cpu=int(fields[36]),
                                    allowed=sorted(os.sched_getaffinity(int(t.name))),wchan=(t/"wchan").read_text().strip()))
            if len(records)>1:
                found.append(dict(pid=int(proc.name),tasks=records))
        except (FileNotFoundError,PermissionError,ProcessLookupError):
            continue
    return found

if __name__=="__main__":
    observations=[]
    for i in range(3):
        observations.append(dict(unix=time.time(),processes=snapshot()))
        if i!=2:
            time.sleep(1)
    target=ROOT/"journal/thread_observations.json"
    with target.open("w") as f:
        json.dump(dict(clock_ticks_per_second=os.sysconf("SC_CLK_TCK"),samples=observations),f,indent=2)
    print([len(s["processes"]) for s in observations])

