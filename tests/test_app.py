import os, numpy as np, pandas as pd
os.environ["QT_QPA_PLATFORM"]="offscreen"
import data, backtest
from indicators import all_mt5, sma
from ratings import ratings, tally

D=data.demo(600)
def test_counts():
    osc,mas=ratings(D); assert (len(all_mt5(D)),len(osc),len(mas))==(38,11,15)
def test_values():
    r=all_mt5(D)
    for k,lines in r.items():
        for n,x in lines.items(): assert np.isfinite(x.dropna()).all() and x.notna().any(),(k,n)
    assert np.isclose(r["Trend","Moving Average"]["sma"].iloc[-1],D.close.iloc[-14:].mean())
def test_no_lookahead():
    for a,b in zip(sum(ratings(D),[]),sum(ratings(D.iloc[:400]),[])):
        pd.testing.assert_series_equal(a[2].iloc[:400],b[2])
def test_tally_matches_screenshot():
    assert tally([-1]+[0]*7+[1]*3)[3]=="Neutral"
    assert tally([-1]*12+[0,1])[3]=="Strong sell"
    assert tally([-1]*13+[0]*8+[1]*4)[3]=="Sell"
def test_backtest():
    long=pd.Series(1,D.index); eq,st=backtest.run(D,long,0)
    assert np.isclose(eq.iloc[-1],D.close.iloc[-1]/D.close.iloc[0])
    assert backtest.run(D,long*0)[1]["Total return"]=="0.00%"
def test_ui():
    from PySide6.QtWidgets import QApplication
    import app
    q=QApplication.instance() or QApplication([]); w=app.Main(); w.source.setCurrentText("Demo data")
    w.load(); w.strategy.setCurrentText("TrendFollow H1"); w.test(); assert w.stats.rowCount()==7; w.strategy.setCurrentText("Summary vote"); w.test(); w.toggle(); assert not w.grab().isNull() and w.stats.rowCount()==9 and w.stars.rowCount()==6 and w.osc.rowCount()==11 and w.candles.rowCount()==19
