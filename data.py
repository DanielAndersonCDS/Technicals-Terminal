import numpy as np, pandas as pd
TIMEFRAMES={"1m":"M1","5m":"M5","15m":"M15","30m":"M30","1H":"H1","2H":"H2","4H":"H4","1D":"D1","1W":"W1","1M":"MN1"}

def load_mt5(symbol,tf,bars=20000):
    import MetaTrader5 as mt5  # Windows only
    if not mt5.initialize(): raise RuntimeError(f"MT5 did not start: {mt5.last_error()}")
    try:
        mt5.symbol_select(symbol,True)
        rates=mt5.copy_rates_from_pos(symbol,getattr(mt5,"TIMEFRAME_"+TIMEFRAMES[tf]),0,bars)
        info=mt5.symbol_info(symbol)
        if rates is None or len(rates)==0: raise RuntimeError(f"No bars for {symbol}: {mt5.last_error()}")
    finally: mt5.shutdown()
    return to_frame(rates,info.point)

def to_frame(rates,point):
    d=pd.DataFrame(rates); d.index=pd.to_datetime(d.time,unit="s")
    d["volume"]=d.real_volume.where(d.real_volume>0,d.tick_volume)
    d["spread"]=d.spread*point
    return d[["open","high","low","close","volume","spread"]]

def demo(bars=1500,seed=7):
    g=np.random.default_rng(seed); c=2000*np.exp(np.cumsum(g.normal(0,.01,bars)))
    o=np.r_[c[0],c[:-1]]; w=np.abs(g.normal(0,.005,(2,bars)))*c
    return pd.DataFrame(dict(open=o,high=np.maximum(o,c)+w[0],low=np.minimum(o,c)-w[1],close=c,
        volume=g.integers(100,5000,bars)),index=pd.bdate_range("2020-01-01",periods=bars))
