"""All 38 MT5 terminal indicators, computed from OHLCV (the Python MT5 package has none)."""
import numpy as np, pandas as pd

def sma(s,n): return s.rolling(n).mean()
def ema(s,n): return s.ewm(span=n,adjust=False,min_periods=n).mean()
def smma(s,n): return s.ewm(alpha=1/n,adjust=False,min_periods=n).mean()
def lwma(s,n):
    w=np.arange(1,n+1); return s.rolling(n).apply(lambda x:x@w/w.sum(),raw=True)
def div(a,b): return a/b.replace(0,np.nan)
def tr(d):
    p=d.close.shift(); return pd.concat([d.high-d.low,(d.high-p).abs(),(d.low-p).abs()],axis=1).max(axis=1)
def rsi(c,n=14):
    x=c.diff(); u=smma(x.clip(lower=0),n); v=smma(-x.clip(upper=0),n); return 100*u/(u+v).replace(0,np.nan)
def adx(d,n=14,f=ema):
    up,dn=d.high.diff(),-d.low.diff()
    p=up.where((up>dn)&(up>0),0.); m=dn.where((dn>up)&(dn>0),0.)
    if f is smma: a=smma(tr(d),n); pdi,mdi=100*div(smma(p,n),a),100*div(smma(m,n),a)
    else: pdi,mdi=f(100*div(p,tr(d)),n),f(100*div(m,tr(d)),n)
    return f(100*div((pdi-mdi).abs(),pdi+mdi),n),pdi,mdi
def stoch(h,l,c,k=5,d=3,slow=3):
    lo,hi=l.rolling(k).min(),h.rolling(k).max()
    K=100*div((c-lo).rolling(slow).sum(),(hi-lo).rolling(slow).sum()); return K,sma(K,d)
def adaptive(c,alpha):
    out=np.full(len(c),np.nan); prev=None
    for i,(x,a) in enumerate(zip(c.values,alpha.values)):
        if np.isnan(a): continue
        prev=c.values[i-1] if prev is None else prev
        prev=out[i]=a*x+(1-a)*prev
    return pd.Series(out,c.index)
def sar(d,step=.02,mx=.2):
    h,l=d.high.values,d.low.values; out=np.full(len(h),np.nan)
    up,af,ep,s=True,step,h[0],l[0]
    for i in range(1,len(h)):
        s+=af*(ep-s)
        s=min(s,l[i-1],l[max(i-2,0)]) if up else max(s,h[i-1],h[max(i-2,0)])
        if (up and l[i]<s) or (not up and h[i]>s):
            up,s,af=not up,ep,step; ep=h[i] if up else l[i]
        elif (up and h[i]>ep) or (not up and l[i]<ep):
            ep=h[i] if up else l[i]; af=min(af+step,mx)
        out[i]=s
    return pd.Series(out,d.index)

def all_mt5(d):
    """{(group, name): {line: Series}} using MT5 default periods."""
    o,h,l,c,v=d.open,d.high,d.low,d.close,d.volume.astype(float)
    med,tp=(h+l)/2,(h+l+c)/3; rng=h-l
    T,O,V,B="Trend","Oscillators","Volumes","Bill Williams"; r={}
    def add(g,name,**lines): r[g,name]=lines
    er=div((c-c.shift(9)).abs(),c.diff().abs().rolling(9).sum())
    add(T,"Adaptive Moving Average",ama=adaptive(c,(er*(2/3-2/31)+2/31)**2))
    for name,f in (("Average Directional Movement Index",ema),("ADX Wilder",smma)):
        a,p,m=adx(d,14,f); add(T,name,adx=a,plus_di=p,minus_di=m)
    mid,sd=sma(c,20),c.rolling(20).std(ddof=0)
    add(T,"Bollinger Bands",upper=mid+2*sd,middle=mid,lower=mid-2*sd)
    e1=ema(c,14);e2=ema(e1,14);e3=ema(e2,14)
    add(T,"Double Exponential Moving Average",dema=2*e1-e2)
    add(T,"Envelopes",upper=sma(c,14)*1.001,lower=sma(c,14)*.999)
    n=14; h1=(h.rolling(n).max()-l.rolling(n).min())/n
    h2=h1.shift(n); h3=(h.rolling(2*n).max()-l.rolling(2*n).min())/(2*n)
    dim=(np.log(h1+h2)-np.log(h3))/np.log(2)
    add(T,"Fractal Adaptive Moving Average",frama=adaptive(c,np.exp(-4.6*(dim-1)).clip(.01,1)))
    add(T,"Ichimoku Kinko Hyo",**ichimoku(d))
    add(T,"Moving Average",sma=sma(c,14))
    add(T,"Parabolic SAR",sar=sar(d))
    add(T,"Standard Deviation",stddev=c.rolling(20).std(ddof=0))
    add(T,"Triple Exponential Moving Average",tema=3*e1-3*e2+e3)
    x=c.diff(); up=x.clip(lower=0).rolling(9).sum(); dn=(-x.clip(upper=0)).rolling(9).sum()
    add(T,"Variable Index Dynamic Average",vidya=adaptive(c,2/13*div(up-dn,up+dn).abs()))
    add(O,"Average True Range",atr=sma(tr(d),14))
    add(O,"Bears Power",bears=l-ema(c,13)); add(O,"Bulls Power",bulls=h-ema(c,13))
    ad=(div((c-l)-(h-c),rng).fillna(0)*v).cumsum()
    add(O,"Chaikin Oscillator",chaikin=ema(ad,3)-ema(ad,10))
    md=tp.rolling(14).apply(lambda a:np.abs(a-a.mean()).mean(),raw=True)
    add(O,"Commodity Channel Index",cci=div(tp-sma(tp,14),.015*md))
    hi,lo=sma(h.diff().clip(lower=0),14),sma((-l.diff()).clip(lower=0),14)
    add(O,"DeMarker",demarker=div(hi,hi+lo))
    add(O,"Force Index",force=sma(c,13).diff()*v)
    macd=ema(c,12)-ema(c,26); add(O,"MACD",macd=macd,signal=sma(macd,9))
    add(O,"Momentum",momentum=100*c/c.shift(14))
    add(O,"Moving Average of Oscillator",osma=macd-sma(macd,9))
    add(O,"Relative Strength Index",rsi=rsi(c))
    def sw(s): return (s+2*s.shift()+2*s.shift(2)+s.shift(3))/6
    rvi=div(sw(c-o).rolling(10).sum(),sw(rng).rolling(10).sum())
    add(O,"Relative Vigor Index",rvi=rvi,signal=sw(rvi))
    k,kd=stoch(h,l,c); add(O,"Stochastic Oscillator",k=k,d=kd)
    t=ema(ema(ema(c,14),14),14); add(O,"Triple Exponential Average",trix=t.pct_change())
    add(O,"Williams Percent Range",wpr=-100*div(h.rolling(14).max()-c,h.rolling(14).max()-l.rolling(14).min()))
    add(V,"Accumulation/Distribution",ad=ad)
    flow=tp*v; pos=flow.where(tp.diff()>0,0).rolling(14).sum(); neg=flow.where(tp.diff()<0,0).rolling(14).sum()
    add(V,"Money Flow Index",mfi=100*div(pos,pos+neg))
    add(V,"On Balance Volume",obv=(np.sign(c.diff()).fillna(0)*v).cumsum())
    add(V,"Volumes",volume=v)
    ao=sma(med,5)-sma(med,34)
    add(B,"Accelerator Oscillator",ac=ao-sma(ao,5))
    jaw,teeth,lips=smma(med,13).shift(8),smma(med,8).shift(5),smma(med,5).shift(3)
    add(B,"Alligator",jaw=jaw,teeth=teeth,lips=lips)
    add(B,"Awesome Oscillator",ao=ao)
    # Fractals are marked on the middle bar, so they are only known 2 bars later.
    add(B,"Fractals",up=h.where(h==h.rolling(5,center=True).max()),down=l.where(l==l.rolling(5,center=True).min()))
    add(B,"Gator Oscillator",upper=(jaw-teeth).abs(),lower=-(teeth-lips).abs())
    add(B,"Market Facilitation Index",bwmfi=div(rng,v))
    return r

def ichimoku(d):
    mid=lambda n:(d.high.rolling(n).max()+d.low.rolling(n).min())/2
    t,k=mid(9),mid(26)
    return dict(tenkan=t,kijun=k,senkou_a=((t+k)/2).shift(26),senkou_b=mid(52).shift(26),chikou=d.close.shift(-26))
