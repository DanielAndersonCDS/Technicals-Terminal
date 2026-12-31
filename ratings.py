"""TradingView-style Buy/Neutral/Sell votes. Every vote is a full Series (+1/0/-1) so it can be backtested."""
import numpy as np, pandas as pd
from indicators import *

def vote(buy,sell): return pd.Series(np.where(buy,1,np.where(sell,-1,0)),buy.index)

def ratings(d):
    """-> (oscillators, moving_averages), each a list of (name, value Series, vote Series)."""
    h,l,c,v=d.high,d.low,d.close,d.volume.astype(float)
    up=lambda s:s>s.shift(); dn=lambda s:s<s.shift()
    osc=[]; add=lambda n,x,b,s:osc.append((n,x,vote(b,s)))
    r=rsi(c); add("Relative Strength Index (14)",r,(r<30)&up(r),(r>70)&dn(r))
    k,kd=stoch(h,l,c,14,3,3); add("Stochastic %K (14, 3, 3)",k,(k<20)&(kd<20)&(k>kd),(k>80)&(kd>80)&(k<kd))
    tp=(h+l+c)/3; md=tp.rolling(20).apply(lambda a:np.abs(a-a.mean()).mean(),raw=True)
    cci=div(tp-sma(tp,20),.015*md); add("Commodity Channel Index (20)",cci,(cci<-100)&up(cci),(cci>100)&dn(cci))
    a,p,m=adx(d,14,smma); add("Average Directional Index (14)",a,(a>20)&up(a)&(p>m),(a>20)&up(a)&(p<m))
    med=(h+l)/2; ao=sma(med,5)-sma(med,34); a1,a2=ao.shift(),ao.shift(2)
    add("Awesome Oscillator",ao,((ao>0)&(a1<=0))|((ao>0)&(ao>a1)&(a1<a2)),((ao<0)&(a1>=0))|((ao<0)&(ao<a1)&(a1>a2)))
    mom=c-c.shift(10); add("Momentum (10)",mom,up(mom),dn(mom))
    macd=ema(c,12)-ema(c,26); sig=ema(macd,9); add("MACD Level (12, 26)",macd,macd>sig,macd<sig)
    trend=ema(c,50); rs=rsi(c); sk,sd=stoch(rs,rs,rs,14,3,3)
    add("Stochastic RSI Fast (3, 3, 14, 14)",sk,(c<trend)&(sk<20)&(sd<20)&(sk>sd),(c>trend)&(sk>80)&(sd>80)&(sk<sd))
    w=-100*div(h.rolling(14).max()-c,h.rolling(14).max()-l.rolling(14).min())
    add("Williams Percent Range (14)",w,(w<-80)&up(w),(w>-20)&dn(w))
    bull,bear=h-ema(c,13),l-ema(c,13)
    add("Bull Bear Power",bull+bear,(c>trend)&(bear<0)&up(bear),(c<trend)&(bull>0)&dn(bull))
    bp=c-np.minimum(l,c.shift()); rng=tr(d)
    avg=lambda n:div(bp.rolling(n).sum(),rng.rolling(n).sum())
    uo=100*(4*avg(7)+2*avg(14)+avg(28))/7; add("Ultimate Oscillator (7, 14, 28)",uo,uo>70,uo<30)
    mas=[]; ma=lambda n,x:mas.append((n,x,vote(c>x,c<x)))
    for n in (10,20,30,50,100,200):
        ma(f"Exponential Moving Average ({n})",ema(c,n)); ma(f"Simple Moving Average ({n})",sma(c,n))
    i=ichimoku(d); t,k,sa,sb=i["tenkan"],i["kijun"],i["senkou_a"],i["senkou_b"]
    mas.append(("Ichimoku Base Line (9, 26, 52, 26)",k,vote((sa>sb)&(c>sa)&(t>k)&(c>k),(sa<sb)&(c<sa)&(t<k)&(c<k))))
    ma("Volume Weighted Moving Average (20)",div((c*v).rolling(20).sum(),v.rolling(20).sum()))
    ma("Hull Moving Average (9)",lwma(2*lwma(c,4)-lwma(c,9),3))
    return osc,mas

def tally(votes):
    """(sell, neutral, buy, label). The neutral-majority rule is fitted to TradingView's display."""
    s,n,b=(sum(x==k for x in votes) for k in (-1,0,1))
    x=(b-s)/max(len(votes),1)
    if n>b+s: label="Neutral"
    else: label="Strong sell" if x<-.5 else "Sell" if x<-.1 else "Neutral" if x<=.1 else "Buy" if x<=.5 else "Strong buy"
    return s,n,b,label
