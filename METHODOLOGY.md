# Backtesting methodology (technical reference)

Status: written 2026-11-29 from the shared research engine and the pre-registration docstrings of the scripts in `scripts/research_*.py`.
It describes what the code does, not what an ideal process would be. Where the two differ, section 12 says so.
Companion documents: `RESEARCH_INDEX.md` (verdict list of everything tested; NOT a methodology), `EVIDENCE_BAR.md` (the bar for real money), `DEVELOPMENT_LOG.md` (full results, chronological).

## 1. Purpose and scope

The research programme asks one question for each candidate rule: after real trading costs, does it earn a positive average return per trade that is unlikely to be luck and that persists out of sample?
The unit of analysis is a fully specified trading rule on historical bid/ask candles. Nothing is fitted; thresholds come from common practice and are fixed before the run.

Markets covered across the programme (scripts reference these instruments): the nine forex pairs EUR_USD, GBP_USD, USD_JPY, AUD_USD, USD_CAD, USD_CHF, NZD_USD, EUR_JPY, GBP_JPY; US indices SPX500, NAS100, US30, US2000; 13 non-US index CFDs
(JP225, HK33, CHINAH, CN50, SG30, AU200, DE30, UK100, FR40, EU50, CH20, NL25, ESPIX); commodities including gold, silver, WTI and Brent in earlier families (commodity momentum, relative value, commodity-FX lag, cross-venue gold, energy settlement window, EIA reports); crypto and bond CFDs in earlier families.
Timeframes used: M5, M15, M30, H1, H4, D1 (built from the same bar files by resampling). Not used: 10-minute bars.

## 2. Pipeline in one picture

```
raw OANDA bid/ask candles (2016-01 .. 2026-11)
   -> npz files (t, vol, bid_o/h/l/c, ask_o/h/l/c)           [section 3]
   -> resample to the needed timeframes, build indicators      [section 5]
   -> pre-registered rule: signals at bar close                [sections 4, 5]
   -> simulation: next-open fill at ask/bid, stop/target/time  [section 6]
   -> trades in R, four cost scenarios                          [section 7]
   -> statistics: clustered SE, p, by period                    [section 8]
   -> verdict rules with multiple-testing correction            [section 9]
   -> random-walk benchmark + self-tests                        [sections 10, 11]
   -> log, commit; survivors go to a live practice forward test [sections 13, 14]
```

## 3. Data

- Source: OANDA v20 practice API, candles with `price=MBA` (mid, bid, ask) plus tick volume, complete candles only. Fetch scripts: `scripts/research_bidask_fetch_2026_11_27.py` (generic), `research_intl_index_fetch_2026_11_22.py`, and older per-topic fetchers.
- Chunking keeps each request under OANDA's 5000-candle limit: 15 days for M5, 45 days for M15, 180 days for H1. The client retries after circuit-breaker pauses (25 s) up to 12 times; a chunk that still fails is skipped with a warning (the 28 Jan-12 Feb 2025 chunk of US2000_USD M5 is missing for this reason).
- Storage: `<INSTRUMENT>_<GRAN>.npz` with arrays `t` (epoch seconds UTC, bar open), `vol` (tick volume), `bid_o, bid_h, bid_l, bid_c, ask_o, ask_h, ask_l, ask_c`. The loader is `load(dirpath, name, gran)` in `research_vwap_ema_2026_11_22.py`.
- Period: 2016-01-01 to 2026-11-24. Data directories are working copies (the research scratch folders), not committed.
- Resampling: `resample_h1` (hourly) and `RF.resample_period(raw, seconds)` (any period) group bars by `t // period`: open = first, close = last, high = max, low = min, volume = sum, separately for bid and ask. H4 and D1 are built from M15 the same way. Higher-timeframe bars are only used after they are complete (section 5).
- Time handling: UTC internally; New York, London, Tokyo etc. via the IANA time-zone database so daylight saving is handled per day; cash-session windows are defined in local time.
- Continuous series and gaps: forex trades are cut into segments wherever the gap between bars exceeds 3 hours (the weekend or a halt). A position never crosses a segment end; it is closed at the last bar of its segment. Indices use cash-session segments (09:30 New York + 6.5 h, or the local equivalent), so positions are flat at the close.

## 4. Pre-registration (the first control)

Every script begins with a docstring written and committed before the first run. It must state: the data; the exact rule (entry, stop, target, exits, position limits); the grid of variants and its size K; alpha = 0.05 / K; the verdict criteria; the self-tests; and a DISCLOSURE paragraph that says what the author already knew
(for example that an idea came from looking at the same sample, which contaminates the holdout for that idea). The commit exists before the result exists. Results are appended to `RESEARCH_INDEX.md` / `DEVELOPMENT_LOG.md` whether positive or not, and a result is never re-labelled after the fact. Parameters are fixed from common practice
(for example RSI 14, ATR 14, 36-bar channel, 20-bar Bollinger) and are not tuned on the sample; when a variant is chosen after looking at results this is disclosed and the cell is excluded from K or flagged as post-hoc.

## 5. Signal construction (causality rules)

1. A signal is evaluated at the CLOSE of bar i using information up to bar i only. The order is placed at the OPEN of bar i+1 (a one-bar delay variant is also run).
2. Higher-timeframe context uses the last COMPLETED higher-timeframe bar at the time of bar i: `j = searchsorted(t_high + period, t_i, 'right') - 1`.
3. Swing points (3-bar fractals: a bar whose high is above the 3 bars before it and not below the 3 after it) are usable only after the 3 confirming bars have closed; code searches only swings with index <= i - 4.
4. Indicators are computed on MID prices (bid+ask)/2. Fills use the real bid/ask (section 6).
5. Gaps: a signal needs the previous bar to be contiguous (gap <= 3 bar lengths for the RSI rules, <= 45 minutes on M15).

Indicator definitions used by the scripts:
- ATR14: simple mean of the true range over 14 bars (not Wilder smoothing): `max(h-l, |h-pc|, |l-pc|)`, average of the last 14, defined from bar 14.
- RSI: Wilder RSI (seed = mean gain / mean loss of the first n changes, then `avg = (avg*(n-1)+x)/n`); n = 14.
- EMA: `a = 2/(n+1)`, seeded with the first value.
- Bollinger: SMA(20) +- k x population standard deviation of the closes.
- MACD(12,26,9): EMA12 - EMA26, signal = EMA9 of MACD. ADX(14): Wilder +DM/-DM/TR smoothing, DX, ADX = Wilder average of DX. Ultimate Oscillator (7,14,28): buying pressure / true range averages weighted 4:2:1.
- Parallel channel (research_parallel_channel_2026_11_27.py): at each completed H4 bar, from the last 36 H4 bars: OLS slope s of closes; upper line = slope s through the highest (high - s*i); lower line = slope s through the lowest (low - s*i); width W = upper - lower; valid if 1.5 <= W/ATR14(H4) <= 6 and each line is touched by >= 2 separate groups of bars (extreme within 0.1 W);
  frozen for the next H4 bar and extended to the M15 / M30 bar time.
- Daily pivots: PP = (H+L+C)/3, R1 = 2PP-L, S1 = 2PP-H, R2 = PP+(H-L), S2 = PP-(H-L) from the previous trading day.

## 6. Execution simulation

- Entry: next bar open, at the ask for longs and the bid for shorts. One position per instrument at a time (a signal while a position is open is skipped).
- Exits, checked bar by bar from the entry bar: hard stop; take-profit (fixed multiple of the stop distance, or structural levels); rule exits (RSI cross-back, session end); time stop (usually 96 bars); end of segment. Long exits are evaluated on the bid series (low for the stop, high for the target), short exits on the ask series.
- Same-bar conflict: if stop and target are both inside one bar the STOP is counted first. For two-phase exits (half at TP1, stop moved to entry, half at TP2) the moved stop is tested inside the TP1 bar itself (since engine v2, 2026-11-29, in every simulator; before, only in some copies, selected by the "PESS" option). OHLC bars cannot show the true order inside one bar, so the optimistic order (`ENGINE_SAMECANDLE=opt`) is run as an upper bound and the pessimistic order is the reported result.
- Stop fill (engine v2): every stop, including the stop moved to the entry, fills at the stop price or, if the bar OPENS beyond it, at the bar open; the R of the stopped part is (fill - entry) * direction / risk, so a gap can lose more than 1 R. Before v2 the channel and double-touch simulators booked exactly -1 R (and exactly 0 for the entry stop); the RSI simulators were already gap-aware.
- RSI-return exits (engine v2): an exit signalled by the close of bar m is filled at the OPEN of bar m+1 (bid for longs, ask for shorts); before v2 it was filled at the close of bar m, a quote the live agent could not trade.
- R definition: result in price units divided by the initial stop distance (fill - stop). Two-phase exits: R = 0.5*R1 + 0.5*R2, where R1 is the TP1 profit ONLY if TP1 was reached, otherwise the exit price (a bug here, fixed 2026-11-27, is described in section 11).
- Position sizing is not simulated: results are per trade in R, pooled across instruments with equal weight per trade.

## 7. Cost scenarios (the four modes)

Every cell is simulated four times (`MODES` in research_parallel_channel_2026_11_27.py: name, spread factor, entry delay in bars):
net = real spread (1.0, 0); gross = zero spread (0.0, 0); stress = spread x 1.2 (1.2, 0); delay = real spread, entry one bar later (1.0, 1).
Spread scaling is `widen(d, f)`: for each of o/h/l/c, bid and ask are moved to mid -/+ half-spread x f, so f = 0 gives bid = ask = mid. Cost per trade = gross mean R - net mean R. Financing / swap is not modelled in the intraday tests (holds are hours to 3 days); for low-volatility instruments with long holds the earlier families note that financing dominates.

## 8. Statistics

- Mean R is the trade-weighted mean over all trades in the window.
- Standard error is clustered by calendar date to allow for cross-instrument correlation within a day: `m = mean(R)`; `S_d = sum over trades on date d of (R - m)`; `se = sqrt(sum_d S_d^2) / n`.
- One-sided p-value for H0: mean R <= 0, normal approximation: `p = 0.5 * erfc((m/se) / sqrt(2))`.
- Periods (dates are the entry date): discovery 2016-01-01 <= d < 2021-01-01; holdout 2021-01-01 <= d < 2025-10-01; fresh 2025-10-01 onward; the holdout is split in halves at 2023-06-01 (older scripts) or 2023-07-01 (newer ones) for stability checks.
- Printed alongside every verdict: trades per week, win rate, share of exits by type, median stop in pips, gross by pair and by direction, net R per week, cost per trade.

## 9. Decision rules and multiple testing

Each script counts its cells K and uses alpha = 0.05 / K (one-sided; Bonferroni). Typical values: K=4 -> 0.0125 (z about 2.24); K=12 -> 0.0042 (z 2.64); K=18 -> 0.0028 (z 2.77). The correction is conservative; it is used because roughly 280 variants in about 137 families and two scans of about 9,500 cells have been run over the same history.
- GROSS EDGE only if: pooled gross mean R > 0 with p < alpha; gross > 0 in discovery AND in holdout; gross > 0 for longs and for shorts separately (long-only cells need longs only); gross > 0 on a majority of instruments (where there are several); AND the random-walk benchmark test of section 10 passes (excess >= 2 combined SE).
- PROFITABLE only if, in addition: holdout net mean R > 0 with p < alpha; net > 0 with spread x 1.2; net > 0 with entry delayed one bar; fresh-period net > 0.
- INSUFFICIENT if the holdout has fewer than 150 trades (100 post-2020 for small cells); no verdict is given.
- Verdict labels used in the index: RULED OUT (failed the pre-registered bar), WEAK (positive but not significant or too rare), REAL-BUT-GONE (a genuine historical edge that no longer exists).
- Real money: `EVIDENCE_BAR.md` additionally requires a clean spread-aware backtest, at least 100 closed live-demo trades with the 95% lower bound of mean R above 0, and agreement between backtest and live.
Known consequence: the bar can reject a small real edge (for example the US-open RSI cells at holdout p 0.0035-0.0042 against a bar of 0.0028). Raw numbers are always printed so a reader can apply a looser rule.

## 10. Null model: the random-walk benchmark

Purpose: measure what the simulator + rule produce when no edge can exist, and require the real gross to exceed that.
Generator: `sigma = 1.4826 * median(|dlog - median(dlog)|)` of the mid close log changes of a real series (robust to outliers); for each bar draw `K` (20-80) normal sub-steps with sd `sigma / sqrt(K)` and, since engine v2, mean `-0.5 sigma^2 / K` (so the PRICE is a martingale; the earlier zero-mean log steps gave a drift of about 0.014 sigma per 96 bars, negligible), price path `P0 * exp(cumsum(steps))`; bar open = previous bar close, high/low = max/min over the sub-steps AND the open (v2; before, the open was left out), close = last sub-step; bid = ask (zero spread);
same bar times and volume as the real series. Seeds: 3 (2 for the 5-minute data) in all results before 2026-12-01; since engine v2, 20 (8 for the 5-minute data), which cuts the standard error of the benchmark by about 2.5 times (median 0.0135 to 0.0054 on the RSI + parallel-line cells) and roughly doubles the joint power of the verdict at realistic sizes (a true +0.08 R edge on 1,400 trades: 31 % to 59 %; on 5,000 trades: 45 % to 97 %; `scripts/power_calibration_2026_11_29.py`). The rule is run on the synthetic series exactly as on the real one; benchmark mean and se come from the pooled trades; excess z = (gross_real - benchmark) / sqrt(se_real^2 + se_benchmark^2); the cell needs z >= 2.
Why it exists: two-phase exits with tight stops carried a positive null bias (+0.02 to +0.11 R on forex, up to +0.44 R on indices) that comes from the simulator, not the market. The benchmark caught a real bug (section 11). A random walk with the rule's cost structure should return about 0 R before spread.

## 11. Validation and known defects

Self-tests run before the results (each script states them): (a) no look-ahead: signals re-found from data truncated shortly after the signal must equal the full-data signals; (b) random-walk mean R about 0 within 3.5 se plus a small allowance for stop-fill overshoot; (c) positive control: a "peeking" rule (direction taken from the close 8 bars later) must be clearly positive,
which proves the engine can detect an edge; (d) reproduction: a new simulator must reproduce an older one exactly on the shared case (for example the opening-range improvement script reproduces `research_rsi_breakout_2026_11_24.simulate` trade for trade).
Defects found and fixed (all logged): look-ahead in a daily trend-following test (2026-08); the first timeframe-pair script skipped sorting events by time, halving the trade count (caught by a reference check); two-phase exits did not test the stop at entry in the TP1 bar (PESS option); and on 2026-11-27 time exits that never reached TP1 were still credited the TP1 profit on the first half,
inflating every two-phase channel and index result (R1 now uses the exit price unless TP1 was reached; all affected scripts were rerun: forex conclusions unchanged, the apparent index edge disappeared). Engine limitation: segments are cut at 3-hour gaps, so a 4-hour smaller timeframe produces zero trades (D1/H4 pair not run).
Engine v2 (2026-11-29, after an external audit; `scripts/engine_exits.py`, `ENGINE_LEGACY=1` reproduces the old behaviour): same-candle breakeven check in all twelve two-phase simulators (it was missing in v2/double-touch/fib-inside copies), gap-aware stop fills in all of them, RSI exits at the next open, corrected random-walk drift and open-in-extremes, and one central `report()` that enforces the gates of section 9 and prints the reason for every failed gate (majority of instruments was documented but not coded; the benchmark gate was applied post hoc by 7 callers and by 13 not at all, see RESEARCH_INDEX.md). Unit fixtures with hand-computed R: `tests/test_engine_exits.py` (13 tests: gap through the stop, same-candle TP1+TP2, TP1 then gap, no TP1 credit on a time exit, short side, RSI next-open exit, null-model helpers, verdict gates).
Known and NOT yet fixed (audit items): segment ends use the last observed bar before a data gap (about 18 non-weekend gaps per pair in ten years; weekends are a known calendar), mid-candle highs and lows are the average of the bid and ask extremes (native mid candles were not fetched), no financing / commission / slippage / latency scenarios, no portfolio or margin simulation, no programme-wide multiple-testing correction across scripts, the holdout has been looked at repeatedly.
Unit tests cover the live add-ons and the engine fixtures (`tests/`, 590+ tests) but not the research scripts themselves.

## 12. Threats to validity (read before trusting any positive result)

1. Data snooping: many variants on one history. The Bonferroni bar counts the cells in a script, not the programme; the real number of looks is larger.
2. Holdout contamination: ideas chosen after seeing the sample (long-only, the 75/25 RSI lines, the first-30-minute window) make 2021+ a weaker test for that idea; scripts disclose this. A genuinely out-of-sample test needs new markets (replications on US2000 / Europe failed) or forward time.
3. Single vendor, practice-account data: live spreads, slippage and requotes differ; spreads at the 22:00-00:00 UTC rollover are large; the live add-ons act on a 5-minute scheduler, up to ~5 minutes after the signal bar.
4. Intrabar ordering is unknown; the stop-first rule is pessimistic but synthetic sub-steps in the null model are an approximation.
5. Cross-sectional dependence: instruments trade together; date clustering handles same-day correlation, not longer regimes.
6. Statistical power: edges of 0.05-0.1 R per trade need hundreds to thousands of trades to confirm; live forward tests only catch large failures.
7. The framework is self-assembled. Its components follow standard practice but the whole (thresholds, benchmark rule, R-based verdicts) has not been independently audited, and bugs have occurred.
8. Rules must be codable: discretionary judgement (context, news) is outside the tests; "no edge in the coded rule" is not "no edge".

## 13. Reporting and reproducibility

Run command and data layout are in each script's docstring (`venv/Scripts/python.exe scripts/<name>.py <data dir>`). Results go to `RESEARCH_INDEX.md` (one entry per family, standard verdict language) and `DEVELOPMENT_LOG.md` (details). Commit order: script with pre-registration, then results log. Random seeds are fixed in the scripts. Data directories are not in the repository; they are rebuilt with the fetch scripts.

## 14. Forward testing

Survivors are run live on the practice account behind off-by-default toggles with pre-registered stop rules (for example `src/rsi_open_addon.py`: stop if mean R < 0 after 100 closed trades or the last 30 trades average below -0.30). Position size is a quarter of normal risk. A forward result is compared with the backtest fill by fill (entry price against the signal-bar close, realised R against the research R on the same hours) to find execution differences.

## 15. Pointers (cited from memory; verify before relying on them)

- White (2000), "A Reality Check for Data Snooping"; Hansen (2005), "A Test for Superior Predictive Ability" - testing many rules against a benchmark.
- Harvey, Liu and Zhu (2016), "... and the Cross-Section of Expected Returns" - argue for a t-statistic above about 3 after many tests.
- Bailey and Lopez de Prado (2014), "The Deflated Sharpe Ratio"; Bailey, Borwein, Lopez de Prado and Zhu on the probability of backtest overfitting.
- McLean and Pontiff (2016), "Does Academic Research Destroy Stock Return Predictability?" - published effects shrink after publication.

## Appendix A. Script map

- Loader, anchors, spread widening: `research_vwap_ema_2026_11_22.py`, `research_orb10et_2026_11_21.py` (`widen`).
- Engine (`E`): `research_ema9_50_2026_11_22.py` - `prep` (ATR14, segments, `last`), `ema`, `resample_h1`, `stats`, `pval`, `win`, `widen_raw`.
- RSI breakout (`RB`): `research_rsi_breakout_2026_11_24.py` (`rsi_arr`, `simulate`); resampling `research_rsi_breakout_followup_2026_11_24.py`.
- Channel family (`PC`): `research_parallel_channel_2026_11_27.py` (channel, `MODES`, `report`, `weeks_of`, `date_of`, periods) and the `_tf`, `_fib`, `_breakout_v2`, `_breakout_backtest`, `_double_touch*`, `_confirmations`, `_rsi_channel_*`, `_bollinger_trend` scripts.
- US-open RSI: `research_rsi_opening_*`, `research_rsi_open_*`; live implementations `src/rsi_breakout_addon.py`, `src/rsi_open_addon.py`.

## Appendix B. Pre-registration template

```
Research, <date>. PRE-REGISTERED before any result was seen.
QUESTION / source of the idea
DATA (instruments, timeframes, period, bid/ask)
RULE (signal, entry, stop, target, exits, position limits, time stop)
GRID (cells) -> K, alpha = 0.05 / K
VERDICT (gross-edge and profitable criteria, minimum holdout trades)
SELF-TESTS (look-ahead, random walk, positive control)
DISCLOSURE (what was already known; what is post-hoc)
Run: <command>
```

## Appendix C. Worked example of the statistics

Four trades on two dates: R = +2.0, -1.0 (date A), -1.0, -1.0 (date B). n = 4, mean m = -0.25. Date sums of (R - m): A = (2.25) + (-0.75) = 1.50; B = (-0.75) + (-0.75) = -1.50. se = sqrt(1.5^2 + 1.5^2)/4 = 0.53. z = m/se = -0.47, one-sided p = 0.68 (no evidence of a positive mean).
With K = 12 cells a positive result needs p < 0.0042, i.e. z above about 2.64 on the date-clustered standard error, at least 150 holdout trades, positive discovery and holdout, both directions, spread x 1.2 and a one-bar delay positive, and the random-walk excess z >= 2.
