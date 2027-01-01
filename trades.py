"""Trade-by-trade backtest with ATR stop, target and fixed-fraction risk."""
import numpy as np, pandas as pd
from indicators import sma, tr

COLUMNS=["Side","Entry time","Entry","Stop","Target","Exit time","Exit","Why","R","P/L"]

def run(d,signal,a=0,b=None,cost_bps=2.0,allow_short=True,mult=2.0,reward=2.0,risk_pct=1.0):
    """Trades rows a..b. A NEW signal at a bar's close enters at the next open. Bars are bid prices, so buys pay
    the spread. cost_bps is charged per side on top. If one bar touches stop and target, the stop is assumed first."""
    b=len(d) if b is None else b
    sig=signal.reindex(d.index).fillna(0).to_numpy(); atr=sma(tr(d),14).to_numpy()
    O,H,L,C=(d[k].to_numpy(float) for k in ("open","high","low","close"))
    S=d["spread"].to_numpy(float) if "spread" in d else np.zeros(len(d))
    money=1.0; pos=None; log=[]; curve=[]; exposure=0.0
    def close(k,price,why):
        nonlocal money,pos
        side,start,entry,stop,target,dist=pos
        r=(side*(price-entry)-(entry+price)*cost_bps/1e4)/dist
        pnl=money*risk_pct/100*r; money=max(0.0,money+pnl)
        log.append((side,d.index[start],entry,stop,target,d.index[k],price,why,r,pnl)); pos=None
    for k in range(a,b):
        ask=lambda p:p+S[k]
        if pos and sig[k-1]!=pos[0]: close(k,O[k] if pos[0]>0 else ask(O[k]),"Signal changed")
        if not pos and money>0 and k>=2 and sig[k-1] and sig[k-1]!=sig[k-2] and (sig[k-1]>0 or allow_short) and atr[k-1]>0:
            side=int(sig[k-1]); entry=ask(O[k]) if side>0 else O[k]; dist=mult*atr[k-1]
            pos=(side,k,entry,entry-side*dist,entry+side*dist*reward,dist)
            exposure=max(exposure,risk_pct/100*entry/dist)
        if pos:
            side,start,entry,stop,target,dist=pos
            first,worst,best=(O[k],L[k],H[k]) if side>0 else (ask(O[k]),ask(H[k]),ask(L[k]))
            if side*(first-stop)<=0: close(k,first,"Stop (gap)")
            elif side*(first-target)>=0: close(k,first,"Target (gap)")
            elif side*(worst-stop)<=0: close(k,stop,"Stop")
            elif side*(best-target)>=0: close(k,target,"Target")
            elif k==b-1: close(k,C[k] if side>0 else ask(C[k]),"End of test")
        curve.append(money if not pos else money*(1+risk_pct/100*pos[0]*(C[k]-pos[2])/pos[5]))
    equity=pd.Series(curve,d.index[a:b]); pnl=np.array([t[-1] for t in log]); R=np.array([t[-2] for t in log])
    loss=-pnl[pnl<0].sum(); why=pd.Series([t[7].split()[0] for t in log],dtype=object).value_counts()
    stats={"Trades":str(len(log)),
        "Win rate":f"{(pnl>0).mean():.2%}" if len(log) else "n/a",
        "Profit factor":f"{pnl[pnl>0].sum()/loss:.2f}" if loss else "n/a",
        "Average R per trade":f"{R.mean():+.3f}" if len(log) else "n/a",
        "Total return":f"{money-1:.2%}",
        "Max drawdown (bar closes)":f"{(equity/equity.cummax().clip(lower=1)-1).min():.2%}",
        "Exits: stop / target / signal":" / ".join(str(why.get(w,0)) for w in ("Stop","Target","Signal")),
        "Largest position (x account)":f"{exposure:.1f}",
        "Buy and hold":f"{C[b-1]/C[a]-1:.2%}"}
    return equity,stats,log

def rows(log):
    return [("Buy" if s>0 else "Sell",f"{t0:%d/%m/%Y %H:%M}",f"{e:.3f}",f"{st:.3f}",f"{tg:.3f}",
             f"{t1:%d/%m/%Y %H:%M}",f"{x:.3f}",why,f"{r:+.2f}",f"{p:+.2%}") for s,t0,e,st,tg,t1,x,why,r,p in log]
