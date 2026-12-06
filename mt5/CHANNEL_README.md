# Channel breakout in MetaTrader 5

`Channel_Breakout_EA.mq5` is the user-confirmed channel breakout (2026-12-06; the retracement was changed back to 'at least halfway' the same day, with 'touch the line' kept as a switch) written independently of the Python engine, so MetaTrader's own Strategy Tester can cross-check it. It was written without access to MetaTrader and not compiled: compile it first and report any error text.

## The rule (as confirmed)
1. **Channel.** Two parallel lines fitted to the last 36 completed 4-hour bars (built from the 15-minute bars on UTC boundaries). Valid only if 1.5 to 6 ATR wide with at least 2 separate touches on each line.
2. **Break.** A 15-minute candle closes outside a line.
3. **Retracement.** Within 48 hours price comes back **at least halfway** from the far end of the break leg toward the broken line (`InpRetraceMode` = HALFWAY, the default) while no candle has closed back inside. Set `InpRetraceMode` = TOUCH for the stricter reading, where a candle must touch the broken line (within 0.10 ATR).
4. **Confirmation.** A candle closes outside again, beyond the furthest close since the break by at least 0.25 ATR. Enter at the next open in the direction of the break.
5. **Targets.** TP1 = the second support/resistance level on the 15-minute chart, TP2 = the second level on the 4-hour chart. Half the position closes at TP1 and the stop then moves to the entry.
6. **Stop.** Just beyond the retracement extreme (+0.25 ATR), never wider than half the distance to TP2, never tighter than 1 ATR. Time stop after 96 candles; everything closes before the Friday close.

## Run it
1. Install the EA as in `README.md`: MetaEditor (F4) -> File -> New -> Expert Advisor (template) -> name `Channel_Breakout_EA` -> paste the whole file -> F7.
2. Market Watch (Ctrl+M) -> right-click -> Symbols -> Forex: **Show** the nine pairs EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF, NZDUSD, EURJPY, GBPJPY (if your broker lacks EURJPY or GBPJPY, skip them).
3. Strategy Tester (Ctrl+R): Expert = Channel_Breakout_EA, Symbol = one pair, **Timeframe = M15**, Dates = 2025-01-01 to 2026-12-04, Modelling = Every tick based on real ticks, Deposit 5000, **Optimization = Disabled**. Leave the Inputs at their defaults.
4. Check **History Quality** on the Backtest tab (aim for 95% or more), then repeat for each pair.
5. Each run appends its trades to `chan_ea_trades_<PAIR>_53001.csv` in the shared Common\Files folder (File -> Open Data Folder -> up one level -> Common\Files). The file keeps every run, so tell me which run was last, or delete the file before each run.

## How many trades
With the halfway reading the Python engine finds about 237 trades on nine pairs over 2025 to Nov 2026 (2.4 a week; 184 on the seven pairs most brokers list). The touch reading finds about 175. For a bigger sample, test a longer window on forex (for example 2021-01-01 to 2026-12-04) and check **History Quality** on the Backtest tab: use the result only if it is 95% or more, otherwise shorten the window.

## Inputs worth knowing
Every label on the Inputs tab starts with the input's name. `InpServerMinusNewYorkHours` = 7 assumes your server clock is New York + 7 hours (yours is). `InpRiskPercent` = 0.5 risks half a percent of the balance per trade; with a half-size second leg this needs a stop distance large enough to split the lot, so very small accounts may skip the split.

## Compare with Python
`python scripts/mt5_channel_reference.py <data dir> EUR_USD 2025-01-01 2026-12-05 <path to the EA's CSV>` (set `RETEST_MODE=touch` to match the TOUCH switch; the default matches HALFWAY) prints both trade lists' counts, matches them on direction and entry time, and compares the results.
