import pandas as pd, trades

def bars(last):
    rows=[(100,101,99,100)]*20+[last]+[(100,101,99,100)]*3
    d=pd.DataFrame(rows,columns=["open","high","low","close"],index=pd.date_range("2026-01-01",periods=len(rows),freq="h"))
    s=pd.Series(0,d.index); s.iloc[19:]=1; return d,s   # ATR 2, so stop 96 and target 108

def one(last):
    d,s=bars(last); _,_,log=trades.run(d,s,cost_bps=0); assert len(log)==1   # no re-entry on the same signal
    return log[0][7],log[0][8]

def test_exits():
    assert one((100,109,99,108))==("Target",2)
    assert one((100,101,95,96))==("Stop",-1)
    assert one((100,109,95,100))==("Stop",-1)          # both touched: stop first
    assert one((100,101,99,100))==("End of test",0)

def test_costs_and_spread_reduce_result():
    d,s=bars((100,109,99,108)); d["spread"]=.5
    assert trades.run(d,s,cost_bps=5)[2][0][8]<2
