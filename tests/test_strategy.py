import numpy as np, pandas as pd, data, backtest
from indicators import all_mt5
from patterns import patterns

def test_matches_follow_bt():
    for seed in (1,2,3):
        d=data.demo(1200,seed); d["spread"]=0.3; got=[]
        atr=all_mt5(d)["Oscillators","Average True Range"]["atr"].to_numpy()
        def stat(R): got.append(R); return dict(n=len(R),win=0,pf=0,final=0)
        src=open("reference/follow_bt.py").read().replace('exec(open("search_bt.py").read().split("rows=[]")[0])','')
        exec(src,dict(DATA={"x":d},signals=lambda d:(None,atr),stat=stat,print=lambda *a:None))
        assert len(got[2])>5 and np.allclose(backtest.trend_follow(d)[2],got[2])
def test_patterns_no_lookahead():
    d=data.demo(600)
    for (_,a),(_,b) in zip(patterns(d).values(),patterns(d.iloc[:400]).values()):
        pd.testing.assert_series_equal(a.iloc[:400],b)
def test_engulfing():
    d=data.demo(30); d.iloc[-2,:4]=[10,10.5,8.5,9]; d.iloc[-1,:4]=[8.8,11,8.7,10.5]
    assert patterns(d)["Bullish engulfing"][1].iloc[-1]
