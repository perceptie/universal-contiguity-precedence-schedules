"""At most one running compute process; idle parent enforces an absolute cutoff."""
import multiprocessing as mp
import traceback
from time import perf_counter

def bounded(fn,seconds,on_partial=lambda value:None):
    ctx=mp.get_context("fork")
    rx,tx=ctx.Pipe(False)
    def child():
        try:
            start=perf_counter()
            tx.send(("start",start))
            value=fn(lambda v:tx.send(("partial",v)))
            tx.send(("done",(perf_counter(),value)))
        except BaseException:
            tx.send(("err",traceback.format_exc()))
        finally:
            tx.close()
    p=ctx.Process(target=child)
    p.start()
    tx.close()
    try:
        tag,start=rx.recv()
        assert tag=="start"
        last=None
        while rx.poll(max(0.,start+seconds-perf_counter())):
            tag,value=rx.recv()
            if tag=="err":
                raise RuntimeError(value)
            if tag=="partial":
                last=value
                on_partial(value)
            if tag=="done":
                return (value[1],False) if value[0]<=start+seconds else (last,True)
        return last,True
    finally:
        if p.is_alive():
            p.kill()
        p.join()
        rx.close()
