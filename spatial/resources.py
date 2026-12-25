"""Read-only sample of executing W3 children, effective affinity and per-thread CPU ticks."""
import json
import os
import platform
import time
from datetime import datetime, timezone
from pathlib import Path
from bootstrap import ROOT,atomic


def sample():
    root=Path('/proc')
    jobs={}
    for proc in root.glob('[0-9]*'):
        try:
            argv=(proc/'cmdline').read_bytes().split(b'\0')
            if (b'run.py' not in argv and b'structures.py' not in argv) or (proc/'cwd').resolve()!=ROOT:continue
            pid=int(proc.name)
            status={r.split(':',1)[0]:r.split(':',1)[1].strip() for r in (proc/'status').read_text().splitlines() if ':' in r}
            tasks={}
            for thread in (proc/'task').iterdir():
                stat=(thread/'stat').read_text().rsplit(')',1)[1].split()
                tasks[thread.name]=dict(cpu_ticks=int(stat[11])+int(stat[12]),processor=int(stat[36]),
                    affinity=sorted(os.sched_getaffinity(int(thread.name))))
            jobs[pid]=dict(pid=pid,ppid=int(status['PPid']),argv=[a.decode() for a in argv[1:] if a],nice=os.getpriority(os.PRIO_PROCESS,pid),
                          allowed=status['Cpus_allowed_list'],threads=tasks)
        except (OSError,ValueError):continue
    return jobs


def record():
    a=sample();time.sleep(.4);b=sample()
    for pid,j in b.items():
        old=a.get(pid,{}).get('threads',{})
        for tid,t in j['threads'].items():
            t['delta_ticks']=t['cpu_ticks']-old[tid]['cpu_ticks'] if tid in old else None
    when=datetime.now(timezone.utc)
    item=dict(time_utc=when.isoformat(),loadavg=os.getloadavg(),online=os.cpu_count(),hostname=platform.node(),
              clock_ticks=os.sysconf('SC_CLK_TCK'),sample_interval=.4,processes=list(b.values()),
              topology={str(i):{k:(Path(f'/sys/devices/system/cpu/cpu{i}/topology')/k).read_text().strip()
                                for k in ('core_id','physical_package_id','thread_siblings_list')} for i in range(28,52)})
    atomic(ROOT/'logs'/('resource-'+when.strftime('%H%M%S')+'.json'),item)

if __name__=='__main__':record()

