import numpy as np, pandas as pd
exec(open("search_bt.py").read().split("rows=[]")[0])
for name, d in DATA.items():
    c,h,l = d.close,d.high,d.low
    f = c.ewm(span=20,adjust=False).mean(); s = c.ewm(span=50,adjust=False).mean()
    sig = np.where((c<l.rolling(10).min().shift())&(f<s),-1,np.where((c>h.rolling(10).max().shift())&(f>s),1,0))
    _, atr = signals(d)
    O,H,L,S = (d[k].to_numpy() for k in ("open","high","low","spread"))
    cut = int(len(d)*.6)
    for label, lo, hi in (("first 60%",200,cut), ("last 40%",cut,len(d)), ("full",200,len(d))):
        R, free = [], -1
        for i in range(max(lo,200), hi-1):
            side = sig[i]; e_i = i+1
            if not side or e_i <= free: continue
            e = O[e_i]+(S[e_i] if side>0 else 0); risk = 2*atr[i]; stop = e-side*risk; best = O[e_i]
            for k in range(e_i, hi):
                add = S[k] if side<0 else 0
                if k > e_i:
                    best = max(best,H[k-1]) if side>0 else min(best,L[k-1])
                    stop = max(stop,best-3*atr[k-1]) if side>0 else min(stop,best+3*atr[k-1])
                if (L[k]+add <= stop) if side>0 else (H[k]+add >= stop):
                    px = stop if side*(O[k]+add-stop)>0 else O[k]+add
                    R.append(side*(px-e)/risk); free = k; break
            else: break
        R = np.array(R); eq = np.r_[1,np.cumprod(1+.02*R)]; st = stat(R)
        print(f"{name} {label}: n={st['n']} win={st['win']:.0%} PF={st['pf']:.2f} final={st['final']:.0f} dd={(1-eq/np.maximum.accumulate(eq)).max():.0%}")
