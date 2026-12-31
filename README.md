# Technicals terminal

    pip install -r requirements.txt
    python app.py

MT5 data needs Windows with the MT5 terminal open and logged in. Pick "Demo data" otherwise.
Indicators are computed in Python (the MT5 package only supplies data). QuantLib supplies backtest statistics.
TrendFollow H1: load H1 bars, choose it in the Backtest tab. It uses the broker spread, not the cost box.
Esoteric signals are experiments with invented rules and are not part of the summary vote.
Tests: pip install pytest; python -m pytest

Live: with MT5 selected, press Load once. Prices are polled every 10 ms (the status bar shows the real rate);
signals are recalculated from the newest data as fast as the PC allows; weights are relearned when a bar closes.
Press Load again after changing symbol or timeframe.

GRACE probability tab: weights for the rating and candlestick votes are learned with Algorithm 1 of
https://mcanini.github.io/papers/grace.icdcs21.pdf (a distributed training method, simulated here in one process).
Labels: 60% or more is Strong, 53% or more is Buy/Sell, otherwise Neutral. Change them at the top of grace.py.
The percentage is a model estimate, not a measured chance of profit. Raw MT5 indicators with no buy/sell rule have no weight.
