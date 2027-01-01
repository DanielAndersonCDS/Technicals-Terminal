import numpy as np, pandas as pd, lab

def test_walk_forward_and_astrology_do_not_invent_edge():
    g=np.random.default_rng(1); n=3000; r=g.normal(0,.002,n); idx=pd.date_range("2025-01-01",periods=n,freq="h")
    block=lambda:np.repeat(g.choice([-1.,1.],n//100),100)
    sig={lab.MERCURY:block(),lab.SUN:block(),lab.LOGIT:block()}
    assert all(float(x[4])>.01 for x in lab.astrology(sig,0,n,r,0,True)[:5])
    # a signal that truly knows the next bar must rank first and be picked every time
    perfect=np.r_[np.sign(r[1:]),0]
    assert float(lab.astrology({**sig,lab.MERCURY:perfect},0,n,r,0,True)[0][4])<.01
    rows,gain,*_=lab.walk_forward({**sig,"Perfect":perfect},idx,0,n,r,0,True)
    assert len(rows)==10 and all(x[0]=="Perfect" for x in rows) and gain>0

def test_monte_carlo():
    out=dict(lab.monte_carlo(np.full(50,.01)))
    assert out["Chance of ending with a loss"]=="0.0%" and out["Median worst drawdown"]=="0.00%"
