from types import SimpleNamespace as N
import pandas as pd, pytest, bot

class M:
    TRADE_ACTION_DEAL=ORDER_TIME_GTC=ORDER_FILLING_FOK=ORDER_FILLING_IOC=ORDER_FILLING_RETURN=1
    ORDER_TYPE_BUY=POSITION_TYPE_BUY=0; ORDER_TYPE_SELL=1; TRADE_RETCODE_DONE=10009
    def __init__(s,loss=-100.,code=10009): s.sent=[]; s.open=[]; s.loss=loss; s.code=code; s.equity=540.
    def account_info(s): return N(equity=s.equity,margin_free=s.equity,currency="USC")
    def symbol_info(s,_): return N(filling_mode=1,trade_stops_level=0,point=.01,digits=2,volume_step=.01,volume_min=.01,volume_max=10)
    def symbol_info_tick(s,_): return N(bid=100.,ask=100.2)
    def positions_get(s,symbol): return s.open
    def order_calc_profit(s,*a): return s.loss
    def order_calc_margin(s,*a): return 1.
    def order_send(s,r): s.sent.append(r); return N(retcode=s.code,comment="x")
    def last_error(s): return "e"

d=pd.DataFrame(dict(open=100.,high=101.,low=99.,close=100.),index=pd.date_range("2026-01-05",periods=30,freq="h"))
def sig(before,now): x=pd.Series(0,d.index); x.iloc[-3]=before; x.iloc[-2]=now; return x
def trader(live=True): return bot.Trader("X",2,2,2,6,3,True,live,d.index[-3])

def test_live_order_sized_from_risk_and_sent_once():
    m=M(); t=trader(); t.step(m,d,sig(0,1))
    r=m.sent[0]; assert r["volume"]==.1 and r["sl"]<r["price"]<r["tp"]      # 2% of 540 = 10.8; 100 per lot
    assert t.step(m,d,sig(0,1))==[] and len(m.sent)==1

def test_refuses_oversized_old_and_paper():
    for m,t,s in ((M(-5000.),trader(),sig(0,1)),(M(),trader(),sig(1,1)),(M(),trader(False),sig(0,-1))):
        t.step(m,d,s); assert m.sent==[]

def test_closes_when_majority_changes_and_on_daily_loss():
    m=M(); m.open=[N(magic=bot.MAGIC,type=0,ticket=7,volume=.1)]
    trader().step(m,d,sig(1,0)); assert m.sent[0]["position"]==7 and m.sent[0]["type"]==1
    m.sent=[]; t=trader(); t.day=d.index[-1].date(); t.start=600; t.step(m,d,sig(0,1))
    assert t.halted and m.sent[0]["position"]==7 and len(m.sent)==1

def test_failed_order_halts():
    t=trader()
    with pytest.raises(RuntimeError): t.step(M(code=10019),d,sig(0,1))
    assert t.halted
