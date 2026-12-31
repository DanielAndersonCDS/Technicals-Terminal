import sys, numpy as np, pandas as pd
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QFont
from PySide6.QtWidgets import *
import time
from PySide6.QtCore import QTimer
import data, backtest, analysis, grace, live

THEMES={"dark":dict(bg="#000000",panel="#0d1014",line="#232932",text="#e6e8eb",dim="#8b93a1",accent="#ffa028"),
        "light":dict(bg="#ffffff",panel="#f4f5f7",line="#dde0e5",text="#12151a",dim="#667080",accent="#b35c00")}
BUY,SELL="#3179f5","#f23645"
QSS="""*{{font-family:'IBM Plex Sans','Segoe UI';font-size:13px;color:{text}}}
QWidget{{background:{bg}}}
QLineEdit,QComboBox,QPushButton,QDoubleSpinBox{{background:{panel};border:1px solid {line};padding:6px 10px}}
QPushButton:hover,QLineEdit:focus,QComboBox:focus,QPushButton:focus{{border-color:{accent}}}
QTabBar::tab{{padding:8px 16px;color:{dim};border-bottom:2px solid transparent}}
QTabBar::tab:selected{{color:{text};border-bottom-color:{accent}}}
QTabWidget::pane{{border:0;border-top:1px solid {line}}}
QHeaderView::section{{background:{bg};color:{dim};border:0;border-bottom:1px solid {line};padding:6px}}
QTableWidget{{border:0;gridline-color:{line};selection-background-color:{panel};selection-color:{text}}}"""

def table(heads):
    t=QTableWidget(0,len(heads)); t.setHorizontalHeaderLabels(heads); t.verticalHeader().hide()
    t.setShowGrid(False); t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch); return t
def fill(t,rows):
    t.setRowCount(len(rows))
    for i,row in enumerate(rows):
        for j,x in enumerate(row):
            item=t.item(i,j)
            if item is None:
                item=QTableWidgetItem(); t.setItem(i,j,item)
                if j: item.setTextAlignment(Qt.AlignRight|Qt.AlignVCenter)
            if item.text()!=x:
                item.setText(x); side=x.split()[-1].lower() if x else ""
                if side in ("buy","sell"): item.setForeground(QColor(BUY if side=="buy" else SELL))
                else: item.setData(Qt.ForegroundRole,None)

class Gauge(QWidget):
    def __init__(s,title):
        super().__init__(); s.title=title; s.t=THEMES["dark"]; s.res=(0,0,0,"Neutral"); s.setMinimumSize(230,190)
    def paintEvent(s,_):
        p=QPainter(s); p.setRenderHint(QPainter.Antialiasing)
        sell,neu,buy,label=s.res; cx,cy,r=s.width()/2,100,78
        rect=QRectF(cx-r,cy-r,2*r,2*r)
        for i,col in enumerate(["#991f29",SELL,"#8b93a1",BUY,"#1848cc"]):
            p.setPen(QPen(QColor(col),7,Qt.SolidLine,Qt.FlatCap)); p.drawArc(rect,int((180-i*36-2)*16),-32*16)
        ang=np.radians({"Strong sell":162,"Sell":126,"Neutral":90,"Buy":54,"Strong buy":18}[label])
        p.setPen(QPen(QColor(s.t["text"]),3)); p.drawLine(QPointF(cx,cy),QPointF(cx+64*np.cos(ang),cy-64*np.sin(ang)))
        def text(y,h,str_,size,col,bold=False):
            f=QFont("IBM Plex Sans"); f.setPixelSize(size); f.setBold(bold); p.setFont(f); p.setPen(QColor(col))
            p.drawText(QRectF(0,y,s.width(),h),Qt.AlignCenter,str_)
        text(108,18,s.title,13,s.t["dim"]); text(128,28,label,22,s.t["text"],True)
        text(160,20,f"Sell {sell}     Neutral {neu}     Buy {buy}",13,s.t["dim"])

class Curve(QWidget):
    def __init__(s):
        super().__init__(); s.y=[]; s.t=THEMES["dark"]; s.setMinimumHeight(240)
    def paintEvent(s,_):
        if len(s.y)<2: return
        p=QPainter(s); p.setRenderHint(QPainter.Antialiasing)
        lo,hi=min(s.y),max(s.y); W,H=s.width()-70,s.height()-20
        pt=lambda i,v:QPointF(i*W/(len(s.y)-1),10+H-(v-lo)/((hi-lo) or 1)*H)
        p.setPen(QColor(s.t["dim"])); p.drawText(int(W)+8,18,f"{hi:.2f}x"); p.drawText(int(W)+8,int(H)+10,f"{lo:.2f}x")
        p.setPen(QPen(QColor(s.t["accent"]),1.5)); p.drawPolyline(QPolygonF([pt(i,v) for i,v in enumerate(s.y)]))

class Main(QMainWindow):
    def __init__(s):
        super().__init__(); s.setWindowTitle("Technicals terminal"); s.resize(1200,820); s.d=None; s.mode="dark"
        root=QWidget(); s.setCentralWidget(root); v=QVBoxLayout(root); bar=QHBoxLayout(); v.addLayout(bar)
        s.symbol=QLineEdit("XAUUSD"); s.symbol.setMaximumWidth(140); s.symbol.returnPressed.connect(s.load)
        s.source=QComboBox(); s.source.addItems(["MT5","Demo data"])
        s.tf=QComboBox(); s.tf.addItems(data.TIMEFRAMES); s.tf.setCurrentText("1D")
        go=QPushButton("Load"); go.clicked.connect(s.load); s.theme=QPushButton(); s.theme.clicked.connect(s.toggle)
        for w in (s.symbol,s.tf,s.source,go): bar.addWidget(w)
        bar.addStretch(); s.status=QLabel(); bar.addWidget(s.status); bar.addWidget(s.theme)
        tabs=QTabWidget(); v.addWidget(tabs)
        page=QWidget(); pv=QVBoxLayout(page); g=QHBoxLayout(); pv.addLayout(g)
        s.gauges=[Gauge(n) for n in ("Oscillators","Summary","Moving averages")]
        for x in s.gauges: g.addWidget(x)
        two=QHBoxLayout(); pv.addLayout(two)
        s.osc,s.mas=table(["Oscillator","Value","Action"]),table(["Moving average","Value","Action"])
        two.addWidget(s.osc); two.addWidget(s.mas); tabs.addTab(page,"Technicals")
        s.full=table(["MT5 indicator","Group","Line","Value"]); tabs.addTab(s.full,"All MT5 indicators")
        s.candles=table(["Pattern","Bias","Bars ago","Last seen"]); tabs.addTab(s.candles,"Candlestick patterns")
        s.stars=table(["Astrology and Kabbalah (experimental)","Reading","Action"]); tabs.addTab(s.stars,"Esoteric")
        bt=QWidget(); bv=QVBoxLayout(bt); row=QHBoxLayout(); bv.addLayout(row)
        s.strategy=QComboBox(); s.cost=QDoubleSpinBox(); s.cost.setValue(2); s.cost.setSuffix(" bps per unit traded")
        s.short=QCheckBox("Allow short"); s.short.setChecked(True); run=QPushButton("Run backtest"); run.clicked.connect(s.test)
        for w in (s.strategy,s.cost,s.short,run): row.addWidget(w)
        row.addStretch(); s.curve=Curve(); bv.addWidget(s.curve,1); s.stats=table(["Measure","Result"]); bv.addWidget(s.stats,1)
        tabs.addTab(bt,"Backtest")
        gp=QWidget(); gv=QVBoxLayout(gp); row=QHBoxLayout(); gv.addLayout(row)
        s.horizon=QComboBox(); s.horizon.addItems(["1","3","5","10"]); s.horizon.currentTextChanged.connect(s.set_horizon)
        row.addWidget(QLabel("Predict how many bars ahead")); row.addWidget(s.horizon); row.addStretch()
        s.verdict=QLabel("Load data to train the weights"); s.proof=QLabel(); s.proof.setWordWrap(True)
        s.verdict.setTextFormat(Qt.RichText); gv.addWidget(s.verdict); gv.addWidget(s.proof)
        s.weights=table(["Indicator","Weight","Vote now","Push","Hit rate alone (test)","Test votes"])
        s.weights.horizontalHeader().setSectionResizeMode(4,QHeaderView.ResizeToContents)
        s.oos=Curve(); s.oos.setMinimumHeight(140); gv.addWidget(s.weights,3)
        gv.addWidget(QLabel("Test period equity, after the cost set in the Backtest tab")); gv.addWidget(s.oos,1)
        tabs.addTab(gp,"GRACE probability")
        s.feed=s.engine=None; s.seen=0; s.base=None
        s.timer=QTimer(s); s.timer.setTimerType(Qt.PreciseTimer); s.timer.timeout.connect(s.pump); s.timer.start(10)
        s.apply()
    def toggle(s): s.mode="light" if s.mode=="dark" else "dark"; s.apply()
    def apply(s):
        t=THEMES[s.mode]; s.setStyleSheet(QSS.format(**t)); s.theme.setText("Bright mode" if s.mode=="dark" else "Dark mode")
        for w in s.gauges+[s.curve,s.oos]: w.t=t; w.update()
    def stop_live(s):
        for thread in (s.engine,s.feed):
            if thread: thread.stop.set(); thread.join(5)
        s.feed=s.engine=None; s.seen=0
    def closeEvent(s,e): s.stop_live(); super().closeEvent(e)
    def clear_results(s):
        s.d=s.base=None; s.curve.y=[]; s.oos.y=[]; s.stats.setRowCount(0); s.weights.setRowCount(0)
        s.verdict.setText("Training…"); s.proof.setText(""); s.curve.update(); s.oos.update()
    def load(s):
        s.stop_live(); s.clear_results(); horizon=int(s.horizon.currentText())
        if s.source.currentText()=="Demo data":
            d=data.demo(); base=analysis.full(d,horizon); s.show_result(base,analysis.tick(d,base))
            s.status.setText("Synthetic demo data, not market prices"); return
        s.name=f"{s.symbol.text().strip()} {s.tf.currentText()}"
        s.feed=live.Feed(s.symbol.text().strip(),s.tf.currentText()); s.engine=live.Engine(s.feed,horizon)
        s.feed.start(); s.engine.start(); s.status.setText(f"Connecting to MT5 for {s.name}…")
    def set_horizon(s,text):
        if s.engine: s.engine.horizon=int(text)
        elif s.d is not None: s.load()
    def pump(s):
        """Every 10 ms: show the price, and the newest calculation if there is one."""
        if not s.feed: return
        if s.engine.seq!=s.seen:
            s.seen=s.engine.seq; s.show_result(*s.engine.result)
        error=s.feed.error or s.engine.error
        if error: s.status.setText(("STALE, " if s.d is not None else "")+error); return
        if s.feed.quote:
            bid,ask=s.feed.quote; idle=time.time()-s.feed.changed
            s.status.setText(f"{s.name}  {bid:g} / {ask:g}  |  {s.feed.rate:.0f} polls/s, signals {s.engine.ms:.0f} ms"
                             +(f"  |  no price change for {idle:.0f}s" if idle>10 else ""))
    def show_result(s,base,r):
        new=base is not s.base; s.base=base; s.d=base["d"]
        for gauge,res in zip(s.gauges,r["gauges"]):
            if gauge.res!=res: gauge.res=res; gauge.update()
        for t,key in ((s.osc,"osc"),(s.mas,"mas"),(s.full,"mt5"),(s.candles,"candles"),(s.stars,"stars")): fill(t,r[key])
        if new: s.signals=base["signals"]; s.show_model(base)
        if "grace" in r:
            g=r["grace"]; p=g["p"]; edge=base["model"]["test"]["edge"]
            col=(BUY if "buy" in g["label"].lower() else SELL if "sell" in g["label"].lower() else "#8b93a1") if edge else "#8b93a1"
            s.verdict.setText(f"<span style='font-size:30px;font-weight:bold;color:{col}'>{g['label']}</span>"
                f"&nbsp;&nbsp;&nbsp;Higher: <b>{p:.1%}</b>&nbsp;&nbsp;Lower or flat: <b>{1-p:.1%}</b>"
                +("" if edge else "&nbsp;&nbsp;<b>NO PROVEN EDGE</b>"))
            fill(s.weights,g["rows"])
    def show_model(s,base):
        cur=s.strategy.currentText()
        if [s.strategy.itemText(i) for i in range(s.strategy.count())]!=list(s.signals):
            s.strategy.clear(); s.strategy.addItems(s.signals); s.strategy.setCurrentText(cur or "Summary vote")
        m=base["model"]
        if not m:
            s.verdict.setText("No probability"); s.proof.setText(base["error"]); s.weights.setRowCount(0); s.oos.y=[]; s.oos.update(); return
        t=m["test"]; hit="n/a" if np.isnan(t["hit"]) else f"{t['hit']:.1%}"
        s.proof.setText(
            f"Unseen test bars: {t['bars']}. Right on {hit} of {t['called']} Buy/Sell calls; price rose on {t['up']:.1%} of bars. "
            f"Error score {t['brier']:.4f} against {t['brier0']:.4f} for always guessing the average (lower is better). "
            +("Beat that guess by more than chance would explain in this one test." if t["edge"] else
              "Not clearly better than that guess, so treat the label as noise.")
            +f"\nAlgorithm 1: {grace.NODES} history slices, {grace.STEPS} steps, each slice sends the largest "
            f"{grace.TOP:.0%} of its gradient and keeps the rest in error memory.")
        signal=m["signal"]; eq,_=backtest.run(s.d.loc[signal.index],signal,s.cost.value(),s.short.isChecked())
        s.oos.y=eq.tolist(); s.oos.update()
    def test(s):
        if s.d is None: s.status.setText("Load data first, then run the backtest"); return
        name=s.strategy.currentText()
        if name=="TrendFollow H1": eq,stats,_=backtest.trend_follow(s.d,s.short.isChecked())
        else: eq,stats=backtest.run(s.d,s.signals[name],s.cost.value(),s.short.isChecked())
        s.curve.y=eq.tolist(); s.curve.update(); fill(s.stats,list(stats.items()))

if __name__=="__main__":
    a=QApplication(sys.argv); a.setStyle("Fusion"); w=Main(); w.show(); sys.exit(a.exec())
