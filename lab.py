"""Astrology comparison, Monte Carlo and walk-forward. Uses the Backtest tab's period, cost and short setting."""
import numpy as np, pandas as pd
from PySide6.QtWidgets import *
import extra, backtest

MERCURY,SUN,LOGIT="Mercury retrograde (sell)","Sun element (fire, air buy)","Strategy: Logistic regression"

def returns(sig,ret,cost,short):
    """Same convention as backtest.run: signal at a close, held over the next bar."""
    pos=np.r_[0,sig[:-1]]
    if not short: pos=np.clip(pos,0,None)
    return pos*ret-np.abs(np.diff(pos,prepend=0))*cost/1e4
def total(x): return np.prod(1+x)-1
def drawdown(x):
    eq=np.cumprod(1+x); return (eq/np.maximum(np.maximum.accumulate(eq),1)-1).min()

def astrology(signals,a,b,ret,cost,short,runs=500,seed=0):
    """-> rows. Random versions slide the astrology signals in time, keeping their shape but not their dates."""
    m,s,l=(np.asarray(signals[n],float)[a:b] for n in (MERCURY,SUN,LOGIT))
    vote=lambda rule,*x:extra.combine([pd.Series(v) for v in x],rule).to_numpy(float)
    tests=[("Mercury (direct buy, retrograde sell)",[m],lambda x:x[0]),
           ("Mercury retrograde only (else flat)",[np.minimum(m,0)],lambda x:x[0]),
           ("Sun element alone",[s],lambda x:x[0]),
           ("Mercury + Sun (all agree)",[m,s],lambda x:vote("All agree",*x)),
           ("Mercury + Sun + logistic (majority)",[m,s],lambda x:vote("Majority",*x,l))]
    r=ret[a:b]; cost=np.broadcast_to(cost,len(ret))[a:b]; n=len(r); g=np.random.default_rng(seed); out=[]
    def row(name,sig,rank="—",p="—"):
        x=returns(sig,r,cost,short); out.append((name,f"{total(x):.2%}",f"{drawdown(x):.2%}",rank,p))
    for name,astro,make in tests:
        real=total(returns(make(astro),r,cost,short))
        fake=np.array([total(returns(make([np.roll(x,g.integers(n//10,n-n//10)) for x in astro]),r,cost,short)) for _ in range(runs)])
        row(name,make(astro),f"{(real>fake).mean():.0%}",f"{(1+(fake>=real).sum())/(1+runs):.3f}")
    row("Logistic regression alone (no astrology)",l); row("Always buy",np.ones(n))
    return out

def monte_carlo(trade_returns,runs=5000,seed=0):
    """Resample trades with replacement."""
    x=np.random.default_rng(seed).choice(trade_returns,(runs,len(trade_returns)))
    eq=np.cumprod(1+x,axis=1); end=eq[:,-1]-1
    dd=(eq/np.maximum(np.maximum.accumulate(eq,axis=1),1)-1).min(axis=1)
    q=lambda v,p:f"{np.percentile(v,p):.2%}"
    return [("Trades per run",str(len(trade_returns))),("Median return",q(end,50)),("Bad case return (5th percentile)",q(end,5)),
            ("Good case return (95th percentile)",q(end,95)),("Median worst drawdown",q(dd,50)),
            ("Bad case drawdown (1 run in 20 is deeper)",q(dd,5)),("Chance of ending with a loss",f"{(end<0).mean():.1%}"),
            ("Chance of a drawdown beyond 20%",f"{(dd<-.2).mean():.1%}")]

def walk_forward(signals,index,a,b,ret,cost,short,folds=10):
    """Choose the best signal on the previous 4 blocks (by mean / deviation), trade the next block with it."""
    block=(b-a)//(folds+4)
    if block<50: raise ValueError("Walk-forward needs at least 700 bars in the period")
    pool={n:np.asarray(v,float)[a:b] for n,v in signals.items() if v is not None and n!="Backtest combination"}
    r=ret[a:b]; cost=np.broadcast_to(cost,len(ret))[a:b]; past={n:returns(v,r,cost,short) for n,v in pool.items()}
    chosen=np.zeros(len(r)); picks=[]; start=4*block
    for f in range(folds):
        tr=slice(start-4*block,start); end=len(r) if f==folds-1 else start+block
        best=max(past,key=lambda n:past[n][tr].mean()/(past[n][tr].std()+1e-12))
        chosen[start:end]=pool[best][start:end]; picks.append((start,end,best,total(past[best][tr]))); start=end
    # one stitched position, so switching between signals is charged too
    first=4*block; x=returns(chosen[first-1:],r[first-1:],cost[first-1:],short)[1:]
    day=lambda i:f"{index[a+i]:%d/%m/%Y}"
    rows=[(best,f"{day(s)} to {day(e-1)}",f"{train:.2%}",f"{total(x[s-first:e-first]):.2%}") for s,e,best,train in picks]
    return rows,total(x),drawdown(x),total(r[first:]),len(pool)

class Lab(QWidget):
    def __init__(s,main,table,fill):
        super().__init__(); s.main,s.fill=main,fill; v=QVBoxLayout(s); row=QHBoxLayout(); v.addLayout(row)
        for label,f in (("Compare astrology",s.astro),("Monte Carlo",s.carlo),("Walk-forward",s.walk)):
            b=QPushButton(label); b.clicked.connect(lambda *_,f=f:s.run(f)); row.addWidget(b)
        row.addStretch(); s.note=QLabel("Choose the period and cost in the Backtest tab, then press a button."); s.note.setWordWrap(True)
        v.addWidget(s.note); s.make=table; s.out=table([""]); v.addWidget(s.out,1)
    def show_table(s,heads,rows):
        s.out.setRowCount(0); s.out.setColumnCount(len(heads)); s.out.setHorizontalHeaderLabels(heads); s.fill(s.out,rows)
        for i in range(1,len(heads)): s.out.horizontalHeader().setSectionResizeMode(i,QHeaderView.ResizeToContents)
    def clear(s): s.out.setRowCount(0); s.note.setText("Choose the period and cost in the Backtest tab, then press a button.")
    def run(s,f):
        s.out.setRowCount(0)
        if s.main.d is None: s.note.setText("Load data first"); return
        try: f()
        except (ValueError,KeyError) as e: s.note.setText(f"Cannot run: {e}")
    def setting(s):
        w=s.main; a,b=w.period.bounds()
        if b-a<100: raise ValueError("pick a period with at least 100 bars")
        return a,b,w.d.close.pct_change().fillna(0).to_numpy(),backtest.cost_per_side(w.d,w.cost.value()).to_numpy(),w.short.isChecked()
    def astro(s):
        a,b,ret,cost,short=s.setting(); sig=s.main.signals; rows=astrology(sig,a,b,ret,cost,short)
        m=np.asarray(sig[MERCURY])[a:b]; spells=int(m[0]<0)+int(((m[1:]<0)&(m[:-1]>0)).sum())
        s.show_table(["Strategy","Return","Max drawdown","Beats shifted copies","p-value"],rows)
        s.note.setText(f"Full position, no stops, same cost for all. This period holds {spells} Mercury retrograde spell(s); "
            "few spells means weak evidence. With 5 tests, treat only a p-value below 0.01 as interesting. "
            "The logistic vote is kept in its real dates; only astrology is shifted.")
    def carlo(s):
        w=s.main
        if len(w.log)<30: raise ValueError("first run a backtest with \"Use stop and target\" ticked that makes at least 30 trades")
        s.show_table(["Measure","Result"],monte_carlo(np.array([t[-2] for t in w.log])*w.log_risk/100))
        s.note.setText("5,000 reshuffles, with repeats, of your last stop and target backtest. It shows how much luck in trade "
            "order and selection matters. It assumes trades are independent and does not show that an edge exists.")
    def walk(s):
        a,b,ret,cost,short=s.setting(); rows,gain,dd,hold,n=walk_forward(s.main.signals,s.main.d.index,a,b,ret,cost,short)
        s.show_table(["Chosen signal","Traded on","Return when chosen","Return afterwards"],rows)
        s.note.setText(f"Unseen blocks together: {gain:.2%}, max drawdown {dd:.2%}, buy and hold {hold:.2%}. "
            f"Each time, the best of {n} signals on the 4 earlier blocks is picked. Full position, no stops.")
