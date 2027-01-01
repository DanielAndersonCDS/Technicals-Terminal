import sys, numpy as np, pandas as pd
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QFont
from PySide6.QtWidgets import *
import time
from PySide6.QtCore import QTimer
import data, backtest, analysis, grace, live, strategies, extra, trades, lab, experiments, bot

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
        sp=QWidget(); sv=QVBoxLayout(sp)
        note=QLabel("Ranked on the first 70% of closed bars, after spread and 2 bps. The last 30% shows what happened next. With this many strategies, the top rows can lead by luck. "
            "Not included, as they need other data: pairs and arbitrage, factor, carry and macro, options, "
            "order flow and execution, news, portfolio methods, and tree, deep or reinforcement learning models.")
        note.setWordWrap(True); sv.addWidget(note)
        s.strat=table(["Strategy","Family","Now","First 70% (ranked)","Last 30%","Max drawdown (last 30%)"]); sv.addWidget(s.strat); tabs.addTab(sp,"Strategies")
        s.sizing=QComboBox(); s.sizing.addItems(strategies.SIZING); row_bt=bv.itemAt(0).layout(); row_bt.insertWidget(1,s.sizing)
        row2=QHBoxLayout(); bv.insertLayout(1,row2); s.more=[QComboBox(),QComboBox()]; s.rule=QComboBox(); s.rule.addItems(extra.RULES)
        for label,w in (("Combine with",s.more[0]),("and",s.more[1]),("Rule",s.rule)): row2.addWidget(QLabel(label)); row2.addWidget(w)
        for w in s.more: w.addItem("None")
        row2.addStretch()
        s.period=extra.Period(); bv.insertWidget(2,s.period); s.tested=QLabel(); bv.insertWidget(3,s.tested)
        s.chart=extra.Chart(); tabs.insertTab(1,s.chart,"Chart")
        s.risk=extra.Risk(); tabs.addTab(s.risk,"Risk management")
        s.drawn=None; s.drawn_at=0; tabs.currentChanged.connect(lambda *_:setattr(s,"drawn",None))
        s.stops=QCheckBox("Use stop and target (settings from the Risk management tab)"); bv.insertWidget(2,s.stops)
        lp=QWidget(); lv=QVBoxLayout(lp); export=QPushButton("Export all trades to CSV"); export.clicked.connect(s.export); lv.addWidget(export)
        s.note=QLabel("Tick \"Use stop and target\" in Backtest, then run it. P/L is each trade's result as a share of the account at that time.")
        s.note.setWordWrap(True); lv.addWidget(s.note); s.ledger=table(trades.COLUMNS); lv.addWidget(s.ledger)
        s.ledger.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents); tabs.addTab(lp,"Trades"); s.log=[]
        s.lab=lab.Lab(s,table,fill); tabs.addTab(s.lab,"Research lab"); s.log_risk=1
        s.bot=bot.Bot(s); tabs.addTab(s.bot,"Bot")
        s.feed=s.engine=None; s.seen=0; s.base=None
        s.timer=QTimer(s); s.timer.setTimerType(Qt.PreciseTimer); s.timer.timeout.connect(s.pump); s.timer.start(10)
        s.apply()
    def toggle(s): s.mode="light" if s.mode=="dark" else "dark"; s.apply()
    def apply(s):
        t=THEMES[s.mode]; s.setStyleSheet(QSS.format(**t)); s.theme.setText("Bright mode" if s.mode=="dark" else "Dark mode")
        for w in s.gauges+[s.curve,s.oos,s.chart.view]: w.t=t; w.update()
    def stop_live(s):
        s.bot.stop()
        for thread in (s.engine,s.feed):
            if thread: thread.stop.set(); thread.join(5)
        s.feed=s.engine=None; s.seen=0
    def closeEvent(s,e): s.stop_live(); super().closeEvent(e)
    def clear_results(s):
        s.d=s.base=None; s.drawn=None; s.chart.d=s.risk.d=None; s.tested.setText(""); s.lab.clear(); s.log=[]; s.ledger.setRowCount(0); s.chart.redraw(); s.risk.refresh(); s.curve.y=[]; s.oos.y=[]; s.stats.setRowCount(0); s.weights.setRowCount(0)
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
        s.bot.drain()
        d=s.feed.d   # includes the forming candle; redraw at most 10 times a second
        if d is not None and d is not s.drawn and time.time()-s.drawn_at>.1:
            s.drawn=d; s.drawn_at=time.time()
            if s.chart.isVisible(): s.chart.d=d; s.chart.redraw()
            if s.risk.isVisible(): s.risk.update_data(d)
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
        if new: s.bot.set_signals(base["signals"]); s.bot.on_bar(base)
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
        fill(s.strat,base["strategies"]); cur=s.strategy.currentText()
        if [s.strategy.itemText(i) for i in range(s.strategy.count())]!=[n for n in s.signals if n!="Backtest combination"]:
            s.strategy.clear(); s.strategy.addItems(s.signals); s.strategy.setCurrentText(cur or "Summary vote")
            names=[n for n,x in s.signals.items() if x is not None]
            for box,first in ((s.more[0],"None"),(s.more[1],"None"),(s.chart.marks,"No arrows")):
                old=box.currentText(); box.clear(); box.addItems([first]+names); box.setCurrentText(old)
        s.chart.signals=s.signals; s.period.set_data(s.d.index)
        if not s.feed: s.chart.d=s.d; s.chart.redraw(); s.risk.update_data(s.d)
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
    def simulate(s,d,signal,a,b):
        if not s.stops.isChecked():
            return backtest.run(d,strategies.size(s.d,signal,s.sizing.currentText()).iloc[a:b],s.cost.value(),s.short.isChecked())
        r=s.risk; eq,stats,s.log=trades.run(s.d,signal,a,b,s.cost.value(),s.short.isChecked(),r.mult.value(),r.reward.value(),r.risk.value())
        fill(s.ledger,trades.rows(s.log[-500:])); s.log_risk=r.risk.value()
        s.tested.setText(s.tested.text()+f". Stop {r.mult.value():g} x ATR, target {r.reward.value():g} x stop, risk {r.risk.value():g}% "
                         "per trade. The sizing menu is not used.")
        return eq,stats
    def record(s,name,d,stats):
        setup=dict(source=s.source.currentText(),symbol=s.symbol.text(),timeframe=s.tf.currentText(),signal=name,
            combined_with=[b.currentText() for b in s.more],rule=s.rule.currentText(),cost_bps=s.cost.value(),short=s.short.isChecked(),
            stops=s.stops.isChecked(),stop_atr=s.risk.mult.value(),target_r=s.risk.reward.value(),risk_pct=s.risk.risk.value(),
            sizing=s.sizing.currentText())
        s.tested.setText(s.tested.text()+". "+experiments.save(setup,d,stats))
    def export(s):
        if not s.log: s.status.setText("No trades to export"); return
        path,_=QFileDialog.getSaveFileName(s,"Export trades","trades.csv","CSV (*.csv)")
        if path: pd.DataFrame(s.log,columns=trades.COLUMNS).to_csv(path,index=False)
    def test(s):
        if s.d is None: s.status.setText("Load data first, then run the backtest"); return
        name=s.strategy.currentText(); a,b=s.period.bounds(); d=s.d.iloc[a:b]
        if len(d)<30:
            s.curve.y=[]; s.curve.update(); s.stats.setRowCount(0)
            s.tested.setText(f"Only {len(d)} bars in that period. Pick a longer one (at least 30), or a smaller timeframe."); return
        s.tested.setText(f"Tested {d.index[0]:%d/%m/%Y} to {d.index[-1]:%d/%m/%Y}, {len(d):,} bars")
        s.log=[]; s.ledger.setRowCount(0)
        extras=[b.currentText() for b in s.more if b.currentText()!="None"]
        if extras:
            if name=="TrendFollow H1": s.status.setText("TrendFollow H1 cannot be combined; pick another first signal"); return
            signal=extra.combine([s.signals[n] for n in [name]+extras],s.rule.currentText())
            eq,stats=s.simulate(d,signal,a,b)
            s.signals["Backtest combination"]=signal
            if s.chart.marks.findText("Backtest combination")<0: s.chart.marks.addItem("Backtest combination")
            s.chart.redraw()
        elif name=="TrendFollow H1": eq,stats,_=backtest.trend_follow(s.d.iloc[max(0,a-200):b],s.short.isChecked())
        else: eq,stats=s.simulate(d,s.signals[name],a,b)
        s.record(name,d,stats)
        s.curve.y=eq.tolist(); s.curve.update(); fill(s.stats,list(stats.items()))

if __name__=="__main__":
    a=QApplication(sys.argv); a.setStyle("Fusion"); w=Main(); w.show(); sys.exit(a.exec())
