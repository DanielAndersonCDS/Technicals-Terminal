"""Strategies from the taxonomy that one symbol's OHLCV can support. Positions are -1/0/+1, decided at bar close.
The rules and parameters are simple textbook choices, not optimised."""
import numpy as np, pandas as pd
import backtest
from indicators import ema, sma, smma, rsi, tr, adx, div

def side(buy,sell): return pd.Series(np.where(buy,1,np.where(sell,-1,0)),buy.index)
def hold(buy,sell,leave):
    s=pd.Series(np.nan,buy.index); s[leave]=0; s[buy]=1; s[sell]=-1
    return s.ffill().fillna(0)

def price(d):
    c,h,l=d.close,d.high,d.low
    atr=sma(tr(d),14); r=rsi(c); e20,e50=ema(c,20),ema(c,50)
    z=div(c-sma(c,20),c.rolling(20).std())
    hi,lo=h.rolling(20).max().shift(),l.rolling(20).min().shift()
    trend=side((e20>e50)&(e50>e50.shift(5)),(e20<e50)&(e50<e50.shift(5)))
    revert=hold(z<-2,z>2,z*z.shift()<=0)
    a=adx(d,14,smma)[0]; er=div((c-c.shift(20)).abs(),c.diff().abs().rolling(20).sum())
    move=c.diff(); shock=move.abs()>3*atr.shift(); quiet=atr<atr.rolling(100).quantile(.25)
    push=side(shock&(move>0),shock&(move<0))
    after=push.replace(0,np.nan).ffill(limit=5).fillna(0)
    return {
     ("Price","Trend following"):trend,
     ("Price","Momentum"):np.sign(c-c.shift(20)).fillna(0),
     ("Price","Mean reversion"):revert,
     ("Price","Breakout (Donchian 20)"):hold(c>hi,c<lo,pd.Series(False,c.index)),
     ("Price","Pullback in trend"):hold((trend>0)&(rsi(c,3)<30),(trend<0)&(rsi(c,3)>70),trend==0),
     ("Price","Counter-trend (RSI)"):hold(r<25,r>75,(r-50)*(r.shift()-50)<=0),
     ("Price","Range trading"):side((a<20)&(c<lo+(hi-lo)*.2),(a<20)&(c>hi-(hi-lo)*.2)),
     ("Price","Momentum reversal (divergence)"):side((c<c.rolling(20).min().shift())&(r>r.rolling(20).min().shift()),
                                                  (c>c.rolling(20).max().shift())&(r<r.rolling(20).max().shift())),
     ("Volatility","Volatility breakout (ATR)"):hold(move>1.5*atr.shift(),move<-1.5*atr.shift(),pd.Series(False,c.index)),
     ("Volatility","Squeeze breakout"):hold(quiet.shift(fill_value=False)&(c>hi),quiet.shift(fill_value=False)&(c<lo),z*z.shift()<=0),
     ("Volatility","Regime switching"):pd.Series(np.where(er>.3,trend,revert),c.index),
     ("Event proxy","Shock momentum (price only)"):after,
     ("Event proxy","Post-shock reversion"):-after}

def sessions(d):
    """Intraday only. Hours are broker server time."""
    day,hour=d.index.normalize(),d.index.hour
    def breakout(first,start,end):
        inside=(hour>=first)&(hour<start); trade=(hour>=start)&(hour<end)
        hi=d.high.where(inside).groupby(day).cummax().groupby(day).ffill()
        lo=d.low.where(inside).groupby(day).cummin().groupby(day).ffill()
        return side(trade&(d.close>hi),trade&(d.close<lo))
    return {("Session","Opening range breakout (first hour)"):breakout(0,1,12),
            ("Session","Asia range, London breakout"):breakout(0,7,16)}

def models(d,block=250,window=2000):
    """Walk-forward: each block is predicted by a model fitted only on earlier bars."""
    c=d.close; ret=c.pct_change()
    X=pd.DataFrame(dict(r1=ret,r5=c.pct_change(5),r20=c.pct_change(20),rsi=rsi(c)/100-.5,
                        z=div(c-sma(c,20),c.rolling(20).std()))).fillna(0).to_numpy()
    nxt=ret.shift(-1).fillna(0).to_numpy(); y=(nxt>0).astype(float)
    n=len(c); linear,logit,bayes,online=(np.zeros(n) for _ in range(4)); w=np.zeros(6)
    for start in range(500,n,block):
        tr_=slice(max(100,start-window),start-1); te=slice(start,start+block)
        mu,sd=X[tr_].mean(0),X[tr_].std(0)+1e-12
        A=np.c_[np.ones(len(X[tr_])),(X[tr_]-mu)/sd]; B=np.c_[np.ones(len(X[te])),(X[te]-mu)/sd]
        ridge=np.linalg.solve(A.T@A+10*np.eye(6),A.T@nxt[tr_]); linear[te]=np.sign(B@ridge)
        x=np.zeros(6)
        for _ in range(150): x-=.1*(A.T@(1/(1+np.exp(-A@x))-y[tr_])/len(A)+.01*x)
        logit[te]=np.sign(B@x)
        up=y[tr_]==1
        if up.sum()>10 and (~up).sum()>10:   # Gaussian naive Bayes
            def score(mask):
                m,s=A[mask,1:].mean(0),A[mask,1:].std(0)+1e-6
                return np.log(mask.mean())-(np.log(s)+.5*((B[:,1:]-m)/s)**2).sum(1)
            bayes[te]=np.where(score(up)>score(~up),1,-1)
    scale=pd.DataFrame(X).expanding(50).std().fillna(1).to_numpy()+1e-12
    for t in range(100,n):   # learn from the bar just finished, then predict the next
        a=np.r_[1,np.clip(X[t-1]/scale[t-1],-5,5)]; w+=.01*(y[t-1]-1/(1+np.exp(-a@w)))*a-.0001*w
        online[t]=np.sign(np.r_[1,np.clip(X[t]/scale[t],-5,5)]@w)
    out={("Model","Linear regression"):linear,("Model","Logistic regression"):logit,
         ("Model","Bayesian (naive Bayes)"):bayes,("Model","Online learning"):online}
    out[("Model","Ensemble vote")]=np.sign(sum(out.values()))
    return {k:pd.Series(v,c.index) for k,v in out.items()}

def evaluate(d,cost_bps=2.0):
    """-> (table rows, {name: position}). Ranked on the first 70% of bars; the last 30% is shown beside it."""
    found={}; failed=[]
    groups=[price,models]
    if len(d)>2 and d.index.to_series().diff().median()<pd.Timedelta("4h"): groups.append(sessions)
    for group in groups:
        try: found.update(group(d))
        except Exception as e: failed.append((f"{group.__name__} failed: {e}","","","","",""))
    ret=d.close.pct_change().fillna(0); cut=int(len(d)*.7); rows=[]; signals={}
    for (family,name),sig in found.items():
        pos=sig.shift().fillna(0)
        net=(pos*ret-pos.diff().abs().fillna(0)*backtest.cost_per_side(d,cost_bps)/1e4); earlier=(1+net.iloc[:cut]).prod()-1
        eq=(1+net.iloc[cut:]).cumprod()
        total=eq.iloc[-1]-1
        rows.append((earlier,(name,family,{1:"Buy",0:"Flat",-1:"Sell"}[int(sig.iloc[-1])],f"{earlier:.2%}",f"{total:.2%}",
                     f"{(eq/eq.cummax().clip(lower=1)-1).min():.2%}")))
        signals["Strategy: "+name]=sig
    return [r for _,r in sorted(rows,key=lambda r:-r[0])]+failed,signals

SIZING=["Full size","Volatility target (GARCH)","Half Kelly","Drawdown control"]

def size(d,sig,method):
    """Scale a position between 0 and 1 using only information up to each bar."""
    if method=="Full size": return sig
    ret=d.close.pct_change().fillna(0); net=sig.shift().fillna(0)*ret
    if method=="Volatility target (GARCH)":
        long=ret.expanding(50).var().to_numpy(); r=ret.to_numpy(); v=np.copy(long)   # no backfill: that used later bars
        for t in range(1,len(r)):
            if np.isfinite(long[t]): v[t]=.02*long[t]+.08*r[t]**2+.90*(v[t-1] if np.isfinite(v[t-1]) else long[t])
        k=pd.Series(np.sqrt(long/v),d.index).fillna(1)   # smaller when forecast volatility is above normal
    elif method=="Half Kelly": k=.5*div(net.rolling(250).mean(),net.rolling(250).var())
    else:
        eq=(1+net).cumprod(); k=pd.Series(np.where(eq/eq.cummax()-1<-.1,.5,1.),d.index)
    return sig*k.clip(0,1).fillna(0)
