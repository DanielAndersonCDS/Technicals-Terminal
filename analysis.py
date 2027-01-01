"""All calculation, no Qt. full() runs on load and on each new bar; tick() runs on every price change."""
import numpy as np, pandas as pd
import esoteric, grace, strategies
from patterns import patterns
from indicators import all_mt5
from ratings import ratings, tally

WINDOW=1500   # bars used for the fast refresh; enough for the 200-period averages to settle
CUMULATIVE=(("Volumes","Accumulation/Distribution"),("Volumes","On Balance Volume"))
WORD={1:"Buy",0:"Neutral",-1:"Sell"}

def num(x): return "—" if pd.isna(x) else f"{x:,.3f}" if abs(x)<1e6 else f"{x:,.0f}"

def votes(d,osc,mas):
    """The indicators that have a buy/sell rule, so each can carry a weight."""
    v={n:x for n,_,x in osc+mas}
    v.update({n:hit.astype(int)*bias for n,(bias,hit) in patterns(d).items() if bias})
    return v

def full(d,horizon=1,live=False):
    osc,mas=ratings(d)
    total=sum(vo for _,_,vo in osc+mas)/len(osc+mas)
    signals={"TrendFollow H1":None,"Summary vote":pd.Series(np.where(total>.1,1,np.where(total<-.1,-1,0)),d.index)}
    signals.update({n:vo for n,_,vo in osc+mas})
    signals.update({n+" (held 1 bar)":hit.astype(int)*bias for n,(bias,hit) in patterns(d).items() if bias})
    signals.update({n:vo for n,(_,vo) in esoteric.signals(d).items()})
    closed=d.iloc[:-1] if live else d   # the forming bar would teach the model unfinished prices
    table,extra=strategies.evaluate(closed)
    signals.update({n:x.reindex(d.index,fill_value=0) for n,x in extra.items()})
    try:
        c_osc,c_mas=ratings(closed); model=grace.fit(votes(closed,c_osc,c_mas),closed.close,horizon); error=""
    except ValueError as e: model,error=None,str(e)
    whole=all_mt5(d); w=all_mt5(d.iloc[-WINDOW:])
    offsets={k:{n:whole[k][n].iloc[-1]-w[k][n].iloc[-1] for n in whole[k]} for k in CUMULATIVE}
    return dict(strategies=table,d=d,signals=signals,model=model,error=error,offsets=offsets,live=live)

def tick(d,base):
    d=d.iloc[-WINDOW:]; osc,mas=ratings(d); out={}; groups=[]
    for key,rows in (("osc",osc),("mas",mas)):
        act=[None if pd.isna(x.iloc[-1]) else int(vo.iloc[-1]) for _,x,vo in rows]
        out[key]=[(n,num(x.iloc[-1]),"—" if a is None else WORD[a]) for (n,x,_),a in zip(rows,act)]
        groups.append([a for a in act if a is not None])
    out["gauges"]=[tally(v) for v in (groups[0],groups[0]+groups[1],groups[1])]
    out["mt5"]=[]
    for (group,name),lines in all_mt5(d).items():
        for line,x in lines.items():
            if name=="Fractals": x=x.dropna()
            elif line=="chikou": x=d.close
            value=x.iloc[-1]+base["offsets"].get((group,name),{}).get(line,0) if len(x) else np.nan
            out["mt5"].append((name,group,line,num(value)))
    rows=[]
    for name,(bias,hit) in patterns(d).items():
        at=np.flatnonzero(hit.to_numpy())
        rows.append((name,WORD[bias],str(len(d)-1-at[-1]) if len(at) else "—",f"{d.index[at[-1]]:%Y-%m-%d %H:%M}" if len(at) else "—"))
    out["candles"]=sorted(rows,key=lambda r:int(r[2]) if r[2]!="—" else 10**9)
    out["stars"]=[(n,str(r.iloc[-1]),WORD[int(v.iloc[-1])]) for n,(r,v) in esoteric.signals(d).items()]
    m=base["model"]
    if m:
        now=votes(d,osc,mas); p=grace.predict(m,now); rows=[]
        for n,w,(rate,count) in zip(m["names"],m["x"][1:],m["alone"]):
            rows.append((w,(n,f"{w:.3f}",WORD[int(now[n].iloc[-1])],f"{w*now[n].iloc[-1]:+.3f}",
                            "—" if np.isnan(rate) else f"{rate:.0%}",str(count))))
        out["grace"]=dict(p=p,label=grace.label(p),rows=[r for _,r in sorted(rows,key=lambda r:-r[0])])
    return out
