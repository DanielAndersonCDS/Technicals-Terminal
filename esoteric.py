"""Experimental signals. The buy/sell rules are invented for testing, not an established system."""
import functools, numpy as np, pandas as pd, ephem

SEFIROT=["Keter","Chokhmah","Binah","Chesed","Gevurah","Tiferet","Netzach","Hod","Yesod","Malkhut"]
PILLAR=np.array([0,1,-1,1,-1,0,1,-1,0,0])  # Mercy = buy, Severity = sell, Balance = flat

def lon(body,day):
    body.compute(day); return np.degrees(ephem.Ecliptic(body,epoch=day).lon)
def turn(a,b): return (a-b+180)%360-180

@functools.lru_cache(maxsize=100000)   # live refresh asks for the same days repeatedly
def sky(day):
    day=ephem.Date(day)
    phase=(lon(ephem.Moon(),day)-lon(ephem.Sun(),day))%360
    retro=turn(lon(ephem.Mercury(),day+.5),lon(ephem.Mercury(),day-.5))<0
    element=int(lon(ephem.Sun(),day)//30)%4  # fire, earth, air, water
    gap=abs(turn(lon(ephem.Jupiter(),day),lon(ephem.Saturn(),day)))
    aspect=1 if min(abs(gap-60),abs(gap-120))<8 else -1 if min(abs(gap-90),abs(gap-180))<8 else 0
    return phase,retro,element,aspect

def signals(d):
    """{name: (reading per bar, vote per bar)}"""
    days=d.index.normalize(); cache={x:sky(x.to_pydatetime()) for x in days.unique()}
    ph,re,el,asp=map(np.array,zip(*(cache[x] for x in days)))
    day_s=np.array([x.toordinal()%10 for x in days])
    root=(d.close.astype(int).to_numpy()-1)%9  # digital root of the whole price, 1-9
    out={"Moon phase (waxing buy)":(np.where(ph<180,"Waxing","Waning"),np.where(ph<180,1,-1)),
        "Mercury retrograde (sell)":(np.where(re,"Retrograde","Direct"),np.where(re,-1,1)),
        "Sun element (fire, air buy)":(np.array(["Fire","Earth","Air","Water"])[el],np.where(el%2==0,1,-1)),
        "Jupiter-Saturn aspect":(np.select([asp>0,asp<0],["Harmonious","Tense"],"None"),asp),
        "Sefirah of the day":(np.array(SEFIROT)[day_s],PILLAR[day_s]),
        "Sefirah of the price":(np.array(SEFIROT)[root],PILLAR[root])}
    return {n:(pd.Series(a,d.index),pd.Series(b,d.index)) for n,(a,b) in out.items()}
