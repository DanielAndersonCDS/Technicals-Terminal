"""Signal combinations, the risk tab and the candlestick chart."""
import numpy as np, pandas as pd
from PySide6.QtCore import Qt, QPointF, QRectF, QDate
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import *
from indicators import ema, sma, smma, rsi, tr, stoch, adx

RULES=["All agree","Majority","Net vote"]

def combine(signals,rule):
    """1-3 position series of -1/0/+1 -> one series."""
    m=pd.concat(signals,axis=1).fillna(0); n=m.shape[1]
    if rule=="Net vote": return np.sign(m.sum(axis=1))
    need=n if rule=="All agree" else n//2+1
    return pd.Series(np.where((m>0).sum(axis=1)>=need,1,np.where((m<0).sum(axis=1)>=need,-1,0)),m.index)

def spin(value,low,high,decimals=2):
    w=QDoubleSpinBox(); w.setDecimals(decimals); w.setRange(low,high); w.setValue(value); return w

class Risk(QWidget):
    """Position size calculator. It never sends orders."""
    def __init__(s):
        super().__init__(); s.d=None; form=QFormLayout(s)
        s.balance=spin(10000,0,1e12); s.risk=spin(1,.01,100); s.mult=spin(2,.1,20); s.reward=spin(2,.1,20)
        s.contract=spin(100,.0001,1e9,4); s.side=QComboBox(); s.side.addItems(["Buy","Sell"])
        for name,w in (("Account balance",s.balance),("Risk per trade (%)",s.risk),("Stop distance (x ATR 14)",s.mult),
                       ("Target (x stop distance)",s.reward),("Contract size (units per lot)",s.contract),("Direction",s.side)):
            form.addRow(name,w)
            (w.currentTextChanged if w is s.side else w.valueChanged).connect(lambda *_:s.refresh())
        s.out=QLabel("Load data first"); s.out.setWordWrap(True); form.addRow(s.out)
    def update_data(s,d): s.d=d; s.refresh()
    def refresh(s):
        if s.d is None: s.out.setText("Load data first"); return
        price=s.d.close.iloc[-1]; atr=sma(tr(s.d),14).iloc[-1]
        if not atr>0: s.out.setText("Not enough bars for ATR"); return
        sign=1 if s.side.currentText()=="Buy" else -1; dist=s.mult.value()*atr
        budget=s.balance.value()*s.risk.value()/100; per_lot=dist*s.contract.value()
        lots=np.floor(budget/per_lot*100+1e-9)/100
        size=(f"Lots: {lots:.2f}\nLoss if stopped: {lots*per_lot:,.2f}\nPosition value: {lots*s.contract.value()*price:,.2f}"
              if lots>=.01 else f"Do not trade this size: even 0.01 lot would lose {.01*per_lot:,.2f}, above your {budget:,.2f} limit")
        left=(1-s.risk.value()/100)**10
        s.out.setText(f"Entry (last price): {price:,.3f}\nStop: {price-sign*dist:,.3f}\nTarget: {price+sign*dist*s.reward.value():,.3f}\n{size}\n"
            f"Win rate needed to break even: {1/(1+s.reward.value()):.0%} before costs\n"
            f"After 10 losses in a row: {1-left:.1%} of the account lost\n\n"
            "Assumes your account currency is the symbol's quote currency (USD for XAUUSD), and ignores spread, "
            "slippage, gaps and your broker's lot limits. Check the contract size in MT5's symbol specification.")

OVERLAYS={"EMA 20":"#ffa028","EMA 50":"#b061ff","SMA 200":"#00b8d4","Bollinger (20, 2)":"#8b93a1","Donchian (20)":"#2fbf71"}
LOWER=["None","RSI","MACD","Stochastic","ADX"]

class Candles(QWidget):
    """Wheel zooms, drag scrolls, the mouse shows a bar's prices."""
    def __init__(s):
        super().__init__(); s.d=None; s.count=150; s.back=0; s.drag=None; s.mouse=None
        s.lines={}; s.low=[]; s.marks=None; s.t=dict(text="#e6e8eb",dim="#8b93a1",line="#232932")
        s.setMinimumHeight(360); s.setMouseTracking(True)
    def set_data(s,d,show,lower,signal):
        if d is None: s.d=None; s.update(); return
        d=d.iloc[-3000:]; c=d.close; sd=c.rolling(20).std(ddof=0); mid=sma(c,20)
        every={"EMA 20":[ema(c,20)],"EMA 50":[ema(c,50)],"SMA 200":[sma(c,200)],
               "Bollinger (20, 2)":[mid+2*sd,mid,mid-2*sd],"Donchian (20)":[d.high.rolling(20).max(),d.low.rolling(20).min()]}
        s.lines={n:[x.to_numpy() for x in every[n]] for n in show}
        low=[rsi(c)] if lower=="RSI" else [ema(c,12)-ema(c,26),sma(ema(c,12)-ema(c,26),9)] if lower=="MACD" else \
            list(stoch(d.high,d.low,d.close)) if lower=="Stochastic" else [adx(d,14,smma)[0]] if lower=="ADX" else []
        s.low=[x.to_numpy() for x in low]; s.name=lower
        s.marks=None if signal is None else signal.reindex(d.index).ffill().fillna(0).to_numpy()
        s.d=d; s.update()
    def wheelEvent(s,e):
        s.count=int(np.clip(s.count*(.85 if e.angleDelta().y()>0 else 1.18),30,600)); s.update()
    def mousePressEvent(s,e): s.drag=(e.position().x(),s.back)
    def mouseReleaseEvent(s,e): s.drag=None
    def mouseMoveEvent(s,e):
        s.mouse=e.position()
        if s.drag and s.d is not None:
            step=max(1,(s.width()-70)/s.count)
            s.back=int(np.clip(s.drag[1]+(s.mouse.x()-s.drag[0])/step,0,max(0,len(s.d)-s.count)))
        s.update()
    def paintEvent(s,_):
        if s.d is None: return
        p=QPainter(s); p.setRenderHint(QPainter.Antialiasing)
        end=len(s.d)-min(s.back,max(0,len(s.d)-30)); start=max(0,end-s.count); d=s.d.iloc[start:end]; n=len(d)
        W=s.width()-70; step=W/n; top=24; low_h=s.height()*.22 if s.low else 0; H=s.height()-top-low_h-24
        O,Hi,Lo,C=(d[k].to_numpy() for k in ("open","high","low","close"))
        vals=np.concatenate([Hi,Lo]+[x[start:end] for g in s.lines.values() for x in g]); vals=vals[np.isfinite(vals)]
        mn,mx=vals.min(),vals.max(); pad=(mx-mn or 1)*.05; mn-=pad; mx+=pad
        y=lambda v:top+(mx-v)/(mx-mn)*H
        x=lambda i:(i+.5)*step
        for k in range(5):
            v=mn+(mx-mn)*k/4; p.setPen(QColor(s.t["line"])); p.drawLine(QPointF(0,y(v)),QPointF(W,y(v)))
            p.setPen(QColor(s.t["dim"])); p.drawText(QPointF(W+6,y(v)+4),f"{v:,.2f}")
        for i in range(n):
            col=QColor("#3179f5" if C[i]>=O[i] else "#f23645"); p.setPen(col)
            p.drawLine(QPointF(x(i),y(Hi[i])),QPointF(x(i),y(Lo[i])))
            p.fillRect(QRectF(x(i)-step*.35,y(max(O[i],C[i])),max(1,step*.7),max(1,abs(y(O[i])-y(C[i])))),col)
        def line(a,to_y,color):
            p.setPen(QPen(QColor(color),1.3))
            pts=[QPointF(x(i),to_y(v)) for i,v in enumerate(a[start:end]) if np.isfinite(v)]
            if len(pts)>1: p.drawPolyline(QPolygonF(pts))
        for name,group in s.lines.items():
            for a in group: line(a,y,OVERLAYS[name])
        if s.marks is not None:
            for i in range(n):
                j=start+i; m=s.marks[j]
                if m and (j==0 or s.marks[j-1]!=m):
                    p.setPen(QColor("#3179f5" if m>0 else "#f23645"))
                    p.drawText(QPointF(x(i)-5,y(Lo[i])+16 if m>0 else y(Hi[i])-6),"▲" if m>0 else "▼")
        if s.low:
            base=top+H+16; v=np.concatenate([a[start:end] for a in s.low]); v=v[np.isfinite(v)]
            if len(v):
                a0,a1=v.min(),v.max(); ly=lambda q:base+(a1-q)/((a1-a0) or 1)*(low_h-4)
                for a,col in zip(s.low,("#ffa028","#b061ff")): line(a,ly,col)
                p.setPen(QColor(s.t["dim"])); p.drawText(QPointF(4,base+10),s.name)
                p.drawText(QPointF(W+6,base+10),f"{a1:,.2f}"); p.drawText(QPointF(W+6,base+low_h-4),f"{a0:,.2f}")
        i=n-1
        if s.mouse is not None and s.mouse.x()<W:
            i=int(np.clip(s.mouse.x()//step,0,n-1)); p.setPen(QColor(s.t["dim"]))
            p.drawLine(QPointF(x(i),top),QPointF(x(i),s.height()))
        p.setPen(QColor(s.t["text"]))
        p.drawText(QPointF(4,14),f"{d.index[i]:%Y-%m-%d %H:%M}   O {O[i]:,.3f}  H {Hi[i]:,.3f}  L {Lo[i]:,.3f}  C {C[i]:,.3f}")

class Chart(QWidget):
    def __init__(s):
        super().__init__(); s.d=None; s.signals={}; v=QVBoxLayout(s); row=QHBoxLayout(); v.addLayout(row)
        s.boxes={}
        for name,col in OVERLAYS.items():
            b=QCheckBox(name); b.setChecked(name.startswith("EMA")); b.setStyleSheet(f"color:{col}")
            b.toggled.connect(lambda *_:s.redraw()); s.boxes[name]=b; row.addWidget(b)
        row.addStretch(); s.lower=QComboBox(); s.lower.addItems(LOWER); s.marks=QComboBox(); s.marks.setMinimumWidth(280); s.marks.addItem("No arrows")
        for label,w in (("Lower panel",s.lower),("Arrows",s.marks)):
            row.addWidget(QLabel(label)); row.addWidget(w); w.currentTextChanged.connect(lambda *_:s.redraw())
        s.view=Candles(); v.addWidget(s.view,1)
    def redraw(s):
        s.view.set_data(s.d,[n for n,b in s.boxes.items() if b.isChecked()],s.lower.currentText(),
                        s.signals.get(s.marks.currentText()))

PRESETS=["All data","This year","Last year","Last 12 months","Last 3 months","Last month","Custom"]

class Period(QWidget):
    """From and To dates for the backtest, both days included."""
    def __init__(s):
        super().__init__(); s.index=None; row=QHBoxLayout(s); row.setContentsMargins(0,0,0,0)
        s.preset=QComboBox(); s.preset.addItems(PRESETS); s.start,s.end=QDateEdit(),QDateEdit(); s.have=QLabel()
        for label,w in (("Period",s.preset),("From",s.start),("To",s.end)): row.addWidget(QLabel(label)); row.addWidget(w)
        for w in (s.start,s.end):
            w.setCalendarPopup(True); w.setDisplayFormat("dd/MM/yyyy"); w.setMinimumWidth(130)
            w.dateChanged.connect(lambda *_:s.preset.setCurrentText("Custom"))
        row.addWidget(s.have); row.addStretch(); s.preset.currentTextChanged.connect(lambda *_:s.apply())
    def set_data(s,index):
        s.index=index; s.have.setText(f"Loaded: {index[0]:%d/%m/%Y} to {index[-1]:%d/%m/%Y}"); s.apply()
    def apply(s):
        choice=s.preset.currentText()
        if s.index is None or choice=="Custom": return
        first,last=s.index[0],s.index[-1]; a,b=first,last
        if choice=="This year": a=pd.Timestamp(last.year,1,1,tz=last.tz)
        elif choice=="Last year": a,b=pd.Timestamp(last.year-1,1,1,tz=last.tz),pd.Timestamp(last.year-1,12,31,tz=last.tz)
        elif choice!="All data": a=last-pd.DateOffset(months={"Last 12 months":12,"Last 3 months":3,"Last month":1}[choice])
        for w,t in ((s.start,a),(s.end,b)):
            w.blockSignals(True); w.setDate(QDate(t.year,t.month,t.day)); w.blockSignals(False)
    def bounds(s):
        """-> (first row, one past the last row) of the chosen days."""
        tz=s.index.tz
        a=pd.Timestamp(s.start.date().toPython(),tz=tz); b=pd.Timestamp(s.end.date().toPython(),tz=tz)+pd.Timedelta("1D")
        return int(s.index.searchsorted(a)),int(s.index.searchsorted(b))
