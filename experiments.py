"""Every backtest run is appended to experiments.csv, so you can see how many things were tried before a winner."""
import csv, datetime, hashlib, json, os
import pandas as pd

def path(): return os.environ.get("TT_LOG") or os.path.join(os.path.dirname(os.path.abspath(__file__)),"experiments.csv")

def save(setup,d,stats):
    row=dict(run_at=datetime.datetime.now().isoformat(timespec="seconds"),first_bar=str(d.index[0]),last_bar=str(d.index[-1]),
        bars=len(d),data_hash=hashlib.sha1(pd.util.hash_pandas_object(d).values.tobytes()).hexdigest()[:12],
        setup=json.dumps(setup),results=json.dumps(stats))
    try:
        new=not os.path.exists(path())
        with open(path(),"a",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,row)
            if new: w.writeheader()
            w.writerow(row)
        with open(path(),encoding="utf-8") as f: count=sum(1 for _ in csv.reader(f))-1
        return f"{count} backtest run(s) recorded in experiments.csv"
    except OSError as e: return f"Run NOT recorded (close experiments.csv if it is open): {e}"
