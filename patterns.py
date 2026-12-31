"""Candlestick patterns, marked on the bar that completes them."""
from indicators import sma

def patterns(d):
    """{name: (bias +1/0/-1, boolean Series)}"""
    o,h,l,c=d.open,d.high,d.low,d.close
    body=(c-o).abs(); rng=h-l; up=c>o; dn=c<o
    top=h-o.where(o>c,c); bot=o.where(o<c,c)-l
    avg=sma(body,10).shift(); big=body>avg; small=body<avg*.5
    was_up=c.shift()>sma(c,10).shift(); was_dn=c.shift()<sma(c,10).shift()
    o1,c1,o2,c2=o.shift(),c.shift(),o.shift(2),c.shift(2)
    up1,dn1=up.shift(fill_value=False),dn.shift(fill_value=False)
    big1=big.shift(fill_value=False); big2=big.shift(2,fill_value=False)
    low_tail=(bot>=2*body)&(top<=body)&(body>0); high_tail=(top>=2*body)&(bot<=body)&(body>0)
    p={"Doji":(0,(body<=.1*rng)&(rng>0)),
       "Hammer":(1,low_tail&was_dn), "Hanging man":(-1,low_tail&was_up),
       "Inverted hammer":(1,high_tail&was_dn), "Shooting star":(-1,high_tail&was_up),
       "Bullish marubozu":(1,up&big&(body>=.95*rng)), "Bearish marubozu":(-1,dn&big&(body>=.95*rng)),
       "Bullish engulfing":(1,up&dn1&(o<=c1)&(c>=o1)&(body>(o1-c1))),
       "Bearish engulfing":(-1,dn&up1&(o>=c1)&(c<=o1)&(body>(c1-o1))),
       "Bullish harami":(1,up&dn1&big1&(o>c1)&(c<o1)), "Bearish harami":(-1,dn&up1&big1&(o<c1)&(c>o1)),
       "Piercing line":(1,up&dn1&big1&(o<c1)&(c>(o1+c1)/2)&(c<o1)),
       "Dark cloud cover":(-1,dn&up1&big1&(o>c1)&(c<(o1+c1)/2)&(c>o1)),
       "Morning star":(1,(c2<o2)&big2&small.shift(fill_value=False)&up&(c>(o2+c2)/2)&was_dn),
       "Evening star":(-1,(c2>o2)&big2&small.shift(fill_value=False)&dn&(c<(o2+c2)/2)),
       "Three white soldiers":(1,up&up1&(c2>o2)&(c>c1)&(c1>c2)&big&big1),
       "Three black crows":(-1,dn&dn1&(c2<o2)&(c<c1)&(c1<c2)&big&big1),
       "Tweezer bottom":(1,up&dn1&((l-l.shift()).abs()<=.05*sma(rng,10))&was_dn),
       "Tweezer top":(-1,dn&up1&((h-h.shift()).abs()<=.05*sma(rng,10))&was_up)}
    return p
