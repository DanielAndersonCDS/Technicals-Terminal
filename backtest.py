"""Vectorised backtest. QuantLib has no backtest engine; it supplies the statistics and day count."""
import numpy as np, pandas as pd, QuantLib as ql

def cost_per_side(d,cost_bps):
    """bps per unit of position change: the setting plus half the bar's spread, so a round trip pays the spread once."""
    half=d["spread"]/d.close*5000 if "spread" in d else 0
    return pd.Series(cost_bps+half,d.index)

def run(d,signal,cost_bps=2.0,allow_short=True):
    """Signal on bar close, held from the next close-to-close return. 0 means flat."""
    pos=signal.shift().fillna(0); cost=cost_per_side(d,cost_bps)
    if not allow_short: pos=pos.clip(lower=0)
    ret=(pos*d.close.pct_change().fillna(0)-pos.diff().abs().fillna(0)*cost/1e4)
    equity=(1+ret).cumprod()
    date=lambda t:ql.Date(t.day,t.month,t.year)
    years=ql.Actual365Fixed().yearFraction(date(d.index[0]),date(d.index[-1]))
    years=max(years,(d.index[-1]-d.index[0]).total_seconds()/31536000)
    ppy=len(ret)/years
    st=ql.RiskStatistics()
    for x in ret: st.add(float(x))
    mean,sd=st.mean(),st.standardDeviation()
    down=st.downsideDeviation() if (ret<0).sum()>1 else 0  # QuantLib raises below 2 samples
    stats={"Total return":f"{equity.iloc[-1]-1:.2%}",
      "CAGR":f"{equity.iloc[-1]**(1/years)-1:.2%}" if years>=.5 and equity.iloc[-1]>0 else "n/a (short sample)",
      "Sharpe (rf = 0)":f"{mean/sd*np.sqrt(ppy):.2f}" if sd else "n/a",
      "Sortino":f"{mean/down*np.sqrt(ppy):.2f}" if down else "n/a",
      "Max drawdown":f"{(equity/equity.cummax().clip(lower=1)-1).min():.2%}",
      "VaR 95% (per bar)":f"{st.valueAtRisk(.95):.2%}" if sd else "n/a",
      "Position changes":str(int((pos.diff().fillna(0)!=0).sum())),
      "Buy and hold":f"{d.close.iloc[-1]/d.close.iloc[0]-1:.2%}"}
    # Same positions, randomly shifted in time: how often does the real timing do better?
    p=pos.to_numpy(); r=d.close.pct_change().fillna(0).to_numpy(); g=np.random.default_rng(0)
    def total(q): return np.prod(1+q*r-np.abs(np.diff(q,prepend=0))*cost.to_numpy()/1e4)
    real=total(p); beat=np.mean([real>total(np.roll(p,k)) for k in g.integers(1,len(p),500)])
    stats["Beats random timing"]=f"{beat:.0%} of 500 shifts"
    return equity,stats

def trend_follow(d,allow_short=True,risk_pct=2.0):
    """TrendFollow_H1 rules, ported from follow_bt.py. d.spread is in price units."""
    c,h,l=d.close,d.high,d.low
    f=c.ewm(span=20,adjust=False).mean(); s=c.ewm(span=50,adjust=False).mean()
    sig=np.where((c<l.rolling(10).min().shift())&(f<s),-1,np.where((c>h.rolling(10).max().shift())&(f>s),1,0))
    p=c.shift()
    atr=pd.concat([h-l,(h-p).abs(),(l-p).abs()],axis=1).max(axis=1).rolling(14).mean().to_numpy()
    O,H,L=(d[k].to_numpy() for k in ("open","high","low"))
    S=d["spread"].to_numpy() if "spread" in d else np.zeros(len(d))
    R,exits,free,open_side=[],[],-1,0
    for i in range(200,len(d)-1):
        side=sig[i]; start=i+1
        if not side or start<=free or (side<0 and not allow_short): continue
        e=O[start]+(S[start] if side>0 else 0); risk=2*atr[i]; stop=e-side*risk; best=O[start]
        for k in range(start,len(d)):
            add=S[k] if side<0 else 0
            if k>start:
                best=max(best,H[k-1]) if side>0 else min(best,L[k-1])
                stop=max(stop,best-3*atr[k-1]) if side>0 else min(stop,best+3*atr[k-1])
            if (L[k]+add<=stop) if side>0 else (H[k]+add>=stop):
                px=stop if side*(O[k]+add-stop)>0 else O[k]+add
                R.append(side*(px-e)/risk); exits.append(k); free=k; break
        else: open_side=int(side); break
    R=np.array(R); eq=np.r_[1,np.cumprod(1+risk_pct/100*R)]
    loss=-R[R<0].sum()
    stats={"Closed trades":str(len(R)),
        "Win rate":f"{(R>0).mean():.0%}" if len(R) else "n/a",
        "Profit factor":f"{R[R>0].sum()/loss:.2f}" if loss else "n/a",
        f"Return at {risk_pct:g}% risk":f"{eq[-1]-1:.2%}",
        "Max drawdown (closed trades)":f"{(eq/np.maximum.accumulate(eq)-1).min():.2%}",
        "Open trade":{1:"Buy",-1:"Sell",0:"None"}[open_side],
        "Last bar signal":{1:"Buy",-1:"Sell",0:"None"}[int(sig[-1])]}
    return pd.Series(eq),stats,R
