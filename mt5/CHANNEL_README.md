# Channel breakout in MetaTrader 5

`Channel_Breakout_EA.mq5` is the user-confirmed channel breakout (2026-12-06) written independently of the Python engine, so MetaTrader's own Strategy Tester can cross-check it. It was written without access to MetaTrader and not compiled: compile it first and report any error text.

## The rule (as confirmed)
1. **Channel.** Two parallel lines fitted to the last 36 completed 4-hour bars (built from the 15-minute bars on UTC boundaries). Valid only if 1.5 to 6 ATR wide with at least 2 separate touches on each line.
2. **Break.** A 15-minute candle closes outside a line.
3. **Retracement.** Within 48 hours a candle **touches the broken line** (comes within 0.10 ATR of it, or through it) while no candle has closed back inside.
4. **Confirmation.** A candle closes outside again, beyond the furthest close since the break by at least 0.25 ATR. Enter at the next open in the direction of the break.
5. **Targets.** TP1 = the second support/resistance level on the 15-minute chart, TP2 = the second level on the 4-hour chart. Half the position closes at TP1 and the stop then moves to the entry.
6. **Stop.** Just beyond the retracement extreme (+0.25 ATR), never wider than half the distance to TP2, never tighter than 1 ATR. Time stop after 96 candles; everything closes before the Friday close.

## Run it
1. Install the EA as in `README.md`: MetaEditor (F4) -> File -> New -> Expert Advisor (template) -> name `Channel_Breakout_EA` -> paste the whole file -> F7.
2. Market Watch (Ctrl+M) -> right-click -> Symbols -> Forex: **Show** the nine pairs EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF, NZDUSD, EURJPY, GBPJPY (if your broker lacks EURJPY or GBPJPY, skip them).
3. Strategy Tester (Ctrl+R): Expert = Channel_Breakout_EA, Symbol = one pair, **Timeframe = M15**, Dates = 2025-01-01 to 2026-12-04, Modelling = Every tick based on real ticks, Deposit 5000, **Optimization = Disabled**. Leave the Inputs at their defaults.
4. Check **History Quality** on the Backtest tab (aim for 95% or more), then repeat for each pair.
5. Each run appends its trades to `chan_ea_trades_<PAIR>_53001.csv` in the shared Common\Files folder (File -> Open Data Folder -> up one level -> Common\Files). The file keeps every run, so tell me which run was last, or delete the file before each run.

## Expect few trades
The strict "touch the line" retracement is much rarer than the loose reading: the Python engine finds about 15 trades in two years on EUR/USD. Across nine pairs expect roughly 100 to 150 trades. That is enough to check that the two engines agree on the rule, and far too few to say whether the strategy makes money.

## Inputs worth knowing
Every label on the Inputs tab starts with the input's name. `InpServerMinusNewYorkHours` = 7 assumes your server clock is New York + 7 hours (yours is). `InpRiskPercent` = 0.5 risks half a percent of the balance per trade; with a half-size second leg this needs a stop distance large enough to split the lot, so very small accounts may skip the split.

## Compare with Python
`python scripts/mt5_channel_reference.py <data dir> EUR_USD 2025-01-01 2026-12-05 <path to the EA's CSV>` prints both trade lists' counts, matches them on direction and entry time, and compares the results.
