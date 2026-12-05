# Evidence bar for real money

A strategy may only move from demo to a real-money trial when ALL of these hold:

1. **Clean backtest.** Run through a candidate builder that drops entries a broker
   would reject (`entry_is_valid_bracket` in `scripts/backtest_vwap_reversion_scalp.py`),
   spread-aware (bid/ask), with the live cooldown. Median R and win rate must show a
   positive expectancy on their own.
2. **Live demo agrees.** At least 100 closed live-demo trades, net P&L > 0, and the
   95% lower bound of mean R (pnl / risk_amount) above 0.
3. **The two agree with each other.** If clean backtest and live disagree materially,
   the backtest is wrong until proven otherwise (this is how the phantom-trade
   flaw was found, 2026-09-19).

Check live status any time: `./venv/Scripts/python.exe scripts/strategy_scoreboard.py`
(reads the journal from the `state-sync` branch).
Check the backtest guard: `./venv/Scripts/python.exe scripts/backtest_vwap_invalid_entry_audit.py`.

Status (2026-09-19 Phase 1 audit): no strategy passes.
- VWAP Scalp: 262 live trades, 30% win, mean R -0.58; clean backtest 15-18% win.
- ORB Fade: original 76.5% dropped trades that hit the 8h cap (61% of signals);
  counting them, 51% win, day-pooled t = -3.4 (script in git tag archive/strategies-pre-prune-2026-09-19).
- Range Confluence: 0 live trades; walk-forward 495 trades, month-pooled t = +0.6
  (script in the same tag).
- Base strategy: 35 live trades, 31% win, mean R -0.25.
- Scalp-family search (2026-09-21, `scripts/scalp_research.py`): opening-range breakout, Bollinger fade and
  Donchian momentum, 12 configs, realistic execution: all negative; best holdout -0.10R. Gross edge ~0, spread
  is the whole loss.
- Round 2 (scripts/scalp_research_round2.py): limit-order entries, slower 15m/60m bars and a lead-lag scan
  also fail (best holdout -0.10R); gross edge ~0 at every horizon tested, so cheaper execution alone cannot fix it.

## Research engine rules (engine v2, mandatory for every NEW test from 2026-12-05)

Added after an external audit. These apply to every new research script, including the daily routine's. Earlier verdicts stand as logged.

1. **Use the shared execution rules** in `scripts/engine_exits.py` instead of a private copy:
   - stop fills: `stop_R(d, level, fill, risk, raw, q)` / `stop_px(...)` (the stop or the bar open if it gapped; never a flat -1 R);
   - same candle (half at TP1, stop moved to entry): when `same_candle_pess()` is True, test the moved stop inside the TP1 candle itself;
   - an exit signalled by a bar close (indicator exits): `rsi_exit_index_and_px(d, m, end, raw)`, i.e. filled at the NEXT bar's open.
2. **One verdict function:** `from research_parallel_channel_2026_11_27 import report, MODES`. Run the four modes in `MODES` (net, gross, +20% spread, one-bar delay) and call
   `report(label, {mode: rows}, alpha=..., bench=(mean, se))`. Each row needs `R`, `date` (ISO), `dir` (+1/-1), `pair`, `how`. Always pass `bench`: a printed
   "benchmark gate NOT APPLIED" means the verdict is incomplete. `report()` assumes its own discovery / holdout / fresh periods; if a test needs other periods, say so and apply every gate it names.
3. **Random-walk benchmark:** seeds from `bench_seeds((a, b, c))` (20; 8 for 5-minute data), increments with mean `null_log_mean(sig, K)`, candle extremes through `with_open_extrema(op, hi, lo)`.
4. **Registry:** put `PRE-REGISTERED` and `K = n` in the docstring, then run `python scripts/build_trial_registry.py` and commit `RESEARCH_REGISTRY.csv` with the script.
   Every historical period is EXPOSED: a backtest result is exploratory, and only trades after a rule is fixed are prospective evidence.
5. **A null is not proof of no edge.** The gates have limited power (`scripts/power_calibration_2026_11_29.py`); report "no edge of roughly X R or more", not "no edge".
6. **Execution realism:** live entries come seconds after the bar closes (14 to 275 seconds before the 2026-12-05 timing fix, about 20 to 60 since), and a stop is placed from the live price. Report the one-bar-delay mode and do not
   treat a result that only works with an instant fill as usable.
