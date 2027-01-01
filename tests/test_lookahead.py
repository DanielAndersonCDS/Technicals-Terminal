import numpy as np, data, analysis, strategies

def test_adding_future_bars_never_changes_past_signals_or_sizes():
    d=data.demo(1500); whole=analysis.full(d)["signals"]
    for n in (900,1301):
        part=analysis.full(d.iloc[:n])["signals"]
        bad=[k for k,v in part.items() if v is not None and not np.allclose(v.fillna(0),whole[k].iloc[:n].fillna(0))]
        assert not bad,(n,bad)
    sig=whole["Summary vote"]
    for method in strategies.SIZING:
        a=strategies.size(d,sig,method); 
        for n in (30,49,900):
            assert np.allclose(strategies.size(d.iloc[:n],sig.iloc[:n],method),a.iloc[:n]),(method,n)

def test_spread_is_charged_once_per_round_trip():
    import pandas as pd, backtest
    d=pd.DataFrame(dict(close=[100.]*5,spread=[.2]*5))
    assert np.isclose(backtest.cost_per_side(d,2).iloc[0]*2,4+20)
