import os, sys
os.environ["QT_QPA_PLATFORM"]="offscreen"
from PySide6.QtWidgets import QApplication, QTabWidget
import app, extra, strategies

def test_every_new_screen_and_control():
    errors=[]; old=sys.excepthook; sys.excepthook=lambda *e:errors.append(e)   # Qt slot errors do not raise
    try:
        q=QApplication.instance() or QApplication([]); w=app.Main(); w.source.setCurrentText("Demo data"); w.load(); w.show()
        tabs=w.findChild(QTabWidget)
        for i in range(tabs.count()): tabs.setCurrentIndex(i); q.processEvents(); w.grab()
        for box in w.chart.boxes.values(): box.setChecked(True)
        for lower in extra.LOWER: w.chart.lower.setCurrentText(lower); tabs.setCurrentWidget(w.chart); w.grab()
        for rule in extra.RULES:
            w.more[0].setCurrentIndex(2); w.more[1].setCurrentIndex(3); w.rule.setCurrentText(rule)
            for size in strategies.SIZING: w.sizing.setCurrentText(size); w.test(); assert w.stats.rowCount()>0
        w.chart.marks.setCurrentText("Backtest combination"); assert w.chart.view.marks is not None; w.grab()
        w.risk.side.setCurrentText("Sell"); assert "Stop:" in w.risk.out.text()
        assert w.strat.rowCount()>=18
        w.load(); w.close()
    finally: sys.excepthook=old
    assert not errors,errors

def test_backtest_dates():
    q=QApplication.instance() or QApplication([]); w=app.Main(); w.source.setCurrentText("Demo data"); w.load()
    w.period.preset.setCurrentText("Last 12 months"); w.test(); a,b=w.period.bounds()
    assert 30<b-a<len(w.d) and b==len(w.d) and w.stats.rowCount()>0
    w.period.start.setDate(w.period.end.date()); w.test()
    assert w.period.preset.currentText()=="Custom" and w.stats.rowCount()==0 and "Only" in w.tested.text()
    w.period.preset.setCurrentText("All data"); w.strategy.setCurrentText("TrendFollow H1"); w.test()
    assert w.period.bounds()==(0,len(w.d)) and w.stats.rowCount()>0
    w.close()

def test_stop_target_ledger():
    q=QApplication.instance() or QApplication([]); w=app.Main(); w.source.setCurrentText("Demo data"); w.load()
    w.stops.setChecked(True); w.strategy.setCurrentText("Summary vote"); w.test()
    assert w.log and w.ledger.rowCount()==min(500,len(w.log))
    w.more[0].setCurrentIndex(2); w.test(); w.stops.setChecked(False); w.test(); assert w.ledger.rowCount()==0
    w.close()

def test_research_lab():
    q=QApplication.instance() or QApplication([]); w=app.Main(); w.source.setCurrentText("Demo data"); w.load()
    w.lab.run(w.lab.astro); assert w.lab.out.rowCount()==7, w.lab.note.text()
    w.lab.run(w.lab.walk); assert w.lab.out.rowCount()==10, w.lab.note.text()
    w.stops.setChecked(True); w.test(); w.lab.run(w.lab.carlo); assert w.lab.out.rowCount()==8, w.lab.note.text()
    w.close()

def test_runs_are_recorded():
    import experiments, pandas as pd
    q=QApplication.instance() or QApplication([]); w=app.Main(); w.source.setCurrentText("Demo data"); w.load()
    if os.path.exists(experiments.path()): os.remove(experiments.path())
    w.test(); w.stops.setChecked(True); w.strategy.setCurrentText("Summary vote"); w.test()
    assert len(pd.read_csv(experiments.path()))==2 and "2 backtest run(s)" in w.tested.text(); w.close()
