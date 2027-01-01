"""Majority-of-3 bot. Trader runs on the Feed thread (the only MT5 caller); Bot is the tab."""
import csv, datetime, math, os, queue, time
from PySide6.QtWidgets import *
import extra
from indicators import sma, tr

MAGIC=540540

class Trader:
    """Same entry and exit rule as the stop/target backtest, applied once per closed candle."""
    def __init__(s,symbol,mult,reward,risk_pct,day_loss_pct,max_trades,short,live,start_bar):
        s.symbol,s.mult,s.reward,s.risk,s.day_loss,s.max_trades,s.short,s.live=symbol,mult,reward,risk_pct,day_loss_pct,max_trades,short,live
        s.bar=start_bar; s.day=None; s.start=0; s.trades=0; s.paper=None; s.halted=False

    def send(s,m,request):
        info=m.symbol_info(s.symbol); mode=info.filling_mode
        request.update(symbol=s.symbol,action=m.TRADE_ACTION_DEAL,magic=MAGIC,comment="tt-bot",deviation=20,type_time=m.ORDER_TIME_GTC,
            type_filling=m.ORDER_FILLING_FOK if mode&1 else m.ORDER_FILLING_IOC if mode&2 else m.ORDER_FILLING_RETURN)
        r=m.order_send(request)
        if r is None or r.retcode!=m.TRADE_RETCODE_DONE:
            s.halted=True
            raise RuntimeError(f"Order failed, bot stopped: {m.last_error() if r is None else f'{r.retcode} {r.comment}'}. Check MT5.")

    def positions(s,m):
        found=m.positions_get(symbol=s.symbol)
        if found is None: raise RuntimeError(f"Cannot read positions: {m.last_error()}")
        return found

    def close(s,m,why):
        if not s.live:
            if not s.paper: return []
            s.paper=None; return [f"PAPER close ({why})"]
        out=[]; tick=m.symbol_info_tick(s.symbol)
        for p in self_positions(s,m):
            buy=p.type==m.POSITION_TYPE_BUY
            s.send(m,dict(position=p.ticket,volume=p.volume,type=m.ORDER_TYPE_SELL if buy else m.ORDER_TYPE_BUY,price=tick.bid if buy else tick.ask))
            out.append(f"CLOSED {p.volume} lot ({why})")
        return out

    def step(s,m,d,signal):
        """d and signal include the forming candle, so -2 is the candle that just closed."""
        if s.halted or d.index[-2]<=s.bar: return []
        s.bar=d.index[-2]; now,before=int(signal.iloc[-2]),int(signal.iloc[-3]); out=[]
        account=m.account_info()
        if account is None: raise RuntimeError("Cannot read the account")
        if d.index[-1].date()!=s.day: s.day=d.index[-1].date(); s.start=account.equity; s.trades=0
        if s.paper:   # broker handles stop and target for real orders
            side,stop,target=s.paper; hi,lo=d.high.iloc[-2],d.low.iloc[-2]
            if (lo<=stop if side>0 else hi>=stop): s.paper=None; out.append("PAPER stopped out")
            elif (hi>=target if side>0 else lo<=target): s.paper=None; out.append("PAPER target hit")
        mine=self_positions(s,m) if s.live else []
        held=(1 if mine[0].type==m.POSITION_TYPE_BUY else -1) if mine else s.paper[0] if s.paper else 0
        if s.live and account.equity<=s.start*(1-s.day_loss/100):
            out+=s.close(m,"daily loss limit"); s.halted=True; return out+["Daily loss limit reached. Bot stopped."]
        if held and now!=held: out+=s.close(m,"majority changed"); held=0
        word={1:"Buy",-1:"Sell",0:"Neutral"}[now]
        if held or not now or now==before or (now<0 and not s.short): return out+[f"Majority: {word}. No new trade."]
        if s.trades>=s.max_trades: return out+["Daily trade limit reached."]
        if s.live and len(s.positions(m))>len(self_positions(s,m)): return out+["Skipped: another position on this symbol is open."]
        info=m.symbol_info(s.symbol); tick=m.symbol_info_tick(s.symbol); kind=m.ORDER_TYPE_BUY if now>0 else m.ORDER_TYPE_SELL
        price=tick.ask if now>0 else tick.bid; dist=s.mult*sma(tr(d.iloc[:-1]),14).iloc[-1]
        if not dist>info.trade_stops_level*info.point: return out+["Skipped: stop is closer than the broker allows."]
        stop,target=round(price-now*dist,info.digits),round(price+now*dist*s.reward,info.digits)
        loss=m.order_calc_profit(kind,s.symbol,1.0,price,stop)
        if loss is None or loss>=0: return out+["Skipped: MT5 could not calculate the risk."]
        budget=account.equity*s.risk/100
        lots=round(math.floor(budget/-loss/info.volume_step+1e-9)*info.volume_step,8); lots=min(lots,info.volume_max)
        if lots<info.volume_min:
            least=-loss*info.volume_min
            return out+[f"Skipped {word}: smallest lot would risk {least:.2f} {account.currency} ({least/account.equity:.1%}), limit is {s.risk:g}%."]
        margin=m.order_calc_margin(kind,s.symbol,lots,price)
        if margin is None or margin>account.margin_free: return out+["Skipped: not enough free margin."]
        text=f"{word.upper()} {lots} lot at {price}, stop {stop}, target {target}, risk {-loss*lots:.2f} {account.currency}"
        if s.live:
            s.send(m,dict(volume=lots,type=kind,price=price,sl=stop,tp=target))
        else: s.paper=(now,stop,target)
        s.trades+=1
        return out+[("LIVE " if s.live else "PAPER ")+text]

def self_positions(trader,m): return [p for p in trader.positions(m) if p.magic==MAGIC]

class Bot(QWidget):
    def __init__(s,main):
        super().__init__(); s.main=main; s.trader=None; s.feed=None; s.messages=queue.Queue()
        v=QVBoxLayout(s); form=QFormLayout(); v.addLayout(form)
        s.picks=[QComboBox() for _ in range(3)]
        for i,box in enumerate(s.picks): form.addRow(f"Indicator {i+1}",box)
        s.mult=extra.spin(2,.5,10); s.reward=extra.spin(2,.5,10); s.risk=extra.spin(2,.1,10)
        s.day_loss=extra.spin(6,1,50); s.max_trades=QSpinBox(); s.max_trades.setRange(1,50); s.max_trades.setValue(3)
        for name,w in (("Stop (x ATR 14)",s.mult),("Target (x stop)",s.reward),("Max risk per trade (%)",s.risk),
                       ("Stop for the day after losing (%)",s.day_loss),("Max trades per day",s.max_trades)): form.addRow(name,w)
        s.live=QCheckBox("Send REAL orders (unticked = paper mode, nothing is sent)"); form.addRow(s.live)
        row=QHBoxLayout(); v.addLayout(row)
        s.go=QPushButton("Start bot"); s.halt=QPushButton("Stop bot"); s.flat=QPushButton("Close bot's real position")
        for b,f in ((s.go,s.start),(s.halt,s.stop),(s.flat,s.close_now)): b.clicked.connect(lambda *_,f=f:f()); row.addWidget(b)
        s.state=QLabel("Stopped"); v.addWidget(s.state); s.log=QPlainTextEdit(); s.log.setReadOnly(True); v.addWidget(s.log,1)
    def set_signals(s,signals):
        names=[n for n,x in signals.items() if x is not None and n!="Backtest combination"]
        if s.trader: return
        for box in s.picks:
            old=box.currentText(); box.clear(); box.addItems(["Choose…"]+names); box.setCurrentText(old or "Choose…")
    def say(s,text):
        line=f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}  {text}"; s.log.appendPlainText(line)
        try:
            with open(os.environ.get("TT_BOT_LOG") or os.path.join(os.path.dirname(os.path.abspath(__file__)),"bot_log.csv"),"a",newline="",encoding="utf-8") as f:
                csv.writer(f).writerow([line])
        except OSError: pass
    def submit(s,action):
        """Run on the MT5 thread. Dropped if it could not run within 30 s, so nothing executes late."""
        made=time.time(); trader=s.trader; out=s.messages
        def job(m):
            if time.time()-made>30: return
            try:
                for text in action(trader,m): out.put(text)
            except Exception as e: out.put(str(e))
        s.feed.jobs.put(job)
    def confirm(s,text):
        return QMessageBox.question(s,"Real money",text,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes
    def start(s):
        w=s.main; names=[b.currentText() for b in s.picks]
        if s.trader: return
        if not w.feed or w.base is None or w.feed.d is None: s.state.setText("Load MT5 data first and wait for it"); return
        if "Choose…" in names or len(set(names))<3: s.state.setText("Choose three different indicators"); return
        live=s.live.isChecked()
        if live and not s.confirm(f"Send REAL orders on {w.feed.symbol} ({w.tf.currentText()})?\n{', '.join(names)}\n"
            f"Up to {s.risk.value():g}% per trade, {s.max_trades.value()} trades a day."): return
        s.feed=w.feed; s.names=names
        s.trader=Trader(s.feed.symbol,s.mult.value(),s.reward.value(),s.risk.value(),s.day_loss.value(),s.max_trades.value(),
                        w.short.isChecked(),live,s.feed.d.index[-2])
        s.enable(False); s.state.setText(f"{'LIVE' if live else 'PAPER'} bot running on {s.feed.symbol} {w.tf.currentText()}")
        s.say(f"Started: {s.state.text()} with {', '.join(names)}. Waiting for the next candle to close.")
    def enable(s,on):
        for w in s.picks+[s.mult,s.reward,s.risk,s.day_loss,s.max_trades,s.live,s.go]: w.setEnabled(on)
    def stop(s):
        if not s.trader: return
        s.trader.halted=True; s.trader=None; s.enable(True); s.state.setText("Stopped")
        s.say("Stopped. Any open real position stays open with its stop and target.")
    def close_now(s):
        feed=s.main.feed
        if not feed: s.state.setText("Load MT5 data first"); return
        if not s.confirm(f"Close the bot's position on {feed.symbol}?"): return
        s.stop(); s.feed=feed
        t=Trader(feed.symbol,1,1,1,1,1,True,True,None); made=time.time(); out=s.messages
        def job(m):
            if time.time()-made>30: return
            try:
                for text in t.close(m,"by you") or ["No bot position open."]: out.put(text)
            except Exception as e: out.put(str(e))
        feed.jobs.put(job)
    def on_bar(s,base):
        """Called after history is recalculated for a newly closed candle."""
        if not s.trader or s.main.feed is not s.feed: return
        try: signal=extra.combine([base["signals"][n] for n in s.names],"Majority")
        except KeyError as e: s.say(f"Indicator {e} is unavailable"); s.stop(); return
        d=base["d"]; s.submit(lambda t,m:t.step(m,d,signal))
    def drain(s):
        while not s.messages.empty(): s.say(s.messages.get())
        if s.trader and s.trader.halted: s.stop()
