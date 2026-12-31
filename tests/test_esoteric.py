import datetime as dt, data, esoteric
def test_known_sky():
    assert abs(esoteric.turn(esoteric.sky(dt.datetime(2024,4,8,18))[0],0))<2   # new moon (solar eclipse)
    assert esoteric.sky(dt.datetime(2024,4,10))[1] and not esoteric.sky(dt.datetime(2024,6,1))[1]
def test_no_lookahead():
    d=data.demo(300)
    for a,b in zip(esoteric.signals(d).values(),esoteric.signals(d.iloc[:200]).values()):
        assert a[1].iloc[:200].equals(b[1])
