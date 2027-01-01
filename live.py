"""Background threads: Feed polls MT5 every 10 ms, Engine recalculates from the newest data."""
import queue, threading, time
import numpy as np, pandas as pd
import data, analysis

class Feed(threading.Thread):
    """The only code that talks to MT5 while live."""
    def __init__(s,symbol,tf,bars=20000,interval=.01,mt5=None):
        super().__init__(daemon=True)
        s.symbol,s.tf,s.bars,s.interval,s.mt5=symbol,tf,bars,interval,mt5
        s.d=None; s.version=0; s.quote=None; s.rate=0; s.error=""; s.stop=threading.Event(); s.changed=time.time(); s.jobs=queue.Queue()
    def frame(s,count):
        rates=s.mt5.copy_rates_from_pos(s.symbol,getattr(s.mt5,"TIMEFRAME_"+data.TIMEFRAMES[s.tf]),0,count)
        if rates is None or len(rates)==0: raise RuntimeError(f"No bars for {s.symbol}: {s.mt5.last_error()}")
        return data.to_frame(rates,s.point)
    def connect(s):
        if not s.mt5.initialize(): raise RuntimeError(f"MT5 did not start: {s.mt5.last_error()}")
        s.mt5.symbol_select(s.symbol,True)
        info=s.mt5.symbol_info(s.symbol)
        if info is None: raise RuntimeError(f"Unknown symbol {s.symbol}")
        s.point=info.point; s.d=s.frame(s.bars); s.version+=1
    def poll(s):
        t=s.mt5.symbol_info_tick(s.symbol)
        quote=(t.bid,t.ask) if t else None
        if quote!=s.quote: s.quote,s.changed=quote,time.time()
        new=s.frame(2); d=s.d
        if new.index[0] not in d.index: s.d=s.frame(s.bars); s.version+=1; return   # missed bars
        if len(new)==len(d.iloc[-len(new):]) and new.index.equals(d.index[-len(new):]) \
           and np.array_equal(new.to_numpy(float),d.iloc[-len(new):].to_numpy(float)): return
        s.d=pd.concat([d[d.index<new.index[0]],new]).iloc[-s.bars:]; s.version+=1
    def run(s):
        connected=False; count=0; since=time.time()
        try:
            if s.mt5 is None:
                import MetaTrader5; s.mt5=MetaTrader5   # Windows only
            while not s.stop.is_set():
                start=time.perf_counter()
                try:
                    if not connected: s.connect(); connected=True
                    s.poll(); s.error=""; count+=1
                    while not s.jobs.empty(): s.jobs.get()(s.mt5)
                except Exception as e:
                    s.error=str(e); connected=False; s.stop.wait(1); continue
                if time.time()-since>=1: s.rate=count/(time.time()-since); count,since=0,time.time()
                time.sleep(max(0,s.interval-(time.perf_counter()-start)))
        except Exception as e: s.error=str(e)
        finally:
            if s.mt5 is not None: s.mt5.shutdown()

class Engine(threading.Thread):
    def __init__(s,feed,horizon=1):
        super().__init__(daemon=True); s.feed=feed; s.horizon=horizon
        s.result=None; s.seq=0; s.ms=0; s.error=""; s.stop=threading.Event()
    def run(s):
        seen=None; base=None; key=None
        while not s.stop.is_set():
            version,d,horizon=s.feed.version,s.feed.d,s.horizon
            if d is None or (version,horizon)==seen: s.stop.wait(s.feed.interval); continue
            seen=(version,horizon); start=time.perf_counter()
            try:
                if key!=(d.index[-1],horizon):   # a bar closed: recompute history and relearn weights
                    base=analysis.full(d,horizon,live=True); key=(d.index[-1],horizon)
                s.result=(base,analysis.tick(d,base)); s.seq+=1; s.error=""
            except Exception as e: s.error=str(e)
            s.ms=(time.perf_counter()-start)*1000
