import time, types, numpy as np, data, grace, live, analysis

class FakeMT5:
    TIMEFRAME_H1=1
    def __init__(s,n=700):
        d=data.demo(n); s.r=np.zeros(n,dtype=[(k,"f8") for k in ("time","open","high","low","close","tick_volume","spread","real_volume")])
        s.r["time"]=np.arange(n)*3600
        for k in ("open","high","low","close"): s.r[k]=d[k]
        s.r["tick_volume"]=d.volume; s.n=n-5
    def initialize(s): return True
    def shutdown(s): pass
    def symbol_select(s,*a): return True
    def symbol_info(s,_): return types.SimpleNamespace(point=.01)
    def symbol_info_tick(s,_): c=s.r["close"][s.n-1]; return types.SimpleNamespace(bid=c,ask=c+.1)
    def copy_rates_from_pos(s,sym,tf,start,count): return s.r[:s.n][-count:].copy()
    def last_error(s): return "fake"

def wait(f):
    end=time.time()+30
    while not f():
        assert time.time()<end; time.sleep(.01)

def test_feed_updates_and_engine_relearns():
    m=FakeMT5(); feed=live.Feed("X","1H",mt5=m); engine=live.Engine(feed); feed.start(); engine.start()
    try:
        wait(lambda:engine.seq==1); base=engine.result[0]
        m.r["close"][m.n-1]+=1; wait(lambda:engine.seq==2)        # same bar, new price
        assert engine.result[0] is base and feed.d.close.iloc[-1]==m.r["close"][m.n-1]
        m.n+=1; wait(lambda:engine.seq==3)                          # new bar
        assert engine.result[0] is not base and len(feed.d)==m.n
        assert feed.rate==0 or feed.rate<=101
        m.n+=4; wait(lambda:len(feed.d)==m.n)                       # gap: full reload
    finally:
        engine.stop.set(); feed.stop.set(); engine.join(5); feed.join(5)

def signal_data(seed=1,n=3000):
    g=np.random.default_rng(seed); X=g.choice([-1,0,1],(n,6)).astype(float)
    y=(g.random(n)<grace.sigmoid(1.2*X[:,0])).astype(float); return X,y

def test_grace_weights_the_useful_indicator():
    X,y=signal_data(); x,_=grace.train(X,y)
    assert x[1]>.8 and x[2:].max()<.25 and x[1:].min()>=0

def test_compression_matches_uncompressed():
    X,y=signal_data(); a,m=grace.train(X,y,top=1.0); b,_=grace.train(X,y,top=.3)
    assert np.allclose(m,0) and np.abs(a-b).max()<.2

def test_no_edge_on_noise_and_no_lookahead():
    d=data.demo(1500); base=analysis.full(d); m=base["model"]
    assert not m["test"]["edge"]
    changed=d.copy(); changed.iloc[-50:,3]*=1.5
    assert analysis.full(changed)["model"]["signal"].iloc[:-60].equals(m["signal"].iloc[:-60])

def test_labels():
    assert [grace.label(p) for p in (.7,.55,.5,.45,.3)]==["Strong buy","Buy","Neutral","Sell","Strong sell"]

def test_ui_live(monkeypatch):
    import sys, os
    os.environ["QT_QPA_PLATFORM"]="offscreen"
    from PySide6.QtWidgets import QApplication
    import app
    monkeypatch.setitem(sys.modules,"MetaTrader5",FakeMT5())
    q=QApplication.instance() or QApplication([]); w=app.Main(); w.tf.setCurrentText("1H"); w.load()
    def ready(): q.processEvents(); return w.weights.rowCount()>0
    wait(ready); assert w.oos.y and w.osc.rowCount()==11 and "Higher" in w.verdict.text()
    w.test(); assert w.stats.rowCount()>0
    w.close(); assert w.feed is None

def test_bot_runs_in_paper_mode_through_the_app(monkeypatch):
    import sys
    from PySide6.QtWidgets import QApplication
    import app
    m=FakeMT5(); m.account_info=lambda:types.SimpleNamespace(equity=540,margin_free=540,currency="USC")
    m.positions_get=lambda **k:[]
    monkeypatch.setitem(sys.modules,"MetaTrader5",m)
    q=QApplication.instance() or QApplication([]); w=app.Main(); w.tf.setCurrentText("1H"); w.load()
    def ready(f): return lambda:(q.processEvents(),f())[1]
    wait(ready(lambda:w.base is not None))
    for i,box in enumerate(w.bot.picks): box.setCurrentIndex(i+2)
    w.bot.start(); assert w.bot.trader and not w.bot.trader.live
    m.n+=1; wait(ready(lambda:"Majority" in w.bot.log.toPlainText() or "PAPER " in w.bot.log.toPlainText()))
    w.load(); assert w.bot.trader is None; w.close()
