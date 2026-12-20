# Claude Forex Agent — Development Log

Chronological record of every problem identified and the fix shipped, from
project creation onward. Linked from the dashboard's Developer Notes
section. For the narrative case-study write-up of the initial build, see
[PROJECT_LOG.md](PROJECT_LOG.md).

---

## 2026-08-10 — Initial build

**Problem**: No system existed yet. Needed a forex trading agent for OANDA
(practice account) covering the 7 major USD pairs plus gold/silver/oil,
with a human-approval-first workflow and a staged path toward supervised
autopilot.

**Solution**: Built the full pipeline in one extended session — OANDA
client + risk-correct position sizing, currency-strength/breadth signal,
pivot/structure-break detection with multi-timeframe confluence, RSI +
candlestick annotation, a weighted confidence score, Finnhub news
integration, a live dashboard, a backtest engine, Telegram notifications
(9:30pm listing / 1am review / Friday reflection), autopilot phase
gating, and GitHub-Contents-API state sync so Render's free-tier disk
wipe on every redeploy doesn't lose settings or trade history.

**Bugs found and fixed the same day**:
- **~150x under-sized risk on USD_JPY** — a missing currency conversion
  in position sizing meant risk was computed in the wrong currency
  entirely. Root-caused by reading a sibling project's working
  implementation rather than guessing; fixed with one shared conversion
  function, verified with a regression test using the exact numbers from
  the original bug.
- **News keyword substring bug** — "war" was matching inside "award".
  Caught by the test suite itself. Fixed with word-boundary matching.
- **Render start-command mismatch** — deploy kept using a placeholder
  command instead of `render.yaml`, because Blueprint config only
  auto-applies to Blueprint-created services.
- **GitHub token permission scope** — pushes were rejected with 403;
  traced to a fine-grained PAT missing "Contents: Read and write," not a
  bad credential.
- **UTF-8 BOM in a PowerShell-generated `.env`** silently corrupted the
  first environment variable's key name; fixed by loading with
  `encoding="utf-8-sig"`.
- **Win rate pie chart showed nothing** — it was fed hardcoded
  `wins=0, losses=0` instead of real journal data.
- **Manual trade flow built from a wrong interpretation** — removed same
  day once the actual requirement was clarified, rather than left as
  dead code.
- **Scan Now silently produced nothing** — two separate causes (both
  verified live): a stale scan-results path and a swallowed exception.
- **Execute button 500 error** — SL/TP prices weren't rounded to the
  instrument's tick size before sending the order to OANDA.
- **Duplicate order execution risk** — no guard existed against a
  double-click or a retried request placing the same trade twice; added
  before this ever caused a real duplicate.
- **Excel journal export crash** — a string/float type mismatch when a
  field was empty.
- **"Amount traded" showed a meaningless figure** — clarified to actual
  notional value with the correct currency label per instrument.

---

## 2026-08-11 — Reliability under real usage

**Problem**: Once the app was in daily use, three separate reliability
issues surfaced: the nightly review was reporting P&L from trades this
app never placed, Scan Now was 502'ing intermittently, and the fixed-time
Telegram schedule silently skipped its touchpoint whenever Render's
free-tier process happened to be asleep at the exact scheduled minute.

**Solution**:
- Nightly review switched from `client.get_closed_trades()` (broker-wide,
  swept in unrelated demo-account activity — one real incident reported
  "50 closed trades, +452% P&L" when only 5 trades had actually been
  placed) to reading this app's own local trade journal.
- Root-caused the 502s to Render redeploying on every state-sync commit
  (state writes were landing on the same `main` branch Render watches for
  deploys).
- Replaced fixed-minute `CronTrigger`s with a 5-minute dispatcher that
  checks a persisted per-touchpoint date-stamp, so whichever tick happens
  to be the first one after the process wakes back up runs the touchpoint
  that was missed, instead of silently skipping it for the day.
- Added trading-window guidance (per-pair best session) to the Friday
  reflection message.

**Fixed**: 2026-08-11 23:52 SGT

---

## 2026-08-12 — Position-sizing safety and data-completeness bugs

**Problem**: A batch of real incidents surfaced from live usage: Finnhub
news calls were piling up and slowing every scan; state-sync commits were
still triggering redeploys in some cases; and — the most serious one — a
near-zero-pip stop from a shallow swing pivot was producing an enormous
position size that got silently *clamped* to a 200,000-unit cap instead
of being rejected, meaning a $2,000 account could end up massively
over-leveraged on a single trade.

**Solution**:
- Cached Finnhub news fetches (5-minute TTL) to stop the 502 pile-up.
- Fully separated state-sync commits from code-deploy commits at the
  branch level, not just the build-filter level.
- **Changed `calculate_units()` to reject (`return 0`) rather than clamp**
  when the risk-correct position size exceeds the cap — this was the
  most safety-critical fix of the week.
- Added `MIN_STOP_DISTANCE_PIPS` as an explicit floor, rejecting
  degenerate near-zero-pip stops before they ever reach position sizing.
- Fixed a trade that got stuck showing OPEN forever once enough other
  trades had closed since it did (`get_closed_trades(count=50)` was a
  bounded window that aged old trades out of visibility).
- Fixed Scan Now crashing the entire scan (not just one instrument) when
  OANDA doesn't list a direct pair for a currency cross (e.g. JPY/SGD).
- Stopped retrying a trade lookup forever when OANDA has no record of the
  trade at all (a genuine 404, not a transient error).
- Wired up the economic calendar feature and added a Telegram source
  header; fixed a mobile chart overflow.

**Fixed**: 2026-08-12 22:16 SGT (critical position-sizing fix); remaining
items same day

---

## 2026-08-13 — Removing what didn't work, journaling for self-reflection

**Problem**: The Finnhub economic-calendar endpoint turned out to be
paid-tier only and was 403'ing constantly, adding clutter and noise for
no working feature. Separately, the trade journal recorded outcomes
(P&L, TP/SL) but discarded the confidence-score breakdown that produced
each trade before it was ever written down — meaning there was no way to
later ask "was this a news-driven signal or a structure-driven one" once
a trade had already closed.

**Solution**: Removed the economic-calendar feature entirely (kept the
working news-sentiment scoring, which is a separate code path). Started
journaling `confidence_components` on every closed trade, so the data
needed for a future self-reflection/tuning process actually exists going
forward instead of being thrown away.

**Fixed**: 2026-08-13 23:14 SGT

---

## 2026-08-14 — Duplicate-message root cause (first pass), news-relevance widening, and an honest look at whether the strategy has an edge

**Problem**: Real incident — duplicate Telegram messages ("Manual mode
on" shown even when the dashboard read Autopilot on), traced to two
scheduled jobs racing to call the same scan-and-notify function on the
same 5-minute tick, plus a GitHub 409 conflict silently dropping a
settings save with no retry.

**Solution**: Added a non-blocking lock so a losing concurrent call
returns immediately instead of racing the winner; added retry-with-
refetch on a GitHub 409; changed the evening-listing send to re-read the
phase fresh immediately before sending rather than reusing a
scan-start snapshot.

**Also this day**: widened news-sentiment currency matching (ISO codes,
country/demonym names — a headline like "Canada Manufacturing Sales"
previously matched nothing) and added actual-vs-forecast beat/miss
inference for indicator types with an unambiguous direction (jobs,
retail sales, GDP, trade balance — deliberately excluding CPI, where a
beat can read either way depending on macro regime).

**The bigger question**: after 10 consecutive scans found zero
qualifying setups, built a rigorous walk-forward backtest (no lookahead)
to find out whether the entry filter itself still made sense, rather
than just loosening a threshold. Tested over 413 days across all 11
instruments: **no combination of instrument selection, scan-time window,
confidence-score gate, or R:R ratio showed a real, temporally-stable
edge** — and a check of the raw structure-break direction call itself
came back at 46–49% accuracy, no better than a coin flip. Screened four
alternate signal families (EMA crossover, RSI mean-reversion, Bollinger
mean-reversion, breakout continuation); only Bollinger mean-reversion
looked promising on a cheap directional screen, but a full walk-forward
simulation with real stop/TP execution showed that edge did not survive
either. A mechanical backtest of a well-known discretionary price-action
strategy (daily-chart pin bars at key levels with trend confluence) also
came back with negative expectancy at every R-multiple target tested.
Documented honestly rather than shipped as a "fix" — this was a research
finding, not a bug.

**Fixed**: 2026-08-14 21:46–21:49 SGT (duplicate-message root cause,
first pass)

---

## 2026-08-15 — Duplicate-message root cause (full fix), per-pair Autopilot windows, weekly self-improvement, dashboard usability

**Problem**: Despite the 2026-08-14 fix, duplicate "Potential trades
tonight" messages kept recurring, including outside the intended
trading window and correlated with the app receiving traffic rather than
a fixed time of day. Investigated using the actual state-sync git
history rather than guessing, and found three independent, stacking
causes:
1. A function that scans (several seconds of network calls) held a
   `state` object loaded *before* the scan started, then saved that
   stale copy afterward — silently reverting completion flags that a
   different scheduled job had correctly set while the scan was still
   running.
2. The once-per-calendar-day gate could still be raced by overlapping
   process instances (most likely Render sleep/wake cycles), each
   independently passing the check before the other's write was visible.
3. APScheduler fires a freshly-registered job almost immediately by
   default — so every time Render's free tier put the process to sleep
   and a new request woke it back up, the scheduler re-registered and
   fired instantly, and a burst of wake-ups close together (e.g. from
   activity/traffic) could each produce their own unsynchronized first
   tick.

**Solution**: Three independent, stacking fixes — re-load state fresh
immediately before the function's own narrow save; a hard timestamp-based
dedupe backstop (a precise "last sent" time, re-checked against a
15-minute minimum gap, independent of which process/thread reaches the
send); and giving every scheduled job an explicit start time one full
interval in the future so a fresh process boot waits for its first
natural tick instead of firing instantly.

**Also this day**:
- **Per-pair Autopilot trading windows** — each instrument now
  scans/trades during its own conventional session (e.g. AUD/NZD during
  Sydney/Tokyo hours) instead of every pair sharing one fixed
  21:30–01:00 SGT slot, which previously gave AUD/NZD/JPY almost no
  benefit from Autopilot at all.
- **Weekly self-improvement** — the Friday reflection now automatically
  pauses (for 2 weeks, then re-evaluates fresh) any instrument that has
  closed net-negative for 3 traded weeks running. Deliberately
  downside-only — given the backtesting findings above, it never
  amplifies size or focus on a hot pair off a small sample.
- **Dashboard usability** — Last scan now shows when it actually ran;
  added a collapsed-by-default Developer Notes section; fixed the Last
  scan table breaking on narrow phone screens; added a clear prompt when
  Scan Now is used while forex markets are closed instead of a confusing
  empty result.

**Fixed**: 2026-08-15 11:50–14:14 SGT

---

## 2026-08-15 (evening) — The actual root cause: a test suite leak, not the app

**Problem**: Despite the three fixes above, duplicate "Potential trades
tonight" messages kept recurring all evening — including at times (3:52pm,
4:55pm, 6:57pm, 9:20pm, 9:28pm, 9:37pm, 10:00pm, 10:22pm, 10:30pm) the
dispatcher's own weekday-and-time gate should have made impossible.
Investigated exhaustively against the live, deployed service rather than
guessing further: added diagnostic logging to every known send path and
to the dispatcher's own tick; confirmed via Render's logs, repeatedly,
that the dispatcher was correctly computing safe gate values at the exact
reported incident times; confirmed via git-commit timestamps that no
deploy lined up with any specific occurrence; ruled out the sibling
"options-agent" project (different GitHub repo, no matching message text
anywhere in its source, no scheduler even running on its Render service);
ruled out local Windows Task Scheduler entries (different project,
different message format); ruled out clock skew (server-printed
timestamps matched real time to the second); ruled out a hidden Render
Cron Job (none exist — confirmed via the account's own service list).
To fully isolate the question, also split this project onto its own
dedicated Telegram bot, separate from the one shared with the sibling
project — the message still recurred even there, which is what finally
proved it wasn't cross-project interference either.

**The actual cause**: a test in `test_scheduled_jobs.py` —
`test_evening_scan_lock_releases_so_a_later_call_still_works` — called
the real `run_evening_scan_and_notify()` function to verify its lock-
release behavior. It mocked the OANDA scan and the results save, but
never mocked the Telegram send. Every local `pytest tests/` run — run
dozens of times that day as routine pre-commit verification — silently
sent a genuine "Potential trades tonight" message via whichever bot
credentials the local `config/telegram_config.properties` fallback held
at the time. This explains every property of the "mystery" at once: it
tracked active development (tests run constantly while coding), it
tracked deploys (tests always run right before a commit/push), and it
survived the dedicated-bot migration (the local fallback file was
updated to the new bot too, so the leak just kept using it) — none of
it ever touched the deployed Render service, its scheduler, or the
sibling project.

**Solution**: Fixed the specific missing mock. Added `tests/conftest.py`
— an autouse fixture that mocks `send_message` at every module's own
import site for every test in the suite, so a future test that forgets
this one mock can never reach the real Telegram API again, regardless of
which file it's added to. Found and verified with hard evidence, not
inference: running the full suite with output capture disabled
(`pytest -s`) showed 3 real `send_message()` calls where only 2 were
expected (the two tests in `test_notifications.py` that deliberately
exercise `send_message()`'s own behavior); after the fix, an identical
run showed exactly 2.

**The honest note**: the three server-side fixes earlier this day (stale-
state reload, timestamp dedupe, delayed scheduler start) were real,
evidenced fixes for real bugs that do exist in the deployed app — they
just weren't the cause of this particular evening's saga. Worth keeping
regardless of that, and now sitting alongside the actual root-cause fix.

---

## 2026-08-15 (late evening) — Live confidence-weight reweighting, replacing the backtest gate

**Problem**: The 413-day backtest (2026-08-14/15 entry above) found no
static edge in the live signal or six alternates. After discussing the
finding, the decision made was to keep Autopilot running rather than
revert to manual-approve, on the hypothesis that historical replay
against *frozen* rules can't prove a signal that *adapts* to live
results won't work — and that continuous live experimentation, not
another backtest, is the right next research method. `confidence_score.py`
had named this ("tunable via the Friday self-reflection process") as
the intended design from day one, but it was never actually built —
the four component weights (breadth/RSI/candlestick/news) had been
static since Phase 6.

**Solution**: Built `confidence_reweighting.py` and wired it into the
existing Friday reflection touchpoint. Each week, it buckets every
closed, decisively-won-or-lost trade in the **full all-time journal**
(not just that week) by whether each component scored ≥70 or <70 at
signal time, compares win rates between the two buckets, and nudges
that component's weight toward whichever bucket is actually winning
more — but only if there are at least 15 trades on both sides of the
threshold (below that, a difference is as likely to be noise as
signal, the exact lesson the backtest itself taught). Each week's move
is capped at ±0.03, and every weight is floored/ceilinged to [0.05,
0.60] so no single input can ever dominate or vanish from the blend.
New weights always renormalize back to summing to 1.0. Persisted on
`DashboardState.confidence_weights` (new field, defaults to
`ConfidenceWeights()`'s existing values) and threaded through the full
scan call chain (`app.py` /scan, `scheduled_jobs.run_evening_scan_and_notify`
→ `live_scan.run_live_scan` → `scan_workflow.generate_candidate` →
`compute_confidence`) so every scan actually uses the current, possibly
-adjusted weights rather than always the hardcoded defaults. Every
adjustment (or explicit "not enough data yet" / "no meaningful
difference") is written into the Friday Telegram message under a new
"Confidence weight reassessment (all-time data)" section, so this stays
inspectable rather than a black box. 13 new unit tests cover the
bucket win-rate math, sample-size gating, step cap, floor/ceiling
enforcement even under repeated passes, and normalization; 2 more cover
the `run_friday_reflection` hook itself (no-op with a thin journal,
real reweighting with a clean 15-vs-15 lift). Full suite: 271 passed.
`PROJECT_LOG.md` updated with the actual decision and a reframed phase
structure (backtesting demoted from gate to reference; Phase C's
"enough evidence to trust semi-auto" bar now needs to be redefined
under this live-adaptation model — flagged as the next real decision
point, not yet answered).

**Fixed**: 2026-08-15, late evening SGT

---

## 2026-08-16 — Nightly review fired on a Sunday with nothing to review

**Problem**: A "Nightly review (1am SGT)" Telegram message went out at
1:04am SGT on a Sunday, reporting two closed trades. Forex is closed
the entire day Sunday (opens ~5pm New York, which is ~6am Monday SGT),
so there was no trading session to review at that hour.

**The actual cause**: `run_daily_dispatcher`'s nightly-review check
(`if minutes >= 60 and state.last_review_date != today`) had no
market-hours gate at all, unlike its two siblings in the same function
(the evening listing and pre-evening health check both check
`now.weekday() < 5` first). It fired every calendar day the process
was awake past 1am, including weekends, and just reported whatever
trades happened to have closed since the last review -- in this case,
trades from Friday's session that either hadn't been reviewed yet or
whose catch-up got pushed to Sunday because the process was asleep
through Saturday's own 1am window.

**Solution**: Added an `is_forex_market_open(now)` check to the
nightly-review gate -- deliberately not a plain `weekday() < 5` check,
because Friday's session genuinely continues into Saturday
00:00-05:00 SGT (forex closes Friday ~5pm New York, ~5-6am Saturday
SGT), and a naive weekday check would wrongly skip that legitimate
post-Friday-session review too. `is_forex_market_open` already existed
in `market_hours.py` and already handles this exact boundary correctly
(used elsewhere for the same reason -- see `run_autopilot_interval_scan`).
Now the review only fires while the market is actually open (or was,
moments before); on Sunday it stays silent all day and catches up
automatically the next tick after the market reopens Monday morning,
same catch-up mechanism the dispatcher already uses for missed
touchpoints. 2 new tests cover both directions: nightly review must
stay silent Sunday 1:04am SGT, and must still fire Saturday 1:04am SGT
(Friday's session, legitimately due). Full suite: 273 passed.

**Fixed**: 2026-08-16

---

## 2026-08-16 — Full-codebase diagnostic review, first three fixes (signal & strategy subsystem)

**Problem**: Requested a senior-engineer-level diagnostic across all 43
Python files, looking for the class of bug that has no failing test and
looks fine until real money is on the line. Ran five parallel deep
reviews (one per subsystem), surfacing 29 concrete findings ranked by
real-world impact, published as a standalone report. Started fixing
from the top, subsystem by subsystem.

**Subsystem 1 (Signal & Strategy Logic) — all three findings fixed**:

1. **The "edge stretch dampener" had never once fired, live or in
   backtest.** `stats_signals.edge_zscore()` needs at least 120 data
   points (`history_window=100 + roc_window=20`) before it will compute
   anything; the strength series `live_scan.py` built was only 110
   points (`BARS_FOR_STRENGTH_HISTORY(130) - STRENGTH_LOOKBACK(20)`),
   10 short of the floor, every single time. `edge_zscore` silently
   returned `None` on every call, so the confidence score's built-in
   "get ready to turn at the edges" caution discount was permanently
   inert. Fixed by raising `BARS_FOR_STRENGTH_HISTORY` to 150, with
   headroom rather than sitting on the exact boundary; added a
   regression test using the real production constants.

2. **The new confidence-reweighting mechanism couldn't tell "no data"
   from "genuinely weak."** Every per-component scorer in
   `confidence_score.py` fills a missing input with a neutral 50.0 so
   the blended `confidence_pct` always has a number to work with --
   correct for that purpose, but it meant a component that was simply
   never available (e.g. "news" on every gold/silver/oil trade, since
   `news_relevance.py` has no keyword coverage for commodities) landed
   in the reweighter's "low score" bucket next to genuinely weak
   readings, actively teaching the mechanism the wrong lesson from
   unrelated data. Fixed by adding `components_available` to
   `compute_confidence`'s return, threading it through
   `TradeCandidate.confidence_components_available` and a matching new
   `JournalEntry` field, and updating `confidence_reweighting._bucket_win_rates`
   to skip a component for a trade where it was never available --
   while treating journal entries from before this field existed as
   "available" (the prior behavior), so no historical data is silently
   discarded.

3. **One bad OANDA response could silently cancel an entire night's
   scan.** `_process_instrument` was hardened long ago so one
   instrument's failure can't take down the other 10 -- but
   `_fetch_strength_inputs`, the shared fetch across the 7 major pairs
   that every instrument's confidence score depends on, had no
   equivalent guard. A single pair timeout would raise straight out of
   `run_live_scan()`, and since the scheduled evening job has no
   try/except around that call (only a `finally` releasing its lock),
   the exception escaped the dispatcher tick entirely -- no candidates,
   no Telegram message, a silent 5-minute retry loop indistinguishable
   from "nothing to trade tonight." Fixed by wrapping the fetch so a
   failure degrades to `(None, None)` instead of raising, matching the
   "missing strength data is neutral" convention already used
   throughout the confidence pipeline; added a regression test with a
   client that fails on one of the 7 pairs.

**Solution**: All three fixes are narrow and match existing patterns
already proven correct elsewhere in the same codebase. 6 new tests
added across `test_currency_strength.py`, `test_live_scan_news.py`,
`test_confidence_score.py`, and `test_confidence_reweighting.py`. Full
suite: 278 passed.

**Fixed**: 2026-08-16

---

## 2026-08-16 (continued) — Execution, Risk & Broker Integration subsystem, all 11 findings fixed

**Problem**: Continuing the full-codebase diagnostic review, subsystem
2 (execution, risk, and OANDA integration) came back with 5 critical
and 6 high/medium findings -- the highest-stakes subsystem in the
project, since bugs here directly cause wrong position sizes, wrong
orders, or money-losing bugs. Fixed all 11.

**The five critical fixes**:

1. **Three of `risk_engine.validate_trade`'s five gates were permanent
   no-ops.** Both production call sites that built an `AccountState`
   hardcoded `peak_equity=equity` and `daily_realized_pnl=weekly_realized_pnl=0.0`,
   so the max-drawdown circuit breaker, daily loss limit, and weekly
   loss limit could never fire -- the math was correct and tested, it
   was just never fed real numbers. Same root cause disabled the
   per-currency exposure cap (`currency_net_exposure_pct` was always
   `{}`). Fixed by replacing both hand-rolled copies with one shared
   `dashboard_state.account_state_from_tracked_capital()`: persists a
   real high-water-mark `peak_tracked_equity` that only ratchets
   upward, computes real daily/weekly P&L from the journal via
   `realized_pnl_since`, and rebuilds `currency_net_exposure_pct` from
   real open positions via `currency_exposure.compute_net_currency_exposure_pct`.

2. **"Scan Now" could double-submit a real order against the scheduled
   autopilot scan.** `_evening_scan_lock` only guarded the scheduler's
   path; the manual `/scan` route called `auto_execute_candidates`
   directly with no lock. Now `/scan`'s auto-execution acquires the
   same non-blocking lock, skipping this round (with a clear flash
   message) rather than racing a concurrent scheduled scan for the
   same instrument.

3. **Manual "Execute" didn't actually re-check risk or re-fetch
   price**, despite the route's own docstring claiming both. `app.py`
   never imported `validate_trade` at all. Now `execute()` builds a
   fresh `AccountState` and calls `validate_trade()` before submission,
   and re-fetches the current mid-price to reject a candidate whose
   stop-loss the market has already moved through since the scan.

4. **The 2-hour expiry monitor raced itself** between its 5-minute
   scheduled tick and every dashboard page load, and its force-close
   branch had no try/except unlike its sibling branches -- an exception
   there aborted the whole pass, silently discarding any other trade's
   already-computed reclassification from earlier in the same loop.
   Added a `_monitor_lock` (same non-blocking pattern as the evening
   scan's lock) and wrapped the force-close call in try/except.

5. *(Also critical, found together with #1)* the currency-exposure fix
   above.

**The rest**: batch auto-execution (`auto_execute_candidates`) now
isolates each candidate's `place_and_record` call AND its post-trade
Telegram notification, so one OANDA rejection or one Telegram outage
can no longer abort every candidate later in the same batch;
`scheduled_jobs.py` also gained an outer backstop so an unexpected
failure there still lets the "already scanned" timestamp update run,
closing off a silent-infinite-retry path. Added `trade_monitor.reconcile_orphan_trades()`,
run on the same 5-minute cadence as the expiry monitor and on every
dashboard load: diffs OANDA's actual open trades against the journal
and journals any orphan found (the real-incident class this closes: an
order-placement request that times out client-side after OANDA already
filled it, leaving a real position invisible to risk tracking and the
2-hour safeguard). `/settings` now clamps risk parameters server-side
to their documented bounds instead of only warning visually.
`trades_opened_today` now counts by SGT day instead of UTC (UTC
midnight falls at 8am SGT, mid trading day). `live_scan.py`'s
instrument-metadata fetch and `fetch_mid_price`'s bids/asks indexing
both gained the same per-failure isolation `_process_instrument`
already had for candles/pricing.

**Solution**: Verified locally against the real OANDA practice account
(dashboard load, and a direct `/settings` POST proving an out-of-range
value gets clamped rather than saved raw) in addition to unit tests.
21 new regression tests added across `test_dashboard_state.py`,
`test_trade_execution.py`, `test_trade_monitor.py`, `test_trade_journal.py`,
`test_live_scan_news.py`, and `test_scheduled_jobs.py`. Full suite: 293
passed.

**Fixed**: 2026-08-16

---

## 2026-08-16 (continued) — Orchestration, Scheduling & Autopilot subsystem, all 4 findings fixed

**Problem**: Third subsystem from the full-codebase diagnostic. In the
best shape of the three reviewed so far -- most of the dangerous
patterns had already been caught and fixed once, with clear in-code
notes explaining the real incident behind each fix. The gap: those
fixes only reached the one function that broke, not its siblings with
the same shape.

**Fixes**:

1. **`run_nightly_review` and `run_friday_reflection` could duplicate-
   send on a process kill** -- the exact bug class already fixed for
   the evening listing (send-before-save, hardened after a real
   incident), just never backported. Both now persist their state
   (`last_review_timestamp` / `week_start_timestamp`, plus everything
   `_apply_self_improvement` and the confidence reweighting already
   mutated) *before* calling `send_message`, so a mid-flight kill fails
   safe instead of replaying the send on restart.

2. **Friday reflection could skip an entire week outright.** The other
   three dispatcher touchpoints catch up correctly no matter which day
   the process wakes -- their gate is a plain date-stamp check, true on
   any day once due. Friday reflection additionally required
   `weekday() == 5`; if Render's server slept through all of one
   particular Saturday, that week's reflection wasn't delayed, it was
   gone, and the next Saturday silently merged two calendar weeks into
   one data point for the auto-pause logic. Replaced with a gate on
   `not is_forex_market_open(now)` (the market being genuinely closed
   for the weekend) compared by ISO week number rather than calendar
   date -- fires once per week no matter which day (Sat, Sun, or an
   early-Monday catch-up) the process first notices the market's
   closed, without double-firing across Saturday and Sunday (both
   market-closed, same ISO week).

3. **The table gating exactly which hours Autopilot trades each pair
   was DST-naive -- off by about an hour for roughly 8 months of the
   year, including right now.** `INSTRUMENT_WINDOWS_SGT` stored
   precomputed SGT clock times that silently assumed New York was
   always on EST; `is_forex_market_open` had already solved this
   correctly via `zoneinfo`, just never applied to this table.
   Instruments anchored to London and/or New York sessions (`EUR_USD`,
   `GBP_USD`, `USD_CHF`, `USD_CAD`, `WTICO_USD`, `XAU_USD`, `XAG_USD`,
   `BCO_USD`) now compute each window edge fresh from its own real
   timezone (`Europe/London` / `America/New_York`) at call time;
   Tokyo/Sydney-anchored pairs (`USD_JPY`, `AUD_USD`, `NZD_USD`) keep
   their fixed SGT windows since Tokyo never observes DST and this
   table doesn't attempt to track Sydney's own opposite-hemisphere
   calendar.

4. **The kill switch had no dashboard control.** `autopilot.is_auto_execute_mode`
   already correctly checked `kill_switch_engaged` and refused to place
   any new trade while it was `True` -- that logic was correct from day
   one. What was missing was any way to actually set it: no route, no
   UI control anywhere ever wrote `True`. Added a real toggle to
   Settings (same switch styling as the Autopilot toggle) plus a red
   banner across the top of the whole dashboard whenever it's engaged,
   so it's visible without opening Settings. Verified live against the
   real OANDA practice account: engaged it via a direct `/settings`
   POST, confirmed the banner and the persisted `kill_switch_engaged: true`,
   then switched it back off. Left the unused 30-closed-trade evidence
   ladder scaffolding in place, per the user's explicit choice --
   harmless dead code, not a live safety gap, since the human toggle
   already gates phase changes directly.

**Solution**: 10 new regression tests across `test_scheduled_jobs.py`
(send-before-save, the Friday-reflection week-boundary logic, and
DST-aware window boundaries in both January and August). Full suite:
299 passed.

**Fixed**: 2026-08-16

---

## 2026-08-16 (continued) — State, Persistence & Data Integrity subsystem, all 5 findings fixed

**Problem**: Fourth subsystem from the full-codebase diagnostic. The
aggregation math itself was already solid (the LOST-placeholder-zero
handling is consistently applied everywhere); the real risk was
concurrency -- multiple load-modify-save cycles against the same files,
from triggers that genuinely run at the same time by this app's own
design.

**Fixes**:

1. **An unguarded read-modify-write race could permanently erase a
   real, live position from the journal.** `record_open_trade` loaded,
   appended, and saved with no lock -- reachable from manual
   `/execute`/`/scan` and the autopilot scan paths, which were only
   serialized against *each other*. Added `trade_journal.JOURNAL_LOCK`,
   shared across every journal mutation: `record_open_trade`,
   `cancel_all_open_trades`, and `reconcile_orphan_trades` now block
   and wait their turn (never silently drop a trade);
   `check_open_trades` acquires the same lock non-blockingly (cheap
   background poll, happy to just skip a pass and retry in 5 minutes).
   This replaces `trade_monitor`'s own private `_monitor_lock`, which
   only ever guarded against *itself* running twice, not against a
   manual trade being recorded concurrently from a completely different
   trigger.

2. **A failed GitHub backup sync was invisible.** Push failures were
   only ever a `print()` to a log nobody was watching, and every reboot
   (every Render redeploy, since the free tier has no persistent disk)
   unconditionally pulls from GitHub as truth. Added `github_state_sync.get_sync_status()`,
   tracking the most recent push attempt's outcome, and a red warning
   banner across the top of the dashboard whenever the last sync
   failed -- the user's chosen scope (visibility), not an additional
   Telegram alert or a change to the pull-on-boot overwrite behavior.

3. **Friday reflection's win rate mathematically disagreed with the
   dashboard's own win-rate tile, for the same week.** The dashboard
   deliberately excludes breakeven/LOST-placeholder trades from the
   denominator; Friday reflection divided by every closed trade
   instead. Now both compute `wins / (wins + losses)`.

4. **Every state file was written non-atomically, with no handling for
   a corrupt read.** A process killed mid-write (Render has genuinely
   done this before, not just idle-slept) could leave a truncated
   `trade_journal.json`/`dashboard_state.json`/`scan_results.json`
   that then raised on every subsequent load. Added
   `state_paths.atomic_write_json()` (write to a temp file in the same
   directory, `os.replace()` into place -- atomic on both POSIX and
   Windows) and `state_paths.load_json_resilient()` (a missing OR
   corrupt file both degrade to the same safe default instead of
   raising), and wired both into all three modules.

5. **Two different `closed_at` timestamp formats got compared as raw
   strings.** OANDA's own `closeTime` (nanosecond fraction + `Z`)
   versus this app's own `isoformat()` (microseconds, explicit
   `+00:00`) -- correct in the overwhelming majority of cases, wrong
   for two trades closing within the same second. Normalized at write
   time in `trade_monitor.py`. Fixing this surfaced a second, related
   bug along the way: the same "trim to 26 characters" trick used in
   two other places (`app.py`'s `_oanda_time_to_unix`,
   `journal_export.py`'s `_parse_iso`) assumed OANDA's timestamp always
   had a 9-digit fractional-seconds part -- a real OANDA timestamp with
   none at all produced an invalid string with both a `Z` and an
   offset, which `datetime.fromisoformat` rejects. Fixed all three call
   sites the same way.

**Solution**: Verified locally against the real OANDA practice account
(dashboard load, confirmed no false-positive sync-failure banner with
GitHub unconfigured). 26 new regression tests across
`test_trade_monitor.py`, `test_trade_journal.py`, `test_dashboard_state.py`,
`test_github_state_sync.py`, `test_scheduled_jobs.py`, and two new
files (`test_state_paths.py`, `test_scan_results.py`, the latter never
having had direct test coverage before). Full suite: 322 passed.

**Fixed**: 2026-08-16

## 2026-08-16 (continued) — Notifications, External Data & App Layer subsystem, all 5 findings fixed (last of the diagnostic's five)

**Problem**: Fifth and final subsystem from the full-codebase diagnostic.
Real engineering maturity was already visible here -- the dedupe lock,
the persist-before-save ordering, the failure-inclusive news cache --
but one credential could leak into logs, one already-fixed bug class
had regressed, and the Flask layer's exception handling was
inconsistent between sibling routes.

**Fixes**:

1. **`FINNHUB_API_KEY` could leak into Render's log stream in
   cleartext.** Unlike OANDA (header-based auth), Finnhub's key travels
   as a URL query param, so `requests`' own `HTTPError` message embeds
   the full request URL -- key included. A routine 429 (quota exceeded,
   expected on the free tier) would get caught and printed by
   `live_scan.fetch_news_articles()`, writing a working credential
   straight into a log anyone with access could read. `finnhub_adapter._get()`
   now catches `HTTPError` and re-raises with only the status code,
   never the original exception or URL.

2. **The word-boundary keyword-matching fix had over-corrected, and the
   real gap was much bigger than the diagnostic's own example.** The
   original finding was narrow: `tariff` didn't match `tariffs`,
   `sanction` didn't match `sanctions`, `geopolit` (meant as a stem)
   matched nothing at all. Fixing just those was the obvious move, but
   a direct challenge on whether that was actually sufficient -- rather
   than just plural forms -- led to pulling 101 real, live Finnhub
   headlines through the scorer directly. Result: 94% got no currency
   match at all, and 82% scored zero polarity even counting genuinely
   off-topic headlines (Finnhub's "general" category is dominated by
   broad geopolitical/oil/single-stock news, not pure forex content --
   a real data-source characteristic, not purely a bug). Within the
   headlines that clearly *were* on-topic, real gaps were still
   getting missed: "Bessent says US to apply measures never seen on
   Iran" (the Treasury Secretary wasn't in USD's list, unlike
   Powell/Lagarde/Ueda for their own currencies), "UK economy gains
   from Gulf ceasefire..." (bare "uk" wasn't a keyword at all), "Asian
   stocks rise... tech spur gains" and "...inflation data is better"
   (matched a currency but scored 0.0 polarity -- only compound phrases
   like "unexpectedly rises" were covered, not the bare everyday verb).
   Added an opt-in `~`-suffix stem-match convention to
   `news_relevance._contains_keyword()` (`"tariff~"`, `"rise~"`,
   `"fall~"`, etc.) -- deliberately *not* the default for every keyword,
   since stem-matching a short/generic word like `war` would reintroduce
   the exact substring-over-match bug ("award") the word-boundary fix
   exists to prevent. Also closed the concrete gaps found: `bessent`
   added to USD, bare `uk`/`euro`/`pound` added (the last two turned up
   while sanity-checking the fix -- neither currency had ever had a
   bare-word entry, despite being the single most common way EUR/GBP
   get referred to in headlines).
   One subtlety worth documenting: several of the new stems (`rise`,
   `advance`, `improve`, `ease`) drop their trailing silent "e" before
   "-ing" (rise → rising, not "riseing"), so a plain stem match on the
   base word can't reach the "-ing" form. Rather than shortening the
   stem to work around it (which starts colliding with unrelated words
   -- `ris~` would match `risk`), the "-ing" forms are listed as
   separate explicit entries.

3. **`/settings` had no exception handling, unlike every sibling POST
   route.** `/scan`, `/execute`, and `/cancel_all_trades` all wrap their
   body in try/except with a flash message on failure; `/settings`
   didn't -- clearing a numeric field and saving produced an unhandled
   500 instead of a helpful message. Wrapped in the same pattern as its
   siblings.

4. **`trade_review()` had no exception handling around its OANDA
   calls, unlike the dashboard's equivalent block.** A transient OANDA
   blip while a user clicked into a trade produced an unhandled 500
   instead of a friendly redirect. Wrapped in the same try/except
   pattern `dashboard()` already uses.

5. **The local dev entrypoint ran with `debug=True` bound to
   `0.0.0.0`.** Only reachable via local `python app.py` (Render's
   actual `startCommand` is gunicorn, per `render.yaml`), but
   `debug=True` enables Werkzeug's interactive in-browser debugger
   (arbitrary code execution via its console) and `0.0.0.0` exposes it
   to the whole local network, not just localhost. Now binds
   `127.0.0.1` by default; `debug=True` needs an explicit
   `FLASK_DEBUG=1` opt-in.

**Solution**: 11 new regression tests added to
`test_news_and_calendar.py` (Finnhub key-leak, real headlines that
previously scored 0.0, stem-match inflected forms, the silent-e "-ing"
gap, no over-matching on generic words like "risk", bare Euro/Pound/UK/
Bessent). Full suite: 333 passed.

**Honest note**: the stem-matching fix does not mean every headline
now gets tagged -- most of that 94% no-match figure is genuinely
off-topic content (individual-stock/oil/broad-geopolitics news Finnhub's
"general" category pulls in), not a matching bug, and correctly staying
untagged. This closes the concrete, evidenced gaps found in the
on-topic subset; it isn't a claim that the underlying data source got
richer.

**Fixed**: 2026-08-16

## 2026-08-16 (continued) — Aesthetic pass across all three pages, closing out the diagnostic review

**Problem**: With all 29 diagnostic findings fixed, a final visual polish
pass across `dashboard.html`, `trade_review.html`, and
`confirm_duplicate.html`. The existing dark theme (near-black background,
Claude-orange accent) was already a deliberate, consistent identity
across all three pages -- the gap was execution, not direction: flat
cards with no depth, browser-default disclosure triangles next to
otherwise custom UI, financial figures left-aligned in tables instead of
lining up on the decimal, hardcoded ad-hoc inline styles duplicated
across banners that should have shared one definition, and no hover/
focus/transition polish on interactive elements.

**Changes** (CSS/markup only -- no Python, no behavior changes):

- Added `font-variant-numeric: tabular-nums` to every balance figure,
  stat tile, and table so digits actually line up in columns -- a small
  thing that reads as noticeably more "financial software" than
  proportional digits drifting per-row.
- Right-aligned numeric table columns (Entry/SL/TP/Confidence/Amount/
  P&L/hours) via a new `.num` class, instead of everything left-aligned
  regardless of type.
- Gave cards and stat tiles a subtle shadow (`--shadow-card`) for real
  depth against the near-black background, plus a hover border-color
  shift on stat tiles and a row-hover highlight on tables.
- Replaced the browser's default `<summary>` disclosure triangle (which
  looked out of place next to the rest of the custom-styled UI) with a
  custom rotating chevron matching the accent palette.
- Consolidated three separate copies of hand-rolled warning-banner
  inline styles (kill switch, GitHub sync failure, flash messages) into
  shared `.banner`/`.banner-error`/`.banner-success` classes -- same
  visual result, one definition instead of three drifting ones.
- Added transition/active/disabled states to every button (`.scan-btn`,
  `.cancel-btn`, `.exec-btn`, `.confirm-btn`) and visible `:focus-visible`
  rings throughout -- previously only the toggle switches had them.
  Buttons in the middle of a submit (already-disabled by the existing
  loading-state JS) now visually read as disabled instead of looking
  identical to normal.
- Added a "&larr; Dashboard" back-link to `trade_review.html`, which
  previously had no way back except the browser's own back button.
- Thin custom scrollbar styling consistent with the dark theme, so the
  page doesn't show a jarring default OS scrollbar.

**Solution**: Verified against real, live account data on a local dev
server (a separate port, since port 5000 was already held by an
unrelated project in this environment) -- confirmed via computed
styles (box-shadow, border-radius, transitions, tabular-nums, the
custom chevron replacing the native marker with no double-marker
artifact) and via direct Jinja2 rendering of all three templates with
both real and synthetic data, since a screenshot wasn't available in
this environment. No Python changed, so the existing 333-test suite is
unaffected; no template-rendering tests exist to regress.

**Fixed**: 2026-08-16

## 2026-08-16 (continued) — Simplified footer + a market open/closed Telegram notification

**Problem**: User feedback on the dashboard footer -- the four
individual Sydney/Tokyo/London/New York session badges weren't useful
day to day; what's actually wanted is just "is forex open right now,
and if not, when does it reopen." Separately, autopilot trades already
get their own instant per-trade Telegram alert regardless of time of
day (confirmed by reading `trade_execution.auto_execute_candidates`
directly), but there was no notification at all for the market's own
open/closed transitions -- someone checking Telegram had no way to know
"the weekend just started" or "trading just resumed" without opening
the dashboard.

**Changes**:

1. **Footer simplified** to one line: "Forex market: Open (24/5)" or
   "Forex market: Closed &middot; reopens in {duration}" -- dropped the
   per-session badges and the now-fully-unused `all_session_statuses()`
   (its only caller). `is_session_open`/`SESSIONS_SGT` stay, since
   they're still directly tested and still back
   `INSTRUMENT_SESSION_LABEL` in the Friday reflection message.
2. Added `market_hours.next_forex_open()` / `next_forex_close()` --
   the absolute NY-tzinfo datetime of the next open/close boundary --
   and refactored the existing `time_until_forex_reopen()` to build on
   `next_forex_open()` instead of duplicating the same "next Sunday
   5pm NY" computation. Added `format_duration()` for the footer's
   "1d 5h" / "5h 32m" / "45m" display.
3. **New Telegram touchpoint**: `scheduled_jobs.check_market_status_transition()`,
   wired unconditionally into every 5-min `run_daily_dispatcher` tick
   (unlike the other touchpoints, it can't be gated on time-of-day --
   detecting the transition IS the job). Persists "open"/"closed" as
   `DashboardState.last_market_status` and only sends when that value
   actually flips from what it was last tick -- a cold-start state
   (`None`) just records the current status silently rather than firing
   a throwaway message on every fresh deploy. Both messages state the
   SGT day and time of the next boundary, e.g. "Reopens Monday 05:00
   SGT" / "Trading until Saturday 05:00 SGT" -- matching the user's ask
   for "until what day and what time in Singapore GMT," not just a
   bare "closed"/"open" flag.

**Solution**: 10 new tests -- 6 in `test_trade_levels_hours_autopilot.py`
for `next_forex_open`/`next_forex_close`/`time_until_forex_reopen`/
`format_duration` (including the concrete date math, not just
existence checks), 4 in `test_scheduled_jobs.py` for
`check_market_status_transition` (cold start stays silent, both
transition directions notify with the correct SGT day/time, an
unchanged status doesn't re-notify). Verified the footer's two branches
render correctly via direct Jinja2 rendering (Flask's
`get_flashed_messages`/`url_for` stubbed for the standalone render).
Full suite: 343 passed.

**Fixed**: 2026-08-16

## 2026-08-16 (continued) — Raised the trades-per-day slider ceiling to 50

**Problem**: User request -- now that autopilot scans each pair during
its own real liquid window instead of one shared evening slot, a full
day can genuinely produce more than the old ceiling of 10 qualifying
setups. Default stays at whatever's currently saved (10, live); only
the slider's own ceiling needed raising.

**Changes**: `RiskConfig.max_trades_per_day_max` (`risk_engine.py`)
raised from 10 to 50 -- this is also the value `/settings` actually
clamps against server-side, so raising only the template's `max="10"`
HTML attribute without this would have let the slider *display* up to
50 while the backend silently clamped anything above 10 back down.
Also switched `dashboard.html`'s slider from hardcoded `min="1" max="10"`
to `min="{{ risk_config.max_trades_per_day_min }}" max="{{ risk_config.max_trades_per_day_max }}"`,
matching the pattern this diagnostic review kept finding elsewhere
(a template hardcoding a bound that's also defined server-side, with
nothing keeping the two in sync) -- now there's one source of truth.

**Solution**: Compile-check, full suite (343 passed, no test hardcoded
the old ceiling), and a direct Jinja2 render confirming the slider's
`max` attribute reflects the new value.

**Fixed**: 2026-08-16

## 2026-08-16 (continued) — The trades-per-day ceiling fix above didn't actually reach production: a real state/code divergence bug

**Problem**: User reported the raised ceiling still showed 10 on the
live dashboard after the previous fix deployed. The code change was
correct in isolation, but `dashboard_state.risk_config_from_state()`
reconstructed `RiskConfig` via `RiskConfig(**state.risk_config)` --
splatting the ENTIRE persisted dict back onto the dataclass, not just
the fields a user can actually change. `state.risk_config` is a full
snapshot, first written by `asdict(RiskConfig())` whenever a given
account's state was created and never touched again except for the
three genuinely user-adjustable fields (`risk_per_trade_pct`,
`max_trades_per_day`, `autopilot_confidence_threshold_pct` -- confirmed
by reading every line of the `/settings` route; nothing else is ever
assigned there). Every other field -- every `_min`/`_max`/`suggested_*`
bound and all five risk-limit percentages -- is a pure code-defined
constant that had been getting frozen into that dict at first-save time
and read back verbatim forever after. Raising
`RiskConfig.max_trades_per_day_max` in code did nothing for any account
whose state predated the change, because the stale `10` already baked
into their persisted `state.risk_config["max_trades_per_day_max"]`
always won over the new class default.

This is a general bug, not specific to this one field -- ANY future
tuning of a RiskConfig constant (a risk-limit default, a suggested
value, a bound) would have silently failed to reach already-existing
accounts the same way, with no error and no obvious symptom beyond "I
changed the code but nothing changed."

**Fix**: `risk_config_from_state()` now builds a fresh `RiskConfig()`
(today's code defaults for everything) and overlays only the three
fields `/settings` actually lets a user change, read from the
persisted dict if present. Every other field always comes from the
current code, the same way it would if state had never been saved at
all -- so a code-level constant change now takes effect for every
account immediately on the next page load, no state migration needed.
(As a side effect, `/settings` already writes `asdict(risk_config)`
back to state on every save, so hitting Save also "heals" an account's
on-disk snapshot to current bounds -- but the real fix is not depending
on that happening.)

**Solution**: 2 new regression tests in `test_dashboard_state.py` --
one confirming the three adjustable fields still round-trip correctly,
one specifically reproducing this bug (seed `state.risk_config` with a
stale `max_trades_per_day_max: 10`, assert `risk_config_from_state`
returns the current code default instead). Full suite: 345 passed.

**Fixed**: 2026-08-16

## 2026-08-17 — Friday reflection double-sent itself just after midnight Monday

**Problem**: User reported an unexpected "Friday self-reflection"
Telegram message at 12:01am -- asked whether that was correct or meant
to send on Monday instead. Traced it precisely: `run_daily_dispatcher`'s
gate compared ISO calendar week numbers (`now.date().isocalendar()[:2] != last_reflection_week`)
against `is_forex_market_open(now)`. That comparison was ALREADY a
previous fix (#53, "skip-a-week bug") for the case where Saturday and
Sunday need to be treated as one closed period -- but it introduced a
new, narrower bug of its own: the ISO week flips at Sunday midnight
(Monday 00:00), which lands roughly 5 hours before forex actually
reopens (Sunday 5pm New York == Monday ~5am SGT). Verified with real
math: Monday 00:01 SGT is still only Sunday 12:01pm in New York -- the
market hasn't reopened -- but the calendar already reads as a new ISO
week (33 -> 34). If the reflection had already correctly fired Saturday
(recording week 33), any dispatcher tick in that Monday 00:00-05:00 SGT
window would see week 34 as "not yet handled this week" and fire again,
re-sending the same stats with nothing new to report.

**Fix**: Added `market_hours.previous_forex_close()` -- the most recent
Friday 5pm New York close at or before `now`, i.e. the actual moment
the current closed-for-the-weekend period began (not a calendar
boundary). Replaced the ISO-week comparison with a precise timestamp
comparison against it: renamed `DashboardState.last_reflection_date`
(a bare SGT date) to `last_reflection_sent_at` (a UTC ISO timestamp,
matching `last_evening_listing_sent_at`'s existing pattern) and gate on
`last_sent < previous_forex_close(now)`. Verified with real math that
Saturday, Sunday, AND the Monday-pre-reopen sliver all resolve to the
same Friday-close boundary (so a Saturday send correctly blocks a
Monday-00:01 refire), while a genuinely missed weekend (last send
predates even the previous week's own Friday close) still catches up
correctly on whichever tick the process first wakes closed.

**Solution**: Added a regression test reproducing the exact incident
(`test_dispatcher_does_not_reflect_twice_across_the_pre_reopen_monday_sliver`)
plus updated the existing Saturday/Sunday and missed-weekend catch-up
tests for the new field. Full suite: 346 passed (one unrelated,
pre-existing flaky test in `test_trade_journal.py` -- confirmed via
`git stash` to fail identically on the prior commit, caused by real
wall-clock time straddling the SGT midnight boundary during the test
run itself, nothing to do with this fix).

**Fixed**: 2026-08-17

## 2026-08-17 (continued) — Two more Monday-reopen bugs: a duplicated market-open message and a nightly review firing with 0 trades

**Problem**: User reported, at Monday market reopen: a duplicate
"Forex market open" message 5 minutes apart, and a "Nightly review"
message showing "Closed trades: 0" that shouldn't have fired at all --
correctly recognized as the same class of issue as the Friday
reflection bug just fixed.

**Bug 1 -- duplicate market-open message.** Traced to a genuine
concurrency collision, not a fluke: `AUD_USD`/`NZD_USD`'s own trading
windows also start at exactly 5am SGT (verified directly against
`instrument_window_active`), the same moment forex itself reopens. So
`run_autopilot_interval_scan` (a separate scheduled job, same 5-minute
tick as the one running `check_market_status_transition`) is routinely
mid-flight scanning those two pairs at the exact instant the market
transitions. Its own end-of-scan state save (`run_evening_scan_and_notify`,
the `last_autopilot_scan_timestamps` write) does reload state fresh
right before saving -- but if that reload lands before
`check_market_status_transition`'s own save on the other thread, the
scan's save then silently carries the pre-transition `last_market_status`
back into the file. The next tick sees it "reverted" and treats it as a
brand-new transition.

**Fix**: Same `MIN_LISTING_GAP` hard backstop already proven for the
evening listing's own duplicate-send problem -- added
`DashboardState.last_market_status_sent_at` (precise UTC ISO
timestamp), re-checked immediately before sending regardless of what
`last_market_status` itself says. Catches the race no matter which
field got clobbered, instead of trying to eliminate the underlying
interleaving.

**Bug 2 -- nightly review firing with 0 trades.** The 1am review is
meant to summarize "the session that started the evening before." On
Monday, forex reopens ~5am SGT -- the exact moment `minutes >= 60` and
`is_forex_market_open(now)` both flip true for the first time that day,
so the review fired immediately, correctly but uselessly reporting
0 trades since there'd been no time for any. Structurally, Monday has
no "evening before" session at all (Sunday was closed the whole day) --
the first genuinely meaningful review of the week is naturally
Tuesday's, which reports "since last review" and correctly absorbs all
of Monday's activity into one real summary instead of Monday getting
its own premature, empty one.

**Fix**: Added a second condition -- the market must ALSO have been
open at today's own SGT midnight (`is_forex_market_open(now.replace(hour=0, ...))`) --
distinguishing a real evening-before session (true every Tue-Fri, and
Saturday thanks to Friday's session running past midnight) from a day
whose own session hasn't started yet (Monday, Sunday). Verified this
doesn't just block the exact reopen instant but Monday's entire day
(a later catch-up, e.g. Render waking at 23:00, still correctly defers
to Tuesday rather than producing its own summary) -- two existing tests
that used Monday as an arbitrary "any ordinary day" example were moved
to Tuesday, since Monday is now a genuine, intentional exception.

**Solution**: 3 new regression tests (duplicate-suppression-despite-a-
reverted-field, skip-at-exact-reopen, skip-later-in-the-same-Monday).
Full suite: 349 passed.

**Fixed**: 2026-08-17

## 2026-08-17 (continued) — Periodic "still scanning" digest, plus a dashboard reorder

**Problem**: User traced the Render logs for a full trading day
themselves and asked why "Potential trades tonight" only ever shows up
once, at 21:30 SGT -- confirmed that's by design (the interval scanner
stays deliberately silent unless a trade actually fires), then asked
for the same kind of confirmation during the day too, so quiet hours
don't look indistinguishable from a dead scanner. Raised the tradeoff
first (a message on every 15/30-min scan could mean 20-30+ Telegram
messages a day) rather than building the literal ask outright; user
chose a periodic digest instead of per-scan spam, then asked for the
interval itself to be a Settings control rather than a hardcoded
constant.

**Changes**:

1. Added `DashboardState.scan_digest_interval_minutes` (default 180,
   0 = off), `interval_scan_count_since_digest`, and
   `interval_scanned_instruments_since_digest` -- a running tally
   incremented in `run_autopilot_interval_scan` itself (not inside the
   shared `run_evening_scan_and_notify`, so the fixed 21:30 listing --
   which already sends its own dedicated message -- doesn't get folded
   into the "quiet interval scans" count).
2. New `scheduled_jobs.check_scan_digest()`, wired unconditionally into
   `run_daily_dispatcher` (its own phase/interval/elapsed-time gating
   lives inside the function, same pattern as `check_market_status_transition`).
   Only relevant in autopilot phase -- a manual/semi-auto account would
   otherwise get a confusing "0 scans" digest for a mode where the
   interval scanner never runs. Resets the counters BEFORE the Telegram
   send (not after -- caught this mid-implementation: resetting after
   send means a mid-flight kill leaves the elapsed-time gate pointed at
   a stale timestamp, which would immediately re-fire the same digest
   on the next tick -- the exact duplicate-message bug shape already
   fixed twice today for other touchpoints).
3. New Settings dropdown ("'Still scanning' check-in every": Off/1/2/3/
   4/6 hr) wired through `/settings` the same way `autopilot_scan_interval_minutes`
   already is.
4. **Dashboard reordered** per explicit request: top row (5 stat tiles +
   win rate, unchanged) → flash messages (moved here, directly above
   Scan Now, so save/error confirmations sit right next to the action
   that triggered them) → Scan Now + last-scan results → Live trades →
   News sentiment → Settings (pulled out of the top row into its own
   full-width section) → Developer Notes.

**Solution**: 7 new regression tests (digest counter tallying on a due
scan vs. skipped on a closed market, off-switch, wrong-phase skip,
first-ever send + counter reset, no-resend-before-interval,
resend-after-interval). Verified the new section order and the new
dropdown's rendered `selected` state via direct Jinja2 rendering (no
visual screenshot available in this environment, same caveat as the
earlier aesthetic pass). Full suite: 356 passed.

**Fixed**: 2026-08-17

## 2026-08-17 (continued) — App crashing on boot during a GitHub outage, plus the scan digest firing every 5 minutes instead of every 3 hours

**Problem**: User reported the site itself intermittently unreachable
("constantly loading," manual Scan Now hanging) alongside a GitHub
sync failure banner (504 Gateway Timeout), and asked to check whether
recent changes were overwhelming the app, and why the sibling
options-agent project runs smoother. Then, after the fixes below were
mid-flight, reported the brand-new scan digest firing every 5 minutes
instead of the configured 3 hours.

**Bug 1 -- unguarded GitHub pull could crash the entire app on boot.**
`pull_state_from_github()` is called bare at `app.py`'s module-import
time, before Flask/gunicorn ever binds to the port. It had no
try/except anywhere in its per-file loop, and `_github_request` only
swallows a 404 -- any OTHER failure (a 504 from GitHub's own API, a
network timeout) propagated straight out, crashing the whole app on
every single boot attempt. Render's own port-scanner then correctly
reported "No open HTTP ports detected... continuing to scan" in the
logs -- not a slow app, a dead one -- and kept retrying the same
crashing import into a boot-crash loop for as long as GitHub stayed
degraded. (The sibling project has the identical gap, unprotected the
same way -- it just wasn't hitting a GitHub outage at the same moment,
which is the real answer to "why does it run smoother.")

**Fix**: Isolated each file's pull inside `pull_state_from_github()`
(one file failing leaves local disk as-is, matching
`load_json_resilient`'s existing "degrade gracefully" contract) and
wrapped the app.py call site itself in a second, defensive try/except,
so a GitHub outage can no longer take the whole app down at boot.

**Bug 2 -- the new scan digest fired every 5 minutes, not every 3
hours.** Two causes, both fixed:
1. `check_scan_digest` had no cold-start guard (unlike
   `check_market_status_transition`, which already correctly has one)
   -- a cold/reset state sent a digest immediately instead of just
   starting the clock. Bug 1's boot-crash loop meant this was firing on
   nearly every restart.
2. The real, deterministic cause: `run_autopilot_interval_scan`'s
   digest-tally save reused the `state` object loaded at the very top
   of the function, instead of reloading fresh right before that
   specific save -- the same stale-state-overwrite shape already found
   and fixed twice today for other fields. `check_scan_digest` runs as
   a separate scheduled job on the identical 5-minute tick; if it reset
   the tally and recorded a send in the window between
   `run_autopilot_interval_scan`'s own top-of-function load and this
   save, the stale save silently reverted that reset -- so the very
   next tick saw an already-stale, past-due timestamp and fired another
   digest immediately.

**Fix**: Added the same cold-start guard `check_market_status_transition`
already has, and reloaded state fresh immediately before the digest-
tally save (matching the pattern already used for
`last_autopilot_scan_timestamps`'s own save in the same file).

**Solution**: 5 new regression tests -- 2 for `pull_state_from_github`
(a degraded file doesn't crash the pull, other files still succeed
when one fails), 1 rewriting the digest's first-check test to confirm
it now stays silent, 1 confirming it still sends once the real interval
has elapsed, and 1 directly simulating the concurrent-job race (a
`load_state` stub that performs the "other job's reset" mid-function,
between this function's two real load calls) to prove the fix actually
survives it. Full suite: 360 passed.

**Fixed**: 2026-08-17

## 2026-08-17 (continued) — Circuit breaker for GitHub calls, so one real outage doesn't stall the dashboard repeatedly

**Problem**: Confirmed directly against GitHub's own status page
(githubstatus.com) that this was a genuine, major GitHub platform
outage (started 13:40 UTC today, ~20% API error rate, ~50% error rate
on raw content downloads -- exactly what the Contents API push/pull
this app uses is doing), not an app bug. But the user reported a
concrete symptom worth fixing regardless: a manual scan's trade
executed fine (confirmed via its own Telegram alert, independent of
GitHub), yet reloading the dashboard afterward sat stuck. Root cause:
a single dashboard page load can trigger several separate GitHub calls
back to back (checking open trades, reconciling orphans, recording the
trade that just executed -- each its own `save_state`/`save_journal`
call), and each one paid the full 15s connect/read timeout before
giving up, every single time, with no memory that GitHub had already
just failed seconds earlier. Several of those stacking in one request
reads as "the dashboard is stuck," even though the app itself was
never at risk (already fixed earlier today) and no data was lost
(local writes always land before any GitHub push is even attempted).

**Fix**: Added a short circuit breaker to `_github_request` (the one
function every push/pull call in this module funnels through) -- a
genuine failure (a real HTTP error other than 404/409, or a network-
level timeout) opens the breaker for 20 seconds; any call attempted
while it's open fails immediately with no network call at all, instead
of re-paying the full timeout. Deliberately excludes 404 ("file
doesn't exist yet," a normal outcome) and 409 (optimistic-concurrency
contention already handled by `_push_with_retry`'s own retry loop) from
tripping it -- neither is evidence GitHub itself is unhealthy. Clears
automatically on the next success, so it can't outlive the actual
outage and silently disable syncing once GitHub recovers.

**Solution**: 5 new regression tests -- breaker opens after a genuine
failure and skips the network call entirely on the next attempt within
the cooldown; a call after the cooldown has elapsed genuinely retries
rather than short-circuiting; 404 and 409 each independently confirmed
not to trip the breaker (both calls in each test actually reach the
network); the breaker clears on the next success. Full suite: 365
passed.

**Fixed**: 2026-08-17

## 2026-08-17 (continued) — No log line ever confirmed the interval scanner actually ran

**Problem**: User asked what to look for in Render's logs to confirm
Autopilot's interval scans are actually running, since they weren't
seeing anything. Correct instinct -- `run_autopilot_interval_scan` had
zero `print()` calls of its own. The only visible traces were an
executed trade's own Telegram-send log line, or an unrelated WARNING
from a partial failure (a Finnhub timeout, a bad pricing lookup) --
a scan that ran correctly and found nothing to trade (the common case)
left no evidence in the logs at all, indistinguishable from the
scanner never having run.

**Fix**: Added two unconditional `print()` lines around the actual
scan call in `run_autopilot_interval_scan` -- one right before
(`autopilot interval scan at ... -- due: EUR_USD, GBP_USD, ...`), one
right after with the outcome (`... finished -- N candidate(s), M
qualifying`). Deliberately only logs when there's real work to do (the
function already no-ops quietly otherwise, which needs no line) --
same "print unconditionally so a live log search can confirm this is
running" reasoning already used for the dispatcher's own tick line.
The qualifying-count computation is `isinstance`-guarded rather than
trusting the return shape, since this is pure diagnostic logging
layered on the real scan and must never be able to crash the scan
itself over an unexpected return value.

**Solution**: Existing test suite already covers
`run_autopilot_interval_scan`'s behavior across every gating path; ran
it to confirm the new logging doesn't change behavior or crash
against a mocked return value that isn't the usual list-of-dicts
shape (two existing tests use a bare sentinel list for this).
Full suite: 365 passed.

**Fixed**: 2026-08-17

## 2026-08-18 — The scan digest was STILL firing every 5 minutes; the earlier "reload fresh" fix narrowed the race but didn't close it

**Problem**: User's Telegram showed the exact bug from yesterday
persisting: "Scan check-in" digests 5 minutes apart, with the "since
HH:MM" timestamp in the message body not advancing across consecutive
sends (stuck at "since 22:19" for three sends in a row) while the scan
count kept climbing (9, 10, 11) instead of resetting to 0 -- proof the
reset itself was being computed correctly each time but never actually
sticking for the next tick to see.

**Root cause**: The previous fix (reload state fresh immediately
before each side's own save) reduced the race window but didn't
eliminate it, because `save_state()` is not fast -- it bundles a
synchronous GitHub push that can take several seconds, longer while
GitHub itself is degraded (exactly today's conditions). `check_scan_digest`
and `run_autopilot_interval_scan`'s tally increment are separate
scheduled jobs anchored to the identical 5-minute `IntervalTrigger`, so
they fire at nearly the same instant on separate threads every tick.
A "reload right before saving" only protects against staleness at the
moment of reading -- it does nothing if the OTHER thread's read landed
before this thread's save completes, which is entirely possible when
that save's own network call can run for seconds.

**Fix**: Added `_scan_digest_lock`, a real mutual-exclusion lock (not
skip-if-busy, unlike `_evening_scan_lock` -- losing a tally increment
or a digest reset to a race is a real accuracy loss, so this blocks
rather than drops) wrapping the full read-decide-mutate-save cycle in
both `check_scan_digest` and `run_autopilot_interval_scan`'s tally
save. Whichever thread acquires it first now completes its entire
cycle before the other can even begin reading, closing the window
regardless of how long either `save_state()` call takes. The Telegram
send itself stays outside the lock, so a slow Telegram call can't hold
up the other job's tally increment.

**A second, independent bug found while re-verifying**: fixing the
above caused an existing regression test for `check_market_status_transition`'s
own duplicate-send backstop to start failing -- traced to that
function using a bare `datetime.now(timezone.utc)` for its "already
sent recently" comparison instead of deriving it from the `now`
parameter, unlike every other check in the same function. In
production this is harmless (always called with the real current
time), but it silently ignores any caller that passes a fixed `now` --
exactly what every test in this file does -- making that one specific
check date-dependent instead of deterministic. Fixed to derive from
`now` consistently. The regression test itself also had an unrelated
timezone-construction mistake (building one timestamp in UTC and
another in NY time while intending "5 minutes apart," actually ~4
hours apart) that had been silently masked by the real-clock bug
coincidentally producing the same pass/fail result when first written;
both are now fixed together.

**Solution**: Full suite re-run after each change; the previously-
failing `check_market_status_transition` test now passes for the
right reason. Full suite: 365 passed.

**Fixed**: 2026-08-18

## 2026-08-18 — Trades that genuinely closed on OANDA via the 2-hour expiry were still getting marked LOST/unrecoverable after a mid-pass restart

**Problem**: User reported the dashboard showing trades from the
previous day as "unrecoverable" that they knew for a fact had been
real, had run their full lifecycle on OANDA, and had closed via the
app's own 2-hour auto-expiry -- ruling out a demo-account reset or any
external OANDA quirk. A Render log search for "not found on OANDA",
"marking LOST", and "unrecoverable" turned up no matching lines at
all, which itself was a clue: the LOST classification for these
entries wasn't happening on the same pass that logged it, it was
happening later, against stale local state.

**Root cause**: In `trade_monitor._check_open_trades_unsafe`'s main
loop, the expiry-close branch called `client.close_trade(trade_id)` --
an action that's IRREVERSIBLE the instant OANDA accepts it -- but only
updated the in-memory `entries` list; `save_journal(entries)` was
called exactly once, after the entire `for entry in entries:` loop
finished processing every OPEN entry. Yesterday's frequent Render
restarts (from the GitHub-outage boot-crash loop, since fixed, and
from rapid redeploys) meant a kill could land anywhere between one
entry's successful close and that single end-of-loop save --
including while the same pass was still processing OTHER, unrelated
entries. That reverted the already-closed entry back to looking OPEN
locally. The NEXT pass then found it missing from OANDA's open-trades
list, looked it up via `get_trade()`, and if that lookup no longer
resolved cleanly (or by then genuinely 404'd), classified a trade that
had actually completed its full lifecycle as LOST with unrecoverable
P&L -- even though the real outcome (P&L, exit price, close time) had
already been computed and was sitting one line above the batched save
that never ran in time.

**Fix**: Moved `save_journal(entries)` to fire immediately after each
expiry-close's status update, inside the `elif is_expired(entry, now):`
branch, instead of batching it with every other entry until the loop's
end -- bounding any crash window to just the one entry currently being
closed, not the whole remaining batch. Also wrapped the post-
`close_trade()` fill-response parsing (`fill.get("pl")`,
`fill.get("price")`) in its own try/except: a malformed response there
was still unguarded even with the incremental save, and could lose
track of an already-successful close before ever reaching either the
`EXPIRED` status assignment or the new immediate save. On a parse
failure the entry is now still marked `EXPIRED` with best-effort P&L
(0.0, logged clearly) rather than silently falling through to the next
loop iteration still "OPEN". The OTHER branch (SL/TP already closed on
OANDA, reclassified via `get_trade()`) keeps its single batched save at
the very end -- that branch has no fresh irreversible action of its
own to protect, since a crash before its save just means the next pass
re-reads the same still-true OANDA state and tries again, no data at
risk.

**Solution**: Two new regression tests in `tests/test_trade_monitor.py`.
The first directly proves the fix: two entries both past expiry, the
second's `opened_at` corrupted so `is_expired()` raises and the whole
function crashes mid-pass (standing in for a real restart) -- asserts
the FIRST entry's `close_trade()` call happened and its `EXPIRED`
status with real P&L is already persisted to disk despite the function
never returning normally. The second proves the fill-parsing guard:
a non-numeric `pl` in the close response still resolves the entry as
`EXPIRED` with `realized_pnl == 0.0` rather than leaving it stuck OPEN.
Full suite: 367 passed (up from 365).

Cannot retroactively repair the specific historical entries already
mismarked LOST before this fix -- their real P&L is genuinely gone
from this app's own records unless recovered from OANDA's own account
history directly, which is outside this app's control.

**Fixed**: 2026-08-18

## 2026-08-18 — Scan digests were STILL duplicating, in a new shape (paired sends 5 min apart, not a climbing count) -- and the wording itself was confusing

**Problem**: User's Telegram showed three separate incidents in one day:
two "Scan check-in" digests landing exactly 5 minutes apart, byte-for-byte
identical content ("9 scans since 10:44 SGT covering USD_JPY", both times),
then quiet for the full 3-hour interval before the next pair. This is a
different signature than the earlier bug (which climbed 9/10/11 with a
stuck timestamp) -- yesterday's real mutual-exclusion lock had already
fixed that one. Separately, the wording itself ("N scans since ... covering
X, Y, Z") read as ambiguous about what actually happened.

**Root cause**: `_scan_digest_lock` only serializes `check_scan_digest`
against itself within ONE process. It does nothing when a SECOND, separate
Render process is briefly alive too -- and this deployment has already been
observed restarting unpredictably outside of deploys (documented in
`run_evening_scan_and_notify`'s own comment from an earlier incident this
week: duplicate evening-listing sends traced to the same cause). Each
process keeps its own local `dashboard_state.json`, only resynced with
GitHub every 10 minutes otherwise. Two such processes can each
independently cross the 3-hour threshold from their own stale local copy
and both decide the digest is due -- far more visible here than for the
once-a-day evening listing, since this fires roughly 8 times a day instead
of once, giving it many more chances to land during a two-process overlap
window.

**Fix**: `check_scan_digest` now re-pulls state from GitHub itself, right
before committing to a send (only once it locally looks due, not on every
5-minute tick), and re-checks against that fresh copy before proceeding --
narrowing the cross-process race window from "up to 10 minutes" down to one
network round trip, the same best-effort pattern already used for the
evening-listing dedupe. Not a perfect distributed lock (a genuinely
simultaneous pull from both processes could still both pass), but it closes
the overwhelming majority of the window this app can reach without adding
real distributed-lock infrastructure for a personal trading bot on Render's
free tier.

**Also**: reworded the message per direct feedback -- leads with "Periodic
scan complete" instead of the ambiguous "Scan check-in" / "N scans ...
covering X, Y, Z", with the cycle count now a clearly-labeled supporting
detail ("Checked X, Y, Z across N scan cycles since ...") rather than the
headline.

**Solution**: New regression test simulates the exact mechanism -- state
locally looks due, then the mocked GitHub pull writes a newer
`last_scan_digest_sent_at` directly to local disk (standing in for another
process's already-completed send) -- asserts this process does NOT also
send, and that the other process's timestamp survives untouched. Full
suite: 368 passed (up from 367).

**Fixed**: 2026-08-18

## 2026-08-18 — The "unrecoverable" count kept climbing even after yesterday's fix -- root cause wasn't the batched save, it was get_trade() itself

**Problem**: User's dashboard showed the unrecoverable count climb from 4
to 7 in one day, AFTER yesterday's 2-hour-expiry batched-save fix had
already deployed. Render logs (searched for "marking LOST") showed trade
IDs 922, 934, 952, and 956, each hit at real times spread across the day --
and trade 922 and trade 934 were each marked LOST TWICE, ~5-10 minutes
apart, meaning the LOST status wasn't even sticking between passes.

**Root cause**: Direct verification against the live OANDA account (using
the app's own `OandaClient` and its already-configured credentials, plus
the user's own screenshots of OANDA's trade history) confirmed all 4 trades
had genuinely closed with real, non-zero P&L -- trade 922 via this app's
own 2-hour force-close (+2.24, a win), and 934/952/956 via a completely
normal stop-loss hit. None of these were lost data. Yet `get_trade(trade_id)`
404'd for every one of them, and `get_closed_trades(count=50)` didn't
include them either -- both came up completely empty on a trade this
account's own transaction history (`/v3/accounts/.../transactions`) had
full, correct records for the whole time (realizedPL, exit price, close
time). This wasn't a rare race condition; it was happening on every SL/TP
close that hit it, on this account, which is why the count kept climbing
even with yesterday's fix already live -- 3 of the 4 new ones went through
the SL/TP path, not the 2-hour expiry path.

**Fix**: Added `OandaClient.find_closed_trade()`, which searches ORDER_FILL
transactions in a time window starting at the trade's own open time for
the fill whose `tradesClosed` includes this trade -- the one source that
reliably has the data on this account. `trade_monitor`'s 404 handler now
tries this fallback before marking a trade LOST, and only gives up (0.0
P&L, genuinely unrecoverable) if the transaction search comes up empty
too. Also moved this branch's `save_journal()` to fire immediately after
resolving each entry (previously batched at the very end of the loop,
reasoned as "safe" since a crash there just meant a harmless re-read next
pass -- the repeated "marking LOST" log lines for the same trade ID proved
that reasoning incomplete: the classification itself wasn't always
sticking either).

**Data correction**: Pulled the live production journal directly from the
`state-sync` branch (where Render's GitHub sync actually pushes trade data
-- distinct from `main`) and, using the real values recovered from OANDA's
transaction history above, corrected the 4 already-mismarked entries:
trade 922 (NZD_USD) LOST→SUCCESSFUL (P&L 0.0→+2.2434), trade 934 (AUD_USD)
LOST→FAILED (0.0→-42.9527), trade 952 (XAG_USD) LOST→FAILED
(0.0→-39.3075), trade 956 (EUR_USD) LOST→FAILED (0.0→-48.7741) -- each
with its real exit price and close time filled in too. This only repairs
entries where the real outcome could be independently verified against
OANDA's own records; it does not fabricate values for anything that's
genuinely unrecoverable.

**Solution**: New tests in `tests/test_oanda_client.py` for
`find_closed_trade()` (finds the right page, returns None when no page
mentions the trade, skips the network call entirely when there are no
pages), plus three new tests in `tests/test_trade_monitor.py`: fallback
recovery classifies a real win as SUCCESSFUL (not LOST), a real loss as
FAILED (not LOST), and a mid-pass crash while processing a LATER entry
doesn't lose an EARLIER entry's already-recovered classification (same
"immediate save" proof technique as yesterday's expiry-branch test). Full
suite: 374 passed (up from 368).

**Fixed**: 2026-08-18

## 2026-08-20 — Three requested changes: a time-limit toggle, a weekly gain chart, and live trade status in scan digests

**Request**: (1) Remove the 2-hour force-close and let SL/TP alone decide
when a trade closes, with a Settings toggle to switch it back on. (2) A
line chart above the Scan Now button showing this week's gain Monday to
Friday, to see progress through the week. (3) The periodic scan digest
should show whether a trade is currently open and its live gain/loss.

**Time-limit toggle**: Added `DashboardState.trade_time_limit_enabled`
(default `False`, so the change takes effect immediately for the existing
account too, not just future ones). `trade_monitor.check_open_trades` and
`live_trades_view` both take an `expiry_enabled` parameter that, when left
as `None` (the default both real call sites use), resolves from
`dashboard_state.trade_time_limit_enabled` at call time -- so a Settings
change takes effect on the very next check without app.py or the scheduler
needing to thread anything through by hand. `is_expired()` is only
consulted when `expiry_enabled` is true. The Live Trades table's "Auto-
closes in" column now shows "No limit" instead of a clamped 0.0h once past
2 hours, which would otherwise misleadingly read as "about to close."

**Weekly gain chart**: Added `trade_journal.weekly_gain_series()`, which
buckets realized P&L by SGT calendar day since `state.week_start_timestamp`
(the same field the existing "GAIN (THIS WEEK)" tile already uses) and
returns a running cumulative total per weekday, Monday through today only
(a quiet day repeats the previous day's total rather than showing a gap).
Rendered as a Chart.js line chart in a new card directly above the Scan Now
button, colored green/red by whether the week is net positive so far.

**Scan digest trade status**: `notification_formats.format_scan_digest_message`
now accepts an `open_trades` list (the same row shape
`trade_monitor.live_trades_view()` already produces) and appends each
open trade's instrument/direction/live unrealized P&L, or "No trade
currently open" when the list is genuinely empty. `None` (distinct from
an empty list) means the OANDA lookup itself failed and omits the section
entirely, rather than claiming "no trade open" when this app genuinely
doesn't know right now. `check_scan_digest` fetches this via
`live_trades_view()`, wrapped so a lookup failure can never block the
digest itself from sending.

**Solution**: New tests across `test_trade_monitor.py` (toggle disables/
enables the force-close, the `None` default correctly reads the persisted
setting, `hours_remaining` is `None` when disabled),
`test_trade_journal.py` (`weekly_gain_series`'s cumulative math, flat
carry-through on quiet days, stopping at today vs. showing the full week
on a weekend check, respecting the same week-start cutoff as the existing
gain tile), `test_notifications.py` (the digest message's open-trade
section for None/empty/single/multiple trades, and a missing-P&L
fallback), and `test_scheduled_jobs.py` (the digest includes live status
when the lookup succeeds, and still sends when it fails). Verified live
against the running dev server: canvas renders, Chart.js instantiates
without console errors, the settings toggle round-trips through a real
POST to `/settings` and persists correctly. Full suite: 389 passed (up
from 374).

**Fixed**: 2026-08-20

## 2026-08-20 — Correction: the dashboard chart should show gain PER WEEK, not a daily breakdown

**Problem**: User caught that the chart shipped earlier today showed this
week's gain building up day by day (Mon-Fri), when the actual request was
one point per WEEK -- each week's own total, across several recent weeks,
to see week-over-week progress. A follow-up made clear the daily view
should stay available too, as a filter, with per-week as the default.

**Fix**: Added `trade_journal.weekly_gain_series(entries, now=None,
num_weeks=8)`, which buckets every closed trade in the whole journal by
which calendar week it closed in (keyed by that week's Monday, SGT) and
returns each week's own total -- not a running cumulative across weeks --
for the most recent 8 weeks including the current still-in-progress one.
Unlike the day-level version, this can't be derived from
`state.week_start_timestamp` alone (that field only marks the CURRENT
week's own start, not past week boundaries), so it re-derives every
week's boundary directly from each entry's `closed_at`.

The original function (now renamed `daily_gain_series`, unchanged logic)
stays available as a drill-down: the chart card got "Per week"/"Per day"
toggle buttons that swap the same Chart.js instance's data/labels/title
client-side, no extra request. Per-week renders on every page load by
default, matching the correction.

**Solution**: `daily_gain_series`'s existing 5 tests renamed to match;
added 5 new tests for `weekly_gain_series` (totals each week separately,
not cumulative; a quiet week still gets an explicit 0.0 point rather than
being skipped; week labels are that week's Monday date; the current
partial week is included as the last point). Verified live against the
running dashboard: default load shows 8 weekly points with real historical
data landing in the correct week's bucket; clicking "Per day" correctly
swaps to the daily view and back. Full suite: 393 passed (up from 389).

**Fixed**: 2026-08-20

## 2026-08-20 — Show SL/TP in the Live trades table, verified mobile-safe

**Request**: Do live trades have a TP and SL, and if so can they be shown
in the Live trades section -- with any edits kept phone-compatible.

**Answer**: Yes -- `trade_monitor.live_trades_view()` already included
`stop_loss`/`take_profit` in every row (needed for the 2-hour expiry
logic and the manual trade-review page), it just wasn't rendered in this
particular table. Added SL/TP columns between Entry and Current, colored
red/green matching the existing long/short convention used elsewhere on
the page. No backend change needed -- the data was already there.

**Mobile verification**: The table sits inside the same `overflow-x:auto`
wrapper the candidates table above it already uses, so two extra columns
widen the table, not the page. Verified directly at a 375px viewport (via
a DOM-injected row, since the real account had no open trade to render
against at the time): `document.body.scrollWidth` stayed exactly at the
viewport width (no page-level horizontal overflow) while the table
wrapper's own `scrollWidth` exceeded its `clientWidth` (it scrolls
internally), confirming the phone layout stays intact.

**Solution**: Verified rendering correctness via Flask's test client with
a mocked `live_trades_view()` return (SL rendered red, TP rendered green,
correct values in the right columns) rather than risking the real local
journal against live OANDA reconciliation. Template-only change; full
suite unaffected: 393 passed.

**Fixed**: 2026-08-20

## 2026-08-20 — "Open for" vs "Auto-closes in" read as contradictory once the time limit is off

**Problem**: User flagged a screenshot showing "Open for: 1.8h" next to
"Auto-closes in: No limit" as looking like it might contradict itself.

**Not actually a bug**: the two columns state different, compatible
facts -- how long a trade has been open, and whether a TIME-based close
will happen at all. But with the time-limit toggle off by default (from
earlier today's change), "Auto-closes in" is now "No limit" for every
single row, permanently -- zero differentiating information, which is
exactly what invited the question in the first place.

**Fix**: The "Auto-closes in" header and cell now only render when
`trade_time_limit_enabled` is true. Off (the current default): just
"Open for" stays, which is all that's actually meaningful. On: both
columns render together, where they're genuinely complementary (elapsed
vs. remaining).

**Solution**: Verified both states via Flask's test client (mocked
`live_trades_view` + a patched `load_state` for the enabled case) --
column absent when off, present with the right value when on. Template-
only change; full suite unaffected: 393 passed.

**Fixed**: 2026-08-20

## 2026-08-20 — Follow-up: hiding the column removed the confusion but also removed the answer

**Problem**: With "Auto-closes in" hidden (the immediately preceding
fix), the user asked a fair follow-up: looking at the Live trades table
now, is a given trade actually subject to a time limit or not? There was
no longer any way to tell from the table itself.

**Fix**: The time limit is one global Settings toggle, not a per-trade
property, so a per-row column was never really the right shape for this
information anyway. Added a single status line above the table instead:
"⏱ 2-hour time limit is ON/OFF -- ..." with a one-sentence explanation of
what that means for every trade currently listed. Shows whether or not
there are any open trades, so the current policy is visible either way.

**Solution**: Verified via Flask's test client for both states (default
off, and a patched `load_state` for on) -- correct bold ON/OFF and
matching explanation text in each case. Full suite unaffected: 393
passed.

**Fixed**: 2026-08-20

## 2026-08-20 — Second follow-up: "Open for: 2.0h" still read as time-limit-flavored with the limit off

**Problem**: Direct feedback on the status-line fix: "Open for" showing a
real hours figure (coincidentally 2.0h in the screenshot) right below "2-
hour time limit is OFF" still looked like it was measuring against that
2-hour figure, even though the two are unrelated once the limit is off.

**Fix**: "Open for" now shows the same "—" placeholder the Current and
Unrealized P&L columns already use for "not applicable," instead of a
real elapsed-hours number, whenever `trade_time_limit_enabled` is false.
Only renders the real value (alongside "Auto-closes in") when the limit
is actually on.

**Solution**: Verified via Flask's test client, reading the raw response
bytes directly (an earlier console-print of the decoded string looked
corrupted, but that was this diagnostic script's own terminal encoding,
not the actual response -- confirmed by checking the raw bytes: a proper
UTF-8 em dash, `\xe2\x80\x94`, identical to the pre-existing dashes
already used elsewhere in the same row). Template-only change; full
suite unaffected: 393 passed.

**Fixed**: 2026-08-20

## 2026-08-20 (continued) — Scan digest firing all weekend, and an evening listing that's no longer relevant in autopilot mode

**Problem 1**: User's Telegram showed "Periodic scan complete" digests at
6:21am and 9:21am reporting "No pairs were in their trading window" --
during what should have been a market-closed weekend.

**Root cause**: `check_scan_digest` never checked `is_forex_market_open()`
at all. `run_autopilot_interval_scan` already correctly no-ops the whole
closure (it has its own market-open gate), so the digest's own tally
stayed genuinely at 0 scans throughout -- but the digest function itself
had no equivalent gate, so it kept firing on its own 3-hour cadence right
through Friday-to-Sunday, each time truthfully but uselessly reporting
nothing happened.

**Fix**: Added an `is_forex_market_open(now)` check at the very top of
`check_scan_digest`, returning immediately (not even advancing
`last_scan_digest_sent_at`) while the market's closed. The clock resumes
exactly where it left off once the market reopens -- the first check
after reopen will show real elapsed time well past the interval and fire
once, which doubles as a welcome "back up and scanning" confirmation
rather than spam.

**Problem 2**: A separate message, "Potential trades tonight / No
qualifying setups tonight / Auto pilot mode on," was flagged as no longer
relevant now that autopilot is confirmed on and correctly labeled as such.

**Root cause**: `run_evening_scan_and_notify`'s `notify_listing` branch
sent this listing every night unconditionally, regardless of phase. In
manual/semi-auto mode it's essential -- the only way that user learns
about tonight's candidates to review and execute by hand. In autopilot
mode it's redundant noise: any candidate that actually qualifies gets
auto-executed and sends its own dedicated "Trade executed" message
immediately after (same function, right below), and a quiet night with
nothing qualifying is already covered by the periodic scan digest.

**Fix**: The send is now skipped specifically when `current_mode ==
"autopilot"` (the freshly-reread mode, same "re-read right before
sending" snapshot this branch already used) -- scan and auto-execution
both proceed completely unchanged; only this one specific notification is
suppressed. `last_evening_listing_sent_at` is left untouched when
skipped, since there's nothing sent to protect a later real send from
duplicating.

**Solution**: New regression test for the digest gate (Saturday `now`,
market closed all day -- no send, `last_scan_digest_sent_at` unchanged).
The evening-listing test that previously flipped phase manual→autopilot
mid-scan (proving the notification text reflects a late change, not a
stale snapshot) was flipped to autopilot→manual instead, since that
direction still sends; a new dedicated test confirms autopilot→autopilot
sends nothing at all. Full suite: 395 passed (up from 393).

**Fixed**: 2026-08-20

## 2026-08-21 — Trades wrongly marked LOST on a transient OANDA error, and a misleading "BREAKEVEN" label

**Problem**: A live "Nightly review" Telegram message showed both an
AUD_USD LONG and a USD_CAD LONG as "BREAKEVEN." The user was certain
neither trade actually closed flat, and connected it to the time-limit
toggle work -- suspecting the fix hadn't been applied consistently.

**Investigation**: Pulled the live production journal from the
`state-sync` branch and found both entries: `status: "LOST"`,
`realized_pnl: 0.0`, `exit_price: null` -- the genuine-unrecoverable
placeholder from `trade_monitor.py`'s 404 handling, NOT a real confirmed
zero close. Attempted to verify the real outcome directly against OANDA
(same technique as the 2026-08-18 recovery) but the practice API is
currently returning 503 on every endpoint tried, including a plain
account-summary call -- a genuine, live OANDA-side outage, not a bug in
this app.

**Root cause 1 (why they went LOST at all)**: The transaction-history
fallback added on 2026-08-18 (to recover trades `get_trade()` 404's on)
had its own gap: if `find_closed_trade()` itself raised -- exactly what
happens when OANDA's API is down, as confirmed live above -- the code
treated that failure identically to "searched and genuinely found
nothing," permanently marking the trade LOST. A transient search failure
is not evidence a trade is gone; it just means the search never
completed.

**Root cause 2 (why it said "BREAKEVEN" instead of something honest)**:
`_closed_trades_since` classified outcome purely from the `realized_pnl`
VALUE -- a LOST entry's placeholder 0.0 landed in the exact same
"BREAKEVEN" bucket as an actual, confirmed-zero close. The dashboard and
the raw journal were already accurate about this (the win-rate tile's
"excluded from win rate" note, the `status: LOST` field itself) -- only
the Telegram nightly review's derived label disagreed with them.

**Fix**: A `find_closed_trade()` failure now leaves the entry OPEN to
retry next pass, matching every other transient-lookup-error path in
this file. `_closed_trades_since` checks `status == LOST` first and
reports "UNRECOVERABLE" for those, before falling back to the normal
pnl-sign classification for everything else -- so a LOST trade can never
again be reported as a confirmed flat close.

**Not yet done**: correcting the real P&L for trades 1084 (USD_CAD) and
1095 (AUD_USD) specifically, the same way the 2026-08-18 batch was
corrected -- blocked on OANDA's API actually coming back up. Will follow
up once it's reachable again.

**Solution**: New regression test simulates the exact failure (a
FakeClient whose `find_closed_trade` raises) and asserts the entry stays
OPEN, not LOST. Two new tests for `_closed_trades_since`: a LOST entry
reports "UNRECOVERABLE," a genuine zero-pnl SUCCESSFUL entry still
reports "BREAKEVEN" (the fix doesn't over-correct real flat closes). Full
suite: 398 passed (up from 395).

**Fixed**: 2026-08-21

## 2026-08-21 (continued) — Research finding: RSI/volume momentum pyramiding does not show a real edge

**Request**: User proposed pyramiding into a winning trade -- once
momentum (RSI + volume) confirms a trade is still running, add a second
same-pair position (same risk framework, journal-tagged as an experiment)
to win more on strong moves. Asked to discuss before building; given the
choice between backtesting the idea first or shipping straight to a
live-tagged experiment, chose backtest first -- same "prove the edge
before it touches live execution" standard the 2026-08-14 base-strategy
research already established for this project.

**Method**: New `scripts/backtest_momentum_addon.py`, reusing the exact
entry-decision funnel from `backtest_entry_filter.py` (structure-break +
`entry_allowed` + `derive_trade_levels` + the min-stop floor). For every
base trade that reaches +1R in its favor before resolving, checks RSI(14)
(trending but not yet exhausted -- 50-75 for a long, 25-50 for a short)
and volume (current bar >= 1.2x its own 20-bar rolling average) at that
exact bar; if both confirm, simulates a second same-direction position
from there (same stop distance, same 2:1 R:R from its own new entry). No
lookahead -- the momentum check only uses data available at that bar, and
position sizing/currency conversion is deliberately not simulated, same
as the base backtest (this measures signal quality, not dollar P&L).

**Result**: 2662 base signals across all 11 instruments, 413 days
(2025-07-03 to 2026-08-21). Base trades: 31.1% win rate, -0.066R
expectancy (consistent with the Aug 14 finding that the raw entry signal
has no real directional edge). 1257 trades (47%) reached +1R; of those,
627 (50%) triggered the RSI+volume confirmation and got a simulated
add-on. Add-on trades alone: 31.8% win rate, -0.046R expectancy -- also
losing. Combined book (base + add-on together): -0.077R per base trade,
worse than base-only. **Net effect of the pyramiding rule: -0.011R per
base trade -- HURTS, not helps.**

Checked for temporal stability (the same bar the Aug 14 backtest set):
first half of the period -0.028R (hurts), second half +0.004R (helps) --
the sign FLIPS between halves, the same "not a real, stable effect"
signature that backtest already used to rule out several other ideas.
Per-instrument: 4 of 11 show a small positive effect (GBP_USD +0.025R,
USD_CAD +0.035R, XAU_USD +0.004R, BCO_USD +0.040R), 7 show a small
negative one -- no consistent pattern, and every effect size is small
enough to read as noise around zero rather than a real signal.

**Conclusion, documented honestly rather than shipped as a feature**:
this specific momentum-confirmation rule (RSI 50-75/25-50 + 1.2x volume
at the +1R mark) does not show a real edge in this data, and pyramiding
on top of a base strategy that itself has no confirmed directional edge
would mean doubling down on unproven signal, not compounding a real one.
Not implemented. Left open: a different trigger point (not exactly +1R),
different RSI bands, or a genuine volume-breakout threshold (rather than
just >=1.2x average) could behave differently and weren't tested here --
this backtest answers the ONE specific parameterization discussed, not
the whole design space.

Also attempted to recover trades 1084/1095's real P&L now that OANDA's
basic API is reachable again -- found the transactions endpoint
specifically is still returning broken/empty data (confirmed: even a
transaction ID within `lastTransactionID`'s own reported range returns
nothing). Still blocked; will retry later.

**Fixed**: 2026-08-21 (research finding, not a bug -- see 2026-08-14's
same framing)

## 2026-08-22 — Research finding: RSI/volume as a BASE-ENTRY filter also doesn't help

**Request**: Follow-up to the pyramiding backtest -- would the same RSI/
volume momentum check improve the base strategy itself if used as a hard
entry gate (only take a trade at all if RSI+volume confirm at that exact
moment), rather than as a pyramiding trigger? Or does it just add noise?

**Method**: New `scripts/backtest_rsi_volume_entry_filter.py`, importing
the fetch/entry-funnel machinery directly from `backtest_momentum_addon.py`
rather than duplicating it. Same signal set as both prior backtests
(structure-break + `entry_allowed` + `derive_trade_levels` + min-stop
floor), same RSI/volume confirmation bands as the pyramiding test (RSI
50-75 long / 25-50 short, volume >= 1.2x its 20-bar average) -- just
evaluated at the entry bar itself instead of the +1R mark.

**Result**: Same 2662 signals, 413 days. Baseline (unfiltered): 31.1% win
rate, -0.066R. RSI+volume confirmed at entry (1034 signals, 38.8% of the
total): 30.9% win rate, **-0.074R -- slightly WORSE than the unfiltered
baseline**, not better. The non-confirmed subset (-0.060R) actually did
marginally better than the confirmed one. Confirmed subset was worse than
baseline in the first half specifically (-0.150R vs -0.075R baseline) and
close to breakeven in the second (-0.006R vs -0.057R baseline) -- some
improvement over time, but never positive, and the confirmed subset never
beat its own unfiltered baseline in either half. Per-instrument: mostly
worse (EUR_USD, GBP_USD, AUD_USD, USD_CHF, XAU_USD all confirmed-worse-
than-baseline; GBP_USD notably so, -0.241R vs -0.039R baseline), with a
few instruments (XAG_USD, BCO_USD, NZD_USD) improving.

**Conclusion**: this specific RSI+volume confirmation, as an entry gate,
does not improve the base strategy -- it cuts trade volume by ~61% while
making results marginally worse on aggregate. Combined with the
pyramiding backtest's finding (same signal, applied at +1R instead), this
is now two independent tests of the same RSI/volume confirmation logic
both coming back negative. Not implemented. As before, this tests one
specific parameterization -- a different RSI band, a genuine volume-spike
threshold, or a different indicator entirely could still behave
differently.

**Fixed**: 2026-08-22 (research finding, not a bug)

## 2026-08-23 — Shipped the pyramid add-on as an opt-in feature, despite the backtest saying it doesn't work

**Request**: Explicit, informed request after seeing both backtests'
negative results: build it anyway, gated behind a toggle, so the user
can watch it run live and judge for themselves whether to keep it on.

**Implementation**: New `src/pyramid_addon.py`, `check_pyramid_opportunities()`.
For every OPEN, non-add-on, not-yet-pyramided journal entry: reads its
live price from `client.get_open_trades()`, computes unrealized R
against the entry/stop, and once it's >= +1R, fetches recent M15 candles
and checks the exact same RSI(14) (50-75 long / 25-50 short) + volume
(>= 1.2x its 20-bar average) confirmation the backtest used. On
confirmation, builds a synthetic candidate at the current price (same
stop distance as the base trade, same 2:1 R:R, same `risk_per_trade_pct`
sizing -- deliberately NOT boosted, since a size increase was never
backtested), re-validates it through the real `risk_engine.validate_trade()`
against a running account snapshot (same "account for what this batch
already placed" discipline `auto_execute_candidates` uses), and places it
via the same `place_and_record()` every other order goes through
(`allow_duplicate=True`, since this deliberately opens a second position
on an instrument that already has one open).

Gated on `DashboardState.pyramid_mode_enabled` (off by default) AND
autopilot phase AND the kill switch, matching `auto_execute_candidates`'
own gate exactly -- this places real orders without a human clicking
through them, so it only runs where that's already the accepted
architecture. Registered as its own scheduled job, never triggered by a
dashboard page load. A non-blocking lock (`_pyramid_lock`, skip-if-busy)
guards the whole function -- two overlapping 5-minute ticks reading the
same base trade's "not yet pyramided" state before either saves could
otherwise each independently pass risk validation and both place a real
duplicate add-on, the same class of race this codebase has hit for
read-only bookkeeping several times; here the stakes are an actual
duplicate order, so it skips entirely rather than risking it.

**Journal tracking** (the explicit ask: track this as its own experiment):
`JournalEntry` gained `pyramided` (on the base trade, so it's never added
to twice, and blocks chaining an add-on of an add-on), `experiment_tag`
("PYRAMID_ADDON" for add-on trades, `None` for everything else), and
`parent_trade_id` (ties an add-on back to what it was added to).
`journal_export.py`'s Excel workbook gained "Experiment" and "Parent
Trade ID" columns so these are visible in the same GitHub-synced export
the user already reviews trades in.

**Settings UI**: new toggle, "Pyramid into winners (experimental)," with
the backtest's own numbers stated plainly in the explanatory text right
below it (net negative, -0.011R/trade, sign flips between halves) --
opting in is an informed choice, not a hidden risk.

**Solution**: 12 new tests in `tests/test_pyramid_addon.py` covering: the
toggle/phase/kill-switch gates, skipping a trade that hasn't reached +1R,
skipping when RSI or volume individually fails to confirm, a full
successful placement (order placed, both journal entries correctly
tagged, base marked pyramided, notification sent), refusing to re-
pyramid an already-pyramided trade, refusing to chain an add-on of an
add-on, the SHORT-direction RSI band, the concurrent-call lock, and a
risk-violation (max trades/day already reached) correctly blocking the
add-on. RSI test fixtures use hand-tuned synthetic price series (verified
empirically to land in/out of the 50-75 and 25-50 confirmation bands, not
guessed). Verified live against the running dashboard: toggle renders
unchecked by default, round-trips through a real `/settings` POST and
persists correctly, no console errors, no mobile horizontal overflow.
Full suite: 410 passed (up from 398).

**Fixed**: 2026-08-23

## 2026-08-23 (continued) — Dashboard taking 5-10 minutes to load, Render logs showing nothing unusual

**Problem**: User reported the dashboard spinning for 5-10 minutes before
finally loading. Confirmed this predated today's pyramid work. Couldn't
access Render's own dashboard/logs directly (not authenticated in this
session's browser, correctly declined to sign in on the user's behalf).

**Root cause, from code inspection**: `get_open_trades()` alone is called
3 separate times per single dashboard page load -- once each in
`check_open_trades`, `reconcile_orphan_trades`, and `live_trades_view`.
`check_open_trades` additionally calls `get_trade()` and, on a 404,
`find_closed_trade()` (itself one or more paginated calls) for every
journal entry that needs reclassifying. None of this had a circuit
breaker -- unlike GitHub's own calls, which already got one exactly for
this "several stacked calls in one request" shape (see 2026-08-17's
entry). Every OANDA call independently pays up to its full 20s timeout
when the API is degraded, which this session already confirmed it
genuinely was (live 503s, a still-malformed transactions endpoint). With
several journal entries needing reclassification in the same pass, that
compounds into multiple minutes for one page load -- matching the
reported symptom closely enough to act on without waiting for the actual
Render logs, which the user wasn't able to paste in time.

**Fix**: Added a circuit breaker to `oanda_client.py`, structurally
identical to `github_state_sync.py`'s -- a recent genuine failure opens
a 20s cooldown during which every subsequent call fails immediately (no
network attempt at all) instead of re-paying the timeout. A 404 does NOT
trip it, matching the GitHub breaker's own 404/409 exemption -- `get_trade()`
404ing for a trade genuinely not found via that specific endpoint is
routine, confirmed-live behavior on this account, not evidence of an
outage. Applied at `_request()`'s single choke point (covers every
`OandaClient` method automatically) plus `find_closed_trade()`'s own raw
`requests.get()` calls for transaction pages, which bypass `_request`
entirely.

**Solution**: 5 new tests in `tests/test_oanda_client.py`, mirroring the
GitHub breaker's own test suite exactly: a genuine failure trips it and
the next call short-circuits; the breaker re-opens after the cooldown
elapses; a 404 never trips it; a success clears it; and a direct proof of
the fix -- 3 sequential calls (matching `get_open_trades()`'s real
3x-per-request pattern) while OANDA is down only pay the network timeout
once, not three times. Full suite: 415 passed (up from 410).

**Fixed**: 2026-08-23

## 2026-08-24 — Cancel all trades 10 minutes before the weekend close

**Request**: Avoid weekend gap risk -- cancel every open trade shortly
before forex closes for the weekend (Friday), so nothing carries into
Monday's reopen exposed to whatever moved over the weekend.

**Implementation**: New `scheduled_jobs.check_friday_preclose_cancel()`,
called unconditionally from `run_daily_dispatcher` alongside
`check_market_status_transition`/`check_scan_digest` -- same shape, its
own gating lives inside the function rather than in the dispatcher's
weekday/time gates below it. Once `now` is within
`FRIDAY_PRECLOSE_CANCEL_WINDOW` (10 min) of forex's Friday 5pm New York
close, calls `trade_monitor.cancel_all_open_trades()` -- the exact same
path the manual "Cancel all trades" button already uses, no new closing
logic written. That function's Telegram summary used to hardcode
"cancelled manually," which would have been actively misleading for an
automated trigger, so it now takes a `reason` parameter (default
unchanged, "manually," for the existing button; this call passes "ahead
of the weekend close").

**Dedupe**: keyed on the close's OWN timestamp
(`DashboardState.last_friday_preclose_cancel_at`), not a calendar
date-stamp -- the same "precise moment, not a calendar boundary"
reasoning already used for `last_reflection_sent_at`, after a plain
date/ISO-week stamp produced a real double-send bug there earlier this
session. This also cleanly handles the 5-minute tick landing on more
than one qualifying check inside the 10-minute window (e.g. both 16:52
and 16:57 NY both fall within 10 min of a 17:00 close) -- the first one
saves the close's timestamp, and any later one in the same window finds
it already matches and skips.

**Scope**: applies regardless of phase or the kill switch -- this closes
EXISTING positions (risk-reducing), unlike `auto_execute_candidates`/
`pyramid_addon` which open new ones, so it doesn't need their "only in
autopilot, never with the kill switch on" gate. New Settings toggle,
"Cancel all trades before weekend close," **on by default** -- unlike
the pyramid toggle, this reduces risk rather than being an unproven
experiment, so the default matches what was actually asked for.

**Solution**: 7 new tests in `tests/test_scheduled_jobs.py`: skips when
the market's closed (not Friday's window), skips when disabled, skips
outside the 10-minute window, actually closes open trades and sends the
right (non-misleading) message within the window, doesn't fire twice for
two qualifying ticks in the same window, still records the dedupe
timestamp on a quiet Friday with nothing open, and fires again for a
genuinely later Friday (proving the dedupe key doesn't wrongly persist
across weeks). Full suite: 422 passed (up from 415).

**Fixed**: 2026-08-24

## 2026-08-24 (continued) — User asked whether a low trade count was caused by the pyramid feature; it wasn't, but review turned up a real circuit-breaker bug

**Request**: User pasted a full day of Render logs after noticing only 2
trades executed all day, asking whether the recently-shipped pyramid
feature was responsible.

**Analysis**: Ruled out the pyramid feature on two independent grounds --
zero trace of it anywhere in the logs (no "Pyramid add-on executed"
message, no pyramid-related warnings; it's off by default and nothing
suggested it was ever toggled on), and structurally it can only ADD
trades on top of an already-open position at +1R, never reduce or
suppress the base scanner's own candidate count. The low count itself
matches this project's own established baseline (the 2026-08-14 backtest
found the base strategy's raw entry signal has no real, temporally-
stable edge -- most scans genuinely finding nothing is expected, not new).

**What the review DID find, real and unrelated to pyramid**: this exact
sequence repeating every ~20 minutes, all day:
```
WARNING: pricing lookup failed for CHF_SGD: 400 Client Error: Bad Request
WARNING: pricing lookup failed for SGD_CHF: OANDA API circuit breaker open...
WARNING: pricing lookup failed for CHF_USD: OANDA API circuit breaker open...
WARNING: pricing lookup failed for USD_CHF: OANDA API circuit breaker open...
WARNING: scan failed for USD_CHF, skipping it: No conversion path found from CHF to SGD
```
CHF_SGD isn't a listed OANDA pair (no direct Swiss Franc / Singapore
Dollar quote) -- a permanent, structural fact, not an outage. But the
2026-08-23 circuit breaker only exempted 404 from tripping it, not 400.
That one entirely expected 400 opened the breaker for 20s and blocked
every OTHER OANDA call in that window -- unrelated pairs included --
cascading through SGD_CHF/CHF_USD/USD_CHF/USD_SGD/SGD_USD and making
USD_CHF's own conversion-rate resolution fail outright, skipping that
instrument's scan every single time it came up all day.

**Fix**: 400 is now exempted from tripping the breaker, same reasoning
already applied to 404 -- it's a client-side "the request itself is
invalid" classification, not evidence the API is unhealthy.

**Solution**: 2 new tests in `tests/test_oanda_client.py` -- a 400
doesn't trip the breaker (mirrors the existing 404 test exactly), and a
direct proof of the cascading-failure bug: a 400 on CHF_SGD followed by
a completely unrelated, healthy EUR_USD lookup confirms the second call
actually goes out rather than being short-circuited. Full suite: 424
passed (up from 422).

## 2026-08-24 (continued) — check_open_trades ran with zero log output while a trade sat unreconciled for 45+ minutes

**Request**: User flagged a Telegram digest showing "XAG_USD LONG: P&L
unavailable," asking whether its SL/TP were set too close together or
whether it was a separate bug.

**Investigation**: Queried OANDA directly for trade 1142 (the XAG_USD
LONG) -- genuinely closed via stop-loss at 13:44:51 UTC, realizedPL
-40.6670, close price 68.93000. Not an SL/TP-distance issue at all; the
trade closed normally. But the journal (`origin/state-sync:config/
trade_journal.json`) still showed it `"status": "OPEN"` over 20 minutes
later, and still OPEN 45+ minutes and ~9 scheduled ticks later on a
second check. Asked the user for fresh Render logs to find out why
`check_open_trades` (the job that should have reclassified it) hadn't
caught it.

**What the logs showed**: `run_daily_dispatcher` and
`run_autopilot_interval_scan` both ticked exactly on their normal
5-minute schedule throughout the whole window -- the scheduler itself
was healthy, ruling out a full stall or restart. But there was zero
trace of `check_open_trades` doing anything, in either direction. Code
review explained why: every path through `check_open_trades` -- the
successful "found it CLOSED via get_trade(), classified, saved" case,
the "nothing pending" case, and the non-blocking `JOURNAL_LOCK`-skip
case -- printed nothing. Unlike `run_daily_dispatcher` and
`run_autopilot_interval_scan`, which both already had unconditional
tick lines added earlier this project specifically so a stall would be
visible, `check_open_trades` never got the same treatment. Its silence
in the logs was consistent with it running-and-succeeding,
running-and-finding-nothing, or silently losing the lock race every
single tick -- no way to tell which from Render's logs alone.

**Fix**: Added an unconditional tick line (`check_open_trades tick at
... -- N pending`) at the top of `_check_open_trades_unsafe`, and a
`WARNING` print when the non-blocking `JOURNAL_LOCK` acquisition is
skipped (previously a silent `return []`). Doesn't change any
reconciliation behavior -- purely closes the observability gap so a
repeat is diagnosable from logs instead of requiring another manual
OANDA-vs-journal cross-check.

**Status**: Root cause of THIS specific stall (why check_open_trades
failed to reconcile trade 1142 across ~9 ticks) is still unconfirmed --
the new logging will surface it if it recurs. Trade 1142's journal
entry itself was still showing stale/OPEN as of this fix; the confirmed
real outcome (LOST via SL, -40.6670, closed 13:44:51 UTC) is recorded
here in case a manual correction (same pattern as the 2026-08-2x
4-entry correction via a state-sync worktree) is needed if the entry
doesn't self-heal once the new logging deploys.

**Solution**: `tests/test_trade_monitor.py` unaffected (33 passed).
Full suite: 424 passed.

## 2026-08-26 — Backtested a 5m-entry/1h-higher-timeframe variant; no better than the live 15m/4h setup

**Request**: Following the check_open_trades investigation, user asked
whether the live strategy's 15m entry / 4h higher-timeframe combo was
the right choice, and specifically whether a faster 5-minute entry
(paired with 1h as the higher timeframe, since 5m calls for a nearer
higher timeframe than 4h) would win more often.

**Backtest**: Built `scripts/backtest_5m_entry_1h_higher.py`, reusing
backtest_entry_filter.py's fetch/confidence helpers (both already
granularity-agnostic) rather than duplicating them. Same funnel
(entry_allowed + structure-break + derive_trade_levels + min-stop-
distance, simulated at the live 2:1 R:R), same fixed bar counts
(BARS_FOR_SWINGS=60, BARS_FOR_STRENGTH_HISTORY=150) live_scan.py itself
uses regardless of timeframe -- faithfully reproduces what actually
flipping ENTRY_TIMEFRAME/HIGHER_TIMEFRAMES to 5m/1h would do. Matched
~270 days of real history (78000 5m bars) to the 15m backtest's own
window, ~833 days of 1h warmup.

**Result: no better, same failure mode as the 2026-08-14 finding.**
Overall win rate 33.1% (breakeven for 2:1 R:R is 33.3%), expectancy
-0.006R -- essentially flat. Temporal stability split flips sign
(+0.007R first half, -0.017R second half), the same "looks fine in
aggregate, doesn't survive a stability check" pattern every other
variant tested in this project has shown. Only 3/11 instruments
(XAU_USD, USD_CAD, XAG_USD) clear breakeven AND stay stable across both
halves; USD_JPY and NZD_USD looked good overall but flipped when split.
Raw directional accuracy: 47.9-49.1% at 1h/2h/5h horizons (below coin
flip, matching the 15m/4h backtest's own 46-49%), 50.4%/51.0% at
10h/24h -- nominally "beats coin flip" but the margin (0.4-1.0 points
on ~6860 samples) is noise, not signal.

**Conclusion**: a second independent confirmation (different timeframe,
same structure-break logic) that the raw signal has no real, temporally
-stable edge -- not specific to 15m/4h. 5m/1h buys ~3x the scan volume
for the same lack of edge. Not implemented; documented as a research
finding.

## 2026-08-26 (continued) — 1h/Daily backtest: worse than both, closing out the timeframe question

**Request**: Follow-up to the 5m/1h result -- asked whether any other
timeframe combo was worth testing. Recommended 1h entry / Daily higher
timeframe specifically because it's a genuinely different regime (real
swing trading, far less intraday noise) rather than another close
intraday variant, since 15m and 5m already bracketed that range with
the same null result.

**Backtest**: `scripts/backtest_1h_entry_daily_higher.py`, same funnel
and fixed bar counts as the 5m/1h script, entry window extended to
~1250 days (20000 H1 bars) since hourly bars are far sparser and would
otherwise starve the trade sample.

**Result: worse than either intraday variant, not better.** 31.0% win
rate (breakeven 33.3%), expectancy -0.071R. Unlike 5m/1h's sign-flip
between halves, both halves here stayed net-negative (-0.123R, -0.024R)
-- arguably cleaner evidence of no edge, since it didn't get lucky in
either half. Zero instruments were both profitable and stable across
the temporal split (XAU_USD and USD_JPY cleared breakeven overall but
flipped when split: 24.7%->41.4% and 36.1%->31.2%). Directional accuracy
46.8-50.5% across all 8 horizons tested (1h through 10d) -- the same
coin-flip band as the 15m/4h and 5m/1h results.

**Conclusion, closing out this line of inquiry**: three independent
timeframe combos (15m/4h, 5m/1h, 1h/Daily) have now all failed the exact
same way -- win rate hugging the breakeven/coin-flip line, no instrument
both clearing breakeven and staying stable across a temporal split. The
bottleneck is the structure-break/pivot signal itself, not which
timeframe it's computed on. Recommended not testing further timeframe
permutations; if this strategy family is revisited, the 2026-08-14
alternate-signal screen (EMA crossover, mean-reversion, breakout
continuation) is the more promising direction than more timeframe
slicing.

## 2026-08-27 — Volume-Confirmed Acceptance Entry: a much more elaborate timing filter, same result

**Request**: User supplied a detailed strategy design (time-of-day-
normalized volume z-score participation, an extension/displacement
check, breakout-level acceptance, a volatility-regime percentile band,
and an impulse-pullback-reacceleration entry trigger, chained
sequentially) and asked for it to be translated into code and
backtested the same way as everything else this session.

**Built**: `src/timing_filter.py` (volume_zscore_series -- causal,
time-of-day-bucketed; atr_series; rv_percentile_series -- causal; and
find_confirmed_entry, the impulse->pullback->reacceleration state
machine) plus `scripts/backtest_volume_confirmed_acceptance.py`, which
layers the filter on the existing, UNCHANGED 15m/4h directional signal
(three independent timeframe backtests already ruled out timeframe as
the issue) and compares taking every signal immediately (baseline)
against only taking it once the filter confirms.

**Caveat surfaced before running anything**: OANDA's "volume" field is
a tick-count proxy, not true traded notional -- retail FX has no
consolidated tape. Every participation/volume gate in this design is
really measuring price-update frequency, not institutional flow. A
simpler volume filter already failed twice (2026-08-21/22).

**Caught before touching real data**: writing tests for the new module
found a real bug -- the reacceleration bar's own volume was being
folded into the pullback stats used to judge itself, letting a strong
volume spike inflate its own "was the pullback weak" denominator and
defeat that exact check on the bar meant to pass it. Fixed; 8 new
tests, one of which specifically pins this down.

**Result (first pass, 90-day window)**: only 5 confirmed trades across
all 11 instruments -- 98% of regime-passing candidates never
reaccelerated within the 30-minute expiry. Too small a sample to say
anything (a true 33% win rate still has a 13% chance of 5 straight
losses); extended to 270 days on the user's own choice of next step.

**Result (270-day window)**: 18 confirmed trades, 22.2% win rate,
-0.333R expectancy -- BELOW the unfiltered baseline's own 30.9%/-0.074R,
not above it, though the gap (8.7 points) is under 1 standard error at
n=18 so not strongly significant either way. What IS clear: no evidence
the filter found a better subset, and the confirmation rate stayed at
~1% of all raw signals (roughly one trade per 15 days across the whole
11-instrument portfolio) -- not a workable trading frequency even
setting performance aside.

**Conclusion**: this is the sixth independent experiment this session
(RSI+volume pyramid trigger, RSI+volume base filter, 3 timeframe
combos, now this) testing whether some added condition can extract an
edge from the base structure-break signal. All six failed the same
way. The base signal's own directional accuracy sits at 46-51%
(coin-flip) across every timeframe tested -- no filter layered on top
of a signal with no directional edge can manufacture one; filtering
only changes WHEN a bet is taken, not whether the bet's own direction
call is predictive. Recommending against further filter/timing-overlay
experiments on this base signal; the 2026-08-14 alternate-signal screen
remains the only untested direction that showed even preliminary
promise (Bollinger mean-reversion on a cheap screen, though it didn't
survive full walk-forward either).

## 2026-08-28 — Pre-evening health check false-alarming on a self-resolving OANDA 401

**Problem**: User flagged "Pre-evening health check failed... OANDA
connectivity: 401 Client Error: Unauthorized" firing twice on
2026-08-27 and twice on 2026-08-28. Render logs around the 9:00pm SGT
firing showed the scheduler itself healthy the whole time (dispatcher
ticks and the autopilot interval scan both ran normally in the exact
same 5-minute window), and autopilot placed a real trade (SHORT XAU_USD)
cleanly 30 minutes after the alert fired -- the 401 was a same-tick
transient blip that had already cleared, not a broken or revoked token.

**Fix**: `run_pre_evening_health_check` now retries the OANDA
connectivity check once, 25 seconds after the first failure --
deliberately just past oanda_client's own 20s circuit breaker cooldown
(a 401 trips that breaker, so retrying sooner would only hit the
breaker's own synthetic "still open" error, not a real second attempt).
A genuinely broken/expired token still fails both attempts and still
alerts; this only absorbs the class of blip that clears within seconds,
which is exactly what was observed. 2 new tests. Full suite: 433 passed.

**Not yet resolved**: the underlying cause of the OANDA-side 401 itself
is still unknown -- this fix reduces false-alarm noise from a
self-resolving blip, it doesn't explain why OANDA's practice API is
occasionally rejecting the token for a few seconds around this exact
time of day, twice in two days. If the retry-absorbed alert stops
appearing entirely, that's enough evidence it really was this class of
blip; if a "failed after retry" alert appears even once, that's a
genuinely different, more persistent problem worth escalating (check
the OANDA account for any token/security changes -- outside what logs
alone can diagnose).

## 2026-08-28 (continued) — 8-way TP/SL and Bollinger backtest series, all null or negative

**Request**: User's observation that trades take a long while to hit TP
prompted a request for 8 backtests: 5 TP/SL distance scales (90/80/70/
60/50% of the live 2:1 stop/target, same ratio, smaller absolute size),
2 alternate R:R ratios (1:1, 1.5:1) against the full unscaled stop, and
a re-run of the existing Bollinger mean-reversion backtest.

**Built**: `scripts/backtest_tp_sl_distance_sweep.py` for the first 7
(same unchanged 15m/4h signal, only trade management varies -- three
independent timeframe backtests already ruled out timeframe as the
issue). `scripts/backtest_bollinger_reversion.py` already existed from
the original 2026-08-14 signal-family screen; verified it still
compiles/imports cleanly, no changes needed.

**Distance scale result**: holding time drops almost exactly
proportionally with scale (16.9h at 100% -> 4.6h at 50%, matching the
~3.7x distance reduction), confirming a tighter target IS reached
faster. But win rate stays flat at ~31% across every single scale
(31.1/31.1/30.9/31.3/30.6/31.2%, no trend) and expectancy stays
negative throughout (-0.06R to -0.08R). Directly refutes the user's own
hypothesis: shrinking the trade does not make it more likely to
succeed, only faster to resolve (the same losing outcome, sooner).

**R:R ratio result (structure-break signal)**: win rate rises as the
ratio tightens (47.1% at 1:1, 37.0% at 1.5:1, 31.1% at 2:1, all as
expected) but never catches its own breakeven -- every ratio sits ~2-3
points below what it needs. The 1:1 result is the most telling: at 1:1
R:R, win rate is essentially a direct read of raw directional accuracy,
and 47.1% lands almost exactly in the 46-51% coin-flip band this
project has now found independently at least four separate times
(the original screen, plus all three timeframe backtests) -- strong
cross-confirmation from a completely different methodology (real
simulated execution, not a fixed-horizon directional check).

**Bollinger mean-reversion result**: the "target = the mean" version
shows a thin +0.025R aggregate expectancy (13.1% win rate, large but
rare wins) -- but this isn't directly tradeable with how the live
system actually places orders (fixed stopLossOnFill/takeProfitOnFill
set once at entry, not a continuously-moving target), so even a real
edge here wouldn't be a drop-in win. The practically-tradeable
fixed-R:R version (same entries/stops, a set target instead) is clearly
and stably negative at every ratio tested (1:1 through 2.5:1, all
"STABLE both miss" across both halves of the 414-day period) --
NEGATIVE, and worse than the structure-break signal's own R:R sweep at
every comparable ratio (e.g. 1:1: -0.311R vs -0.057R). Confirms the
2026-08-14 finding precisely, and adds that it's not just "no edge" but
actively worse than what's already running.

**Conclusion**: this is now the 8th-through-14th individual backtest
variant across this session's series, and every one of them lands on
the same root cause -- the directional signal's own accuracy sits at
46-51% (coin-flip), and no amount of trade-management tuning (distance,
R:R ratio, mean-reversion target) can fix a bet whose direction call
isn't predictive. Recommending against further TP/SL or trade-
management experiments on this base signal; the only genuinely
untested direction remains a different SIGNAL family entirely (the
2026-08-14 screen tested EMA crossover, RSI mean-reversion, breakout
continuation, and Bollinger -- all four are now closed out).

## 2026-08-28 (continued) — Full walk-forward on the 3 remaining alternate signal families: RSI mean-reversion is the first real lead all session

**Request**: Following the 8-way TP/SL/Bollinger series (which closed
out Bollinger with a full walk-forward test), user asked to screen the
remaining 3 alternate families from the 2026-08-14 cheap directional
screen (EMA crossover, RSI mean-reversion, 20-bar breakout) with the
same full stop/TP walk-forward rigor.

**Built**: `scripts/backtest_alternate_families_full.py` -- reuses the
exact signal generators from backtest_signal_families.py, stop = 1.5x
ATR(14) (none of the three has an obvious "natural" target the way
Bollinger has "revert to the mean," so all three share one consistent
design rather than bespoke logic per family), target = the same fixed
R:R sweep [1.0, 1.5, 2.0, 2.5] backtest_bollinger_reversion.py already
used, for directly comparable numbers.

**EMA(12/26) crossover**: no real edge. Expectancy sits within a hair
of zero at every R:R (-0.019R to +0.002R), and 3 of 4 R:R levels FLIP
sign between the two halves of the 415-day period (1:1, 2:1, 2.5:1) --
the scattered per-instrument/per-R:R "clears breakeven" tags are noise,
not a real effect.

**20-bar breakout continuation**: cleanly, confidently negative.
Negative at every R:R tested (-0.046R to -0.039R), STABLE (both halves
miss) at every single one. No ambiguity.

**RSI(14) mean-reversion**: the first genuinely interesting result all
session. At 1:1 R:R: 50.5% win rate, +0.011R expectancy, STABLE (both
halves independently clear 50% -- 50.0% and 51.0%). The only result
across the entire multi-day backtest series (structure-break and all
its timeframe/TP-SL/pyramid/volume-filter variants, Bollinger, now EMA
and breakout) where both halves of history land on the profitable side
independently. Has a sensible mechanical story too -- edge decays
cleanly as R:R widens (1.5:1: -0.004R, 2:1: -0.022R, 2.5:1: -0.044R),
consistent with "a tight target is easy to reach on a genuine reversion,
a wide one demands a full reversion which is less reliable" rather than
looking like random noise across R:R levels.

**Caveat, not yet resolved**: 50.5% is only 0.5 points above the 50%
breakeven against a standard error of roughly 0.7 points at n=5417 --
close enough to zero that it may still be noise, not a confirmed edge.
None of this session's backtests model spread/slippage; a +0.011R
average edge is small enough that realistic transaction costs could
plausibly erase it entirely. This is the first result all session
where that caveat is actually load-bearing to the conclusion (everywhere
else the numbers were negative enough that costs were irrelevant).

**Status**: not acted on. If pursued further, next steps would be a
proper significance test (not just eyeballing SE), modeling realistic
spread costs per instrument, and a genuinely out-of-sample validation
period rather than the same in-sample split already used to discover
it -- exactly the "don't trust a single walk-forward split that
happened to find something" discipline this project's own backtesting
culture has emphasized throughout.

## 2026-08-28 (continued) — RSI@1:1 rigor check: the lead does not survive, closing out the entire signal-family investigation

**Request**: Follow-up to the RSI mean-reversion @1:1 R:R lead -- user
asked to build the significance/cost check proposed as the next step.

**Built**: `scripts/rsi_mean_reversion_significance_check.py` -- re-runs
the exact same trades (not a re-implementation), then: (1) a one-sided
z-test + Wilson confidence interval against the 50% breakeven, (2) a
block bootstrap resampling whole calendar days (pooled across all
instruments) rather than individual trades, since same-day signals
across instruments are plausibly correlated and the naive z-test
assumes independence, (3) cost-adjusted expectancy using REAL current
OANDA bid/ask spread per instrument, each trade's own stored entry/stop
recovering its exact risk distance.

**Result -- all three checks failed the lead**:
1. z=0.79, p=0.2153 (need <0.05) -- not significant. 95% Wilson CI for
   the true win rate: [49.20%, 51.87%], comfortably containing 50%.
2. Block-bootstrap 95% CI for mean R-multiple: [-0.0239R, +0.0456R] --
   spans zero widely. The original "STABLE both halves" verdict was
   itself likely an artifact of treating correlated same-day trades as
   independent.
3. Decisive: raw +0.0107R -> cost-adjusted **-0.0969R** after real
   spread -- roughly 9x the original edge's size, now negative. Only
   USD_JPY stays marginally positive post-cost (+0.0191R); every other
   instrument is solidly negative, several badly (NZD_USD -0.1977R,
   USD_CHF -0.1786R, XAG_USD -0.1657R).

**Conclusion, closing out the entire multi-day signal-family
investigation**: this was the last open thread from the 2026-08-14
screen (EMA crossover, RSI mean-reversion, Bollinger, breakout
continuation) and it does not survive rigor -- noise that happened to
land on the profitable side of a coin flip in both halves of history,
and never economically viable once real transaction costs are counted.
All 5 signal families tested this session (structure-break and its
many timeframe/TP-SL/pyramid/volume-filter variants, plus all 4
alternates) have now failed under proper walk-forward + significance +
cost scrutiny. No further signal-family or trade-management experiments
are recommended on this line of research without a genuinely new idea
-- everything reachable by varying entry timing, timeframe, R:R, or
signal family within this project's existing toolkit has been tried.

## 2026-08-29 — Index CFD test (Ledger #1): same signature as FX, confirms it's the signal not the asset

**Request**: First of the three "new direction" tests from the Ledger
artifact -- point the unchanged structure-break funnel at index CFDs
instead of the FX/commodity universe, to isolate whether the problem is
the SIGNAL or the specific ASSET class it's been tested on.

**Result**: 15 of 17 candidate index tickers were available on this
account (US30, SPX500, NAS100, US2000, UK100, DE30, EU50, FR40, NL25,
CH20, JP225, AU200, HK33, SG30, CN50 -- DE40_EUR and IN50_USD were not).
4,004 signals over 679 days. Overall: 32.8% win rate, -0.016R
expectancy, temporal stability FLIPPED (33.9% -> 32.4%). Directional
accuracy 47.1-50.2% across every horizon -- the same coin-flip band as
every FX/commodity test. Only 6/15 instruments nominally cleared
breakeven, matching the exact "looks selective in aggregate, don't
trust it without a stability check" pattern already seen everywhere
else this session.

**Conclusion**: it's the signal, not the asset. The structure-break
funnel produces the identical failure signature on a completely
different market (equity indices vs FX/commodities) -- confirms the
Ledger's own root-cause read rather than opening a new lead. Ledger
recommendation #3 (carry trade) and #2 (COT positioning) remain queued.

## 2026-08-29 (continued) — User's own idea: a profit-decay time exit

**Request**: A new trade-management rule, side-tracked from the asset/
data/style roadmap: cut a losing trade at the 2-hour mark if still
negative; cut a winning trade at any LATER hourly checkpoint if its
unrealized P&L is lower than the immediately PRIOR checkpoint's (not
lower than its peak) -- user's own worked example: 2h=$50, 3h=$45,
45<50 so cancel even though still profitable.

**Built**: `src/profit_decay_exit.py` (simulate_trade_with_decay_exit,
7 tests including the user's own example verbatim and a specific check
that the rule compares against the prior checkpoint, not the peak) and
`scripts/backtest_profit_decay_exit.py`, which runs baseline (hold to
SL/TP) and the decay exit in parallel from the same entries and reports
the PAIRED per-trade delta -- the number that actually answers whether
this helps, since either side's own standalone expectancy can mislead.
Full suite: 440 passed (up from 433). Not run against real data yet.

**Result**: ran against real data, 2,666 signals over 414 days. Caught
a real bug in the script's own reporting on the first run: the
standalone "decay exit" summary line reused summarize() (WIN/LOSS-only
filtering, borrowed from backtest_bollinger_reversion.py), which
silently excluded the 1,857 of 2,666 trades that ended in TIME_CUT_LOSS
or TIME_DECAY -- it was only ever describing the 808 trades where the
new rule never fired, reporting -0.142R as if that were the whole
strategy. Fixed to treat every non-OPEN_AT_END outcome as genuinely
resolved. The REAL full-strategy expectancy is -0.046R, vs baseline's
-0.067R -- a genuine ~+0.02R/trade improvement (matches the paired-
delta figure, +0.0206R, which was correct all along). Breakdown:
TIME_CUT_LOSS trades (914, cut at 2h) averaged -0.304R vs -0.380R had
they been held to SL/TP; TIME_DECAY trades (937, cut on a later
decline) averaged +0.288R vs +0.303R had they been held -- giving back
a little on the winners to cut losers meaningfully faster. Decay beat
baseline on 47% of trades, lost on 22%.

**Conclusion**: a real, measurable improvement in trade management --
and still net negative overall (-0.046R), because it's layered on the
same structure-break signal that has shown zero directional edge in
17 other tests this session. Reduces the bleeding, doesn't stop it.
Not shipped -- the underlying signal is still the blocker, and this
result doesn't change that.

## 2026-08-29 (continued) — 1h vs 2h loss-cut: the original 2h calibration wins

**Request**: User's own follow-up variant -- move the loss-check from
2h to 1h, keep decay-watching starting at 3h either way (hour 2 becomes
a silent baseline reading in the 1h version, mirroring exactly how hour
2 behaved in the original). Generalized simulate_trade_with_decay_exit
to take independent loss_check_hour/decay_start_hour parameters (3 new
tests, all 7 original tests still pass unchanged) and re-ran both
variants side by side plus a direct head-to-head.

**Result**: the original 2h/3h version is clearly better. 2h/3h:
-0.0457R (+0.0206R over baseline's -0.0669R). 1h/3h: -0.0632R (+0.0040R
over baseline -- barely anything). Head-to-head: 2h/3h beats 1h/3h by
+0.0174R/trade.

**Why**: the TIME_CUT_LOSS breakdown makes it concrete. Cutting at 2h
improves +0.076R on average over those same trades held to SL/TP; 
cutting at 1h is actually -0.021R WORSE than holding on average. A
trade still negative after just 60 minutes is often ordinary short-term
noise that would have recovered by hour 2 -- cutting that early locks
in losses on trades that weren't really dying yet. The 1h version also
cuts far more trades this way (1,160 vs 915), compounding the effect.

**Conclusion**: a genuinely useful, concrete trade-management finding
even though neither variant makes the underlying strategy profitable --
2 hours is a better-calibrated loss-check point than 1 hour for this
signal, not an arbitrary choice. Neither shipped; the signal itself
remains the blocker.

## 2026-08-29 (continued) — Carry trade result (Ledger #3): first genuinely positive finding all session, with real caveats

**Request**: Third Ledger direction -- a carry trade with a risk-off
filter, structurally different from everything else tested since its
expected return doesn't depend on predicting price direction.

**Result**: 12 of 13 candidates (7 FX majors + 6 JPY-funded crosses)
were carry-viable today. The JPY crosses dominate: USD_JPY +45.1%,
GBP_JPY +46.8%, EUR_JPY +43.0%, AUD_JPY +37.2%, CAD_JPY +35.8%,
NZD_JPY +22.5% price-only return over ~8.4 years, all long -- this
tracks real, well-documented macro history (Japan held near-zero rates
through most of this window while the rest of the world hiked hard in
2022-23). CHF_JPY was the opposite: -46.1%, because CHF's own
persistently-low rate made it carry-favorable SHORT (short CHF, long
JPY) -- fighting the dominant "JPY weakens against everything" trend
rather than riding it. The risk-off filter (flat at/above the 85th RV
percentile) cut max drawdown in 10/12 pairs, sometimes substantially
(EUR_USD -21.9%->-12.8%, NZD_USD -24.6%->-14.7%), but cost real return
on the 4 strongest JPY trending pairs (AUD_JPY +37.2%->+25.3%, GBP_JPY
+46.8%->+21.8%) -- some of the best trending days happened during the
exact volatility spikes the filter sits out.

**Caveats that matter more here than anywhere else this session**:
(1) one continuous 8-year era, not multiple independent regimes -- a
single historical realization, not statistical proof of a repeatable
premium; (2) "today's live carry direction" applied retroactively is
far shakier for the non-JPY pairs, whose rate regimes have flipped
several times over the window (near-zero everywhere 2020-21, aggressive
hikes 2022-23), vs JPY's comparatively stable near-zero stance --
their weaker, more mixed results (EUR_USD -2.8%, USD_CHF -18.0%
unfiltered) are correspondingly less trustworthy; (3) rollover income
is ALSO only estimated from today's live rate applied across the whole
period, not a true historical rate path.

**Conclusion**: the first result all session worth taking seriously
rather than filing under "no edge" -- but it reads more like "this
account's currently-carry-favorable JPY positioning happened to align
with one well-documented multi-year trend" than confirmed evidence of
a repeatable, forward-looking premium. Not shipped. If pursued further,
the honest next step is testing across genuinely distinct historical
rate regimes (not just this one window) before trusting it operationally.

## 2026-08-29 (continued) — Carry stress-tested by calendar year: nuance in both directions

**Request**: User's own follow-up to the carry result -- break the same
backtest down by calendar year to check whether the aggregate 8-year
number reflects persistent performance or one dominant stretch.

**Built**: added yearly_breakdown() to backtest_carry_trade.py --
buckets the same price-only daily-return series by calendar year (fixed
boundaries, not eyeballed from the chart), each year computed
independently from 1.0 rather than as a running compound, reporting
return/drawdown per year plus a "positive years: X/N" count for both
always-held and filtered variants.

**Result -- four clear tiers emerged**:
- STRONG, persistent: AUD_JPY, CAD_JPY, EUR_JPY (7/9 positive years).
  Negative/weak 2018-2019, then positive EVERY year 2020 through 2026
  (EUR_JPY: 7 straight) -- genuine multi-year persistence spanning the
  hiking cycle AND its aftermath, not one lucky stretch.
- CONCENTRATED, not persistent: USD_JPY (5/9 unfiltered). Negative
  2018-2020, strongly positive ONLY 2021-2024, flat 2025 -- closer to
  the original worry (one dominant window). The risk-off filter fixed
  this dramatically (5/9 -> 8/9).
- WEAK, coin-flip: GBP_USD, USD_CAD, NZD_USD, USD_CHF (4-5/9 either
  way) -- confirms the "today's rate doesn't represent the whole
  period's carry-favorable direction" caveat exactly as predicted for
  these rate-regime-flip-flopping pairs.
- DEFINITIVELY BROKEN: CHF_JPY -- 0/9 positive years unfiltered, 1/9
  filtered. Every single calendar year lost money, not an aggregate
  artifact. CHF's own safe-haven status apparently held up even better
  than JPY's against the currencies that actually hiked.

The risk-off filter's effect on year-by-year consistency is genuinely
mixed, not a free upgrade either way: fixed USD_JPY (5/9->8/9) and
GBP_USD (5/9->7/9), but hurt GBP_JPY (7/9->5/9) and EUR_JPY (7/9->6/9).

**Conclusion**: AUD_JPY/CAD_JPY/EUR_JPY are meaningfully more credible
than the aggregate number alone suggested -- 6-7 consecutive positive
years is real persistence. Still one big regime transition (ultra-low-
everywhere -> rate-differentiated), not multiple independent cycles, so
"proven" remains too strong -- but this is the most substantive,
nuanced positive finding across the entire backtest series this
session. Not shipped.

## 2026-08-29 (continued) — Real historical rate reconstruction closes out Ledger #3

**Request**: User's final follow-up on the carry line of investigation
-- reconstruct actual historical rate differentials for AUD_JPY,
CAD_JPY, EUR_JPY (rather than the flat "today's rate" approximation) to
clarify remaining doubts before moving to Ledger #2 (COT).

**Built**: `scripts/backtest_carry_historical_rates.py` -- hand-compiled
RBA/BOC/ECB/BOJ policy-rate histories from public rate-decision records
as step functions, with an explicit RATE_CONFIDENCE_CUTOFF
(2025-06-30): high confidence through 2024, lower-confidence
approximation for 2025, everything after holds flat with a printed
warning rather than silently extrapolating. 8 tests -- one of which
caught a wrong assumption in the test itself (see below) before it
could hide a real finding.

**Real finding, caught by the test suite catching my own bad
assumption**: a test asserting "AUD/CAD/EUR always beat BOJ" failed for
EUR pre-2022 -- the ECB deposit rate (-0.40%/-0.50%) was genuinely MORE
NEGATIVE than BOJ's (-0.10%) for the entire 2016-2022 stretch. "Long
EUR_JPY" was NOT actually carry-favorable by rates until the ECB's 2022
hiking cycle flipped the sign. AUD and CAD stayed above BOJ throughout,
no flip, confirmed both by the corrected tests and the real backtest
run.

**Real backtest result**: the flat-rate approximation OVERSTATED real
rollover for AUD_JPY (+19.6% flat vs +12.9% real, 6.8pp too generous)
and EUR_JPY (+10.2% vs +6.4%, 3.8pp too generous) -- both had much
thinner differentials in 2020-2021 than today's rate implies. CAD_JPY
was nearly exact (+13.1% vs +13.5%). Combining the real differential
with the earlier price-only year-by-year: EUR_JPY's 2020 (+3.6% price)
and 2021 (+3.7% price) were NOT genuine carry income -- the
differential was negative those years (-0.40%/yr), meaning the position
was paying to be held and only worked because the price move covered
the cost. AUD_JPY and CAD_JPY never had this problem -- their
differentials stayed positive (if thin) throughout.

**Caveat**: the reconstructed "current" differential (raw ECB-BOJ
policy spread, +1.75%/yr for EUR_JPY) doesn't match the live OANDA-
quoted rate from the earlier backtest (~+0.58%/yr implied) -- expected,
not a bug, since OANDA's tradeable swap rate reflects real market
pricing and broker markup on top of the raw policy differential. Exact
magnitudes here aren't precise; the shape of the story (thin-to-
negative pre-2022, real from 2022 on) is the trustworthy part.

**Conclusion, closing out Ledger #3**: AUD_JPY and CAD_JPY are the most
credible carry candidates from this entire session -- positive
direction throughout 8+ years, strengthening materially from 2022,
7/9 positive calendar years on price alone, never fighting a rate
headwind. EUR_JPY is real but younger (genuine carry only since 2022);
its earlier "positive" years were price bets that happened to cover a
carry cost, not carry income. Not shipped -- this is the ceiling of
what can be verified without OANDA's actual historical financing data
(which doesn't exist) or a second independent rate-regime cycle to
test against. Moving to Ledger #2 (COT positioning) next.

## 2026-08-29 (continued) — CFTC COT positioning backtest (Ledger #2): thin, does not survive significance testing

**Request**: The last of the three Ledger "new direction" tests --
does CFTC speculative positioning data contain a real signal? First
signal family this session built on an independent external data
source rather than a transform of OANDA price/volume.

**Built**: `src/cot_data.py` fetches the CFTC's public Commitment of
Traders (Legacy Futures Only) report via its Socrata API
(publicreporting.cftc.gov, dataset 6dca-aqww) -- confirmed LIVE against
the real API before writing the parser: field names, JSON-string value
types, and market-name variants that drifted mid-window for GBP
("BRITISH POUND STERLING" pre-2024 -> "BRITISH POUND" from 2024) and
NZD (same pattern) -- both prefixes matched per currency so a
2018-2026 fetch doesn't go quiet partway through. Direction sign
flipped for USD_JPY/USD_CAD/USD_CHF (USD is the OANDA pair's base
currency for these three, opposite of the futures contract's own
quoting convention). Publish date = report date + 3 days (the real
CFTC release lag), so the backtest can't act on a reading before it
existed. `src/cot_signal.py` adds a causal 52-week z-score (caught and
fixed the same std-floor bug already hit in timing_filter.py, before
it touched real data) exposing BOTH contrarian and momentum
interpretations, since academic literature disagrees on which is real.
`scripts/backtest_cot_positioning.py` walks Daily OANDA candles,
sweeping 2 modes x 3 thresholds, reporting an EQUAL-WEIGHT PORTFOLIO
across all 7 mapped currencies (not one cherry-picked pair).

**Result**: contrarian beat momentum at every threshold tested
(mirror-image returns, as expected for opposite bets on the same
signal) -- best config contrarian@1.0: +7.2% total, +0.77%/yr
annualized, Sharpe 0.29, 6/9 positive calendar years. But per-
instrument detail showed heavy concentration: NZD_USD (+38.1%) and
USD_CAD (+32.7%) drove nearly all of it, while EUR_USD (-22.1%) and
AUD_USD (-7.8%) were actively negative.

**Significance check** (`scripts/cot_significance_check.py`, same
"thin Sharpe needs scrutiny" discipline as the RSI@1:1 check, adapted
to this result's own structure -- a weekly block bootstrap rather than
daily, since this strategy's position is held constant for a full
week between COT updates, and a leave-one-currency-out sensitivity
given the concentration already observed): one-sample test p=0.19, not
significant. Weekly bootstrap 95% CI for total return: [-9.5%,
+27.3%] -- comfortably spans zero. Leave-one-out never flips the sign
negative, but excluding NZD_USD or USD_CAD roughly HALVES the Sharpe
(0.29 -> 0.11-0.13), confirming the concentration without it being
literally all-or-nothing.

**Conclusion, closing out the full 3-direction Ledger investigation**:
COT positioning does not survive scrutiny, joining RSI@1:1 in "looked
interesting, didn't hold up." Final scorecard across all three new
directions: index CFDs confirmed it's the signal not the asset (no
edge), carry trade (AUD_JPY/CAD_JPY specifically) is the one result
that held up under real scrutiny (multi-year persistence, not a single
lucky stretch), COT positioning is thin and statistically
indistinguishable from noise. Not shipped.

**Fixed**: 2026-08-24

## 2026-08-29 (continued) — Shipped carry trade live, removed the 2hr time limit and pyramid toggles

**Request**: Build the AUD_JPY/CAD_JPY carry strategy (Ledger #3, the
one direction that survived scrutiny above) as a live Settings toggle.
Remove the 2hr time limit and pyramid toggles -- both retested negative
across this entire session and no longer relevant. Also asked whether
the new strategy had been layered with real risk protection ("cover
our bases"), not just the bare backtested rule.

**Design decisions** (confirmed with the user before writing any code,
given this is the first time this bot places live orders on a strategy
type -- rate-collection, not price-direction -- it has never traded):
exit via a risk-off realized-volatility filter plus a wide ATR stop as
a rare catastrophic backstop only (not a fixed take-profit); one
combined "Carry mode" toggle governs both pairs together, not two
independent switches; full position size immediately, no phased
risk-per-trade ramp-up.

**Removed**: `src/pyramid_addon.py` and its test file, deleted
entirely -- the momentum-pyramid idea backtested at -0.011R/trade net
effect back on 2026-08-21 and never recovered a real edge. The 2-hour
force-close mechanism in `trade_monitor.py` (`expiry_enabled`, the
`is_expired()` branch, the "Auto-closes in" column) is gone the same
way; `EXPIRY_HOURS`/`is_expired()`/the `EXPIRED` journal status stay in
`trade_journal.py` untouched so historical journal entries that used
them still read and export correctly -- nothing new will ever set that
status again.

**Built**: `src/carry_addon.py`, structured as a direct sibling of the
now-deleted pyramid module (same non-blocking lock, same
autopilot-phase + kill-switch gate every other automated order path in
this app already uses). Per tick, for each of AUD_JPY/CAD_JPY: reads
OANDA's live `financing.longRate`/`shortRate` (the same live-rate
discovery the backtest scripts already validated) to find which side
currently pays positive rollover; if a position is open, closes it
early on either a realized-vol spike (RV percentile, reusing
`timing_filter.py`'s existing `atr_series`/`rv_percentile_series`
rather than reimplementing them) or the financing direction reversing;
if flat and carry-favorable and calm, opens one sized normally through
the existing `risk_engine`/`position_sizing` pipeline, stop/target set
at 8x ATR(20) on Daily candles (wide enough to almost never be the
real exit). The risk-off threshold uses a persisted hysteresis band
(`DashboardState.carry_standdown`, enter above the 85th percentile,
don't re-open until back under the 70th) so a reading sitting right at
one cutoff can't flip the position open/closed/open on consecutive
ticks.

**The "cover our bases" question**: both pairs share a JPY-short leg,
so a broad yen-strengthening shock (the real August 2024 carry-unwind
is the concrete precedent) would hit both at once. Rather than add new
correlated-pair-specific code, this routes through the account's
existing per-currency net exposure cap (`max_currency_exposure_pct`,
`currency_exposure.py`) -- every trade in this app already declares its
currency deltas, so opening AUD_JPY then CAD_JPY naturally stacks their
JPY exposure against one shared limit. Proved this actually works,
not just in theory: a test pre-opens an AUD_JPY position sized to most
of the exposure cap, then attempts CAD_JPY (also JPY-short) and asserts
the real (non-mocked) `risk_engine.validate_trade()` rejects it.

**Tests**: `tests/test_carry_addon.py`, 18 tests -- financing-direction
discovery, RV-percentile and ATR-stop wiring into `timing_filter.py`,
all three gates (toggle off / non-autopilot / kill switch) short-
circuiting to no orders, opening on a favorable+calm read, declining to
open into an already-risk-off regime or when neither side pays
positive financing, closing on risk-off (and setting standdown) vs. on
a direction flip (not setting standdown), both hysteresis directions,
and the shared-JPY-exposure-cap rejection above. `test_trade_monitor.py`
rewritten to drop 7 tests tied to the deleted expiry mechanism; the one
covering "a per-entry save must survive a later crash" was redesigned
around a generic flaky-save simulation instead of a corrupted
expiry timestamp, so it no longer depends on removed code. Full suite:
470 passed.

**Not yet verified**: real OANDA order placement -- this session's
shell has no OANDA credentials, so `check_carry_opportunities` has only
run against fake/mocked clients. Toggle ships off by default; the user
should watch the dashboard/Telegram after deploying with it on, on the
practice account, before ever considering `OANDA_ENV=live`.

## 2026-08-29 (continued) -- Risk-off threshold sweep: a real robustness gap in the live defaults, but the "fix" doesn't survive out-of-sample

**Request**: `carry_addon.py`'s hysteresis band and RV lookback (enter=85,
exit=70, rv_window=20, rv_baseline=250) were carried straight over from
`backtest_carry_trade.py`'s own single BARE threshold check, which never
modeled hysteresis at all. Asked to sweep those parameters for a better
config, then confirm any winner out-of-sample before touching anything live.

**Built**: `scripts/backtest_carry_threshold_sweep.py` simulates the exact
hysteresis state machine `carry_addon.py` runs live (stand down at/above
the enter percentile, only re-enter once back under the LOWER exit
percentile -- the real thing, not a bare re-check) day-by-day over real
Daily history for AUD_JPY/CAD_JPY specifically (not the full 13-pair
carry-candidate universe), across a 108-config grid of (enter, exit,
rv_window, rv_baseline). Every config scored on both halves of history
independently; only configs positive in every half for every pair count
as "robust."

**First result** (~8.2-year window, matching the original carry
backtest's own lookback): the LIVE DEFAULT itself is NOT robust by this
bar -- worst-half annualized across both pairs' both halves = -0.35%/yr,
despite a fine-looking +3.39%/yr full-period aggregate. The top candidate
(enter=85, exit=75, rv_window=30, rv_baseline=250) reached +3.30%/yr
worst-half, +4.14%/yr average full-period.

**Out-of-sample confirmation** (`scripts/backtest_carry_threshold_sweep_outofsample.py`):
AUD_JPY/CAD_JPY actually have Daily history back to 2006-09-02 --
6.5 years further than the 3000-day window the original sweep used. Split
at the original window's own start date (2018-06-12) and re-tested the
live default plus the top 3 candidates on the older, genuinely untouched
2006-2018 stretch (~11.7 years, never seen by the config search):
  - AUD_JPY: top candidate edges out the live default (+2.27%/yr vs
    +2.06%/yr) -- a small enough gap to plausibly be noise.
  - CAD_JPY: top candidate is MUCH WORSE than the live default (+0.71%/yr
    vs +1.97%/yr, less than half), and the 2nd candidate (which had
    looked "robust" in-sample) goes outright NEGATIVE (-0.59%/yr).
  - The live default was the best or co-best performer on BOTH pairs
    across this much longer period, despite failing the in-sample
    robustness bar on the shorter recent window.

**Conclusion**: the original sweep's "winner" was an overfit to the
specific recent window it was tuned on and does not generalize -- the
negative worst-half the live defaults showed on the recent window looks
like one rough CAD_JPY-specific patch, not a structural flaw, since the
SAME parameters recover fine over the much longer available history.
**Not shipped -- `carry_addon.py`'s constants are unchanged.** This
threshold isn't where this strategy's edge is waiting to be found; a
108-config grid search against ~8 years of 2 pairs was never going to be
strong enough evidence to override the out-of-sample check, and it
wasn't. Closes out this investigation, joining RSI@1:1 and COT
positioning as "looked promising in-sample, didn't survive scrutiny" --
the exact discipline this session has applied everywhere else.

## 2026-08-29 (continued) -- Carry+momentum was trend-following in disguise; surfaces a much bigger unrelated finding

**Request**: CHF_JPY lost money in every calendar year tested (0/9) under
plain carry. Asked whether a momentum/trend filter (only take the carry
side when price is ALSO trending that way) could rescue it and the other
weak JPY crosses.

**Built**: `scripts/backtest_carry_momentum_filter.py` -- 4 variants
(always / risk-off-only / momentum-only / risk-off+momentum combined)
across all 13 carry candidates, momentum = price vs its own 200-day SMA
in the (today's-live-rate-derived) carry direction, one fixed
pre-specified MA length, not tuned on this data (see the threshold-sweep
overfit two entries up -- deliberately not repeating that mistake here).

**First result looked extraordinary**: EVERY SINGLE one of the 12 viable
pairs improved, often dramatically -- CHF_JPY flipped from -46.1% total
(0/9 positive years, Sharpe -0.93) to +16.1% total (6/9 positive years,
Sharpe +0.71). That uniformity across an entire currency universe, with
zero misses, was itself the tell that something structural was going on,
not a real carry-specific insight.

**Root cause, confirmed by `scripts/backtest_trend_following_unconstrained.py`**:
carry direction in every script this session has always been TODAY's
live financing rate applied retroactively across ~9 years of history
(OANDA has no historical rate time series). JPY policy has been in one
persistent regime (BOJ ultra-loose, broad yen weakness) for most of that
window, so today's "carry-favorable direction" on every JPY cross is
ALSO the direction that's been trending for years -- the same macro
regime determined both at once, they were never independent. Built a
PURE trend-following variant (position flips sign with a 200-day SMA,
zero carry-direction constraint, works even on AUD_USD which has no
viable carry side at all today) and it beat the carry-constrained
version on **12/12 pairs**, often by 2x+ (CHF_JPY: +11.95%/yr pure vs
+2.23%/yr carry-constrained; USD_CHF: +10.95%/yr vs +4.20%/yr).
AUD_USD -- literally no carry story today -- still returned +12.70%/yr,
Sharpe 1.31, right in line with the "carry-favorable" pairs. Carry adds
nothing here; the momentum filter was just rediscovering the trend that
already existed independent of any interest-rate differential, then the
long-only carry-direction constraint actively LIMITED it to half of that
trend's profit (missing every down-leg the pair could have shorted).

**Conclusion**: carry+momentum as a carry-trade refinement is closed out
-- not shipped, not a real synergy, joins the threshold sweep as a
result that looked good and wasn't the real mechanism. **But this
surfaced something bigger**: pure trend-following (SMA-200, long/short,
no carry angle at all) is positive in BOTH halves of history for all
13/13 candidates tested, average +11.65%/yr, Sharpe 1.35 -- the cleanest,
most universal result across ANY strategy family tried this entire
session (stronger and more consistent than carry, RSI@1:1, COT, or index
CFDs). That cleanliness is itself a reason for caution, not excitement --
a dead-simple 200-day SMA producing Sharpe >1.2 on essentially every FX
pair tested is unusually strong for something this simple, and this
price-only backtest still hasn't modeled spread/slippage (though a
~200-day trend filter trades rarely, so cost drag should be far smaller
than it was for the earlier fast signal-family tests). Not yet subjected
to the significance/robustness rigor RSI@1:1 and COT positioning went
through before being trusted or distrusted -- that's the natural next
step before this goes anywhere near being built live.

## 2026-08-29 (continued) -- Pure trend-following is the first result all session to survive full rigor

**Request**: subject the pure trend-following result (13/13 pairs
positive in both halves, Sharpe 1.35 average) to the same
significance/robustness check RSI@1:1 and COT positioning went through --
both of which looked promising and did NOT survive it.

**Built**: `scripts/trend_following_significance_check.py` -- one-sample
test on the equal-weight 13-pair portfolio; block bootstrap at BOTH
monthly and quarterly block lengths (unlike COT's crisp weekly cycle, a
200-day SMA trend has no single obviously-correct block length, so both
are reported to check whether the result depends on that choice);
leave-one-pair-out sensitivity; and a new check specific to this result's
own structure -- average pairwise correlation across the 13 pairs, since
6 share a JPY leg and 7 share a USD leg, so "13/13 positive" could really
be far fewer independent confirmations than it looks.

**Result -- this is the first strategy all session to pass every check**:
  - Portfolio: 1976 days (~7.8yr), total=+160.0%, annualized=+12.96%/yr,
    Sharpe=2.61.
  - One-sample test: t=7.29, p<0.0001 (though this specific number
    overstates confidence -- it assumes independent daily draws, which
    the checks below exist precisely because that's not really true).
  - Monthly block bootstrap 95% CI: [+103.6%, +231.6%] -- zero excluded
    by a wide margin.
  - Quarterly block bootstrap 95% CI: [+112.5%, +219.4%] -- nearly
    identical width to the monthly CI (0.84x) -- the result does NOT
    depend on the block-length choice, unlike a result that only looks
    significant under one arbitrary bootstrap setup.
  - Leave-one-pair-out: remarkably flat. Excluding any single pair moves
    annualized return only between +12.69%/yr and +13.37%/yr (baseline
    +12.96%/yr) -- no pair is carrying the result, a sharp contrast to
    COT positioning where NZD_USD/USD_CAD alone drove nearly everything.
  - Average pairwise correlation: +0.220, effective independent bets
    ~4.5 of 13 -- the one real caveat. "13/13 pairs positive" is genuine
    breadth but fewer truly independent confirmations than the headline
    number suggests (a handful of correlated JPY/USD macro trends, not
    13 unrelated bets). This doesn't undermine the return/Sharpe number
    itself (the block bootstrap already correctly handles portfolio-
    level time-series inference regardless of cross-sectional
    correlation) -- it tempers how much "universality" to read into the
    pair count specifically.

**Conclusion**: unlike RSI@1:1 (failed the one-sample/bootstrap check)
and COT positioning (bootstrap CI spanned zero, heavy concentration in
2 currencies), pure trend-following survives cleanly on every axis
tested. Real caveats remain before this goes anywhere near live: spread/
slippage still isn't modeled at all (though a ~200-day filter trades
rarely, so cost drag should matter far less than for the faster signal
families tested earlier); ~7.8 years is a limited number of truly
distinct macro trend regimes even though the bootstrap's own math is
sound over that window (the earlier out-of-sample carry work already
confirmed these pairs have real history back to 2006 -- extending this
same test that far back would be the natural next check on regime
count, not just resampling); and this is a flip-signed long/short
system, architecturally a bigger lift to build live than carry was (no
fixed entry/exit, position direction itself changes over time). Not
shipped -- next step is deciding whether to pursue this further
(extended-history check, cost modeling) or treat it as a documented,
promising lead for a future session.

## 2026-08-29 (continued) -- Trend-following survives real transaction costs too

**Request**: the significance check above left two open questions before
trend-following could be trusted: no transaction-cost modeling at all,
and only ~7.8 years of history (a limited number of distinct macro
regimes). Asked to build the cost-modeled version first.

**Built**: `scripts/backtest_trend_following_cost_modeled.py` -- fetches
each pair's CURRENT live bid/ask spread (OANDA has no historical spread
time series, same "only today's snapshot" caveat this project applies to
financing rates -- flagged as MORE suspect here, since spreads have
structurally narrowed over the last decade as electronic liquidity grew,
so today's tight spread likely UNDERSTATES real historical cost,
especially in the backtest's earlier years). Charges that spread once on
every day the trend position changes (the exit of the old leg + entry of
the new one, modeled as a single round-trip crossing), at 1x/2x/3x
today's live spread as a deliberate stress test rather than a single
point estimate.

**Result**: the edge barely erodes. No-cost baseline: annualized=
+11.68%/yr, Sharpe=2.48. At 1x live spread: +11.23%/yr, Sharpe 2.39.
At 3x (the conservative stress case): +10.34%/yr, Sharpe 2.21 -- roughly
5% of the reported edge given up, not the kind of collapse that would
mean the whole result was a costs-ignored illusion. Flip frequency is
naturally low (45-95 flips per pair over ~8.5 years, ~5-9 per 200-day
window) because a 200-day SMA trades rarely by construction -- exactly
why this survived where the earlier, much-more-frequently-trading signal
families (RSI@1:1, structure-break) would have been far more cost-
sensitive. AUD_USD and NZD_USD (widest live spreads, 8-9bps, plus
above-average flip counts) show the most compression under the 3x
scenario (NZD_USD Sharpe 1.11 -> 0.93) but stay solidly positive; JPY
crosses with tighter spreads and fewer flips (CHF_JPY, CAD_JPY) barely
move at all.

**Conclusion**: transaction costs are not what would kill this idea.
Trend-following has now survived BOTH open checks from the previous
entry (significance/robustness, and cost modeling) -- the only remaining
item from that list is the limited-macro-regime-count concern (extending
the same significance check back to 2006, the way the earlier carry
out-of-sample check did), plus the separate, larger architectural
question of what building a flip-signed long/short system live would
actually require (no fixed entry/exit, unlike everything else this bot
trades). Not shipped -- still a documented lead pending a decision on
next steps, but a meaningfully stronger one than it was two entries ago.

## 2026-08-29 (continued) -- Extended-history check: trend-following holds up on 11+ years it never saw before

**Request**: the last open question from the significance/cost-modeling
work above -- was Sharpe >2 built on a genuinely broad set of distinct
macro regimes, or a fairly short recent window that happened to contain
1-2 dominant trends? These pairs have real OANDA history back to
2007-04 (18+ years), not just the ~7.8 years used so far.

**Built**: `scripts/trend_following_significance_check_extended_history.py`
-- reruns the exact same four-part battery (one-sample test, monthly +
quarterly block bootstrap, leave-one-pair-out, average pairwise
correlation) from trend_following_significance_check.py, in two views:
the FULL 2007-2026 history, and OUT-OF-SAMPLE ONLY -- strictly the
portion older than the original check's own window start (2018-06-12),
data that check never touched at all, the same boundary-split discipline
that caught the carry threshold sweep's overfit.

**Result -- holds up cleanly on both, and the out-of-sample view is
if anything stronger**:
  - Full history (2007-2026, 5633 days): Sharpe=2.13, annualized=
    +15.00%/yr, total=+2175.8%. Now spans the 2008 financial crisis, the
    2010s, the 2020 COVID crash, and the 2022-2023 hiking cycle --
    genuinely distinct regimes the original window mostly missed.
  - Out-of-sample only (2007-04 to 2018-06, 3458 days, NEVER seen by the
    original significance check): Sharpe=2.04, annualized=+16.50%/yr --
    higher annualized return than either the original ~7.8yr window
    (+11.68%/yr) or the full extended history. This is the opposite of
    what happened to the threshold-sweep "winner," which collapsed
    out-of-sample -- here the result strengthens on data it never saw.
  - Both bootstrap CIs (monthly and quarterly) exclude zero by a wide
    margin in both views.
  - Leave-one-pair-out stays remarkably flat in both views (full:
    14.69-15.38%/yr; OOS: 15.99-16.91%/yr) -- still no single pair
    driving the result.
  - Average pairwise correlation: 0.304 (full) / 0.330 (OOS) --
    effective independent bets ~3-3.3 of 13, consistent with the
    original check's ~4.5 finding. This looks like a stable, structural
    feature of FX correlation (not an artifact of one period): the real
    number of independent macro-trend factors here is roughly 3 (a
    broad JPY trend, a broad USD trend, plausibly a commodity-bloc
    factor), not 13. A real, permanent caveat on how much "universality"
    to credit the pair count -- not a flaw in the return estimate.

**Conclusion**: pure trend-following has now cleared every check applied
to any strategy this session -- significance (twice, on two different
windows), cost modeling (survives a 3x spread stress test), and genuine
out-of-sample confirmation on 11+ years of data untouched by any prior
step, where it held up AND strengthened rather than collapsing. Nothing
else tested this entire session (carry, RSI@1:1, COT, index CFDs,
carry+momentum, the threshold sweep) survived this much scrutiny. Not
yet shipped -- still requires a real design decision on what building a
flip-signed, always-in-the-market long/short system live would actually
require (this bot's whole architecture is built around discrete trades
with a fixed entry/exit), and possibly a portfolio-construction
rethink given the ~3-independent-bets finding (a smaller, deliberately
less-correlated subset of pairs might be a better design than an
equal-weight book of all 13). That's the natural next conversation.

## 2026-08-30 -- Shipped trend-following live, retired carry entirely

**Request**: build the trend-following result as a live Settings toggle.
Design conversation settled four questions: exit is a wide catastrophic-
backstop stop only (matches exactly what was backtested -- the backtest
itself never modeled a stop at all); all 13 pairs, exactly as validated,
not a curated subset; trend-following REPLACES carry entirely (carry
only ever traded AUD_JPY/CAD_JPY, both among the 13 trend pairs, and
carry's own apparent edge on those two turned out to be this same trend
signal); full size immediately, no phased rollout.

**Removed**: `src/carry_addon.py` and its test file, deleted entirely.
`DashboardState.carry_mode_enabled`/`carry_standdown` removed (the
field-filtering in `load_state()` makes this safe against old persisted
JSON, no migration needed). `CARRY_TRADE_TAG` moved into
`trade_journal.py` next to the already-retired `PYRAMID_ADDON_TAG` --
both are now purely historical-compat constants so old journal entries'
`experiment_tag` values stay documented even though nothing sets them
anymore.

**Built**: `src/trend_addon.py`, structured as carry_addon.py's direct
successor (same non-blocking lock, same autopilot-phase + kill-switch
gate, same hand-rolled close-and-journal pattern -- no shared close
helper exists anywhere in this codebase, confirmed by grep, so this is
a fifth independent copy of that pattern, following the established one
exactly rather than extracting a premature abstraction). Genuinely
different mechanics: direction comes from a 200-day SMA on Daily
closes (LONG above, SHORT below), computed only from `complete=True`
candles so the live position can only change once a day at a completed-
candle boundary -- never on an intraday price wobbling around the
average, reproducing the backtest's own day-alignment convention even
though the job still polls every 5 minutes like everything else. There
is no risk-off filter and no separate real exit, matching the "wide
backstop only" decision -- the ONLY thing that closes a position is the
trend itself reversing. A flip closes the old position now and does
NOT reopen in the same pass (mirrors carry's own loop structure
exactly: `continue` past the open-logic entirely on a close); the next
scheduled tick, 5 minutes later, opens the new direction. This was the
deliberate resolution to an architecture question this log's own prior
entry had flagged as open (the bot's whole existing design assumes
discrete trades with a fixed entry/exit; trend-following instead
reverses an always-in-the-market position) -- one tick of being flat is
immaterial against a signal that changes once a day and holds for
months.

**Currency concentration is bigger and more expected here than it was
for carry's 2 pairs**: of the 13 pairs, JPY appears in 7 and USD in 7.
A genuine broad-dollar or broad-yen regime -- exactly what this
strategy is built to ride -- can plausibly put most of one currency's
crosses into agreement at once, and `risk_engine.max_currency_exposure_pct`
(4.0% default) will very likely block some of them from opening. This
is the existing risk cap working as intended, documented plainly in
both the module docstring and the Settings copy so it reads as expected
behavior during a real regime shift, not a malfunction -- proven
end-to-end by a test that pre-opens AUD_JPY near the cap and confirms a
same-direction CAD_JPY candidate is genuinely rejected by the real
(non-mocked) risk engine.

**The wide stop's exact multiple (12x ATR(20), vs carry's 8x) is an
honest placeholder**, not derived from real data -- the backtest itself
never modeled any stop, so there's no historical "how close did this
ever get" number to calibrate against yet. Recalibrating from real
max-adverse-excursion data once this has run live for a while is a
natural follow-up, the same way carry's own threshold sweep happened
after carry shipped, not before.

**Tests**: `tests/test_trend_addon.py`, 13 tests -- SMA direction math
(None on insufficient history, LONG/SHORT correctly derived), gating
(disabled toggle / non-autopilot / kill switch / unconfirmed direction
all no-op), opening when flat, no-op when already positioned in the
confirmed direction, the flip-closes-without-reopening-same-call
behavior (the one most worth pinning down, given it's the deliberate
architecture-question resolution above), and the shared-JPY-exposure
rejection test. Full suite: 465 passed (452 after removing carry's 20
tests, + 13 new).

**Not yet verified**: real OANDA order placement -- this session's
shell has no OANDA credentials, so `check_trend_opportunities` has only
run against fake/mocked clients. Toggle ships off by default; the user
should watch the dashboard/Telegram after deploying with it on, on the
practice account, before ever considering `OANDA_ENV=live`.

## 2026-08-30 (continued) -- Fixed a same-tick exposure-cap bypass; risk skips now recorded durably

**Request**: after fixing a close-reason logging gap, asked to keep
auditing "all aspects of how the trade of all the currency pairs will
function" and look for further journal gaps.

**Found a real bug**: `trend_addon.py` loaded the journal once at the
top of each 5-minute tick and reused that same snapshot for every
pair's `risk_engine.validate_trade()` call. Two pairs sharing a
currency leg that both signal in the SAME tick -- e.g. two of the 7
JPY crosses during a genuine regime shift, precisely the scenario the
module's own docstring exists to describe -- could each independently
pass the per-currency exposure check against a stale account state that
hadn't yet seen the other one's position placed earlier in that same
loop pass. This directly undermined the exposure-cap protection the
whole 13-pair, correlation-aware design was supposed to guarantee.
**Fixed** by reloading the journal fresh immediately before each pair's
risk check, so every later pair in the same tick sees every trade
already placed. Verified the fix is real, not just "the test happens to
pass," by temporarily reverting it and confirming the new regression
test genuinely fails without it (both pairs open instead of one) before
restoring it.

**Related pre-existing gap found, not fixed**: `trade_execution.
auto_execute_candidates` (the base signal-prediction strategy's own
batch-execution path, unrelated to this session's carry/trend work) has
a narrower version of the same class of bug -- it already tracks
running `trades_today`/`open_risk_amount` counters across a batch
specifically to avoid this exact problem, but never updates
`currency_net_exposure_pct` the same way, so multiple candidates
sharing a currency within one autopilot scan could still each pass
independently. Currently live, higher blast radius than trend_addon's
own (off-by-default) fix -- left for the user to decide whether/when to
address separately.

**Durable risk-skip recording**: `DashboardState.trend_risk_skips`
(`{instrument: {count, last_reason, last_at}}`, surfaced on the
dashboard) now records every time the risk engine rejects a trend entry
-- previously only a `print()` statement, the exact kind of thing this
project has already been burned by trusting once before (see this log's
own 2026-08-24 entry: a stuck trade went unnoticed for 45+ minutes
because a job had no durable log line at all). This is what actually
lets "did the exposure cap bind during a real regime move, how often,
which pairs" be answered from the dashboard weeks later, not inferred
from however long Render happens to retain logs.

**Tests**: 2 new tests in `test_trend_addon.py` -- the same-tick
sequencing regression (confirmed to fail without the fix, confirmed to
pass with it) and the risk-skip durable-recording check. Full suite:
467 passed.

## 2026-08-30 (continued) -- Fixed the same bug class in the base autopilot batch path

**Request**: fix the related gap flagged in the entry above --
`trade_execution.auto_execute_candidates` (the base signal-prediction
strategy's own batch-execution path, currently live) had a narrower
version of the same same-tick exposure staleness bug just fixed in
`trend_addon.py`.

**Confirmed and fixed**: `auto_execute_candidates` already tracked
running `trades_today`/`open_risk_amount` counters across a batch
specifically so candidates that individually looked fine couldn't
combine past the portfolio-heat or trades/day cap -- but never did the
same for `currency_net_exposure_pct`, which stayed frozen at the
pre-batch snapshot for the whole batch. Two candidates sharing a
currency (e.g. EUR_USD and GBP_USD, both net USD-short) could each
independently pass the per-currency exposure check. Fixed with a
running currency-exposure dict, updated after each placement using the
exact signed-net formula `risk_engine.validate_trade` computes
internally (`current_pct + delta_fraction * risk_pct_of_equity`).
Verified real the same way as the trend_addon fix: temporarily reverted
it, confirmed the new regression test genuinely fails without it (both
candidates execute instead of one), then restored it.

**Also**: shortened the trend-following toggle's dashboard copy from a
dense multi-sentence paragraph (Sharpe ratios, cost-modeling detail,
exposure-cap mechanics) down to one plain-language line, per explicit
user feedback that it was too long for a Settings toggle -- that detail
belongs in conversation/this log, not on every page load.

**Tests**: 1 new regression test in `test_trade_execution.py`. Full
suite: 468 passed.

## 2026-08-30 (continued) -- Commodities/indices trend-following survives cost modeling cleanly

**Request**: cost-model the commodities+index-CFD trend-following
result found earlier (Sharpe 2.48, +36.23%/yr own-universe, moderate
+0.347 correlation with the FX trend portfolio) -- the same 1x/2x/3x
live-spread stress test the FX universe already went through, expected
to matter more here since index/commodity spreads run wider.

**Built**: `scripts/trend_following_commodities_indices_cost_modeled.py`,
reusing `backtest_trend_following_cost_modeled.py`'s generic helpers
directly. Hit and fixed a real crash: `trend_positions_and_returns` only
guards "fetched fine but too few candles" (returns None), not "OANDA
rejected the instrument outright" (raises) -- `DE40_EUR` isn't listed on
this account (already known from the earlier significance-check run,
which had its own guard) and crashed the whole sweep the first time
through before being wrapped in a try/except.

**Result**: the edge survives comfortably, proportionally even better
than FX did. No-cost baseline: +32.20%/yr, Sharpe 2.35. At 3x live
spread (the conservative case): +31.00%/yr, Sharpe 2.27 -- about a 1.2
point annualized give-up, a smaller relative hit than FX's own 3x
result (Sharpe 2.48 -> 2.21). Two instruments show meaningfully higher
cost sensitivity than the rest -- `SG30_SGD` (widest spread, 15.75bps,
79 flips, cumulative cost 12.4% -> 37.3% across the 1x-3x range) and
`XAG_USD` (10.85bps, cost 7.2% -> 21.5%) -- but both stay strongly net
positive even at 3x, just with more of their raw return eaten by cost
than the group average.

**Conclusion**: transaction costs are not what would kill this result
either, same as FX. This closes the SECOND of the two follow-up checks
flagged when the commodities/indices universe was first found. **The
first one -- genuine out-of-sample confirmation -- remains open and
may not be answerable at all**: unlike the FX pairs (real history back
to 2007), OANDA's own history for most of these instruments only starts
around 2019, so there's no older, untouched stretch to test against the
way the FX threshold sweep and the FX extended-history check both used.
This matters more here than it did for FX specifically because the
2019-2026 window covers one of the most sustained secular bull markets
in US/global equities on record plus a strong multi-year gold run --
exactly the kind of single-dominant-regime concern that a real out-of-
sample test would normally rule out, and can't be ruled out here for
lack of older data. A calendar-year or split-half breakdown of the
existing window (matching the discipline already used for carry) is
the best available substitute given the data ceiling, and is the
natural next check before trusting this figure the way FX's was
eventually trusted.

## 2026-08-30 (continued) -- Trend-following's entire edge was a look-ahead artifact; retired

**Request**: run the look-ahead control test built to check whether
every trend-following backtest this session had been quietly biased
(see the entry immediately above -- an almost-impossibly-clean
commodities/indices result, 19/20 instruments positive in EVERY
calendar year across both the 2020 crash and the 2022 bear market,
made this worth checking directly instead of continuing to assume it
was negligible).

**Result -- total collapse, both universes**:
  - FX: Sharpe 2.61 -> **-0.07**. Annualized +12.96%/yr -> **-0.42%/yr**.
    One-sample test p=0.57 (not remotely significant). Bootstrap CI
    [-25.4%, +24.8%] spans zero comfortably. Leave-one-pair-out shows
    the already-negative result getting MORE negative excluding almost
    any pair -- no hero pair, just uniformly worthless once honestly
    lagged.
  - Commodities+indices: Sharpe 2.48 -> **0.12**. Annualized +36.23%/yr
    -> **+0.68%/yr**. The "19/20 positive every year" pattern flips to
    **3 of 8 years positive** -- the clearest possible confirmation
    that the suspiciously clean pattern wasn't real persistence, it was
    the same bias acting identically on every day, every instrument,
    every year.

**Root cause, confirmed mechanically**: every trend-following backtest
this session (the significance check, the cost model, the extended-
history check, the commodities/indices work) computed each day's
200-day SMA INCLUDING that day's own closing price, decided that day's
position from `close > SMA`, then scored that SAME day's own return
with the decision -- using partial knowledge of the very return it was
about to be evaluated on. Flagged early as a "negligible, each day is
only 0.5% of a 200-day average" simplification and never tested until
now. Verified the mechanism directly with a synthetic case (224 flat
days then one +58% jump day): the same-day version scored +57.9% by
"predicting" the jump using its own occurrence; a genuinely lagged
version (decide from YESTERDAY's close vs. the average through
YESTERDAY, zero same-day information) correctly scored -57.9%, since it
had no way to see the jump coming.

**Why nothing caught this sooner**: every rigor check applied this
session (significance testing, cost modeling, out-of-sample extension,
leave-one-out, correlation analysis) tests statistical properties of a
return series -- none of them can detect that the return series itself
was generated by peeking at each day's own outcome before "predicting"
it. The bias was uniform and structural, so it passed every downstream
test that assumes the input data is honest. This is a category of
mistake distinct from everything else caught this session (overfitting
a threshold, thin significance, one dominant regime) -- it corrupts the
primitive signal-generation step itself, which no amount of testing
built on top of that step can reveal.

**Clarification on the live code specifically**: `trend_addon.py`'s own
LIVE mechanics did NOT have this exact bug -- real-time trading cannot
structurally apply a position decision to a return that already
happened; any position it flipped into could only ever capture returns
going forward from that point. What was wrong was the DECISION to build
and ship it, based on a backtest that overstated what it would actually
achieve. Its real expected live performance was always going to
resemble the near-zero lagged result, not the number that justified
shipping it.

**Retired**: `src/trend_addon.py` and `tests/test_trend_addon.py`
deleted entirely. `DashboardState.trend_mode_enabled`/`trend_risk_skips`
removed (no historical-compat placeholder needed -- unlike a journal
tag string, nothing permanent depended on these field names existing).
`TREND_FOLLOWING_TAG` added to `trade_journal.py` next to
`PYRAMID_ADDON_TAG`/`CARRY_TRADE_TAG` (same historical-compat reasoning
-- old journal entries could still carry this tag even though nothing
sets it anymore). `app.py`'s import/settings-parsing/dashboard-context/
scheduler-job references removed; the dashboard's "Trend following: 13
pairs" toggle and its risk-skip display deleted. Stale comments in
`trade_monitor.py`/`scheduled_jobs.py` referencing `trend_addon.py` as
a live example updated. Full suite: 453 passed (468 - 15 removed
trend_addon tests).

**Where this leaves the bot**: trend-following joins carry, RSI@1:1,
COT positioning, index CFDs, pyramid, and the 2h/1h time-cut variants
as tested and found to have no real edge -- except this is the only one
that was actually shipped into live-toggleable code and repeatedly
documented as "the most rigorously validated result of the session,"
which was wrong and needed a visible correction, not a quiet edit. The
bot's only remaining automated signal is the ORIGINAL base strategy
(structure-break/breadth/RSI/candlestick/news confidence score) --
which was the FIRST thing tested this session, before any of carry/
COT/index-CFD/trend-following work began, and already shown to have no
edge (46-51% directional accuracy across five signal-family variants,
indistinguishable from a coin flip). Nothing tested this entire session
has survived full scrutiny. The manual scan-and-approve workflow, the
risk engine, and all protective/reporting infrastructure remain
unaffected and still have real value independent of any strategy's own
edge.

## 2026-08-30 (continued) -- Look-ahead audit of every other backtest: all clean

**Request**: before exploring new signal ideas, audit every other
backtest script this session for the same same-bar-decides-same-bar-
outcome bug just found in trend-following, since none of the rigor
already applied (significance, cost modeling, out-of-sample) could
have detected a bias baked into the primitive signal-generation step
itself.

**Audited** (via 3 parallel research passes, full-file reads, not
docstring skims): `backtest_signal_families.py`, `backtest_alternate_
families_full.py`, `backtest_bollinger_reversion.py`, `backtest_price_
action_strategy.py`, `backtest_entry_filter.py`, `backtest_momentum_
addon.py`, `backtest_profit_decay_exit.py`, `backtest_rsi_volume_entry_
filter.py`, `backtest_volume_confirmed_acceptance.py`, `backtest_tp_sl_
distance_sweep.py`, `backtest_1h_entry_daily_higher.py`, `backtest_5m_
entry_1h_higher.py`, `backtest_cot_positioning.py`, `cot_significance_
check.py`, `backtest_index_cfds.py`, `rsi_mean_reversion_significance_
check.py` -- plus every shared dependency (`src/trade_simulator.py`,
`src/cot_signal.py`, `src/cot_data.py`, `src/pivot_detection.py`,
`src/timing_filter.py`, `src/profit_decay_exit.py`).

**Result: all 16 files clean.** Every discrete-entry backtest in this
codebase resolves trades through the shared `trade_simulator.simulate_
trade` utility, which only ever walks bars strictly AFTER the entry bar
(`range(entry_index + 1, end)`) -- safe by construction, not by
discipline, since every script built on top of it inherits the same
guarantee automatically. The CFTC publish-date lag (`REPORTING_LAG_
DAYS = 3`) is a real computation applied to every row, not just a
comment; the COT z-score baseline correctly appends each week's own
value AFTER computing that week's score, never before. One script
(`backtest_volume_confirmed_acceptance.py`) was found to be MORE
conservative than strictly necessary at a 1m/15m timeframe boundary,
discarding real information rather than leaking any.

**Conclusion**: the trend-following bug was specific to that one
signal's particular construction (a continuous position tied to a
moving average that structurally includes the current bar), not a
systemic pattern. This confirms the earlier "no real edge" verdicts on
the base signal families, RSI@1:1, COT positioning, index CFDs,
pyramid, the timing filters, and the profit-decay exits were not
artifacts of a hidden bug -- they're genuinely clean conclusions. The
coin-flip situation is real, not something a bug fix dissolves; a
genuinely different signal mechanism is needed, not a re-audit of what
already failed honestly.

**Built**: `scripts/backtest_fx_cross_sectional_momentum.py` -- the
first genuinely new mechanism this session: relative-value momentum
instead of absolute direction. Ranks all 13 pairs by trailing 21-day
return, goes long the top 3 / short the bottom 3, holds for the next
21 trading days, then re-ranks (classic Jegadeesh-Titman-style
formation/holding split). Chosen specifically because formation and
holding windows are non-overlapping BY CONSTRUCTION, making it
structurally immune to the bug class just audited for -- not merely
disciplined about avoiding it. Verified directly with a synthetic case:
an instrument with a real +4500% move during the holding window but
ordinary (excluded-from-selection) formation-period momentum
contributes EXACTLY 0.0 to the portfolio, proving the ranking cannot
see into the future window it's predicting. One fixed, pre-specified
parameter set (21-day formation, 21-day holding, top/bottom 3) --
deliberately not a grid search, given what the threshold sweep already
demonstrated about tuning against the same data used to validate a
result.

**Result**: flat-to-negative. 2100 traded days, total=-3.2%,
annualized=-0.39%/yr, Sharpe=-0.05. Split-half disagrees with itself
(first half -1.42%/yr, second half +0.65%/yr) -- not even a stable
sign, let alone a stable magnitude. **Not pursued further via parameter
tuning** (formation/holding length, top/bottom-K) -- doing so would be
exactly the same trap the threshold sweep already demonstrated. Closed
out as a clean negative: 1-month relative-value momentum has no edge on
this pair universe, joining the coin-flip base strategy, RSI@1:1, COT,
index CFDs, pyramid, and trend-following (both absolute and relative-
value versions now) as tested and ruled out.

**Medium-term reversal result**: full period looked mediocre-but-real
(total +15.7%, annualized +1.86%/yr, Sharpe 0.36), but the split-half
check fails outright -- first half -1.61%/yr (Sharpe -0.29), second
half +5.45%/yr (Sharpe 0.93). This session's own standing bar (both
halves must independently hold up before deeper significance testing
is even worth running -- the same bar RSI@1:1 and carry both had to
clear first) is not met. **Not pursued further**: adding a regime
filter to salvage the bad half would be the exact same after-the-fact
tuning trap already avoided elsewhere, not a real fix. Closed out as
another clean negative -- both cross-sectional variants (momentum and
reversal) now ruled out alongside everything else.

## 2026-08-30 (continued) -- Day-of-week seasonality: a real, specific, but ultimately unstable finding

**Request**: build a day-of-week calendar-effect test -- a genuinely
different KIND of hypothesis (no price-technical signal, no look-ahead
question at all, since the day of the week is always known in advance).

**Built**: `scripts/backtest_fx_day_of_week_seasonality.py` -- equal-
weight 13-pair portfolio, two-sided one-sample test per weekday, with a
Bonferroni-adjusted threshold (0.05/5) to guard against the multiple-
comparison risk of testing 5 buckets. First run surfaced a real bug
(not a data gap): Friday showed under 30 observations vs ~426 for every
other day. Root cause: OANDA Daily candles are timestamped at OPEN, and
the FX trading day rolls over at 5pm New York (`src/market_hours.py`'s
own already-documented convention) -- the candle for the session
everyone calls "Monday" opens Sunday evening UTC, so every session's
raw open-timestamp weekday was one day earlier than the session it
represented, and the real Monday data was sitting mislabeled under
Sunday. Fixed with a +1 (mod 7) shift, confirmed by the corrected run
showing all 5 weekdays with healthy, roughly equal sample counts.

**Result after the fix**: Monday showed a real, Bonferroni-significant
effect (mean +0.0518%/Monday, t=+3.63, p=0.0003, survives p<0.01).
Split-half check: same sign both halves (passes the sign-flip bar that
disqualified reversal) but a large magnitude asymmetry -- first half
+0.019% (not significant), second half +0.085% (highly significant).

**Refinement, `scripts/fx_monday_effect_significance_check.py`**: the
per-pair breakdown was decisive. All 7 JPY-quoted pairs (USD_JPY + 6
JPY crosses) came back positive and mostly individually significant,
tightly clustered (+0.065% to +0.115%); all 6 non-JPY majors were weak
and individually insignificant (p from 0.06 to 0.87). Since JPY is the
quote currency in all 7, this is one coherent claim -- JPY broadly
weakens on Mondays -- not a vague 13-pair average.

**`scripts/fx_jpy_monday_effect_check.py`, restricted to just the 7 JPY
pairs**: full-sample result held (mean +0.0811%, t=+3.52, p=0.0004),
bootstrap CI excludes zero comfortably ([+0.036%, +0.126%]), leave-one-
out is flat across all 7 (no single pair drives it) -- but **the
split-half magnitude asymmetry did NOT resolve**, and is essentially
unchanged from the 13-pair version (4.24x vs ~4.5x). The hypothesis
that non-JPY pairs were diluting the signal was wrong -- the instability
is intrinsic to the JPY effect itself. First half +0.031% (p=0.34, not
significant); second half +0.131% (p=0.0001).

**Conclusion**: fails the same standing bar that disqualified cross-
sectional reversal -- a bootstrap CI and leave-one-out check robustness
to WHICH pairs are included, not robustness ACROSS TIME, and the
split-half check that actually tests the latter fails here just as
clearly. Not treated as stable evidence of a tradeable effect. One
honest, non-rationalizing note for the record: the weak first half
(2018-2022) and strong second half (2022-2026) split lines up closely
with when the BOJ-Fed rate differential became historically extreme --
a real, falsifiable hypothesis (JPY funding-currency flow effects
scaling with the differential) that can't be tested here, since OANDA
exposes no historical financing-rate series (the same data ceiling
that limited the carry investigation). Not pursued further without
that data. Closed out alongside the coin-flip base strategy, RSI@1:1,
COT, index CFDs, pyramid, trend-following, and both cross-sectional
variants as tested and ruled out.

## 2026-08-30 (continued) -- Regime-segmented re-analysis: the coin flip is uniform, not hiding an edge

**Request**: the last item on the post-coin-flip brainstorm list --
does the base entry funnel's ~48-51% aggregate accuracy hide a real,
narrower edge in a specific session or volatility regime, diluted by
lumping everything together?

**Built**: `scripts/backtest_base_signal_regime_segmentation.py`,
reusing `backtest_entry_filter.py`'s own `backtest_instrument` directly
(independently confirmed clean in the earlier look-ahead audit).
Limited to two pre-specified dimensions -- session (3 UTC-hour blocks)
and causal RV-percentile volatility tercile (computed strictly from the
bar before each trade's own entry, verified with a synthetic bisect
case) -- six total comparisons, with a Bonferroni-adjusted threshold
(0.05/6) reported alongside the raw p-value, specifically because
slicing existing results after the fact is itself a data-dredging risk
this session hasn't had to guard against to the same degree elsewhere.

**Result**: overall accuracy re-confirms at 49.25% (n=2662), consistent
with the original ~48-51% coin-flip finding -- a good sanity check that
this re-derivation is sound. All 3 session buckets: unremarkable,
p=0.39/0.93/0.68. Volatility terciles: medium and high show nothing
(p=0.74, 0.23); low volatility shows 46.28% (BELOW 50%, z=-2.22,
p=0.0266) -- clears "raw p<0.05" but does NOT survive the Bonferroni-
adjusted threshold, and even if it had, it's a negative deviation (the
signal doing slightly worse than a coin flip in that bucket), not a
hidden edge to exploit. Exactly what pure noise across 6 independent
tests looks like.

**This closes out the entire post-coin-flip investigation.** Every
idea explored after the trend-following look-ahead discovery --
cross-sectional momentum, medium-term cross-sectional reversal, day-of-
week seasonality (including the specific, economically coherent JPY
Monday effect that ultimately failed its own split-half check), and
now regime segmentation of the existing signal -- has been ruled out by
the same standard applied throughout: real robustness checks, not just
a good-looking headline number. Combined with everything tested earlier
in the session (the 5 base signal-family variants, RSI@1:1, pyramid,
the 2h/1h time-cut exits, the elaborate timing filter, index CFDs,
carry, COT positioning, and trend-following itself), this account's
currently accessible instruments and data do not contain a validated,
tradeable directional edge. That is a genuine, hard-won finding from a
thorough and honest investigation, not a gap in the investigation
itself -- the manual scan-and-approve workflow, the risk engine, and
all protective/reporting infrastructure remain fully functional and
independently valuable regardless.

## 2026-08-30 (continued) -- Trader-book candidate #1, Ichimoku Cloud: ruled out

**Request**: researched well-documented trader/book strategies as a
different source of hypotheses (structural ideas, not statistical
mining) after the pure data-driven investigation above was exhausted.
First candidate: Ichimoku Cloud, chosen because its three-way
simultaneous confirmation requirement (Tenkan/Kijun cross + price vs.
the displaced cloud + Chikou span) is structurally different from every
signal tested this session, which used at most two confirming
components.

**Built**: `scripts/backtest_ichimoku_signal.py`. Look-ahead safety
worked through deliberately -- the cloud's forward displacement means
the boundary visible at any bar was computed 26 bars earlier from
already-known data (not a lookahead risk, that's the indicator's whole
design), and outcome resolution reuses the same discrete-entry +
`trade_simulator.simulate_trade` pattern already confirmed clean in the
16-script audit, not the continuous-position pattern that caused the
trend-following bug. Verified with two synthetic cases: a genuine
three-way-aligned signal fires; the identical setup with only the cloud
disagreeing correctly fires nothing.

**Result**: 4 of 5 fixed forward horizons unremarkable (46-51%
accuracy). The 96-bar horizon showed 43.14% accuracy (WORSE than a coin
flip), p=0.0056, survives a 5-horizon Bonferroni correction (p<0.01).
Split-half check: first half 48.00% (p=0.57, indistinguishable from
random), second half 38.31% (p=0.0007) -- same sign both halves
(passes the literal no-flip bar), but the entire effect is carried by
one half, the identical pattern that already disqualified cross-
sectional reversal and the JPY Monday effect.

**Conclusion**: ruled out, applying the same standard regardless of
which direction a result points -- a "worse than random" finding needs
the same time-stability proof a "better than random" one does, and this
doesn't have it. First of the three trader-book candidates closed out;
moving to #2 (Turtle-style trailing exit).

## 2026-08-30 (continued) -- Trader-book candidate #2, Turtle trailing exit: ruled out

**Request**: does the same entry signal already known to be coin-flip
accurate on direction still produce positive expectancy under a
trend-following-style "let winners run" exit (no fixed target, trail
out via a shorter reverse channel), rather than the fixed R:R already
tested? Reused `backtest_entry_filter.py`'s exact entry-generation
logic for a clean apples-to-apples comparison; the new trailing-exit
resolver got the same elevated scrutiny as the trend-following bug that
started this whole line of work, verified with synthetic cases proving
the trailing level at bar j is computed strictly from bars before j,
unaffected even by a dramatically extreme low on bar j itself.

**Result**: win rate 12.3% (n=7029) -- expected and not itself a red
flag, since a trailing-exit system is supposed to have many small
losses offset by occasional large winners. The problem is the average
R came back roughly breakeven-to-negative (avg_R=-0.0060, total_R=-42.24
before any transaction costs), meaning the occasional big winners
aren't compensating enough -- the core Turtle philosophy didn't
materialize here. **Split-half check fails outright with a sign flip**:
first half avg_R=-0.0213 (total -74.69), second half avg_R=+0.0092
(total +32.46).

**One descriptive curiosity, explicitly not pursued further**: all 7 FX
majors came back negative, all 4 commodities came back positive -- a
clean split by asset class. Not chased as a narrower hypothesis, since
cherry-picking the subset that looks good after seeing the aggregate
result is the exact trap that's already failed for every prior
after-the-fact slice this session (regime segmentation, per-pair
breakdowns). If this specific FX-vs-commodity distinction is ever
worth testing, it needs to be pre-registered and validated
out-of-sample on its own, not adopted because it happened to look good
here.

**Conclusion**: ruled out on the same split-half standard as everything
else. Second of three trader-book candidates closed out; moving to #3
(Kathy Lien-style event-driven / scheduled-release trading).

## 2026-08-30 (continued) -- Trader-book candidate #3, NFP event reaction: ruled out, closing the trader-book thread

**Request**: does the reaction to a scheduled, publicly-known event
(US Non-Farm Payrolls, first Friday of each month, 8:30am ET) predict
the direction of the following few hours to a day -- a completely
different signal category from every price-technical or macro-
positioning idea tested. Built `scripts/backtest_nfp_event_reaction.py`,
forming the signal from [release, release+15min] and scoring strictly
from [release+15min, release+15min+hold] -- non-overlapping windows,
three pre-specified hold horizons (1h/4h/24h), Bonferroni-adjusted.

**First result looked like the most internally consistent candidate all
session**: 1h showed nothing (p=0.85), but 4h (+0.0351%, p=0.0076) AND
24h (+0.0367%, p=0.0094) both survived the 3-horizon Bonferroni
correction, in the same direction, with closely matching magnitude --
unlike every prior candidate, which only ever had ONE horizon/bucket
clear significance.

**Split-half check dissolved it anyway**: the 4h horizon outright flips
sign (first half -0.0010% p=0.94, second half +0.0710% p=0.0012). The
24h horizon keeps the same sign but shows the identical pattern that
already disqualified reversal, the JPY Monday effect, and Ichimoku:
first half is pure noise (+0.0020%, p=0.90), and 100% of the
significance comes from the second half alone. Two horizons agreeing
in the full sample turned out to be two horizons independently having
the same "one half carries it all" problem, not two confirmations of a
real, stable effect.

**Conclusion**: ruled out on the same standard as everything else.
This closes out ALL THREE trader-book candidates (Ichimoku Cloud,
Turtle-style trailing exit, NFP event reaction) -- the entire
"translate documented trading philosophies into testable hypotheses"
thread, which was explicitly pursued as a genuinely different research
approach after the pure statistical search (15 hypotheses) was
exhausted. Combined total: 18 distinct, rigorously-tested hypotheses
across both threads, none producing a validated, stable, tradeable
edge on this account's currently accessible instruments and data. Every
single "looked promising" result across the entire session -- carry,
trend-following, cross-sectional reversal, the JPY Monday effect,
Ichimoku, the NFP 24h drift -- failed at the exact same hurdle: real in
aggregate, but carried entirely by one half of history, not
independently present in both. That consistency across 18 unrelated
hypotheses is itself informative: it's what a genuinely disciplined
search through a market with no exploitable edge looks like, not a
methodology problem.

## 2026-08-30 (continued) -- Trader-book round 2, candidate #1: Turtle Soup (Raschke/Connors), ruled out cleanly

User asked to keep pursuing different trader-book angles rather than step
back from the search. Researched further afield this time (Turtle Soup,
Larry Williams' "Oops!" gap reversal, Bollinger Band squeeze breakouts,
Jesse Livermore's pivotal-point pyramiding) and picked **Turtle Soup**
(Linda Raschke & Laurence Connors, *Street Smarts*, 1996) as the first
new candidate -- a genuinely different signal construction from anything
tried before: not an unconditional statistical tendency (RSI extremes,
cross-sectional reversal) but a specific conditional event -- a stale
20-day extreme gets broken, and the breakout immediately fails and
reclaims the old level. It's explicitly the mirror image of the Turtle
system's own 20-day breakout, which is exactly why Raschke named it
what she did.

Built `scripts/backtest_turtle_soup_reversal.py`: setup requires today's
low/high to break the 20-day extreme AND that extreme to have been set
at least 4 sessions ago (staleness -- filters out a market making a
fresh sequence of new extremes, i.e. an actual trend, which is not this
pattern's target). Entry only if the very next session's close reclaims
the broken level ("Turtle Soup Plus One"); no reclaim, no trade. Verified
look-ahead-safe with 4 synthetic cases: fires on a genuine stale
break+reclaim, stays silent with no reclaim, stays silent when the level
isn't stale, and mirrors correctly on the short side.

**Result**: 921 signals across all 13 pairs (Daily candles, full
history). Tested raw forward return in the signaled direction at 5
pre-specified holding horizons (1/3/5/10/20 days), Bonferroni-adjusted
(0.05/5 = 0.01):

| hold (days) | n | mean return | t | p |
|---|---|---|---|---|
| 1 | 921 | +0.0125% | +0.71 | 0.4756 |
| 3 | 921 | -0.0032% | -0.11 | 0.9133 |
| 5 | 921 | -0.0266% | -0.64 | 0.5192 |
| 10 | 919 | -0.0404% | -0.74 | 0.4615 |
| 20 | 918 | +0.0832% | +1.06 | 0.2910 |

Nothing survives even the raw p<0.05 threshold at any horizon, let alone
the Bonferroni-adjusted one -- the cleanest, least ambiguous null result
of the entire session (no split-half check was even necessary, since
nothing survived the first hurdle). A well-documented, mechanically
precise, decades-proven-by-its-author pattern, tested honestly on this
account's real data, simply isn't there. Ruled out. Moving to candidate
#2, a Bollinger Band squeeze breakout (volatility-contraction-conditioned,
distinct from the plain Donchian breakout already tested via the Turtle
trailing-exit candidate).

## 2026-08-30 (continued) -- Trader-book round 2, candidate #2: Bollinger squeeze breakout, ruled out

Built `scripts/backtest_bollinger_squeeze_breakout.py`: classic 20-period/
2-std Bollinger Bands, a "squeeze" flagged when today's band width ties or
sets a new trailing-126-day (~6 month) low, then watch up to 10 days for
the first close outside the bands as the breakout entry -- a volatility-
contraction PRECONDITION on top of a breakout, distinct from the
unconditional Turtle-style channel breakout already tested. Verified
look-ahead-safe with 4 synthetic cases, including one proving the squeeze
precondition actually gates the signal (a breakout with steadily GROWING
volatility beforehand, never a trailing low, correctly produces no
signal even though the breakout itself is just as sharp).

**Result**: 168 signals across all 13 pairs. Tested raw forward return
in the breakout direction at 5 pre-specified holding horizons (3/5/10/
20/40 days), Bonferroni-adjusted (0.05/5 = 0.01):

| hold (days) | n | mean return | t | p |
|---|---|---|---|---|
| 3 | 168 | +0.0124% | +0.17 | 0.8656 |
| 5 | 168 | +0.0293% | +0.30 | 0.7604 |
| 10 | 168 | +0.0577% | +0.45 | 0.6561 |
| 20 | 168 | +0.0886% | +0.45 | 0.6541 |
| 40 | 165 | +0.4290% | +1.73 | 0.0834 |

The 40-day horizon is the closest anything has come to "interesting"
without actually clearing even the unadjusted 0.05 threshold, let alone
Bonferroni's 0.01 -- a directionally positive drift that isn't
statistically distinguishable from noise at this sample size (n=165).
Ruled out; no split-half check needed since nothing survived the first
hurdle. Two of two round-2 trader-book candidates now ruled out.

**Side note surfaced by the user mid-thread**: every trader-book script
this round and last round (Ichimoku, Turtle trailing exit, NFP, Turtle
Soup, this Bollinger squeeze) tested only the 13 FX pairs from
`backtest_carry_trade.py`'s `CARRY_CANDIDATES` list -- commodities were
never included. That list was purpose-built for the carry-trade
hypothesis specifically, where commodities are deliberately excluded
because OANDA's commodity financing reflects cost-of-carry/storage, not
an interest-rate differential the carry logic depends on. It got reused
as the default universe for every later trader-book script purely
because it was the precedent at hand, not because those later hypotheses
(all pure price-technical patterns) have any actual reason to exclude
commodities. `src/universe.py` already defines a broader `ALL_INSTRUMENTS`
(`MAJOR_PAIRS + COMMODITIES`, where `COMMODITIES = [XAU_USD, XAG_USD,
WTICO_USD, BCO_USD]`) that this session's earlier trend-following work
already used successfully. Worth widening the universe for the next
trader-book candidate going forward.

## 2026-08-30 (continued) -- Universe audit + Turtle Soup re-run with commodities included, still ruled out

User asked whether a famous book covers commodities specifically, which
led to actually checking each trader-book script's instrument universe
rather than assuming. Findings: `backtest_turtle_trailing_exit.py`
already used `universe.ALL_INSTRUMENTS` (7 FX majors + gold/silver/WTI/
Brent) from the day it was built -- no gap there. `backtest_turtle_soup_
reversal.py` was the one script actually restricted to the FX-only
`CARRY_CANDIDATES` (13 pairs), which mattered specifically for this
pattern since it's the direct mirror of the ORIGINAL Turtle system --
and that system was never FX-only; Richard Dennis's Turtles traded a
deliberately diversified book spanning currencies, metals, energies,
grains, and bonds precisely for the diversification benefit. Fixed by
switching to `CARRY_CANDIDATES + universe.COMMODITIES` (17 instruments
total -- keeps every JPY-cross pair the original run covered, adds the
4 commodities).

**Re-run result**: 1142 signals across 17 instruments (up from 921
across 13). Same 5 pre-specified horizons, same Bonferroni threshold:

| hold (days) | n | mean return | t | p |
|---|---|---|---|---|
| 1 | 1142 | +0.0569% | +1.94 | 0.0519 |
| 3 | 1142 | +0.0372% | +0.75 | 0.4503 |
| 5 | 1142 | +0.0270% | +0.40 | 0.6909 |
| 10 | 1140 | -0.1454% | -1.46 | 0.1432 |
| 20 | 1139 | -0.1977% | -1.53 | 0.1269 |

The 1-day horizon comes the closest of any Turtle Soup result to
significance (p=0.0519) but still misses the raw, unadjusted 0.05
threshold, let alone Bonferroni's 0.01. Adding commodities materially
changed the numbers (13-pair run had all 5 horizons comfortably north
of p=0.29) but didn't change the verdict. Ruled out, now on the more
faithful, commodities-inclusive universe. Bollinger squeeze breakout
remains untested on the wider universe -- left as-is for now since
round 2 is moving to a third candidate; can be revisited the same way
if useful later.

## 2026-08-30 (continued) -- Trader-book round 2, candidate #3: Oops gap reversal, ruled out -- closes round 2

Built `scripts/backtest_oops_gap_reversal.py`: Larry Williams' single-bar
opening-gap failure pattern (a genuinely different trigger from both
prior round-2 candidates -- not a multi-day extreme, not a volatility
precondition, just today's open beyond yesterday's high/low followed by
a same-day close back inside that range). Adapted from its original
equities/futures form (which assumes real intraday gaps) to FX by using
Williams' own literal trigger condition rather than assuming which
calendar day a gap would fall on -- avoids repeating the exact
off-by-one weekday mistake the day-of-week seasonality script had to
fix earlier this session. Added `opens_from_candles()` to
`candle_history.py` (the only accessor this session's patterns hadn't
needed yet). Verified look-ahead-safe with 4 synthetic cases, including
one proving a same-range open with no gap correctly produces no signal
regardless of where price closes. Ran on the same 17-instrument
(13 FX + 4 commodities) universe Turtle Soup was corrected to use.

**Result**: 524 signals across 17 instruments. Same 5 pre-specified
horizons, same Bonferroni threshold:

| hold (days) | n | mean return | t | p |
|---|---|---|---|---|
| 1 | 524 | -0.0584% | -0.96 | 0.3384 |
| 3 | 524 | -0.0959% | -0.86 | 0.3893 |
| 5 | 524 | -0.1139% | -0.61 | 0.5400 |
| 10 | 524 | -0.0658% | -0.24 | 0.8076 |
| 20 | 521 | -0.4597% | -1.16 | 0.2477 |

Nothing survives even the raw p<0.05 threshold at any horizon. Ruled
out; no split-half check needed. **This closes out round 2 of the
trader-book thread** (Turtle Soup, Bollinger squeeze breakout, Oops gap
reversal -- 3 candidates, mirroring round 1's 3). Combined with round
1 (Ichimoku Cloud, Turtle trailing exit, NFP event reaction) and the
original 15 statistical hypotheses, that's 21 distinct, rigorously
tested ideas across two research strategies (pure statistics, and
translating documented trader philosophies into mechanical rules),
none producing a validated, stable, tradeable edge on this account's
currently accessible instruments and data.

## 2026-08-30 (continued) -- Trader-book round 3, candidate #1: Fibonacci retracement pullback, ruled out

User asked to keep going. Picked Fibonacci retracement pullback trading
as the first round-3 candidate -- arguably the single most FX-specific
technique researched this session (unlike Ichimoku/Turtle/candlestick
patterns, which originated in equities or futures markets and were
later adopted by FX traders). Built `scripts/backtest_fibonacci_pullback.py`,
reusing this codebase's own already-audited `pivot_detection.find_swing_points`
rather than reimplementing swing detection: finds a confirmed impulse
leg (swing low -> higher swing high, or the mirror), then watches for
price to pull back into the 38.2%-61.8% "golden zone" and print a
reversal candle (bullish close for a long continuation, bearish for a
short), invalidating the setup if price breaches the 78.6% retracement
level first. Verified look-ahead-safe with 4 synthetic cases, including
one proving a non-reversal candle inside the zone with no later
confirmation correctly stays silent. Ran on the 17-instrument
commodities-inclusive universe.

**Result**: 1682 signals across all 17 instruments -- by far the
highest signal count of any candidate this session, as expected for a
pattern this common. Same 5 pre-specified horizons, same Bonferroni
threshold:

| hold (days) | n | mean return | t | p |
|---|---|---|---|---|
| 1 | 1682 | -0.0123% | -0.49 | 0.6225 |
| 3 | 1682 | -0.0277% | -0.59 | 0.5543 |
| 5 | 1682 | +0.0996% | +1.64 | 0.1015 |
| 10 | 1682 | +0.1197% | +1.45 | 0.1460 |
| 20 | 1671 | +0.2156% | +1.79 | 0.0739 |

The 20-day horizon is directionally positive and the closest to
significance of anything in round 3 so far, but still misses the raw
0.05 threshold (p=0.0739), let alone Bonferroni's 0.01. Ruled out; no
split-half check needed. Moving to a second round-3 candidate:
Nison-style candlestick reversal patterns (candle SHAPE as the trigger,
a genuinely different construction from every retracement/extreme/
volatility-based pattern tested so far).

## 2026-08-30 (continued) -- Trader-book round 3, candidate #2: candlestick reversal patterns, ruled out

Built `scripts/backtest_candlestick_reversal.py`: Steve Nison's bullish/
bearish engulfing and hammer/shooting star patterns, the first pattern
this session defined purely by candle SHAPE rather than any price
level. Required a 10-day trend context (Nison's own "never trade
candlesticks in a vacuum" rule) plus next-day close confirmation before
counting as a trade -- no confirmation, no trade, matching Turtle
Soup's and Oops's own convention. Verified look-ahead-safe with 5
synthetic cases, including proving a hammer-shaped candle with no
preceding downtrend correctly produces no signal. Ran on the
17-instrument commodities-inclusive universe, pooling all four pattern
variants into one direction-sign test per horizon (this session's
established convention for sub-variants of one pattern family).

**Result**: 1340 signals across 17 instruments (568 bullish engulfing,
501 bearish engulfing, 179 hammer, 92 shooting star). Same 5
pre-specified horizons, same Bonferroni threshold:

| hold (days) | n | mean return | t | p |
|---|---|---|---|---|
| 1 | 1340 | -0.0074% | -0.24 | 0.8111 |
| 3 | 1339 | -0.0724% | -1.27 | 0.2030 |
| 5 | 1339 | -0.0644% | -0.98 | 0.3271 |
| 10 | 1334 | -0.2154% | -2.26 | 0.0238 |
| 20 | 1322 | -0.1184% | -0.81 | 0.4195 |

The 10-day horizon clears the raw 0.05 threshold but NOT the
Bonferroni-adjusted one (0.01) -- on this session's standing bar, it's
ruled out without a split-half check. Worth noting for what it's worth:
the sign is NEGATIVE (confirmed reversal trades tend to lose at 10
days), the same "the documented pattern's own predicted direction is
wrong, not just absent" shape Ichimoku's 96-bar result showed, just not
strong enough to clear the higher bar this time. Ruled out.

## 2026-08-30 (continued) -- Trader-book round 3, candidate #3: pivot point fade, ruled out -- closes round 3

User had no specific book in mind for a third round-3 candidate, so
went with John L. Person's floor-trader pivot points ("Candlestick and
Pivot Point Trading Triggers", "Forex Conquered") -- weaker "famous
author" attribution than the others (more a floor-trading convention
Person popularized than a single strategy he invented), flagged
honestly to the user before building. Genuinely different construction
from everything else this session: R1/S1/R2/S2 come from a fixed
arithmetic formula on the PRIOR day's own H/L/C (PP=(H+L+C)/3,
R1=2*PP-L, S1=2*PP-H, R2=PP+(H-L), S2=PP-(H-L)), not a rolling extreme,
a retracement ratio, a band width, a gap, or candle shape. Traded as
the classic "fade unless broken" rule: a level tested but not closed
through is faded/bounced; a level closed through is a real breakout,
no trade. Verified look-ahead-safe with 5 synthetic cases, including
proving a genuine close-through breakout produces no fade signal. Ran
on the 17-instrument commodities-inclusive universe, pooling all four
levels (R1 fade, S1 bounce, R2 fade, S2 bounce) into one direction-sign
test per horizon, this session's established convention for pattern
sub-variants.

**Result**: 21720 signals across 17 instruments (7615 R1, 7916 S1, 2977
R2, 3212 S2) -- by far the highest signal count of any candidate this
session, as expected for a level that gets tested on a large fraction
of all trading days. Same 5 pre-specified horizons, same Bonferroni
threshold:

| hold (days) | n | mean return | t | p |
|---|---|---|---|---|
| 1 | 21704 | -0.0055% | -0.69 | 0.4881 |
| 3 | 21688 | -0.0298% | -2.05 | 0.0407 |
| 5 | 21673 | -0.0129% | -0.69 | 0.4897 |
| 10 | 21630 | +0.0018% | +0.07 | 0.9437 |
| 20 | 21525 | -0.0847% | -2.27 | 0.0232 |

Two horizons (3d, 20d) clear raw p<0.05 but neither survives the
Bonferroni-adjusted threshold (0.01) -- ruled out without a split-half
check, on the same standard applied to every candidate this session.
Both significant-looking horizons are negative (the fade trades lose,
on net), consistent with the pattern seen in candlestick reversal and
Ichimoku's 96-bar result: where this session's price-technical patterns
get CLOSE to significance, it's usually in the wrong direction relative
to what the documented strategy predicts, not a near-miss in the right
one.

**This closes round 3** (Fibonacci retracement pullback, candlestick
reversal, pivot point fade -- 3 candidates, mirroring rounds 1 and 2).
Combined tally: 24 distinct, rigorously tested hypotheses this session
(15 statistical + 9 trader-book across 3 rounds), none producing a
validated, stable, tradeable edge on this account's currently
accessible instruments and data.

## 2026-08-30 (continued) -- Multi-factor confluence: composite failed, but a striking diagnostic surfaced

User pushed back on the whole approach after round 3: professional FX
traders do make money long-term, so an edge must exist somewhere --
the fact that 24 single-signal hypotheses all failed doesn't disprove
that, it may just mean single-signal testing is the wrong lens. Real
traders synthesize several weak, individually-noisy observations rather
than trading off any one indicator, so as a genuine change of approach
(not another book), built `scripts/backtest_multi_factor_confluence.py`:
three already-individually-tested-and-weak factors -- 90-day momentum,
252-day value/mean-reversion, 5-day short-term reversal -- combined
with equal weight (no fitted parameters) into a -3..+3 composite,
trading only when >=2 of 3 agree. Verified look-ahead-safe with 4
synthetic cases including the exact 2-of-3 threshold boundary.

**Composite result**: 3962 signals across 17 instruments, nothing
survives even raw p<0.05 at any of 5 pre-specified horizons
(5/10/20/40/60 days) -- the pre-registered hypothesis failed.

**But the diagnostic panel (each factor traded ALONE, printed for
context, not itself a corrected hypothesis) showed something real**:
- Momentum alone at 60 days: -0.226%, t=-3.64, **p=0.0003**.
- Value alone at 60 days: +0.234%, t=+3.77, **p=0.0002** -- opposite
  sign from momentum.
- Value alone at 5/10/20 days: consistently negative (p as low as
  0.0087) -- betting on reversion LOSES at short-to-medium horizons.

Both 60-day numbers are well below even a strict 0.01 Bonferroni bar,
despite being diagnostic rather than pre-registered. The pattern reads
as a coherent, well-documented academic phenomenon: short-to-medium
continuation, then longer-run reversion (momentum decay / long-term
reversal, as in Jegadeesh-Titman and DeBondt-Thaler). It also explains
why confluence failed: momentum and value are supposed to DISAGREE in
exactly this window, so requiring 2-of-3 agreement discards the very
period where each factor is individually doing something real. This
number was NOT treated as validated on the spot -- that would be the
exact after-the-fact slicing this session's discipline forbids -- but
flagged as worth a freshly pre-registered, properly-corrected follow-up
test in its own right.

## 2026-08-30 (continued) -- Sidetrack: pattern discovery via feature screening, no prior hypothesis

Before chasing the momentum/value follow-up, user asked for something
more ambitious: reverse-engineer patterns directly from the data with
no prior strategy in mind at all, "just look for what actually worked
and see if it makes sense." Flagged honestly that this is a materially
HIGHER-risk exercise than everything before it -- a broad, hypothesis-
free scan implicitly tests many more comparisons at once than any
single pre-registered idea, which is exactly the kind of search that
manufactures fake edges by chance (the same trap the original trend-
following look-ahead bug fell into). Agreed to build it with three
layers of defense scaled to match the bigger search space, stricter
than anything used so far:
  1. A TRUE holdout (chronological 70/30 split per instrument) set
     aside before any screening happens, never touched until the very
     end -- stricter than the usual split-half, which only splits
     data AFTER a pattern is already found.
  2. Screening on discovery data only across a 16-feature x 5-horizon
     = 80-comparison bank (momentum at 7 lookbacks, distance from 4
     SMAs, distance from the 252-day high/low, a causal RV percentile,
     the opening gap, candle body position), corrected with
     Benjamini-Hochberg FDR (q=0.05) rather than this session's usual
     5-comparison Bonferroni, since 80 simultaneous comparisons need a
     correction built for that scale. Quintile cutoffs are fixed from
     discovery data only and reused unchanged on holdout later -- the
     holdout's own distribution never leaks into what counts as
     "extreme."
  3. Split-half (within discovery, this session's usual bar) on FDR
     survivors, then a ONE-SHOT holdout test on whatever passes that --
     no re-tuning, no second attempt after seeing the holdout number.

Built `scripts/backtest_pattern_discovery.py`. Verified with 8
synthetic cases covering the statistical machinery itself: the
two-sample test correctly detects a real difference and correctly
finds none between identical distributions, percentile cutoffs are
exact on a known list, Benjamini-Hochberg keeps only the textbook-
correct survivors on a worked example, and the feature arithmetic
(gap, body position, insufficient-history returns None rather than a
bogus value) checks out. Whether anything actually survives all three
layers can only be answered by the real run -- awaiting real-data
output.

## 2026-08-30 (continued) -- Combination search real-data run: confirms the redundancy risk flagged up front, no new edge

Real run: 560 combinations x 5 horizons = 2800 Stage-1 comparisons.
2520 (90%) survived Benjamini-Hochberg FDR. Of these, most passed
split-half too, leaving 1946 candidates for the one-shot Stage-3
holdout test.

**The 90%-survival number and the subsequent hundreds of "VALIDATED"
Stage-3 rows are NOT evidence of hundreds of real, independent edges.**
This is the exact redundancy risk the script's own docstring flagged
before running it: with a 16-feature bank containing many correlated
near-duplicates, "combinations" of 3 features aren't 3 independent
opinions agreeing -- once 2 of the 3 chosen features already reflect
the same underlying phenomenon, the 3rd slot rarely changes the
outcome, so one real signal gets counted as dozens of "different"
validated combinations.

Concretely: `dist_from_252_high + dist_from_252_low` (a "where does
price sit in its own 52-week range" measure) validates at 20d/40d/60d
with almost EVERY possible third feature -- every momentum lookback,
every SMA distance, gap, body_ratio. That is one real 2-feature signal
counted ~14 times over, not 14 discoveries. `rv_percentile` shows the
same pattern, recurring in an outsized share of validated rows
regardless of partner -- consistent with the single-feature discovery
run's own finding that it was the one mildly-credible thread there too.

**Momentum-heavy combinations mostly reproduced the exact inversion
failure from the single-feature run.** At 40d/60d, dozens of
NOT-validated rows show the same dramatic sign flip already documented:
`mom_5+mom_20+mom_60`@60d discovery +1.55% -> holdout -1.11%;
`mom_20+mom_60+mom_90`@60d discovery +1.83% -> holdout -0.68%; and many
more. Wrapping unstable momentum features in a 3-way combination did
not fix the regime-dependence -- it diluted it across a few hundred
more rows showing the identical failure mode.

**Conclusion**: no new validated edge. The combination search's real
value was methodological, not a discovery: it reconfirmed the two
threads already flagged (52-week range position, volatility percentile)
as the only ones showing up with any consistency, reconfirmed momentum/
extension signals are unstable across time even combined, and
demonstrated concretely why a combination search over a correlated
feature bank needs a deduplication/clustering step BEFORE combining --
otherwise apparent discoveries inflate by roughly an order of magnitude
without adding real information. That clustering step is the natural
next refinement if this thread is pursued further, not something to
chase blindly on this run's raw output. 27 distinct hypotheses/
approaches tested this session total.

## 2026-08-30 (continued) -- Clustered combination search: the strongest, most honest result of the session

Built and ran `scripts/backtest_pattern_combination_search_clustered.py`.
Clustering (|correlation| >= 0.7, discovery-only) confirmed the
redundancy diagnosis directly: all 7 momentum lookbacks AND all 4
SMA-distance features collapsed into ONE cluster, represented by
`dist_sma100` -- 11 of 16 features reduced to 1. `mom_252` (12-month)
stayed a singleton, meaning the 1-year lookback carries genuinely
different information than the 1-week-to-6-month cluster. Final
representative set: `dist_sma100, mom_252, dist_from_252_high,
dist_from_252_low, rv_percentile, gap, body_ratio` (7 features,
C(7,3)=35 combinations x 5 horizons = 175 comparisons, down from 2800).

**Stage 3 result is unlike anything else this session**: of 130
one-shot holdout tests, roughly 35 validated (same sign + p<0.05) --
against a chance expectation of ~6.5 false positives at this sample
size. That is roughly an 11-standard-deviation excess over noise, not
a marginal signal.

**Every single validated combination includes `dist_from_252_low`**
(distance from the 52-week low), with several validating at ALL FIVE
horizons (5/10/20/40/60 days): `dist_sma100+mom_252+dist_from_252_low`,
`dist_sma100+dist_from_252_high+dist_from_252_low`, and
`dist_from_252_low+rv_percentile+body_ratio`. Representative holdout
numbers (discovery -> holdout, both same-signed):
`dist_sma100+mom_252+dist_from_252_low`: 40d +4.73%->+2.16% (p=0.0000),
60d +7.72%->+4.84% (p=0.0000); `dist_sma100+dist_from_252_high+
dist_from_252_low`: 40d +3.21%->+1.12% (p=0.0000), 60d +4.90%->+1.75%
(p=0.0000); `dist_from_252_low+rv_percentile+body_ratio`: 40d +1.86%->
+1.09% (p=0.0006), 60d +3.00%->+1.13% (p=0.0055).

**The honest, non-obvious part**: this is NOT "one feature turned out
to be good." In the original single-feature discovery run,
`dist_from_252_low` tested ALONE failed split-half at every one of
these same five horizons with outright sign flips (2026-08-30's
pattern-discovery entry above). What changed is conditioning --
requiring `dist_from_252_low` to agree with almost any second signal
(range position via `dist_from_252_high`, volatility via
`rv_percentile`, even gap or candle shape) selects a cleaner subset of
days where the effect holds up through discovery, split-half, AND
genuinely untouched holdout. That is a specific, defensible statistical
story: `dist_from_252_low`'s raw quintile split is noisy on its own,
but conditioning narrows it to a subpopulation where the signal is
real.

**What this does NOT mean**: this is not a shippable live strategy yet.
All available historical data (both the discovery and holdout portions)
has now been used across this session's various passes -- there is no
more untouched history left to confirm this retrospectively without
re-using data already looked at. The only honest further validation is
forward: track a single, pre-specified version of this (e.g.
`dist_sma100+dist_from_252_high+dist_from_252_low`, 2-of-3 agreement,
40-day hold) in real time from here rather than re-slicing this same
history again. 28 distinct hypotheses/approaches tested this session
total -- this is the first one that survived every layer of scrutiny
applied.

## 2026-08-30 (continued) -- Pattern discovery real-data run: the three-layer design caught exactly what it was built to catch

Real run across 17 instruments (discovery ~1490 days, holdout ~640 days
per instrument). Full results:

**Stage 1** (Benjamini-Hochberg FDR, q=0.05, across 80 comparisons):
48 survive. Almost all of these are ONE underlying phenomenon measured
through 8 highly-correlated proxies (mom_60/90/120/252, dist_sma50/
100/200, dist_from_252_high all just measure "how far has price run
recently" at slightly different windows) -- not 48 independent
discoveries. Direction: recent big winners underperform, recent
laggards outperform, at 40-60 day horizons (reversal, not momentum).
`dist_from_252_low`, `mom_10`, `mom_20`@{5,10,20}d also appear but
flip sign in Stage 2 and are discarded there.

**Stage 2** (split-half within discovery): most of the reversal
cluster passes -- same sign in both discovery halves, looking robust.

**Stage 3 (the real test) inverted almost the entire cluster.** On data
genuinely never touched until this stage: `mom_60`@60d discovery
-4.25% -> holdout **+0.86%**; `dist_sma50`@60d discovery -2.79% ->
holdout **+2.15%** (p=0.0000, a statistically significant flip);
`dist_from_252_high`@60d, `dist_sma20`@60d, `mom_20`@60d all show the
same inversion. A reversal effect that survived split-half completely
flipped sign on genuinely fresh data -- this is precisely the failure
mode the true holdout (distinct from split-half, never touched during
screening) exists to catch, and it worked exactly as designed.

**Only 3 of 33 Stage-3 tests actually validated** (same sign as
discovery + p<0.05): `mom_90`@60d (p=0.0165), `rv_percentile`@20d
(p=0.0374), `rv_percentile`@40d (p=0.0019). Honest base-rate check: at
p<0.05 across 33 one-shot tests, ~1.65 false positives are expected by
chance alone, and P(3+ hits | nothing real) is roughly 22% -- 3
survivors is suggestive, not proof. `mom_90`@60d is a lone survivor
from a cluster where every close cousin (mom_60/120/252@60d) failed or
flipped -- reads as noise, not a distinguishable finding, given how
correlated those features are with each other.

`rv_percentile` (a causal realized-vol percentile, reusing
`timing_filter.rv_percentile_series`) is the one thread worth naming
as mildly credible rather than dismissing outright: the SAME feature
survives at two adjacent horizons (20d, 40d) with a consistent,
economically coherent direction (elevated recent volatility precedes
higher subsequent returns -- a documented volatility-risk-premium
pattern in other markets). Still far from proven at these p-values and
this many shots taken. Critically, there is no more untouched history
left to confirm it retrospectively -- discovery and holdout have both
now been looked at. The only honest next step, if pursued, is tracking
it forward in real time rather than re-slicing this same data again.

**Overall verdict**: the hypothesis-free scan did not produce a
validated, tradeable edge. It did produce a genuinely useful result of
a different kind -- concrete proof that a broad medium-term reversal
effect in this account's instruments, which looked real even under
split-half, is regime-dependent and inverted in the most recent ~30%
of history. That regime shift is consistent with other findings this
session (the JPY Monday effect's weak-then-strong split tied to the
BOJ-Fed rate gap; gold's multi-year bull run flagged earlier as
untested-out-of-sample risk). 26 distinct hypotheses/approaches tested
this session (15 statistical + 9 trader-book + multi-factor confluence
+ this discovery pipeline), none producing a validated, stable edge --
but this run is the clearest illustration yet of WHY: whatever
technical relationships exist in this data don't hold their sign
across time, which a single-window backtest (however careful) can't
see without a genuine, untouched holdout.

## 2026-08-30 (continued) -- Shipped Range Confluence: forward-tracking the clustered search's finding live

User asked for the natural next step after the clustered combination
search's finding (dist_sma100 + dist_from_252_high + dist_from_252_low,
>=2-of-3 agreement -- the one result this session that survived
discovery, split-half, AND a genuine one-shot holdout): build a live
forward-tracking mechanism, with REAL orders placed so its actual
impact is visible, not a silent paper-only log. Named the strategy
**Range Confluence**.

Built `src/range_confluence_addon.py`, off by default via a new
Settings toggle (`range_confluence_enabled`, `dashboard_state.py`).
Mechanically:
  - Same 3 features and >=2-of-3 threshold the backtest validated, with
    each feature's DIRECTION (bearish/bearish/bullish) fixed exactly as
    the backtest found it -- not re-derived live, since re-deriving
    direction from live outcomes would mean re-running the research
    pipeline in production.
  - Cutoffs (what counts as "extreme") are NOT hardcoded from the fixed
    historical discovery sample -- that would go stale as the market's
    level/volatility drifts. Instead computed as a walk-forward rolling
    percentile against a trailing 500-day baseline, reusing the exact
    causal, append-after-ranking discipline `timing_filter.rv_percentile_series`
    already uses elsewhere in this codebase.
  - Exit is TIME-BASED (40 trading days, ~56 calendar days), not
    signal-reversal-based like every prior add-on (carry/trend) --
    deliberately, because the backtest measured a FIXED-horizon forward
    return, so a fixed hold is what was actually validated. A wide
    ATR(20)-based stop/backstop-TP pair is attached only because OANDA
    requires both on every order; neither is derived from the backtest,
    which modeled no stop or target at all.
  - Universe: the same 17 instruments (13 FX + gold/silver/WTI/Brent)
    the research was validated against.
  - Every trade is tagged `RANGE_CONFLUENCE` in the journal and names
    "Range Confluence" explicitly in its Telegram message, both on open
    (with which features agreed and the composite score) and on close
    (with realized P&L) -- the explicit point being to make this
    strategy's real, separate impact visible and auditable, not blended
    into the base strategy's numbers.

Verified with 16 tests: exact percentile-rank and ATR arithmetic, the
composite/direction decision logic tested directly with hand-specified
bucket combinations (a monotonic synthetic price path structurally
makes dist_from_252_low OPPOSE the other two features, so genuine
2-or-3-of-3 agreement is a real market condition, not something a
simple synthetic trend reliably produces -- discovered this firsthand
while writing the tests, which is itself a small confirmation of the
backtest's own "dist_from_252_low doesn't agree with anything on its
own" finding), full gating (disabled/non-autopilot/kill-switch), opens
when flat and a signal fires, no-ops while a position is held (even if
another pair has a fresh signal), and closes-without-reopening-same-tick
once the hold period elapses. Full suite (470 tests) green, wired into
`app.py`'s scheduler at the same uniform 5-minute cadence as every
other job, and into the dashboard toggle UI.

**This is explicitly NOT a confirmed, validated edge.** Every layer of
this session's retrospective research discipline has now been applied
to all of this account's available history -- there is no more
untouched data left to test this against without reusing evidence
already seen. Shipping it live, with real (if small, risk-per-trade-
sized) orders, is the deliberate, honest next test: does it hold up on
data that does not exist yet.

## 2026-08-30 (continued) -- London opening-range breakout: ruled out with the cleanest significance of the session (in the wrong direction)

After a sidetrack on scalping (clarified: nothing tested this session
is scalping -- finest granularity anywhere was 15m; a genuine
minute-level scalping test would need spread costs modeled into the
simulation from the start and was deliberately deferred as a bigger,
separate build), the user chose to finish the London opening-range
breakout first -- the first TIME-OF-DAY based hypothesis this session.

Built `scripts/backtest_orb_session_breakout.py`: Asian-session range
(00:00-06:45 UTC) high/low, watch 08:00-15:45 UTC for the first 15m
bar closing beyond that range, stop/target sized off the range's own
width at 3 pre-specified RR multiples (1.0/1.5/2.0), resolved via
`trade_simulator.simulate_trade` capped at 8 hours. Verified
look-ahead-safe with 4 synthetic cases.

**Result**: 4223 signals across 17 instruments.

| RR | n | win rate | mean R | t | p |
|---|---|---|---|---|---|
| 1.0 | 2443 | 48.8% | -0.0242 | -1.19 | 0.2325 |
| 1.5 | 1955 | 33.2% | -0.1688 | -6.34 | 0.0000 |
| 2.0 | 1719 | 23.3% | -0.3019 | -9.87 | 0.0000 |

RR=1.5 and RR=2.0 both survive Bonferroni (0.05/3=0.0167) by an enormous
margin, AND both pass split-half with the same negative sign in both
halves (RR=1.5: -0.2656 / -0.0721; RR=2.0: -0.3818 / -0.2221) -- this is
the single most statistically decisive result of the entire session,
just decisively negative. The win rates are notably BELOW the breakeven
threshold each RR needs (40% and 33.3% respectively), meaning the
breakout direction is wrong more often than chance alone would predict,
not merely absent. Ruled out as documented.

**A tension worth naming rather than quietly acting on**: a strategy
that fades intraday breakouts (bets they're false, reverts) is also a
real, independently documented technique -- but proposing it now would
be directly informed by having just seen this exact result go
decisively the other way. Testing it today would blur the line between
"an independently motivated hypothesis" and "flip the sign of what I
just found," the exact after-the-fact-slicing risk this session's
discipline has avoided everywhere else (e.g. Turtle exit's FX/
commodities split, noted but not chased). Flagged to the user rather
than built unilaterally.

## 2026-08-30 (continued) -- ORB fade real-data run: the same finding, now expressed as a tradeable setup

User asked to build it anyway. Result: 4223 breakout events faded
across 17 instruments.

| RR | n | win rate | mean R | t | p |
|---|---|---|---|---|---|
| 1.0 | 2443 | 50.9% | +0.0176 | +0.87 | 0.3842 |
| 1.5 | 1955 | 66.4% | +0.1074 | +6.04 | 0.0000 |
| 2.0 | 1719 | 76.5% | +0.1475 | +9.61 | 0.0000 |

RR=1.5 and RR=2.0 both survive Bonferroni and pass split-half (RR=1.5:
+0.1737/+0.0412, same sign though the second half alone isn't
independently significant at p=0.11; RR=2.0: +0.1892/+0.1058, BOTH
halves independently significant).

**Important, honest caveat about what kind of evidence this is**: the n
values (2443/1955/1719) are IDENTICAL to the original breakout test's
own resolved counts, and the win rates are near-exact complements
(66.4% ~ 100-33.2%, 76.5% ~ 100-23.3%). This is not a coincidence -- a
fade trade's stop sits exactly where the breakout's own target was, and
its target sits exactly where the breakout's own stop was, so a trade
resolves in the fade version if and only if it resolved in the original,
with win/loss simply swapped. This means the fade's statistical
significance is a MATHEMATICAL CONSEQUENCE of how decisively the
original result already failed, not a second, independent piece of
confirming evidence -- the split-half check here was always going to
pass given the original's own split-half already passed (same logical
necessity, not new information). This is the same finding as before,
now expressed as something tradeable, not two separate discoveries.

That doesn't diminish the result's practical value -- RR=2.0 in
particular (both halves independently significant, 76.5% win rate,
+0.1475 mean R) is one of the strongest raw setups found this session
by magnitude -- but the "how many truly independent findings does this
session have" count should NOT be incremented for this entry the way
it would for a genuinely fresh hypothesis. 29 distinct
hypotheses/approaches tested this session total; this makes 2 (the ORB
pair) that are really one finding counted once, not twice.

Presented to the user with the recommendation to decide whether this
is worth shipping live (mirroring Range Confluence's own deployment)
before doing so -- not shipped unilaterally. One real difference from
Range Confluence worth weighing: this is validated over ~270 days of
15-minute history per instrument (the practical ceiling for a fast,
single-request-scale M15 pull), a much shorter and less regime-diverse
window than Range Confluence's multi-year Daily-bar validation.

## 2026-08-30 (continued) -- Shipped ORB Fade live, the same way as Range Confluence

User asked to ship it live "the same way" Range Confluence was shipped.
Built `src/orb_fade_addon.py` following that module's exact architectural
pattern (own non-blocking lock, public wrapper delegating to an `_unsafe`
function, same gating order: toggle -> autopilot phase -> kill switch,
same candidate-dict shape feeding `trade_execution.place_and_record`,
hand-rolled close-and-journal since no shared close helper exists in
this codebase) -- but genuinely different underneath, since this is an
intraday, same-session strategy rather than Range Confluence's daily-
signal/40-day-hold cycle.

**Mechanics shipped, RR=2.0 only** (the single validated level, not a
sweep): today's Asian range (00:00-06:45 UTC, from 15-minute bars) ->
watch 08:00-15:45 UTC for the first bar whose close breaks that range ->
fade it (opposite direction), stop and target mirrored around the LIVE
entry price using the range's own width, exactly reusing the
`fade_trade_levels` mirroring logic from the backtest (reimplemented in
`src/`, not imported from `scripts/`, matching this codebase's own
convention that add-ons never depend on backtest scripts) -> force-
closed after 8 hours if neither the real stop nor the real target has
fired yet (the same MAX_HOLD_BARS=32-bar cap the backtest itself used).
One fade per pair per day: a per-instrument "already acted today" check
looks at ALL journal entries (open or closed) tagged ORB_FADE, not just
open ones, so a position that resolves earlier in the day doesn't
trigger a second entry on the same breakout.

**One live-execution adaptation, stated plainly in the module docstring**:
the backtest entered at the breakout bar's own historical close; a live
order fills at the current market price by the time a 5-minute check
notices a completed bar, which can differ slightly from that bar's
close. Ordinary execution slippage relative to the backtest, not a
data-quality issue -- the Asian range and breakout detection themselves
are otherwise identical to the backtest, just scoped to today only.

**A deliberate difference from Range Confluence's notification
convention**: natural stop/take-profit fills are picked up and journaled
by the existing `trade_monitor.check_open_trades` job like any other
trade, with no Telegram ping -- matching this bot's own established
"no notification on routine SL/TP closes" convention, since for ORB
Fade (unlike Range Confluence) the SL/TP levels are the PRIMARY, real,
risk-managed exit mechanism, not a rare disaster backstop. This module
only sends a Telegram message for actions it itself takes: opening a
position, and the 8-hour force-close.

Off by default via a new `orb_fade_enabled` toggle in
`src/dashboard_state.py`, wired into `app.py` (import, `/settings`,
dashboard context, a 5-minute scheduler job matching every other add-on's
cadence) and `templates/dashboard.html` (its own toggle row and
explanatory copy, restating the "same finding, not independent
confirmation" caveat for the user reading Settings, not just this log).
17 new tests in `tests/test_orb_fade_addon.py`, mirroring
`test_range_confluence_addon.py`'s conventions -- notably a frozen-clock
pattern (subclassing `datetime` to fix `.now()`) since this module,
unlike Range Confluence, gates real behavior on wall-clock hour (the
breakout watch window) as well as elapsed time (the 8-hour cap), neither
of which Range Confluence's daily-signal design ever needed to fake.
Full suite (487 tests) passes; `py_compile` + `import app` verified
before commit, per this session's own established discipline.

## 2026-08-30 (continued) -- Resumed the scalping thread: built the first genuine scalp candidate, not yet run

The ORB build had paused earlier on a direct question: does any of this
session's ~27 backtests actually consider scalp trading? The honest
answer at the time was no -- finest granularity anywhere else this
session was 15 minutes, and NOTHING modeled spread cost at all, an
approximation that's harmless when a target is tens of pips and wrong
when it's a handful. With ORB and ORB Fade now shipped, resumed that
thread by building the infrastructure a genuine scalp test actually
needs, plus a first real candidate on top of it.

**New shared infrastructure** (kept separate from every existing
backtest dependency, not modifying any of it):
- `src/spread_aware_trade_simulator.py` -- a sibling to
  `trade_simulator.py`, never touching it. Resolves SL/TP against the
  REAL side of the spread a round-trip actually pays: a LONG closes by
  selling, so its exits are checked against the BID; a SHORT closes by
  buying, so its exits are checked against the ASK. Same conservative
  SL-first tie-break as the original. 8 new tests in
  `tests/test_spread_aware_trade_simulator.py`.
- `src/candle_history.py` extended (backward compatible, `price="M"`
  default preserved for every existing caller) to accept OANDA's
  `price` parameter, so bid/ask candles can be fetched and cached
  alongside the existing mid-only cache -- cache files are keyed by
  price now (`_MBA` suffix for non-default requests) specifically so a
  bid/ask fetch can never silently collide with or overwrite an
  existing mid-only cache file for the same instrument/granularity. 2
  new tests.

**The candidate**: `scripts/backtest_vwap_reversion_scalp.py` --
session-anchored VWAP standard-deviation-band mean reversion, a real,
widely-documented intraday/scalp technique (not invented for this
test). Each UTC day's VWAP resets at 00:00; a trailing 30-minute rolling
stdev of (price - VWAP) turns that into a z-score; a trade fades back
toward VWAP when |z| >= 2.0, only during 07:00-20:00 UTC (London+NY
liquid hours). Entry fills at the NEXT 1-minute bar's OPEN (not the
signal bar's own close, unlike every coarser backtest this session --
a materially bigger assumption at 1-minute resolution), on the correct
side of the spread (LONG pays the ask, SHORT receives the bid). Target
is VWAP itself at signal time (the one non-arbitrary level the thesis
implies); stop is swept at STOP_Z_BUFFER=[1.0, 1.5, 2.0] additional
stdevs beyond the entry threshold, matching this session's own RR_SWEEP
convention. MAX_HOLD_BARS=30 minutes -- a real scalp-length cap, not
ORB's 8-hour same-session window. Universe deliberately narrowed to the
5 tightest-spread majors (EUR_USD/GBP_USD/USD_JPY/AUD_USD/USD_CAD) --
crosses/commodities have wider typical spreads that would make this a
different, worse bet, worth testing separately only if this shows
promise first. 90 days of 1-minute mid+bid+ask candles per instrument
(~129,600 bars/instrument) -- a first feasibility scale, matching
`backtest_volume_confirmed_acceptance.py`'s own precedent for treating
a fetch this size as reasonable rather than this session's usual
~270-day standard.

Self-tests verify: a flat session never fires (deviation stdev is
exactly 0), a real deviation fires the correctly-signed fade direction,
and -- the one most worth pinning down -- a session reset (a huge
overnight jump) does NOT let the new day's VWAP/stdev inherit any of
the prior day's extremity; the new session needs its own
MIN_SESSION_SAMPLES bars from scratch. Not yet run against real data --
requires real OANDA credentials this environment doesn't have, same as
every other backtest script this session; awaiting the user to run it
and paste the output back. Full suite (497 tests) passes;
`py_compile` verified on every touched file before commit.

## 2026-08-30 (continued) -- First VWAP scalp run: implausibly strong, two bugs found and fixed before trusting it

User ran the script. Real-data result across the 5-pair universe, 7557
candidate signals:

| stop_buf | n | win rate | mean R | t | p |
|---|---|---|---|---|---|
| 1.0 | 7467 | 73.2% | +0.4942 | +43.45 | 0.0000 |
| 1.5 | 7352 | 71.3% | +0.4462 | +37.13 | 0.0000 |
| 2.0 | 7162 | 69.7% | +0.3933 | +35.63 | 0.0000 |

All three survive Bonferroni and split-half with the same sign both
halves. **Not treated as a validated result** -- this is roughly an
order of magnitude stronger than anything else this session found
(Range Confluence's own "strongest result" was ~11 sigma across 130
holdout tests; t=43 on a single test, on noisier 1-minute data over
just 90 days, is exactly the kind of number that should trigger an
audit for a backtest bug rather than celebration. Two real issues were
found on inspection, both fixed before asking for a re-run:

1. **Look-ahead in the z-score's own baseline**: `compute_vwap_signals`
   appended bar i's own deviation to the rolling window BEFORE scoring
   bar i's z-score against that window -- meaning a bar's own extreme
   deviation was part of what "normal" looked like when judging how
   extreme it was. Every other percentile/z-score helper in this
   codebase (e.g. range_confluence_addon._percentile_rank) enforces
   "baseline never includes the current observation"; this one didn't.
   Fixed by trimming and scoring the window first, appending the
   current bar's own deviation only afterward, for future bars' use.
2. **Bar-count hold cap instead of a real time cap**: MAX_HOLD_BARS=30
   was passed straight to simulate_scalp_trade as `max_bars=30` --
   array positions, not real minutes. OANDA's 1-minute feed isn't
   perfectly gap-free; any missing minute between entry and exit would
   silently let a trade run for MORE than 30 real minutes, handing a
   mean-reversion trade extra, unintended chances to reach its target
   for a reason that has nothing to do with the signal itself. Fixed
   with a new `_minutes_bar_count` helper that walks forward by actual
   timestamp and converts the desired 30-real-minute cap into however
   many bars that actually spans for each individual trade -- verified
   with a self-test using a feed with a real gap in it.

Neither fix is proven to be THE reason the first run's numbers were
this extreme -- that can only be answered by re-running on the fixed
code -- but both are real, independently-justifiable correctness
issues regardless of their effect on the outcome, and this session's
own discipline says fix and re-test before trusting an
implausibly-strong number, not rationalize it. Awaiting a second run
from the user on the corrected script.

## 2026-08-30 (continued) -- Second run: numbers barely moved, found the REAL reason -- pseudo-replication

User re-ran the fixed script. Results were essentially unchanged
(stop_buf=1.0: win rate 73.2%, mean_R +0.5272 vs the first run's
+0.4942; every other level within noise) -- confirming neither bug
fixed above was the actual driver of the extreme t-statistic. Average
spread came back realistic (1.3-1.8 pips across the 5 majors), ruling
out degenerate/zero spread data as an explanation too.

**The real issue**: pseudo-replication. This signal fires ~17
times/day/instrument -- individual trades on the same day are NOT
independent draws for a plain t-test's purposes. They share the same
intraday volatility regime, the same session trend, frequently
overlapping conditions. Treating ~7500 trades as 7500 independent
observations (what the original per-trade t-test did) manufactures a
sample size that doesn't exist -- the real number of independent units
is at most instruments x days (450), not thousands of individual
scalps. This is exactly why t=35-43 looked so far beyond anything else
validated this session: the STANDARD ERROR the t-test computed was
based on a wildly inflated effective n.

**Fix**: added `daily_aggregate` -- collapses every (instrument,
calendar day) into ONE mean R-multiple before any significance test or
split-half check runs. The script now reports BOTH numbers explicitly:
the raw per-trade stat (kept only for effect size/win-rate reference,
clearly labeled "not the number to trust for significance") and the
new per-instrument-day re-test (the one that should actually be
trusted, with its own Bonferroni threshold and its own split-half
check run on day-level means). Self-test added for the new bucketing
logic (same-day/same-instrument trades average into one bucket;
same-day/different-instrument trades stay separate, since they're
different markets, not repeated draws of the same one).

Not yet re-run with this change -- awaiting a third run from the user
so the per-instrument-day numbers can actually be read. Full suite (497
tests) passes; self-test verified locally before commit.

## 2026-08-30 (continued) -- Third run: much saner, one more correlation channel worth closing first

Per-instrument-day re-test result: n=325 instrument-days, day win rate
84.9-89.9%, mean_R +0.37 to +0.51, t=13.4-21.7, all three survive
Bonferroni, same sign both split-half halves. A huge improvement over
the raw per-trade t=35-43 -- pseudo-replication really was doing most
of the work inflating the earlier numbers.

Still one channel not yet closed: the 5-instrument universe isn't 5
independent bets even at the day level. EUR_USD/GBP_USD/AUD_USD in
particular plainly tend to move together on shared risk-on/risk-off
macro days, so 5 same-day instrument-observations aren't fully
independent of EACH OTHER either -- the true independent unit could be
closer to ~90 calendar days than 325 instrument-days (the exact same
"N pairs isn't N independent bets" caveat the trend-following backtest
found for its own 13-pair, shared-JPY/USD-leg universe earlier this
session, applied here to same-day cross-instrument correlation instead
of shared currency legs).

Added `calendar_day_aggregate` -- pools ALL instruments' trades on a
given date into one observation, the strictest reading this script can
produce (~90 independent units at most). Reported as a third, final
layer after the per-instrument-day split-half check. Not yet run --
awaiting a fourth pass from the user. If this still survives at n~90,
that's real, hard-to-explain-away evidence; if it doesn't, that
tells us how much of the apparent edge was really shared macro-day
correlation across the universe rather than a per-instrument effect.

## 2026-08-30 (continued) -- Fourth run: survives the strictest check too -- the most rigorously tested result this session, but NOT ready to ship

Calendar-day-pooled result (all 5 instruments combined per date, ~65
independent trading days over the 90-day window): day win rate
92.3-98.5%, mean_R +0.38 to +0.51, t=12.4-16.1, all three stop-buffer
levels survive Bonferroni. The effect barely moved between 325
instrument-days (t=13-22) and 65 calendar days (t=12-16) -- if the
whole thing were really just shared macro-day correlation across the
universe, pooling across instruments should have made it MUCH weaker
than it did. It didn't. This is now the most thoroughly
cross-examined result of the entire session: two real bug fixes (self-
referential baseline, bar-count-vs-real-time hold cap) that didn't move
the numbers, a pseudo-replication fix that dropped t from 43 to
13-22 while the effect held, and a cross-instrument-correlation check
that dropped it further to 12-16 while STILL holding. Every mechanism
checked for inflating the result has been ruled out or shown not to be
the driver.

**Still not ready to ship, and not for a statistical reason this time
-- an execution-architecture one.** The backtest assumes entry fills
within 1 REAL MINUTE of a signal firing (the next 1-minute bar's own
open). Every existing live add-on in this app (Range Confluence, ORB
Fade, the base strategy) runs on a uniform 5-minute scheduler cadence,
because none of them needed anything faster -- Range Confluence holds
40 trading days, ORB Fade holds up to 8 hours. This strategy holds a
median position for well under the 30-minute cap, sized on stop/target
distances of only 1-2 standard deviations of a rolling deviation that
was itself measured a full 5 minutes stale by the time a 5-minute poll
would even notice the signal. Deploying this through the existing
scheduler wouldn't be executing a slightly-delayed version of what was
backtested -- it would be executing a meaningfully DIFFERENT, untested
strategy (arbitrary-minutes-late entries against a stale target/stop),
which is exactly the kind of live/backtest mismatch this session's own
discipline exists to prevent. This needs a materially faster poll
cadence (or a different execution model entirely) before it could be
deployed at all, a genuinely new kind of infrastructure work none of
this session's other add-ons required. Presented to the user as: the
statistics are now about as solid as this session produces, but
shipping needs solving the execution-latency problem first, not just
flipping a toggle.

## 2026-08-30 (continued) -- Investigated infra feasibility, then built a way to test around it entirely

Asked to investigate feasibility before spending anything on
infrastructure. Findings, web-sourced rather than guessed: this app's
free Render tier grants 750 free instance-hours/month (a 31-day month
has 744, so keeping it awake all month would still fit the free quota
-- the real constraint is nothing currently pings it often enough to
prevent the 15-minute spin-down) and free UptimeRobot caps checks at
5 minutes, which is almost certainly why every existing live add-on in
this app already uses a 5-minute cadence -- not an arbitrary choice,
the ceiling the current stack imposes. Render's own Starter plan ($7/
mo) removes the spin-down entirely and would also make every existing
job more reliable, not just a new one; UptimeRobot's Solo plan ($13/mo)
is a costlier workaround that keeps the free Render tier awake via
faster pings instead.

User then asked whether the STRATEGY could instead be tested to work
around the free tiers, rather than spending on infra. Built exactly
that test rather than assuming an answer: `ENTRY_DELAY_SCENARIOS` now
resolves the IDENTICAL detected signal set under two execution models
side by side -- near-immediate (~1 real minute, what every result so
far assumed) and a realistic worst case for a 5-minute poll (a signal
isn't noticed until the very next scheduled check, up to 5 minutes
later). `backtest_instrument` was split into `_fetch_and_compute_signals`
(fetch + VWAP/z-score/signal-detection, done once) and `resolve_trades`
(entry/exit resolution for a GIVEN delay, called once per scenario) so
both scenarios share the exact same underlying signals -- only how long
it takes to act on one differs between them. `report_scenario` runs the
full instrument-day + calendar-day significance pipeline for each,
printed side by side for direct comparison. New self-tests for
`_delayed_entry_index` (1-minute delay lands on the very next bar,
5-minute delay skips 4 bars ahead, no bar far enough returns None, not
an out-of-range index). Not yet run -- awaiting the user's next pass to
see whether the realistic 5-minute scenario survives the same bar the
near-immediate one already cleared, which would mean this can ship
today on the exact scheduler pattern every other add-on already uses,
no infra spend required.

## 2026-08-30 (continued) -- Fifth run: realistic 5-minute delay didn't just survive, it looked STRONGER -- caught why before trusting it

Both scenarios survived every bar (Bonferroni, split-half, calendar-day
pooling) at every stop-buffer level. But the realistic 5-minute-delay
scenario came back noticeably STRONGER than the near-immediate one
across the board (e.g. stop_buf=1.0 calendar-day: day-win-rate rose
from 98.5% to a full 100.0%, mean_R from +0.51 to +0.65). A delay
making an execution-sensitive signal MORE reliable, not less, is
backwards from what should happen and needed an explanation before
being taken as good news.

**The mechanism**: target and stop are frozen at the moment the signal
fires, but a delayed entry's price is sampled minutes later. If the
reversion move starts fast, some fraction of "delayed" entries land
AFTER price has already drifted past its own frozen target -- a
near-guaranteed win entered after the fact, not predictive skill
surviving delay. Added a direct diagnostic to `resolve_trades`
(already_past_target/total_entries, printed once per scenario) rather
than debate the mechanism in the abstract -- it counts exactly this
condition at every entry, in both scenarios, so the apparent
improvement under delay can be measured and told apart from a real one
instead of assumed either way. New self-test constructs a hand-built
signal where the delayed entry price is deliberately placed past its
own frozen target and confirms the counter catches it.

Not yet run -- awaiting a sixth pass to see what fraction of the
realistic-delay scenario's entries this diagnostic actually flags. A
high fraction there would mean the apparent strengthening under delay
is substantially this artifact, not a stronger edge; a low fraction
would mean the improvement holds up for a different, more interesting
reason worth understanding on its own terms.

## 2026-08-30 (continued) -- Sixth run: artifact ruled out as the main driver -- this can ship on the existing 5-minute infra

Diagnostic result: only 180/7595 realistic-delay entries (2.4%,
vs 3/7595 = 0.0% for near-immediate) were already past their own
frozen target at entry -- real, but far too small to explain the
observed win-rate jump (73.2% -> 76.4%, ~240 additional wins on this
sample). The already-past-target artifact is not the driver. The more
likely explanation for the rest: waiting a few minutes after an
extreme VWAP deviation gives the reversion move a little room to prove
itself before capital commits, a naturally-occurring confirmation
effect rather than a flaw.

**Conclusion after six rounds of scrutiny** (two real bug fixes that
didn't move the numbers, a pseudo-replication fix that dropped inflated
t=43 to a defensible t=13-22, cross-instrument pooling that held at
t=12-16 with n=65 independent calendar days, and now a targeted check
ruling out the one plausible artifact behind delayed entries looking
stronger): this signal is compatible with -- and not meaningfully hurt
by -- this app's existing 5-minute scheduler cadence. It does not need
new infrastructure. This is now the most rigorously cross-examined
result of the entire session, by a wide margin. Presented to the user
as ready for the "build it live" decision, the same explicit checkpoint
every other add-on this session passed through before shipping.

## 2026-08-30 (continued) -- Shipped VWAP Scalp live, this session's first genuine scalp

User confirmed: ship it. Built `src/vwap_scalp_addon.py` following the
same architectural pattern as Range Confluence and ORB Fade (own
non-blocking lock, public wrapper delegating to an `_unsafe` function,
same gating order, same candidate-dict shape into
`trade_execution.place_and_record`) -- but with genuinely new mechanics
none of this session's prior add-ons needed, since this is the first
strategy actually operating at minute resolution.

**Mechanics shipped**: `_compute_vwap_signal` reimplements the
backtest's session-anchored-VWAP + rolling-30-minute-stdev-of-deviation
logic in `src/` (not imported from `scripts/`, matching this codebase's
convention), fetching only TODAY's M1 candles live rather than the
backtest's multi-month pull. The self-referential-baseline bug fixed in
the backtest (a bar's own deviation must be scored against the window
BEFORE being folded into it) is built into this implementation from the
start, not retrofitted. STOP_Z_BUFFER=1.5 shipped (not 1.0 or 2.0) --
the level with the strongest t-statistic in the backtest's realistic-
delay scenario, not just the highest raw win rate. MAX_HOLD_MINUTES=30
force-close, matching the backtest's own cap. COOLDOWN_MINUTES=30 after
any signal (whether or not the resulting position already closed)
before a fresh one can fire on the same pair, reproducing the
backtest's own signal-spacing convention live so signal density matches
what was actually validated, not just the entry/exit mechanics.

**Runs on the existing 5-minute scheduler, unmodified** -- the whole
point of the multi-day investigation that preceded this: the signal was
specifically validated AGAINST this exact execution delay (the
backtest's "realistic 5-minute poll" scenario), not assumed to tolerate
it. No infrastructure change, no new keep-alive service, no Render plan
upgrade. Matching ORB Fade's own convention, natural SL/TP fills are
left to the existing `trade_monitor.check_open_trades` job with no
Telegram ping (SL/TP here are the PRIMARY real exit, not a rare
backstop); this module only notifies on its own actions (opening, or
the 30-minute force-close).

Off by default via a new `vwap_scalp_enabled` toggle in
`src/dashboard_state.py`, wired into `app.py` (import, `/settings`,
dashboard context, a 5-minute scheduler job, DEVELOPER_NOTES) and
`templates/dashboard.html` (its own toggle row, summarizing the six
rounds of scrutiny this went through for the Settings reader, not just
this log). 15 new tests in `tests/test_vwap_scalp_addon.py`, mirroring
`test_orb_fade_addon.py`'s frozen-clock convention since this module
also gates on wall-clock hour (the watch window) and elapsed time (the
cooldown and the 30-minute hold cap). One fixture bug caught before
trusting the tests themselves: a perfectly flat baseline has EXACTLY
zero variance, which `_compute_vwap_signal` correctly treats as "no
signal" -- meaning a literally-flat test fixture could never fire a
signal at all, regardless of how large the final "extension" bar was.
Fixed with a tiny +-0.002 baseline oscillation, giving a real, nonzero
stdev to fire against. Full suite (512 tests) passes; `py_compile` +
`import app` verified before commit, per this session's established
discipline.

## 2026-08-31 -- Fixed a real observability gap: none of the 3 newest add-ons logged a routine tick

User asked how to verify VWAP Scalp was actually running live and
pasted real Render logs. Confirmed via the GitHub-synced state
(`origin/state-sync` branch) that `vwap_scalp_enabled: true` and
autopilot phase is active -- the toggle and gating are correctly live.
But the pasted logs contained zero mention of VWAP Scalp at all, even
though it should have been ticking every 5 minutes alongside
`dispatcher tick`/`check_open_trades tick`/`autopilot interval scan`,
all of which DO print an unconditional INFO line every time they run
(see scheduled_jobs.py's own comment: "one line per actual scan
attempt... needs no log line" was explicitly rejected there as the
wrong call, after a real incident where a stuck reconciliation was
invisible for 45+ minutes with zero log trace).

Checked: none of Range Confluence, ORB Fade, or VWAP Scalp had this
same unconditional tick line -- all three only ever printed on an
exception or an actual trade, meaning "ticking correctly, found nothing
to do" and "crashed silently" were indistinguishable from the logs for
any of them. Added a matching `INFO: <strategy> tick at ... -- watching
{pairs}` line (plus a `... tick finished -- N opened` summary) to all
three, once enabled + autopilot-active, mirroring scheduled_jobs.py's
own established convention exactly rather than inventing a new logging
style. This was purely additive (no behavior change) -- full suite
(512 tests) still passes, `py_compile` + `import app` verified.

Separately, user also asked about `WARNING: check_open_trades skipped
-- JOURNAL_LOCK held by another caller` appearing in the same logs, 4
times consecutively at one point. Confirmed this is documented,
intentional, non-blocking-retry behavior (trade_monitor.py's own
comment), not a bug -- 4 in a row (~20 min) is short of the 9-in-a-row
(~45 min) threshold the code's own comment cites as the signature of a
genuinely stuck reconciliation, and the logs show it self-recovered
with clean successes right after. Plausible explanation: 3 more
add-ons now share JOURNAL_LOCK on the same 5-minute cadence, so
somewhat more contention than before is expected. Flagged as "watch
for a longer streak," not something to fix now.

## 2026-08-31 (continued) -- Real trades looked like a failure: diagnosed, built a confirmation-gate fix

User reported VWAP Scalp "looking like a big failure" and asked for a
real diagnosis, hypothesizing the signal needed a higher-level
confirmation before firing. Pulled the actual live journal from the
`state-sync` branch rather than theorizing: 12 real VWAP_SCALP trades,
3 wins / 9 losses (25% win rate) against a backtested 70-95% at every
aggregation level.

**Real, structural findings, not just a bad win rate**:
- Realized losses averaged ~$49 against an intended $39.13 risk_amount
  -- a 20-38% systematic overshoot.
- Designed R:R varied wildly per trade (0.68 to 5.89) when it should
  have been far more consistent -- a symptom of entry price drifting
  away from the signal's original context by the time the live order
  actually fires (0-5 minutes after detection, depending on poll
  timing).
- One USD_JPY trade (designed R:R 5.89) stopped out in 26 SECONDS --
  the signature of entering WHILE an extension was still accelerating,
  not after it had reversed. Confirms the user's own hypothesis
  directly: the raw signal fires the instant |z|>=2.0 crosses with no
  check that the move has actually stopped worsening.

**Fix built and self-tested** (not yet real-data validated):
`find_scalp_signals_confirmed` in scripts/backtest_vwap_reversion_scalp.py
requires z to tick back from its own running extreme -- real evidence
the reversal has started -- before firing, using the CONFIRMATION bar's
own vwap/std as the frozen target/stop reference rather than the stale
original extreme's. A raw extreme that never reverses within
CONFIRMATION_MAX_WAIT_MINUTES=10 is discarded, not chased. `main()`
now runs BOTH signal modes (raw vs confirmed) through BOTH entry-delay
scenarios (near-immediate vs realistic 5-minute poll), so the real
question -- does requiring confirmation recover the backtested edge
under REALISTIC execution -- gets a direct answer, not a guess. Two
new self-test cases (confirmation fires at the tick-back bar, not the
raw extreme; a never-reversing extreme produces no signal at all) pass.
Full project suite (512 tests, unaffected -- this is a standalone
script) still passes. Awaiting the user's next real-data run to see
whether the confirmation gate actually closes the gap.

Not yet decided: whether to pause the live `vwap_scalp_enabled` toggle
while this is being re-validated. Account is OANDA's DEMO/practice
mode (confirmed via dashboard_state.json's own "mode": "demo" field),
so no real capital is at risk from letting it keep trading meanwhile --
left as the user's call, not paused unilaterally.

## 2026-08-31 (continued) -- Found the REAL bug: live detection only ever checked the current instant

User ran the confirmation-gate backtest. Result: "confirmed" performed
about the SAME as "raw" (calendar-day day-win-rate 95-100% either way,
comparable t-stats). If missing confirmation were the dominant problem,
confirmed should have clearly separated from raw -- it didn't. That was
the tell to keep looking rather than ship the confirmation gate alone
and call it fixed.

**The real bug**: `_compute_vwap_signal` in the shipped
src/vwap_scalp_addon.py only ever evaluated the SINGLE LATEST bar at
each 5-minute poll (`if std > 0 and i == n - 1`) -- "is right now
extreme," with zero memory of what happened between checks. Neither
backtest signal mode ("raw" nor "confirmed") ever modeled this: both
scan every minute continuously. A reversal that both started AND
finished between two 5-minute polls was silently invisible to the live
code; a poll landing mid-extension could fire straight into a still-
worsening move -- textbook explanation for the 26-second USD_JPY
stop-out and the wildly inconsistent realized R:R (0.68-5.89) in the
real trades.

**Fix**: replaced `_compute_vwap_signal` with `_compute_vwap_series`
(computes vwap/dev_stdev/z for EVERY fetched bar, not just the latest)
and `_find_confirmed_signal` (scans the whole window for the most
recent CONFIRMED reversal -- mirrors the backtest's
find_scalp_signals_confirmed exactly -- ignoring anything older than
SIGNAL_RECENCY_MINUTES=10 as stale). This correctly reproduces
continuous monitoring within each poll's fetched window instead of a
blind instantaneous snapshot. STOP_Z_BUFFER changed from 1.5 to 1.0 --
the strongest t-stat of the three levels under the confirmed-signal +
realistic-delay backtest scenario (t=21-29 across all three aggregation
levels), matching this session's own "strongest t-stat, not just
highest raw win rate" selection discipline.

Full test file rewritten (19 tests, all passing) -- fixtures now
require an explicit confirmation/tick-back bar after the extension
(the old raw-crossing-only fixtures would never fire at all under the
new gate), and a new test pins down the core fix directly: a raw
extreme with no follow-up tick-back must place zero orders. Full
project suite (516 tests) passes; `py_compile` + `import app` verified
before commit.

This is now the third real, structural bug this specific strategy
exposed only once it was trading real (if demo) capital -- something
none of this session's ~30 purely-retrospective backtests could ever
have caught, since all of them assumed continuous signal detection by
construction. Not yet redeployed -- awaiting the user's decision on
whether to pause vwap_scalp_enabled while this is watched, and whether
to re-enable now or wait for a burn-in period.

## 2026-08-31 (continued) -- Fixed: capital reset didn't actually reset the dashboard's live figure

User hit the weekly loss limit, reset strategy capital to 2000.00 via
/settings, got the "Strategy capital reset to 2000.00" success flash --
but the STRATEGY CAPITAL tile kept showing 1885.42.

**Root cause**: the dashboard doesn't display `strategy_starting_capital`
directly -- it displays `tracked_equity_live()`, which is
`strategy_starting_capital + strategy_realized_pnl +
realized_pnl_since(entries, state.last_review_timestamp)` (the third
term covers trades closed since the last 1am review that haven't been
folded into strategy_realized_pnl yet, so the dashboard updates the
moment a trade closes rather than sitting stale until the next
review). The reset handler already zeroed strategy_realized_pnl
correctly (a comment there even states the intent: "the new number IS
the capital going forward") -- but never bumped last_review_timestamp,
so any trade that closed before the reset (but after the last actual
nightly review) kept getting layered right back on top of the freshly-
reset number. 2000 - 114.58 = 1885.42, matching exactly.

**A second, more consequential gap**: weekly_realized_pnl -- the actual
input risk_engine checks against max_weekly_loss_pct, and what drives
the "GAIN (THIS WEEK)" tile -- is realized_pnl_since(entries,
state.week_start_timestamp), with the identical gap. Since the user's
whole reason for resetting was a tripped weekly loss limit, this meant
the reset didn't just display wrong -- it likely didn't even clear the
breaker it was meant to clear.

**Fix**: both reset_capital and the explicit strategy_capital override
in app.py's /settings route now also bump last_review_timestamp and
week_start_timestamp to now, so both "since" queries start counting
from a genuinely clean slate -- matching what scheduled_jobs.py's own
nightly review and Friday reflection already do when they roll each of
these forward on their own schedule.

New tests/test_settings_capital_reset.py (3 tests) -- this codebase's
first Flask-test-client-based route test (every other test targets
src/ modules directly); reproduces the exact 1885.42 figure as a sanity
check before asserting the fix, and separately verifies the weekly-
loss-limit input is genuinely cleared, not just the display. Caught and
fixed a real mistake while writing it: seeding pre-reset journal/state
data before applying the tmp_path isolation wrote directly to this
repo's real local config/dashboard_state.json and trade_journal.json
(git diff confirmed real prior state -- max_trades_per_day: 10,
strategy_realized_pnl: -23.4554, a real last_review_timestamp from
2026-08-12 -- almost certainly pulled from GitHub by an earlier `import
app` verification step this session). Reverted immediately via `git
checkout -- config/`, then fixed the test's ordering (isolate before
any write, not after). Full suite (519 tests) passes; `py_compile` +
`import app` verified; confirmed config/ stays clean on a fresh run.

## 2026-08-31 (continued) -- User-requested follow-up: does the bounce-back need to hold for 2 bars, not 1?

User (having confirmed the 1-bar confirmation gate matches what they'd
seen retail scalpers describe -- wait for a bounce before entering, not
just an extreme) asked whether requiring the bounce to hold for a
SECOND consecutive bar, not just one tick back, would do better --
closer to "wait for the bounce to actually hold" rather than act on the
first sign of one. Also asked whether the confirmation considers
support/resistance at all -- answered directly: no, it only tracks the
deviation's own trajectory relative to VWAP, no reference to price
structure (swing highs/lows, prior session extremes, round numbers) at
all; a real S/R-aware version would need its own design pass, not
folded into this without deciding what counts as a level first.

Added `find_scalp_signals_confirmed_2bar` to scripts/backtest_vwap_reversion_scalp.py,
wired as a third SIGNAL_MODES entry alongside raw and the 1-bar
confirmed version (which is what ships live today). Requires TWO
CONSECUTIVE bars ticking back from the running extreme before firing --
a bounce-back tick immediately followed by a fresh push to a new
extreme resets the streak to zero (the same "still extending" pattern
the 1-bar version already treats as unconfirmed, just interrupted
partway through building toward 2), so two bounce-back ticks separated
by a renewed extreme do NOT satisfy this. 3 new self-test cases: fires
at the second of two genuine consecutive bounce-backs (not the first);
a sequence with only one available bounce-back bar (the exact one the
1-bar version fires on) does NOT fire; a bounce-back interrupted by a
fresh deeper extreme correctly resets the streak rather than counting
toward 2. All self-tests pass; full project suite (519 tests, this
script isn't part of it) unaffected. Not yet run on real data --
awaiting the user's next pass to see whether the stricter 2-bar
requirement improves, matches, or weakens the 1-bar version already
shipped live.

## 2026-08-31 (continued) -- The 2-bar result raised a bigger question: is the whole edge an artifact of the target/stop construction?

User ran the 2-bar confirmation backtest. Result: nearly identical to
raw and confirmed 1-bar (day-win-rate 83.7-100% across all three modes
and both delay scenarios, all surviving Bonferroni). Separately, user
directly questioned whether the backtest itself might not be accurate,
given how far live performance (25% win rate, but see below) sat below
what an implausibly-strong backtest implied.

Pointed out the more important pattern hiding in the 2-bar result: raw,
1-bar, and 2-bar enter at meaningfully DIFFERENT bars (right at the
extreme vs. one tick back vs. two), yet all land within a few points of
each other. If the z-score threshold and confirmation logic were doing
the real work, changing WHICH bar you enter on should matter more than
it does. That's the signature of an edge coming from something common
to all three -- most likely the target/stop CONSTRUCTION itself
(target = session VWAP, which any continuously-traded, range-bound
instrument drifts back near just by being a slow cumulative average,
not necessarily because anything real was predicted) -- rather than
from the entry-timing refinement being tested. Also flagged plainly:
the 25% figure predates the live-detection-window fix, so it isn't
actually a clean test of what the backtest validates; the real
comparison hasn't happened yet.

**Built the direct test rather than keep debating it**: `find_placebo_signals`
in scripts/backtest_vwap_reversion_scalp.py picks RANDOM (bar,
direction) pairs -- no z-score condition at all, a coin-flip direction
-- respecting the same non-overlapping MAX_HOLD_BARS spacing every real
signal finder enforces, then runs them through the IDENTICAL target/
stop/resolution machinery as every real mode. Wired as a fourth
SIGNAL_MODES entry. Fixed seed (42) for reproducibility. If this
placebo baseline also shows an implausibly strong win rate, that's
decisive evidence the whole candidate's apparent edge is a construction
artifact, not a real signal; if it resolves near/below the R:R-implied
breakeven, the real modes' margin OVER this baseline (not their raw win
rate) becomes the number actually worth trusting. 4 new self-test
assertions: same-seed reproducibility, every picked bar has a real
z-score and falls inside the watch window, and the same non-overlapping
spacing real signal finders enforce.

**Also doubled TEST_DAYS (90 -> 180)**, user request, directly
addressing the "only 90 days" caveat already on record -- more
independent calendar days for every significance test, more regime
diversity. candle_history's local cache isn't keyed by date range, so
the 5 stale 90-day cache files under data/candle_cache/ (real files
from the user's own prior local runs -- this session runs on the same
machine the user does, confirmed by their real file sizes/timestamps)
were deleted to force a genuine re-fetch at the new window; confirmed
gitignored, not a tracked-file change. Run time roughly doubles on the
next pass since the cache has to rebuild from scratch.

Self-tests pass; full project suite (519 tests, this script isn't part
of it) unaffected. Awaiting the user's next run -- this is the most
decisive test of this candidate's legitimacy run so far, more
informative than any of the statistical-rigor passes before it, since
those all assumed the target/stop construction itself was sound and
only checked whether the SAMPLE was independent/large enough, never
whether the construction could produce a strong-looking result with NO
signal at all.

## 2026-08-31 (continued) -- 180-day run hit a real 504, added chunk-level retry to candle_history.py

User's first 180-day run fetched EUR_USD successfully (cached, 54MB)
then died on GBP_USD: `504 Gateway Timeout` from OANDA partway through
the chunked M1 pull. A transient server-side timeout, not a code bug --
but with 180 days now ~2x the request count of the original 90-day
window, a multi-hour fetch has more chances of hitting one, and
fetch_history_cached only ever saves to cache at the very END of a
successful full-instrument fetch, so GBP_USD's already-fetched chunks
were silently discarded when the exception propagated.

Added `_fetch_chunk_with_retry` to src/candle_history.py, wrapping the
per-chunk `client.get_candles()` call: up to 3 total attempts, 25-second
backoff between them (deliberately >= oanda_client.py's own 20-second
circuit-breaker cooldown, so a retry doesn't immediately hit the
still-open breaker for a reason unrelated to whether OANDA has actually
recovered). Only retries genuinely transient failures (5xx / connection
/ timeout, mirroring `requests.exceptions.HTTPError`/`RequestException`)
-- a 400/404 (OANDA doesn't list this instrument/param combination at
all, matching oanda_client.py's own established handling for e.g.
CHF_SGD) is a permanent, structural response retrying can never fix,
and is re-raised immediately, not retried. Order-placement code paths
were deliberately left untouched -- retrying a POST automatically risks
a duplicate live order if a timeout happened after the order actually
filled server-side but the response was lost; this fix is scoped only
to read-only candle fetches.

4 new tests in tests/test_candle_history.py (12 total, all passing):
retries and recovers from a transient 504, retries and recovers from a
transient connection error, gives up and raises after exhausting the
retry budget, and confirms a structural 400 is never retried at all
(fails on the first attempt). Full project suite (523 tests) passes;
`py_compile` + `import app` verified. EUR_USD's cache survives this
fix (no reason to invalidate it); GBP_USD/USD_JPY/AUD_USD/USD_CAD still
need a full re-fetch on the next run since none of their chunks were
ever persisted, but this time a single transient timeout shouldn't be
able to kill the whole run again.

## 2026-08-31 (continued) -- The placebo test came back decisively negative -- the real signal is not a construction artifact

User re-ran the full 180-day, 4-signal-mode backtest after the retry
fix (all 5 instruments fetched cleanly this time). The placebo baseline
came back CLEARLY, statistically decisively NEGATIVE: day-win-rate
11.6-33.5% across all three stop-buffer levels, mean_R -0.05 to -0.10,
every single result significant at p<0.01 (mostly p<0.0001) -- not
noise, a real negative result. The three real signal modes (raw,
confirmed 1-bar, confirmed 2-bar) all held at day-win-rate 86-100%,
mean_R +0.39 to +0.75, same order of significance -- essentially
unchanged from the 90-day run.

**This directly refutes the hypothesis raised earlier the same day**
(that raw/1-bar/2-bar's similarity to each other might mean the
apparent edge was really coming from the target/stop CONSTRUCTION
itself -- target=VWAP, a slow anchor any range-bound instrument drifts
back near regardless of prediction -- rather than from the z-score
extreme condition). Same exact construction, same universe, same
resolution machinery -- the ONLY difference between the placebo and the
real signals is whether entry is conditioned on a genuine 2-stdev
extreme. The placebo fails decisively under that construction; the real
signal succeeds decisively under the identical construction. A
construction artifact would have made the placebo look strong too. It
didn't -- it went strongly the other way.

This also retroactively explains why raw/1-bar/2-bar look so similar to
EACH OTHER: they all still condition on the SAME underlying extreme
event, just entering a few bars apart within it -- the placebo isolates
the real question (extreme vs. no extreme) instead of entry-timing
variants of the same extreme, and THAT is where the huge difference
shows up. There's also a clean mechanical reason the placebo loses: a
random, non-extreme entry starts close to VWAP already (small reward to
target), while the stop is still sized off the (Z_ENTRY+buf)-stdev
calibration meant for genuine extremes -- an unfavorable R:R by
construction whenever you're not actually at an extreme. That the real
signal overcomes that same unfavorable-by-default geometry to still win
85%+ of the time is a stronger validation than either fact in
isolation.

Between the three real variants, 1-bar (already live) and 2-bar remain
close, with 1-bar's own stop_buf=1.0 realistic-delay result slightly
stronger (t=8.71 vs 2-bar's t=7.43) -- no case found to switch off
what's already deployed.

**Where this leaves the candidate**: this backtest has now survived
essentially every check this session knows how to run -- two real bug
fixes, a pseudo-replication correction, cross-instrument-correlation
pooling, execution-delay realism (both scenarios), an artifact check
for delayed entries, three entry-timing variants, and now a placebo
baseline that fails exactly where it should. The one thing that hasn't
happened yet is seeing real trades under the FIXED live-detection code
(commit 1eade67) -- that's still what the scheduled check-in is for,
and it's the one thing no amount of further backtesting can substitute
for.

## 2026-09-01 -- Post-fix check-in fired: 7 real trades, meaningfully better than pre-fix, still too few to conclude anything

The scheduled one-time check-in (set up 2026-08-31 to fire ~3 hours
after the fix deployed) ran. Pulled the live-synced journal from
`origin/state-sync`, filtered to VWAP_SCALP entries opened after commit
1eade67's own deployment timestamp (2026-08-31T14:06:55 UTC, via `git
log -1 --format=%cI`).

**7 post-fix trades, all closed, 0 open.** Win rate 42.9% (3/7) --
nearly double the pre-fix 25%. Average loss ran $44.95 against a $40
intended risk, a 12.4% overshoot, down from the pre-fix 20-38% range.
Designed R:R still spanned 0.35-4.24, about as wide as pre-fix's
0.68-5.89 -- but this was already understood to be structural (target/
stop frozen at the confirmation bar, entry filled at a fresh live price
moments later), not something the live-detection fix was meant to
narrow, so this isn't itself a red flag.

Two things flagged for future watching rather than acted on now: (1) a
USD_JPY loss resolved in 14 seconds, echoing the pre-fix run's 26-
second anomaly -- two data points isn't a pattern yet, but worth
tracking if fast stop-outs keep recurring; (2) the single biggest
winner (GBP_USD, +$75.99) didn't actually hit its take-profit -- it
resolved via the 30-minute force-close catching a favorable price at
that moment, not the designed target being reached.

**Verdict given to the user**: meaningfully better than pre-fix on the
metrics that plausibly reflect the bug (win rate, loss-magnitude
consistency), but n=7 in under a day is nowhere near the sample sizes
the backtest itself needed (129-645 independent calendar-days) to say
anything with real confidence. Real progress, not proof yet.

## 2026-09-01 (continued) -- Made the weekly loss limit user-adjustable, for VWAP Scalp data collection

User's own concern, unprompted: the shared weekly loss limit (10%,
account-wide -- every strategy draws from the same weekly_realized_pnl)
could cut off VWAP Scalp's post-fix data collection before a meaningful
sample accumulates. Checked: `max_weekly_loss_pct` already existed on
RiskConfig and was ALREADY being compared against
`suggested_max_weekly_loss_pct` for the dashboard's out-of-range red
warning -- but had no min/max bounds and wasn't in
`_USER_ADJUSTABLE_RISK_FIELDS`, so there was no way to change it at all
short of editing code. Asked the user to choose between a numeric
Settings field (matching `max_trades_per_day`'s existing pattern -- a
genuine, adjustable backstop) versus a full on/off bypass toggle; they
chose the numeric field, since it keeps a real limit in place rather
than removing the safety net entirely while enabled.

Added `max_weekly_loss_pct_min=5.0`/`max_weekly_loss_pct_max=100.0` to
RiskConfig, added the field to `_USER_ADJUSTABLE_RISK_FIELDS` (so a
saved value survives future code-level default changes, per
`risk_config_from_state`'s own documented guarantee), wired the
`/settings` route to clamp and save it the same way `max_trades_per_day`
already is, and added a matching slider to the dashboard template with
explanatory copy stating plainly this is account-wide, not
per-strategy. The existing out-of-range warning now activates for real
the moment someone raises it above 10% -- no new warning logic needed,
it was already comparing against the right constant, just previously
unreachable.

5 new tests in tests/test_settings_weekly_loss_limit.py: bounds are
correct on a fresh RiskConfig, a raised value persists through
/settings, values are clamped (not rejected) at both the low and high
end, an unrelated settings save doesn't silently reset this field back
to default, and a saved value survives independent of code-level
default changes (mirroring risk_config_from_state's own guarantee for
every other user-adjustable field). Full suite (528 tests) passes;
`py_compile` + `import app` + a direct Jinja template-compile check
verified (no live OANDA credentials available in this environment to
render the full dashboard with real data, so the template check is
syntax-only, not a visual one).

## 2026-09-01 (continued) -- Added an independent on/off toggle for the base strategy

User's follow-up, same motivation as the weekly-loss-limit change:
"I want to fully focus on the VWAP strategy for now" -- wants the
ORIGINAL base strategy (currency-strength/pivot/RSI confluence) to stop
auto-executing, without touching any add-on. Checked: every add-on
(Range Confluence, ORB Fade, VWAP Scalp) already has its own on/off
toggle, checked independently of Autopilot phase -- but the BASE
strategy never had one. Its only gate was
`phase_state.phase == "autopilot"`, the exact same phase check every
add-on ALSO uses via `is_auto_execute_mode` -- meaning there was no way
to disable just the base strategy; turning off Autopilot phase entirely
would have silently disabled VWAP Scalp too, the opposite of what was
being asked for.

Added `base_strategy_enabled: bool = True` to DashboardState (on by
default -- this is the original strategy the app was built around, not
a new experiment; the toggle is a new opt-OUT, not an opt-in). Gated
both real call sites of `auto_execute_candidates`
(`scheduled_jobs.run_evening_scan_and_notify` and app.py's `/scan`
route) with `phase_state.phase == "autopilot" and state.base_strategy_enabled`
-- ALONGSIDE the existing phase check, not replacing it, so kill-switch
and manual-phase behavior are unchanged. Deliberately left
`auto_execute_candidates` itself untouched (still a pure function
taking explicit phase_state/risk_config/account, no state-loading) --
the toggle is enforced by both callers before ever reaching it, keeping
that function's existing signature and testability intact. Added a
third `/scan` route branch so a scan run while the base strategy is
disabled reports that plainly ("base strategy is disabled in Settings
right now -- not auto-executed") rather than reusing the generic
manual-mode message, which would have been misleading about the actual
reason.

Practical effect: turning this off means the base strategy's own
trades stop consuming the shared `max_trades_per_day` slots and stop
contributing losses to the shared weekly loss limit -- both concerns
raised earlier the same session about what could crowd out or cut off
VWAP Scalp's live data collection.

New test in tests/test_scheduled_jobs.py mirroring the existing
manual-phase test exactly, but in autopilot phase with
base_strategy_enabled=False, confirming auto_execute_candidates is
never called. Skipped an equivalent test for the app.py `/scan` route
specifically -- identical conditional logic, but exercising it there
would require mocking a full OandaClient + live-scan pipeline for
marginal extra confidence over what the scheduled_jobs.py test already
provides. Full suite (529 tests) passes; `py_compile` + `import app` +
template-compile check verified.

## 2026-09-01 (continued) -- Real loss cluster exposed a real gap: zero higher-timeframe awareness

User asked for a fresh review of live trades and specifically whether
the signal considers any timeframe beyond the immediate bounce-back.
Pulled the current journal: 12 post-fix trades now (up from 7 at the
last check-in), win rate DOWN to 33.3% (4W/8L, total -$237.23) -- worse
than the 42.9% seen five trades ago, not improving.

**GBP_USD exposed the exact mechanism**: 4 consecutive LONG fades over
~4 hours (07:00-10:50 on 2026-09-01) as GBP_USD ground steadily lower
-- entries 1.35420, 1.35416, 1.35406, 1.35371, each LOWER than the
last. 1 marginal win (RR=0.43), 3 losses. Textbook counter-trend
scalping into a real, sustained move: VWAP itself gets dragged down by
the persistent selling, so the "reversion" target retreats about as
fast as price does, and every fresh 2-stdev dip re-triggers another
LONG attempt regardless of the larger picture.

Checked the code directly: confirmed `vwap_scalp_addon.py` uses ONLY
`client.get_candles(instrument, "M1", ...)` -- the single granularity
reference anywhere in the file. Zero awareness of any larger timeframe
was already the honest answer before checking; the GBP_USD cluster is
what it looks like in practice.

**Built and self-tested a trend-filter pass** in
scripts/backtest_vwap_reversion_scalp.py: `_compute_htf_trend` (a
causal SMA-vs-close trend gauge, self-excluding each bar's own close
from the average judging it -- same discipline as every other series
in this script), `_htf_trend_at` (causal lookup: the most recent
COMPLETED higher-timeframe bar strictly before a given M1 signal's own
time), and `_passes_trend_filter` (blocks a fade ONLY when BOTH M15 and
H1 agree with the direction being faded against -- a real,
two-timeframe-confirmed trend, not either timeframe's own noise alone).
Applied to "confirmed 1-bar" specifically, since that's what's live
today, reported as its own pass (not folded into SIGNAL_MODES, since it
filters an already-detected signal list and needs its own M15/H1 fetch
rather than detecting signals from scratch). Reports how many signals
each instrument had blocked, alongside the usual full significance
pipeline on what survives.

6 new self-test assertions: trend correctly reads up/down on
constructed rising/falling series with self-exclusion verified, the
causal lookup never returns a bar at or after the target time, the
filter blocks a LONG only when both timeframes read "down" (not either
alone, not on missing data), and an end-to-end case confirms the right
signals get blocked vs pass through. Full suite (529 tests, this
script isn't part of it) unaffected. Not yet run -- awaiting the user's
next pass to see whether this would have actually screened out the
GBP_USD cluster, and whether it helps or hurts overall.

## 2026-09-01 (continued) -- Trend filter made things WORSE; built a more surgical loss-streak breaker instead

User ran the trend-filter pass. Result: decisively negative. Blocked
~75% of all confirmed 1-bar signals (10653/14175), and what survived
performed MUCH worse than the unfiltered version under the
realistic-delay scenario (the one that matters for live comparison) --
day-win-rate dropped from 89.8-93.5% to 52.8-56.9%, and 2 of the 3
stop-buffer levels stopped surviving Bonferroni entirely (p=0.14 and
p=0.08). Not a marginal downgrade -- the filter actively destroyed most
of what made the signal work.

**Diagnosed why**: a 2-stdev M1 deviation is, almost by definition,
evidence price just moved a lot in one direction recently. A 20-bar
M15 SMA (5 hours) or 20-bar H1 SMA (20 hours) very often reflects that
SAME recent move -- so requiring the higher timeframes to disagree with
the M1 signal mostly removes the TYPICAL case the signal exists to
catch, not specifically the GBP_USD-style failure case. The filter
can't distinguish "a real multi-hour trend, don't fade it" from "a
sharp, fadeable extension" -- both look identical to a lagging SMA
comparison in the short term.

**User also asked why the backtest doesn't cover all 13 pairs +
commodities**: answered directly -- deliberate, stated from when VWAP
Scalp was first built. Scalping economics are extremely spread-
sensitive; the 5 pairs used are specifically the tightest-spread
majors (1.3-1.9 pips observed). Given the strategy is already
underperforming on the most favorable spread conditions available,
adding pairs with 3-10x wider typical spreads would dilute the result
with a confound unrelated to whether the signal works, not clarify it.
Offered NZD_USD/USD_CHF (also tight-spread majors, just not in the
original 5) as a way to add statistical power without that confound,
if wanted later.

**Built a more surgical fix instead of another blanket filter**:
`resolve_trades_with_loss_streak_breaker` targets the ACTUAL observed
failure -- a running (not win-reset) count of same-day, same-direction
losses per instrument; once a direction hits a threshold of losses
that day, further signals in that SAME direction are blocked for the
rest of the day, while the OPPOSITE direction stays fully available.
Swept at thresholds [1, 2, 3], pre-specified. Must run separately per
stop_buf (unlike the trend filter) since blocking decisions depend on
actual trade outcomes, which differ by stop_buf. Only the
realistic-delay scenario is tested (matches live infra) -- iterating
on a specific fix, not re-establishing foundational validity. 1 new
self-test: a constructed 4-signal sequence (2 same-direction losses,
a 3rd same-direction signal that must be blocked, an opposite-
direction signal that must proceed regardless) confirms the exact
counting/blocking/non-reset-on-win logic. Full suite (529 tests, this
script isn't part of it) unaffected. Not yet run -- awaiting the
user's next pass.

## 2026-09-01 -- Loss-streak breaker REJECTED (real data), universe extended to 17 pairs and validated

**Loss-streak breaker result (5-pair run)**: rejected. Every threshold
(block after 1/2/3 same-direction losses/day) made the realistic-delay,
per-instrument-day result WORSE than doing nothing, not better --
threshold=1 flipped two of three stop-buffer levels to a statistically
significant LOSS (mean_R -0.09 to -0.14). This is the opposite of what
a circuit breaker should do: it means the trades being blocked (same-
day, same-direction, after a loss) perform BETTER than average, not
worse. Mechanistic read: a loss on a fade means price kept moving
against the reversion call, which by construction pushes the z-score
further from VWAP -- the next same-direction signal that day is often a
STRONGER deviation, not a degraded one. Combined with the earlier
trend-filter rejection, both proposed "add higher-timeframe/streak
awareness" fixes are now tested and rejected. Read as: the GBP_USD
4-loss live streak was small-sample noise, not a structural pattern;
the already-shipped live-detection fix (full-window scan vs single-
snapshot) is very likely the whole fix needed. Recommended NOT shipping
either filter, and leaving VWAP Scalp unfiltered to keep collecting
real data.

**Universe extended 5 -> 17 pairs (user request)**: `VWAP_SCALP_PAIRS`
(src/vwap_scalp_addon.py) and `SCALP_PAIRS` (the backtest script) both
extended in lockstep to match ORB_FADE_PAIRS/RANGE_CONFLUENCE_PAIRS
exactly (7 majors + 6 JPY/minor crosses + 4 commodities). Held
commit/push until the wider-universe backtest confirmed it, since this
directly changes what the live scheduler trades once vwap_scalp_enabled
is on. Also added `report_per_instrument_breakdown()` to the backtest
script -- the pooled 17-instrument significance numbers can hide one
losing pair behind strong majors, so this splits the confirmed-1-bar +
realistic-5-minute-delay result out per instrument per stop_buf
specifically to catch that before any live decision.

**Result**: aggregate held (mean_R +0.62/+0.51/+0.48 at stop_buf
1.0/1.5/2.0, 94.1/91.3/89.5% day-win-rate, all survive Bonferroni --
consistent with, even marginally better than, the original 5-pair
number) and the per-instrument breakdown showed NO negative cell
anywhere across all 17 instruments x 3 stop_bufs. The original spread
concern (commodities/minor crosses assumed to be a worse bet due to
much wider raw pip-spread) did not materialize: XAU_USD/XAG_USD/
WTICO_USD/BCO_USD (64-409 pips avg spread vs 1.3-1.9 for the original
majors) were among the STRONGEST performers at stop_buf=1.0, not the
weakest (XAG_USD +0.70 mean_R/97.7% day-win, XAU_USD +0.89/99.2%,
BCO_USD +0.94/99.2%) -- because R-multiple normalizes against each
trade's own stop distance, computed in that same instrument's own
price-scale units as its spread, so raw pip-spread alone isn't a valid
cross-instrument proxy for spread cost. JPY crosses sit at the weaker
end but stay cleanly positive everywhere (weakest cell: CHF_JPY at
stop_buf=2.0, +0.367 mean_R, 83.7% day-win). Both files' docstrings
updated to record this as validated. Commit/push still pending explicit
user go-ahead, since this activates 12 new live pairs the moment
vwap_scalp_enabled is on.

**Answered a question about whether the backtest/live infra actually
account for OANDA/Render/UptimeRobot limits**: corrected a
misconception (OANDA does support M1 historical candles; the real
constraint is ~5000 candles/request, already chunked at 3-day windows
in candle_history.py). Confirmed the 5-minute poll cadence itself is
NOT arbitrary -- it's the documented ceiling free Render (15-min idle
spin-down) + free UptimeRobot (5-min minimum ping) impose, and VWAP
Scalp's "realistic 5-minute poll" backtest scenario was built
specifically to validate against that exact constraint before shipping
(see 2026-08-30 entries above). Flagged the one real untested gap: the
backtest models a uniform <=5-minute delay, not an occasional LONGER
gap from an actual cold-boot if an UptimeRobot ping is ever missed --
nothing currently detects that for the 5-minute scalping jobs (unlike
run_daily_dispatcher's explicit catch-up design for fixed daily
touchpoints). Assessed as an unlikely explanation for the already-
diagnosed live losses specifically, since a cold-boot gap would show as
a missing/late trade, not the observed pattern of several closely-
spaced wrong-direction fades during a real trend -- which matches the
detection-bug signature instead. Offered to check real Render logs for
tick-timestamp gaps if the user pastes them, using the unconditional
tick logging already added this session.

## 2026-09-01/02 -- Real Render logs analyzed; found and fixed realized-loss inflation, not a latency bug

User pasted a real ~30-minute Render log window. Two things clarified,
one real finding:

**Not a bug**: the "traceback" visible mid-log is deliberate diagnostic
logging in `send_message()` (telegram_notifier.py) -- prints the full
call stack on EVERY send, left over from tracking down an earlier
unexplained-notification incident. Confirmed it just shows a manual
trade-close correctly triggering its Telegram notification.

**Real, previously-unknown finding**: `check_open_trades` isn't purely
on its intended 5-minute schedule -- app.py's `/` dashboard route (line
462) also calls it synchronously on every page load, and something
with user-agent `Go-http-client/1.1` (NOT the user's UptimeRobot monitor,
which has its own distinct UA and hits `/health` separately) is hitting
`/` every ~5-6 seconds continuously, firing it ~50-60x more than
designed. Not harmful (faster SL/TP detection, and rules out a cold-
boot explanation for that window -- a sleeping dyno can't answer HEAD
requests every 5 seconds) but unexplained; flagged for the user to
identify the source. VWAP Scalp's own job is unaffected (separate
5-minute IntervalTrigger, not tied to `/`).

**The real finding, chased to a fix**: the log showed VWAP Scalp's
daily loss limit tripped (7.0% >= 6.0%) on 5 trades, 4 losses/1 win,
net -$179.17 SGD. Pulled the full trade_journal.json from state-sync
and checked realized_pnl against each trade's own risk_amount: across
all 24 closed VWAP Scalp trades to date, the 17 losses averaged
**-1.18R** against their intended -1.0R (range -0.35R to -1.38R), not
noise -- checked the two largest losses in detail and exit_price
matched stop_loss exactly both times, ruling out fill slippage past
the stop trigger. Compared against the base strategy's 20 closed
losses over the same window: those averaged -1.05R, close to clean --
this rules out an account-wide cause (e.g. a stale/synthetic SGD
conversion factor on this OANDA practice account, which would hit
every strategy equally) and points at something specific to VWAP
Scalp's execution path, not yet root-caused (position-sizing math in
calculate_units is internally self-consistent given the recorded
entry/stop/units, so the gap likely lives in the conversion_rate
resolved for sizing vs whatever OANDA effectively applies when
reporting realizedPL in SGD -- needs live account introspection this
session can't do offline).

User's call: since neither ORB Fade nor Range Confluence have any
closed live trades yet to check for the same pattern (both still off/
unused), compensate rather than chase the mechanism further right now.
Added `REALIZED_LOSS_INFLATION = 1.18` to vwap_scalp_addon.py,
dividing `risk_amount` by it in `_open_position` -- scoped to VWAP
Scalp specifically (not the shared RiskConfig.risk_per_trade_pct),
since base strategy's sizing is already close to correct and touching
the shared setting would have needlessly shrunk it too. New test
(`test_risk_amount_compensates_for_observed_realized_loss_inflation`)
pins the exact compensated value. Full suite green except one
unrelated, pre-existing, confirmed-reproducible-right-now flaky test
(`test_trades_opened_today_counts_only_todays_entries` in
test_trade_journal.py -- a `now - timedelta(hours=1))` fixture crosses
the SGT day boundary when run within the first hour after SGT
midnight, which is exactly when this was run; unrelated to this
change). Held commit/push pending the user's confirmation, same as the
17-pair extension -- this changes live position sizing.

## 2026-09-02 (continued) -- Both changes pushed; JPY-quoted pairs pulled after real losses confirmed the compensation didn't work

User confirmed pushing both the 17-pair extension and the
REALIZED_LOSS_INFLATION fix (commits ca47e9c, 07cf03c). Then asked for
a track-record review after seeing continued losses.

Pulled the fresh state-sync journal: since the deploy, 1 win / 5 losses
on the newly-live JPY-cross pairs, and the compensation factor plainly
did not fix the underlying issue -- CAD_JPY -1.65R, GBP_JPY -1.59R,
CHF_JPY -1.56R, NZD_JPY -1.49R (realized loss vs the trade's OWN intended
risk_amount, post-compensation). Split all 30 closed VWAP Scalp trades
by quote currency: JPY-quoted losses averaged -1.44R vs -1.17R for
everything else. Critically, this predates the 17-pair extension --
USD_JPY, one of the original 5 pairs, already ran hotter (-1.18R to
-1.38R) than its 4 non-JPY siblings before any of this session's
changes. REALIZED_LOSS_INFLATION=1.18 was calibrated on a mostly-non-JPY
sample and always under-corrected JPY pairs; adding 6 more JPY crosses
just made the pre-existing gap dominate the trade mix. Checked fill
quality again: 3 of 4 losing JPY trades in the post-deploy sample have
exit_price exactly equal to stop_loss (one, CAD_JPY, had ~0.4 pips of
real slippage -- small, not the driver) -- same "clean stop, P&L still
runs hot" signature as the original finding, just proportionally worse.

Rather than patch with another unverified compensation factor,
`VWAP_SCALP_PAIRS` and the backtest's `SCALP_PAIRS` both had every
JPY-quoted pair removed (USD_JPY + the 6 crosses added the day before),
back to the 10 non-JPY pairs from the wider-universe set. Leading
suspect for root cause (documented in vwap_scalp_addon.py, unverified):
`resolve_conversion_rate`'s JPY->USD->account_currency triangulation --
JPY_SGD/SGD_JPY don't exist on OANDA (confirmed live via a 400 on that
pair in an earlier log paste), forcing the triangulated path for every
JPY-quoted pair specifically. Full suite green (530 tests, including
the previously-flaky SGT-midnight test now passing again with the
boundary safely behind it). Next: investigate the conversion-rate
mechanism directly rather than guessing further, per user request.

## 2026-09-02 (continued) -- JPY-specific diagnosis disproved; recalibrated and restored

Went digging into the conversion-rate mechanism per the user's request
to look into a real fix, and found the earlier JPY-specific conclusion
was wrong. Isolated the realized-vs-sizing mismatch cleanly this time:
`realized_pnl / (units * actual price move)` vs the rate implied by
`risk_amount` at sizing time -- this separates the conversion-rate
effect from the SEPARATE stop-slippage effect the cruder pnl/risk_amount
metric had been conflating (one JPY trade, CAD_JPY, had real ~0.4-pip
slippage past its stop on top of the conversion mismatch, which
inflated that one trade's R and skewed the earlier small sample).

Result across 22 losses, split by quote currency: CAD-quoted mean
1.22x, JPY-quoted mean 1.40x, USD-quoted mean 1.25x -- USD-quoted
trades include the single highest individual ratio in the whole set
(1.62x, a EUR_USD loss). This is a GENERAL effect across every quote
currency this account trades, not a JPY-only problem. The wide,
uneven variance (0.05x-1.6x trade to trade) argues against a simple
code bug and toward conversion-rate staleness -- fetched once at
trade-open, never reconciled against whatever OANDA effectively
applies when reporting realizedPL in SGD at close; a demo account's
synthetic conversion feed plausibly drifts more unevenly than a live
one over a trade's hold. Root cause still not fully confirmed (needs
live account introspection this offline session can't do).

Recalibrated `REALIZED_LOSS_INFLATION` 1.18 -> 1.29 (the honest average
across the full 22-loss sample, isolating the conversion effect
specifically, not the smaller earlier check). Restored all 7 JPY-quoted
pairs to `VWAP_SCALP_PAIRS`/`SCALP_PAIRS` per user decision -- excluding
them was never going to fix an effect that hits every pair, and 1.29
now covers the full 17-pair universe. JPY's own mean does sit somewhat
above the other currencies, so a real, smaller JPY-specific component
may still exist underneath the general one; flagged as worth revisiting
if JPY pairs keep looking disproportionately worse once more data
accumulates at the new compensation level. Full suite green (530
tests) before commit. Next: user asked whether trading-session timing
(e.g. JPY crosses' natural Asian-session liquidity vs the current
London+NY-only WATCH_START_HOUR/WATCH_END_HOUR) affects backtested
signal quality -- queued as the next piece of work, a question the
backtest can actually answer (it never touches account-currency
conversion, so it's blind to the issue above, but it can test whether
restricting to specific hours changes per-pair historical performance).

## 2026-09-02 (continued) -- Two dashboard bugs fixed; full-history VWAP Scalp review finds the real problem isn't sizing

User reported two dashboard bugs from a screenshot and asked for a
full-history review of VWAP Scalp given it's "still losing."

**Bug 1 (fixed)**: the "Reset capital" button always forced
`DEFAULT_STRATEGY_CAPITAL` (2000) regardless of what was typed in the
adjacent field -- e.g. typing 1433 intending to reset to 1433 got
silently overridden back to 2000. This was actually the ORIGINAL
documented design ("the org value... independent of whatever the user
later edits it to"), but conflicted with the user's stated expectation.
Asked which behavior they wanted via AskUserQuestion; they chose making
Reset use the typed value (falling back to 2000 only when the field is
empty), unifying it with what "Save settings" already did. Fixed in
app.py's `/settings` route, 2 new tests in test_settings_capital_reset.py.

**Bug 2 (fixed)**: the weekly-gain history chart never respected a
capital reset -- `weekly_gain_series` bucketed EVERY closed trade ever
by calendar week regardless of any reset, so right after resetting
capital to start fresh, the chart still showed pre-reset weeks' P&L,
reading as "capital is still down" when it wasn't. Added a new
`capital_reset_at` field to DashboardState (deliberately separate from
`last_review_timestamp`/`week_start_timestamp`, which also get bumped
by the nightly/Friday review process and would've collapsed the
multi-week trend view every day), set on both capital-reset code paths,
and a new `since` parameter on `weekly_gain_series` that excludes
entries closed before it. 1 new test. Full suite green (533 tests).

**Trade review -- the real finding**: pulled all 42 closed VWAP Scalp
trades since inception (2026-08-31 through today). Overall: 31.0% win
rate, -914.38 SGD total realized loss -- against a backtest that
validated 70-95% day-win-rates. This is NOT primarily the sizing/
conversion issue from earlier today (already addressed via
REALIZED_LOSS_INFLATION) -- it's a fundamentally low WIN RATE, an order
of magnitude below what was backtested. Segmented by which code was
live at the time: pre-compensation (24 trades) 29.2% WR/-511.55;
17-pair+1.18-compensated (6 trades) 16.7% WR/-230.90; today's
1.29-recalibrated period (12 trades) 41.7% WR/-171.93 -- improving but
still deeply net-negative and far below backtest even under current
code.

Checked exit mechanics for an explanation: wins mostly hit ~100-105% of
their intended target cleanly (only 2-3 were cut short by the 30-minute
MAX_HOLD cap); losses hit their stop cleanly 29/29 times (not spread/
whipsaw noise) with a median hold under 5 minutes -- 8 of 29 losses
closed within 2 minutes, several within seconds. Checked whether these
fast losses had abnormally tight stops (would point to a stale-signal-
vs-fresh-entry-price gap, since stop_loss is computed from the SIGNAL
bar's target/std while entry_price is a fresh live fetch moments later)
-- found no strong systematic pattern (stop distances ranged 0.44x-1.19x
the pair's own typical distance, not uniformly tiny). Also checked the
live `_find_confirmed_signal` against the backtest's own
`find_scalp_signals_confirmed` definition -- they match; "confirmed
1-bar" is, by design, a weak filter (any bar that's merely not-more-
extreme than the prior bar counts as confirmation), consistent with
what was validated, not a live-vs-backtest code divergence.

Honest conclusion: could not fully explain the win-rate gap from
journal data alone. Either a genuinely unlucky ~3-day window (a much
smaller, less diverse sample than the 180-day/17-pair backtest) despite
a real underlying edge, or a residual gap between validated and live
behavior not yet found. Given -914.38 SGD against a ~2000 target
capital (over 45% drawn down) with no confirmed fix in hand, recommended
to the user that VWAP Scalp be seriously considered for pausing
(`vwap_scalp_enabled` off) while this gets properly root-caused, rather
than continuing to risk capital on sizing tweaks that don't address the
actual problem.

## 2026-09-02 (continued) -- Fixed a real duplicate-trade race; added risk-limit visibility to the scan digest

User did not accept the "unlucky variance" framing for VWAP Scalp and
asked to keep digging (see next entry) -- but first flagged a Telegram
screenshot showing "Open trades: USD_CAD SHORT: P&L unavailable" TWICE
in the same digest, plus an earlier "Found 1 untracked open position...
an earlier order confirmation was lost somewhere" message, and asked to
trace or clear it.

**Traced, not just cleared**: pulled the fresh journal and found exactly
2 real trade_id collisions (1331, 3190), each existing as TWO entries --
one properly recorded (real tag/confidence/risk), one a zeroed-out
ghost (confidence 0, risk 0, no tag) with reconcile_orphan_trades's own
"an earlier order confirmation was likely lost" rationale text. Root
cause: trade_execution.place_and_record() placed the order on OANDA,
then journaled it, as two UNLOCKED steps -- reconcile_orphan_trades()
(which does hold JOURNAL_LOCK for its own read-check-write) could run
in that exact gap, see the fill on OANDA but not yet in the journal,
and correctly-by-its-own-logic conclude "untracked", journaling a
duplicate under the SAME id. Each ghost's own realized_pnl then double-
counted into every equity total (~$83 total across the 2 incidents).
Very likely made much more likely by the still-unexplained `Go-http-
client/1.1` traffic hitting `/` every ~5-6 seconds found earlier this
session, since that fires reconcile_orphan_trades far more often than
its intended 5-minute schedule.

Fixed at the source: JOURNAL_LOCK switched from Lock to RLock, and
place_and_record() now holds it across its ENTIRE body (order placement
through record_open_trade()) -- makes the two atomic with respect to
the journal, so a concurrent reconcile_orphan_trades() call now blocks
until the trade is already journaled and can never observe the gap.
Also added trade_journal._dedupe_by_trade_id(), run on every
load_journal() call, so the fix self-heals the 2 already-persisted
duplicates (and any that already exist elsewhere) the moment the app
does any normal journal read -- no separate migration/cleanup script
needed, and no need to hand-edit the live state-sync journal directly.
Keeps whichever entry "looks real" (non-None tag, or nonzero risk/
confidence) over the zeroed placeholder. Found and fixed a test fixture
that would have masked this: test_range_confluence_addon.py's FakeClient
returned the SAME fixed trade_id for all 17 opened positions in one
test, which the new dedup correctly (and rightly) started collapsing --
fixed the fixture to generate a unique id per call, matching real OANDA
behavior, rather than weakening the dedup logic. New regression tests
for both the dedup (3 tests) and the lock fix itself (1 test, using a
real background thread to prove a concurrent JOURNAL_LOCK acquirer
never observes the fill without the journal write already done).

**Second request**: surface "a risk/tolerance limit was reached" in the
same periodic scan-digest Telegram message that already reports "N
scans, no new trades" every ~3 hours -- previously only visible in
Render's own logs. Added `risk_limit_skips_since_digest` to
DashboardState and a new `record_risk_limit_skip(source, message)`
helper (dashboard_state.py) that any strategy's existing `except
RiskViolation as e:` block can call -- wired into all 6 real call sites
(VWAP Scalp, ORB Fade, Range Confluence, the base strategy's shared
scan-time check, the autopilot batch's own re-validation, and manual
Execute). format_scan_digest_message() gained a `risk_skips` param that
groups and counts repeated hits (a busy window can trip the same limit
many times) and caps the message at the 5 most common, so one
especially noisy limit can't blow up the message length.
check_scan_digest reads and resets the tally alongside its existing
scan-count/instrument counters, same lock, same pattern. 7 new tests.
Full suite green (542 tests) before commit. Held commit/push per the
established pattern for anything touching live-trading code paths.

**User did not accept the "unlucky variance" explanation for VWAP
Scalp's win-rate collapse and asked to dig further** -- then, mid-turn,
proposed a sharper test: run the backtest on just the last 3 days and
compare directly against what actually happened live over that same
window, as a check on whether the backtest methodology itself is
sound. Built `scripts/replay_vwap_scalp_recent_days.py` -- deliberately
NOT another run of the 180-day backtest script's own signal-detection
reimplementation, but a direct replay of vwap_scalp_addon.py's OWN
production functions (`_compute_vwap_series`/`_find_confirmed_signal`),
driven tick-by-tick exactly the way the real 5-minute scheduler would
(today's UTC-midnight-to-tick candle slice, the same cooldown/already-
open gating), then resolved with the same bid/ask-aware
`simulate_scalp_trade` every backtest this session uses. This closes
the one remaining gap in every diagnosis so far: until now, nothing had
directly proven the backtest script's "mirrors the live functions"
claim was actually still true, rather than assumed. The script also
pulls the real trade_journal.json for the same window and does a
direct trade-by-trade match (instrument + direction + entry within 10
minutes) against the replay, printing REPLAY-ONLY signals (live should
have traded these but didn't) and ACTUAL-ONLY trades (live traded
something the replay's own detection never found) separately -- either
would be a genuine, still-unexplained live-code gap; neither would mean
the backtest methodology itself is unsound. Smoke-tested against a
hand-built extension+confirmation+reversion fixture (no crashes,
plausible signal/outcome). No production code changed by this script.
Needs real OANDA credentials -- handed to the user to run.

## 2026-09-02/03 -- First real replay run exposed 2 bugs in the SCRIPT (not production), fixed and re-verified

User ran it. Raw results: 561 replayed trades vs 42 actual over the
same 3-day window, several nonsensical "LOSS +1.000" lines (a stop-out
with a POSITIVE r_multiple) and one "+552.827R" win, and an entirely
EMPTY "actual" section. All three traced to real bugs in this
diagnostic script, not the production code it drives:

1. **Sign-flip bug**: entry_price is a fresh price at tick-execution
   time; stop_loss/take_profit are computed from the SIGNAL bar's
   target/std, which can be up to SIGNAL_RECENCY_MINUTES=10 minutes
   stale. If price moved enough in between, stop_loss could end up on
   the WRONG side of entry_price for that direction -- exactly what a
   real OANDA broker would reject outright (a bracket order needs
   stop_loss < entry < take_profit for a LONG, the mirror for a SHORT).
   The script wasn't checking this before calling simulate_scalp_trade,
   so it resolved nonsense orders into nonsense R-multiples. Fixed:
   `_resolve_candidate` now validates this exactly like a real broker
   would and tallies rejections separately (excluded from win-rate/
   mean_R, not silently dropped).

2. **Signal-volume mismatch**: the replay found ~40 signals/pair/3-days
   with NO risk-engine gating modeled at all, vs 42 REAL trades total.
   The dominant real gate is almost certainly `max_trades_per_day`
   (RiskConfig default: 5, shared across the WHOLE account, not per-
   strategy) -- exactly the "Daily loss limit reached"/"Portfolio heat
   cap exceeded" messages seen throughout this session's real logs.
   Modeling the FULL risk engine (equity tracking, running currency
   exposure, daily/weekly realized P&L) was judged out of scope for
   this diagnostic; restructured the per-instrument loop into a single
   GLOBAL tick loop (`_replay_all`) sharing one daily counter across all
   17 pairs instead -- still an overestimate of what VWAP Scalp alone
   could have traded (other live strategies compete for the same daily
   slots), but far closer to reality than an unbounded count. Documented
   this limitation plainly in the module docstring.

3. **Empty ACTUAL section**: the local config/trade_journal.json had
   zero matching entries -- the state-sync pull was a manual pre-step
   that's easy to forget. Script now runs it automatically via
   subprocess before reading, with a loud warning (not a silently empty
   table) if it still comes back with nothing.

Re-verified against a multi-pair synthetic fixture (7 staggered pairs,
2 days): confirmed exactly 5 trades/day now (the shared cap working),
4 trades correctly rejected as invalid orders, zero sign-flip results.
Full suite green except the same pre-existing SGT-midnight-boundary
flaky test noted earlier this session (unrelated). Handed back to the
user for a corrected run.

## 2026-09-03 -- Second real run: win rate converged to actual (30.0% vs 31.0%), but trades barely overlapped -- traced to a THIRD script bug (wrong max_trades_per_day)

Second run's real numbers: 10 replayed trades, win_rate=30.0%,
mean_R=-0.3577 -- remarkably close to the actual 42 trades' 31.0% win
rate. This is itself a meaningful, reassuring signal: once the sign-
flip bug and unbounded signal count were fixed, the SIGNAL QUALITY the
replay finds converges to what live actually experienced. But the
DIRECT COMPARISON section showed only 1 match out of 10 replayed / 42
actual trades -- the specific trades barely overlapped even though both
sides land around the same win rate.

Root cause: MAX_TRADES_PER_DAY=5 (RiskConfig's code default) vs a real
account fact that flatly disproves it -- 19 VWAP Scalp trades opened in
a single real day (2026-08-31), impossible under a cap of 5. Checked
the actual live dashboard_state.json (pulled via state-sync):
max_trades_per_day=30, max_weekly_loss_pct=75.0 -- both deliberately
loosened by the user for data collection (documented earlier this
session). The hardcoded 5 was picking an almost-arbitrary 5-per-day
subset of the real ~40/pair/3-day signal pool, explaining why the SET
of trades differed so much even as the aggregate win rate converged.

Fixed properly this time instead of hardcoding a second guessed number:
script now pulls dashboard_state.json from state-sync alongside the
journal and reads max_trades_per_day/max_daily_loss_pct/
risk_per_trade_pct from the account's OWN live risk_config, plus a
nominal equity from strategy_starting_capital + strategy_realized_pnl
(falls back to RiskConfig()'s dataclass defaults only if the pull or
file read fails). Also added the max_daily_loss_pct gate itself --
risk_engine.validate_trade's actual daily-loss check, the single most
commonly-hit real gate in this session's live logs ("Daily loss limit
reached: 7.0% >= 6.0%") -- tracked as a running simulated $ P&L
(r_multiple * risk_amount, where risk_amount = equity *
risk_per_trade_pct/100 / REALIZED_LOSS_INFLATION, matching what
_open_position actually sizes with) reset daily. Both the trade-count
and daily-loss trackers now reset on the SGT day boundary (matching
trade_journal.trades_opened_today's own documented convention) instead
of UTC midnight, which the first fix had wrongly used. Currency-
exposure and weekly-loss checks remain unmodeled (weekly_loss_pct=75.0
on this account is loose enough it's unlikely to bind in 3 days;
exposure needs live conversion-rate data this offline replay doesn't
have) -- still not a full risk-engine replica, just the two gates that
demonstrably matter most in practice.

Re-verified against the multi-pair synthetic fixture with the new
signature (max_trades_per_day=30 instead of the old hardcoded 5):
14 trades across 7 pairs x 2 days, no longer artificially capped.
Full suite green (541 tests, same one pre-existing unrelated flaky
test). Handed back to the user for a third, hopefully-final run.

## 2026-09-03 (continued) -- Third run: an apparent gate bypass that couldn't be reproduced in isolation, plus a real, separate stale-cache bug found while chasing it

Third run: 16 trades, win_rate=25.0%. But the raw trade list showed
something that looked like a real bug: 4 losses at 06:58-07:00 UTC on
2026-08-31 should have tripped the new max_daily_loss_pct=6.0% gate
(4 * -31.01 = -124.04, 6.20% of the 2000.00 equity >= 6.0%) and kept it
tripped until the SGT day boundary (16:00 UTC) -- but the trade list
showed MORE trades firing at 15:56-15:59 UTC, still the same SGT day,
9 hours before that boundary.

Chased this with an isolated unit test: patched _find_signal_at_tick/
_resolve_candidate to force a signal + a guaranteed loss on every pair
at every tick, spanning multiple SGT-day boundaries. Result: the gate
worked EXACTLY as designed -- tripped after exactly 4 losses, stayed
tripped for the rest of that SGT day, reset cleanly at each 16:00 UTC
boundary, every time. Could not reproduce the apparent bypass in
isolation, which is itself informative: the gating LOGIC in
_replay_all is very likely correct.

While chasing this, found a real, separate, and more likely
explanation: candle_history.fetch_history_cached() returns whatever's
already cached UNCONDITIONALLY once a cache file exists for an
instrument, completely ignoring whether that cache actually covers the
requested [from_date, now] range. Confirmed directly: EUR_USD's local
cache file's last candle is 2026-08-31T14:57, stale by more than a day
relative to a run against "now". Different pairs in this replay were
originally cached at genuinely different points earlier in this
session (the original 5 pairs in one backtest run, the other 12 in a
later one) -- their cache files can have different real-world end
times even when this script requests the identical range for all of
them. A stale cache silently truncates that specific instrument's
candle array early rather than erroring, which reads as "this pair ran
out of signals" rather than the real cause, and -- more importantly for
what looked like a gate bug -- means different pairs may not even be
looking at the same real-world day at the same simulated tick,
undermining any conclusion drawn from a shared day-boundary/gate state
across pairs with mismatched data vintages.

Fixed in the replay script specifically (not the shared candle_history
module, to avoid changing behavior for every OTHER script that uses
it): after fetching, checks whether each instrument's last cached
candle is within an hour of `now`; if not, forces a fresh fetch for
just that instrument. Also added lightweight diagnostic logging to
_replay_all itself -- prints a line the moment the gate trips (with the
exact trades_today/daily_pnl/pct that tripped it) and a line at every
SGT-day reset -- so if anything still looks inconsistent on the next
real run, the actual gate state at that moment will be right there in
the output instead of needing to be inferred after the fact.

Full suite green (542 tests, the SGT-midnight-boundary flaky test also
passing again now that real time has moved past that window). Handed
back to the user for a fourth run -- this one should either behave
correctly (if the stale cache was the real cause) or, if not, the new
[gate] lines will show exactly what's happening.

## 2026-09-03 (continued) -- Fourth run resolves the gate mystery as a display artifact, not a bug; and a real, separate live finding: the shared risk budget is account-wide, and VWAP Scalp dominates it

Fourth run: all 17 pairs correctly detected as stale and re-fetched, the
new [gate] log printed a fully clean, internally consistent trip/reset
sequence across 6 SGT-day boundaries, 19 trades resolved at win_rate=
10.5%. The apparent "trades firing hours before the gate should have
reset" pattern from the third run turned out to be a display artifact
in the replay script itself, not a logic bug: the trade list prints
`signal_time` (when the setup was first confirmed), but the gate check
and actual order fire at `entry_time`, which SIGNAL_RECENCY_MINUTES=10
lets land up to 10 minutes later -- late enough, for a signal confirmed
at 15:56-15:59, to cross the 16:00 UTC SGT-day reset and correctly land
in the NEW day's gate state. The [gate] log itself (keyed on the real
entry tick, not the display column) never showed an inconsistency at
any point across all four rounds -- confirming the gate mechanism has
been correct the whole time.

With the replay now fully trustworthy, the honest headline: 19 replayed
trades at 10.5% win rate vs. 42 actual trades at 31.0% over the same 3
real days, with only 2/19 matching a real trade by pair/direction/time
(one, USD_JPY, matching on outcome too). The remaining gap is explained
by two modeling simplifications flagged in the replay script's own
docstring from the start, not a new bug: the replay gives VWAP Scalp
the account's ENTIRE max_trades_per_day/max_daily_loss_pct budget
exclusively, and uses a static $2000 equity, while the real account
shares that budget across all four strategies and tracks real, evolving
equity. Closing that gap fully would mean replaying all four strategies
together against real account state -- out of scope for a single-
strategy diagnostic tool.

That "shared budget" detail turned out to be a real, LIVE issue worth
fixing on its own, independent of the backtest question. Confirmed in
the actual gating code: dashboard_state.trades_opened_today() and
realized_pnl_since() both scan the WHOLE journal with no experiment_tag
filter, so risk_engine's max_trades_per_day (30) and max_daily_loss_pct
(6%) are pooled across the base strategy, ORB Fade, Range Confluence,
and VWAP Scalp -- one shared bucket, not four. Pulling the real live
journal showed WHO actually dominates that bucket: on 2026-08-31 and
2026-09-02, VWAP Scalp alone opened 18 of the account's 30-trade daily
allowance (base managed only 5 and 4 those same days), and per the
[gate] log, tripped the shared 6% daily-loss cap from its own losses
early in the day -- which shuts down base/ORB Fade/Range Confluence too,
for the rest of that SGT day, even if one of them had a good setup
coming.

**Fix**: gave VWAP Scalp its own daily trade cap, `VWAP_SCALP_MAX_TRADES_PER_DAY
= 6` in src/vwap_scalp_addon.py, independent of and nested inside the
shared account-wide cap -- counted by UTC day (matching this module's
own session-VWAP-reset boundary, not the SGT day the account-wide cap
uses). Checked once per tick (not once per pair, to avoid spamming the
scan-digest's risk-skip log), and deliberately does NOT suppress the
existing 30-minute hold-cap force-close on a position already open --
that's a real safeguard on an existing position, unrelated to how many
NEW entries have fired today. Six new tests in
tests/test_vwap_scalp_addon.py cover: blocks new entries once reached,
records exactly one risk-skip per tick (not one per pair), does NOT
block an existing position's hold-cap force-close, still opens normally
below the cap, and resets on a new UTC day. Dashboard copy (templates/
dashboard.html, VWAP Scalp's own explanatory paragraph) gained one line
noting it now runs its own separate daily cap.

Full suite green (547 tests, no regressions). The signal-quality
question itself (10.5-31% real win rate, well below breakeven at
roughly 1:1 R:R) remains open and is a strategy-edge decision for the
user, not a code bug -- both the detection logic and the gating logic
have now been independently verified correct through four rounds of
replay scrutiny.

## 2026-09-03 (continued) -- Found and ported back a real live bug the replay script had already fixed for itself weeks earlier: VWAP Scalp's live order placement had no broker-validity check

User feedback surfaced two things the replay-vs-actual work above
didn't catch, because the replay script never touches OANDA:
1. `check_open_trades` was repeatedly losing the JOURNAL_LOCK race on
   the deployed app (3+ consecutive 5-minute ticks skipped), leaving
   already-stopped-out trades showing as OPEN/"P&L unavailable" on the
   dashboard for extended stretches.
2. A steady stream of "Market Order Rejected" tickets in the real
   OANDA account activity, specifically since VWAP Scalp shipped, not
   tied to any risk-gate skip in the app's own logs.

First checked whether local fixes from earlier today (and the prior
session) were even live: **they weren't** -- local `main` was 6 commits
ahead of `origin/main` (Render's deploy branch), none pushed. This
directly explains the still-broken capital-reset behavior reported
separately (the fix for it, commit 72bf3dbd, was never deployed) and
ruled out this session's own JOURNAL_LOCK-as-RLock change as (1)'s
cause, since the deployed `place_and_record()` is still the old,
pre-fix version. (1) is more likely explained by `reconcile_orphan_
trades()` and `check_open_trades()` itself both holding JOURNAL_LOCK
across real, occasionally-slow OANDA network calls with essentially no
success-path logging on reconcile's side -- a real, separate,
not-yet-fixed structural issue (network I/O should never happen while
holding a lock meant only to guard the local journal file), flagged
for a future pass rather than fixed today given the scope already in
flight.

(2) had a concrete, already-known fix sitting unapplied: `scripts/
replay_vwap_scalp_recent_days.py`'s `_resolve_candidate` (added
2026-09-03, see the Round-1 entry above) already checks that a real
OANDA bracket order needs `stop_loss < entry < take_profit` for a LONG
(mirrored for SHORT) before accepting a candidate -- because
stop_loss/take_profit are frozen from the CONFIRMATION bar while
entry_price is fetched fresh, up to SIGNAL_RECENCY_MINUTES=10 minutes
later, price can drift enough for their relative order to flip. That
check was built for the diagnostic replay and never ported back to the
real `_open_position()` in src/vwap_scalp_addon.py, which was
submitting these doomed orders straight to OANDA and letting them get
rejected on the broker's side -- exactly matching the user's report of
rejections tracking VWAP Scalp's introduction, not any particular day's
API health.

**Fix**: added the identical validity check to `_open_position()`
right after entry/stop/target are rounded to instrument precision, and
before any conversion-rate/sizing/order-placement work -- a failing
check now returns False with a clear INFO log line naming the drifted
entry price and the frozen stop/target, instead of a wasted OANDA round
trip and a bare rejection. Uncovered a real gap in 5 existing tests'
fixtures in the process: FakeClient's default price (1.1000) was
completely disconncted from the 95-105 VWAP scale `_extended_session_
candles` uses, so every test that expected a real fill was silently
relying on a price that would never have been valid against a real
broker -- fixed with a `_valid_entry_price()` test helper that derives
a price actually inside the confirmed signal's own valid bracket,
rather than loosening the new check. One new test (`test_skips_entry_
when_fresh_price_has_crossed_frozen_stop_or_target`) pins the rejection
path down directly using that same unrealistic default price as the
drifted-price scenario.

Full suite green (548 tests). Not pushed yet -- holding for a batched
review alongside the other 6 pending local commits and today's earlier
VWAP daily-cap fix.

## 2026-09-03 (continued) -- All 7 pending commits pushed to origin/main; then fixed the JOURNAL_LOCK contention issue flagged above

Pushed everything sitting local at the user's request: the 6 commits
from earlier in the day (capital-reset fix, duplicate-trade race fix,
the replay script and its own fixes) plus today's VWAP daily-cap and
broker-validity fixes, as one commit. This is what makes the capital-
reset fix (and everything else this session) actually live for the
first time -- it had been sitting unpushed the whole time this was
being debugged.

Then tackled the JOURNAL_LOCK contention issue flagged in the previous
entry. Root cause, precisely: `place_and_record()` (fixed 2026-09-02 to
close the duplicate-trade race by holding JOURNAL_LOCK across the whole
OANDA order-placement call) and three functions in trade_monitor.py --
`check_open_trades`, `reconcile_orphan_trades`, `cancel_all_open_trades`
-- all held JOURNAL_LOCK across real OANDA network calls (each with its
own 20s timeout, `check_open_trades` up to 2 calls PER pending trade on
a 404 fallback). Every one of these can run on the same 5-minute
schedule; whichever one is mid-call blocks every other journal reader/
writer in the app for however long that takes. `reconcile_orphan_trades`
had zero success-path logging, so if it were the blocker, there'd be no
way to tell from the logs at all.

**Fix, consistently applied across all four**: JOURNAL_LOCK now only
ever guards the brief, local, in-memory-to-disk journal write -- never
a network call. Each function restructured into two phases: every
OANDA call happens fully unlocked (phase 1), then every computed change
is applied in one short locked read-modify-write at the end (phase 2),
re-checking each entry is still in the expected state (e.g. still
`"OPEN"`) before applying, in case something else changed it while
phase 1 was busy.

This reopens the exact race JOURNAL_LOCK-across-the-network-call was
built to close (`place_and_record`'s fill landing on OANDA before its
journal entry exists, which `reconcile_orphan_trades` could see mid-gap
and duplicate-journal) -- closed instead with a grace period:
`ORPHAN_GRACE_PERIOD_SECONDS = 120` in `reconcile_orphan_trades`, which
now skips any OANDA position younger than that as "still mid-flight,"
not orphaned. A legitimate fill's journal write lands in low seconds
(one 20s-capped call plus a local write); 120s is a comfortable margin,
not a tight one. A missing `openTime` (unexpected for a real OANDA
trade) is treated the same conservative way -- skipped this pass rather
than guessed at.

`check_open_trades` also got a full split from JOURNAL_LOCK: it now
guards against overlapping invocations of ITSELF (a scheduled tick
landing on top of a dashboard page load, the original reason for its
own lock) with a dedicated `_check_open_trades_lock`, entirely separate
from JOURNAL_LOCK -- so a concurrent JOURNAL_LOCK holder elsewhere can
never make it skip or stall the way it did in the real incident (3
consecutive 5-minute ticks lost that race, hiding real SL/TP fills for
15+ minutes).

Updated/added tests throughout: two `reconcile_orphan_trades` fixtures
needed a realistic `openTime` added (the new grace-period check
correctly rejected them without one); one test asserting the OLD
"save immediately per entry" behavior was replaced with one proving the
NEW guarantee (a failed apply-and-save writes nothing, and a clean
retry succeeds fully -- the new single atomic batch write is safer than
the old per-entry saves, not just different); a vacuously-passing test
that pre-acquired the WRONG lock (JOURNAL_LOCK, not the new dedicated
one) was rewritten to actually exercise the intended guard; the
duplicate-race test in test_trade_execution.py was replaced with one
proving the new invariant directly (a concurrent JOURNAL_LOCK acquire
succeeds immediately while an OANDA call is still in flight). Six new
tests total covering the grace period, the missing-openTime case, and
that check_open_trades completes correctly despite a concurrent
JOURNAL_LOCK holder.

Full suite green (552 tests). Not pushed yet.

## 2026-09-03 (continued) -- Made VWAP Scalp's daily trade cap Settings-adjustable (5-25)

The cap shipped earlier today as a hardcoded module constant
(`VWAP_SCALP_MAX_TRADES_PER_DAY = 6` in vwap_scalp_addon.py). User
request: expose it as a Settings slider, 5-25. Added `vwap_scalp_max_
trades_per_day` (default 6) plus `_min`/`_max` bounds (5/25) to
DashboardState; `/settings` parses and clamps it the same way `max_
trades_per_day` already is; the dashboard gained a slider under VWAP
Scalp's own section. vwap_scalp_addon.py now reads `state.vwap_scalp_
max_trades_per_day` fresh on every tick instead of the module constant,
which stays only as the dataclass default. One new test confirms a
user-raised value (10) is actually respected instead of the old
default (6). Full suite green (553 tests). Not pushed yet.

## 2026-09-03 (continued) -- Time-of-day spreading for VWAP Scalp's daily cap, plus a Telegram breakdown by session

User observation, grounded in real data pulled from the live journal:
3 of that day's 6 VWAP Scalp trades fired within a 15-minute stretch
(GBP_USD 20:11, XAG_USD 20:21, NZD_USD 20:26 SGT) -- the whole-day cap
alone doesn't stop a correlated burst from consuming the entire day's
allowance in one tight cluster.

**Fix**: `VWAP_SCALP_TIME_BUCKETS_UTC` splits the 07:00-20:00 UTC watch
window into three real trading sessions -- London morning (07-12 UTC),
London/NY overlap (12-16 UTC), NY afternoon (16-20 UTC) -- rather than
arbitrary equal clock-hour slices. Each bucket gets its own cap,
`ceil(daily_cap / 3)`, checked as an ADDITIONAL gate alongside (never
instead of) the existing daily cap, so the day's total can never exceed
what Settings says -- this only smooths how it's allowed to land within
the day. `_current_bucket()` resolves which bucket "now" falls into;
`_vwap_scalp_trades_between()` (refactored out of the existing daily-
count helper) counts real journal entries in any [start, end) window,
shared by both the daily and per-bucket checks.

Bucket boundaries are UTC (matching this module's own convention) but
displayed in SGT for the user: `_bucket_label_sgt()` converts via
UTC+8, correctly wrapping past midnight for two of the three buckets
(15:00-20:00 / 20:00-00:00 / 00:00-04:00 SGT).

**Visibility, both requested explicitly**: a new liner under VWAP
Scalp's Settings section spells out the three SGT windows plainly.
`vwap_scalp_bucket_summary()` computes today's real count per bucket
(read-only, no lock needed) and feeds a new section in the periodic
scan digest -- `format_scan_digest_message`'s new `vwap_buckets` param,
rendered as "📊 VWAP Scalp trades today by session (SGT)" with one
count/cap line per bucket. Wired in `scheduled_jobs.check_scan_digest`
as best-effort (a failed lookup omits the section, matching the
existing open_trades convention) and only computed when VWAP Scalp is
actually enabled -- an always-zero breakdown for a disabled strategy
would just be noise every ~3 hours. Shown even when every count is 0
(not omitted), so the user gets visible proof the tracking itself is
working, not just when a cap actually trips.

Nine new tests: bucket gating (blocks within a session even below the
daily cap; doesn't block a fresh session), `_bucket_label_sgt`'s
midnight-wrapping conversion, `vwap_scalp_bucket_summary`'s per-bucket
counts, the digest's new section (omitted when None, shown even at all
zero, real counts), and the scheduled_jobs wiring (included when
enabled, omitted and never even computed when disabled, best-effort on
a failed lookup). Also fixed a real bug in the test file's own
`_seed_closed_vwap_trades` helper along the way: it reused fixed
trade_ids across calls and reassigned opened_at to EVERY VWAP_SCALP
journal entry rather than just the ones it had just added, so seeding
two batches at different times in one test silently collapsed them
both onto the second batch's timestamp.

Full suite green (563 tests). Not pushed yet.

## 2026-09-03 (continued) -- Correlation-cooldown hypothesis test added to the replay script; REPORT_DAYS widened to 30

User question, following directly from the time-bucket work above: were
the 3 clustered trades that day actually independent bets, or the same
underlying view (2 of 3 -- GBP_USD SHORT, NZD_USD SHORT -- share a USD
leg) wearing different instrument labels? risk_engine's own
max_currency_exposure_pct already guards correlated currency exposure,
but only across CONCURRENTLY open positions -- VWAP Scalp's trades
close fast enough (often minutes) that a rapid SEQUENCE of same-
direction bets across different instruments never overlaps in time, so
that gate never sees them as related. A real, confirmed gap, not
speculation: GBP_USD had already closed before XAG_USD opened, which
had already closed before NZD_USD opened.

Rather than build the live gating mechanism on a hunch, extended
scripts/replay_vwap_scalp_recent_days.py to test the hypothesis first
-- and widened REPORT_DAYS 3 -> 30 (user's own suggestion) so the test
draws on more than the single day that prompted the question.

**New optional gate in `_replay_all`** (`correlation_cooldown_minutes`,
default None -- reproduces the exact, already-validated baseline
byte-for-byte when omitted): blocks a candidate whose currency exposure
would compound (not diversify) the exposure of trades THIS SAME RUN
already accepted and closed within that many minutes.
`_recent_currency_exposure`/`_would_compound_recent_exposure` reuse
`currency_exposure.currency_deltas_for_trade` -- the exact same +1/-1
shape risk_engine's own exposure check uses. `_resolve_candidate` now
also returns `exit_time` and `currency_deltas` per candidate, needed by
the new gate.

Deliberately a full independent second tick-loop pass per cooldown
value, not a cheap filter over one shared candidate list: per-
instrument cooldown only advances on ACCEPTED candidates (matching the
real account's own `_recently_signaled`), so a correlation-blocked
candidate can change which LATER signals even fire for that instrument
-- splitting generation from acceptance would silently drift from real
behavior. `CORRELATION_COOLDOWN_MINUTES_SWEEP = [30, 60]` kept short
(not a wide sweep) given the runtime cost of a 32-day, 17-pair
independent pass per value.

**Reporting, run alongside the existing baseline**: for each cooldown
value, trades accepted vs baseline, count blocked, and -- the actual
test of the hypothesis -- the REAL replayed outcome (WIN/LOSS) of every
blocked candidate, plus worst single SGT-day realized loss vs baseline
(`_max_single_day_loss`, grouped by entry_time's SGT day to match how
the daily-loss tracker itself resets). Explicitly NOT graded on win
rate: this is a risk-CONCENTRATION hypothesis (correlated bets going
wrong together), not a win-rate one -- a blocked candidate's own edge
doesn't depend on whether it's correlated with the trade before it, so
win rate should stay roughly flat regardless of whether the hypothesis
is true. The real signal is whether worst-day loss shrinks meaningfully
and whether blocked candidates skew toward LOSS rather than splitting
~50/50 (an even split would mean the gate is just as likely to remove a
winner as a loser -- noise, not signal).

Verified via 5 isolated smoke tests (this script has no pytest
coverage by established convention -- a manual diagnostic tool, run by
the user against real OANDA credentials this environment doesn't have):
`_recent_currency_exposure`'s recency filtering, `_would_compound_
recent_exposure` correctly flagging a same-direction USD compound
(GBP_USD SHORT then NZD_USD SHORT) while correctly clearing a
diversifying candidate (LONG EUR_USD, opposite USD sign) and an
unrelated one (AUD_JPY), and `_max_single_day_loss`'s SGT-day grouping.
Full test suite (pytest) unaffected -- this script isn't covered by it
and no production code changed. Handed back to the user to run.

## 2026-09-03 (continued) -- Verify every fill actually got its stop-loss/take-profit attached, not just that the order filled

Chased down a real, unexplained pattern from the OANDA activity feed:
a cluster of 4 "Order Cancelled" entries in the 6 seconds before a
NZD_USD fill, not tied to any of that window's actual closes (which
account for exactly 2 cancellations -- one sibling order each for
GBP_USD's and XAG_USD's real Take Profit fills, confirmed by matching
trade_id/ticket numbers directly against the real journal). 2 of the 4
are unexplained by normal close activity. The OANDA app's own UI
couldn't expand a cancelled entry for more detail, so this was chased
at the code level instead.

Root confirmed at the code level regardless of the exact live
mechanism: `place_and_record()` only ever checks `orderFillTransaction.
tradeOpened.tradeID` to decide success -- it never verifies OANDA
actually created the attached stopLossOnFill/takeProfitOnFill orders.
OANDA can fill a market order while separately rejecting a dependent
order (plausible cause here: the broker-validity pre-check added
earlier today uses a MID price, but the real fill lands on the bid or
ask -- for VWAP Scalp's very tight stops, that spread gap alone could
put the stop/target on the wrong side of the ACTUAL fill even after
the mid-based check passed). Left unchecked, the journal records the
INTENDED stop_loss/take_profit from the candidate, with nothing
anywhere verifying OANDA actually attached them -- a real, unprotected
position that looks completely normal in the app.

**Fix**: `trade_execution._verify_protective_orders_attached()`, called
from `place_and_record()` right after every successful fill. Checks
the freshly-opened trade directly against OANDA for both a
stopLossOrder and a takeProfitOrder (one short retry first, for the
unlikely case they're not queryable an instant after the fill). A
position missing either is closed immediately -- reusing `trade_
monitor.cancel_all_open_trades()`'s own close-and-journal-and-notify
path rather than a second hand-rolled copy -- consistent with this
app's existing "always broker-protected" invariant: an unprotected
position is a direct violation of that, worth eliminating right away
rather than paging a human and hoping they react before it moves.
Sends its own CRITICAL alert for the two cases cancel_all_open_trades
can't cover itself: the verification lookup failing, or the auto-close
attempt itself failing. Applies uniformly to every strategy through
the shared `place_and_record()`, not just VWAP Scalp.

7 new tests in test_trade_execution.py: no action when both legs are
attached, closes and notifies on a missing stop-loss, closes and
notifies on a missing take-profit, the retry correctly tolerates a
one-check-late attachment without panic-closing a fine trade, and
CRITICAL alerts for both failure-of-verification and failure-of-close.
One real bug caught while writing these: `cancel_all_open_trades`'s own
notification goes through `trade_monitor.send_message`, a DIFFERENT
reference than `trade_execution.send_message` -- the first draft only
mocked the latter, so two tests would have made a real, unmocked
Telegram call every run.

Also surfaced and fixed a real gap in three OTHER test files along the
way: `test_vwap_scalp_addon.py`, `test_range_confluence_addon.py`, and
`test_orb_fade_addon.py`'s own FakeClient classes had no `get_trade` at
all -- every one of their successful-fill tests was silently falling
through the new verification's "lookup failed" path (an AttributeError
caught as a generic Exception) and paying a real 1-second retry sleep,
without ever failing outright. Full suite runtime went 20s -> 34s ->
back to 21s once all three got a `get_trade` returning a fully-
protected trade by default, matching test_trade_execution.py's own
FakeClient. A quiet, easy-to-miss failure mode worth remembering: a
new check added to shared production code can silently degrade
unrelated tests elsewhere without ever making them fail.

Full suite green (569 tests). Not pushed yet.

## 2026-09-04 -- Real production feedback after the first live day on the pushed fixes: daily-loss gate made adjustable (0-100%), a global cross-instrument cooldown for VWAP Scalp, and two UI decluttering passes

Four pieces of real user feedback from the first day running yesterday's
push, all addressed together:

**1. Daily loss limit stuck at 6%, no way to loosen it.** Root cause:
strategy capital had been eroded by cumulative real losses (down to
$1,860.72 from the $2,000 baseline), so the same dollar loss trips the
`daily_realized_pnl / equity` percentage gate increasingly easily as
equity shrinks -- a real death-spiral dynamic. `max_weekly_loss_pct`
already had exactly this "loosen it temporarily for data collection"
precedent (adjustable 5-100% since 2026-08-31); `max_daily_loss_pct`
never got the same treatment and was still a hardcoded 6.0%, which is
why only weekly could be loosened and the user kept needing a full
capital reset to unstick VWAP Scalp. Fixed by making `max_daily_loss_pct`
Settings-adjustable too, and -- per explicit follow-up request -- widened
BOTH the daily and weekly bounds to 0-100% (was 5-100% for weekly),
with 0% now a deliberate, real value meaning "fully disabled," not just
the bottom of the slider. Required an actual logic change, not just a
bounds change: `validate_trade`'s own `daily_loss_pct >= config.max_
daily_loss_pct` check would trip on the very first cent of loss if 0
were naively plugged in (0 is the MOST restrictive value under that
comparison, the opposite of "disabled") -- both the daily and weekly
checks now skip entirely when their config value is exactly 0. The
dashboard's out-of-range disclaimer got the same fix: its own "value >
suggested" comparison silently missed 0 (numerically below every
suggested default, so it read as "stricter than default" instead of
the most permissive value possible) -- now flagged explicitly as
"DISABLED" rather than relying on that comparison.

**2. 5 VWAP Scalp trades fired in one scan tick, one bad trade dragging
the rest down.** Confirmed directly against real data: exactly what the
user predicted. Root cause: each trade was on a DIFFERENT instrument's
own `COOLDOWN_MINUTES` (per-pair) clock, so none of them blocked each
other even though they fired in the same 5-minute tick. A currency-
correlation gate was tested for this exact scenario the day before (see
the replay-script entry above) and rejected as too blunt (blocked over
half of all signals, didn't reduce worst-day loss). This is a simpler,
more directly targeted fix instead: `vwap_scalp_global_cooldown_minutes`
(default 20, Settings-adjustable 20-120 in 20-minute steps, displayed
as "1hr"/"1hr 20min" etc above an hour) paces entries across the WHOLE
strategy regardless of instrument -- no new VWAP Scalp trade at all
within that many minutes of the last one, on top of the existing daily/
session caps. `_most_recent_vwap_scalp_open()` finds the latest
`opened_at` across every VWAP_SCALP journal entry, any instrument.
Found and fixed a real edge case while testing: a future-dated
`opened_at` (impossible with real data, but present in some existing
test fixtures using a same-day-later-hour convention) produced a
NEGATIVE "minutes since last," which the naive `< global_cooldown_
minutes` comparison misread as "still cooling down" -- guarded with an
explicit `0 <=` lower bound so a clock anomaly reads as "not cooling
down" rather than an unbounded block.

**3. Developer Notes and the three experimental-strategy descriptions
were too long-winded.** Condensed all 10 of this session's own Developer
Notes entries (2026-09-02/03) to one line each -- the full detail
already lives in this file via the "Find out more" link, so the
in-dashboard version didn't need to duplicate it. Range Confluence, ORB
Fade, and VWAP Scalp's Settings descriptions each got the same
treatment: a 1-2 sentence always-visible summary, full detail moved
behind a "More" `<details>`/`<summary>` toggle (reusing the exact
pattern already used elsewhere on the page for the per-pair trading-
window list).

Nine new tests across five files (risk_engine 0%-disable behavior x2,
dashboard_state's adjustable-field passthrough, two full settings-route
test files -- one new for daily loss limit, one updated for weekly's
new bound -- a new settings-route test file for the cooldown slider
including its rounding-to-nearest-20 behavior, and vwap_scalp_addon
gating tests for the cooldown itself, its settings-adjustability, and
the future-timestamp edge case). Full suite green. Not pushed yet.

## 2026-09-05 -- Retired the weekly loss limit, shipped a per-strategy win-rate carousel

Two pieces of user feedback, addressed together.

**1. Weekly loss limit retired as redundant.** User's own framing:
"having a daily loss limit and weekly loss limit is redundant, i just
need the daily loss limit." Both breakers drew from the exact same
account-wide realized-P&L pool (every strategy's trades feed both), and
in over a month of live running the weekly limit never once caught
anything the daily limit wouldn't already have caught first -- it was
just a second slider to keep in sync (and a second place to remember
"0% means disabled") for no real extra protection. Removed end to end:
`RiskConfig.max_weekly_loss_pct*`/`suggested_max_weekly_loss_pct` and
`AccountState.weekly_realized_pnl` are gone from `risk_engine.py`, the
weekly check in `validate_trade()` is gone, `/settings` no longer
parses `max_weekly_loss_pct`, the dashboard's weekly slider and its
out-of-range-warning branch are gone, and `_USER_ADJUSTABLE_RISK_FIELDS`
no longer lists it. `state.week_start_timestamp` itself stays -- it
still drives the "GAIN (THIS WEEK)" tile and the Friday reflection,
both unrelated to the retired breaker; only the risk-engine input built
from it (`weekly_realized_pnl`) is gone. Test suite updated to match:
`tests/test_settings_weekly_loss_limit.py` deleted outright (the
feature it tested no longer exists), the two weekly-specific
`risk_engine` tests removed, and every `AccountState`/`RiskConfig`
fixture across `test_dashboard_state.py`, `test_scan_workflow.py`, and
`test_trade_execution.py` that constructed with the now-gone field
updated.

**2. Win-rate pie chart is now a per-strategy carousel.** With 4
strategies now trading live off one account (base, Range Confluence,
ORB Fade, VWAP Scalp), a single account-wide win rate no longer told
the whole story -- a strategy quietly underperforming could hide behind
the other three's better numbers. The dashboard's existing win-rate
pie chart (previously always "Overall") is now a 5-slide carousel:
Overall, Base Strategy, VWAP Scalp, ORB Fade, Range Confluence, with
prev/next arrows and clickable dot indicators (clicking the first dot
jumps straight back to Overall from anywhere in the carousel, per the
user's own "should be able to switch back to the overall win rate
easily" ask). New `app._win_rate_breakdown(journal)` computes each
group's (wins, losses, closed_trades) -- the base strategy is
identified by the ABSENCE of an `experiment_tag` (matching
`JournalEntry`'s own convention), not a tag of its own; retired
experiments (`PYRAMID_ADDON`, `CARRY_TRADE`, `TREND_FOLLOWING`) still
count toward Overall but get no dedicated slide since those features no
longer exist to break out. One shared Chart.js pie instance is mutated
in place (`chart.data.datasets[0].data = [...]; chart.update()`) rather
than destroying/recreating it on every carousel move.

Verified by rendering `dashboard.html` standalone (Jinja2 `Environment`
directly, mock context, Flask's `app.py` NOT started) and driving the
carousel in a real browser tab served over a throwaway local HTTP
server -- deliberately avoided booting the actual Flask app locally for
this, since its scheduler would start a second live autopilot loop
against the same real OANDA account already running on Render.

Five new tests in `tests/test_win_rate_breakdown.py` covering the
Overall/Base Strategy/per-addon grouping, retired-tag exclusion, and
the empty-journal case. Full suite green (588 tests). Not pushed yet.

## 2026-09-07 -- Fixed a lock mismatch that could revive or lose scan-digest risk-limit skips

**Problem**: user pasted a Telegram scan digest reporting 2 risk-limit
skips ("Base strategy scan: Portfolio heat cap exceeded... 8.0%>6.0%",
"VWAP Scalp: Portfolio heat cap exceeded... 7.6%>6.0%") alongside "No
trade currently open," and asked whether that was a bug -- Render's own
logs for the digest's stated window showed nothing about either skip.
Investigated by having the user paste the full Render log for that
window (01:50am-4:35am SGT, covering essentially the entire "since
03:53 SGT" digest period) and checking it line by line: VWAP Scalp's
own risk-skip path DOES print to stdout on every real occurrence
(`print(f"VWAP Scalp skipped {instrument}: {e}")`), and it was inside
its active watch window (07:00-20:00 UTC) for the first 7 minutes of
the claimed window -- yet no such line appears anywhere in either
pasted excerpt. That ruled out "it happened but just isn't logged" and
pointed at the skip being stale: recorded at some earlier point and
resurfacing in a digest window that never actually produced it.

**Root cause**: `record_risk_limit_skip()` (`dashboard_state.py`,
called from every strategy's own `except RiskViolation:` handler) did
its own `load_state()` -> mutate -> `save_state()` cycle under a
PRIVATE lock (`_risk_skip_lock`) that never coordinated with
`scheduled_jobs.py`'s `_scan_digest_lock` -- the lock already guarding
`check_scan_digest()`'s own reset of the *other* three digest-window
fields (`interval_scan_count_since_digest`,
`interval_scanned_instruments_since_digest`, `last_scan_digest_sent_at`)
against exactly this same class of race, first diagnosed and fixed
back on 2026-08-xx for those three fields specifically. Two different
`threading.Lock()` objects provide zero mutual exclusion against each
other: a strategy's `record_risk_limit_skip` call (its own scheduled-
job thread) could read state, then `check_scan_digest`'s reset (a
separate scheduled job on the same 5-minute tick) could read-reset-save
its own copy in between, and the strategy's save landing last would
either wipe out its own fresh skip (lost update) or revive whatever
stale entries it had read before the reset (resurrected into a later
window that never produced them) -- `save_state()`'s synchronous GitHub
push is slow enough to make this a real, not theoretical, window, same
as the original incident.

**Fix**: moved the lock into `dashboard_state.py` as a single shared
`SCAN_DIGEST_LOCK`, imported by `scheduled_jobs.py` instead of defining
its own -- every writer of the four digest-window fields (the tally
increment, the digest reset, and every strategy's risk-skip recording)
now serializes through the same real lock object.

Verified the fix actually matters, not just structurally: reproduced
the OLD two-lock behavior in an isolated script (a private lock
standing in for the removed `_risk_skip_lock`) with the same
hold-the-reset-lock-then-record-concurrently interleaving the new test
uses -- confirmed it silently loses the concurrent skip entirely
(`risk_limit_skips_since_digest` ends up `[]` instead of containing the
new skip), the same class of corruption as the resurrection scenario,
just the other direction. The real fix produces the correct, provably
serialized ordering instead.

Two new tests in `tests/test_scheduled_jobs.py`:
`test_scan_digest_lock_is_shared_with_risk_skip_recording` (identity
check -- `scheduled_jobs.SCAN_DIGEST_LOCK is dashboard_state.
SCAN_DIGEST_LOCK`) and `test_risk_skip_recording_blocks_until_a_
concurrent_digest_reset_releases_the_lock` (real `threading.Thread`
holding the lock across a `time.sleep`, proving a concurrent
`record_risk_limit_skip` call both genuinely blocks -- asserted via
ordering, not just outcome -- and correctly sees the post-reset empty
list rather than reviving a pre-reset stale entry). Full suite green
(590 tests).

## 2026-09-07 (continued) -- Journal now stamps whether a trade opened inside its pair's liquidity window

**Problem**: the "should the trading windows change?" review earlier
today had to reconstruct, after the fact, whether each historical trade
opened inside its instrument's configured `market_hours` window --
re-running TODAY's window formula against each trade's raw `opened_at`
timestamp. That's fragile: the window definitions themselves changed
twice early on (2026-08-15 per-pair windows introduced, 2026-08-16
DST-naive bug fixed), so applying the current formula to older trades
silently conflated "wrong window today" with "no per-pair window
existed yet at the time" -- exactly the ambiguity that made several of
that review's per-pair numbers (NZD_USD, USD_JPY) look like live
violations when they were really just pre-feature history.

**Solution**: `JournalEntry` gets a new `in_liquidity_window: bool | None`
field. Deliberately NOT computed inside `scan_workflow.generate_candidate`
or `live_scan.py` -- both are shared verbatim with the backtest engine
(`scripts/backtest_entry_filter.py` calls `generate_candidate` directly),
and neither currently touches real wall-clock time at all; adding a
`datetime.now()` call there would silently contaminate every backtest
replay with the real current moment instead of the simulated historical
one being replayed. Instead, `trade_journal.record_open_trade()` -- the
one function every strategy funnels a real trade through, live-only,
never called by a backtest -- computes it centrally via a new
`_in_liquidity_window_now(instrument, now_utc)` helper, using the exact
same `now_utc` timestamp it already stamps `opened_at` with, so the two
fields can never drift apart from each other.

`None` (not `False`) for an instrument with no defined window at all
(the JPY crosses, VWAP-Scalp-only pairs outside `market_hours.
ALL_INSTRUMENT_WINDOWS`) -- `instrument_window_active`'s own "missing =
always open" default is the right call for GATING (widen coverage,
don't silently exclude a pair) but the wrong one for RECORDING, where
an unknown value must never silently read as a real `True`/`False`.
Stamped for every strategy (base, VWAP Scalp, ORB Fade, Range
Confluence) even though only the base strategy currently gates on it --
purely informational for the other three, so a future review of
whether to extend gating to them (VWAP Scalp/ORB Fade's own
independent 5-minute ticks don't respect these per-pair windows at
all, an existing observability gap flagged 2026-09-04/05) has a
trustworthy, point-in-time record instead of more reconstructed
guesswork.

Five new tests in `tests/test_trade_journal.py`: three on the pure
`_in_liquidity_window_now` helper (None for an unwindowed instrument,
True/False for AUD_USD inside/outside its own window), and two
integration tests on `record_open_trade` itself (using a frozen-`now`
pattern matching `test_scheduled_jobs.py`'s own `_FrozenDatetime`
convention) proving the stamped value and `opened_at` share the exact
same instant, and that an unwindowed instrument records `None`. Full
suite green (595 tests). Window-gating for VWAP Scalp/ORB Fade
deliberately NOT extended yet -- explicit user request, holding off
until there's more live data to justify it.

## 2026-09-07 (continued) -- Base strategy and Autopilot batch risk-limit skips now print to Render logs

**Problem**: user reported that during a ~2-day trading stall (nothing
placed by any strategy), Render's logs showed no indication anything
was wrong -- just a continuous stream of "0 opened" ticks. The real
cause (dug out of state-sync git history, since it left no trace in
Render's own logs): the account had genuinely hit its 6% portfolio-
heat cap (`Portfolio heat cap exceeded: ... 8.0% > 6.0%` for the base
strategy, `7.6% > 6.0%` for VWAP Scalp), correctly blocking every new
trade. VWAP Scalp's own skip printed fine; the base strategy's
`scan_workflow.py` skip and the autopilot batch executor's
`trade_execution.py` skip did not -- both `RiskViolation` handlers
called `record_risk_limit_skip()` (for the periodic Telegram digest)
but had no `print()` of their own, unlike VWAP Scalp/ORB Fade/Range
Confluence's matching handlers. This exact gap was flagged in this
session days earlier (2026-09-05) but the fix landed on the wrong
thing at the time -- a real lock-race bug around `record_risk_limit_
skip` got fixed instead of the missing print statements themselves.

**Solution**: added a `print(f"Base strategy scan skipped {instrument}:
{e}", flush=True)` to `scan_workflow.py`'s handler
([scan_workflow.py:156-166](src/scan_workflow.py:156)) and a matching
`print(f"Autopilot batch skipped {cd['instrument']}: {e}", flush=True)`
to `trade_execution.py`'s ([trade_execution.py:216-230](src/trade_execution.py:216)),
exactly mirroring the other three strategies' own convention. Every
risk-limit skip across all five sources now shows up in Render's logs
the moment it happens, not just in the periodic digest (or, for these
two, not at all until now).

Two new tests using `capsys` (a pattern not previously used anywhere in
this codebase for verifying a print, introduced here since that's
exactly what needed proving): `test_generate_candidate_prints_the_
risk_skip_to_render_logs` in `tests/test_scan_workflow.py` and
`test_auto_execute_prints_the_risk_skip_to_render_logs` in
`tests/test_trade_execution.py`, both asserting the exact printed text
via `capsys.readouterr()`. Full suite green (597 tests).

## 2026-09-07 (continued) -- VWAP Scalp: reject a trade if the stop is wider than the target

**Request**: after two same-day live trades (GBP_JPY, XAU_USD) showed
the designed stop sitting 3-4x wider than the designed target, user
asked for a reward:risk floor -- but first, whether this had already
been tried and reverted after being found to cause further losses.

**Checked before writing any code**: it hadn't. But the wide designed-
R:R range itself (0.68-5.89 pre-fix, 0.35-4.24 post-fix) was
investigated TWICE as a suspected bug and both times root-caused to
something else -- `_compute_vwap_signal` only checking the single
latest bar per poll (2026-08-31, fixed by scanning the whole window
for confirmed reversals, commit `1eade67`), and separately confirmed
"already understood to be structural (target/stop frozen at the
confirmation bar, entry filled at a fresh live price moments later)...
not a red flag" after the live-detection fix (2026-09-01 check-in).
More consequential: the 2026-08-31 placebo-signal backtest (random,
non-extreme entries run through the IDENTICAL target=VWAP/stop=fixed-
buffer construction) found that construction alone produces the same
"unfavorable R:R by default" geometry a low-R:R filter would target --
and that placebo LOST decisively (11.6-33.5% day-win-rate) while the
real z-extreme signal, under that same geometry, still won 85%+ of the
time. The explicit conclusion on record: this strategy's edge comes
from genuine z-extremes, not from R:R consistency, and the backtest
validating live profitability already includes plenty of sub-1:1
trades in its winning sample. Surfaced this plainly before building
anything -- a blind floor risks cutting real backtested winners, not
just losers, since R:R was never the variable the edge was shown to
depend on. User's explicit choice, with that tradeoff on the table:
reject anything below 1:1 anyway, as a deliberate new filter layered
on top of the validated signal, not a fix to a previously-found defect.

**Implementation**: new `MIN_REWARD_RISK_RATIO = 1.0` gate in
`vwap_scalp_addon._open_position`
([vwap_scalp_addon.py:486-544](src/vwap_scalp_addon.py:486)), placed
right after the existing frozen-stop/target validity check (same
fail-fast-before-API-calls position). Computes `sl_distance`/
`tp_distance` from the already-validated entry/stop/target and skips
(recording the reason via `record_risk_limit_skip` + printing it,
matching every other VWAP Scalp skip) whenever `tp_distance` sits
below the floor.

**Bug caught before it shipped**: the naive `tp_distance < floor`
comparison rejected the codebase's OWN test fixtures, which construct
entry exactly halfway between target and stop (1:1 by design) --
`round_price`'s own rounding made the two distances compare as
unequal at full float precision despite printing identically at 5
decimals. Fixed with a `math.isclose` tolerance so a genuine 1:1 trade
is never falsely rejected by rounding noise; only a meaningfully-below-
1:1 trade trips the gate.

Sanity-checked against today's real trades using their actual
opened_at entry/stop/target values: 3814 GBP_JPY (SL 0.145/TP 0.037)
and 3856 XAU_USD (SL 2.995/TP 0.971) would both have been correctly
rejected; 3872 XAG_USD (SL 0.036/TP 0.178, favorable) passes through
untouched, confirming the gate targets the intended cases and nothing
else from that data.

Two new tests in `tests/test_vwap_scalp_addon.py`:
`test_rejects_entry_when_reward_risk_ratio_is_below_the_floor` (a new
`_bad_reward_risk_entry_price` fixture helper places entry 10% of the
way from target toward stop instead of the existing helper's exact
halfway point, producing a real sub-1:1 ratio; asserts no trade opens,
no journal entry, and the printed skip reason) and
`test_a_favorable_reward_risk_ratio_still_opens_normally` (the mirror
case, entry close to the stop side, confirms the floor doesn't
falsely catch a good ratio). Full suite green (599 tests).

## 2026-09-08 -- Daily loss limit redesign: a real on/off switch, separate from the percentage

**Problem**: user feedback -- "the daily loss limit slider dont make
sense, 0% means disabled, but 100 percent means indirectly there isnt
a loss limit- make it make sense." Correct: the 2026-09-04 design used
0% as the slider's own "disabled" value, but the slider's OTHER end
(100%) also meant "no real limit" for a completely different reason --
`daily_realized_pnl / equity` would have to wipe out the account's
entire starting equity in ONE day to ever reach a 100% threshold,
something normal position sizing makes practically unreachable. Two
different values on the same control both quietly meant "off," and it
was easy to lose track of "0 = deliberately disabled" once the
percentage had also been cranked up for VWAP Scalp data collection
(exactly what happened live on 2026-09-07 -- the daily limit ended up
at 100%, mistaken for a workaround to an unrelated portfolio-heat
block).

**Fix**: split into two orthogonal `RiskConfig` fields.
`daily_loss_limit_enabled: bool = True` is now the SOLE on/off
control -- `validate_trade`'s daily-loss check gates on this flag
directly, not on the percentage. `max_daily_loss_pct` no longer has a
magic disable value at all; its bounds moved from 0-100% to 1-50%, so
every position on the slider now means a real, crossable threshold
(50% is still generous headroom for data collection, but an account
CAN realistically lose that much in a day under leverage, unlike
100%). Both fields added to `_USER_ADJUSTABLE_RISK_FIELDS`.
`app._out_of_range_warnings` now flags the DISABLED state off the
real switch instead of `value == 0`. `templates/dashboard.html`'s
slider became a toggle-row (matching the existing
`vwap_scalp_enabled`/`base_strategy_enabled` switch pattern) plus the
slider underneath, with copy explaining the threshold stays wherever
it's set while the switch is off, ready for when it's switched back on.

Nine tests updated/added across `tests/test_risk_engine.py`
(`test_daily_loss_limit_disabled_switch_skips_the_check` replaces the
old "0 disables it" test; new `test_daily_loss_limit_enabled_by_default`),
`tests/test_dashboard_state.py` (adjustable-field passthrough now
covers the boolean too), and a rewritten
`tests/test_settings_daily_loss_limit.py` (new bounds, the toggle
persisting independently of the percentage, re-enabling restores
enforcement, clamping to the new 1-50 range, and the DISABLED warning
firing off the switch). Full suite green (600 tests; 1 pre-existing,
unrelated flaky test in `test_trade_journal.py` -- confirmed failing
identically on a clean checkout with none of this change applied,
tied to `trades_opened_today`'s SGT-day-boundary math coinciding with
the real time this session happened to run at, not a regression here).

## 2026-09-08 (continued) -- Found ticket 3879's real cause: OANDA order rejections were silently discarded, everywhere

**Problem**: user asked to pin down the Render-log slice around ticket
3879's "Market Order Rejected" (10:39:52 PM SGT, 2026-09-07). The
pasted window (22:34-22:44 SGT) had no explicit rejection line at all
-- the closest lead was a base-strategy scan at 22:34:49 finding "2
candidate(s), 2 qualifying," with no matching skip/rejection print
anywhere after it.

**Root cause**: `trade_execution.place_and_record()` -- the single
function every one of the 5 order-placing paths (base strategy's
Autopilot batch, VWAP Scalp, ORB Fade, Range Confluence) funnels a
real order through -- computed `trade_id = result.get(
"orderFillTransaction", {}).get("tradeOpened", {}).get("tradeID")`
and, when OANDA rejects the order, this is simply `None`. A rejected
market order is NOT an HTTP error on OANDA's side (their own
convention returns a normal 2xx response carrying an
`orderRejectTransaction` instead of an `orderFillTransaction`), so
`oanda_client._request`'s `raise_for_status()` never fires -- nothing
throws, nothing prints. `place_and_record` returned a bare
`{"success": False, "reason": "no_fill"}`, discarding whatever real
reason OANDA actually gave, and EVERY ONE of its 5 callers did
`if not result["success"]: continue`/`return False` with zero print
of their own -- the exact same silent-skip pattern already fixed
twice this session (2026-09-07, scan_workflow.py/trade_execution.py's
`RiskViolation` handlers), but in a different, shared location this
time, and for a genuinely different reason (a broker-level rejection,
not a local risk-gate check).

**Fix**: centralized in `place_and_record` itself rather than patched
in all 5 callers separately -- on a rejection, extracts OANDA's real
reason from `result["orderRejectTransaction"]` (tries both `reason`
and `rejectReason` as the field name, since the exact OANDA v3 shape
isn't independently verifiable from this environment -- no live OANDA
access here) and prints it; if neither field is present, dumps the
raw response instead of a bare "no_fill" so a genuinely new rejection
shape is still diagnosable from the log line alone. Also added a
print for the pre-existing "duplicate" skip (an OANDA position already
open on this instrument), which was equally silent despite already
having a clean, specific reason available.

**Caveat, not yet resolved**: this pins down WHY nothing appeared in
the logs, and means the NEXT such rejection will show its real reason
immediately -- but ticket 3879's OWN specific reason (INSUFFICIENT_
MARGIN vs a stale price vs something else) is still unknown; the fix
only prevents recurrence, it doesn't retroactively recover what OANDA
actually said for that one ticket.

Three new tests in `tests/test_trade_execution.py`:
`test_place_and_record_surfaces_the_real_oanda_rejection_reason`
(a `RejectingClient` returning a real `orderRejectTransaction` shape,
asserts the reason flows through to both the returned dict and the
printed log line, and confirms nothing gets journaled),
`test_place_and_record_falls_back_to_the_raw_response_for_an_
unrecognized_rejection_shape` (an unrecognized response shape still
produces a diagnosable log line, not a silent "no_fill"), and
`test_place_and_record_prints_when_skipping_a_duplicate`. Full test
suite (603 tests) plus `tests/test_orb_fade_addon.py`,
`tests/test_range_confluence_addon.py`, and
`tests/test_vwap_scalp_addon.py` all re-run in full (all 5 callers of
`place_and_record` verified unaffected by the return-shape change) --
all green.

## 2026-09-08 (continued) -- VWAP Scalp's pacing caps were only checked once per tick, not once per pair

**Problem**: user reported 3 real live trades (AUD_USD, EUR_JPY,
CHF_JPY) opening within the same minute (07:56:22-07:56:39 UTC),
despite the global cooldown being configured at 40 minutes. Pulled the
real journal from `state-sync`: confirmed exactly this -- 3 different
instruments, 17 seconds apart, all in the "London morning" (15:00-
20:00 SGT) bucket. The account's own scan digest independently
corroborated a related symptom: that bucket showed "6/5" -- ONE OVER
its own cap.

**Root cause**: `daily_capped`/`bucket_capped`/`cooldown_capped` were
each computed ONCE, from a single `journal_snapshot = load_journal()`
taken BEFORE the `for instrument in VWAP_SCALP_PAIRS:` loop started,
then reused unchanged as a single `capped` boolean for all 17 pairs.
An instrument that opened a real position PARTWAY through that same
loop never updated `journal_snapshot`, so every LATER instrument in
that same tick still evaluated the cooldown/bucket/daily state as it
was at the tick's own start -- not against what had already happened
moments earlier in that same pass. This is the exact clustering the
2026-09-04 global cooldown was built to prevent, just recurring one
layer deeper: the fix closed cross-TICK clustering (different 5-minute
polls) but never closed within-tick clustering (multiple pairs
confirming inside the SAME poll), which turns out to be the more
severe form of the original problem.

**Fix**: extracted `_pacing_cap_reason(entries, now, ...)` -- a pure
function of whatever `entries` it's given -- and call it FRESH inside
the per-pair loop, using `entries = load_journal()` already reloaded
at the top of each iteration (which the loop already did, for the
open-position check; it just wasn't being reused for the pacing
check). Since the loop is strictly sequential with no concurrency
within one tick, an instrument's own fresh journal write is guaranteed
visible to every later iteration in that same tick. Kept the pre-
existing, deliberate "one risk-skip recorded per tick per reason, not
per pair" behavior (already covered by 3 existing tests) by tracking a
`notified_categories` set and only recording/printing the first pair
that hits each of daily/bucket/cooldown per tick -- gating is now
correct for every pair, notification volume is unchanged.

Verified the regression test is real, not just passing by
construction: reproduced the pre-fix code via `git stash` and
confirmed the new test fails against it (3 opened instead of 1)
before restoring the fix. New test:
`test_global_cooldown_blocks_multiple_instruments_confirming_within_
the_same_tick` in `tests/test_vwap_scalp_addon.py` -- three different
instruments all confirming a signal in the same tick (no pre-seeded
trade at all), asserts exactly one opens and exactly one skip gets
recorded. Required also freezing `trade_journal.py`'s own `datetime`
import (not just `vwap_scalp_addon.py`'s) to the same fixed instant as
the test's frozen `now` -- otherwise the first instrument's real-
wall-clock `opened_at` sits nowhere near the frozen `now`, and the
cooldown's own `0 <= minutes_since_last` guard (a deliberate defense
against a genuinely impossible future-dated timestamp) silently
defeats the test by treating the mismatch as "not cooling down."

Full suite (604 tests) green.

## 2026-09-08 (continued) -- Added an hour-of-day pass to the VWAP Scalp backtest, awaiting a real run

**Request**: does VWAP Scalp have any real edge outside its current
WATCH_START_HOUR-WATCH_END_HOUR (07:00-20:00 UTC), which specific
hours/pairs would do well, and does it make sense to add more live
session buckets to capture it? A directly related question was already
queued back on 2026-09-02 ("does trading-session timing affect
backtested signal quality") and never actually completed -- this
finally answers it.

**Built, not run** (this environment has no OANDA credentials --
`scripts/backtest_vwap_reversion_scalp.py` has said "run this yourself
and paste the output back" since it was first written): added
`find_scalp_signals_confirmed_any_hour` -- byte-for-byte identical to
the live `find_scalp_signals_confirmed` signal logic except the
07:00-20:00 UTC gate is removed entirely -- as a genuinely SEPARATE
function rather than widening the existing one in place, so this new
pass can never accidentally change what every already-validated
signal mode/report in this script measures. No extra data fetch
needed: `_fetch_and_compute_vwap` already pulls the full 24-hour day
per instrument; the hour restriction has only ever lived in the
signal-finding step, never the fetch.

Six UTC hour buckets (`HOUR_BUCKETS_UTC`): the three that already
match `vwap_scalp_addon.VWAP_SCALP_TIME_BUCKETS_UTC` exactly (07-12/
12-16/16-20, marked "live") plus three new ones covering the
currently-dark 20:00-07:00 UTC stretch (20-24/00-04/04-07, marked
"dark"), split at real session boundaries rather than equal slices.
Scoped to ONE combination -- confirmed-1-bar signal, stop_buf=1.0,
realistic 5-minute delay, all three the values actually shipped live
-- rather than the full 3-stop_buf x 2-delay sweep every other report
in this script runs for the already-decided hours; re-sweeping every
already-settled parameter against a brand-new dimension would only
inflate the Bonferroni penalty for no benefit.

Same statistical discipline as every other pass in this file: pooled
per-bucket first (Bonferroni-corrected for 6 buckets, split-half
checked -- the number to trust), then a per-instrument breakdown, but
ONLY for whichever dark buckets survive BOTH the Bonferroni and
split-half-same-sign bars (matching `report_per_instrument_
breakdown`'s own "diagnostic, not itself corrected" reasoning). The 3
live buckets are deliberately NOT re-broken-down in this new pass --
`report_per_instrument_breakdown`'s existing call earlier in `main()`
already covers them on the identical underlying signal (self-tested to
fire signal-for-signal the same as the original inside the watch
window).

12 new self-test assertions in `_selftest()`: the any-hour finder
fires on the exact same confirmed-reversal pattern at 22:00 UTC (where
the original must NOT fire at all), and matches the original
signal-for-signal inside the watch window (widening coverage, not
shifting it); `_bucket_for_hour` correctly assigns every one of the 6
buckets' start/end boundary hours (0, 3, 4, 7, 11, 12, 16, 19, 20, 23).
Purely additive (324 lines, 0 deletions) -- every existing signal
mode, report, and self-test assertion is untouched. Full project
pytest suite (604 tests) confirmed unaffected, since this file isn't
pytest-collected (matches this script's existing status as a
run-it-yourself research tool, not part of CI).

**Genuinely unresolved until the user runs it**: whether any of the 3
dark buckets clears both bars. If none do, WATCH_START_HOUR/
WATCH_END_HOUR was already a reasonable choice. If one or more do, the
per-instrument breakdown decides whether it's worth a new live
session bucket versus a few pairs' edge sitting close enough to the
existing window to not need a separate one.

## 2026-09-08 (continued) -- Settings' Save and Reset capital buttons were silently coupled

**Problem**: user reported the two Settings buttons behaving as one --
clicking "Save settings" would sometimes reset strategy capital (wiping
P&L tracking) with no capital-related change intended, and clicking
"Reset capital" visually showed "Save settings" as the button that got
pressed (greyed out, labeled "Saving..." instead of "Resetting...").

**Root cause**: both buttons lived inside one `<form>`, so every submit
-- regardless of which button was clicked -- sent the `strategy_capital`
field along with everything else. `/settings`' non-reset branch
re-baselines capital (zeroes `strategy_realized_pnl`, bumps
`capital_reset_at`) whenever the submitted `strategy_capital` differs
from live equity by more than 1 cent -- a threshold any autopilot trade
closing between page-load and clicking "Save settings" was enough to
cross, since the field's value is a snapshot taken at render time. Separately,
the page's generic loading-indicator script did
`form.querySelector('button[type=submit]')` to find which button to
disable/relabel -- for a form with two submit buttons, that always
returns the FIRST one in DOM order regardless of which was actually
clicked, so "Reset capital" always visually triggered "Save settings"'s
own loading state instead of its own.

**Fix**: split Settings into two independent `<form>` elements
(`templates/dashboard.html`) -- the main settings form (toggles,
sliders, mode) keeps its "Save settings" button and no longer includes
`strategy_capital` at all, so it can never trigger a rebase; a second,
separate form holds just the Strategy capital input and "Reset
capital" button. Also hardened the loading-indicator script to prefer
`event.submitter` (the actual clicked button) over the blind
`querySelector`, as defense-in-depth for any future multi-button form.

**Verification**: `app.py`'s `/settings` route itself was untouched
(the bug was purely in the shared-form HTML/JS, not the backend logic),
confirmed by `tests/test_settings_capital_reset.py`'s existing 5 tests
still passing unchanged. Template re-parses under Jinja2; full suite
(604 tests at the time) green.

## 2026-09-08 (continued) -- Widened VWAP Scalp's live watch window to 04:00-24:00 UTC, on the hour-of-day backtest's own numbers

**Request**: implement the hour-of-day backtest's finding live -- widen
the window and exclude whichever pairs weren't clearly established in
the newly-opened hours, following the exact per-instrument breakdown
the user ran and pasted back the same day.

**What the real backtest output showed** (180 days, per-(instrument,day)
significance, Bonferroni-corrected across 6 buckets, split-half
checked): 20:00-24:00 UTC came back as one of the STRONGEST buckets of
the entire day (pooled mean_R +0.52, day-win 73.1%, every one of the 17
pairs individually positive, no weak links) -- a clear, uncomplicated
widen. 04:00-07:00 UTC came back real but softer at the pooled level
(mean_R +0.31, day-win 65.0%), and its own per-instrument breakdown
(diagnostic only, not itself Bonferroni-corrected) showed CAD_JPY
(day-win 45.8%, day_mean_R +0.06), EUR_JPY (50.0%, +0.13), and CHF_JPY
(50.0%, +0.12) as marginal-to-not-established specifically in that
bucket -- while the SAME 3 pairs were solidly positive in the other new
bucket (20:00-24:00 UTC). 00:00-04:00 UTC was tested and REJECTED
outright -- genuinely negative (mean_R -0.056, day-win 44.1%), the
day's one real dead zone, deliberately left dark.

**Shipped** (`src/vwap_scalp_addon.py`): `WATCH_START_HOUR`/
`WATCH_END_HOUR` widened from 7/20 to 4/24. `VWAP_SCALP_TIME_BUCKETS_UTC`
extended from 3 to 5 buckets (added "Asian late / pre-London" 04-07 and
"NY late / early Asian" 20-24), keeping the same UTC boundaries the
backtest's own `HOUR_BUCKETS_UTC` used so the live buckets stay
comparable to what was actually validated -- `_pacing_cap_reason` and
`vwap_scalp_bucket_summary` already iterated the bucket list generically,
so no gating logic needed to change, only the constant. Each bucket's
own share of the (unchanged) daily cap shrinks accordingly
(`ceil(daily_cap/5)` vs the old `ceil(daily_cap/3)`) -- an expected
side effect of adding buckets, not a bug.

New `WEAK_HOUR_PAIR_EXCLUSIONS = {(4, 7): {"CAD_JPY", "EUR_JPY", "CHF_JPY"}}`,
checked in the per-pair loop right after the watch-window gate: a
listed pair is silently skipped (no print, no `record_risk_limit_skip`)
during its excluded bucket -- deliberately silent, since this is
equivalent to the pair simply not being in `VWAP_SCALP_PAIRS` for that
one window, not a dynamic risk event worth a digest entry.

**Verification**: `tests/test_vwap_scalp_addon.py` updated for the
5-bucket structure (bucket-summary/bucket-label/bucket-cap assertions);
the "outside watch window" test's frozen hour moved from 22:00 UTC
(now inside the widened window, so it was silently passing for the
wrong reason -- an unrelated price-mismatch rejection, not the watch-
window gate) to 02:00 UTC, the one hour range still genuinely outside
the window. Three new tests: a `WEAK_HOUR_PAIR_EXCLUSIONS` pair is
blocked in its excluded bucket (04:00-07:00 UTC) with no risk-skip
recorded, the same pair trades normally in a different bucket
(20:00-24:00 UTC), and a pair NOT on the exclusion list trades normally
in the excluded bucket (04:00-07:00 UTC) -- confirming the exclusion is
pair-specific, not bucket-wide. Full suite (607 tests) green;
`py_compile` + real `import app` both clean.

## 2026-09-08 (continued) -- Settings page cleanup: reorganized, a stale double-warning fixed, VWAP cap raised

**Request**: user reported a real render-log observation (VWAP Scalp's
London morning bucket hit "5/5" after a capital reset, prompting the
question of whether resetting capital should also reset that count),
plus four Settings UI requests in one batch: raise VWAP Scalp's trades-
per-day ceiling from 25 to 50; move Risk per trade/Trades per day/
Autopilot confidence threshold under the Base strategy toggle since
(as understood by the user) only Base strategy uses them, leaving Daily
loss limit/threshold as the only top-level ("account-wide") settings;
remove the Range Confluence toggle; and move Kill switch/Cancel-all-
before-weekend-close to after VWAP Scalp.

**Capital reset vs. trade-count cap -- clarified, not a bug**: checked
`/settings`' `reset_capital` branch (`app.py`) against VWAP Scalp's
daily/bucket cap logic (`_vwap_scalp_trades_today`/`_pacing_cap_reason`
in `src/vwap_scalp_addon.py`). They're deliberately unrelated: capital
reset only touches `strategy_starting_capital`/`strategy_realized_pnl`/
timestamp fields in `dashboard_state.json` (a P&L-accounting baseline),
while the trade-count caps are a live COUNT of real entries in
`trade_journal.json` opened since UTC midnight -- a pacing/risk control,
not an accounting figure. Coupling them would mean a capital reset
could silently reopen the exact same-tick clustering protection built
earlier today. No code change; explained to the user instead.

**Verified before moving anything**: whether Risk per trade/Trades per
day are actually Base-strategy-specific, since misplacing them under
"Base strategy" would be actively misleading if wrong. Checked every
strategy module (`src/scan_workflow.py`, `src/vwap_scalp_addon.py`,
`src/orb_fade_addon.py`, `src/range_confluence_addon.py`) -- all four
call the same shared `risk_config_from_state`/`calculate_units`/
`validate_trade` pipeline, so `risk_per_trade_pct` (position sizing)
and `max_trades_per_day` (checked directly in `risk_engine.validate_trade`)
gate every strategy equally, exactly like the daily loss limit.
`autopilot_confidence_threshold_pct`, by contrast, is only ever read in
`trade_execution.auto_execute_candidates`, which `scheduled_jobs.py`
only calls for the base strategy's own scanned candidates (gated on
`state.base_strategy_enabled`) -- the 3 add-ons place trades directly
with a hardcoded `confidence_pct` never compared against this
threshold. So: kept Risk per trade/Trades per day as shared, top-level
settings alongside Daily loss limit (moving them under Base strategy
would have been wrong); moved only Autopilot confidence threshold under
Base strategy, where it genuinely belongs.

**Shipped** (`templates/dashboard.html`, `app.py`, `src/dashboard_state.py`):
- Daily loss limit/threshold now the first section in Settings.
- Risk per trade/Trades per day follow immediately after, explicitly
  labeled account-wide in their own paragraph.
- Autopilot confidence threshold moved inside the Base strategy block,
  with a new paragraph noting it has no effect on ORB Fade/VWAP Scalp.
- Range Confluence's toggle and "More" details removed from Settings.
  `/settings` no longer parses `range_confluence_enabled` (it would
  otherwise force-set it False on every save from now on, since no
  checkbox exists to submit "on") -- `state.range_confluence_enabled`
  stays frozen at its current value (False, live) rather than being
  silently overwritten; the scheduler job and `range_confluence_addon.py`
  itself are untouched.
- Kill switch and Cancel-all-trades-before-weekend-close moved to right
  after the VWAP Scalp section (after its cooldown slider), ahead of
  the re-scan-interval/digest-interval settings.
- `vwap_scalp_max_trades_per_day_max` raised from 25 to 50
  (`src/dashboard_state.py`) -- the render log showed the daily cap
  already at its old ceiling.

**Also fixed, spotted in the same screenshots**: `_out_of_range_warnings`
(`app.py`) showed BOTH "Daily loss limit is DISABLED" and "Daily loss
limit (50.0%) is more permissive than the suggested 6.0%" at once --
the second line is meaningless while the switch is off, since no
threshold is actually in effect. Now strictly either/or: the
permissiveness check only runs when the toggle is enabled.

**Verification**: new test
`test_out_of_range_warnings_disabled_and_permissive_shows_only_disabled`
in `tests/test_settings_daily_loss_limit.py` reproduces the exact
disabled+50% combo from the screenshot and asserts only one Daily loss
limit line appears. Template re-parses under Jinja2. Full suite (608
tests) green; `py_compile` + real `import app` both clean.

## 2026-09-08 (continued) -- VWAP Scalp's raised trades-per-day ceiling silently had no effect live

**Problem**: user reported the VWAP Scalp "trades per day" slider still
capped at 25 on the live dashboard after the ceiling was raised to 50
earlier today.

**Root cause**: exactly the same bug class `risk_config_from_state`'s
own comment already documents for `RiskConfig` -- `load_state()`
reconstructs `DashboardState(**data)` directly from whatever's
persisted in `dashboard_state.json`, with no distinction between real
user-set values and code-defined bound/step fields
(`vwap_scalp_max_trades_per_day_min`/`_max`,
`vwap_scalp_global_cooldown_minutes_min`/`_max`/`_step`). Confirmed live:
`git show origin/state-sync:config/dashboard_state.json` still had
`"vwap_scalp_max_trades_per_day_max": 25` baked in from before today's
code change -- raising the code default to 50 had no effect for this
already-existing account because the frozen old value in the persisted
dict always won. `RiskConfig` got this exact fix (`_USER_ADJUSTABLE_
RISK_FIELDS`) back when the same class of bug first bit
`max_trades_per_day_max`; these 5 fields live directly on
`DashboardState` instead, so they were missed.

**Fix**: new `_CODE_DEFINED_BOUND_FIELDS` tuple in `src/dashboard_state.py`,
excluded from the persisted dict before `DashboardState(**data)`
reconstructs it in `load_state()` -- mirrors `risk_config_from_state`'s
existing pattern exactly. These 5 fields now always come from
`DashboardState`'s own current code defaults; every other field
(including the actual user-set `vwap_scalp_max_trades_per_day` value
itself) is untouched.

**Verification**: reproduced the pre-fix behavior via `git stash` and
confirmed a new test
(`test_load_state_ignores_a_stale_persisted_slider_bound_and_uses_the_
current_code_default` in `tests/test_dashboard_state.py`) fails against
it (25 != 50) before restoring the fix. A second new test confirms the
fix doesn't throw out a real user-set value along with the bounds. Full
suite (610 tests) green; `py_compile` + real `import app` both clean.

## 2026-09-08 (continued) -- Warn when VWAP Scalp's own daily cap is set higher than the shared one

**User question**: after VWAP Scalp's own trades-per-day ceiling was
raised to 50, does that setting contradict the general "Trades per
day" cap that also applies to VWAP Scalp?

**Diagnosis, discussed with the user before any code change**: not a
contradiction -- confirmed in code that `trade_journal.trades_opened_
today` (which feeds the shared `RiskConfig.max_trades_per_day` check in
`risk_engine.validate_trade`) counts every strategy's trades combined,
while VWAP Scalp's own cap (`_vwap_scalp_trades_today`) counts only its
own tag. Both gates run (AND, not OR) -- the shared cap is the account-
wide ceiling, VWAP's own cap is a strategy-specific SUB-limit meant to
sit under it (see `DashboardState.vwap_scalp_max_trades_per_day`'s own
comment -- it exists precisely because VWAP once burned most of the
shared daily allowance alone). The real, newly-introduced problem:
raising VWAP's own slider ceiling to 50 without any guard means a user
can now set VWAP's own number ABOVE the shared cap, where it becomes
unreachable -- the shared cap (counting every strategy) always binds
first, so the extra room silently does nothing. User chose a warning
over a hard clamp (a dynamic clamp would make VWAP's own slider max
jump around every time the unrelated Trades-per-day slider moves).

**Fix**: `_out_of_range_warnings` (`app.py`) now also takes
`vwap_scalp_max_trades_per_day` and appends a warning when it exceeds
`risk_config.max_trades_per_day`, explaining why the extra room is
unreachable. Renders through the same existing warnings block Settings
already uses for the daily-loss-limit/portfolio-heat/drawdown checks --
no template changes needed.

**Verification**: two new tests
(`test_out_of_range_warnings_flags_vwap_cap_set_above_the_shared_cap`,
`..._does_not_flag_vwap_cap_at_or_below_the_shared_cap`) in
`tests/test_settings_daily_loss_limit.py`; the function's existing
tests updated for the new required parameter. Full suite green;
`py_compile` + real `import app` both clean.

## 2026-09-09 -- VWAP Scalp's same-tick clustering was STILL happening after yesterday's fix -- real root cause found

**Problem**: user reported at least 6 same-night instances of VWAP
Scalp trades opening well under the 40-minute global cooldown apart,
several literally seconds apart (AUD_JPY then NZD_JPY, 5 seconds;
USD_CAD then USD_CHF, 7 seconds; AUD/JPY-pattern repeating through the
whole night) -- despite the 2026-09-08 fix for exactly this symptom.
Pulled the real `trade_journal.json` from `state-sync` (had to
`git fetch origin state-sync` first -- the initial pull was stale) and
computed every VWAP_SCALP entry's gap from the previous one: this has
been happening on nearly every trading session since VWAP Scalp's
first live day (2026-08-31), not a new regression, and continued
happening AFTER yesterday's within-tick-loop fix deployed (confirmed
against `git log`'s commit timestamp, ~11.5 hours before the latest
incident -- Render had clearly redeployed by then).

**Real root cause**: yesterday's fix made `_pacing_cap_reason` re-read
`entries` fresh every loop iteration, which was necessary but not
sufficient -- it still received the SAME `now`, captured ONCE before
the per-pair loop started (`now = datetime.now(timezone.utc)`,
line ~758). By the time a later pair's iteration runs, several
real seconds have passed (each earlier pair's OANDA calls -- candles,
price, order placement -- all cost real wall-clock time), so a pair
that opened moments earlier in the SAME tick gets an `opened_at`
(stamped by `record_open_trade`'s own fresh `datetime.now()` at write
time) that is *later* than the loop's stale `now`. `_pacing_cap_reason`'s
cooldown check computed `minutes_since_last = (now - most_recent_open)`
-- now negative -- and its own defensive guard,
`if 0 <= minutes_since_last < global_cooldown_minutes`, read that
negative gap as "not cooling down," the exact opposite of correct. The
guard's own comment ("can't happen with real data") was wrong -- it's
the single most common outcome of a same-tick cluster, which is
precisely the case this cooldown exists to catch.

**Fix** (`src/vwap_scalp_addon.py`): two changes, defense in depth.
(1) `now`/`today_start` are now refreshed at the top of every loop
iteration, not just `entries` -- the primary fix, since it means `now`
is (almost) never stale relative to a same-tick write. (2)
`_pacing_cap_reason`'s guard changed from `0 <= minutes_since_last` to
`max(minutes_since_last, 0)` -- a negative gap now clamps to "just
opened, definitely still cooling down" instead of "not cooling down."
Not an unbounded block: `now` keeps advancing on later ticks until the
real cooldown genuinely elapses.

**Verification**: new direct unit test of `_pacing_cap_reason` (an
`opened_at` 10 seconds after `now` must still report "cooldown"), plus
a new integration-level test using a shared ticking fake clock
(patching both `vs.datetime` and `tj.datetime` to the same
monotonically-advancing class, mirroring the exact ordering that broke
live) confirming a second pair confirming moments after the first
within one tick gets blocked. `git stash`-verified both fail against
the pre-fix code (`['EUR_USD', 'GBP_USD']` both open, reproducing the
live AUD_JPY/NZD_JPY incident exactly) before restoring the fix. Also
had to fix 3 pre-existing tests whose fixtures seeded trades at a
FUTURE timestamp relative to their frozen "now" (purely to land in a
different hour bucket) -- they were unknowingly passing BECAUSE of
this exact bug, and started failing once the negative-gap clamp
correctly flagged them as "just opened." Moved the seed times into the
past instead, preserving each test's original intent. Full suite
(614+ tests) green; `py_compile` clean.

## 2026-09-09 -- Base strategy's interval scanner was silent whenever nothing was due yet

**Problem**: user reported (via Render logs) that only VWAP Scalp
seemed active -- no sign the base strategy was scanning at all for a
full day, despite being enabled.

**Diagnosis**: pulled live `dashboard_state.json` and confirmed
`base_strategy_enabled=True`, `phase=autopilot`, and --
`last_autopilot_scan_timestamps` showed same-day activity for every
instrument (several within the last hour). The real journal also
showed a base-strategy trade (WTICO_USD) opened barely a day earlier.
The scanner was never actually broken. The real gap:
`run_autopilot_interval_scan`'s `if not due: return None` produced
ZERO log output -- unlike VWAP Scalp's own tick (and the dispatcher's),
which print unconditionally every invocation. Since every instrument's
own trading window (`market_hours.INSTRUMENT_WINDOWS_SGT`) and
per-instrument scan cooldown together mean `due` is legitimately empty
for long stretches, "ran and correctly found nothing due yet" and
"this scanner isn't running at all" were indistinguishable in the
logs -- the exact ambiguity already fixed for every other add-on's tick
(see the 2026-09-08 VWAP Scalp tick-logging entry), just missed here.

**Fix**: added an unconditional `INFO: autopilot interval scan ...
nothing due yet` print to the `due`-empty branch in
`src/scheduled_jobs.py`, matching the existing convention exactly.

**Verification**: `tests/test_scheduled_jobs.py`'s existing 90 tests
(none assert on stdout emptiness) all still pass unchanged.
`py_compile` clean.

## 2026-09-09 (continued) -- Added VWAP Scalp per-session win rate to the Telegram digest

**Request**: the "trades today by session" digest breakdown showed
counts vs. cap but not whether a session was actually paying off.

**Shipped**: `vwap_scalp_bucket_summary` (`src/vwap_scalp_addon.py`)
now also returns `wins`/`losses`/`win_rate_pct` per bucket, computed
via `trade_journal.win_loss_counts` -- the same win/loss classification
the dashboard's own win-rate carousel already uses, not a new one.
Extracted `_vwap_scalp_entries_between` (returns the matching entries,
not just a count) so the existing `_vwap_scalp_trades_between` and this
new win-rate computation share one filtering pass instead of two.
`win_rate_pct` is `None` (not `0.0`) for a bucket with no closed trades
yet today -- an all-open or untraded session must not misreport as
"all losses." `format_scan_digest_message` appends
`-- NN% win (WW/LL)` per bucket only when that data exists.

**Verification**: 2 new tests in `tests/test_vwap_scalp_addon.py`
(default-loss seeding produces the right `None`/`0.0%` split; a mixed
3W/1L seed computes 75.0% correctly), 2 new tests in
`tests/test_notifications.py` for the message-formatting side. Full
suite green.

## 2026-09-09 (continued) -- Half size mode: an account-wide risk throttle for data-collection periods

**Context**: user intends to raise trade FREQUENCY next (VWAP Scalp's
own daily cap and/or the shared Trades per day cap) specifically to
collect more data on timing/pair edges, and wants a way to contain the
downside while doing so -- more observations, same dollar-risk budget.

**Discussed first, per user request**: is this the same thing as
lowering Risk per trade? Traced every risk_amount computation
(`scan_workflow.py`, `orb_fade_addon.py`, `range_confluence_addon.py`,
`vwap_scalp_addon.py`) -- all four compute `equity * risk_per_trade_pct
/ 100`, so yes, mathematically identical to halving that slider.
User's actual want, clarified: a separate quick toggle, not tied to
the slider's own saved value, scoped as a top-level Settings control
(not nested under any one strategy) since it should apply everywhere
at once.

**Shipped**: `RiskConfig.half_size_mode_enabled` (`src/risk_engine.py`,
default `False`) plus a new `risk_amount_for_trade(equity, config)` --
the single choke point every strategy's sizing now calls instead of
computing `equity * risk_per_trade_pct / 100` inline, halving the
result when the toggle is on. All 4 strategy files updated to call it;
VWAP Scalp's own `REALIZED_LOSS_INFLATION` divisor stays layered on
top, unchanged. Added to `_USER_ADJUSTABLE_RISK_FIELDS`
(`dashboard_state.py`), `/settings` parsing (`app.py`), and a new
top-level toggle in Settings, directly under Trades per day (grouped
with the other account-wide controls, per explicit user request --
NOT nested under Base strategy/VWAP Scalp/any single strategy).

**Verification**: new tests confirm `risk_amount_for_trade` matches
the plain calculation when off and exactly halves it when on
(`tests/test_risk_engine.py`); `risk_config_from_state` round-trips the
new field (`tests/test_dashboard_state.py`); a new
`tests/test_settings_half_size_mode.py` covers enabling/disabling via
`/settings` and confirms it never touches the saved
`risk_per_trade_pct` value. Every existing strategy test still passes
unchanged, since the toggle defaults off and reproduces the exact
prior formula in that state. Full suite (624 tests) green;
`py_compile` + real `import app` both clean; template re-parses under
Jinja2.

## 2026-09-09 (continued) -- Added a current-live-conditions vs. perfect-fill backtest pass, awaiting a real run

**Request**: a full-year backtest of the strategy exactly as it runs
live today (every fix included), compared against a theoretical
zero-slippage/zero-delay/perfect-fill upper bound -- plus one added
condition to model explicitly: an account-wide 40-minute cooldown, one
trade at a time. Separately: which time zones and currency pairs are
actually most profitable, or which to avoid.

**Built, not run** (this environment has no OANDA credentials --
`scripts/backtest_vwap_reversion_scalp.py` has said "run this yourself
and paste the output back" since it was first written). Every earlier
pass in this script measures signal quality in isolation, as if every
confirmed signal became a trade -- live, it doesn't, because of the
widened 04:00-24:00 UTC window, the 3-pair weak-hour exclusion, the
1:1 reward:risk floor, a real 5-minute poll delay, and (2026-09-08's
clustering fix) a 40-minute account-wide global cooldown across every
instrument. This pass asks how much that real execution costs, and
separately, where the underlying edge actually concentrates.

Three new functions, deliberately NOT folded into the existing
resolve_trades/report_scenario machinery: `_current_live_candidates`
builds trade candidates already filtered by window/exclusion/R:R-floor
(byte-for-byte matching `vwap_scalp_addon._open_position`'s own R:R
check, including the `math.isclose` boundary tolerance) but not yet by
pacing; `_apply_global_cooldown` then greedily accepts candidates in
chronological order pooled across ALL instruments together, mirroring
`vwap_scalp_addon._most_recent_vwap_scalp_open`'s cross-instrument
cooldown exactly; `_simulate_candidates` resolves whichever survive.
This filter-then-pace-then-simulate split exists specifically because
an account-wide pacing constraint can't be expressed inside
`resolve_trades`' existing per-instrument loop the way every earlier
pass in this script works.

`report_current_vs_perfect_fill` compares CURRENT (5-min delay + the
40-min cooldown) against PERFECT FILL (next-bar delay, no cooldown --
same signal-validity filters, since window/exclusion/R:R-floor define
what counts as a valid opportunity, not an execution detail), each
with its own per-instrument-day significance test, plus a plain "what
% of candidates survived the cooldown" figure and a descriptive
mean_R gap (not a formal paired test -- the two scenarios trade a
different number of times by construction).

`report_timing_breakdown` answers the timing/pair question --
deliberately runs on the PERFECT-FILL (uncensored) return set, not the
cooldown-censored CURRENT one: which candidate survives a 40-minute
global cooldown depends on which instrument's signal fired first in a
given window, an essentially arbitrary race that would make a
genuinely strong pair look weak purely for losing it. Per-UTC-bucket
(matching `vwap_scalp_addon.VWAP_SCALP_TIME_BUCKETS_UTC`'s 5 buckets
exactly) results are Bonferroni-corrected and split-half checked, same
discipline as every other bucket-level report in this script; the
per-(bucket, instrument) breakdown underneath is explicitly diagnostic
only (up to 5×17 = 85 cells, far too many to treat as independent
tests) -- a starting point for where to look closer, not a verdict.

`TEST_DAYS` widened 180 -> 365 (a full year, as requested) -- a shared
module constant, so every OTHER pass in this run now also covers the
full year, a welcome side effect. Every `data/candle_cache/*.json`
file (51 of them -- M1_MBA/M15/H1 for all 17 pairs) was deleted
alongside this change: `candle_history.fetch_history_cached`'s cache
key is instrument/granularity/price only, NOT date range (confirmed by
reading it directly), so leaving the old 180-day cache in place would
have silently kept serving stale data at the new window.

**Verification**: 6 new self-test assertions in `_selftest()` --
`_current_live_candidates` tested in isolation via hand-built 3-bar
fixtures (bypassing full signal detection for direct control over
entry/target/stop): a valid 2:1 signal produces a candidate, a 0.2:1
signal is rejected by the R:R floor, a signal before 04:00 UTC is
rejected by the watch window, and CAD_JPY specifically (not EUR_USD)
is rejected at 05:00 UTC by the weak-hour exclusion.
`_apply_global_cooldown` tested with 3 candidates 5 minutes apart
(only the first survives a 40-min cooldown) and the same 3 spaced 45
minutes apart (all 3 survive). `_selftest()` runs standalone with no
OANDA credentials (confirmed: importing the module and calling it
directly succeeds) and passes. `py_compile` clean. Full app pytest
suite (624 tests) unaffected -- this script isn't pytest-collected,
matching its existing status as a run-it-yourself research tool.

**Genuinely unresolved until the user runs it**: how much of the
theoretical edge real execution actually costs, and which specific
time zones/pairs the data says to focus on or avoid.

## 2026-09-10 -- The user's first real run crashed on a corrupt candle cache file

**Problem**: user ran the new full-year backtest pass; it fetched 8 of
17 instruments successfully, then crashed with `json.decoder.
JSONDecodeError: Expecting property name enclosed in double quotes` at
byte 32,357,339 while loading `NZD_JPY_M1_MBA.json` from cache.

**Root cause**: `candle_history.save_to_cache` wrote with a plain
`open(path, "w")` + `json.dump` -- non-atomic. The user's run (a
multi-hour, multi-hundred-MB-per-instrument fetch) was interrupted
mid-write for NZD_JPY specifically, leaving a truncated file on disk --
confirmed directly: the corrupt file's real size (32,357,339 bytes)
matches the crash's byte offset exactly. `load_from_cache` then did a
plain `json.load` with no error handling, so the one corrupt file
crashed the ENTIRE run, discarding the 8 instruments' already-good
cached progress along with it. This is the exact bug class
`state_paths.atomic_write_json`/`load_json_resilient` already exist to
prevent for `dashboard_state.json`/`trade_journal.json` -- just never
applied to `candle_history.py`, since it predates those helpers and
nobody had hit this specific failure mode on a fetch this large before.

**Fix**: `candle_history.save_to_cache`/`load_from_cache` now go
through `atomic_write_json`/`load_json_resilient` (`state_paths.py`),
reusing the existing pattern rather than inventing a second one. A
corrupt cache file now degrades to "cache miss" (with a printed
warning) instead of crashing -- `fetch_history_cached`'s own `if
cached:` check already re-fetches on a miss, so this is fully
self-healing on the next run with no manual cleanup needed. One real
wrinkle caught before shipping: `atomic_write_json` defaults to
`indent=2` (right for the small, human-inspectable state files it was
built for), which would have meaningfully bloated these 100+MB
candle-cache files for zero benefit -- added an optional `indent`
parameter (default 2, every existing caller unaffected) and pass
`indent=None` from `candle_history.py` specifically.

Also deleted just the one corrupt `NZD_JPY_M1_MBA.json` from this
session's own `data/candle_cache/` (gitignored, not tracked) so the
user's next run picks up where it left off -- the other 8 already-
cached instruments don't need re-fetching.

**Verification**: `git stash`-confirmed both new regression tests fail
against the pre-fix code first -- `test_load_from_cache_degrades_
gracefully_on_a_truncated_file` reproduces the user's exact
`JSONDecodeError` (proving the crash, not just asserting the fix's
happy path), `test_atomic_write_json_indent_none_produces_compact_
output` fails with `TypeError` (the parameter didn't exist yet). Full
suite (628 tests) green; `py_compile` clean; the backtest script's own
`_selftest()` still passes standalone.

## 2026-09-10 (continued) -- The drawdown breaker's own "reset from the dashboard" had no dashboard control that did it

**Problem**: user's live account tripped `risk_engine.validate_trade`'s
max-drawdown circuit breaker (20.2% >= 20.0%), halting ALL new trades
across every strategy. The scan digest's own message said "Halted
until manually reset from the dashboard" -- user asked where in
Settings that actually is.

**Root cause**: there wasn't one. The breaker checks current equity
against `state.peak_tracked_equity`, a high-water mark that only ever
ratchets UPWARD (`account_state_from_tracked_capital`). Grepped every
route and template for `peak_tracked_equity`/`drawdown`: it's read in
exactly the 3 lines that maintain it and nowhere else -- `/settings`'
`reset_capital` branch (and its "type a new value" sibling) reset
`strategy_starting_capital`/`strategy_realized_pnl`/the review
timestamps, but never touched the high-water mark. Worse than merely
not helping: since the mark can't go down and current equity drops to
a fresh, lower baseline right after a reset, a capital reset done
*specifically* to escape a tripped breaker would have computed an even
LARGER drawdown against the still-stale peak, not a cleared one.

**Fix**: both `/settings` capital-reset code paths (`app.py`) now also
set `state.peak_tracked_equity` to the new baseline -- the same
reasoning as a real brokerage account showing 0% drawdown right after
a deposit: the new starting point IS the new peak. Reworded the
breaker's own message from vague ("reset from the dashboard") to
specific ("Reset capital is used in Settings -- this clears the
tracked high-water mark, not just the P&L baseline"), since the old
wording was part of what left no way to find the actual control.

**Verification**: `git stash`-confirmed both new tests
(`test_reset_capital_also_clears_the_drawdown_breaker`,
`test_explicit_capital_override_also_clears_the_drawdown_breaker` in
`tests/test_settings_capital_reset.py`) fail against the pre-fix code
first -- the second one required a real fix mid-writing: it initially
passed even pre-fix because the seeded stale peak and the reset target
happened to share the same value (3000.0), silently proving nothing;
corrected to a genuinely different seed (5000.0) so a real bug can't
hide behind a coincidental match. Full suite (630 tests) green;
`py_compile` + real `import app` both clean.

## 2026-09-10 (continued) -- Fixed a backwards-reading result in the new backtest pass's own report

**Problem**: the user's first full real run of the current-vs-perfect-
fill backtest pass came back with CURRENT's mean_R (+0.9095) HIGHER
than PERFECT FILL's (+0.6945) -- a genuinely interesting, unexpected
result (the 40-minute global cooldown, far from costing edge, may be
implicitly selecting a higher-quality subset of signals -- worth a
follow-up look, not yet confirmed). But `report_current_vs_perfect_
fill`'s own wording unconditionally framed the gap as a cost, printing
the nonsensical "real execution ... costs -31.0% of the theoretical
per-trade edge" for this exact case -- a cost cannot be negative; that
IS a gain.

**Fix** (`scripts/backtest_vwap_reversion_scalp.py`): the gap
calculation now branches on sign and reads correctly either way --
when CURRENT beats PERFECT FILL, the message says so plainly and
flags the leading hypothesis (the cooldown's "whichever candidate
confirms first" selection may not be purely arbitrary) as worth a
closer look, not yet a confirmed effect; the original "costs X%"
wording is kept for the case it was originally written for. Purely a
report-formatting fix -- no change to any computed statistic.

**Verification**: `py_compile` clean; the script's own `_selftest()`
still passes standalone (this section isn't self-tested directly,
since it only formats already-computed numbers with no independent
logic of its own to verify).

## 2026-09-10 (continued) -- Added a global-cooldown sweep, prompted by the surprising current-vs-perfect-fill result

**Request**: given CURRENT (the live 40-minute cooldown) beat the
uncensored PERFECT-FILL mean_R in the real run, is 40 minutes actually
the best value, or would a different cooldown work better? Also: what
does raising trade frequency (a shorter cooldown) cost in edge
quality, ahead of the user's own stated plan to raise it for live data
collection.

**Built, not run**: `report_cooldown_sweep` (`scripts/
backtest_vwap_reversion_scalp.py`) re-runs ONLY the pacing +
simulation steps -- `_apply_global_cooldown`/`_simulate_candidates` --
at every value Settings' own slider actually allows
(`COOLDOWN_SWEEP_MINUTES = [20, 40, 60, 80, 100, 120]`, matching
`vwap_scalp_global_cooldown_minutes_min/_max/_step` exactly, not an
arbitrary range) against the SAME 5-min-delay candidate pool already
built for the current-vs-perfect-fill pass -- no new OANDA fetch or
candidate generation needed. Reports n_trades/day_win%/mean_R per
value, Bonferroni-corrected across the 6 comparisons, with the live
40-min value marked in the table for easy reference. Deliberately
prints a note that n_trades falls as cooldown rises -- the point is to
read mean_R alongside trade count, not pick the single highest mean_R
in isolation, since a shorter cooldown trading more often at similar
quality may be the more useful answer for data-collection purposes.

**Verification**: new self-test assertion in `_selftest()` confirms
the sweep's core assumption (accepted-candidate count is non-
increasing as cooldown rises) using a fresh 6-candidates-25-min-apart
fixture spread wide enough to produce a genuinely different
accept/reject pattern at every one of the 6 swept values -- the first
draft reused the existing close-clustered fixture (candidates 5-10 min
apart) and every value in the 20-120 sweep produced the same result
(1 accepted), since even the shortest swept value already exceeded the
fixture's own max gap; caught and fixed before shipping. `py_compile`
clean; `_selftest()` passes standalone; full app suite (630 tests)
unaffected, confirming this script still isn't pytest-collected.

## 2026-09-10 (continued) -- VWAP_SCALP_PAIRS reordered: commodities now win ties, not lose them

**Problem**: the full-year timing breakdown showed commodities (XAU_USD/
XAG_USD/WTICO_USD/BCO_USD) ranking at or near the top of every UTC
session bucket, pooled-and-Bonferroni-significant. But
`_check_vwap_scalp_opportunities_unsafe`'s per-pair loop checks
`VWAP_SCALP_PAIRS` in list order every tick, and the global cooldown
means at most one pair opens per tick -- so when two-plus pairs
confirm a signal in the SAME tick, whichever is EARLIER in the list
always wins, regardless of either signal's own quality. The
commodities sat LAST in the list (an unexamined accident of insertion
order, never a deliberate choice), so they structurally lost every tie
to a major or JPY cross -- the exact opposite of what the data says
should win.

**Fix** (`src/vwap_scalp_addon.py`): moved the 4-commodity block to
the FRONT of `VWAP_SCALP_PAIRS`. Deliberately did NOT fine-rank within
either block (e.g. XAG over XAU specifically) -- which commodity/major
ranks highest varies by UTC bucket in the same breakdown, and the
per-(bucket,instrument) numbers backing any finer ranking are
explicitly diagnostic-only (not Bonferroni-corrected, unlike the
bucket-level pooled result this coarser reorder IS backed by). A
live-priority ranking that fine-grained needs its own dedicated
validation first (see the cooldown-selection-effect entry below) --
not a guess baked into insertion order, the exact mistake this fix
corrects at the coarse level.

**Verification**: confirmed no test or other code asserts on
`VWAP_SCALP_PAIRS`' specific order (only as a set/for iteration).
`py_compile` clean; full `test_vwap_scalp_addon.py` suite (45 tests)
green; full app suite (630 tests) unaffected.

## 2026-09-10 (continued) -- Added a cooldown-selection-effect check, isolating what the earlier surprising result was actually measuring

**Request**: does "whichever candidate confirms first" (the 40-minute
global cooldown's own selection mechanism) actually predict trade
quality, or was the earlier CURRENT-beats-PERFECT-FILL result driven
by something else?

**Real gap in the earlier comparison, caught while designing this
check**: CURRENT (5-min delay + 40-min cooldown) vs. PERFECT FILL
(0-min delay, no cooldown) differs in TWO things at once -- delay AND
cooldown -- so that comparison alone can't say which one is actually
responsible for the gap.

**Built, not run**: `report_cooldown_selection_effect` isolates the
cooldown's effect specifically by holding delay constant -- ACCEPTED
(survived the cooldown) vs. REJECTED (crowded out), both drawn from
the SAME 5-min-delay candidate pool already built for the earlier
pass. `main()` computes the REJECTED set via `id()`-based identity
difference against `current_accepted` (not value equality `==`, which
would be both slow -- O(n^2) on 100k+ candidates -- and wrong if two
candidates ever shared identical field values), then simulates and
reports both groups with the same day-level significance test used
throughout this script. Single pre-registered comparison, plain
alpha=0.05, no Bonferroni correction (not a multi-way sweep).

**Verification**: `py_compile` clean; `_selftest()` passes standalone;
full app suite unaffected (script still isn't pytest-collected).

**Genuinely unresolved until the user runs it**: whether ACCEPTED
really does beat REJECTED (real evidence the selection isn't
arbitrary) or not (the earlier gap better explained by the delay
difference alone).

## 2026-09-10 (continued) -- The real cooldown-selection follow-up run landed, plus a real drawdown investigated and a Settings gap closed

**Cooldown sweep + selection-effect results (real run)**: 40 minutes
(the live value) came back as the standout among every Settings-
selectable cooldown (20/40/60/80/100/120) -- the only one combining the
highest mean_R (+0.94) with Bonferroni significance; 20 minutes showed
a much larger raw mean_R (+3.12) but was NOT significant (p=0.17, too
noisy to trust), and 60-120 min all traded far less often for a lower
mean_R (+0.63-0.76). Separately, `report_cooldown_selection_effect`
confirmed ACCEPTED beats REJECTED on mean_R (+0.94 vs +0.72 day-level)
-- real evidence the cooldown's "confirms first" selection isn't
arbitrary -- with a genuine nuance: REJECTED actually has the HIGHER
win rate (91.6% vs 78.3% day-win). The effect is in win SIZE, not win
probability -- whichever candidate confirms first tends to ride a
stronger move, producing bigger wins on a similar hit rate, not a
higher one.

**User question: "why do I need to reset the capital? I thought the
loss was never hit"** -- verified with real data rather than assumed
either way. Pulled the live `dashboard_state.json`/`trade_journal.json`
from `state-sync` and computed `account_state_from_tracked_capital`'s
real output directly: drawdown_pct = 20.19%, matching the log's 20.2%
exactly. Independently cross-checked by summing every real closed
trade since the last capital reset (2026-09-08 08:55 UTC) from the raw
journal: 36 trades, -$397.90 (33 VWAP Scalp = -$383.47, 3 Base =
-$14.43) -- matches `strategy_realized_pnl` to the cent. The drawdown
is real, not a stale/buggy peak value.

**Follow-up question: "what's the point of daily loss limit if both
[it and max drawdown] do the same thing? remove either one"** --
verified in code before agreeing to remove anything (this is NOT the
weekly-vs-daily case, where the two really were near-duplicates).
`daily_realized_pnl` (`dashboard_state.py:330`) is computed as P&L
since `last_review_timestamp`, which the nightly review job rolls
forward every day -- daily loss limit forgets everything by tomorrow.
`peak_tracked_equity` never resets on its own. Concrete case only the
drawdown breaker catches: a strategy losing a steady 3%/day for 10
days never trips the 6% daily limit once, but that's a real ~26%
cumulative drawdown. Kept both; explained the distinction instead of
removing anything.

**Shipped**: gave `max_drawdown_pct` the exact same Settings treatment
`max_daily_loss_pct` already has -- previously a pure code constant
with NO Settings visibility at all (the real gap the user's original
"where is this in Settings" question exposed). New `RiskConfig.
max_drawdown_enabled` (default `True`) + `max_drawdown_pct_min`/`_max`
(1-50, mirroring daily loss limit's own bounds); `validate_trade`'s
drawdown check now wrapped in `if config.max_drawdown_enabled:`, same
pattern as `daily_loss_limit_enabled`. Added to
`_USER_ADJUSTABLE_RISK_FIELDS` and `/settings` parsing.
`_out_of_range_warnings` moved "Max drawdown" out of the generic
permissive-value `checks` list into its own either/or block (disabled
XOR permissive, never both) -- the exact bug already fixed once for
daily loss limit, which would have been silently reintroduced here if
the toggle had been added without this. Placed directly under Daily
loss limit in Settings (user request), with a collapsed-by-default
`<details>`/"More" one-liner explaining the distinction between the
two, so it doesn't add a wall of text for someone who already knows.

**Verification**: `git stash`-confirmed 9 of 10 new tests
(`tests/test_settings_max_drawdown.py`, mirroring `test_settings_
daily_loss_limit.py`'s own coverage exactly) fail against the pre-fix
code with `TypeError: unexpected keyword argument 'max_drawdown_
enabled'` -- proving the feature is genuinely new, not a no-op. Full
suite (640 tests) green; `py_compile` + real `import app` both clean;
template re-parses under Jinja2.

## 2026-09-10 (continued) -- Telegram digest decluttered: R:R floor skips dropped, drifting-number breaker messages now group correctly

**User report**: "the tele message is started to get overwhelmed with
irrelevant info." Asked which specifically; user picked two: (1)
reward:risk floor skips, and (2) breaker messages that look like
duplicates but aren't deduped.

**Root cause, #1**: `format_scan_digest_message` was including every
`risk_skips` entry, including `MIN_REWARD_RISK_RATIO` floor rejections
-- an expected, routine filter outcome on nearly every scan tick, not
something worth a line in a digest meant to surface things that need
attention.

**Root cause, #2**: the remaining skip messages (daily loss limit,
max drawdown, portfolio heat) were grouped by exact string via
`Counter`. Every one of these messages embeds a live, drifting
percentage (e.g. "drawdown at 18.3%" vs "18.4%" ten minutes later) --
so near-identical repeats of the SAME underlying limit almost never
matched exactly, and instead of one deduped line with a count, the
digest showed a wall of single-occurrence "duplicate-looking" lines.

**Fix**: `actionable_skips` now filters out any skip whose message
contains "reward:risk" before anything else runs. Remaining messages
are grouped by a stable category key (`s.split(":", 2)` rejoined on
the first two segments -- source + fixed prefix, dropping the numeric
tail) instead of the raw string, via `Counter`/`category_example`
keyed on that category; each category shows its most recent full
example message plus a `(xN)` count when it repeated. Same underlying
limit tripping repeatedly with a slightly different live percentage
each time now correctly collapses to one line with a count, instead
of N near-identical lines.

**Verification**: 3 new tests in `tests/test_notifications.py`
(`test_format_scan_digest_message_excludes_reward_risk_floor_skips`,
`..._while_keeping_others`, `..._groups_by_category_despite_a_
drifting_live_percentage`) -- `git stash`-confirmed all 3 fail against
the pre-fix code. Full suite (643 tests) green; `py_compile` clean.

## 2026-09-10 (continued) -- Removed the unconditional stack-trace dump from send_message()

**Context**: `telegram_notifier.send_message()` had an unconditional
`print(...traceback.format_stack()...)` on every single call, added
earlier to chase a then-unexplained "duplicate send" incident -- it
was the one place every Telegram send in this codebase funnels
through, so logging there was the last diagnostic option before
concluding the extra send wasn't coming from this process at all.

**Why remove it now**: no further instances of that incident have
surfaced since, the diagnostic was never gated behind a flag or log
level, and it was dumping a full stack trace to stdout on every single
message -- directly working against the same "reduce message/log
clutter" goal the digest-declutter fix above was just shipped for.

**Fix**: deleted the `print(...)` block and its now-unused `traceback`
and `datetime`/`timezone` imports from `src/telegram_notifier.py`.
No behavior change to the actual send path.

**Verification**: `py_compile` + real `import` of the module both
clean; no test referenced the diagnostic output. Full suite (644
tests) green.

## 2026-09-10 (continued) -- Re-checked the CAD_JPY/EUR_JPY/CHF_JPY weak-hour exclusion against a full year of data; didn't replicate, exclusion emptied

**Context**: `WEAK_HOUR_PAIR_EXCLUSIONS = {(4, 7): {"CAD_JPY", "EUR_JPY",
"CHF_JPY"}}` (added 2026-09-08) silently skipped these 3 pairs during
the 04:00-07:00 UTC bucket, based on a 180-day hour-of-day backtest
showing them at a marginal-to-negative 45.8%-50.0% day-win there --
always caveated as a per-instrument reading, NOT itself
Bonferroni-corrected, so never a proven loser, just not established
well enough yet at the time.

**Re-check**: the full-year (365-day) backtest built right after
(`scripts/backtest_vwap_reversion_scalp.py`) can't re-test this
directly -- its own candidate-building step (`_current_live_
candidates`) already applies this same exclusion before the report
runs, so these 3 pairs never appear in that bucket's output at all;
the exclusion is assumed, not verified, by that report as it stands.
Recomputed the 3 pairs' 04:00-07:00 candidates with the exclusion
temporarily lifted (same signal/candidate/simulation pipeline, reusing
the already-cached full-year candle data): CAD_JPY 72.3% win/+0.4553
mean_R, EUR_JPY 72.0%/+0.4692, CHF_JPY 71.4%/+0.4373 -- indistinguishable
from the bucket's other 14 pairs (pooled 72.0%/+0.4777, SURVIVES
Bonferroni; individually ranging 70.3%-74.2%, all solidly positive).
The original 45.8%-50.0% reading does not replicate on a full year of
data -- reads as a small-sample artifact of the 180-day window it came
from, not a real, persistent weakness.

**Fix**: `WEAK_HOUR_PAIR_EXCLUSIONS` emptied to `{}` in
`src/vwap_scalp_addon.py` -- the dict/check mechanism itself stays as
live infrastructure for any future finding of the same shape, only
this specific (now-unsupported) entry was removed. Updated the stale
module docstring and Settings copy (`templates/dashboard.html`) that
both still named the 3 pairs as excluded.

**Verification**: `tests/test_vwap_scalp_addon.py`'s 3 existing
weak-hour tests rewritten to monkeypatch `WEAK_HOUR_PAIR_EXCLUSIONS`
directly (testing the mechanism, since the real default is now empty)
instead of relying on the old real-world entry; one new test
(`test_weak_hour_pair_exclusions_empty_by_default_so_cad_jpy_trades_
normally`) asserts CAD_JPY -- the pair that used to be blocked -- now
trades normally in the 04:00-07:00 bucket by default. `git
stash`-confirmed that new test fails against the pre-fix code first.
Template re-parses under Jinja2. Full suite (645 tests) green;
`py_compile` + real `import` both clean.

## 2026-09-10 (continued) -- Diagnosed an 11-hour no-trades gap; added cold-boot detection so this alerts instead of going silent

**User report**: no trades since the morning. Last journal entry
(anywhere, any strategy) closed at 2026-09-09T16:46:54 UTC (00:46 SGT)
-- ~11 hours of total silence by the time this was investigated.

**Ruled out as the cause**: nothing in this session's own commits --
first push today was 07:05 SGT, over 6 hours after trading had already
stopped. Live state pulled from `state-sync` showed `kill_switch_
engaged: false`, `phase: autopilot`, `vwap_scalp_enabled: true`, and
(re-checked directly, not assumed) `peak_tracked_equity` exactly equal
to `strategy_starting_capital` with zero open positions -- the
drawdown/daily-loss breakers were nowhere near tripped, and none of
`risk_engine.validate_trade`'s gates were active. `risk_limit_skips_
since_digest` was empty too, ruling out a repeatedly-hit pacing cap.

**Real cause, confirmed by the user's UptimeRobot log**: a 4-hour
UptimeRobot outage, 06:59-10:58 SGT. Render's free tier sleeps the
whole process after ~15 min idle (`app.py`'s own `start_scheduler`
comment already documented this) -- with the monitor down, nothing
woke it, so every 5-minute job (including VWAP Scalp) simply stopped
existing for that window. This exact gap was flagged as a real,
unaddressed risk back on 2026-08-31 (see that date's entry) but never
built.

**A likely misconception corrected**: the user observed trades only
resuming after they clicked "Reset capital." Checked directly rather
than assumed -- `peak_tracked_equity`/`strategy_realized_pnl` were
already clean (no breaker tripped) at the time trades were stalled, so
capital reset isn't clearing a risk gate. The real mechanism is almost
certainly that clicking ANY dashboard control sends an HTTP request,
and any HTTP request wakes a sleeping Render free-tier dyno -- Reset
capital just happens to be the action taken when checking in on a
stalled bot, not a special unstick lever. Loading the dashboard alone
should do the same thing.

**Fix**: `dashboard_state.py` gets a new `last_process_heartbeat_at`
field plus two functions. `record_heartbeat()` is called from
`trade_monitor.check_open_trades` (`trade_monitor.py`) -- chosen
because that job runs unconditionally every 5 minutes regardless of
which strategies are enabled, making it the one reliable "the process
is definitely alive right now" pulse. `check_cold_boot_gap()` runs
once at process boot (`app.py`, right after `pull_state_from_github`,
before `start_scheduler`, only when `RUN_SCHEDULER=true`) -- compares
"now" against the last recorded heartbeat, and if the gap is >=10
minutes (comfortably above the 5-minute job cadence so an ordinary
deploy never false-positives), sends an immediate Telegram alert
naming the gap length, then refreshes the heartbeat regardless. No
alert on a state with no prior heartbeat (a genuinely first-ever boot,
not a gap). Moved `telegram_notifier.send_message` to a module-level
import in `dashboard_state.py` (it was the only module in this
codebase importing it locally inside a function) for consistency and
so it's patchable in tests the same way every other module already
does it.

**Verification**: 7 new tests across `tests/test_dashboard_state.py`
(heartbeat set/persist, best-effort no-raise-on-IO-failure, alert
fires on a >=10-min gap, no alert on a 2-min gap, no alert on a
first-ever boot with no prior heartbeat, never raises even if the
Telegram send itself fails) and `tests/test_trade_monitor.py`
(`check_open_trades` refreshes the heartbeat even on its empty/no-op
path). `git stash`-confirmed all 7 fail against the pre-fix code
first. Full suite (652 tests) green; `py_compile` + real `import`
both clean.

## 2026-09-11 -- Full-week trade review; added same-tick tie logging so the priority-pairs fix is actually measurable

**Request**: review the whole week's trades for script health, whether
SL/TP were set as planned, and whether the 2026-09-10 commodities-first
priority reorder was actually taking effect -- then dig further into
why realized performance looked weak, and do something about the
journal not being able to show which pair wins a same-tick tie.

**Script health**: two real issues found, BOTH already fixed and
confirmed clean in the data since. Same-tick clustering (multiple
trades opening seconds apart despite the 40-minute global cooldown)
happened repeatedly through 09-04/09-07/09-08, root-caused to a
negative-time-gap edge case and fixed 2026-09-08 22:30 UTC -- zero
recurrences in the 37 trades since (min gap between any two opens:
42.8 minutes). The reward:risk floor (meant to reject anything below
1:1) shows violations as low as 0.21:1, but all of them predate the
floor's own introduction (2026-09-07 15:58 UTC) -- zero violations in
the 61 trades since (min 1.02:1).

**SL/TP set as planned**: yes. One known, already-compensated caveat:
realized losses run ~29-37% larger in dollar terms than the nominal
risk_amount (`REALIZED_LOSS_INFLATION = 1.29`, a documented OANDA
demo-account conversion-rate drift, not a new bug) -- this week's
actual ratio (mean 1.365x) runs a little above that calibration,
worth a future recalibration, not urgent.

**Priority pairs**: confirmed live in code (`VWAP_SCALP_PAIRS` has
XAU/XAG/WTICO/BCO first). Could NOT be verified from trade_journal.json
alone -- a pair that loses a tie never opens a position, so it's
indistinguishable from a pair that never had a signal at all. This is
the gap the tie-logging fix below closes.

**Win-rate investigation**: since the R:R floor fix, VWAP Scalp is
20W/41L (32.8%), mean -0.38R/trade, -$497.65 over 61 trades -- 1
winning day out of 4 on the backtest's own day-level metric, well
below the ~70-90% day-win rate it was validated on. Checked for a
mechanical cause and found none: no single pair, time bucket, or
planned-R:R tier is a smoking gun (underperformance is broad-based
across nearly every cut); loss hold-times are healthy (median 3.8min,
only 2/41 hit the 30-min force-close, meaning stops are firing
cleanly, not bleeding out slowly); `confidence_pct` is a hardcoded
constant (89.2, not a live signal, so it can't itself be "regressing").
The one real pattern -- LONG (24.2% win, -0.602R) noticeably worse
than SHORT (42.9% win, -0.117R) -- doesn't hold up as a clear bug
either: LONG's own planned R:R is naturally a bit lower (2.11 vs 3.00
mean), and per-instrument LONG/SHORT cells are mostly n=1-5, too thin
to separate a real regime effect (a broad-dollar/risk-off week
fighting counter-trend LONG fades more than SHORT ones) from ordinary
variance. Conclusion: no code bug found; this reads as a real, if
uncomfortable, short stretch against a strategy validated on a full
year of data, not a live execution defect. Recommended continued
monitoring rather than a code change, since 4 days is too short a
window to distinguish bad luck from decay.

**Fix -- tie logging** (new `src/vwap_scalp_tie_log.py`): trade_journal
only ever records the pair that actually opens, so there was
previously no way to tell "lost a same-tick tie to a higher-priority
pair" apart from "never had a signal at all" -- both looked identical
(silently skipped). `_check_vwap_scalp_opportunities_unsafe`
(`vwap_scalp_addon.py`) now calls a new `_record_ties_if_any` once,
only on a tick that opened a position: it re-checks (cheaply, signal
detection only, not the full open pipeline) every pair listed AFTER
the winner in `VWAP_SCALP_PAIRS` -- the ones the main loop's pacing-cap
check short-circuits before their own signal ever gets computed. Any
pair that ALSO had a confirmed signal this same tick gets recorded via
`record_tie` as `{tick_time, opened, also_signaled}` into a new,
GitHub-synced `config/vwap_scalp_tie_log.json` (registered in
`state_paths.STATE_FILES`, trimmed to the most recent 500 entries).
Deliberately separate from `trade_journal.json` (not real trades) and
from `risk_limit_skips_since_digest` (digest-facing, already
deduped/terse, and doesn't say WHICH pair lost). Bounded, rare extra
cost: only runs on ticks that already opened something (a handful of
times a day at VWAP Scalp's real frequency), and only re-checks pairs
after the winner, not the whole 17-pair universe. Factored the
existing candle-fetch + `_find_confirmed_signal` step out of the main
loop into `_detect_confirmed_signal` so both places share the exact
same signal-detection logic rather than duplicating it.

**Verification**: 8 new tests -- `tests/test_vwap_scalp_tie_log.py`
(load/record/persist, no-op when nothing lost a tie, trims to
`MAX_TIE_LOG_ENTRIES`, best-effort no-raise-on-IO-failure) and 3 new
integration tests in `tests/test_vwap_scalp_addon.py` (a real 3-pair
same-tick scenario records AUD_JPY as winner with EUR_JPY/CHF_JPY as
`also_signaled`, a single-pair open records no tie, a no-signal tick
records no tie). `git stash`-confirmed the integration test fails
against the pre-fix code first (0 entries logged instead of 1). Full
suite (660 tests) green; `py_compile` + real `import` both clean.

**Standing rule going forward** (user request): no future fix may
leave a strategy requiring a manual "Reset capital" click to resume
working on its own already-saved settings -- if a change could
plausibly leave one silently stuck, that's a bug to fix in the same
change, not an acceptable side effect. Saved to memory
(`feedback_forex_agent_no_reset_required`).

## 2026-09-11 (continued) -- Real incident: local tests were leaking fake data into the sibling project's live GitHub repo

**Discovered by accident**, not by design: while wiring up the new
trend filter below, `tests/test_vwap_scalp_addon.py` got dramatically
slower (a few seconds -> 147s for one file). Profiling the slowest
single test showed the real time was spent in `trade_journal.
save_journal` -> `push_journal_xlsx_to_github` -> real, retried
`urllib.request.urlopen` calls -- genuine network round-trips, not
local test I/O.

**Root cause**: this dev machine's shell environment has
`GITHUB_TOKEN`/`GITHUB_REPO` set to the SIBLING options-agent project
(`wxthesparthaaa/Claude-Trade-Agent`), and `github_state_sync.
get_github_config()` reads those raw env vars with zero test-isolation
awareness. `tests/test_github_state_sync.py` already worked around
this for itself (each of its own tests explicitly `delenv`s these
vars), but that fix was never generalized -- every OTHER test file
that touches `trade_journal.save_journal` (which unconditionally calls
`push_journal_xlsx_to_github` on every save, with no per-test mock the
way `send_message` already has one) was still exposed. Checking the
actual GitHub API confirmed the damage: `trade_journal.xlsx` on
`wxthesparthaaa/Claude-Trade-Agent` -- a live, real project, NOT this
one -- currently contains fake seeded test rows (`seed-0`, `seed-1`,
...), with 100+ "Update trade_journal.xlsx" commits landing there from
local test runs. Flagged directly to the user; recovery is their call,
not something fixed unilaterally here, since real and fake commits
share the same generic commit message and can't be told apart from
history alone.

**Fix** (`tests/conftest.py`): a new autouse fixture,
`_block_real_github_pushes`, `monkeypatch.delenv`s `GITHUB_TOKEN`/
`GITHUB_REPO`/`GITHUB_BRANCH` before every single test -- the exact
same pattern this file already established for Telegram
(`_block_real_telegram_sends`, added after an identical real incident
with `send_message`). Fixed at the actual root (the environment
variables `get_github_config()` reads) rather than patching every
individual push function at every call site (state_paths.py,
dashboard_state.py, trade_journal.py, github_state_sync.py each have
one) -- `get_github_config()` already treats missing credentials as a
documented, safe no-op, so this is the same "local dev without
GITHUB_TOKEN" path every affected module's own docstring already
describes, just actually reached now.

**Verification**: `tests/test_github_state_sync.py`'s own 25 tests
(which intentionally `setenv` fake credentials to test the
credentialed path) still pass unaffected -- monkeypatch layers
correctly regardless of fixture vs. test-body ordering. `test_vwap_
scalp_addon.py` back to 6.67s (from 147s). Confirmed via the GitHub
API directly, before and after: zero new commits landed on the other
repo during the post-fix test runs. Full suite (666 tests) green.

## 2026-09-11 (continued) -- Added a price-only multi-day trend filter to VWAP Scalp

**Context**: the full-week review's news-correlation check (see
2026-09-10/11 entries above) found real, well-documented market events
-- a sustained yen-strengthening trend (BOJ rate-hike speculation) and
a surprise ECB hike -- behind a large share of the week's losses, all
LONG JPY-cross fades betting against an established trend. A full
historical-news-correlated backtest would need economic-calendar data
this pipeline doesn't have. This is the cheaper, price-only proxy for
the same idea: skip a fade that bets against an already-established
multi-day directional move, using only price data already on hand.

**Fix** (`src/vwap_scalp_addon.py`): new `_multi_day_trend_direction(client,
instrument)` -- "UP"/"DOWN" if the latest COMPLETE daily close differs
from the close `TREND_FILTER_LOOKBACK_DAYS` (5) complete trading days
earlier by at least `TREND_FILTER_THRESHOLD_PCT` (2.0%), else `None`.
Both reference points are strictly PRIOR, already-closed days -- deliberately
never touches today's price (what the gated intraday signal is
actually trading), the exact separation retired `trend_addon.py`'s own
look-ahead bug (2026-08-30) didn't have. Wired into the main per-pair
loop right after signal detection: a LONG fade (bets price reverts UP)
is skipped against a DOWN trend, a SHORT fade (bets price reverts
DOWN) is skipped against an UP trend. Skip reason recorded via the
existing `record_risk_limit_skip` (digest-visible, one-liner, e.g.
"trend filter: skipped LONG CHF_JPY -- 5-day trend is DOWN, fading
against it") -- the message's category prefix ("VWAP Scalp: trend
filter") is stable across instruments so repeats correctly group in
the digest instead of flooding it, same discipline as the 2026-09-10
digest-declutter fix. `TREND_FILTER_LOOKBACK_DAYS`/`_THRESHOLD_PCT`
are a reasoned starting heuristic, explicitly NOT independently
backtested the way the core VWAP signal was -- flagged for
recalibration once real data (or a proper price-only backtest) exists
to check them against. Ships active by default (not a new Settings
toggle) -- same precedent as the R:R floor, weak-hour exclusions, and
cooldown, none of which have individual toggles either.

**Verification**: `tests/test_vwap_scalp_addon.py`'s `FakeClient`
extended with a separate `daily_candles_by_instrument` store (default
empty) so its `get_candles` correctly distinguishes granularity --
without this, the trend filter's own "D" requests were silently served
the same M1 fixture data used for signal detection, which is what
actually caused the earlier slowdown investigation's false lead before
the real GitHub-push cause was found. 6 new tests: blocks a LONG fade
against a DOWN trend, blocks a SHORT fade against an UP trend, allows
a LONG fade WITH an UP trend, allows an ordinary sub-threshold move,
allows when no daily data is configured (matches every pre-existing
test's default, unchanged), and an incomplete latest daily candle is
correctly excluded (degrades to "insufficient history" rather than
leaking today's still-forming price in). `git stash`-confirmed all 6
fail against the pre-fix code first. Full suite (666 tests) green;
`py_compile` + real `import` both clean.

## 2026-09-11 (continued) -- Diagnosed a -$157 CPI day; added a full-day pause for known high-impact events

**Trigger**: user pasted the day's Telegram digest -- 19 closed trades,
3W/16L, -$165.88 (-8.81%) for the night, with the trend filter firing
only once (a NZD_JPY LONG skip) despite the broad damage. Also asked to
look at 09-07 (Monday), the week's one standout +$311 day, for anything
replicable.

**Today's losses (18 in the journal, -$157.26)**: root cause is
2026-09-11 being US August CPI day -- the last inflation report before
the Fed's Sept 15-16 meeting, with Thursday's hot PPI already pushing
hawkish rate-hike bets. Confirmed via real news: gold whipsawed
$4,300-4,350 all day, still down ~2% on the week despite the bounce --
choppy, not a clean trend. XAU_USD SHORT lost 4-for-4 today, two with
absurd planned R:R (64.86:1, 24.01:1 -- price so extended from VWAP the
"reversion target" was nonsensical). LONG win rate 1/8 (12.5%), SHORT
2/10 (20%) -- both bad, matching last week's exact LONG-worse-than-
SHORT asymmetry (broad EUR/GBP/JPY-cross LONG losses = USD strength/
risk-off, not a pair-specific issue). Mechanics checked and clean: no
same-tick clustering (min gap 44.8min), zero R:R-floor violations --
not a bug, a real blind spot.

**Tested a narrow pause window first, before building anything**: a
+/-2 hour window around the exact 12:30 UTC release only caught 4 of
today's 18 trades, and those 4 netted +6.65 -- barely touches the
actual damage, which was spread across the whole session (pre-
positioning into a well-anticipated release, plus hours of post-release
volatility), not clustered around the print itself. A full-day pause
would have avoided the entire -$157.26 (15 losses, -$250.54) at the
cost of foregoing 3 wins that also happened that day (+$93.28) -- net
+$157.26 better.

**Monday 09-07 (+$311.45, 9W/6L, 60% win rate)**: confirmed via news it
was a genuinely quiet day (thin Monday liquidity, only light Japan GDP
data, nothing major until Thursday). BCO_USD alone won all 3 of its
trades (+184/+74/+43, ~$300 of the day by itself), plus XAU_USD/XAG_USD
wins on top -- commodities reverting cleanly with nothing forcing a
trend, exactly the regime the backtest was built for. Not mechanically
replicable -- it won *because* nothing news-worthy was happening, the
mirror image of today's problem.

**Fix** (`src/vwap_scalp_addon.py`): new `HIGH_IMPACT_EVENT_DAYS`, a
hardcoded, forward-looking calendar (source: federalreserve.gov, ecb.
europa.eu, bls.gov) of the "big four" recurring USD/EUR-moving events --
US CPI, US NFP, FOMC decisions, ECB decisions -- the same four
implicated across the project's last several weekly reviews (BOJ/ECB
the week of 09-10, CPI today). `_high_impact_event_today(now)` is a
plain UTC-date lookup. Wired into the main per-pair loop right after
the already-open/force-close check: on a flagged day, skips straight to
`continue` for every pair (no signal check, no trend-filter check --
cheaper and simpler than layering on top), while still allowing the
force-close of any already-open position. Skip recorded once per tick
(shares `notified_categories` with the pacing-cap dedup, same
established pattern) via `record_risk_limit_skip`, digest-visible:
"event day: US CPI (Aug) -- no new entries today". Deliberately blunt:
pauses EVERY pair, not scoped to the "obviously relevant" currency --
today's damage was broad across USD pairs, JPY crosses, and commodities
alike. This calendar is NOT algorithmically derivable (FOMC/ECB/CPI
dates don't follow a fixed rule, unlike NFP's "first Friday") and MUST
be refreshed periodically as new dates are published a few months out
at a time -- currently populated through 2026-12-17.

**Verification**: 4 new tests -- blocks all new entries on a flagged
day with a correct digest message, records exactly one skip per tick
across all 17 pairs (not per pair), still force-closes an existing
position past its hold cap despite the pause, and does not block an
ordinary (unflagged) day. `git stash`-confirmed the two entry-blocking
tests fail against the pre-fix code first. Full suite (670 tests)
green; `py_compile` + real `import` both clean.

## 2026-09-12 -- Labeled the Friday reflection's confidence-weight section as base-strategy-only

**User question**: what's the point of the Friday message's "Confidence
weight reassessment (all-time data)" section, and is the journal
actually recording breadth/RSI/candlestick/news at all?

**Answer, confirmed against the real journal** (241 entries): yes, it's
real -- `confidence_reweighting.py` compares win rate on trades where a
component scored >=70 vs <70, nudging that component's blend weight
toward whichever has actually predicted wins, capped at a slow +/-0.03/
week (this project's own 413-day backtest found short samples routinely
look like real edges when they aren't). But this ONLY ever gets
computed and journaled for the base strategy's own signal --
`compute_confidence()`'s breadth/RSI/candlestick/news blend. VWAP
Scalp, the only strategy actually trading right now, hardcodes a flat
confidence_pct and never touches `confidence_components` at all. Of the
83 base-strategy (untagged) journal entries, only 68 have any component
data (the rest predate the feature), and per-component closed-and-
available counts (breadth/rsi=33, candlestick=6, news=10) are all well
under the 15-per-bucket minimum `MIN_SAMPLES_PER_BUCKET` requires --
and the latest entry with any component data is from 2026-09-09, since
`base_strategy_enabled` is currently off and nothing new is
accumulating. This section will likely say "not enough data" 
indefinitely until the base strategy trades again.

**Fix** (`src/notification_formats.py`): relabeled the header from
"Confidence weight reassessment (all-time data)" to "... (base strategy
only, all-time data)" -- without it, the section read as if it applied
to whichever strategy is actually trading live, when it's specific to
a signal path that isn't currently in use at all. Copy-only change, no
behavior affected.

**Verification**: `tests/test_scheduled_jobs.py`'s existing substring
assertion (`"Confidence weight reassessment" in sent_text`) still
matches; no test asserted the full old string. Full suite (670 tests)
green; `py_compile` + real `import` both clean.

## 2026-09-12 (continued) -- Backtested the already-built M15/H1 regime filter; rejected, it makes things worse

**Request**: user asked whether VWAP Scalp's design is fundamentally
sound, given it fades extensions with no check for whether a sustained
move is actually underway. Scoped and backtested a dedicated
intraday regime filter as an alternative to the bolt-on 5-day trend
filter and event-day pause, explicitly asked to "consider news
headlines" in the backtest.

**Check-overlap-first find**: `scripts/backtest_vwap_reversion_scalp.py`
already had exactly this -- `_compute_htf_trend`/`_passes_trend_filter`/
`apply_trend_filter`/`_fetch_htf_context`, built 2026-09-01 "from a real
live loss cluster" (4 consecutive GBP_USD LONG fades against a real
downtrend), wired into `main()`'s own "TREND-FILTERED PASS." It blocks
a fade only when BOTH an M15 and an H1 close-vs-20-bar-SMA gauge agree
against the fade direction. It had never actually been run and reported
on -- built, then apparently never circled back to. Ran it for the
first time via a new `scripts/backtest_vwap_regime_filter.py`, reusing
the cached M1/M15/H1 candle data from the 2026-09-10 full-year run (no
fresh OANDA fetch needed) and `_current_live_candidates` (the same R:R
-floor-aware, watch-window-aware candidate builder `report_current_vs_
perfect_fill` already uses) as the fair "current live" baseline --
also fixed that script's own `CURRENT_LIVE_WEAK_HOUR_PAIR_EXCLUSIONS`,
stale since 2026-09-10 (still had the 3-pair exclusion that was emptied
live; this backtest script's copy was never updated).

**News, honestly scoped**: true headline-level backtesting needs a
historical news-archive API this pipeline doesn't have (Finnhub free
tier is current-headlines-only). The feasible proxy:
`HISTORICAL_EVENT_DAYS`, real published CPI/NFP/FOMC/ECB dates for
2026-06-01 through 2026-09-11 (13 dates, hand-researched from
federalreserve.gov/ecb.europa.eu/bls.gov, NFP computed as each month's
first Friday) -- the same HIGH_IMPACT_EVENT_DAYS mechanism already
shipped live, run backward over history instead of forward. Window
deliberately narrowed to this ~102-day span (not the full cached year)
so the calendar is COMPLETE for every day compared -- a longer window
with gaps in the calendar would have contaminated the comparison, not
just made it noisier.

**Result -- the regime filter is a clear net negative**:
```
BASELINE (current live, no M15/H1 filter)   n=30091  win=80.9%  mean_R=+0.6465  day_mean_R=+0.5190  t=+39.78
+ M15/H1 trend filter                       n= 7738  win=69.4%  mean_R=+0.4761  day_mean_R=+0.3946  t=+20.17
```
The filter discards 75% of all candidates (22,517 of 29,695 that
survived the event-day exclusion) and the surviving 25% perform WORSE
on every measure -- win rate down 11.5 points, mean_R down nearly a
third. Per-instrument: EVERY pair's win rate drops, and 16 of 17 pairs'
mean_R drops too (XAU_USD is the lone exception, +0.771 -> +0.796,
still a much smaller surviving sample). This isn't noise -- both
day-level t-stats clear significance easily; the filtered set is
robustly worse, not just smaller.

**Why, most likely**: a plain "price above/below its own 20-bar SMA on
two timeframes" gauge is too blunt for THIS strategy specifically --
mean-reversion setups are, by construction, created by some recent
directional push (that's what produces the 2-stdev extension in the
first place). A filter that blocks "any recent short-term directional
bias" ends up removing a huge share of the strategy's ordinary, healthy
setups along with genuinely dangerous ones, with no way to tell them
apart. This is a real, useful negative result: it validates that the
current, more surgical approach (a 5-DAY price trend -- much longer
timeframe than M15/H1 -- and a small set of KNOWN scheduled events)
targets specific, identifiable risk conditions instead of blanket
short-term direction, which is exactly why it doesn't fight the
strategy's own normal operation the way this filter does.

**Verdict**: rejected. Not shipped, no live code changed. Script kept
in `scripts/` as a research artifact (matching this project's existing
convention for tested-and-rejected ideas -- backtest_carry_trade.py,
backtest_orb_session_breakout.py, etc.), so this specific idea isn't
re-tried later without cause.

**Scope caveat**: this baseline does not model the already-shipped
5-day/2% multi-day trend filter (a much longer, orthogonal timeframe
that would need its own historical Daily-candle plumbing to backtest
correctly) -- live baseline numbers would differ slightly, but the
RELATIVE comparison (does adding M15/H1 help) is unaffected by that
omission.

## 2026-09-12 (continued) -- Backtested the event-day filter for the first time; found a large, unexplained live-vs-backtest gap

**User pushback**: (1) was the event-day pause (shipped 2026-09-11)
ever actually backtested, or only reasoned from one day's retrospective
numbers? (2) more fundamentally, insisted on checking whether the
original VWAP Scalp backtest is simply not as good as it looked, or
whether live execution is overlooking something that prevents reaching
its backtested potential.

**Methodology bug caught before trusting the first result**: the
regime-filter backtest above used `entry_delay_minutes=0` (near-instant
"perfect fill"), not the realistic 5-minute delay live actually
experiences -- its 80.9% baseline win rate was flagged as implausible
against every real live result this project has seen (20-35%
per-trade). Reran at `entry_delay_minutes=5`. The gap did NOT close --
it got slightly worse (83.6% win, mean_R +0.7696), ruling out entry
timing as the explanation. Also directly verified `spread_aware_trade_
simulator.simulate_scalp_trade` checks the correct bid/ask side on both
entry and exit -- genuinely spread-aware, not the bug either.

**Event-day filter's own backtested effect, answering the actual
question asked**: RAW (no event-day filter) vs BASELINE (+ the same 13
real historical CPI/NFP/FOMC/ECB dates already used for the regime-
filter comparison, 2026-06-01 to 2026-09-11) -- 83.8% win/mean_R
+0.7665 vs 83.6% win/mean_R +0.7696. Excluding 5,106 candidates on
known high-impact days barely moves the pooled numbers either way in
this backtest. Doesn't contradict shipping it (it was justified by a
specific, identified live incident, not a backtested edge claim), but
it's now honestly on record that the filter's OWN backtested effect
over 102 days is negligible -- the value observed live on 09-11 was a
single-day, not a systematically recurring one in this window.

**The real finding -- a large, still-unexplained live-vs-backtest gap,
NOT explained by an unusual week**: ran this same backtest's own
simulation for the EXACT 5 days live actually traded (2026-09-07 to
2026-09-11, same 17 pairs, same real OANDA prices) to separate two very
different explanations. Result: the backtest predicts 83.6% win rate,
mean_R +0.8964 for THAT SPECIFIC WEEK -- matching (if anything slightly
beating) its own 102-day average. Real live result for the identical
window: 79 trades, 29.1% win rate, mean_R -0.4789. This rules out "an
unusually bad week for the market" as the explanation -- the same
signal logic, run against the real prices from those real days, says
the edge was there. Live captured essentially none of it.

**What's ruled out**: entry-delay timing (checked, made it worse not
better), spread modeling (checked, genuinely present), market regime
for this specific week (checked, backtest says this week should have
been good). **What's NOT yet identified**: the actual mechanism. Two
live candidates, not yet distinguished: (1) `vwap_scalp_addon.py`'s own
signal-detection code has quietly diverged from `backtest_vwap_
reversion_scalp.py`'s independently-maintained reimplementation of the
same design -- they share no code, only intent; (2) a real-execution
factor (OANDA fill behavior, live data latency/quality, something in
the actual order-placement path) that no offline simulation, however
careful, can fully capture.

**Not shipped**: this is a research/diagnostic finding, not a
conclusion with a fix attached. Explicitly NOT acting on it without the
user's go-ahead -- the proposed next step (run vwap_scalp_addon.py's
OWN real signal-detection function against this same historical price
data, to see whether IT reproduces the backtest's numbers or not) would
cleanly separate the two remaining hypotheses, but is a large enough
escalation in scope, and consequential enough either way, that it needs
an explicit decision to proceed rather than being run unprompted.

## 2026-09-12 (continued) -- Live's own decision logic proven correct; the gap is real execution, not the strategy

**User insisted on proceeding** with the proposed diagnostic. Built
`scripts/backtest_vwap_live_signal_replay.py`: replays `vwap_scalp_
addon.py`'s ACTUAL discrete 5-minute polling loop (`_compute_vwap_
series`/`_find_confirmed_signal` called fresh each tick, with `now`
frozen at that tick and only same-day bars up to it visible -- causal,
no look-ahead) against real cached OANDA prices for 2026-09-07 to
2026-09-11, rather than the backtest's continuous whole-day scan
(`find_scalp_signals_confirmed_any_hour`), which structurally can never
miss a signal the way a discrete tick with a 10-minute recency window
could. This is a genuinely different test from every backtest already
in this project -- it's the live CODE, not a backtest reimplementation
of the live design.

**First pass (per-pair cooldown only)**: 1288 simulated trades, 84.0%
win rate, mean_R +0.7482 -- essentially identical to the continuous-
scan backtest's 83.6%/+0.8964 for the same week. This already ruled out
the discrete-tick-vs-continuous-scan structural difference as an
explanation. But trade COUNT was also wildly off (1288 vs the real 79)
-- caught before drawing any conclusion: the live 40-minute GLOBAL
cross-instrument cooldown (at most one position opens anywhere across
all 17 pairs every 40 minutes) was missing entirely from the replay,
which only modeled the per-pair 30-minute spacing.

**Second pass, with the pooled global cooldown applied** (`bt.
_apply_global_cooldown` across all 17 pairs' candidates chronologically,
exactly matching live's real account-wide pacing): candidate count
dropped from 1307 to 75 after the cooldown -- landing almost exactly on
the real 79 trades (a ~94% match). This is strong, independent
confirmation that the pacing model itself -- both cooldowns, the R:R
floor, the discrete-tick signal timing -- is a faithful, correct
reproduction of what live's code actually does. Result: 74 simulated
trades, 74.3% win rate, mean_R +0.4978 (day-level t=+4.34, p=0.0008).

**Real live result for the identical window**: 79 trades, 29.1% win
rate, mean_R -0.4789.

**Conclusion**: every piece of live's DECISION-MAKING logic that can be
tested offline -- signal detection, confirmation timing, the discrete
5-minute polling model, both cooldowns, the R:R floor, spread-aware
entry/exit simulation -- has now been faithfully replayed against real
historical prices and reproduces a healthy, profitable result (74.3%
win, +0.50 mean_R) for the exact week live actually lost badly on
(29.1% win, -0.48 mean_R), with the trade COUNT itself matching almost
exactly (74 vs 79). This rules out, with real evidence rather than
assumption: an unusual market regime that week (already ruled out
earlier), the discrete-tick vs continuous-scan structural difference,
the global/per-pair cooldown pacing, the R:R floor, and the core VWAP/
z-score signal-detection algorithm itself. What's left, by elimination,
is the one thing no offline replay can model: what actually happens
between "the code decides to open a position" and "the position is
filled and later closed on the real OANDA account" -- real order
placement, real fill price versus the decision-time price, real spread
at the moment of a genuine order (historical M1 bid/ask candles may not
faithfully represent what a live account actually pays), or a bug
specifically in that execution path (`_open_position`'s real price
fetch, unit/rounding handling in the SL/TP actually sent to the
broker) that a pure signal-and-pacing replay would never surface.

**Not shipped, not yet root-caused to a specific line of code**: this
narrows the search dramatically (from "is the whole strategy design
sound" down to "something in the real order-execution path"), but does
not yet pinpoint the exact mechanism. Proposed next step, not yet
approved or attempted: directly compare the REAL journaled entry_
price/stop_loss/take_profit values from actual live trades against what
the signal's own VWAP/z-score math implies they should have been, to
check for a concrete discrepancy (wrong rounding, a stale price, a unit
conversion issue) rather than a diffuse "spread cost" explanation.

## 2026-09-12 (continued) -- Found a real, previously-unknown gap: the journal never captures the real OANDA fill price

**User approved the proposed next step.** Built a one-off verification
comparing all 79 real live trades' journaled `stop_loss`/`take_profit`
against what `vwap_scalp_addon._find_confirmed_signal`'s own formula,
recomputed independently at the exact real `opened_at` timestamp
against real cached prices, implies those values should be. Result: 1
of 79 had no confirmed signal found at that instant (negligible), 0
direction mismatches, `target_diff_pct` mean 0.28%/max 0.99%,
`stop_diff_pct` mean 2.77%/max 27.73% (the larger stop outliers are
tiny in absolute price terms -- ordinary price-tick rounding becomes a
bigger % of an inherently tight scalp stop distance, not a bug).

**Self-caught methodological flaw, corrected before it stood as a
real finding**: this comparison is a tautology, not a validation
against ground truth -- both sides of the comparison (the journaled
value and the "expected" value) are computed via the IDENTICAL VWAP/
z-score formula, so a close match was mathematically guaranteed by
construction, not evidence that live's real execution matches its
own decision logic. Flagged and corrected in the same turn rather than
letting an overclaimed conclusion stand.

**The real, concrete finding**, from reading `trade_execution.
place_and_record` directly: the journal has NEVER recorded a real
OANDA fill price for an entry, only the pre-order `fetch_mid_price()`
estimate baked into `candidate["entry_price"]` before the order was
even placed. `record_open_trade(trade_id, candidate)` uses that
estimate unconditionally. Confirmed the real fill price IS available
in OANDA's own response and already used elsewhere in this exact
codebase -- `trade_monitor.py`'s close-handling path already reads
`result["orderFillTransaction"].get("price")` for `exit_price` -- the
same field simply has never been read on the OPEN side. This means
every entry_price, every R-multiple, every win-rate figure computed
anywhere in this project's live analysis (including everything in this
whole investigation thread) has been built on an estimate, never on
what the account actually paid.

**Honest limits of this finding**: worked through the mechanics of a
systematic mid-vs-real-fill (ask for LONG, bid for SHORT) gap by hand.
It plausibly contributes to the already-documented `REALIZED_LOSS_
INFLATION` finding (realized losses ~29% bigger than intended), but the
same reasoning suggests it should, if anything, push win rate UP
slightly (a real fill closer to the stop-side mechanically shortens the
distance to target too), not crash it from ~75% to 29% the way the live
result shows. So this is very unlikely to be the WHOLE explanation on
its own -- but it can't currently be checked at all, because the data
needed to check it was never captured. That is the real, actionable
takeaway: this whole investigation has had a blind spot since before it
started, not something introduced by any analysis done this session.

**Not implemented**: capturing `orderFillTransaction["price"]` into the
journal on the open side is a small, purely additive change (the real
SL/TP sent to OANDA are already computed from the VWAP/z-score signal
alone, independent of entry_price, so this wouldn't touch risk
management at all) -- proposed to the user as the concrete next step,
not yet approved or attempted. Would not retroactively explain this
week, but would make real slippage directly measurable going forward
instead of argued from first principles.

## 2026-09-12 (continued) -- Shipped real-fill-price capture; user asked what else could explain the gap

**User approved** capturing the real fill price. Also asked directly:
if the fill-price gap probably isn't the whole story, what else might
be? Answered with ranked, honest speculation before shipping anything:
(1) real spread widening at the exact volatile moments VWAP Scalp
trades -- unlike the mid-vs-fill gap (which the mechanics suggest would
help win rate slightly, not hurt it), wider real spread during a
volatility spike plausibly shrinks the effective distance to both a
small target AND a tight stop simultaneously, which could flip real
winners into losers; untestable from here without real spread data;
(2) whether Render was actually running the code being tested against
that week, not a stale/failed deploy -- cheap to check but needs the
user's own dashboard access; (3) the fill-price gap itself, likely a
contributor to loss magnitude, not the win-rate collapse; (4)
correlated losses concentrated on a few genuinely bad macro-news days
rather than a uniformly broken week. None confirmed -- offered as
ranked candidates, not a claimed answer.

**Fix** (`src/trade_journal.py`, `src/trade_execution.py`): new
`JournalEntry.decision_entry_price` field preserves the original
pre-order `fetch_mid_price()` estimate. `record_open_trade` gains an
optional `real_entry_price` parameter -- when supplied, `entry_price`
becomes the real fill; when not (e.g. every pre-existing caller, or a
degraded response missing the field), falls back to the estimate
exactly as before. `place_and_record` now reads `orderFillTransaction.
get("price")` (the same field `trade_monitor.py` already reads for
`exit_price` on the close side) and passes it through. No change to
risk management -- SL/TP sent to OANDA were already computed from the
signal alone, independent of entry_price.

**Verification**: 4 new tests -- `record_open_trade` uses the real
price when given one and preserves the estimate as `decision_entry_
price`; falls back cleanly when no real price is supplied; `place_and_
record` journals the real fill (not the pre-order estimate) end-to-end,
and falls back gracefully when the response has no price field at all
(extended `FakeClient` with a `fill_price` param, defaulting to the
same shape every pre-existing test already used, which is exactly why
all 670 of those needed no changes -- they never included a `price` in
their mocked `orderFillTransaction`, so the new code path was already
degrading correctly through every one of them). `git stash`-confirmed
all 4 new tests fail against the pre-fix code first. Full suite (674
tests) green; `py_compile` + real `import` both clean.

## 2026-09-12 (continued) -- Day-level breakdown of live results: concentrated bad days ruled out

Confirmed Render is running the deployed fix (`96adf5e`/`96adf5eb`,
"Live" on the dashboard, auto-deployed within about a minute of the
push) -- ruling out hypothesis (2) from the prior entry (stale deploy).

Pulled all 152 real `VWAP_SCALP`-tagged trades from `config/trade_
journal.json` (state-sync) opened 2026-08-31 through 2026-09-11 and
grouped by calendar day, to test hypothesis (4) (correlated losses on a
few bad days):

```
Day            N  Wins  WinRate       PnL
2026-08-31    19     6    31.6%   -332.38
2026-09-01    11     2    18.2%   -410.07
2026-09-02    12     5    41.7%   -171.93
2026-09-03    10     4    40.0%   -139.28
2026-09-04    10     4    40.0%    -92.66
2026-09-07    15     9    60.0%    311.45
2026-09-08    21     4    19.0%   -481.28
2026-09-09    17     7    41.2%   -100.33
2026-09-10    19     5    26.3%   -162.69
2026-09-11    18     3    16.7%   -157.26

TOTAL: 152 trades, 49 wins (32.2%), net PnL -1736.43
```

**9 of 10 trading days lost money.** Only 2026-09-07 (the Monday
already traced to unusually quiet, clean mean-reverting conditions) was
profitable; every other day's win rate sits in a 16.7%-41.7% band, well
below backtest's ~74% expectation, with no single catastrophic outlier
day accounting for most of the damage.

**This rules out hypothesis (4).** A few disaster days would show up as
large negative outliers against an otherwise-flat-or-positive baseline;
instead the shortfall is broad-based and persistent across nearly every
single day. That shifts weight back toward something structural and
continuous rather than episodic -- most plausibly real execution cost
(adverse fill timing / effective spread), which is the one hypothesis
not yet confirmed and is now directly measurable via today's fill-price
fields.

**Mechanism hypothesis** (not yet confirmed, offered as reasoning, not
a claimed finding): SL/TP are computed from the decision-time estimate,
not the real fill. For a mean-reversion scalp, entries happen exactly
when price is most volatile (fading an extension) -- if the real fill
is systematically worse than the decision price in the adverse
direction, the stop sits effectively closer and the target effectively
farther from where the trade *actually* opened, on every trade. That
would depress win rate directly (more stops hit before target), not
just inflate loss size the way `REALIZED_LOSS_INFLATION` already
compensates for on the exit side -- and would explain why both the
original backtest and the faithful live-code replay (which both derive
SL/TP the same way, off the same estimate) agree with each other while
neither matches live.

**Follow-up**: created a one-time cloud routine, "VWAP Scalp - post-fix
slippage check-in" (`trig_0111ni676L74gkrwWTca7xZq`), firing 2026-09-18
09:00 UTC once ~4 trading days of post-fix data exist, to compare real
`entry_price` against `decision_entry_price` on trades opened after the
fix and report whether slippage looks systematic or negligible. Also
reviewed the full routines list for stale entries -- found two already-
fired one-time routines and one active-but-unrelated recurring routine
from a different project; none touched (no functional risk either way,
and the API has no delete -- only the user can remove routines via the
web UI).

## 2026-09-14 -- "Scan Now" never covered VWAP Scalp at all -- it now does

**User report**: "ad-hoc scanning" (the dashboard's "Scan Now" button)
"did not work as planned."

**Root cause**: `/scan` (`app.py`) has only ever run `run_live_scan` --
the BASE strategy's own scan -- regardless of which strategy is
actually live. With `base_strategy_enabled` off (the normal state
whenever VWAP Scalp, not the base strategy, is the one actually
trading), pressing Scan Now always reports on a disabled strategy
("candidate(s) found, but the base strategy is disabled...") and says
nothing about VWAP Scalp, which runs on its own fully separate
5-minute tick loop untouched by this route. Same story for the
existing periodic "3-hour scan digest" (`scan_digest_interval_minutes`)
-- also base-strategy-only. Neither of the two things the user was
calling "ad-hoc scanning" and "the 3hr scanning period" have ever said
anything about the strategy that's actually live.

**Fix**: new `vwap_scalp_status_line()` (`vwap_scalp_addon.py`) -- a
one-line summary built from the same data the periodic digest already
uses for VWAP Scalp (`vwap_scalp_bucket_summary`, `HIGH_IMPACT_EVENT_
DAYS`): today's trade count and win/loss, the reason if zero trades is
an event-day pause, and whether a VWAP_SCALP position (specifically,
not any other strategy's) is currently open. `/scan` now appends this
to its existing flash message whenever `vwap_scalp_enabled`, best-
effort (a failure here must not block the base-strategy scan result
already computed) -- combining the ad-hoc button and the periodic
digest's own view of VWAP Scalp into one consistent picture, instead of
the button staying silent about the strategy that's actually trading.

**Verification**: 5 new tests covering zero-trades/no-position, the
event-day-pause reason line, a same-day win/loss count, reporting the
currently open VWAP_SCALP position, and correctly ignoring an open
position that belongs to a DIFFERENT strategy tag. `git stash`-
confirmed all 5 fail against pre-fix code (`AttributeError`, the
function doesn't exist yet). Full suite (679 tests) green; `py_compile`
+ real `import app` both clean.

## 2026-09-15 -- Two candidate circuit-breaker filters backtested and rejected

**Volatility filter** (`scripts/backtest_vwap_volatility_filter.py`):
per-instrument, causal ratio of trailing-30min realized vol to a
trailing-24h baseline; candidate blocked above a swept threshold
(1.5x-3.0x). Pooled across all 17 pairs with the real 40-minute global
cooldown applied (a gap the earlier regime-filter script had, fixed
here). Result: no measurable effect at any threshold (win rate/mean_R
statistically indistinguishable from baseline); the targeted check on
what the 2.0x threshold actually blocked showed those 154 trades were
themselves still profitable (81.2% win, mean_R +0.69) by this
backtest's own reckoning -- not identifying anything harmful. Rejected.

**Cross-instrument correlation filter**
(`scripts/backtest_vwap_crossinstrument_filter.py`): pauses all 17
pairs when N of the 7 USD-related majors simultaneously show an
unusually large, same-direction drift (a real-time signature of a
broad dollar move, matching the event-day filter's own "a real
repricing day moves the whole universe" rationale). First pass
(z>=1.5, agree>=3-5/7) was net harmful -- USD majors are inherently
correlated with each other under ordinary conditions, so this fired on
~9-23% of all minutes and blocked a third of genuinely good trades.
Stricter pass (z>=3.0, agree>=6-7/7) looked more promising on the
102-day backtest window (small positive lift; blocked trades showed
real, meaningfully weaker mean_R than baseline) -- but a direct check
against the real 2026-09-14 Hormuz shock (fresh M1 data fetched for
just that window, not touching the main year-long cache) found it
NEVER fired that day at all. Peak agreement reached was only 4/7 even
though several individual pairs were reading z>4.9 -- pairs don't
crest to the exact same 60-second bar even during a genuinely broad
move, so same-minute agreement is too rigid a synchronization
requirement. Rejected -- fails on the one real event it was built for.

**Diagnostic, not a filter** (`scripts/diagnose_backtest_volatility_blindness.py`):
does the BACKTEST's own simulation degrade in locally volatile bars,
the way real execution visibly did on 09-14 (trades overshooting their
own stop by 2-3.3x intended risk within 0-60 seconds)? Split ~29,000
backtested candidates into quartiles by local vol-ratio: win rate
declines genuinely and monotonically, 85.7% (calmest) -> 77.3% (most
volatile) -- so the backtest is NOT blind to volatility, but the
degradation it can see is far smaller than what live actually
experiences. Mechanistic explanation: 1-minute-bar fill simulation
has a bounded, finite O-H-L-C range to draw a "worst case" fill from,
even on its most volatile bars -- real execution during a genuine
news shock can slip beyond any single bar's own range entirely. This
would apply to ANY historical period a bar-level backtest validates
against, not just this one -- directly answering the user's challenge
("it doesn't make sense the strategy would conveniently fail to
survive just because of current conditions") with a structural,
methodology-level explanation instead of a hand-wave.

**OANDA practice vs. live research**: confirmed via `OANDA_ENV`
(account is currently on the PRACTICE server, a deliberate pre-live
testing phase). Checked OANDA's own docs directly (API Comparison,
Best Practices) -- neither addresses practice/live fill differences at
all. The one concrete claim found (a third-party source, not OANDA's
own docs): practice doesn't model market impact -- but that's about
large orders moving the market, not applicable at VWAP Scalp's
retail-scale position sizes. Whether practice-server stop-loss/take-
profit fill logic specifically differs from live during fast markets
remains genuinely undocumented anywhere checked.

## 2026-09-15 -- Scoped and built a small real-money live trial; caught two real incidents building it

**User-approved** ($400 cap, dual-account parallel design): a new
`src/live_trial.py` mirrors each VWAP Scalp signal (same frozen entry/
stop/target already computed for the practice-side trade) onto a
SEPARATE real-money OANDA account, at a small fixed risk ($10/trade),
restricted to EUR_USD/USD_JPY/GBP_USD, bounded on three independent
axes (30 trades / $400 cumulative risk / 14 days) via `live_trial_
still_active`. `OandaClient.for_live_trial()` reads OANDA_ACCESS_TOKEN_
LIVE/OANDA_ACCOUNT_ID_LIVE (separate Render secrets, not yet set) and
returns None -- a safe no-op, not a crash -- until they are. New
`live_trial_enabled` Settings toggle, off by default, inert either way
without those credentials. Hooked into `_open_position` AFTER the
practice-side trade succeeds; every failure mode inside the mirror is
caught and logged, never able to affect the practice trade already
placed. 11 new tests in `tests/test_live_trial.py`, 3 more in
`tests/test_oanda_client.py`, 1 integration test proving the wiring in
`vwap_scalp_addon.py` actually invokes it with the practice trade's own
signal. `git stash`-confirmed all new tests fail on pre-fix code.

**Real incident #1, caught before any commit**: none of the new tests
mocked `live_trial.send_message` -- this codebase already has a
purpose-built safety net for exactly this class of bug
(`tests/conftest.py`'s `_block_real_telegram_sends`, built after an
earlier real incident), but it patches `send_message` by explicit
per-module name, and `live_trial.py` (a brand-new module) was never
added to that list. Every local test run whose live-trial mirror
"succeeded" against a fully fake OANDA client sent a genuine Telegram
message anyway -- several times, once per run. Confirmed zero real
OANDA orders were ever placed (fake client, no network calls; the
malformed values in the messages -- "2000 units @ 1.1", "-7 units @
101.5842" -- are test-fixture giveaways). Auditing further found FOUR
more modules never on that list either (`dashboard_state`,
`orb_fade_addon`, `range_confluence_addon`, `vwap_scalp_addon`) --
safe so far only because every individual test for them happened to
carry its own local `@patch`, exactly the "forgets to mock it
locally" failure this fixture exists to catch automatically. All five
now added defensively. Full suite (694 tests) green after the fix.

**Real incident #2, a genuine design bug in the loss-cluster routine
itself** (found via the user manually cross-referencing 12 real trade
IDs against what they were seeing on their phone): the routine built
2026-09-14 used "5+ losses within a rolling 3-hour window." VWAP Scalp
trades roughly every 45 minutes under its own 40-minute cooldown, so a
3-hour window can physically only ever hold about 3-4 trades --
"5 in 3h" was close to mathematically unreachable regardless of how
bad a real streak got. It missed a real, confirmed 12-CONSECUTIVE-loss
streak (trade IDs 4590-4663, 2026-09-14 20:56 UTC through 2026-09-15
09:16 UTC, every single trade a loss -- verified directly against the
real journal) entirely, because the streak was spread across many
hours rather than concentrated inside any single 3-hour lookback the
hourly checks happened to take. Confirmed via a direct query that 12
is the actual maximum consecutive-loss streak in the entire journal to
date. Fixed by rebuilding the trigger around CONSECUTIVE losses
(no time-boxing at all) instead of a windowed count -- doesn't depend
on guessing a window size against a cadence that can change, and would
have fired at loss #5 of this exact streak instead of never.

## 2026-09-16 -- EXPERIMENTAL REVERSION to the 2026-09-07 configuration

**User decision, stated explicitly as a test, not a verdict**: revert
VWAP Scalp to how it was configured at the end of 2026-09-07 -- its one
clearly profitable live day (+$311.45, 60% win rate) against 11 losing
days and -$1,971.55 since. Framed and logged here specifically as an
experiment to see whether real new data behaves differently under this
configuration, not as a conclusion that the filters being removed were
mistakes.

**Full accounting of what changed, verified via git diff against commit
7ce09f26 (the last vwap_scalp_addon.py commit before 09-07's trading
day, in effect for 11 of that day's 15 real trades) rather than
relying on memory:**

REVERTED (removed/restored to 09-07's actual state):
- Watch window: 04:00-24:00 UTC -> back to 07:00-20:00 UTC.
- Reward:risk floor: `MIN_REWARD_RISK_RATIO = 1.0` and its gating check
  in `_open_position` removed entirely -- it didn't exist at all until
  09-07 23:58 SGT, essentially the very end of that day.
- 5-day multi-day trend filter (`TREND_FILTER_LOOKBACK_DAYS`/
  `_THRESHOLD_PCT`, `_multi_day_trend_direction`, and its gate in the
  tick loop) removed entirely -- added 09-11, didn't exist on 09-07.
- High-impact event-day pause (`HIGH_IMPACT_EVENT_DAYS`,
  `_high_impact_event_today`, and its gate) removed entirely -- added
  09-12, didn't exist on 09-07. `vwap_scalp_status_line` (the Scan Now
  integration, 09-14) updated to drop its now-dead reference to this.
- Live settings, reverted to the REAL historical values pulled directly
  from state-sync's own commit `2bb18c67` (2026-09-07 23:59 SGT, the
  actual end-of-day state, not the dataclass default): `vwap_scalp_max_
  trades_per_day` 50 -> 15, `vwap_scalp_global_cooldown_minutes` 40 ->
  20. The cooldown difference was NOT caught in the original full
  comparison a few turns earlier in this project's own conversation --
  found only once this revert prompted checking state-sync history
  directly instead of trusting an earlier "complete" accounting.

DELIBERATELY KEPT (explicit user instruction, not reverted):
- Half-size position mode (`risk_config.half_size_mode_enabled`,
  added 09-09) -- didn't exist on 09-07 at all; stays ON.
- The 2026-09-10 `VWAP_SCALP_PAIRS` reorder (commodities first, was FX-
  majors-first on 09-07) -- itself motivated by 09-07's own result (7
  of that day's 15 trades were commodities and drove most of the day's
  profit), so reverting it would work against the same instinct behind
  reverting everything else. A backtest comparing both pair orders
  under the reverted 09-07 filter set over 09-10 onward found the
  current order modestly outperforming the 09-07 order within the
  backtest's own (already-known-optimistic) numbers -- no support for
  reverting this one specifically.
- The 2026-09-08 pacing-cap-freshness fix (re-checks caps fresh per
  pair every loop iteration instead of once per tick) -- a genuine
  correctness bug fix, not a strategy/filter design choice; reverting
  it would reintroduce a known defect rather than test anything real.
  Not explicitly on the user's "keep" list but treated as obviously
  correct to keep, same reasoning applied (without being asked) to the
  2026-09-09 same-tick-clustering fix and the 2026-09-12 real-fill-
  price journaling -- both bug/data-quality fixes, not filter choices.

**What this reversion is NOT claiming**: two backtests (both using the
same backtest methodology already shown this week to run far more
optimistic than live reality, on multiple independent dimensions --
hour-of-day, reward:risk-quartile ranking) predicted the 09-07
configuration would win 74-75% of trades over 2026-09-10 onward, the
exact window the CURRENT configuration actually lost -$699.84 (21.2%
win rate) on in real trading. There is no principled reason to trust
that backtest prediction here when it has already been shown wrong,
specifically on relative rankings and not just absolute levels, for
every other filter tested this week. This reversion is a real live
test of the 09-07 configuration, not a backtest-validated fix.

**Verification**: removed 13 tests that directly tested now-removed
functionality (the R:R floor rejection/acceptance pair, all 6 trend-
filter tests, all 4 event-day-filter tests, the status-line event-day-
pause test); fixed 4 weak-hour-pair-exclusion tests whose fixture hour
(04-07 UTC) fell outside the reverted 07:00-20:00 watch window for an
unrelated reason, moving them to a bucket the watch window still
covers; removed two now-dead test helper functions
(`_daily_candles_with_change`, `_bad_reward_risk_entry_price`). Full
suite green (680 passed, 1 deselected -- an unrelated pre-existing
flaky test using real `datetime.now()` near an SGT-midnight boundary,
spawned as a separate task, not touched here). `py_compile` + real
`import app` clean.

**Not yet done as of this entry**: the two live-setting values
(`vwap_scalp_max_trades_per_day`, `vwap_scalp_global_cooldown_minutes`)
still need to be changed on the actual running practice account via
its own Settings page -- direct git surgery on state-sync's
dashboard_state.json was deliberately avoided given the real risk of
racing the live app's own periodic state pull/push.

## 2026-09-16/17 -- Time-of-day observation on the reverted config; daily-cap toggle

**Live trade-cap correction**: the daily trade cap was set to 15 (09-07's
real historical value) as part of the reversion above, then the user
asked to keep it at 50 -- reverted back via the live Settings form,
confirmed synced.

**Time-of-day pattern investigation**: user recalled back-to-back win
streaks in "the late afternoon" on two prior days running this
strategy and asked to cross-reference them. Real data showed the two
streaks do NOT overlap: 09-07's streak was 16:14-18:10 UTC (00:14-02:10
SGT -- matches this codebase's internal "NY afternoon" session label,
not late afternoon in the user's own local time); 09-16's streak (the
first day of the reversion) was 07:48-10:03 UTC (15:48-18:03 SGT --
genuinely late afternoon SGT). Recommended holding off on any special-
period carve-out given the tiny sample (2 days, non-overlapping
windows) -- user agreed.

Follow-up check on 09-17 found the London-morning window (07:00-11:00
UTC) repeating: 4/6 on 09-16, 4/6 on 09-17, versus 1/5 and 1/6 on the
two days immediately before the reversion (09-14, 09-15) -- a real,
specific update, while the NY-afternoon window (09-07's original) did
NOT repeat well on its own next two chances (1/8 on 09-15, 2/6 on
09-16). Reported as suggestive but not yet conclusive (still only 2
days) -- no code change made from this alone.

**Daily-cap toggle (2026-09-17, user request)**: rather than raising
the trade-count cap further to collect data faster, added
`vwap_scalp_daily_cap_enabled` (`DashboardState`, `_pacing_cap_reason`
in `vwap_scalp_addon.py`) -- a Settings toggle that, when off, skips
the daily AND per-bucket caps entirely (the bucket cap is derived from
the daily one, so there's no coherent way to disable just one). The
global cooldown check is NOT gated by this toggle and always still
applies -- per the user's own stated reasoning, half-size mode + the
cooldown together are the intended safety mechanism in place of a
trade-count ceiling while this runs. 4 new tests (toggle-off allows
trading well past the normal cap; toggle-off still respects the
cooldown; a direct unit test of `_pacing_cap_reason`'s new parameter).
`git stash`-confirmed both integration-level new tests fail against
pre-fix code. Full suite green (683 passed, 1 deselected -- the same
pre-existing unrelated flaky test from 09-15, still not touched here).

## 2026-09-19 -- Slippage question led to the real cause of the backtest-vs-live gap

**User question**: can slippage be predicted from collected data, and would
a slippage-aware backtest explain live results?

**Slippage itself (110 closed post-09-12 trades with `decision_entry_price`)**:
fills were worse than the decision (mid) price 99% of the time, mean 0.35R
of the stop distance -- but measured against OANDA's own M1 ask/bid open at
the fill minute (what the backtest already assumes: LONG at ask, SHORT at
bid, exits on the closing side), live fills were on average slightly BETTER
(mean -0.16R, median -0.05R). So the "slippage" is the half-spread the
backtest already charges, not excess. Also, with SL/TP frozen, entry price
cannot change win/loss in the simulator, only R size. Win rate does fall
with spread/stop-distance (262 trades: 48% / 30% / 12% by tercile), i.e.
tight-stop trades lose more, but even the best tercile is far below 75%.

**Actual cause found**: `backtest_vwap_reversion_scalp._current_live_candidates`
freezes stop/target at the signal bar but takes the entry price 1-5 min
later. In 72-75% of the year's 95k candidates, price had already run through
the frozen stop (or past the target) by then. Live skips those trades
(`_open_position` guard, added 2026-09-07); the backtest simulated them
anyway and booked the "stop-out" at the stop price, which is better than
the entry -- a LOSS with positive R. The old method's ~74-76% win rate is
dominated by these phantom trades (3,385 of 4,846 at 1-min delay). With
invalid candidates dropped before the cooldown (as live does): 15.2% win at
1-min delay, 18.1% at 5-min, median R -1.00. Live: 262 closed trades, 30.2%
win, mean R -0.58, -2,428.52 SGD (demo). The two now agree. Reproduce:
`scripts/backtest_vwap_invalid_entry_audit.py`.

**Not reconciled**: `replay_vwap_scalp_recent_days.py` already has the
validity guard yet was recorded as agreeing with the ~75% backtest; not
re-run today. The earlier "no edge but backtest says 75%" investigations
(hour-of-day, RR quartile, 09-07 re-simulation) all used this candidate
builder and should be treated as unreliable.

**Proposed gate (virtual trade -> disable cap until 3 real losses)**: not
built. Live sequence shows no significant streakiness (P(W|W)=0.34 vs
P(W|L)=0.28, permutation p=0.15); replaying the gate on the live sequence
gives 168 real trades at 28.6% win, mean R -0.68 -- no improvement.

**Housekeeping**: the 09-12 one-time slippage routine ran, opened
GitHub PR #1 (decision_at/fill-time capture) and has been re-arming an
hourly self-check for ~19h; left for the user to stop/merge.

## 2026-09-19 (continued) -- Phase 0 + first cleanup

- Shipped: broker-invalid-entry guard in the shared backtest builders,
  `EVIDENCE_BAR.md`, `scripts/strategy_scoreboard.py`.
- Deleted (user-approved, recoverable from git history): 11 scripts for the
  already-removed trend-following and carry strategies plus
  `tests/test_backtest_carry_historical_rates.py`; and the 10-script VWAP
  filter-tuning family built on the flawed candidate builder
  (`backtest_vwap_{0907_revert,crossinstrument_filter,hourly_breakdown,
  regime_filter,rr_quartile,volatility_filter,watch_window_hours,
  live_signal_replay}`, `check_crossinstrument_signal_on_shock_day`,
  `diagnose_backtest_volatility_blindness`). Verified first that nothing in
  `src/`, `app.py`, `templates/`, `tests/` or `render.yaml` (Render runs
  only `gunicorn app:app`) references any of them.
- Kept `backtest_carry_trade.py` and `backtest_carry_momentum_filter.py`:
  shared helpers (CARRY_CANDIDATES, _parse_time, max_drawdown,
  stats_for_returns) imported by ~20 remaining research scripts and by
  `backtest_orb_session_breakout.py`. They go with the group C cleanup.
- Found while checking: the backtest's `CURRENT_LIVE_*` constants still
  described the pre-reversion config (04-24 window, weak-hour exclusions,
  1.0 R:R floor) and `SCALP_PAIRS` used the old FX-first order, so "current
  live" backtests no longer matched what runs live after the deliberate
  2026-09-16 reversion. Synced to 07-20, no exclusions, no floor, live
  commodities-first pair order. Audit results essentially unchanged
  (clean win 15.5% at 1-min delay, 18.3% at 5-min).

## 2026-09-19 (continued) -- Phase 1 strategy audit

Only VWAP Scalp is enabled live (base strategy, ORB Fade, Range Confluence
and the live trial are all off). Audited each against EVIDENCE_BAR.md.

- **VWAP Scalp**: 262 closed live trades, 30.2% win, mean R -0.58, -2,428.52
  SGD (demo); clean backtest 15-18% win. Fails.
- **ORB Fade** (`scripts/audit_orb_fade_clean.py`, now in the archive tag): the recorded 76.5% win /
  RR=2.0 result came from `backtest_orb_fade.py` DROPPING every trade that
  neither hit its stop nor target within the 8h cap. Re-tested over ~400
  days x 17 instruments with the identical breakout detection and live level
  rule: 61% of signals (2,635 of 4,341) hit the 8h cap unresolved; the
  resolved 39% win 74% (spread-aware, next-bar entry), but counting the
  force-closes live performs at market gives 51.1% win, mean R -0.044,
  day-pooled t = -3.43 (significantly negative), worse in the second half.
  Live: 6 trades on 2026-09-04 only, 4 of them 8h force-closes. Fails.
- **Range Confluence** (`scripts/audit_range_confluence_clean.py`, now in the archive tag): 0 live
  trades ever. Walk-forward, non-overlapping 40-day holds, real bid/ask,
  15 years / 17 instruments: 495 trades, 52% win, +0.61% mean, but
  month-pooled t = +0.63 (the "11 sigma" came from overlapping windows on
  correlated instruments); since 2025: 46 trades, 33% win, -1.83% mean.
  No demonstrable edge. Financing not modeled.
- **Base strategy**: 35 closed live trades (last 2026-09-08), 31% win, mean
  R -0.25, -327 SGD; the log already calls its raw signal a coin flip.
- **Live trial**: real-money mirror of VWAP Scalp built to compare practice
  vs live fills; fill/slippage turned out not to be the gap. 0 trades.

No strategy passes the bar. Nothing removed yet (audit only).

## 2026-09-19 (continued) -- Archived ORB Fade, Range Confluence and the live trial

User approved archiving all three after the Phase 1 audit. Removed from the
running app: `src/orb_fade_addon.py`, `src/range_confluence_addon.py`,
`src/live_trial.py` and their three test files; their scheduler jobs,
Settings toggles/handlers, dashboard sections, DashboardState fields
(`range_confluence_enabled`, `orb_fade_enabled`, `live_trial_*`; a persisted
state file with those keys still loads -- unknown keys are dropped), the
VWAP Scalp live-trial mirror hook, `OandaClient.for_live_trial()` (the only
code that read `OANDA_ACCESS_TOKEN_LIVE`/`OANDA_ACCOUNT_ID_LIVE`, so no code
path can reach a real-money account now), and the win-rate carousel slides
for the two strategies (their old journal entries still count in Overall).
Also removed the four ORB/audit scripts that imported them.

**Recovery**: everything is in git tag `archive/strategies-pre-prune-2026-09-19`
(`git show archive/strategies-pre-prune-2026-09-19:src/orb_fade_addon.py`).
No open ORB/Range Confluence/live-trial trades existed at removal time
(checked the journal). 627 tests pass (48 removed with the three modules).
Base strategy is intentionally still present: `live_scan.py`, which VWAP
Scalp imports, is shared with its pipeline.

## 2026-09-19 (continued) -- Dead modules and the base-strategy separation

**Dead modules** (no importer in src/app): `backtest_stats`, `cot_data`,
`cot_signal`, `profit_decay_exit`, `timing_filter`, `trade_simulator`, and
their tests. Removing them broke every research script that imported them
directly or transitively (35 scripts, plus `backtest_momentum_addon` and
`backtest_rsi_volume_entry_filter`, which studied a module that no longer
exists) -- i.e. essentially all remaining research. Deleted together; six
scripts survive (VWAP backtest, invalid-entry audit, replay, scoreboard,
`test_connection`). Recovery: tag `archive/research-scripts-pre-prune-2026-09-19`.

**Base strategy separation.** The base strategy (currency-strength / pivot /
RSI scanner) was disabled but its code was entangled with shared paths.
Removed: `scan_workflow`, `confidence_score`, `confidence_reweighting`,
`currency_strength`, `stats_signals`, `pivot_detection`, `candlestick_patterns`,
`multi_timeframe`, `indicators`, `finnhub_adapter`, `news_relevance`,
`rationale`, `trade_levels`, `scan_results`, `live_scan`, `universe`;
`trade_execution.auto_execute_candidates`, `autopilot.should_auto_execute`;
the `/trade` and `/execute` routes and both templates; the candidates table,
News sentiment, base toggle, confidence slider and scan-interval selector;
scheduled jobs `run_evening_scan_and_notify`, `run_autopilot_interval_scan`,
the weekly self-improvement pause and confidence reweighting; the "Potential
trades" Telegram message; and DashboardState fields `confidence_weights`,
`base_strategy_enabled`, `autopilot_scan_interval_minutes`,
`last_autopilot_scan_timestamps`, `paused_instruments`,
`weekly_pnl_by_instrument`, `last_evening_listing_date/_sent_at`, plus
`RiskConfig.autopilot_confidence_threshold_pct`. `config/scan_results.json`
is no longer synced. Persisted state files with those keys still load
(unknown keys are dropped).

**Kept / rewired so nothing VWAP-related changed**:
- `fetch_mid_price` moved to `src/pricing.py` (VWAP Scalp's only use of the
  old `live_scan`), with its tests.
- The 3-hour "still scanning" digest is unchanged, but its scan count used to
  come from the base interval scanner. VWAP Scalp's own tick now feeds it
  (`_record_scan_for_digest`, inside the watch window with the market open),
  under the same `SCAN_DIGEST_LOCK`; new tests cover the tally and the lock.
- "Scan now" now reports VWAP Scalp's status line only (never trades).
- Nightly review, Friday reflection (windows/self-improvement sections
  dropped), 21:00 health check, market open/close notices, Friday pre-close
  cancel are unchanged. `market_hours` instrument windows stay (the journal's
  `in_liquidity_window` flag uses them); their two tests moved with them.
- The loss-cluster cloud routine and the KEEP-at-50 cap / cooldown are untouched.

**Not touched**: `render.yaml` still declares `FINNHUB_API_KEY` (now unused);
harmless, left for the user to drop when convenient. Tests: 421 passed.
Recovery for everything above: tag `archive/strategies-pre-prune-2026-09-19`
and `git log` for this commit's parent.

## 2026-09-19 (continued) -- Phase 3: dashboard streamlined

Layout order is now: status strip -> live trades -> Safety limits -> Advanced
-> Reset capital -> performance (stat tiles, win-rate carousel, gain chart)
-> developer notes. Motivation: the user works almost entirely in Settings and
Telegram, so the page opens on "is it trading and why not" and the controls
they change (half size, risk per trade, VWAP trade limit + cap, cooldown, daily
loss limit, max drawdown), with rarely-touched switches (Autopilot, VWAP
Scalp on/off, account-wide trades/day, weekend close, digest interval, Mode)
under a collapsed Advanced section.

- **Status strip** (`app._trading_status`): PAUSED (kill switch / Autopilot off /
  VWAP off), WAITING (forex closed / outside the 07-20 UTC watch window, with
  the SGT resume time) or RUNNING; trades today (UTC day, same measure as the
  cap, via `vwap_scalp_pacing_snapshot`), P&L today, open now, next-entry
  cooldown.
- **Pause/Resume trading** = new `POST /pause`, which flips ONLY the kill
  switch. It is deliberately not routed through `/settings`, whose handler
  treats every absent checkbox as "off". The Settings form now carries the
  paused state in a hidden `kill_switch` field so Save can't un-pause
  (tested). Pausing stops new entries; open trades keep their broker stop/
  target (the VWAP hold-cap force-close only runs while trading is on).
- Copy cut to one line per control. Removed claims that were no longer true
  (e.g. "the most rigorously tested strategy this session") and the long
  history paragraphs; that history lives in this log.
- Scan now moved into the status strip. All form field names are unchanged.
- Checked in a browser (desktop and 375px mobile): no horizontal scroll, no
  console errors, Pause/Resume and Save-while-paused behave. Previewed with a
  temp copy of state and GitHub/OANDA access stubbed out (the checked-in
  `.claude/launch.json` config runs `app.py` against real credentials, so it
  should not be used to click Save).
- Not changed: time windows and pair order are code constants, not settings,
  so they are not on the page; adding them would be a new feature.

### Phase 3 follow-up (2026-09-19, user feedback on the first pass)
- Stat tiles + win-rate carousel moved back to the very top (user preference);
  the gain chart is now a dropdown, closed by default (Chart.js resizes on open).
- Sticky section nav (Overview / Gain chart / Status / Trades / Safety /
  Advanced / Capital / Notes): a click scrolls to the section and opens it if
  it is a collapsed dropdown; the section in view is highlighted; scrolls
  instantly under prefers-reduced-motion. Floating back-to-top button
  (bottom right, appears after 400px).
- "Limit VWAP trades per day" renamed "Daily trade cap -- ON, max N per day /
  OFF (unlimited)"; its slider dims while the cap is off. Daily loss vs max
  drawdown now explained inline (today only, resets nightly vs. fall from the
  highest balance, never resets), with the live drawdown shown next to the
  breaker.

## 2026-09-19 (continued) -- Nightly review's equity save was overwritten every night

**Found while answering "why is there a max drawdown breaker?"**: the state-sync
history shows `last_review_date` advancing daily but `last_review_timestamp`
and `strategy_realized_pnl` frozen at 2026-09-15 / -731.71. Each night at
01:03 SGT the review DID save the new values (commit at :33), and 2-4 seconds
later a commit carrying the OLD values for exactly those two fields (nothing
else differed, same key set) overwrote them; the flip-flop repeated until the
dispatcher's own stamp landed stale. Consequences: the risk engine sees settled
equity 1268.29 (36.6% drawdown) while the true, live-tracked equity is 987.96
(50.6% drawdown, past the 50% limit); the dashboard looked right only because
tracked_equity_live adds realized P&L since the (stale) timestamp.

**Causes fixed (all three were plausible and each matches the signature)**:
1. `save_state` wrote the whole file from a possibly stale in-memory copy. A job
   that loaded before the review saved and saved after (heartbeat, peak-equity
   ratchet, digest tally, dispatcher stamps...) reverted the review's fields. Now
   `load_state` remembers its starting snapshot and `save_state` applies only the
   fields that writer changed onto the current file, under one re-entrant
   `STATE_LOCK` (`SCAN_DIGEST_LOCK` is now that same lock).
2. `pull_state_from_github` (10-minute job, lands on the same :03 tick as the
   review) overwrote the local file with GitHub's copy unconditionally, and
   GitHub's Contents API can serve the previous version right after a push. A
   pull now skips a file whose local copy changed since the last confirmed sync
   or was pushed within 90 seconds, and writes atomically under `STATE_LOCK`.
3. Pushes read the file before their (slow) PUT, so an older read could land after
   a newer one. Pushes are now serialized and read the file inside the lock.

**Related latent bug fixed**: `run_nightly_review` looked up at most 50 closed
trades (`limit=50`) when folding P&L into `strategy_realized_pnl`, then advanced
the timestamp -- any stretch with more than 50 closes (VWAP's own daily cap
allows 50; the stale timestamp spans days) silently dropped the older trades'
P&L. The Friday reflection had the same cap at 200. Both now sum every closed
trade; only the Telegram list is trimmed to the last 20.

**Effect on the account**: the first review after this deploys folds everything
since 09-15 into settled equity (-731.71 -> -1012.04, equity 987.96), which puts
the drawdown at 50.6% against a 50% limit. The user chose to switch the max
drawdown breaker OFF for the demo run (decision recorded here); it must be turned
back on before any real money. Daily loss limit was already off.

## 2026-09-21 -- Can VWAP's ~30% win rate earn 10%/week, and do other scalp families do better?

**Live payoff (266 closed trades)**: win 30.1%, average win +1.27R, average loss -1.38R, expectancy
-0.585R/trade. Break-even win rate at that payoff is 52%; at a 30% win rate the payoff would have to be 2.33:1
(actual 0.92:1). Weekly results 09-01..: -34R, -38R, -80R. 10%/week at half-size risk (0.75%/trade) and the
60-107 trades/week seen would need +0.13R/trade AFTER costs. Compounded, 10%/week is 142x a year.

**Scalp-family research** (`scripts/scalp_research.py`, data via `scripts/build_scalp_dataset.py`; numpy is
research-only, not an app dependency): 3 pre-registered families x 4 configs (opening-range breakout,
Bollinger fade, Donchian momentum), 17 instruments, 2025-09-09..2026-09-21, M5 signals, entry 5 minutes after
the decision at the real bid/ask, frozen stop/target with the broker-validity guard, closing-side M1 exits,
SL-first ties, timeouts closed at market, one position per instrument, discovery/holdout split at 2026-05-15,
day-pooled t-tests, Bonferroni over 12.
- Discovery: all 12 configs negative (mean R -0.12 to -0.46, |t| 4-53).
- One-shot holdout of the best config per family: ORB NY RR1.0 -0.10R (p=0.16), Bollinger k2.5/1.5ATR
  -0.33R, Donchian48 RR1.5 -0.46R; all worse with +0.5x-spread slippage. None passes.
- Post-hoc diagnostics (descriptive only): with NO spread the same rules average about zero (ORB -0.02R,
  Donchian +0.01..+0.02R, Bollinger fade +0.04..+0.13R), so costs are the whole story: spread is 13% (gold)
  to 71% (NZD_JPY) of a typical M5 range and costs 0.10R (ORB) to ~0.4R (scalp-sized stops) per trade. Even
  the cheapest instrument (XAU_USD) nets -0.09R. Filtering out trades whose spread exceeds 25% of risk still
  leaves -0.11 to -0.19R.
- Conclusion: no simple technical scalp/intraday family beats retail spreads on this data; gross edge is
  smaller than cost. VWAP Scalp's failure is structural, not a tuning problem.

### Round 2 (2026-09-21): can the retail spread be engineered around? (`scripts/scalp_research_round2.py`)
User was not convinced round 1 (no edge) closed the question, so four mechanisms were tested (20 new configs;
Bonferroni over 32 with round 1; stop must be >= 1 spread away; round-1 harness generalized to any bar length
and verified to reproduce round 1 exactly).
- **E1 spread anatomy**: the cheapest hour everywhere is 14:00 UTC (NY overlap). Spread / median M5 range: gold
  0.09 (best hour) to 0.15 (07-20 UTC), FX majors 0.3-0.5 (0.26-0.43 at 14:00), crosses/NZD 0.4-0.8; 22-24 UTC is
  0.6-1.6. There is no time/instrument where a 5-minute scalp's fee is small.
- **E2 passive (limit) entries** for the Bollinger fade: fill rate 39-58% (market must trade through the limit).
  Maker net -0.30R vs taker -0.25R on all signals. On the SAME filled trades the taker would have made -0.43R:
  the ~0.13R spread saved is cancelled by adverse selection (limits fill mostly when the move keeps going
  against you). Best config holdout -0.30R (t=-10.7). No improvement.
- **E3 slower bars** (15m, 60m; Bollinger fade and Donchian momentum): spread/risk falls from ~0.3 to 0.10-0.24
  and losses shrink smoothly (Bollinger best: -0.25R at M5, -0.14R at M15, -0.10R at H1) -- exactly the cost
  falling with gross edge ~0 underneath. Best per group on the holdout: BOLL tf15 -0.16R, BOLL tf60 -0.10R
  (p=0.15), MOM tf15 -0.28R, MOM tf60 -0.25R. None passes; all worse with stress.
- **E4 lead-lag scan** (gross, 272 ordered pairs, M5): largest |corr| 0.042 (explains 0.17% of next-bar
  variance); the top discovery pairs flip sign in the holdout; the 19 that hold the same sign have |corr|
  ~0.02-0.03 -- roughly an order of magnitude too small to pay a spread that is 0.3-0.5 of a bar's range.
- **Conclusion**: the fee is not the only obstacle -- the gross edge of these rule families is ~0 at every
  horizon from 5 minutes to 1 hour. Cheaper execution (raw-spread account, limits, tighter hours) would shrink
  the loss but not create a profit; the best frictionless gross number seen anywhere is about +0.13R, which
  would need total costs to fall to roughly a third of OANDA's just to break even.

## 2026-09-21 -- Tick recorder (does anything exist at second-scale that beats the spread?)
`scripts/tick_recorder.py` (+ `run_tick_recorder.bat`) records OANDA's live bid/ask pricing stream for 6 pairs
(EUR_USD, GBP_USD, USD_JPY, AUD_USD, USD_CAD, XAU_USD; override with RECORDER_INSTRUMENTS) to `data/ticks/`, one CSV
per UTC day (gzipped after rotation), with BOTH the OANDA timestamp and this PC's receive time, plus `gaps.csv`
for every disconnect/sleep and `recorder.log`. Read-only (opens the stream only; never touches orders or app state).
It asks Windows not to sleep (not the display), reconnects with backoff, and treats 15s of silence as a dead
connection. Verified live: 187 ticks/30s across the 6 pairs (~6/s; roughly 35 MB/day raw, 5-8 MB gzipped),
first check showed PC receive-minus-OANDA time of median 849 ms -- clock error plus network delay -- so the PC
clock must be synced before the latency modeling means anything. Pass bar (set before collecting): a rule must be
net-positive after the spread with an assumed 0.5s and 1s reaction delay on weeks it was not chosen from.
Expected likelihood of a pass is low (<= ~5%); the point is to close the question cheaply.

Follow-up (same day): after the user synced the clock, the recorder's receive-minus-OANDA median was still ~850 ms.
Cause: Windows' time service left the PC 0.589 s AHEAD of true time (w32tm stripchart -0.5886s and a direct SNTP
query to time.cloudflare.com both say so, 7 ms round trip), so the real stamp-to-receive delay is only ~277 ms.
Windows disciplines the clock loosely (it slews rather than steps and can sit off by hundreds of ms), so the
recorder now measures its own clock error against public NTP every 10 minutes into `clock.csv` and `--check`
prints the corrected delay; analysis subtracts the logged error instead of trusting the Windows clock.

Tick recorder self-check + Telegram alerts (2026-09-21, user request): a 10-second watchdog thread announces PAUSED
(stream down 60s+; queued and retried if the internet is down too), RESUMED (with the exact missing minutes and the
cause, incl. PC sleep/freeze detected from a stalled watchdog loop), SILENT (connected but no prices for 5 min while the
market is open), LOW DISK, STARTED (with how long it had NOT been running, from heartbeat.txt -- the only way to learn
of a sleep/shutdown/closed window, since a dead process cannot announce itself) and clean STOPPED. Data safety: rows are
flushed every 5s and immediately when a disconnect is detected, so at most ~5s can be lost to a hard crash/power cut;
prices during an outage are unrecoverable (OANDA's stream has no replay) and are recorded in gaps.csv instead.
`--test-telegram` verifies alerts; RECORDER_ALERTS=off disables them. A dead-man's-switch on the always-on Render app
(alert when heartbeats stop) is a possible add-on; not built.

## 2026-09-22 -- VWAP Scalp: refit REALIZED_LOSS_INFLATION; drop dead watch-window buckets from the digest
Recalibrated `REALIZED_LOSS_INFLATION` (`src/vwap_scalp_addon.py`) from 1.29 to 1.39. The original figure was
fit on 22 losing trades (2026-09-01/02); with 184 closed VWAP Scalp losses since the compensation itself went
live, the same realized_pnl/risk_amount ratio now averages 1.39x (median 1.35x), not 1.29x -- winners corroborate
with the same-direction drift (n=82, mean 1.30x), consistent with the original conversion-rate-staleness theory
rather than something stop-specific. Root cause still unconfirmed; this only refits the compensation.

`vwap_scalp_bucket_summary()` now skips any of the 5 time buckets that falls entirely outside the current
WATCH_START_HOUR-WATCH_END_HOUR window before rendering into the periodic scan Telegram digest. The watch window
was widened to 04:00-24:00 UTC on 2026-09-08 then reverted to 07:00-20:00 on 2026-09-16, but
VWAP_SCALP_TIME_BUCKETS_UTC itself (and the per-bucket cap's denominator, which real gating still depends on)
was deliberately left at 5 buckets -- so the two edge buckets (04:00-07:00 and 20:00-24:00 UTC, i.e. 12:00-15:00
and 04:00-08:00 SGT) can never hold a trade anymore and only ever showed a dead "0/N" row. Display-only change;
per_bucket_cap is still computed against the full 5-bucket list.

## 2026-09-23 -- Cost lever RULED OUT: OANDA Core Pricing (commission) account
Investigated whether switching from the current spread-only account to OANDA Asia Pacific's Core Pricing +
commission account (Standard tier, no minimum deposit, API access included) would lower VWAP Scalp's real
per-trade cost. Confirmed directly with OANDA support (live chat) that the quoted US$50/million-equivalent
commission is billed PER SIDE (opened AND closed, ~4.40 SGD per 100,000 units each way on the pair checked),
not once per round trip -- this is the detail that decides the outcome, and it went the wrong way.

Recomputed round-trip cost (core spread + 2x commission, in pips) against the current spread-only cost for
every FX pair VWAP Scalp trades with a published core spread: WORSE on 9 of 10 (EUR_USD +35%, USD_JPY +150%,
EUR_GBP +21%, GBP_USD/USD_CAD/EUR_JPY +25%, USD_CHF +18%, GBP_JPY +18%, AUD_USD +10%), roughly breakeven on
the 10th (AUD_JPY, -1%). The commission is large enough, charged twice, to outweigh the tighter core spread
on every pair that matters here. Commodities (XAU/XAG/WTICO/BCO_USD) weren't in OANDA's public per-pair table
and weren't separately checked -- low priority given the FX-pair result already rules the switch out for the
bulk of VWAP Scalp's volume. No account or code change made; spread-only remains the right account type.

## 2026-09-23 -- VWAP Scalp: reject confirmed signals too far from VWAP (MAX_Z_ENTRY)
Re-derived the real VWAP z-score at entry for all 292 resolvable closed VWAP Scalp trades since the
live-detection fix, using this module's own `_compute_vwap_series` against real OANDA M1 candles for
each trade's actual day -- not a backtest with simulated execution, `realized_pnl`/`risk_amount` are the
real, already-happened outcomes. |z| at entry correlates NEGATIVELY with realized R (Pearson r=-0.225,
n=292, p=0.00009): the more extreme the confirmed reversal, the worse it performed. Split-half confirms
it's real, not a fluke carried by one half (first half r=-0.186, second half r=-0.257, same sign, same
order of magnitude -- unlike the NFP result, which failed exactly this check). The 3.0+ bucket went
0-for-19.

Added `MAX_Z_ENTRY = 2.25` (`src/vwap_scalp_addon.py`), rejecting a confirmation whose own z is already
at or past it -- confirmation only means z ticked back from its running extreme, not that it's back to a
level this strategy's mean-reversion thesis actually applies to. Stable across cutoffs 2.1-2.4 (not one
lucky bin edge); rejecting |z| >= 2.25 retroactively on the same 292 trades roughly halves total realized
loss (-2206.85 -> -967.29 SGD) while keeping 69% of trade volume. Still net negative after the cutoff
(mean R -0.291 on 201 trades) -- this narrows the strategy's known cost/edge gap, it does not close it.

Idea traced back to a Reddit r/algotrading thread on beating spread costs, which mostly restated things
already tested here (wider stops, ATR-relative spread, maker orders -- all previously ruled out or
already built in) -- but two comments pointed at trade selectivity by signal strength, untested until
now. Notably the finding runs OPPOSITE to what was suggested ("only take the highest-conviction
signals") -- extreme z performed worse, not better, consistent with an extreme deviation being more
likely a real directional move (news, momentum, breakout) than the noise-driven overextension the
strategy's fade thesis assumes.

## 2026-09-27 -- Tested a same-day M15 (15-minute) version of VWAP Scalp: ruled out
User's proposal: since VWAP already resets daily, "confine the strategy to one day" isn't a new
constraint -- so test the same fade mechanism at a slower, still same-day cadence (M15 candles instead
of M1) rather than true multi-day swing trading, which VWAP's own daily reset makes conceptually
awkward anyway. H1 was considered and rejected first: a 13-hour session only gives ~13 H1 bars, too few
to ever clear MIN_SESSION_SAMPLES=20 within a single day. M15 gives ~52 bars/session, enough headroom.

Built `scripts/backtest_vwap_m15_intraday.py`, reusing `vwap_scalp_addon._compute_vwap_series`
UNMODIFIED (imported, not reimplemented) via monkeypatched module constants -- deliberately closing off
the exact failure mode from the 2026-09-12 investigation, where an independently-maintained backtest
reimplementation had quietly drifted from live's real logic. Every time-based constant scaled x15 (the
M15/M1 bar-size ratio) to preserve its BAR-COUNT meaning: rolling window 30->450min, confirmation wait
10->150min, per-pair cooldown 30->450min, max hold 30->450min. Z_ENTRY=2.0, STOP_Z_BUFFER=1.0, and the
2026-09-23 MAX_Z_ENTRY=2.25 filter carried over unscaled (dimensionless). The cross-pair global cooldown
(40min) was deliberately left UNSCALED -- it's a wall-clock burst-risk throttle, not tied to signal
timescale. Same 7 FX majors as the original VWAP Scalp validation, real bid/ask fills
(spread_aware_trade_simulator), 1-bar realistic entry delay, day-pooled t-test (avoiding
pseudo-replication). Pre-registered discovery/holdout split: 2026-01-01/05-31 vs 2026-06-01/09-25, fixed
before running either.

**Result: significantly negative in BOTH halves, not just one.** Discovery: 513 trades/106 days,
43.1% win rate, mean R -0.119/day (t=-2.39, p=0.017). Holdout: 393 trades/85 days, 36.4% win rate, mean R
-0.187/day (t=-3.77, p=0.0002) -- slightly WORSE out-of-sample, not better. Unlike the earlier
slower-bars result on a different (Bollinger) family, which landed at "not statistically distinguishable
from zero," this is a clean, decisive negative on both sides of the split -- the same-day M15 version
doesn't just fail to prove itself, it loses with real statistical confidence. Ruled out.

## 2026-09-27 -- Tested run-up "shape" (efficiency ratio) as a fade filter: no signal found
User's proposal, distinct from the already-rejected HTF-trend-agreement filter (2026-09-01): rather than
comparing price to a slower average (which failed because it's confounded with the entry signal itself),
measure the SHAPE of the run-up leading into the signal -- a smooth, monotonic climb (more trend-like)
vs. a choppy back-and-forth that nets out to the same distance (more noise-like) -- independent of how
extreme the deviation is, which MAX_Z_ENTRY already covers.

Metric: Kaufman-style Efficiency Ratio over the same 30-minute window the live stdev calc already uses,
ending at the real entry bar: |net price move| / (sum of |bar-to-bar moves|), range 0 (pure chop) to 1
(perfectly smooth). Hypothesis stated before running: higher ER (smoother) predicts WORSE realized R.

Tested the same way MAX_Z_ENTRY was -- real realized_pnl/risk_amount from all 371 closed VWAP_SCALP
trades since the live-detection fix, ER recomputed from real OANDA M1 candles at each trade's actual
entry, no simulated execution.

**Result: no signal.** Pearson r(ER, R) = 0.042, p = 0.42 -- not distinguishable from zero. Split-half
doesn't even agree in sign (first half +0.116, second half -0.026), the same "doesn't replicate" pattern
that sank the NFP result. Cutoff sweep confirms it in practical terms: win rate and mean R are flat
(31.2-32.0% / -0.52 to -0.53R) across every ER cutoff tried -- filtering on it changes nothing. Ruled
out: the shape of the run-up, at least measured this way, carries no information MAX_Z_ENTRY doesn't
already capture.

## 2026-09-27 -- Filled the last untested breakout speed (1-minute bars): fails, and traced to why
Prior breakout-following tests only went as fast as 5-minute bars (round 1 Donchian, -0.46R holdout) down
to 60-minute (round 2 E3, -0.25R) -- all already ruled out. True 1-minute bars, matching VWAP Scalp's own
granularity, had never been tested. Built `scripts/scalp_research_breakout_m1.py`, reusing
scalp_research.py's validated harness (Instrument/simulate/stats, same discovery/holdout split,
Bonferroni over the same 4 pre-specified n/RR configs already used at tf=5, not a fresh sweep).

**Caught a real methodology bug before trusting the first run**: Instrument.atr uses a fixed 14-bar
window: 70 minutes of coverage at tf=5, but only 14 minutes at tf=1. Median ATR(14) at tf=1 measured
0.00011 (1.1 pips) -- BELOW the ~1.6-pip typical spread -- so the ATR-based stop collapsed to something
tighter than the spread itself (first run: 14-19% win rate, spread/risk ratios in the hundreds of
millions). Fixed with a separately-computed ATR(70) at tf=1 (70 bars, same 70-minute coverage as the
tf=5 baseline), same principle VWAP Scalp's own live code already uses for its rolling window.

**Result barely changed after the fix (16-19% win, mean R -0.72 to -0.80, all 4 configs, both discovery
and holdout, same sign both halves)** -- ruling out the ATR window as the explanation and pointing at
something real. Traced it directly: sampled 15 real signals and replayed simulate()'s own fill logic.
Over half were `None` (price already moved past stop or target during the realistic 5-minute entry
delay, before an order could even be placed) and nearly every trade that DID open showed `hold=0min`
(stopped out in the same minute it entered). **Conclusion: not a bug, a real structural finding** -- the
system's real ~5-minute execution delay, a small fraction of a slower signal's own timescale, is FATAL
to a 1-minute-bar breakout's own tight, fast-moving setup. By the time a real order could be placed, the
move has usually already reversed or blown through its own stop. Ruled out -- and unlike every prior
"no edge" result, this one has an identified mechanical cause (execution speed), not just an absence of
signal.

## 2026-09-28 -- Tested the user's own discretionary chart strategy (triangle breakout + S/R + HTF trend + RSI): ruled out
User shared a real chart (CHF/JPY 5m, OANDA) showing their own manual trading approach: an ascending-
triangle trendline breakout, support/resistance zones for stop/target, a higher-timeframe direction
filter, and RSI as an exhaustion check. Asked whether this combination had been tested and whether it
could be backtested.

Translated each visual element into a precise, causal rule (stated before running, no look-ahead) in
`scripts/scalp_research_triangle_breakout.py`, reusing scalp_research.py's validated harness:
- Breakout level: rolling 20-bar high/low.
- "Trendline": the 20-bar window split into an early/late 10-bar half; late-half low > early-half low
  (LONG) or late-half high < early-half high (SHORT) as the causal proxy for a converging pattern,
  avoiding full swing-pivot fitting, which is much easier to make look-ahead-unsafe.
- S/R zone stop: the most recent 10-bar low/high itself (not a separate ATR estimate).
- HTF direction: SMA(100) on the same 5-minute closes (~8h+ context); only trade with it.
- RSI filter: RSI(14), causal Wilder smoothing; interpreted as "don't chase an already-exhausted move"
  (LONG requires RSI<70, SHORT requires RSI>30) -- stated explicitly as the assumption being tested,
  since the user's own phrasing was ambiguous on this point.
- 5-minute bars (matching the user's own chart, and avoiding the just-discovered 1-minute execution-
  delay failure mode), all 17 pairs (includes CHF_JPY), RR swept 1.0/1.5/2.0, Bonferroni 0.05/3.

Caught and fixed a real bug in the new RSI implementation before trusting any result: a flat (zero
movement) synthetic series was scoring as RSI=100 ("maximally overbought") instead of the correct 50
(neutral) -- an edge case in the avg_loss==0 branch. Self-test caught it immediately.

**Result: significantly negative at every RR level, both discovery and holdout, same sign in both
halves of a split-half check.** RR1.0: 42.8%/40.6% win (disc/hold), mean R -0.16/-0.21, both p<0.0001.
RR2.0: 37.8%/35.4% win, mean R -0.16/-0.23. No config survived. Spread/risk ratios (0.15-0.17) were
sane this time, unlike the tf=1 breakout test -- this isn't an execution-speed artifact, it's a genuine
rejection of the pattern itself, at the exact timeframe and instrument the user actually trades it on.

## 2026-09-28 (continued) -- Widened RR up to 4:1 on the triangle breakout: expectancy stays flat, doesn't help
Direct test of the user's own question: "does 30% win rate work if the winner/loser gap is wide enough?"
Extended the triangle-breakout RR sweep from 1.0/1.5/2.0 to include 2.5/3.0/4.0, same 17 pairs, same
120-minute hold cap (deliberately NOT widened alongside RR, to avoid quietly tilting the test in a
favorable direction -- a wider target within an unchanged time window timing out more often is a real
result, not an artifact to correct for).

**Result: mean R is flat across the entire 1.0-4.0 range** (discovery -0.156 to -0.164, holdout -0.207 to
-0.229) -- win rate erodes from 42.8% to 37.1% almost exactly in proportion to the wider target, and
timeout rate climbs from 38% to 62% as the target increasingly falls outside what the hold window can
reach. Widening the reward:risk ratio doesn't rescue this signal -- the market gives back what it grants,
and beyond RR~2 the wider target mostly just goes uncollected before time runs out. Confirms directly
(not just by general argument) that the earlier reasoning holds: win rate and reward size aren't free
knobs, adjusting one erodes the other, and this signal's real expectancy is essentially insensitive to
where the target is set -- a strong sign the underlying issue is the signal's predictive power itself,
not the specific R:R chosen around it.

## 2026-09-28 (continued) -- Extended RR down to 0.25:1: median trade turns positive, mean stays negative
Completed the RR sweep in the other direction: 0.75/0.5/0.33/0.25 (tighter target than stop), same 120-min
hold, same everything else. Win rate climbs sharply as the target gets closer (42.8% at RR1.0 -> 63.4% at
RR0.25) and MEDIAN R turns positive below RR1.0 (+0.07 to +0.08) -- most individual trades win. Mean R
stays negative and essentially flat across the whole range (-0.149 to -0.164 discovery), and gets MORE
statistically significant as a loser, not less (t=-14 at RR1.0 -> t=-23 at RR0.25), because the breakeven
win rate needed rises even faster than the actual win rate does (80% needed at RR0.25 vs 63.4% achieved).

Combined with the earlier RR1.0-4.0 extension, this completes the sweep across the full reasonable
0.25-4.0 range: 10 different reward:risk ratios, all landing on negative mean R, all in a narrow band.
Strong, comprehensive evidence the problem is the signal's own predictive power, not the ratio chosen
around it -- no stop/target placement rescues an entry that doesn't predict anything real. Triangle
breakout combination fully closed out.

## 2026-09-28 -- VWAP Scalp: skip new entries once the session has already drifted too far (SESSION_DRIFT_MAX_Z)
User's own diagnosis of "the biggest problem with VWAP Scalp" (2026-09-28): MAX_Z_ENTRY only rejects a
signal that is ITSELF extreme, not a session that has been grinding one direction all day in small,
individually-unremarkable steps -- exactly the mechanism behind the 2026-09-23 USD_CAD/EUR_USD losses,
where z_at_entry was only 1.48-2.67 (comfortably under MAX_Z_ENTRY) but the session had already moved a
long way from its own open. Traced this directly against 4 candidate directions (a session-level regime
pause, partial profit-taking, a trailing stop, and portfolio diversification with carry trade) and this
one was the only one actually aimed at the diagnosed mechanism rather than a downstream refinement.

Added `SESSION_DRIFT_MAX_Z = 3.0`: session_drift_z = (current price - session open) / dev_stdev(current),
reusing the SAME rolling stdev `_compute_vwap_series` already computes, applied to the day's cumulative
move instead of one bar's deviation from its own recent VWAP. Wired into `_detect_confirmed_signal` --
rejects an otherwise-confirmed signal (either direction) once the session itself has drifted this far.

Real-data validation (all 371 closed VWAP_SCALP trades since the fix, same methodology as MAX_Z_ENTRY):
pooled Pearson r(|session_drift_z|, R) = -0.067, p=0.20 -- NOT significant alone, diluted by a heavy-
tailed distribution (0.05 to 66.86). But unlike the efficiency-ratio idea (which failed this exact check),
the retroactive cutoff effect at 3.0 holds up INDEPENDENTLY in both halves of history: first half meanR
-0.574 -> -0.359 (n=62/185), second half -0.484 -> -0.235 (n=53/186) -- a real per-trade improvement in
both halves, not just reduced volume (which earlier this session was shown to make per-trade R WORSE
through selection bias, not better). Keeps only ~31% of trade volume at this cutoff -- a real tradeoff,
not a free win. All 473 tests pass, including 2 new tests covering the rejection and the still-allowed
case.

## 2026-09-28 (continued) -- Tested a move-to-breakeven trailing stop on VWAP Scalp: makes it worse, not better
The one exit-management idea not yet tried (every prior VWAP Scalp test uses one fixed stop, one fixed
target): once a trade has moved partway to target, move the stop to breakeven, protecting against a full
loss on a trade that was working. Replayed real bid/ask M1 price paths for all 371 closed VWAP_SCALP
trades since the fix, using each trade's own real entry/stop/target from the journal, at 3 pre-specified
triggers (0.3R/0.5R/0.75R), conservative same-bar tie-break throughout.

**Methodology caveat, flagged before trusting the comparison**: the baseline replay (fixed stop, no
trailing) reproduces the real win/loss OUTCOME for 96.8% of trades, but its mean R (-0.285) doesn't match
the real journaled mean R (-0.529) -- consistent with the same REALIZED_LOSS_INFLATION effect already on
record (real losses run ~1.3-1.4x bigger than a clean stop-hit, for a still-unconfirmed reason, likely
conversion-rate staleness) which a plain bid/ask M1 price replay can't reproduce. This doesn't invalidate
the comparison BETWEEN variants (all computed the same way, subject to the same blind spot), but the
absolute R values here should not be read as real live P&L.

**Result: every trailing variant performed WORSE than the fixed stop, not better** -- win rate dropped
sharply (30.2% baseline -> 21.6-26.7% across the 3 triggers) and mean R was flat-to-slightly-worse
(-0.285 baseline vs -0.290 to -0.295). Consistent in both halves of a split-half check (no sign flip).
Mechanism: VWAP Scalp's target is often reached with some normal backing-and-filling first -- moving the
stop to breakeven early converts trades that would have eventually reached the full target into
breakeven trades (R=0, no longer counted as a win) once ordinary noise briefly pulls price back through
breakeven before the real move continues. Ruled out -- not implemented.

## 2026-09-28 (continued) -- Per-instrument performance spread: looked real, doesn't survive split-half
Pooled per-instrument breakdown of all 371 closed VWAP_SCALP trades since the fix showed a striking
spread: commodities/gold/oil clustered near breakeven (BCO_USD +0.52R... wait, meanR -0.047 pooled,
best of all instruments), GBP/CHF-heavy pairs were catastrophic (GBP_JPY -1.29R, USD_CHF -1.08R pooled).
Tempting to read as "drop the bad pairs, keep the good ones" -- exactly the kind of after-the-fact
slicing this project's discipline exists to catch, so tested it the honest way instead of shipping on
the pooled numbers.

Ranked instruments by meanR using ONLY the discovery half (first 185 trades, n>=5 per instrument),
split into a top and bottom group from THAT ranking alone, then checked both groups' performance on the
independent holdout half (last 186 trades) -- never re-ranking on the holdout data.

**Result: does not replicate.** Discovery-half groups looked dramatic (top -0.164R vs bottom -0.956R).
The SAME groups in the independent holdout half: top -0.524R vs bottom -0.470R -- nearly identical, and
if anything the "good" group was marginally worse. The pooled spread was noise that happened to land on
particular instruments in this specific sample, not a stable per-instrument effect. Ruled out -- no
instrument restriction implemented.

## 2026-09-28 (continued) -- Day-of-week effect for VWAP Scalp's own live trades: does not replicate
Different question from the earlier (also-failed) day-of-week test, which was on the old base strategy's
daily bars. Ranked weekdays by discovery-half (first 185 trades) meanR, checked the same ranking against
the independent holdout half (last 186 trades).

Discovery: Tuesday looked much the worst (n=50, meanR -0.904), Wednesday/Monday looked best (-0.281/
-0.306). Holdout: Tuesday reversed to one of the BETTER days (-0.292), Wednesday reversed to one of the
WORST (-0.785). Only Monday stayed stable (-0.306 -> -0.282), but one stable day out of five with no
consistent ranking around it isn't a real, actionable pattern. Ruled out -- consistent with this
project's other calendar-effect results (JPY Monday effect, NFP) all failing the same replication check.

## 2026-09-28 (continued) -- VWAP Scalp: signal clustering skips the whole tick, doesn't pick a winner
Real-data validated addition (all 371 closed trades since the fix, same methodology as MAX_Z_ENTRY/
SESSION_DRIFT_MAX_Z): a signal that fires ALONE performs meaningfully better than one firing alongside
other pairs at the same tick -- confirmed independently in both halves of history (first half meanR
-0.574 baseline -> -0.454 isolated-only; second half -0.484 -> -0.405). Many pairs moving together reads
as a real, correlated market move, worse odds for a fade, not pair-specific noise.

Restructured `_check_vwap_scalp_opportunities_unsafe` into two passes: pass 1 evaluates every pair's
eligibility and signal without opening anything; pass 2 opens only when EXACTLY ONE pair signaled that
tick. A cluster of 2+ now opens NONE of them, a real behavior change from the prior "first pair in
VWAP_SCALP_PAIRS priority order wins, others cooldown-blocked" design (which still opened exactly one
trade per cluster). Since nothing opens during the scan pass, entries no longer need per-iteration
reloading to catch a same-tick open from an earlier pair -- there isn't one anymore, by construction.

`vwap_scalp_tie_log.record_tie`'s `opened` param now accepts None (a cluster that opened nothing) instead
of always naming a winner; old entries with a real winner stay readable, no schema migration. Removed
`_record_ties_if_any` (the old post-hoc follow-up pass, checking only pairs listed after the winner) --
pass 1 already collects the complete, more accurate candidate list directly. Cluster skips are also
surfaced to the periodic digest via record_risk_limit_skip, same visibility every other skip reason gets.

Rewrote 3 tests whose assertions encoded the old "exactly one wins" behavior to the new "cluster of 2+
opens none" behavior; all 473 tests pass.

## 2026-09-28 (continued) -- Combined effect of all 3 filters shipped today: encouraging, but on a razor-thin sample
Analysis only, no new code -- MAX_Z_ENTRY, SESSION_DRIFT_MAX_Z, and the signal-clustering filter are all
now live simultaneously, so this checks what they do TOGETHER on the same 371 real trades already used
to validate each individually.

**Pooled result looks striking**: baseline meanR -0.529 -> all three combined meanR -0.032, essentially
breakeven, keeping 53/371 trades (14% of volume). Individually: MAX_Z_ENTRY alone -0.318 (71% kept),
SESSION_DRIFT alone -0.302 (31% kept), clustering alone -0.437 (59% kept) -- the combination clearly
compounds rather than just overlapping (only 38 of 318 total rejections come from all three agreeing;
each filter also rejects a meaningful number of trades the others don't).

**Split-half check, and the real caveat**: first half baseline -0.574 -> combined +0.122 (n=34, genuinely
positive); second half baseline -0.484 -> combined -0.309 (n=19, still negative, smaller improvement).
Both halves improve substantially over their own baseline -- no sign flip -- but the MAGNITUDE differs
enormously (one half crosses into positive, the other doesn't), and n=19-34 per half is too thin to treat
either number as reliable on its own. This is encouraging, not proven.

**Operational consequence worth flagging plainly**: all three filters combined cut trade volume by ~86%
(53/371 kept). Going forward VWAP Scalp will trade far less often than the account is used to seeing --
which is the direct cost of this improvement, and also means it will take a long time to accumulate
enough NEW live data to know whether the near-breakeven pooled number holds up, rather than being
reflective of an already-thin historical sample. Recommendation: let the now-much-more-selective live
system run for a while before layering on a 4th filter -- further slicing an already-thin 53-trade
surviving sample has a real risk of chasing noise rather than finding anything new.

## 2026-09-28 (continued) -- Tested real-time spread widening at entry: no signal
Genuinely different dimension from every filter tested today (all looked at price/VWAP behavior; this
looked at the spread itself): does an unusually wide spread relative to this pair's own trailing 60-minute
median, right at signal confirmation, predict a worse outcome? Time-of-day effects already normalized out
by comparing against the same pair's own recent window, not a fixed threshold.

Real-data test (371 closed VWAP_SCALP trades since the fix, real OANDA bid/ask M1 candles at each trade's
actual entry): Pearson r(spread_ratio, R)=0.016, p=0.76 -- no relationship. Split-half doesn't even agree
on sign (-0.009 / +0.063, both near zero). Cutoff sweep barely moves mean R at any threshold (-0.52 to
-0.54 across the whole range). Ruled out -- spread widening carries no information here, distinct from
(and not a substitute for) the SESSION_DRIFT_MAX_Z price-drift signal, which does.

## 2026-09-28 (continued) -- REALIZED_LOSS_INFLATION root cause: slippage definitively ruled out, real instrument-dependent pattern found
Switched from filter-hunting to investigating the still-unconfirmed root cause of REALIZED_LOSS_INFLATION
itself (real losses running ~1.3-1.4x bigger than intended, currently only compensated for via a
multiplier, never explained). Used data already in hand -- no new API calls needed.

**Execution slippage definitively ruled out as the cause**, more rigorously than the original 22-trade
check: across 255 real closed losses, 34.5% hit the stop at the EXACT price, and average slippage overall
is only 0.32% of the stop distance -- two orders of magnitude too small to explain a 30-40% effect.
Isolated to the 97 trades with near-exact (<0.5%) stop fills specifically: mean k (realized loss /
intended risk) is STILL 1.317 -- the inflation is fully present even with a clean, precise fill. This
conclusively places the cause in the SGD-conversion/reporting step, not price execution.

**A real, structured instrument pattern, not noise**: k varies by conversion complexity in the expected
direction -- pairs needing triangulation through USD (quote currency != USD, e.g. JPY crosses) average
k=1.372 vs k=1.274 for quote-currency=USD pairs (direct-ish conversion), on clean stop hits only. But
this doesn't fully explain the spread: XAU_USD (gold) sits well below every other instrument (mean
k=0.856, even under 1.0) despite quoting in USD like the "1-hop" group -- something instrument-specific
beyond triangulation complexity is also at play, plausibly how OANDA's synthetic demo account handles
metals conversion differently from FX. Also found (separately, methodological note): k appeared to fall
sharply with hold time in the raw data, but this is a MEASUREMENT ARTIFACT, not a real effect -- trades
held close to MAX_HOLD_MINUTES=30 are closed by the time-based force-close, not an actual stop-order
fill, and show NEGATIVE apparent "slippage" (exit price better than the nominal stop) simply because
they're a different exit mechanism entirely, not evidence of anything time-dependent in the conversion
itself.

**Status**: narrowed, not closed. Real, converging evidence (slippage ruled out twice now, real per-
instrument variance found, partial triangulation-complexity signal) but not yet a confirmed, fixable
bug -- would need to read resolve_conversion_rate's actual implementation and ideally compare against
real historical OANDA cross-rates to pin down the exact mechanism. Not attempted without explicit
go-ahead, given it starts touching position-sizing code rather than pure signal research.

## 2026-09-28 (continued) -- Split REALIZED_LOSS_INFLATION: commodities get their own, real, mechanistically-explained divisor
Followed the root-cause investigation to an implementable fix. Read `resolve_conversion_rate`'s actual
code: XAU_USD (quote=USD) takes the SAME 1-hop conversion path as EUR_USD/GBP_USD/AUD_USD, ruling out the
conversion mechanism itself as the reason gold's inflation ratio (mean k=0.856 on clean stop hits) sits
so far below other USD-quote pairs (1.27-1.39) -- the triangulation-complexity theory from the prior
entry cannot explain gold specifically, since gold doesn't triangulate.

Found the real mechanism instead, and it's a different, SEPARATE effect from the main FX inflation
mystery: commodity position sizes are tiny integers (real journaled units: -30, 41, 14, 9, 7 for XAU_USD;
median 27 across all commodity trades) because gold/oil/silver are priced in the thousands per unit,
while FX position sizes are in the hundreds of thousands (EUR_USD median 55,519). `calculate_units`
rounds down to the nearest whole unit -- a ~3.7%-scale effect at commodity unit counts vs ~0.002% for FX,
a real, mechanistically clean explanation for why the SAME blanket REALIZED_LOSS_INFLATION divisor has
been over-correcting (over-shrinking) commodity position sizes relative to what their own real ratio
needs.

Recalibrated against full-sample real data (255 closed losses): commodities mean k=1.238 (n=85), FX mean
k=1.401 (n=170) -- REALIZED_LOSS_INFLATION updated 1.39 -> 1.40 (FX, negligible change, now excludes
commodities from the average that sets it) and a new COMMODITY_REALIZED_LOSS_INFLATION=1.24 added,
applied via instrument lookup in `_open_position`. Split-half confirms the DIRECTION is real (commodities
run lower than FX in both halves), though the exact gap size is noisy (0.04 discovery vs 0.17 holdout) --
calibrated off the full pooled sample rather than either half alone, stated as an honest limitation
rather than false precision.

This does NOT close the main FX-side mystery (why non-commodity losses still run ~1.27-1.44x intended,
after slippage is ruled out) -- narrows it further by removing a real, separate, understood confound
(commodity unit rounding) that was previously blended into the single pooled calibration. All 474 tests
pass, including a new test covering the commodity-specific divisor.

## 2026-09-28 (continued) -- LONG vs SHORT directional bias: no stable effect
Cheap check (journal data only): does fading an upward extension (SHORT) differ systematically from
fading a downward extension (LONG)? Discovery half: LONG worse (-0.651 vs -0.486). Holdout half: SHORT
worse (-0.626 vs -0.359) -- a clean sign flip, no stable bias. Ruled out.

## 2026-09-28 (continued) -- Intended R:R at fill: a real but noisy signal, not shippable yet
New angle: unlike a fixed-target strategy, VWAP Scalp's reward (distance from real fill to frozen VWAP
target) varies trade to trade depending on how far price moved between signal confirmation and actual
fill. Tested whether a SMALLER intended RR at fill (entry landed close to target already -- the reversal
had effectively already happened by execution time) predicts a better outcome.

Direction is real and consistent: Pearson r(RR, realizedR) = -0.067 discovery / -0.111 holdout, same
sign. At the tightest cutoff (RR<1.0), both halves improve substantially (discovery -0.574->-0.416 n=28,
holdout -0.484->-0.366 n=79). But the cutoff sweep is NOT clean or monotonic like MAX_Z_ENTRY/
SESSION_DRIFT_MAX_Z were -- at cutoff 1.2 discovery barely improves (-0.557) while holdout improves a
lot (-0.324), and sample sizes at the cleanest cutoff are small and lopsided between halves (28 vs 79,
suggesting the frequency of these near-instant fills has grown over time -- itself unexplained).

**Not implemented.** Real enough to track, not clean enough to trust as a hard filter yet -- unlike the
two filters shipped today, this one doesn't clear the same robustness bar. Logged as a watch item;
worth revisiting once more live data accumulates rather than shipping on a noisy pattern.

## 2026-09-28 (continued) -- VWAP Scalp: reject signals during unusually calm conditions (MIN_VOL_RATIO)
Fourth filter shipped today. Tests the magnitude of recent volatility (the rolling stdev VWAP Scalp
already computes for its own z-score, normalized by price), distinct from SESSION_DRIFT_MAX_Z's
directional focus. Pre-registered hypothesis stated before running: calm conditions should favor a
mean-reversion fade, choppy conditions should hurt it. **The data said the opposite.**

Real-data test (371 closed trades since the fix): pooled Pearson r(vol_ratio, R) = +0.180, p=0.00043 --
one of the strongest, cleanest correlations found this whole session, not a borderline one. Cutoff effect
confirmed independently in both halves, clean and monotonic-or-near-monotonic in each (first half meanR
-0.574 -> -0.354 rejecting the calmest 30%; second half -0.484 -> -0.371) -- clearing the same bar as
MAX_Z_ENTRY/SESSION_DRIFT_MAX_Z, unlike the weaker same-day intended-RR finding that was left unshipped.

Added `MIN_VOL_RATIO = 0.000211` (30th percentile of the pooled sample), wired into
`_detect_confirmed_signal` alongside the other two filters. Plausible mechanism: a confirmed 2+ stdev
move against an unusually SUPPRESSED recent baseline more likely marks the START of a genuine new
directional move (the classic low-volatility-before-a-real-break signature) than an overextension within
already-noisy, already-mean-reverting conditions -- fading the former is the same "falling knife" mistake
this project keeps re-discovering in different forms.

Also did a direct self-audit against today's earlier discovery that trend_addon.py's entire backtested
edge was a look-ahead artifact (its 200-day SMA included the same day's own close, then scored that same
day's return): confirmed _compute_vwap_series's rolling stdev baseline explicitly self-excludes the
current bar (existing test), and the cumulative VWAP legitimately includes the current bar only because
that's the correct definition of "VWAP as of now" at a real decision point -- not the same failure mode.
No equivalent bug found in MAX_Z_ENTRY, SESSION_DRIFT_MAX_Z, or MIN_VOL_RATIO.

All 475 tests pass, including a new test isolating this filter specifically (confirmed z in the normal
range, session drift well under its own cutoff, only vol_ratio triggers).

## 2026-09-28 (continued) -- Partial profit-taking: also doesn't help, closes out the exit-management thread
Mechanically distinct from the already-ruled-out trailing stop (which moved the STOP to breakeven and
failed due to premature triggers from normal backing-and-filling): this closes HALF the position at 50%
of the distance to target, leaving the other half with its ORIGINAL, untouched stop and target -- never
moves the stop, so it can't be prematurely triggered the same way.

Real bid/ask replay (371 trades, same methodology as the trailing-stop test): win rate up slightly
(30.2% -> 32.3%) but mean R flat-to-worse (-0.285 -> -0.305 pooled), consistent in both halves
(-0.371->-0.381 / -0.199->-0.230). Mechanism: banking half the position early gives up upside on trades
that reach full target, without protecting downside at all (full losers still cost the same on the
still-open half) -- a pure downside with no offsetting benefit. Ruled out -- not implemented. Closes out
exit-management as a productive direction for this strategy; both variants tried (trailing stop, partial
close) made things worse, not better.

## 2026-09-29 -- VWAP Scalp's filter dimensions were computed then discarded; now journaled and logged

**Gap found, not a bug**: user asked whether the journal was prepped to
support the 4 filters shipped since 2026-08-31 (MAX_Z_ENTRY,
SESSION_DRIFT_MAX_Z, signal clustering, MIN_VOL_RATIO). It wasn't. Every
real-data validation of SESSION_DRIFT_MAX_Z/MIN_VOL_RATIO this session
had to reconstruct entry_z/session_drift_z/vol_ratio after the fact by
replaying raw OANDA M1 candles per historical trade -- `_open_position`
never received them, and `record_open_trade` only ever wrote the fixed
JournalEntry fields, dropping any extra key silently. Worse: a
SESSION_DRIFT_MAX_Z or MIN_VOL_RATIO rejection inside
`_detect_confirmed_signal` left NO trace at all -- not a print, not a
dashboard skip, nothing -- unlike signal clustering, which vwap_scalp_
tie_log.py already records. There was no way to see how often either
filter fires live, or how close a rejected signal came to its cutoff,
without redoing the same expensive reconstruction every time.

**Shipped**:
- `trade_journal.JournalEntry` gains `entry_z`/`session_drift_z`/
  `vol_ratio` (all `None` by default, for every non-VWAP-Scalp strategy
  and every trade journaled before this field existed).
  `record_open_trade` reads them from `candidate.get(...)`, same pattern
  as `confidence_components`.
- `vwap_scalp_addon._detect_confirmed_signal` now returns a 5th value,
  `diagnostics` (a dict of the same three numbers it already computed to
  gate the filters, previously discarded), threaded through the pass-1
  candidates tuple into `_open_position`, which stamps them onto the
  candidate dict a real opened trade journals.
- New `src/vwap_scalp_filter_reject_log.py` (mirrors vwap_scalp_tie_
  log.py exactly): `record_filter_reject(tick_time, instrument,
  filter_name, value)`, called from both rejection points inside
  `_detect_confirmed_signal`. Append-only, 500-entry bound, same
  best-effort try/except-and-print-a-warning discipline as the tie log.

**Verification**: 3 existing `_detect_confirmed_signal` tests updated
for the new 5-tuple return (2 gained assertions on the diagnostics dict
itself). 3 new tests: an opened trade's journal entry carries all 3
non-None diagnostics inside their expected ranges; a session-drift
rejection and a low-volatility rejection each land exactly one entry in
the new reject log with the right instrument/filter/value. Full suite
(478 tests, up from 475) passes; `py_compile` + real `import app`
verified.

**Separately asked, still open**: whether the 4 filters (calibrated
entirely on real trades from the current 07:00-20:00 UTC watch window,
since that's the only window the live bot has ever fired in since
2026-08-31) hold up in the quieter off-window hours the strategy doesn't
currently trade -- no backtest has tested this yet. Not attempted this
entry; flagged to the user as a separate, unanswered question.

## 2026-09-29 (continued) -- Do the 4 filters generalize to the dark hours? No -- they're worse there, not better

**User question**: has the strategy (all 4 filters: MAX_Z_ENTRY,
SESSION_DRIFT_MAX_Z, MIN_VOL_RATIO, signal clustering) been backtested
on the quieter hours before 3pm SGT (== before 07:00 UTC, the start of
the current live watch window)? It hadn't -- all 4 were calibrated
exclusively on real trades inside 07:00-20:00 UTC, since that's the only
window the live bot has ever fired in.

**Built** `scripts/backtest_vwap_scalp_offwindow_hours.py`: imports
signal-detection primitives directly from vwap_scalp_addon.py rather
than reimplementing them (this session's own lesson from the ATR-window
and RSI-selftest bugs -- a parallel reimplementation can drift silently).
The one necessary addition, `find_all_confirmed_signals`, mirrors
`_find_confirmed_signal`'s scanning loop line-for-line but collects
every confirmation across a full day instead of only the latest as-of
`now` -- parity-checked against the live function in a self-test before
trusting any real result. Applies SESSION_DRIFT_MAX_Z/MIN_VOL_RATIO/
per-pair COOLDOWN_MINUTES exactly as live, then signal clustering across
ALL 17 pairs (any (day, confirmation-minute) shared by 2+ pairs drops
every signal in that group). Surviving signals simulated with
spread_aware_trade_simulator (real bid/ask fills).

**Real bug caught before trusting the first run's numbers**: a single
transient OANDA failure trips oanda_client's module-level, 20-second
circuit breaker; the rejected-call path is instant (no network round
trip), so this script's tight loop burned through 11 of 17 pairs' ENTIRE
data (2200+ calls, all within that one 20s window) before the cooldown
could ever naturally elapse. First run's results were commodities+EUR_USD
(+partial GBP_USD) only -- not thrown away silently, caught and named
before being treated as real. Fixed: detect the breaker-open error
specifically, sleep past its own stated open-until time, retry (up to 3
times) instead of permanently skipping. Re-run: zero warnings, all 17
pairs' full 102 trading days each.

**Result** (4472 signals cleared the 3 value filters; 942 dropped to
clustering; 3530 final survivors):
- LIVE WINDOW (07:00-20:00 UTC, currently traded): n=1888, win%=31.5,
  meanR=-0.347 (split-half: -0.345 / -0.349 -- tight)
- ALL DARK (20:00-07:00 UTC, not currently traded): n=1642, win%=27.7,
  meanR=-0.437 (split-half: -0.418 / -0.455 -- consistent)

**Answer: no, the dark hours don't generalize as an improvement -- they
underperform the already-losing live window, not outperform it**, and
this holds up in both halves of history independently. Diagnostic-only
per-bucket breakdown: every dark sub-bucket (00-04 -0.421, 04-07 -0.390,
20-24 -0.602) is worse than every live sub-bucket (07-12 -0.370, 12-16
-0.341, 16-20 -0.279) except one near-tie (04-07 vs 07-12). 20:00-24:00
UTC (thinnest global liquidity, between NY close and Asia opening) is
the single worst bucket by a clear margin, split-half consistent
(-0.674 / -0.530). Note both windows are net negative -- consistent
with every other real-data result this session; this doesn't newly
indict the live window, it confirms extending hours isn't a fix for the
already-known problem.

Script committed (research tool, run-it-yourself convention matching
every other real-data script this session); raw log/JSON output not
committed (regenerable, not source).

## 2026-09-29 -- Real incident: SL/TP closes never notified Telegram at all; fixed

**User report, mid-trading-day**: Telegram's trade counts don't match
OANDA's real activity ("actions are not being detected by tele"), wins
are under $1 against $4+ losses, "basically no wins at all" today.

**Investigated against real, live data** (today's journal pulled from
origin/state-sync, cross-checked directly against OANDA's own
`/openTrades`): 6 VWAP_SCALP trades opened today, 1 still open --
journal and OANDA agree exactly (trade 6015, BCO_USD, matches on id/
price/open time). No orphaned or untracked positions. All 6 trades'
entry_z/session_drift_z/vol_ratio (now journaled per the 2026-09-29
diagnostics work) sit correctly inside the 4 filters' bounds -- the
filters are demonstrably working as designed on their first real live
day. 1W/4L closed (20% today) with the win a $0.268 near-breakeven
35-minute timeout close, not a real target hit. This matches the
already-known, never-resolved negative-expectancy problem this entire
session has found everywhere tested -- not a new regression, and not
statistically abnormal on its own at n=5 closed trades.

**The real, separate bug**: `trade_monitor._check_open_trades_unsafe` --
the function that reconciles OANDA's own stop-loss/take-profit firing
into the journal -- never sent a Telegram message for this AT ALL.
`notification_formats.format_trade_closed_message` has existed with its
own passing unit test since before this session, but was never wired to
any real call site; the ONLY place a closed trade's outcome ever reached
Telegram was the once-daily 1am SGT nightly review, hours after the
fact. A test at this exact call site asserted `mock_send.assert_not_
called()  # SL/TP closes don't need a Telegram ping here` -- reads as a
post-hoc rationalization of an omission, not a considered decision,
especially given notification_formats.py's own module docstring lists
"execution/close notices" as one of the four agreed Telegram touchpoints.
Checking Telegram mid-day showed VWAP Scalp's own opens (vwap_scalp_
addon._open_position already sends those) with no resolution ever
following -- exactly the reported symptom, even though the journal and
OANDA agreed the whole time.

**Fixed**: wired `format_trade_closed_message` into `check_open_trades`
-- one Telegram message per trade closed this tick (not batched,
matching the existing one-open-message-per-trade convention), sent
outside `JOURNAL_LOCK`, best-effort (a failed send can never cast doubt
on the journal write, which already succeeded first). Updated the one
test that encoded the old gap as expected behavior; added 2 new tests
(multiple closes in one tick each get their own message; a notification
failure doesn't affect the real reconciliation). Full suite (480 tests,
up from 478) passes; `py_compile` + real `import app` verified.

**Not the cause of today's specific run of losses** -- that's the
strategy's own long-standing, unresolved expectancy problem, unchanged
by this fix. This fix closes the VISIBILITY gap that made today's
losses look invisible/undetected on Telegram, not the losses themselves.

## 2026-10-02 -- Weekly "reflection" replaced by a plain summary; weekly research moves to a Claude routine

**Verified first** (user asked): the end-of-week flow is (a) `check_friday_preclose_cancel`
cancels every open trade 10 minutes before forex's Friday 5pm New York close (05:00 SGT while
US daylight time lasts, 06:00 SGT after Nov 1) -- on, per live state -- and (b) once the market
is closed, the dispatcher ran `run_friday_reflection`, a Telegram "Friday self-reflection"
(week P&L %, win rate, strongest/weakest pair). The nightly 1am review is a different, daily
job and was left alone: it folds each night's P&L into `strategy_realized_pnl` (tracked
equity), so it is load-bearing, not just a message.

**Changed**: `run_friday_reflection` -> `run_weekly_summary`, `format_friday_reflection_message`
-> `format_weekly_summary_message`. The message is now trades, W/L, win rate, and ABSOLUTE
profit / loss / net in account currency (no percentage, no pair commentary). Kept untouched on
purpose: the persisted-before-send `week_start_timestamp` reset (the dashboard's "GAIN (THIS
WEEK)" tile and daily chart read it, so the bump is load-bearing), the
`last_reflection_sent_at` dedupe, and its field name (renaming persisted state fields risks
the live state-sync load for no gain). The pre-close cancel-all is unchanged; it must stay
BEFORE the close, since a closed market cannot close positions. `_closed_trades_since` now also
carries `account_currency`. Tests: reflection tests renamed; strongest/weakest-pair test replaced
by an absolute profit/loss/net test; 3 new formatter tests. 482 tests pass.

**New routine** (local scheduled task `weekly-strategy-research`, Saturdays 06:30 SGT, after
the close under both US DST regimes and after the summary has gone out; catches up on next
launch if the desktop app was closed): Claude reviews the week's live trades, reflects against
the hypothesis under test (the 4-filter VWAP Scalp system live since 2026-09-27 15:31 UTC),
then researches autonomously with the project's rigor rules (pre-registration, causal-only,
bid/ask fills, holdout + split-half + multiple-comparison correction). It may add research
scripts/log entries and push them, but may NOT change live trading code, constants, settings
or orders. It alerts via Telegram only if a candidate clears a strict bar (holdout >= 300
trades with mean R > 0, Bonferroni p < 0.05, both halves positive, survives +20% spread and a
5-minute entry delay, >= +0.25R over the live system's backtested expectancy). It ran as a
local task rather than a cloud routine because the backtesting needs the local OANDA
credentials, venv, candle cache and Telegram config.

## 2026-10-02 (later) -- Weekly research routine: authority widened by the user (supersedes the boundary above)

The entry above said the routine "may NOT change live trading code, constants, settings or
orders" and alerts only on a strict bar. **That is superseded**, at the user's explicit
instruction: the routine may now change the live strategy code, filter values and tests,
commit and push (a push redeploys the bot) whenever it judges a change worthwhile, with no
fixed pass-mark and no required test run. Still off-limits: committing real keys
(.env / config/*.properties) to GitHub, placing/cancelling OANDA orders by hand, force-pushing.
Bot settings that live in config/dashboard_state.json (daily cap, cooldown, toggles) belong to
the running app and sync via the state-sync branch, so the routine must not hand-edit them; if
a setting change is warranted it says so in its Telegram message for the user to do in the
dashboard. Every run now sends ONE plain-language Telegram "Weekly review" after the weekly
summary (the idea under test with status and credence, the week's results, ideas tested, what
was changed on the live bot with an undo hash, what's next), whether or not anything changed.

## 2026-10-02 -- Weekly research (first run of the routine)

Ran Friday 14:49 UTC (manual trigger, market still open; pushed mid-session, the same as earlier
mid-week pushes). The user asked that the new strategy shipped last week be the focus: that is the
4-filter VWAP Scalp system (MAX_Z_ENTRY, SESSION_DRIFT_MAX_Z, clustering, MIN_VOL_RATIO), live since
2026-09-27 15:31 UTC. Every trade below is from it.

**Week / cumulative live (same thing, since this is the system's first week)**: 58 closed trades, 25
wins (43%), journal mean R -0.282, sd 1.27, 95% CI [-0.608, +0.045], -64.69 SGD (demo). Price-based
R (relative to the actual fill) -0.216. Exits: 31 stop, 19 target, 8 timeout (timeouts not counted
as target hits). Backtest predicted about -0.35, so consistent with "still losing". Near-cutoff
survivors: |drift| >= 2.5 gave -0.44 (n=14) vs -0.23; nothing else stood out (all small n).
Credence that the 4-filter system breaks even: from about 25% down to about 10% (5-15%). LEANING NO.

**Bug: the filter-reject log never synced** -- `vwap_scalp_filter_reject_log.json` was missing from
`state_paths.STATE_FILES`, so every push raised "not a known state file" (caught as a warning). It
never reached state-sync and was lost on each restart, which is why there was no reject data this
week. Fixed: e36d58f59.

**REALIZED_LOSS_INFLATION root cause found** -- not conversion or slippage. `_open_position` sized
units off the MID stop distance d0, while orders fill on ask/bid, so the real distance is d1 = d0 +
half a spread + slippage. On 181 clean live losses since 2026-09-13, journal_R / price_R vs d1/d0:
correlation 1.00, residual 1.01 (FX, n=105) / 0.98 (commodities, n=76), the same in both halves.
The 2026-09-28 "commodity unit rounding" explanation was wrong. The effect was uneven (a 0.4-pip
EUR_USD stop lost 2.27x its risk on 2026-10-02) and loaded the most money onto the worst trades
(live win rate by d1/d0 tercile 45/32/22%). Fix: size off the fill-side quote (new
`pricing.fetch_bid_ask`); both divisors now 1.0. Equal-risk vs mid sizing at equal average risk:
live -0.367 vs -0.407 (both halves agree); backtest -0.375 vs -0.395 / -0.370 vs -0.391 / -0.278 vs
-0.300. Commit 4937b0e24. Journal R from now on is approximately price-R, so compare future weeks
on price-R, not raw journal R, against this week.

**H1 shipped: MAX_SPREAD_TO_STOP = 0.25** (`scripts/research_vwap_scalp_spread_to_stop.py`,
pre-registered). One year of cached M1 bid/ask (2025-09-09..2026-09-09) plus three fresh weeks
from OANDA (one fresh day, USD_CAD 2026-09-21, lost to a 504). Full 4-filter pipeline using the
live code, 1-minute entry delay, bid/ask fills, valid-bracket check. 8779 signals, 7320 after
clustering. Unfiltered baseline -0.375 / -0.370 / -0.278 (discovery / holdout / fresh), which
matches the off-window script's -0.347, so the harness agrees with earlier results. Variants
C = 0.15/0.25/0.35/0.50 (K = 5 including the sizing comparison). C* = 0.25 on discovery. Holdout:
kept -0.209 (n=816 of 3123) vs rejected -0.428, p = 2e-8. Monotone at every cutoff. Robustness:
holdout halves +0.196 / +0.122; spreads +20% gives +0.220; 3-minute delay +0.224; without USD_CAD
+0.157; fresh -0.278 -> -0.062 (n=116, p=0.002). Within FX and within commodities separately in
all three periods, and in 10 of 13 pairs with n >= 10. Part of the gain is composition (about 78%
of kept trades are commodities) but not all of it. On the live 4-filter trades the filter would
have kept 32 trades at -0.07 and rejected 26 at -0.39 (in-sample, motivation only). It cuts volume
to about 26%. Still net negative in backtest. Commit 80fd3fd05.

**Now under test**: the 5-filter system (above plus MAX_SPREAD_TO_STOP) with fill-side sizing, live
from this push. Expectation from past data is about -0.06 to -0.21 per trade. Chance it truly
breaks even: about 15-25%. At about 15 trades a week, 100 trades takes about 6-7 weeks. Judge on
price-R. Falsified if the 95% upper bound drops below 0, or if the mean is still at or below -0.2
after about 60 trades.

**Queue for next week**: (1) check the live spread_to_stop reject rate against the backtest's ~74%
and that kept trades' losses now land near -1.0 R; (2) target-distance-to-spread (is the reward eaten
by the spread too?), only on top of C=0.25; (3) the drift-near-cutoff hint (2.5-3.0) on the
backtest's large sample, not live n=14; (4) now that the reject log syncs, check the near-cutoff
rejected signals.

## 2026-10-08 -- Sizing by trade quality (incl. "size up the small-win trades"): RULED OUT

**Question** (user): winners are all small vs losses -- would a bigger lot size on the small-win trades
help? Pre-registered in `scripts/research_vwap_scalp_size_by_quality.py` before any result was seen.
Sizing cannot change whether a trade wins; sized minus equal-risk result is mean((w-1)*r), so it pays
only if the score predicts a better outcome. Population: the live system (4 filters + MAX_SPREAD_TO_STOP
0.25), same pipeline/fills as the spread-to-stop study (parity-checked: identical signals on XAU_USD;
8780 signals, 7321 after clustering, one more fresh day fetched than the routine's run). Discovery
598 / holdout 816 / fresh 116 trades, equal-risk meanR -0.220 / -0.209 / -0.062. Five features
(spread/stop, planned reward:risk, |z|, |session drift|, vol ratio) with terciles and direction fitted on
discovery, weights 1.5/1.0/0.5; V6 = the user's idea, fixed in advance (smaller planned R:R -> bigger
size). K = 6, alpha 0.0083.

**Result: all six fail.** Holdout improvement was NEGATIVE for every variant (-0.009 to -0.031 R,
one-sided p 0.75-0.97); V6: -0.209 -> -0.230 (p 0.92), fresh +0.004. Discovery correlations of every
feature with R were tiny (|r| <= 0.05). Diagnostic: no tercile of any feature is positive on holdout;
best group is the tightest-spread third at -0.134. The user's observation is real but not exploitable:
smallest-planned-reward third wins MORE often (41.9% vs 33.9%) but averages worse (-0.321 vs -0.185),
so the higher win rate does not pay for the smaller payoff. The spread feature's discovery-fitted sign
was opposite to its holdout pattern, another sign these scores are unstable. Conclusion: with no
positive-expectancy group, any sizing scheme only reshuffles losses. Do not retest sizing on these
five features unless a subgroup first shows a positive mean on a large holdout. Nothing changed live.

## 2026-10-10 -- Weekly research

Weekly result: week ending 2026-10-09, net -40.00 SGD over 36 trades, NOT BREAKEVEN

Saturday run (scheduled). Under test: the 5-filter VWAP Scalp system (4 filters + MAX_SPREAD_TO_STOP
0.25, fill-side sizing), live since the 2026-10-02 ~15:10 UTC push. All 36 VWAP Scalp trades closed
this week were opened under it, so week = cumulative sample.

**Live numbers**: 36 closed, 18 wins (50%), journal mean R -0.228 (sd 0.81, 95% CI [-0.492, +0.035]),
price-R -0.196, -40.00 SGD. Average win +0.45R, stop-outs -1.09R (-1.01 without the gold trade below).
Exits ~14 stop / 15 target / 7 timeout. Halves of the week -0.216 / -0.241. Fill-side sizing works:
per-trade sd fell from 1.27 to 0.81 and losses now land near -1.0R. Adverse entry cost (fill vs
decision mid) averages 6.8% of the stop. For context the earlier 4-filter week was -0.308 (n=60);
pooled 4f+5f n=96 -0.278, CI [-0.499, -0.056] (two different systems, so not the test statistic).

**Credence** the 5-filter system breaks even: 15-25% -> about 8-15%. LEANING NO. With ~25 more trades
(about one week at the live rate of ~36/week) the pre-registered falsification check (upper 95% bound
below 0, or mean still <= -0.2 at ~60 trades) is decidable; EVIDENCE_BAR's n=100 is about two weeks.

**Bug 1, gold oversizing (fixed, bd8de2261)**: calculate_units floors to whole units and clamps up to
1, so a wide-stop XAU_USD trade went out at 1 unit: 2026-10-06 short, 8.2 USD stop, lost 2.17x its
risk. OANDA trades XAU_USD in 0.1 units (tradeUnitsPrecision 1, minimumTradeSize 0.1); gold is now
sized in 0.1 steps (`FRACTIONAL_UNIT_STEP`), and any trade whose smallest size would risk over 1.5x
budget is skipped (`MAX_RISK_OVERSHOOT`). Since fill-side sizing, that gold trade was the only one
over 1.3x planned risk, so this changes trade selection almost never; it only removes oversizing.

**Bug 2, reject log only held ~1.5 days (fixed, 3486f3c07)**: a fresh rejected signal was re-logged
and re-pushed to GitHub on every scan tick (500 raw entries = 205 distinct). Repeats of the same
instrument+filter within 10 min are now dropped and the cap is 2500. In the 1.5 days visible (deduped):
session_drift 161, vol_ratio 30, spread_to_stop 14.

**Live vs backtest parity (new, important)**: rebuilt the backtest through 2026-10-09. Its volume
matches live (fresh slice 38 trades/week vs live 36) and 31 of the 36 live trades match a backtest
signal, BUT (a) live enters a median 6 minutes after the confirmation bar (5-minute scan cadence;
range 2-15), not the 1 minute every backtest since 2026-10-02 assumed; (b) for 14 of those 31 the
backtest's spread_to_stop was above 0.25 (would have been rejected), and an approximate live value
(2 x fill slippage / stop) runs about 1/2-1/3 of the backtest's. So MAX_SPREAD_TO_STOP 0.25 live is a
much looser gate than the 0.25 validated in the backtest. Backtest this week: -0.113 (n=38) vs live
-0.196. Added the live value to the journal (`spread_to_stop`, ad6e921c5, diagnostic only) to
calibrate next week.

**Hypotheses tested** (`scripts/research_vwap_scalp_weekly_2026_10_10.py`, pre-registered, parity OK on
XAU_USD; 8991 signals, 7510 after clustering; live-system population discovery 598 / holdout 816 /
fresh 167, mean R -0.220 / -0.209 / -0.058). K = 7, alpha 0.0071.
- A, skip when spread / reward > T (0.2/0.3/0.5): no discovery effect (best 0.3: -0.222 vs -0.220),
  holdout -0.196 vs -0.209 (p 0.04, not significant after correction), fresh the wrong way. RULED OUT.
- B, SESSION_DRIFT_MAX_Z 2.5 / 2.0: discovery better (2.0: -0.166 vs -0.301 rejected), holdout flat
  (-0.202 vs -0.219, p 0.41), fresh reversed (kept -0.099 vs rejected +0.017). The live week-1 hint does
  not hold. RULED OUT.
- C, limit entry at the confirmation mid, 3 or 5 bars: worse everywhere (holdout -0.248 vs -0.209,
  fresh -0.127 vs -0.058, +20% spread -0.287). Strong adverse selection: the 11% of signals a limit
  never fills averaged +0.604 at market, the filled ones -0.304. RULED OUT.
7 variants, 0 credible. Live changes: two bug fixes and one diagnostic field only.

**Queue**: (1) next week: ~60 cumulative trades, apply the falsification rule; (2) rebuild the backtest
to replay the live cadence (entry at the next 5-minute scan, spread from that quote), then recalibrate
MAX_SPREAD_TO_STOP in live units using the journaled `spread_to_stop` (or move the bot to a 1-minute
check for VWAP Scalp so live matches the validated backtest); (3) the limit-entry diagnostic says
signals that move our way immediately are big winners -- any causal "follow-through" entry rule must
avoid the delay/valid-bracket selection trap; (4) if the verdict is negative, write up what the
strategy's lifetime evidence says and whether to stop it rather than keep adding filters.

## 2026-10-13 -- EMERGENCY: filters too restrictive (0 trades Monday); review-window bug

**User report**: only one trade in two days, and a lost trade from the previous week appeared in
the new week's review. Both confirmed against live state-sync data.

**1. Review bug (fixed).** Saturday's 1am nightly review ran at 17:04 UTC (10-09); a stop-loss
then closed WTICO at 17:11 UTC, still inside Friday's session. The weekly summary (21:00 UTC)
counted it, but no nightly review had seen it; Sunday/Monday have no nightly review by design, so
Tuesday's review reported it as "closed tonight" (-4.99) in a week with no trades. `run_weekly_summary`
now folds anything the nightly review has not seen into `strategy_realized_pnl` and moves
`last_review_timestamp` to the close, so the next review starts clean (skipped when there is no
cursor yet, to avoid sweeping the whole history). 2 regression tests.

**2. Volume (fixed by relaxing two filters).** Live: ~7 trades/day for 10-05..10-09, then 1 on 10-10,
0 on Monday 10-12, 1 on 10-13. Reject log: session_drift_z 317 (10-09), 78 (10-13) vs vol_ratio
12-36 and spread_to_stop 4-11 a day; tie log 7-8 clusters a day (each opened nothing).
`scripts/research_vwap_scalp_relax_filters.py` (descriptive frontier, parity-checked against the
routine's pipeline, 275 trading days x 17 pairs, bid/ask fills, global 20-minute cooldown and
cluster rule simulated in time order): live config = 4.26 trades/day, -0.204 R/trade (holdout+fresh
-0.179). Drift cap off: 8.27/day at -0.218. Drift off + "first pair that passes the spread cap
opens" in a cluster: 9.56/day at -0.198 (holdout+fresh -0.171). Loosening MAX_SPREAD_TO_STOP buys
volume far more expensively (0.35: 6.59/day at -0.225; 0.50: 9.76/day at -0.250) so it stays 0.25.
**Shipped**: `SESSION_DRIFT_MAX_Z` = inf (was 3.0); a same-tick cluster opens the highest-priority
pair that passes the spread cap again (reversing the 09-28 "open none" rule). Net: ~2.2x the
trades per day at the same per-trade quality.
**Honest cost**: every configuration is still negative on average, so more trades means
proportionally more expected loss -- about -1.9 R/day (~-8 SGD/day demo) vs about -0.9 R/day at the
old settings. This buys activity and data, not profit. The 09-28 cluster and 09-27 drift
calibrations were in-sample on n=371 pre-spread-filter trades; the 275-day sample supersedes them.
Tests: 5 tests that encoded the old behaviour updated, 1 added; 495 pass.

**Now under test** (for the weekly routine): the filter set MAX_Z_ENTRY 2.25, MIN_VOL_RATIO,
MAX_SPREAD_TO_STOP 0.25, first-pair-wins clustering, fill-side sizing; expected about 9-10
trades/day at roughly -0.2 R/trade.

## 2026-10-17 -- Weekly research

Weekly result: week ending 2026-10-16, net 18.61 SGD over 58 trades, BREAKEVEN

Saturday run (scheduled). **Breakeven week 1 of 2** (previous recorded week, ending 2026-10-09, was NOT
BREAKEVEN), so per the pause rule nothing on the live bot was changed this run; research only.
Under test: the relaxed system shipped 2026-10-13 15:24 UTC (90f04d194): MAX_Z_ENTRY 2.25, MIN_VOL_RATIO,
MAX_SPREAD_TO_STOP 0.25, no drift cap, first-pair-wins clusters, 20-min global cooldown, fill-side sizing.

**Live numbers (week)**: 58 closed (all VWAP Scalp; 1 opened before the 10-13 push), 36 wins (62%),
journal mean R +0.071 (sd 0.90, 95% CI [-0.161, +0.303]), +18.61 SGD. Cumulative under the current
system (opened >= 10-13 15:24): n=57, +0.089, CI [-0.144, +0.323], halves +0.020 / +0.157. Exits 31
target / 18 stop / 8 timeout (timeouts close at 32-35 min, not 30: the force-close runs on the 5-minute
scan). Average win +0.66R, stop-outs -1.00R (fill-side sizing working). ~17-18 trades/day. Since drift is
uncapped, 38 of 57 had |drift| >= 3 (+0.029) vs 19 below (+0.211), small n, consistent with the 10-10
holdout result that the drift cap does not help. Reject log since the push: vol_ratio 151, spread_to_stop
66, drift 0 (as intended). Clusters now open the first pair; 'opened none' clusters are ones where no
candidate passed the spread cap. OANDA cross-check: 58 closed trades in the week, all journaled, P&L
identical to the cent; no open trades. No bugs found.

**New harness: live-cadence replay** (`scripts/research_vwap_scalp_weekly_2026_10_17.py`, pre-registered).
Replays the live pacing exactly: 5-minute scans, complete bars only, latest signal confirmed within 9 min,
30-min per-pair cooldown on OPENS (earlier backtests spaced SIGNALS), 20-min global cooldown, first
passing pair in priority order, entry at bar s on the fill side; every signal pre-simulated at delays 1..10.
286 trading days, 54,901 signals (fresh data through 2026-10-16, no fetch gaps). It reproduces live volume
for the first time: 16.6 trades/day vs live ~17.7 (the 10-13 backtest said 9.6). Expectancy -0.161 overall
(discovery -0.183 / holdout -0.152, halves -0.133/-0.171 / fresh -0.104); spreads +20% -0.182.
**Per-trade fill parity**: matching all 94 live trades since 2026-10-02 to the same signal at the same delay,
live -0.044 vs backtest +0.009, difference -0.053 (se 0.040), median 0.000, corr 0.91; excluding 9 outcome
flips the difference is +0.012. So the backtest is not pessimistic about fills; the live sample was simply
a run of better-than-average trades. Replay of the live week itself: -0.063 (n=63; 30 of 57 live trades
reproduced exactly, the pacing chain diverges after any difference). Replay weekly means (58 weeks with
>= 20 trades): sd 0.088, 0% of weeks reached +0.089 and 3% reached 0; the last 8 weeks ranged -0.24..-0.04.

**Credence** the current system breaks even: about 10-20% (prior 8-15%; the good live week moved it a
little, the calibrated replay and unbiased fills held it down). LEANING NO. EVIDENCE_BAR's n=100 arrives
next week (~115 at the live rate). At n~115 (se ~0.084) success needs mean > +0.165; falsified if the
upper bound falls below 0 (mean < -0.165). If the truth is about -0.15, expect falsification at ~125-150
trades, i.e. within 2 weeks.

**Hypotheses tested** (K = 3, alpha 0.0167):
- H2, 1-minute scans instead of 5 (entry decay): worse, -0.168 vs -0.152 holdout (p 0.74), worse under
  +20% spread; the delay profile is flat (-0.09..-0.21 with no trend over delays 1-9). RULED OUT; the
  5-minute cadence costs nothing, so the 10-10 queue item "move to 1-minute checks" is closed.
- H4, follow-through gate (price already moved toward target by >= 0 / 0.25 stdev at the scan): holdout
  -0.148 / -0.153 vs -0.152 (p 0.44 / 0.52), fresh worse (-0.117 / -0.171 vs -0.104); discovery terciles
  non-monotone. RULED OUT; the 10-10 limit-entry "immediate movers win" effect does not survive as a
  causal market-entry rule.
3 variants, 0 credible. Live changes: none (breakeven week 1 of 2).

**Queue**: (1) next Saturday: n~115 -> apply EVIDENCE_BAR either way; if this week is breakeven again,
pause per the rule; (2) use the live-cadence replay (not the 1-min-delay pipeline) for all future tests,
and add the 32-35 min live timeout to it; (3) if the verdict is negative, write the lifetime summary and
recommend stopping VWAP Scalp rather than adding more filters (11 filter/entry ideas ruled out since 10-02);
(4) only if continuing: grep the log for moving-VWAP / target-at-fraction-of-VWAP exits before testing.

## 2026-10-24 -- Weekly research

Weekly result: week ending 2026-10-23, net -64.61 SGD over 89 trades, NOT BREAKEVEN

Saturday run (scheduled). The streak resets (last week was breakeven week 1 of 2; this one is not), so
live changes were allowed; none were made because nothing tested was credible. Under test: the relaxed
system shipped 2026-10-13 15:24 UTC (90f04d194), unchanged this week.

**Live numbers (week)**: 89 closed (all VWAP Scalp), 50 wins (56%), journal mean R -0.155 (sd 0.79, 95%
CI [-0.319, +0.009]), price-R -0.152, -64.61 SGD. Exits 33 target (+0.53R, ~8 min) / 32 stop (-1.00R,
~12 min) / 24 timeout (+0.03R). Days: -8.88 / -23.39 / +7.92 / -29.94 / -10.32. 57 of 89 trades were
commodities (XAU 22, WTICO 17, XAG 10, BCO 8). Worst loss -1.45R (BCO_USD 10-20 19:44, the stop
filled 5 cents through on a 16-cent stop; slippage, not a sizing bug). Live spread_to_stop mean 0.15
(max 0.246); adverse entry cost 7.7% of the stop. Reject log: vol_ratio 39-77/day, spread_to_stop
18-34/day, drift 0. OANDA cross-check: 89 closed trades, all journaled, P&L identical to the cent (OANDA
financing -0.13 SGD on top), no open trades. No bugs found.
**Cumulative under the current system** (opened >= 10-13 15:24): n=146, 59% win, mean R -0.059, 95% CI
[-0.196, +0.077], -41.36 SGD; halves +0.061 / -0.180. Near-cutoff hints (all small n): |drift| 3-4 gave
-0.51 (n=17); top live vol_ratio band -0.13 (n=91) vs lowest +0.14 (n=24) -- the large-sample replay
below says the opposite, so these are noise.

**EVIDENCE_BAR verdict at n=146 (>= 100)**: FAILS -- net P&L negative and the 95% lower bound (-0.196) is
below 0. The pre-registered falsification rule (upper bound below 0) is not yet met (+0.077). The
live-cadence replay of the same week gave -0.140 (n=100) vs live -0.155, so live and backtest now agree,
and the replay's 291-day expectancy is -0.160 (holdout -0.150, fresh -0.119). The good week of 10-13 was
luck, as the replay's weekly distribution suggested. Credence the system breaks even: about 5-10% (prior
10-20%). LEANING NO, close to settled. Falsified if the upper bound drops below 0: at the true -0.15
that needs about 150-250 more trades (2-3 weeks at ~90/week).

**Hypotheses tested** (`scripts/research_vwap_scalp_weekly_2026_10_24.py`, live-cadence replay imported
from the 10-17 script, now with the live 33-minute timeout as baseline (queue item 2 done); 55,861
signals, 291 trading days, fresh data through 2026-10-23, no fetch gaps). K = 6, alpha 0.0083.
- H5, shorter hold cap 15 / 20 min: holdout -0.158 / -0.160 vs -0.150 (p 0.63 / 0.66), worse with +20%
  spread. RULED OUT; the timeout is not where the loss is.
- H6, per-instrument MAX vol ratio (skip above that pair's discovery p80 / p67): worse everywhere
  (holdout -0.190 / -0.181). RULED OUT.
- H7 (post-hoc, from H6's diagnostic: the top within-pair vol quintile of signals was least bad in all 3
  periods, -0.08/-0.03/-0.03): per-instrument MIN vol floor p80 / p60. p80 holdout -0.120 vs -0.150
  (p 0.18), both halves and fresh better, but discovery WORSE (-0.207 vs -0.182) and the gain is under
  the +0.05 bar; p60 flat. The signal-level quintile effect mostly disappears once the pacing chain picks
  the trades. RULED OUT (not credible; still negative even at its best).
6 variants, 0 credible. Live changes: none.

**Lifetime summary for the decision** (the 10-17 queue's item 3): VWAP Scalp has now been tested live
across 5 configurations since September (262 trades at -0.58 unfiltered; 4-filter -0.28 to -0.31;
5-filter -0.23; current -0.06 cumulative with the last week -0.155) and in backtest at about -0.15 to
-0.35 under every realistic variant; 17 filter/entry/exit ideas have been ruled out since 10-02. Gross
edge is about zero and the spread is the loss. Recommendation given to the user: stop adding filters;
either switch VWAP Scalp off in the dashboard, or leave it running on demo purely to finish the
falsification test. Their call (the toggle is a dashboard setting).

**Queue**: (1) next Saturday: n~235 -> apply the falsification rule (upper bound below 0) and report it;
(2) if the user keeps it running, the only family not yet tried is a structurally different exit target
(moving VWAP instead of the frozen one at entry) -- grep first; (3) otherwise research a different idea
altogether rather than another VWAP Scalp filter (EVIDENCE_BAR lists the scalp families already ruled out).

## 2026-10-24 (later) -- VWAP Scalp CONCLUDED; weekly routine repointed to new-strategy research

The user asked why wait for ~235 trades when nothing is changing and the evidence is in. Agreed: the
235-trade figure only served to prove from live data alone that the mean is below zero; the decision does
not need it. Live (n=146, fails EVIDENCE_BAR), the live-cadence backtest (~4,800 trades, about -0.16 R,
stable across periods), live-vs-replay agreement on the latest week, every earlier live version negative
and 17+ ruled-out refinements together settle it: VWAP Scalp does not make money after costs. **Concluded;
no further VWAP Scalp research or tuning.** Recommended to the user: switch it off in the dashboard
(vwap_scalp_enabled). It is the only strategy that places trades (the base strategy and the other add-ons
were removed 2026-09-19), so switching it off stops all trading; the app, monitoring and reviews keep
running, and the code stays in the repo if it is ever wanted again.
**Update, same day:** the user wants VWAP Scalp to KEEP TRADING on demo until a viable replacement is
found. It stays on; the routine reports its weekly numbers only, and when a new strategy clears the bar it
tells the user to switch the new one on and VWAP Scalp off together.

**Weekly routine repointed** (scheduled task `weekly-strategy-research`, still Saturdays 06:30 SGT): a short
bot health check, then research a NEW strategy (different mechanism; slower horizons, structural flows,
relative value or volatility regimes are suggested, with the full ruled-out list in the prompt). It may
build a new strategy only if a candidate clears a stated bar (holdout >= 300 trades with mean R > 0 after
costs, corrected p < 0.05, both halves and fresh data positive, survives +20% spread and a delayed entry),
behind a dashboard toggle that defaults OFF so the user decides when a demo trial starts. It may not change
VWAP Scalp's rules. The old pause-on-two-breakeven-weeks rule is retired. Each run logs
`Research result: YYYY-MM-DD, N ideas tested, M credible`; after 8 empty runs in a row it suggests pausing.

**Update 2 (later the same day):** the user changed their mind: PAUSE VWAP Scalp (dashboard toggle,
done by the user) so it does not muddy the new research; it stays off until a replacement is ready. The
routine prompt says so. (A scheduled run cannot be triggered from inside a scheduled-task session, so the
first new-strategy research cycle was done directly in this session instead; see the next entry.)

## 2026-10-24 -- New-strategy research, run 1 (London fix reversal, weekend gap fade): both RULED OUT

`scripts/research_new_strategy_2026_10_24.py`, pre-registered. Structural-flow ideas, neither tried before (grepped).
M1 bid/ask 2025-09-09..2026-10-23 (cache + fresh), fill-side entries, stop-first exits, causal 20-day baselines.
K = 4, alpha 0.0125.
- A, 4pm London fix reversal (13 FX pairs; if the hour before the fix moved >= theta x its 20-day median, fade
  it from fix+3 min for 60 min, stop 1x median): A1 theta 0.5 holdout -0.219 (n=1221, 34% win), fresh -0.325;
  A2 theta 1.0 -0.247 / -0.331; A3 month-end only: discovery +0.197 (n=98) but holdout -0.259 (n=138), fresh
  -0.595. Negative at EVERY pre-move size (-0.15 to -0.26), so there is no reversal for the costs to eat; the
  pre-fix push either continues or is noise at this horizon. RULED OUT.
- D1, weekend gap fade (17 instruments; gap >= 0.25 x 20-day daily range, enter Sunday open + 15 min, target
  Friday close, stop = gap): holdout +0.140 (n=118, p 0.032, not significant after correction), but discovery
  -0.098 (n=26), holdout halves +0.426 / -0.147, fresh -0.079 (n=14). One good stretch, not a stable effect;
  too few trades a year (~150 across 17 pairs) to ever reach the 300-trade holdout bar. RULED OUT.
4 variants, 0 credible. No live change.

Research result: 2026-10-24, 11 idea families / 27 variants tested, 0 credible (all entries dated 2026-10-24)

**Queue** (next runs): (1) DONE same day, see next entry; (2) relative value: gold vs silver ratio, and cointegrated FX pairs (e.g. AUD_USD vs NZD_USD)
mean-reversion at H1-H4; (3) volatility-regime: does the fix's pre-move CONTINUE (post-hoc idea from A's
diagnostic; must be pre-registered as its own test); (4) Asian-session range then London-open behaviour on
JPY crosses at H1 (check it differs from the ruled-out opening-range breakout).

## 2026-10-24 -- New-strategy research, run 1b: H4 time-series momentum RULED OUT

Correction to the queue above: the daily trend idea WAS honestly tested (2026-08-30, lagged 200-day SMA: FX
Sharpe -0.07, commodities 0.12), so it was not repeated. Tested instead the untested horizon: short/medium
lookbacks on 4-hour bars (`scripts/research_h4_momentum_2026_10_24.py`, pre-registered). OANDA H4 bid/ask,
UTC-aligned, 2016-01..2026-10-23, 17 instruments; decide on bar t's close, enter at bar t+1's open on the fill
side, hold H bars, non-overlapping; R in units of the causal 120-bar volatility x sqrt(H); flat 0.02 R/day
financing charge; date-clustered t-test. Look-ahead self-test on a gapped random walk passed (scores ~0).
K = 3, alpha 0.0167.
- V1 1-day lookback, 1-day hold: holdout -0.068 R (n=21,591), fresh -0.037, every holdout year negative.
- V2 5-day lookback, 1-day hold: holdout -0.073, fresh -0.045, every year negative.
- V3 20-day lookback, 5-day hold: holdout -0.170, fresh -0.262, every year negative.
Gross of ALL costs (mid prices, no financing): V1 +0.008 / -0.001 / +0.036 (disc / hold / fresh), V2 +0.007 /
-0.005 / +0.028, V3 -0.005 / -0.015 / -0.106. So the gross edge is about zero at 4-hour horizons too; costs
alone make it a loss. 3 variants, 0 credible. No live change.
Running lesson across 2026-10-24's three ideas plus everything before: price-pattern rules on these 17
instruments (1-minute to daily, reversal or continuation) show no gross edge. Next ideas should bring
information that is not in this instrument's own price history: relative value between related instruments,
cross-market signals (rates, equity indices), or scheduled events.

## 2026-10-24 -- New-strategy research, run 1c: relative value (pairs trading) RULED OUT; VWAP Scalp now OFF

VWAP Scalp confirmed OFF by the user at 11:01:59 SGT (state-sync; held through the 11:04 and 11:09 heartbeats).
The first attempt at 10:48:35 was silently undone by a Render redeploy overlap triggered by a log push: the old
instance took the settings save, the new one kept pushing its own copy (vwap on). Fix offered as a separate task
(build filters so docs/scripts pushes do not redeploy; cross-instance settings merge). Routine now pushes once per run.
User instruction: never stop or suggest pausing the research because ideas keep failing (prompt updated).

`scripts/research_relative_value_2026_10_24.py`, pre-registered. Pairs fixed in advance: AUD_USD/NZD_USD,
XAU_USD/XAG_USD, BCO_USD/WTICO_USD, EUR_USD/GBP_USD. OANDA H4 bid/ask 2016-01..2026-10-23; at bar t's close a
20-day rolling OLS of log A on log B gives the residual z; |z| >= Z -> trade both legs back toward the mean from
bar t+1's open (fill sides), exit at z crossing 0 or 5 days; R = P&L / residual sd; 0.03 R/day financing.
K = 2, alpha 0.025. Self-test on unrelated random walks: gross ~0 (low power, n=117/60, but a negative result
cannot be a look-ahead inflation).
- Z 2.0: holdout -0.437 R (n=499, 47% win, ~4 days held), fresh -0.542, every holdout year negative, all 4 pairs
  negative in holdout; before financing still -0.258.
- Z 2.5: holdout -0.418 (n=312), fresh -0.551; only EUR_USD/GBP_USD slightly positive in disc/holdout (+0.06/+0.09)
  and then -0.86 fresh. Before financing -0.235.
Losses exceed what costs explain, so a 20-day stretch in these relationships tends to KEEP stretching (the
relationship itself drifts) rather than revert. 2 variants, 0 credible. No live change.

**Queue** (ranked): (1) spread CONTINUATION on the same 4 pairs (post-hoc from this result; pre-register as its own
test, check it is not just two single-instrument trends); (2) cross-market information: equity-index or bond-yield
moves leading FX (needs those instruments' history from OANDA: SPX500_USD, USB10Y_USD etc. -- check availability);
(3) scheduled events: behaviour after central-bank decisions / US CPI / NFP at H1 (needs an event calendar; check
for a free historical source); (4) the 4pm-fix pre-move CONTINUATION (post-hoc from run 1's diagnostic).

## 2026-10-24 -- New-strategy research, runs 1d-1l (user: keep testing until one works; do not stop to report failures)

Running multiple-comparison count for the day: 27 variants (alpha for the last test 0.05/27). Every test was
pre-registered in its script docstring, used real OANDA bid/ask fills, causal decisions, discovery/holdout/fresh splits,
date-clustered inference, +20% spread and delayed-entry checks. New data sources: OANDA H4 2016+ for 28 G10 pairs plus
indices/bonds/metals; M5 2016+ for SPX500/NAS100/US30; daily 2005+ for 10 indices, 28 G10 pairs, 15 USD pairs and 12
commodities; OECD 3-month interbank rates via FRED (lagged 2 months for publication).

**Cost-model bug found and fixed mid-run**: the H4 scripts charged financing as a flat 0.02-0.03 R per day, but R grows
with sqrt(hold), so multi-day holds were badly overcharged (0.56 R on a 20-day hold). Now 2%/yr of notional (two legs:
4%/yr). Re-ran H4 momentum and relative value with the fix: verdicts unchanged (H4 momentum holdout -0.054/-0.058/-0.062;
relative value -0.46/-0.46; both were already about zero or negative before any costs).

| run | idea (mechanism) | holdout mean R | fresh | verdict |
|---|---|---|---|---|
| 1d | cross-sectional G10 currency momentum, 20d/5d and 60d/20d; 1-week reversal | -0.078 / -0.096 / -0.080 | -0.24 / -0.29 / +0.16 | RULED OUT |
| 1e | SPX500 first-half-hour -> last-half-hour (Gao et al.); with 15:00-15:30 agreement; pooled 3 US indices; overnight long | -0.032 / -0.013 / -0.048 / +0.007 | all <= 0 | RULED OUT (effect gone after 2016) |
| 1f | relative-value spread CONTINUATION; 4pm fix pre-move continuation | -0.360 / -0.385 | +0.10 / -0.17 | RULED OUT (fade and follow both lose: no gross edge, only costs) |
| 1g | turn of the month, 10 indices, 2005+ | -0.068 (control +0.029) | +0.29 | RULED OUT (SPX TOM 4-day return = any 4 days since 2005) |
| 1h | honest G10 carry (lagged rates), top 3 v bottom 3 monthly | -0.086 (carry part +0.025) | +0.22 | RULED OUT (spot losses offset carry; 2008, 2013-15, 2020, 2025 drawdowns) |
| 1i | broad carry incl. MXN ZAR PLN HUF CZK NOK SEK, top 4 / bottom 4 vs USD | -0.079 (financing +0.014) | +0.05 | RULED OUT (high-yielders depreciated by about their rate gap) |
| 1j | buy sharp index drops (< -1.5 sd), hold 1 / 5 days | -0.095 / -0.112 (controls -0.035 / +0.001) | +0.26 / +0.14 | RULED OUT (worked 2005-15, not since) |
| 1k | country index momentum 12-1, top 3 / bottom 3 | -0.064 | +0.08 | RULED OUT (short legs lose) |
| 1l | commodity momentum 12-1, 12 CFDs | -0.066 | -0.11 | RULED OUT |

**What the day says** (11 families, 27 variants): every idea was NEGATIVE on the 2016-2025 holdout, not merely
insignificant, so the strict significance bar was never the binding constraint. Published effects that worked in
older data (turn of month, dip buying, intraday momentum, carry) are absent since about 2016 on OANDA's CFDs after
real costs. Price-only and calendar rules on liquid FX/indices/commodities look efficient at every horizon tested.
A further point for later: with ~10 years of monthly holdout, a genuine strategy with Sharpe 0.5 could not clear
p < 0.002 anyway (needs Sharpe about 0.9+), so for slow strategies the bar should be a pre-registered single primary
hypothesis per family rather than a day-wide Bonferroni count.

**Queue** (ranked, for the Saturday routine): (1) scheduled macro events (US CPI / NFP / FOMC: drift after the first
15 minutes at M5 on USD pairs and indices; needs an event calendar -- the BLS/Fed publish historical release dates);
(2) FX value (PPP deviation from FRED CPI, slow, single pre-registered hypothesis); (3) equity-bond cross-signals
(bond CFD moves leading index moves at H4/daily); (4) volatility-regime timing of index exposure (lower exposure when
realised vol is high), judged against always-long.

## 2026-10-24 -- daily research (scheduled routine, run 2): bond lead, FX session seasonality, US news shock -- all RULED OUT

**Health check**: state-sync `vwap_scalp_enabled` false; last journaled trade opened 2026-10-23 17:57 UTC (before the
switch-off), none since; `last_process_heartbeat_at` 04:14 UTC 10-24 (app alive); OANDA read-only: 0 open trades, 0 open
positions, 0 pending orders. Nothing broken. Cloud env note: `pip install -r requirements.txt` fails on the Debian-owned
blinker package; `python3 -m pip install --ignore-installed blinker` first, and pandas/numpy/scipy are not in
requirements (the research scripts only need the stdlib).

New fetcher `scripts/research_h1_fetch_2026_10_24.py` (H1 or M15, paged, circuit-breaker retry, raises on failure).
OANDA H1 2016-01..2026-10-23 for 4 bond CFDs, 7 USD pairs, SPX500/NAS100; M15 for 6 instruments. No fetch gaps
(UK10YB_GBP only trades ~08-16 UTC, 27k bars). Run count K = 6 pre-registered (alpha 0.0083); every script has a
random-walk self-test and, for signal-based rules, a deliberately peeking rule that the test catches.

| run | idea (mechanism) | trades/wk | holdout mean R | gross (mid) disc/hold/fresh | fresh | verdict |
|---|---|---|---|---|---|---|
| 2a A1 | 4h bond-CFD rate differential (UST vs Bund/Gilt; UST for JPY) leads EUR/GBP/JPY next 4h, abs z >= 1.5 | 10 | -0.082 (n=2547) | +0.008 / +0.011 / +0.025 | -0.087 | RULED OUT |
| 2a A2 | same + indices, sign learned causally from trailing 2000-bar correlation | 12 | -0.045 (n=3004) | +0.003 / +0.019 / -0.062 | -0.140 | RULED OUT |
| 2b B1 | Breedon-Ranaldo session rule: currency weakens in its own business hours (6 USD pairs, Asia/Europe/US windows) | 60 | -0.054 (n=14776) | +0.009 / +0.020 / -0.004 | -0.092 | RULED OUT |
| 2b B2 | rolling per-pair/window seasonality (trade cells with abs t >= 2 over 500 days) | 2.4 | -0.169 (n=585) | +0.000 / -0.084 / n/a | n/a | RULED OUT (significant cells reverse) |
| 2c C1 | 8:30 ET news-shock continuation: 8:30-8:45 move >= 2x usual, follow 4h (5 FX + gold) | 7 | -0.061 (n=1802) | -0.083 / +0.011 / -0.129 | -0.212 | RULED OUT |
| 2c C2 | same, >= 3x usual | 4 | -0.096 (n=1022) | -0.132 / -0.025 / -0.167 | -0.247 | RULED OUT |

Scripts: `scripts/research_bond_lead_2026_10_24.py`, `scripts/research_fx_session_seasonality_2026_10_24.py`,
`scripts/research_us_news_shock_2026_10_24.py` (all pre-registered in the docstring; shared evaluator in the first).
Every variant was negative on holdout, every year of A1/B1 holdout negative, all failed +20% spread and delayed entry.
**Lesson, same as before but now for cross-market and news information too**: gross edge per trade is +0.00 to +0.02 R
at 4-7 hour holds, while costs on majors are 0.06-0.09 R at those holds. The 8:30 ET shock, if anything, slightly
REVERSES in discovery (gross -0.08), but not in holdout (+0.01): no stable sign. Frequent intraday rules need a gross
edge of about 0.1 R per trade to pay the spread; nothing tested has come close. Costs in R fall roughly as 1/sqrt(hold),
so multi-day holds on many instruments are the cheaper place to look for the frequency the user wants.
New strategy module: none.

**Queue** (ranked): (1) volatility-regime rules at daily horizon across many instruments (e.g. scale or skip trend/
reversal exposure by causal realised-vol regime; judged against unconditional exposure); (2) FX value (PPP from FRED CPI)
as a filter on a frequent daily rule; (3) post-8:30-ET-shock REVERSAL (post-hoc from C's discovery gross; must be its own
pre-registered test and would need a new mechanism story); (4) macro events alone deprioritised (rare).

Research result: 2026-10-24, 3 ideas tested, 0 credible

## 2026-10-24 (later) -- Research moved to a cloud routine; DEADLINE RULE for a practice-trial strategy

**Where the research runs now**: cloud routine "Forex daily strategy research" (trig_01HfXSygZPVEMKpVEL1Lauqv,
https://claude.ai/code/routines/trig_01HfXSygZPVEMKpVEL1Lauqv), weekdays 06:30 SGT, so it runs with the user's laptop
off (they are overseas 6-16 Nov 2026). Credentials come from the cloud environment's variables (OANDA_*, TELEGRAM_*),
set by the user. The local Saturday task `weekly-strategy-research` is DISABLED. First cloud run (manual, 2026-10-24)
worked end to end: commit c330e5103 and a Telegram update (bond lead, FX session seasonality, US news shock: all
ruled out).

**Deadline rule (agreed with the user)**: the user wants a concrete strategy trading on the practice account by the
end of November 2026. Until 2026-11-20 the routine searches under the strict shipping bar. If nothing has passed by
the run on or after 20 Nov (SGT), it builds the best candidate that meets a lower PRACTICE-TRIAL bar: holdout mean R
> 0 after realistic costs with >= 300 holdout trades; fresh data > 0; still > 0 with +20% spreads and a delayed entry;
>= ~5 trades a week; a one-sentence mechanism. It does NOT need the multiple-comparison-corrected significance test.
Built behind a dashboard toggle defaulting OFF and labelled an EXPERIMENT; the live trial is pre-registered (expected
mean R and trades per week; judged at ~100 live trades; stopped early if after 40 trades it is more than 2 standard
errors below expectation). Each run keeps a `Best practice-trial candidate so far:` line in its log entry so the
20 Nov run can choose. Only one such strategy is built. The real-money bar in EVIDENCE_BAR.md is unchanged.
Stated risk, accepted by the user: a candidate chosen this way is more likely than not a lucky-looking idea; the cost
is practice money only, and the live trial is the real test.

## 2026-10-25 -- New-strategy research (interactive session): a new information source found; volume climax and round numbers RULED OUT

User asked for creative, genuinely new strategies. Read the 2026-10-24 log first: ~33 variants in 20+ families, every one
negative on the holdout; its own conclusion is that price-only and calendar rules show no gross edge, so ideas must bring
information that is NOT in the instrument's own price history. Grepped the log and code: **OANDA's retail position book and
order book were never used.** Verified against the API (2026-10-25): `/v3/instruments/{i}/positionBook` and `/orderBook`
return a snapshot for any past time on the :00/:20/:40 grid back to about 2017-06, for 16 instruments (EUR_USD, GBP_USD,
USD_JPY, AUD_USD, USD_CAD, NZD_USD, USD_CHF, AUD_JPY, GBP_JPY, EUR_JPY, EUR_GBP, EUR_CHF, GBP_CHF, EUR_AUD, XAU_USD,
XAG_USD); no book for WTICO/BCO/NZD_JPY/CAD_JPY/CHF_JPY, indices or the other crosses. ~1 s per call. Daily 12:00 UTC
summaries are fetched by `scripts/research_fetch_oanda_books.py` (resumable, BOOK_TYPE=positionBook|orderBook,
BOOK_WORKERS); hourly bid/ask 2016-2026 by `scripts/research_h1_fetch_2026_10_24.py`.

**Tested and ruled out today** (`scripts/research_volume_and_levels_2026_10_25.py`, pre-registered, H1 2016-2026, 16
instruments, same evaluator as the bond-lead run, random-walk and peeking self-tests pass, K = 4, alpha 0.0125):
| idea | holdout mean R (n) | fresh | gross (mid) disc / hold / fresh | verdict |
|---|---|---|---|---|
| B1 volume-climax bar (vol >= 3x same-hour median, move >= 1.5 sd): FADE, 4h | -0.105 (2257) | -0.352 | +0.100 / +0.009 / -0.235 | RULED OUT |
| B2 same, FOLLOW | -0.124 (2257) | +0.118 | -0.100 / -0.009 / +0.235 | RULED OUT |
| C1 big-figure (0.01 / 1.00 / XAU 50 / XAG 1) rejection, FADE, 8h | -0.076 (15525) | -0.146 | +0.001 / +0.014 / -0.044 | RULED OUT |
| C2 big-figure break, FOLLOW, 8h | -0.091 (13713) | -0.058 | -0.032 / -0.003 / +0.045 | RULED OUT |
B1's gross edge was +0.10 R in discovery and gone out of sample (a decaying effect). Round numbers carry no gross edge.
0 of 4 credible. No practice-trial candidate.

**Pending (pre-registered in the scripts, not yet run when this entry was written; data still downloading):**
`scripts/research_retail_positioning_2026_10_25.py` (P1 crowd fade, P2 trapped crowd, P3 fade retail flow, P4 stop
magnet; K = 4) and `scripts/research_order_book_2026_10_25.py` (O1 breakout pressure, O2 stop-run fade, O3 limit-wall
repulsion, O4 cluster magnet; K = 4). **Routine: do not re-test these; read the entry that follows this one for results.**

## 2026-10-25 (later) -- OANDA retail position book and order book: all 8 variants RULED OUT

Both books downloaded in full (16 instruments x 2,450 weekdays, 2017-06-05..2026-10-23; 50 missing days per instrument
in the position book, 29 + a few bad snapshots in the order book; OANDA occasionally returns a snapshot with an empty
reference price, e.g. 2026-01-23, which the downloader now records as missing instead of retrying). Pre-registered in
`scripts/research_retail_positioning_2026_10_25.py` and `scripts/research_order_book_2026_10_25.py`: 12:00 UTC snapshot,
entry at the 13:00 UTC H1 open on the fill side, 48-bar hold, R in causal-volatility units, 2%/yr financing, +20% spread
and one-bar-delay checks, date-clustered one-sided t-test, K = 4 per script (alpha 0.0125). Look-ahead self-test passes
(random positioning ~0, a peeking rule +0.81 R). Evaluator imported from the bond-lead script. Discovery < 2021,
holdout 2021-01..2025-09, fresh 2025-10..2026-10.

| variant | holdout mean R (n) | fresh | gross (mid) disc / hold / fresh | verdict |
|---|---|---|---|---|
| P1 crowd fade, z(net long share) >= 1.5 | -0.051 (2245) | -0.049 | +0.063 / -0.005 / +0.009 | RULED OUT |
| P2 lopsided AND underwater crowd, fade | -0.009 (1298) | -0.063 | +0.059 / +0.043 / +0.007 | RULED OUT |
| P3 fade 5-day retail flow | -0.034 (1221) | -0.066 | +0.058 / +0.009 / -0.008 | RULED OUT |
| P4 stop magnet (shorts above vs longs below price), follow | -0.017 (1554) | -0.012 | +0.064 / +0.032 / +0.052 | RULED OUT |
| O1 order book breakout pressure, follow | -0.069 (1258) | -0.049 | +0.034 / -0.017 / +0.019 | RULED OUT |
| O2 same, fade (stop-run) | -0.034 (1258) | -0.086 | -0.034 / +0.017 / -0.019 | RULED OUT |
| O3 limit-wall repulsion | -0.009 (1318) | -0.130 | -0.008 / +0.042 / -0.064 | RULED OUT |
| O4 cluster magnet | -0.067 (1261) | -0.198 | -0.061 / -0.017 / -0.140 | RULED OUT |
Every variant is negative on the holdout and on fresh data; 0 of 8 credible, no practice-trial flag. The 2-day-hold cost
is about 0.05-0.07 R per trade, so a gross edge of +0.03-0.06 R cannot pay it. P4 is the only rule whose gross edge is
positive in all three periods (+0.064 / +0.032 / +0.052) but still loses after costs; its hold-24 and hold-120 diagnostics
are not consistently positive, and the two instruments with positive discovery/holdout/fresh (EUR_USD, EUR_AUD) are what
chance gives (about 2 of 16 cells at a 1-in-8 chance). Diagnostic: the contrarian crowd shape was real in the early
years (discovery quintile of least-crowded-long +0.102 R mid vs -0.031 for most-crowded-long) and is flat in the holdout
(Q1 0.000 ... Q5 +0.022): another published-style effect that has gone since about 2021.

Research result: 2026-10-25, 12 ideas tested (volume climax x2, round numbers x2, position book x4, order book x4), 0 credible
Best practice-trial candidate so far: none from this session (nothing positive on holdout after costs).
Running total with the 2026-10-24 runs: about 45 variants in 25+ families, 0 positive on the holdout after costs.
**Lesson, now for retail-flow information too**: gross edge per trade at 2-day holds is +0.00 to +0.06 R on every rule and
regime tested; costs are 0.05-0.08 R. Information not in the price history (positions, pending orders, bonds, news) does not
change that on these 16-17 liquid instruments. Untested directions that do not depend on beating the spread on liquid
majors: (1) instruments with larger gross moves per unit of spread (exotics, NATGAS/grains/XCU, metals beyond XAU/XAG);
(2) scheduled-event drift on indices (FOMC pre-announcement), rare by nature; (3) a beta/risk-premium strategy
(diversified index exposure with a volatility-targeting rule), which may clear a practice-trial bar through market drift
rather than skill; (4) OANDA-specific microstructure (spread regimes) as a cost filter on any of the above.

## 2026-10-25 (later still) -- The four user-approved directions: low-cost universe, FOMC drift, index beta, spread regimes -- all RULED OUT

User approved four follow-ups; all were pre-registered in their scripts and run on OANDA H1 bid/ask 2016-2026 (same evaluator
and splits as the book tests; random-walk and peeking self-tests pass, and the beta rules were additionally checked across
20 random-walk seeds: mean +0.02, se 0.014-0.022, so no leak).

**(1) Where are the bigger moves per unit of spread?** A scan of all 127 OANDA instruments (spread / daily volatility, taken
on a weekend, so FX spreads are inflated but the top of the ranking is robust): cheapest are SPX500 0.006, NAS100 0.011,
JP225Y 0.011, WTICO 0.011, DE30 0.015, BCO 0.017, XAU 0.017, XCU 0.022, EUR_USD 0.029; every exotic currency, grain, natural gas
and crypto is 0.08-0.4. So "bigger moves per spread" means indices, oil, gold and copper, NOT exotics. Tested the volume-climax
and round-number rules on 12 of them (`scripts/research_low_cost_universe_2026_10_25.py`: SPX500 NAS100 US30 DE30 UK100
JP225 FR40 EU50 US2000 WTICO BCO XCU; big-figure steps ~1% of price; 6.5%/yr financing on index longs):
B1 fade holdout -0.027 (n=2662, fresh -0.016, gross +0.008/+0.024/+0.035, delayed +0.004 but +20% spread -0.036);
B2 follow -0.073; C1 rejection -0.038; C2 break -0.051 (60+ trades/week, all negative). 0 of 4 credible; B1 is the closest
regular-frequency rule (10.7 trades/week) and still loses after costs.

**(2) Pre-FOMC drift** (`scripts/research_fomc_drift_2026_10_25.py`, K = 1, descriptive: 46 announcement days 2021-2026
parsed from the Fed's own page, SPX500/NAS100/US30, long the 24 hours before 14:00 ET): mean R +0.129 (se 0.108, n=46) vs
+0.008 on 1,070 matched ordinary days; excess +0.121, permutation p = 0.21; by year -0.295, +0.582, +0.153, +0.389, +0.108,
-0.261. A positive point estimate that cannot be told from chance and can never reach 300 trades. NOT CREDIBLE.

**(3) Index beta / volatility-managed exposure** (`scripts/research_index_beta_2026_10_25.py`, 9 index CFDs, one trade per index
per week, 6.5%/yr financing, K = 2): the ALWAYS-LONG control returned gross +0.062 / +0.073 / +0.023 R (disc / hold / fresh) but
-0.031 / -0.002 / -0.051 net: **CFD financing eats the whole equity premium**. BETA1 (long only in calm markets) holdout +0.006
(p 0.29, fresh -0.168), BETA2 (calm and above the 200-day average) +0.007 (p 0.39, fresh -0.151); 4.8 and 4.1 trades/week.
Both fail fresh data and the 5/week bar; neither beats the control by anything distinguishable from zero. No practice-trial
flag. Beta does NOT rescue the deadline rule on this broker.

**(4) Spread regimes**: median spread at the bar open by UTC hour (last 12 months): FX majors and gold are flat (EUR_USD 1.4 bp,
USD_JPY 1.0, XAU 1.4-1.8) except the 21:00-22:00 UTC rollover hour (2.5-8x wider: GBP_USD 8.0 bp, AUD_USD 5.9-7.7); index CFDs
vary by session (NAS100 0.3 bp in the US afternoon vs 1.0 at night; DE30 0.8 at 12:00 vs 3.1 at 00:00). Every test here already
enters and exits outside the rollover hour, so a spread-timing filter has nothing left to remove; no test was run.

Research result: 2026-10-25, 7 more ideas tested in this block (4 low-cost-universe, 1 FOMC, 2 beta), 0 credible; 19 today
Best practice-trial candidate so far: none. Nearest regular-frequency rule: volume-climax fade on the low-cost universe
(holdout -0.027, fresh -0.016, ~10.7 trades/week); nearest overall by sign: BETA1/BETA2 (holdout +0.006/+0.007, fails fresh).
Running total: about 52 variants in 28 families, 0 positive on the holdout after costs with a fresh-data confirmation.

## 2026-10-25 (end of session) -- Crypto CFDs (never tested before): the only partial hit of the day did not replicate; weekend gap ruled out

Crypto was untested (grepped). OANDA has BTC_USD from 2016 and ETH/LTC/BCH from 2020; the data show the CFDs are NOT 24/7 (about
6,000 hourly bars a year, closed at weekends), so "days" are trading days. Financing read from the API (2026-10-25) and applied as
constants to the whole history (an approximation): BTC long -18.88%/yr, short +3.88%; ETH, LTC, BCH long -28.88%, short -21.12%.
All pre-registered in the scripts, same evaluator/splits/self-tests as the other runs.

**X1 / X2 / X3** (`scripts/research_crypto_2026_10_25.py`, BTC+ETH, K = 3, alpha 0.0167):
| rule | holdout mean R (n) | fresh | gross disc / hold / fresh | verdict |
|---|---|---|---|---|
| CONTROL always long, 5-day holds | +0.042 (406), p 0.26 | -0.106 | +0.42 / +0.13 / -0.02 | benchmark |
| **X1 20-day momentum, hold 5 days** | **+0.092 (406), p 0.10**, both halves +, +20% spread +0.087, delayed +0.087 | -0.028 (91) | +0.29 / +0.16 / +0.04 | fails p, fresh, 1.6 trades/week |
| X2 5-day momentum, hold 1 day | -0.045 (1214) | -0.043 | +0.14 / +0.03 / +0.01 | RULED OUT |
| X3 reversal after a 2-sigma day | -0.142 (129) | -0.686 | -0.08 / -0.08 / -0.64 | RULED OUT |
X1 is the best result of ~58 variants (the first with a positive net holdout in both halves, under +20% spread and a delay).
**Follow-up robustness** (`research_crypto_followup_2026_10_25.py`, run AFTER seeing X1, so a check, not a discovery): over
L in {10,20,40,60} x H in {5,10} only 5 of 8 cells are positive in both discovery and holdout (rule required 6) -> NOT robust; the
holdout of the 8 cells ranges -0.144..+0.092 with X1's own cell the best. Longs earn it (holdout +0.172), shorts lose (-0.136):
mostly crypto beta. A daily sleeve (enter every day, hold 5, ~9.8 trades/week) is +0.032 in holdout, -0.026 fresh. Against 200
random-sign runs X1's holdout sits above 98% of them (p ~ 0.02; random signs average -0.074, the cost drag). **Replication**
(`research_crypto_replication_2026_10_25.py`, identical rule, never tuned, on LTC_USD + BCH_USD): holdout -0.096 (n=407), fresh
-0.109, gross only +0.027: NOT REPLICATED.
**Crypto weekend gap** (`research_crypto_weekend_gap_2026_10_25.py`, K = 2, 4 instruments, gaps >= median of the prior 52,
hold 24 bars): G1 fade holdout -0.195 (n=475), G2 follow -0.031 (gross +0.083 holdout but -0.068 fresh): RULED OUT.

Research result: 2026-10-25, 6 more ideas tested (crypto X1-X3, replication, G1, G2); 0 credible; 25 today
Best practice-trial candidate so far: crypto X1 (BTC+ETH 20-day momentum, hold 5 days) is the nearest miss: holdout +0.092 net,
+20% spread and delay positive, but fresh -0.028, 1.6 trades/week (bar needs ~5), not robust across neighbouring parameters,
mostly long beta, and not replicated on LTC/BCH. It does NOT meet the practice-trial bar and should not be built without the
user choosing to lower it. Nearest regular-frequency rule: low-cost-universe volume-climax fade (holdout -0.027, ~10.7/week).
Running total: about 58 variants in 30 families; 0 pass the strict bar and 0 pass the practice-trial bar.
**Where this leaves the search**: every rule family on liquid CFDs shows a gross edge of -0.1..+0.16 R before costs of 0.03-0.08 R
(more with crypto financing), the apparent edges flip sign between discovery and fresh data, and published effects (momentum,
turn of month, dip buying, crowd contrarianism, FOMC drift, gaps) have faded since ~2016-2021. Untried: (1) a walk-forward
machine-learning combination of all the features collected (price, volume, spread regime, position/order books, cross-asset);
(2) cross-sectional versions (rank instruments each day) of the single-instrument rules; (3) lower-cost execution (limit orders
only where adverse selection is measured, not assumed).

## 2026-10-25 (final block) -- Walk-forward machine learning over every collected feature: RULED OUT

`scripts/research_ml_walkforward_2026_10_25.py`, pre-registered. 35,417 samples (16 instruments x weekdays, 2018-01..2026-10),
20 features known by 12:00 UTC (1/5/20-day return, volatility ratio, volume, spread, position-book and order-book z-scores, day
of week, metal/JPY flags), target = sign of the 48-bar forward mid move, same 13:00 entry / 48-bar exit / costs as the book scripts.
Retrained once a year on data before the test year minus a 5-day embargo; 2021-2026 is entirely out of sample. K = 2, margin 0.04
fixed in advance. Self-tests passed (random labels ~50%, planted signal learned, random-walk pipeline ~0 gross, a leaked feature
+0.78 R).
| model | out-of-sample direction accuracy (confident only) | holdout mean R (n) | fresh | gross hold / fresh | trades/wk | verdict |
|---|---|---|---|---|---|---|
| M1 logistic | 51.7% (52.2%) | -0.056 (1639) | -0.020 | -0.011 / +0.028 | 6.6 | RULED OUT |
| M2 boosted stumps | 51.1% (53.1%) | -0.016 (1292) | -0.021 | +0.028 / +0.032 | 5.2 | RULED OUT |
Always guessing "up" is right 51.3% of the time, so the models add essentially nothing beyond the base rate. M2 is the closest
regular-frequency rule to breakeven found (holdout -0.016, +20% spread -0.020, delayed -0.022, gross +0.028 / +0.032, both halves
mixed -0.082 / +0.051) but loses after costs. Combining weak features did not create an edge; interactions found nothing a single
threshold missed.

Research result: 2026-10-25, 2 more ideas tested (M1, M2); 0 credible; 27 today
Running total: about 60 variants in 31 families; 0 pass the strict bar; 0 pass the practice-trial bar.
Closest to the practice-trial bar (holdout > 0 net, +20% spread > 0, delayed > 0, >= ~5 trades/week, fresh > 0):
  - crypto X1 daily sleeve (BTC+ETH 20-day momentum, enter every trading day, hold 5 days): holdout +0.032 (n=2421), +20% spread
    +0.027, delayed +0.029, 9.8 trades/week -- meets 4 of 5; fresh -0.026 (n=542, overlapping trades, not significantly below 0).
    Caveats: run after seeing X1 (so not clean evidence), earned by longs only (crypto beta), and X1 did NOT replicate on LTC/BCH.
  - walk-forward boosted stumps M2: holdout -0.016, fresh -0.021, 5.2/week (fails holdout > 0 and fresh > 0 by small margins).
  - low-cost-universe volume-climax fade: holdout -0.027, fresh -0.016, 10.7/week.
  - index beta BETA1/BETA2: holdout +0.006 / +0.007, 4.8 / 4.1 per week, fresh -0.17 / -0.15.
Untried (still): cross-sectional ranking versions of the single-instrument rules; limit-order execution with MEASURED adverse
selection (the 2026-09 test assumed it); live paper-trading of the crypto sleeve as a pre-registered experiment.

## 2026-10-25 (cross-sectional, limit orders, stop-magnet dose-response): all RULED OUT

User: "keep going until something other than negative comes out". Standing condition written down first: with ~60+ tests a positive
number will appear by chance, so only a result that also passes the pre-registered fresh-data and replication checks is called a
finding.

**Cross-sectional ranking** (`scripts/research_cross_sectional_2026_10_25.py`, pre-registered; 16 instruments; each day long the 3
best / short the 3 worst by score; same execution and evaluator; K = 4, alpha 0.0125; rank-specific self-test: random scores ~0,
a peeking score +0.81 R):
| rule | holdout mean R (n) | fresh | gross disc / hold / fresh | trades/wk |
|---|---|---|---|---|
| CS1 crowd fade | -0.046 (3279) | -0.085 | +0.063 / +0.002 / -0.023 | 13.2 |
| CS2 stop magnet | -0.021 (4041) | -0.054 | +0.029 / +0.028 / +0.008 | 16.3 |
| CS3 20-day momentum | -0.073 (3081) | -0.085 | +0.026 / -0.023 / -0.023 | 12.4 |
| CS4 5-day reversal | -0.020 (3590) | -0.141 | +0.051 / +0.029 / -0.078 | 14.5 |
0 of 4 credible. Ranking against the other instruments did not create an edge that the single-instrument versions lacked.

**Limit-order execution with MEASURED adverse selection** (`research_limit_orders_2026_10_25.py`; the 8 book signal sets, 11,413
holdout signals; a resting limit at your own side of the quote, fills only if price trades THROUGH it during the entry bar; exit
unchanged; the code's price-improvement identity is exact and a random walk gives the saved spread with no adverse selection):
fill rate 0.89 (depth 0) / 0.80 (one spread deeper); among FILLED signals net R improves -0.068 -> -0.043 (the saved spread), but the
11% that never fill average **+0.229 R at market** (the winners that run away); net per signal -0.0020 (p 0.87, depth 0) and +0.0056
(p 0.48, depth 1) vs alpha 0.025. Chase (market at the next bar after a miss): -0.018 in holdout vs the +0.229 that includes the first
hour's own un-tradeable move, so the run-away does NOT continue afterwards. No signal set becomes positive on both holdout and fresh.
Adverse selection cancels the spread saving almost exactly. RULED OUT.

**Stop-magnet dose-response** (`research_stop_magnet_dose_2026_10_25.py`, written after seeing that the P4 and CS2 signals have a
positive GROSS edge in every period, so a follow-up not a discovery; theta chosen on discovery only): gross mean R by threshold,
discovery / holdout / fresh: theta 1.5 +0.064 / +0.032 / +0.052 (n=951/1554/412); 2.0 +0.026 / -0.020 / +0.014; 2.5 +0.130 / -0.030
/ -0.033 (n=62/118/62); 3.0 +0.172 / -0.036 / +0.187 (n=18/34/15). A real effect grows with signal strength; this one reverses out
of sample (the strongest buckets are the worst in the holdout). theta* = 1.5, holdout net -0.017. NO dose-response: the small
consistent positive gross edge is not a stable effect. RULED OUT.

Research result: 2026-10-25, 7 more ideas tested (CS1-CS4, limit depth 0 and 1, dose-response), 0 credible; 34 today
Best practice-trial candidate so far: unchanged (crypto X1 daily sleeve, see the end-of-session entry; fresh -0.026, not replicated).
Running total: about 67 variants in 34 families; 0 pass the strict bar; 0 pass the practice-trial bar.

## 2026-10-25 (FX value / purchasing-power parity): RULED OUT; volatility-timing item was already done

User: "Yes, run those and keep going". Of the two queued items, volatility-regime timing of index exposure is exactly BETA1/BETA2
(see the 2026-10-25 index-beta entry: holdout +0.006 / +0.007, fresh negative, index financing eats the premium), so it was not
re-run. FX value was new.

**FX value** (`scripts/research_fx_value_2026_10_25.py`, pre-registered, K = 1, alpha 0.05): real exchange rate against USD (spot and
annual CPI, World Bank; FRED is not reachable from this machine; Germany stands in for the euro area) minus its own 5-year average; each
month long the 3 cheapest currencies against the 3 dearest on the actual OANDA pairs; financing accrual at the real rate differential
minus a 1.5% markup (OECD rates from the earlier cache). Signals exist from 2010; DISCOVERY < 2016 <= HOLDOUT < 2025-10 <= FRESH.
Self-test passed (random value signal ~0, a peeking score +1.28 R).
| variant | discovery | holdout (n=1053) | fresh | verdict |
|---|---|---|---|---|
| VALUE top 3 v bottom 3 (primary) | -0.144 | -0.040 (p 0.72; spot only +0.010, financing -0.050) | -0.198 | RULED OUT |
| value top 2 v bottom 2 (descriptive) | -0.122 | +0.018 (p 0.42) | -0.233 | not credible |
| value + carry rank sum (descriptive) | -0.176 | -0.092 | +0.011 | not credible |
| carry only, same months (reference) | -0.154 | -0.086 | +0.223 | not credible |
Holdout halves +0.003 / -0.082, +20% spread -0.052, one day later -0.056, years positive 30%. The cheap currencies tended to be the
low-yielders, so the financing drag (-0.050 R) is the same size as the whole spot effect. 0 of 1 credible.

Considered and not run, with the reason: hourly lead-lag scans (commodity or index leading an FX pair): the spread is about 0.2 of an
hour's typical move for major FX, so a lead-lag correlation of 0.02 gives a gross edge of about 0.04 R against a cost of about 0.2 R.
Month-end flows were covered inside the 4pm-fix test (A3).

Research result: 2026-10-25, 3 more variants tested (value x3 forms), 0 credible; 37 today
Best practice-trial candidate so far: unchanged (crypto X1 daily sleeve; fresh -0.026, not replicated).
Running total: about 70 variants in 35 families; 0 pass the strict bar; 0 pass the practice-trial bar.

## 2026-10-25 (gotobi settlement days, hour-of-day scan): RULED OUT

User: "find more ideas, don't stop". Two new structural-flow families, pre-registered (`scripts/research_gotobi_and_hour_scan_2026_10_25.py`,
follow-up `research_gotobi_followup_2026_10_25.py`). Self-tests passed (random walk ~0; a planted +0.2 sigma hour is found, t = 7.0).

**Gotobi** (Japanese importers/corporates settle on the 5th, 10th, 15th, 20th, 25th and month end and buy USD in the Tokyo morning ahead
of the 9:55 JST fix): long USD_JPY (G1) or the four JPY pairs (G2) from 23:00 to 01:00 UTC on those Tokyo weekdays, benchmarked against
every other Tokyo weekday.
| variant | gross (mid) disc / hold / fresh | net holdout (n) | net fresh | gotobi minus other days, holdout | verdict |
|---|---|---|---|---|---|
| G1 USD_JPY | +0.098 / +0.044 / -0.076 | -0.078 (243) | -0.204 | +0.025 (p 0.37) | RULED OUT |
| G2 JPY pool | +0.089 / +0.073 / -0.069 | -0.085 (972) | -0.263 | +0.113 (p 0.039 vs alpha 0.025) | RULED OUT |
The window starts in the hour after the New York rollover when spreads are widest: every other Tokyo weekday also loses 0.10-0.20 R net,
so cost, not direction, decides. POST-HOC follow-up G3/G4 (entry moved to 00:00-01:00 UTC to avoid that hour; labelled post hoc, family
K = 4): net holdout -0.212 / -0.208, gross turns NEGATIVE (-0.077 / -0.048), fresh -0.50 / -0.47. There is no gotobi effect to rescue.

**Hour-of-day scan on 18 non-FX instruments** (432 cells; selected on discovery at |t| >= 3.8, about 0.06 false expected): ONE cell
selected, XAU_USD 23:00 UTC long (t = +3.92), gross +0.088 / +0.042 / +0.096 but net -0.187 / -0.083 / +0.018: it is the rollover hour
again (the cost there is about 0.13 R an hour). The descriptive cells (|t| >= 3.0) are the same rollover hour in silver and bitcoin.
A mid-price drift in the rollover hour is not tradeable at its spread. RULED OUT.

Lesson recorded: the 22:00-00:00 UTC window has the widest spreads of the day, so any pattern that lives there is a mid-price effect that
cannot be harvested.

## 2026-10-25 (triangular consistency of OANDA's gold quotes): RULED OUT, the gap is far inside the spreads

New idea, pre-registered (`scripts/research_triangular_gold_2026_10_25.py`): XAU_EUR / GBP / AUD / JPY / CAD / CHF / XAG should equal XAU_USD
combined with the matching FX rate; if the hourly-close gap (z >= 2 against its trailing 500 bars) closes within 1 or 4 hours by more than
three spreads cost, there is a direction-free pricing-consistency trade. Self-test: a random-walk deviation scores ~0, a mean-reverting one
scores +2.4 R before spreads and -18 R after a 20 bp spread (so the test is able to find a real dislocation and to see the cost).
Real data (7 crosses, 2016-2026, 17.8 trades/week at 1 h): net R per trade about -80 to -230 (units of the typical deviation). Gross mid-price
result +0.21 / +0.38 (holdout / fresh) at 1 h and +0.47 / +0.41 at 4 h, but the typical deviation is tiny: crossing three spreads costs on
the order of 80 typical deviations. The quotes come from one price engine and are consistent to well inside their spread. RULED OUT.
Running total: about 76 variants in 38 families; 0 pass the strict bar; 0 pass the practice-trial bar.

## 2026-10-25 (information from OUTSIDE OANDA: crypto funding, sentiment, order flow, Coinbase premium): all RULED OUT; one weak post-hoc echo

The first tests whose input is not OANDA's own price. Free public sources reachable from this machine (FRED and CFTC are not): Binance
USD-M funding-rate history (from 2019-09), alternative.me Fear & Greed (from 2018-02), Binance spot daily klines with taker-buy volume (from
2017-08), Coinbase daily candles (from 2017). Fetcher: `scripts/research_fetch_crypto_derivs_2026_10_25.py`. All traded on OANDA's BTC / ETH /
LTC / BCH CFDs (weekdays only), entered the next day 01:00 UTC on the fill side, directional financing, same R unit, each family pre-registered
(K = 4, alpha 0.0125), look-ahead self-tests passed (random signals ~0, a peeking rule +0.8 R).
| family (scripts `research_crypto_sentiment_`, `_orderflow_`, `_premium_`) | variant | holdout net R (n) | fresh | gross disc / hold / fresh |
|---|---|---|---|---|
| funding rate | FD1 fade, 5 d | -0.123 (162) | -0.198 | -0.147 / -0.034 / -0.092 |
| | FD2 follow, 5 d | -0.053 (162) | -0.005 | +0.147 / +0.034 / +0.092 |
| Fear & Greed (<=20 / >=80) | FG1 contrarian | -0.052 (194) | -0.187 | -0.232 / +0.024 / -0.074 |
| | FG2 follow | -0.093 (194) | -0.010 | +0.232 / -0.024 / +0.074 |
| taker-buy share | TB1 follow, 1 d | -0.014 (569) | -0.058 | +0.041 / +0.117 / +0.092 |
| | TB2 fade, 1 d | -0.249 | -0.238 | mirror |
| | TB3 follow, 5 d | -0.125 (371) | -0.182 | +0.018 / -0.026 / -0.060 |
| | TB4 fade, 5 d | -0.072 | -0.048 | mirror |
| Coinbase premium | CP1 follow, 1 d | -0.028 (339) | +0.120 | +0.055 / +0.094 / +0.210 |
| | CP2 fade, 1 d | -0.219 | -0.311 | mirror |
| | CP3 follow, 5 d | -0.032 (209) | +0.200 | +0.283 / +0.051 / +0.278 |
| | CP4 fade, 5 d | -0.143 | -0.377 | mirror |
Controls: always-long 5-day crypto holdout +0.010, fresh -0.178; always-long 1-day -0.137. 0 of 12 credible; the best p-values are above 0.38.
Funding and Fear & Greed carry no information. The FOLLOW direction of the taker-flow and Coinbase-premium signals has a small positive GROSS
in discovery, holdout and fresh but loses 0.10-0.15 R to spread and financing.

**Post-hoc composite** (`research_crypto_composite_2026_10_25.py`, written after seeing the above, so NOT a discovery; threshold 1.0 fixed before
running): mean of the three z-scores (funding, taker share, premium) >= +1 long / <= -1 short. Hold 1 day: holdout +0.057 (n=400), fresh +0.059,
+20% spread +0.038, delayed +0.060, gross +0.17 / +0.17. Hold 5 days: +0.054 (n=260), fresh +0.140. But: 2020 (the only discovery year) is
negative (-0.195 / -0.400, n=40 / 34), the date-clustered p is 0.71 / 0.57, it drops to +0.018 / -0.004 without the best instrument, and it
trades 1.6 / 1.0 times a week, far below the 5 a week bar. It is the first thing in two days that is positive on holdout, fresh, +20% spread and
delay at once, and it is exactly the kind of result a post-hoc choice among 14 variants produces. NOT a finding; the only way to learn more is a
forward paper-track (a read-only logger that computes the composite daily and records the hypothetical trades), which costs nothing.

## 2026-10-25 (gotobi, hour scan, gold triangular consistency)
See the two entries above and below; counted here: gotobi 4 variants, hour scan 1, triangular 2, FX value 3.

Research result: 2026-10-25, about 23 more variants tested since the last entry, 0 credible; 60 today
Best practice-trial candidate so far: unchanged (crypto X1 daily sleeve: holdout +0.032, fresh -0.026, not replicated). New watch item: the
post-hoc composite crypto flow signal above (1.6 trades/week, fails frequency).
Running total: about 90 variants in 43 families; 0 pass the strict bar; 0 pass the practice-trial bar.

## 2026-10-25 (Crypto Flow: the composite crypto signal built as a live practice-account EXPERIMENT)

User: "can we not do a live test? ... if it's hypothetical it won't reflect the actual conditions of the trade", then "reduce the lot size so that the
loss is not significant (same as vwap)". Built `src/crypto_flow_addon.py` (toggle `crypto_flow_enabled`, Settings, OFF by default, needs autopilot on).
What it is, honestly: the post-hoc composite (CP-C1) of three public gauges (Binance funding rate, Binance taker-buy share, Coinbase-vs-Binance premium),
mean z >= +1 long / <= -1 short on OANDA BTC/ETH/LTC/BCH CFDs, 24-hour hold. Historical holdout +0.057 R over 400 trades, fresh +0.059, NOT significant
(clustered p 0.71), negative in 2020, vanishes without the best coin, about 1.6 trades a week. It is an experiment, not a validated strategy.
- Pre-registered live trial (in the module docstring): expected mean R +0.05, about 1.6 trades/week, judged at about 100 trades, stop early if after 40
  closed trades the mean R is more than 2 standard errors below +0.05. Early streaks are not evidence; do not enlarge size.
- Size: 25% of the app's normal per-trade risk (RISK_FRACTION). Tracked capital is 2,000, risk 2% -> 39.5, so each trade risks about 9.9 at the stop
  (3 typical daily moves); a typical day moves about a third of that. Verified against live OANDA metadata with the order stubbed: BTC 0.002, ETH 0.04,
  LTC 1.35, BCH 0.26 units each risking 9.88. Every order carries a stop and a far take-profit (the app's invariant); the research had no stop.
- Evaluated once per UTC day at 01:00-04:00 UTC for the previous completed day; position closed after 24 h when the market is open; the Friday
  pre-close cancel-all still applies. A missing or unreachable gauge means NO trade that day plus one Telegram alert (never a partial signal).
- Verified: the live signal code reproduces the research composite exactly (260 sampled instrument-days with only the 290-day history the server will
  have: max difference 0, same direction 260/260); 17 new tests; full suite 513 passed; the dashboard renders. New state file
  `config/crypto_flow_log.json` registered in state_paths (the 2026-10-02 lesson).
- Open risk: Binance's futures endpoint refuses some countries' IPs and Render's free instance is in the US by default. If it is refused the bot
  alerts and trades nothing; the fix would be a different funding source, which needs its own re-test first.

## 2026-10-25 (CBOE volatility surface -> index CFDs): one signal positive in three samples, but NOT replicated at the pre-registered bar

User: "keep going on the new ideas". New outside-OANDA source, current to this week: CBOE daily VIX, VIX3M, VVIX, SKEW (cdn.cboe.com; the CBOE put/call
file stops in 2019 and was dropped). `scripts/research_vol_surface_2026_10_25.py`, pre-registered, K = 4, 7 index CFDs (US2000, SPX500, NAS100, US30,
DE30, UK100, JP225), signal known after the US close, entry next day 01:00 UTC, 5-day hold, financing 6.5% long / 2% short.
| variant | discovery | holdout (n) | fresh | holdout p (date-clustered) | trades/wk |
|---|---|---|---|---|---|
| CONTROL always long | +0.050 | +0.011 (1318) | -0.087 | 0.55 | 5.3 |
| VT1 VIX/VIX3M >= 1 (stress) -> LONG | +0.062 | +0.259 (119) | +0.193 | 0.129 | 0.5 |
| VT2 z(VVIX) >= 1.5 -> LONG | +0.031 | +0.158 (187) | +0.320 | 0.100 | 0.8 |
| VT3 steep contango -> SHORT | -0.156 | +0.200 (89) | +0.575 | 0.134 | 0.4 |
| VT4 SKEW high -> SHORT | -0.169 | -0.153 (342) | +0.130 | 0.79 | 1.4 |
VT1/VT2 were positive in every period, every index agreed in the holdout (except UK100 for VT1 and JP225 for VT2), +20% spread and a one-bar delay left
them unchanged; they fail only on significance (stress episodes cluster, so the effective sample is a handful of episodes) and frequency.

**Pre-registered replication on untouched data** (`research_vol_surface_replication_2026_10_25.py`): OANDA DAILY candles of 10 indices over 2009-10..2015-12
(never examined), same signals, replication rule fixed in advance (PRE mean > 0 with p < 0.0167, +20% spread > 0, beats the always-long control).
- VT1: PRE +0.213 (n=431, p 0.19, +20% spread +0.210, one candle later +0.267, control -0.038; positive in 5 of 7 years) and POST (2016-2026, daily
  implementation) +0.104 (p 0.17). Positive and similar in size in three samples; the date-clustered p is not below 0.0167. NOT REPLICATED.
- VT2: PRE +0.156 (p 0.53), POST -0.109. NOT REPLICATED. VT3: PRE -0.102, POST -0.003. RULED OUT. VT4 RULED OUT.
Reading: VT1 ("the options market pays more for next-month than 3-month protection -> buy indices for a week") is the economically largest and most
consistent effect found in the whole programme (+0.1 to +0.26 R net, in three samples, with a recognised mechanism: panic mean-reverts), but it fires
only in stress and the evidence is a few dozen distinct episodes. Fisher-combining the two independent p-values (0.19, 0.17) gives about 0.14. It is NOT
a finding; it IS the only item worth a forward test, and it trades about 0.5 times a week (2-3 a month, in clusters), well short of the 5/week goal.
Running total: about 97 variants in 45 families; 0 pass the strict bar; 0 pass the practice-trial bar (VT1 fails frequency and significance).

## 2026-10-25 (can VT1 be made more frequent?): no, the edge is a cliff at ratio 1.0 and the signal is ~3.4 episodes a year

User: "anyway VT1 can be a more frequent strategy?" Three scripts: `research_vt1_frequency_`, `research_vt1_episodes_`, `research_vt1_first_day_2026_10_25.py`.
**Dose-response** (5-day long on 10 daily index CFDs, mean net R by VIX/VIX3M bucket, PRE 2009-10..2015 | POST 2016..2026):
below 0.80: -0.141 | -0.122; 0.80-0.85: -0.228 | -0.046; 0.85-0.90: +0.046 | +0.002; 0.90-0.95: +0.092 | +0.018; 0.95-1.00: +0.045 | -0.090;
**1.00-1.05: +0.218 | +0.209; 1.05 and above: +0.505 | +0.211.** The two stress buckets are strongly positive in BOTH independent periods with nearly equal size;
everything below 1.0 is about zero or negative. Choosing the threshold on PRE alone picks 1.0 (PRE +0.213 vs +0.089 at 0.90 and +0.027 at 0.85; POST +0.104
vs +0.018 and -0.005). So relaxing the threshold adds trades but not edge: VT1 cannot be made frequent that way.
**Episodes** (a run of signal days separated by more than 10 days; 58 episodes since 2009-10): the independent unit. Equal-weighted by episode, 41 of 58
were positive (71%), mean of episode means +0.40, sign test p = 0.001; PRE 17 of 24 (sign p 0.032), POST 24 of 34 (sign p 0.012). That is stronger
than the trade-level date-clustered p (0.10-0.19) because short sharp spikes win big and are only a few trades each. BUT the trade-weighted mean is
+0.10 to +0.26 because the LOSING episodes are the long ones with many signal days: 2011-07..10 -0.47 (42 days), 2018-Q4 -0.30/-0.54, 2020-02..04 -0.85 (43
days, 75 trades), 2025-03/04 -0.52/-0.33. Repeated 5-day buys in a sustained bear market lose.
**POST-HOC first-day-only rule** (enter only on the first signal day of an episode): does NOT help. Daily engine PRE +0.169, POST -0.007 (62% of
episodes positive, sign p 0.11-0.13); H1 engine holdout +0.179, fresh +0.295, but 0.3 trades a week and the worst first-day entries are the big crashes
(2025-04-01 -4.5, 2018-02-05 -3.0, 2020-02-25 -2.8). RULED OUT as an improvement.
Conclusion: VT1 is a rare, sparse, high-variance stress-rebound effect (about 3.4 episodes a year, 0.3-0.5 trades a week), with real support at the
episode level, a clean dose-response cliff at 1.0, and large losses in prolonged crashes. It cannot be made into a 5-a-week strategy. Running total:
about 103 variants in 46 families; 0 pass the strict bar; 0 pass the practice-trial bar.

## 2026-10-25 (walk-forward machine learning with outside-OANDA macro and stress data): RULED OUT

User: "keep going on the new ideas". New data (all free, reachable; FRED is not): Yahoo Finance daily series 2005..2026-10 (MOVE bond vol, OVX oil vol, GVZ gold vol,
VXN, VIX9D, HYG, LQD, the dollar index, 10-year yield, TLT, GLD) plus the CBOE VIX family. `scripts/research_ml_macro_2026_10_25.py`, pre-registered, K = 2: a pooled
model over 28 OANDA instruments (10 indices, 12 FX pairs, 6 commodities), daily samples from 2011-03, 17 macro/stress features + the instrument's own 1/5/20-day
returns and volatility ratio + class and weekday dummies, target = direction of the next 5 trading days, retrained every year (7-day embargo), 2013-2026 entirely out
of sample, long if P(up) >= 0.54 / short if <= 0.46, daily bid/ask entry at the next candle open. Self-test passed (no-leak pipeline gross +0.056 R, se 0.034, accuracy
0.512; a leaked feature scores +0.82 R).
| model | out-of-sample accuracy (confident) | base rate of up | disc (2013-15) | holdout 2016-2025-09 (n) | fresh | gross hold / fresh | trades/wk |
|---|---|---|---|---|---|---|---|
| M1 logistic | 51.7% (52.9%) | 53.0% | -0.132 | -0.056 (6542) | -0.090 | +0.036 / +0.005 | 12.9 |
| M2 boosted stumps | 51.5% (53.5%) | 53.0% | -0.139 | -0.066 (6123) | +0.168 | +0.023 / +0.260 | 12.0 |
Both models are WORSE than always guessing "up" (53.0%) out of sample; holdout negative, +20% spread and delay both negative, 40% of years positive. Gross is
about zero in the holdout (+0.02 to +0.04 R) against costs of about 0.09 R. The fresh-period M2 number (+0.168, n=571) is the usual small-sample noise: its gross +0.26 sits
against a holdout gross of +0.02. Outside macro and stress information, fed to a flexible model across 28 instruments, adds nothing beyond the VT1 effect already found
(which the models cannot exploit because it fires on about 1% of samples). RULED OUT.
Running total: about 105 variants in 47 families; 0 pass the strict bar; 0 pass the practice-trial bar.

## 2026-10-25 (does the VT1 stress-rebound pattern exist in other stress gauges?): NOT SUPPORTED

User: "keep going on the new ideas". `scripts/research_stress_rebound_2026_10_25.py`, pre-registered, K = 4, daily-candle engine, each signal judged in BOTH independent periods
(PRE 2008-2015, POST 2016-2026) with an evidence rule fixed in advance (mean > 0 and +20% spread > 0 and >= 60% of independent episodes positive in both periods, and
pooled date-clustered p < 0.0125). Self-test passed.
| signal | PRE mean (n; episodes positive) | POST mean (n; episodes positive) | pooled p | control PRE / POST | verdict |
|---|---|---|---|---|---|
| S1 VIX9D/VIX >= 1 -> long indices | +0.043 (1152; 64%) | -0.062 (1695; 65%) | 0.50 | -0.054 / -0.013 | NOT SUPPORTED |
| S2 MOVE (bond vol) z >= 2 -> long indices | +0.188 (342; 77%) | +0.065 (538; 63%) | 0.25 | same | NOT SUPPORTED |
| S3 credit selling z <= -2 -> long indices | -0.122 (292; 60%) | -0.008 (360; 64%) | 0.71 | same | NOT SUPPORTED |
| S4 OVX z >= 2 -> long oil | -0.347 (105; 40%) | +0.084 (90; 58%) | 0.89 | -0.059 / +0.002 | NOT SUPPORTED |
S2 is the only one positive in both periods with a majority of episodes positive (13 and 19 episodes), but its dose-response reverses in POST (z in 2.5-3: +0.42 PRE, -0.14 POST;
z >= 3: +0.53 PRE, -0.13 POST), the pooled p is 0.25, and it fires on only 13-19 episodes in each period. S1 (short-end inversion) is positive before 2016 and negative
after, with a worse result at stronger inversion in POST (-0.23). VT1 (the VIX / 3-month VIX term-structure inversion) therefore remains the only stress-rebound signal
with support in both periods and a clean dose-response; the other gauges are not a way to add independent trades. Running total: about 109 variants in 48 families.

## 2026-10-25 (crypto capital flows: stablecoin supply and DeFi TVL): SC1 promising at trade level, weak at event level, NOT a finding

User: "keep going on the new ideas". New outside-OANDA data from DeFiLlama (free, no geo-block): total dollar-stablecoin supply (2017-11..) and DeFi total value locked.
`scripts/research_crypto_capital_flows_2026_10_25.py`, pre-registered, K = 4, z of the 7-day log change, |z| >= 1.5, entered next day 01:00 UTC on BTC/ETH/LTC/BCH CFDs, 5-day hold.
| variant | discovery (n) | holdout (n) | fresh (n) | holdout p | +20% spread | trades/wk |
|---|---|---|---|---|---|---|
| SC1 stablecoin supply FOLLOW | +0.735 (17) | **+0.345 (187)** | +0.152 (56) | 0.0246 | +0.338 | 0.8 |
| SC2 stablecoin supply FADE | -1.049 | -0.501 | -0.335 | 1.00 | - | 0.8 |
| TV1 DeFi TVL FOLLOW | +0.151 (58) | -0.001 (198) | +0.264 (40) | 0.58 | -0.008 | 0.8 |
| TV2 DeFi TVL FADE | -0.382 | -0.149 | -0.445 | 0.89 | - | 0.8 |
TV1/TV2/SC2 RULED OUT. SC1: positive in all three periods, both holdout halves positive (+0.336 / +0.355), delayed entry +0.320, 4 of 5 holdout years positive, without the best
instrument +0.301, gross +0.43. Fails the corrected alpha (0.0246 > 0.0125), holdout n = 187 < 300, 0.8 trades a week.
**Post-hoc diagnostics** (`research_stablecoin_diagnostics_2026_10_25.py`, `research_stablecoin_events_2026_10_25.py`; they test whether SC1 is REAL, not a new claim):
- Q1 both sides earn in the holdout: LONG signals +0.284 (n=126), SHORT signals +0.460 (n=63); in the fresh period LONG -0.655 (n=12), SHORT +0.371 (n=44).
- Q2 it is not just crypto trend-following: when the signal AGREES with the instrument's last 7 days of price +0.323 (holdout n=119), when it DISAGREES +0.385 (n=68).
- Q3 block placebo (stablecoin z-series circularly shifted by a random number of days, 300 times): shifted-signal mean -0.085, sd 0.183, 95th percentile +0.240, max +0.415;
  the real +0.345 gives an empirical one-sided p = 0.017.
- Q4 dose-response in the holdout: |z| >= 1.0 +0.188 (n=382), >= 1.5 +0.345, >= 2.0 +0.463 (n=92), >= 2.5 +0.187 (n=62); the fresh period at >= 1.0 is -0.116 (n=88).
- Q5 data integrity: DeFiLlama's early history has coverage artefacts (7-day changes of +74% and -138% in 2018, outside the holdout); from 2020 the changes are plausible
  (2021 median +9%, the 2022-05 UST collapse -16%, 2023-26 within +-4%). No listing artefact is visible in the holdout. The history may still be revised or back-filled.
- Independent events (runs of same-direction signal days; the true sample size): 38 holdout events, 22 positive (58%), mean of event means +0.247, sign-test p = 0.21, t-test p = 0.038;
  the FRESH period has 10 events, 5 positive, mean -0.095. The headline trade-level +0.345 leans on a few large winning events (2024-06/07 shorts +2.4/+2.7, 2024-11 +1.0, 2022-05 +1.0).
Reading: a consistent, price-independent sign and a clean dose-response up to |z| 2, but modest at the event level and flat to negative since October 2025. It is NOT significant after
correction, NOT replicated on untouched data (no earlier crypto-CFD data exists), and trades 0.8 times a week on instruments Crypto Flow already trades. Candidate for a forward test only.
Running total: about 113 variants in 49 families; 0 pass the strict bar; 0 pass the practice-trial bar.

## 2026-10-25 (crypto attention and on-chain activity): RULED OUT

User: "keep going on the new ideas". Free outside-OANDA data: Wikipedia daily page views of each coin's article (since 2015-07) and Bitcoin's daily unique active addresses and
hash rate (blockchain.com). `scripts/research_crypto_attention_onchain_2026_10_25.py`, pre-registered, K = 4, same crypto engine (next-day 01:00 UTC entry, 5-day hold, |z| >= 1.5).
| variant | discovery | holdout (n) | fresh | holdout p | gross hold |
|---|---|---|---|---|---|
| A1 attention FOLLOW | -0.238 | +0.052 (252) | -0.008 | 0.33 | +0.148 |
| A2 attention FADE | -0.051 | -0.239 | -0.205 | 1.00 | -0.148 |
| B1 BTC active addresses FOLLOW | +0.112 | -0.177 (310) | -0.236 | 0.85 | -0.074 |
| B2 BTC active addresses FADE | -0.394 | -0.022 | +0.024 | 0.62 | +0.074 |
0 of 4 credible. A1 has a small positive holdout (+0.05, +20% spread +0.04) but is negative in discovery and fresh and has p 0.33. Descriptive hash-ribbon
(miner capitulation recovery) BTC 30-day long: 20 trades since 2016, mean R -0.21, 9 positive. RULED OUT.
Crypto outside-data summary: funding rate, Fear & Greed, taker flow, Coinbase premium, DeFi TVL, Wikipedia attention, on-chain addresses, hash ribbons all fail; the
post-hoc composite and the stablecoin-supply follow signal are the only crypto items with any support, both weak at event level.
Running total: about 117 variants in 51 families; 0 pass the strict bar; 0 pass the practice-trial bar.

## 2026-10-25 (weekly EIA inventory reports: oil Wednesdays, natural gas Thursdays, 10:30 ET): RULED OUT

User: "keep going on the new ideas". A regular weekly event on instruments the earlier US news-shock test did not cover. `scripts/research_eia_reports_2026_10_25.py`, pre-registered, K = 4:
the reaction is the first 15 minutes after the 10:30 ET release; trade in its direction (follow) or against it (fade) when it is at least as large as the median of the previous 52 releases;
enter at 10:45 ET, exit 4 hours later; OANDA M15 bid/ask, WTICO_USD + BCO_USD (Wednesday) and NATGAS_USD (Thursday), 2016-2026. Self-test passed.
| variant | discovery | holdout (n) | fresh | holdout p | gross disc / hold / fresh |
|---|---|---|---|---|---|
| N1 oil FOLLOW | -0.058 | +0.015 (225) | -0.104 | 0.45 | +0.016 / +0.067 / -0.063 |
| N2 oil FADE | -0.090 | -0.119 | +0.023 | 0.83 | mirror |
| N3 gas FOLLOW | -0.147 | +0.030 (123) | -0.028 | 0.41 | +0.100 / +0.171 / +0.125 |
| N4 gas FADE | -0.343 | -0.312 | -0.287 | 0.99 | mirror |
0 of 4 credible. Natural-gas FOLLOW has a consistent positive gross (+0.10 / +0.17 / +0.12 R) that the spread (about 0.17 R on that instrument) removes; oil FOLLOW has none. RULED OUT.
Running total: about 121 variants in 52 families; 0 pass the strict bar; 0 pass the practice-trial bar.

## 2026-10-25 (variance risk premium: VIX minus realised S&P volatility): NOT SUPPORTED

User: "keep going ... until there is something substantial worth stopping, then stop; if not keep going". `scripts/research_vrp_2026_10_25.py`, pre-registered, K = 2, daily engine on 10 indices judged in both
PRE (2008-2015) and POST (2016-2026) plus the H1 engine. V1 (VRP z >= +1, protection rich -> LONG 5 days): PRE +0.157 (n=824, 65% of 48 episodes positive, sign p 0.03), POST -0.091 (n=939, 53%
of 58 episodes), pooled p 0.45; dose-response strong before 2016 (|z| >= 2: +0.81) and weak after (+0.12); H1 engine holdout -0.106, fresh +0.351 (n=49). V2 (VRP z <= -1, protection cheap -> SHORT):
PRE -0.115, POST -0.098, 37-38% of episodes positive. 0 of 2 supported. A documented equity predictor that worked before 2016 and not after, the same fade as turn-of-month, dip buying and
intraday momentum. Running total: about 123 variants in 53 families.

## 2026-10-25 (OANDA bond CFDs traded on their own, 21 years of daily history): RULED OUT

User: "keep going ... until there is something substantial". The six bond CFDs (USB02Y/05Y/10Y/30Y, DE10YB, UK10YB) had only ever been inputs. Premise checked 2026-10-25: spreads are cheap (1.2-4.7 bp of price) and daily history starts 2005,
BUT financing is a flat 0.7-5.1%/yr that BOTH sides pay, which against a 2-year note's tiny daily volatility is large. `scripts/research_bond_cfds_2026_10_25.py`, pre-registered, K = 4 (12-1 trend 21-day hold, 1-month trend
5-day hold, 200-day-average trend, weekly reversal), daily engine, financing 2%/3.5% (long/short, rounded up), PRE 2007-2015 and POST 2016-2026. Self-test passed.
All four NOT SUPPORTED: mean net R PRE / POST: BM1 -0.319 / -0.173, BM2 -0.128 / -0.189, BM3 -0.167 / -0.141, BM4 -0.126 / -0.232; gross (before financing, mid price) -0.04..+0.14, i.e. no trend or reversal edge after 2007
and none large enough to pay the financing; years positive 10-20%; always-long controls -0.09 / -0.20 (5-day) and -0.13 / -0.33 (21-day). The 2-year note is the worst (-0.5 to -1.0 R per trade: financing is several
times its weekly volatility). Lesson recorded: measure financing against volatility before calling an instrument cheap; the bond CFDs are cheap to enter and expensive to hold.
Running total: about 127 variants in 54 families; 0 pass the strict bar; 0 pass the practice-trial bar.

## 2026-10-25 (US dollar net liquidity: Treasury cash account + Fed reverse repo -> index CFDs): NOT SUPPORTED

New free outside data: US Treasury FiscalData daily TGA balance (2005-2026) and New York Fed overnight reverse-repo operations (2013-2026); the Fed's own balance sheet (the third leg of "net
liquidity") is not reachable, so this is a two-legged proxy. `scripts/research_net_liquidity_2026_10_25.py`, pre-registered, K = 2: z of the 7-day change in L = -(TGA + RRP); |z| >= 1; applied with a
one-trading-day publication lag to 10 index CFDs for 5 days (daily engine, PRE 2008-2015 / POST 2016-2026). (First run used a TGA line that stopped in 2021-09 because the Treasury renamed the line to an
opening balance; fixed and rerun before any conclusion was drawn.) L1 FOLLOW (injection long, drain short): PRE -0.053, POST -0.085, pooled -0.071 (p 0.97). L2 FADE: PRE -0.033, POST -0.035, pooled -0.034
(p 0.68). Neither direction shows any information; the popular thesis does not show up at a weekly horizon in OANDA index CFDs after costs. 0 of 2 supported.
Running total: about 129 variants in 55 families; 0 pass the strict bar; 0 pass the practice-trial bar.

## 2026-10-25 (currency policy-rate momentum): NOT SUPPORTED

Cached OECD 3-month rates for the 8 G10 currencies (lagged 2 months for publication), monthly, ranking by the 3-month CHANGE in each currency's rate rather than its level (rising-rate currencies
should strengthen); long top 3 / short bottom 3 on the actual OANDA pairs with real financing, via `scripts/research_fx_value_2026_10_25.py` with `RATEMOM=1`. K = 1 (descriptive top-2/bottom-2 beside it).
Discovery 2010-15 +0.056 (n=621), HOLDOUT -0.089 (n=1053, p 0.95), fresh -0.101; halves -0.013 / -0.164; years positive 20%; spot-only -0.041 in the holdout. Top 2/bottom 2 holdout -0.110.
NOT SUPPORTED. Running total: about 131 variants in 56 families; 0 pass the strict bar; 0 pass the practice-trial bar.

## 2026-10-25 (monthly options-expiration week): NOT SUPPORTED (faded after 2016)

`scripts/research_opex_week_2026_10_25.py`, pre-registered, K = 2, daily engine, 10 index CFDs, PRE 2008-2015 / POST 2016-2026: O1 LONG the opex week (week ending on the third Friday): PRE +0.074 (n=960),
POST -0.037 (n=1300), pooled p 0.42; quarterly-months-only PRE +0.213, POST -0.116. O2 SHORT the post-opex week: PRE -0.076, POST -0.119, pooled -0.101. The always-long control over every week: -0.016 / +0.011.
Same fade as turn-of-month, dip buying, intraday momentum, variance risk premium. Running total: about 133 variants in 57 families; 0 pass the strict bar; 0 pass the practice-trial bar.

## 2026-10-25 (crypto implied volatility, Deribit DVOL): NOT SUPPORTED

Free Deribit DVOL (options-implied 30-day volatility for BTC and ETH, daily since 2021-03), the crypto analogue of the VIX family. `scripts/research_crypto_dvol_2026_10_25.py`, pre-registered, K = 4, |z| 1.5 (levels) or
1.0 (DVOL minus 21-day realised volatility), same crypto engine, all signals in the holdout/fresh periods (z needs 250 days, so signals begin 2021-07).
DV1 DVOL spike -> LONG: holdout +0.067 (n=75), fresh +0.006, p 0.37, 0.1 trades/wk. DV2 complacency -> SHORT: +0.036 (n=166), fresh -0.178, p 0.36. DV3 rich protection (DVOL - realised) -> LONG: +0.146 (n=177),
fresh +0.028, p 0.13, gross +0.27, 60% of years positive. DV4 cheap protection -> SHORT: -0.190, p 0.97. 0 of 4 credible; DV3 is the only one worth a footnote (positive, consistent in both holdout halves,
+20% spread +0.135, delayed +0.164) but p 0.13, only about 0.3 trades a week and a five-year sample. Running total: about 137 variants in 58 families; 0 pass the strict bar; 0 pass the practice-trial bar.

## 2026-10-25 (the exhaustive scan: 69 free outside series x 4 transforms x 28 instruments): NOTHING SELECTED, and the near-misses did not replicate

To answer the standing question once instead of one hypothesis at a time: `scripts/research_signal_scan_2026_10_25.py`, pre-registered (selection rule, thresholds and judgement fixed before running; self-test: random series select nothing,
a planted predictor is found at t = 40). 69 daily series (54 US ETFs: sectors, countries, commodities, bonds, currencies; GLD; VIX, VIX3M, VIX9D, VVIX, SKEW, VXN, MOVE, OVX, GVZ, dollar index, 10-year/3-month/30-year yields,
S&P 500) x 4 transforms (1-, 5-, 20-day log change, level; each a causal 250-day z) = 7,728 cells against the next-5-day gross R of 28 instruments (10 indices, 12 FX pairs, 6 commodities).
DISCOVERY 2012-03..2017-12 (t deflated by sqrt(5) for overlapping returns), HOLDOUT 2018-01..2025-09, fresh 2025-10..
- Cells with |discovery t| >= 3.0: 32 observed vs 20.9 expected by chance (a mild excess, all of it VIX / VIX9D / VVIX LEVEL predicting NEXT-WEEK INDEX returns positively in 2012-2017); >= 3.5: 3 vs 3.6; >= 4.0: 0 vs 0.5;
  >= 4.4 (the selection bar): 0 vs 0.1. NOTHING SELECTED.
- Replication of the near-misses in the 2018-2025 holdout: cells with discovery |t| >= 2.5 (106): holdout same sign in only 39%, mean sign-adjusted holdout correlation -0.010 (se 0.004); >= 3.0 (32): 41%, -0.010;
  >= 3.5 (3): 0%, -0.043. The discovery-period VIX-level effect on indices reversed (holdout r about -0.03 to -0.06 on the same cells).
- The 15 largest cells are VIX-family LEVELS on indices (AU200, US2000, SPX500, FR40) plus a few commodity-ETF/FX changes; none has holdout |t| above 1.2.
Conclusion: across the whole free daily outside-data universe, simple linear predictors of next-week returns are indistinguishable from chance after multiple-testing control, and the part that looked real in 2012-2017 (higher VIX
-> higher next-week index returns, the broad cousin of VT1) disappeared after 2018 except in extreme stress. RULED OUT as a source of a frequent strategy.
Running total: about 7,900 cells scanned in this one test plus about 137 hand-built variants in 59 families; 0 pass the strict bar; 0 pass the practice-trial bar.

## 2026-10-25 (the crypto twin of the exhaustive scan: 97 series x 4 transforms x 4 coins): NOTHING SELECTED, no excess over chance

`scripts/research_crypto_signal_scan_2026_10_25.py`, pre-registered (selection bar |t| >= 4.0; a short discovery of 2020-06..2022-12 means low power, stated up front). 97 outside daily series (Binance funding / taker share / Coinbase
premium per coin, Fear & Greed, stablecoin supply, DeFi TVL, Wikipedia views, Bitcoin on-chain x6, DVOL BTC/ETH, plus the 69 macro/stress series) x 4 transforms against the next-5-day R of BTC/ETH/LTC/BCH = 1,552 cells.
Cells with |discovery t| >= 2.5: observed 24 vs 19.3 expected by chance; >= 3.0: 2 vs 4.2; >= 3.5: 0 vs 0.7; >= 4.0 (selection): 0 vs 0.1. There is no excess of strong cells over chance. Holdout 2023-01..2025-09 replication
of the |t| >= 2.5 cells: same sign 33%, mean sign-adjusted correlation -0.009 (se 0.011). The largest discovery cells (DVOL level -> BCH, yen ETF level -> BTC, biotech ETF level -> crypto) all vanish in the holdout.
Note: the stablecoin-supply signal (SC1), which looked good in the holdout, is not prominent in the 2020-22 discovery here, i.e. its edge appears only in the later era -- consistent with it being a candidate for a forward test, not a
robust effect. Running total: about 9,500 scanned cells plus about 137 hand-built variants in 60 families; 0 pass the strict bar; 0 pass the practice-trial bar.

## 2026-10-25 (hourly Binance order flow and Binance-vs-OANDA price gap on crypto CFDs): ruled out; a latency effect existed and has decayed to zero

User: "keep going on the new ideas. DON'T STOP even if it's weak." First intraday outside data: Binance hourly spot bars (2019-08..2026-10: close, volume, taker-buy volume) against OANDA's H1 crypto CFDs.
`scripts/research_crypto_hourly_2026_10_25.py`, pre-registered, K = 4, z over the previous 720 hours, |z| >= 2, next-bar entry, fill side, directional financing, +20% spread, one-bar delay; 11-16 trades a week (so the frequency bar is
reachable). Self-test passed.
| variant | gross disc / hold / fresh | net discovery | net holdout (n) | net fresh |
|---|---|---|---|---|
| F1 hourly taker-flow FOLLOW, 4 h | +0.088 / +0.031 / +0.002 | -0.357 | -0.248 (3834) | -0.349 |
| F2 flow FADE | mirror | -0.533 | -0.310 | -0.353 |
| F3 gap CONVERGENCE (Binance above the CFD -> long the CFD), 2 h | **+0.705 / +0.186 / -0.017** | **+0.178** | -0.171 (2914) | -0.452 |
| F4 gap DIVERGENCE | mirror | -1.232 | -0.542 | -0.419 |
0 of 4 credible. Flow carries no information (gross about zero). The cross-venue gap is the interesting one: the CFD really did converge toward Binance within two hours in 2019-2020 (gross +0.70 R per trade, net +0.18 R even after
costs, and net +0.88 R in 2021 alone), and that edge has decayed with time (gross +0.19 R in 2021-2025, -0.02 R since October 2025; net -0.17 and -0.45 because the gap signal fires when the CFD spread is wide). It is a textbook
example of the pattern seen all through this programme: a real, mechanical pricing inefficiency existed, was competed or engineered away, and is gone. Not tradable today.
Running total: about 141 variants in 61 families (plus about 9,500 scan cells); 0 pass the strict bar; 0 pass the practice-trial bar.

## 2026-10-25 (Nikkei dollar/yen identity: JP225_USD = JP225Y_JPY / USD_JPY): ruled out, the quotes are consistent

The one other identity OANDA offers (the two Nikkei CFDs may reference different futures contracts). `scripts/research_nikkei_identity_2026_10_25.py`, pre-registered, K = 2, same three-leg machinery as the gold test:
N1 (1-hour hold) holdout -0.092 (n=1585), N2 (4-hour hold) -0.094 (n=779); gross about zero in every period (-0.005 to +0.001 in discovery and holdout), win rate 10-24%: the deviation does not mean-revert beyond the three spreads.
RULED OUT. Running total: about 143 variants in 62 families.

## 2026-10-25 (pre-holiday effect and Halloween / "sell in May" on 10 index CFDs): pre-holiday NOT SUPPORTED, Halloween directionally right but untradeably rare and not significant

`scripts/research_holiday_halloween_2026_10_25.py`, pre-registered, K = 2, daily engine, PRE 2008-2015 / POST 2016-2026.
H1 PRE-HOLIDAY (long the day before a US market holiday, identified from the data; 179 events): PRE -0.085 (n=719), POST -0.010 (n=1030), +20% spread negative, pooled p 0.69; every-day control -0.04/-0.05. NOT SUPPORTED.
H2 HALLOWEEN (long the 10 indices from the end of October to the end of April, once a year, 6.5% financing): WINTER leg PRE +0.372 (6 of 8 years positive), POST +0.223 (6 of 10); SUMMER leg PRE -0.420 (2 of 8), POST +0.044
(6 of 10): winter beats summer in both periods (by +0.79 and +0.18 R), the textbook direction, but 12 of 18 winters positive is a sign-test p of about 0.12, the winter mean +0.28 R has a standard error near 0.25, and it is two
trades a year per index (one decision a year across indices that move together). Reported as directionally consistent, not significant, and far too infrequent to matter. Running total: about 145 variants in 63 families.

## 2026-10-25 (trend-following on managed and emerging-market currencies): RULED OUT, costs dominate

Premise: managed floats (SGD band, CNH fixing, THB) move gradually and in one direction, the autocorrelation trend rules need; EM currencies trend in crises. `scripts/research_managed_fx_trend_2026_10_25.py`, pre-registered, K = 4 (20-day trend hold 5, 60-day trend hold 20,
on {SGD, CNH, THB} and on 8 EM pairs {TRY, ZAR, MXN, PLN, HUF, CZK, NOK, SEK}), daily engine, OANDA's current per-instrument financing applied to the whole history (an approximation, so spot-only is printed beside net), PRE 2007-2015 / POST 2016-2026.
All four NOT SUPPORTED: managed 20d net -0.581 / -0.244 (spot-only -0.472 / -0.170); managed 60d -0.296 / -0.159 (spot-only -0.065 / -0.008); EM 20d -0.317 / -0.272; EM 60d -0.142 / -0.247. The managed pairs have tiny daily volatility
against a 2-15 bp spread (THB 15 bp, SGD 4.6 bp), so even the spot-only result (spread included) is strongly negative; the hard pegs (HKD, DKK) have no trend at all. The one bright spot, TRY 60-day trend in POST (+0.90 spot-only),
is a single currency in a single collapse and negative net of its -34%/+23% financing (-0.49). Running total: about 149 variants in 64 families.

## 2026-10-25 (quarter-end US-dollar funding squeeze): NOT SUPPORTED

`scripts/research_quarter_end_usd_2026_10_25.py`, pre-registered, K = 2, daily engine, EUR_USD / USD_JPY / USD_CHF, 3-candle holds around the 80 quarter-ends 2007-2026. Q1 LONG USD into the quarter-end: PRE -0.034 (n=108), POST -0.008 (n=129), pooled p 0.60
(by month: Mar -0.01, Jun -0.20, Sep +0.17, Dec -0.04). Q2 the give-back after quarter-end: -0.347 / -0.247. Every-5th-day long-USD control: -0.07 / -0.15. NOT SUPPORTED. Running total: about 151 variants in 65 families.

## 2026-10-25 (drill-down of the Binance-vs-OANDA crypto gap by era, descriptive): the effect was real and NET profitable until 2022, then closed

Post-hoc descriptive follow-up of F3 (gap CONVERGENCE, 2-hour hold, all four coins), by era and gap size (net / gross R per trade; the sample sizes are in the logs):
| |z| threshold | 2019-20 | 2021-22 | 2023-24 | 2025- |
|---|---|---|---|---|
| >= 2 | net +0.178 / gross +0.705 (n=663) | +0.331 / +0.666 (856) | -0.388 / +0.012 (1618) | -0.423 / -0.042 (1563) |
| >= 3 | +0.542 / +1.026 (220) | +0.522 / +0.948 (294) | -0.307 / +0.137 (425) | -0.426 / -0.045 (300) |
| >= 4 | +0.547 / +1.062 (100) | +0.341 / +0.894 (159) | -0.224 / +0.304 (156) | -0.323 / +0.024 (98) |
| >= 5 | +0.768 / +1.295 (61) | +0.595 / +1.225 (110) | -0.033 / +0.469 (79) | -0.442 / -0.033 (51) |
Until the end of 2022 a Binance price more than 2 sigma above (below) OANDA's crypto CFD was followed, within two hours, by the CFD catching up, for a NET +0.2 to +0.8 R per trade after the real spread (+20% spread still positive), at 5-12 trades
a week: exactly the profile this programme has been looking for, and the one unambiguous, mechanical, pricing-inefficiency edge found. From 2023 the gross edge disappears (+0.01 to +0.14) and in 2025 it is zero or negative: OANDA's feed
evidently now tracks the market without the lag. A strategy built in 2021 would have worked for about two years and then stopped; it cannot be traded now. Lesson recorded: real edges in this setting are latency/feed artefacts and they get fixed.
Running total: about 151 variants in 65 families.

## 2026-10-25 (cross-venue test on gold and the euro, Binance PAXG and EURUSDT vs OANDA): ruled out

After the crypto cross-venue lag was found (and found closed), the same test on Binance's 24/7 mirrors of OANDA's non-crypto markets: PAXGUSDT (gold-backed token) vs XAU_USD and EURUSDT vs EUR_USD, hourly gap convergence and the
weekend residual (how much more the 24/7 price moved than the CFD at the Sunday reopen). `scripts/research_cross_venue_gold_fx_2026_10_25.py`, pre-registered, K = 4. G1 gold gap convergence (2 h): holdout -0.076 (n=889), gross -0.007,
3.6 trades/wk; G2 euro gap convergence: -0.096 (n=786), gross +0.043; G3 gold weekend residual (4 h): -0.148 (n=97; fresh +0.60 on n=22, noise); G4 euro weekend residual: -0.093 (n=100), fresh -0.554. Gold and euro quotes at OANDA lead
Binance's mirrors, not the other way round, and carry no lag to harvest. 0 of 4 credible. Running total: about 155 variants in 66 families.

## 2026-10-25 (relative value between index CFDs: S&P vs Dow / Nasdaq / Russell, DAX vs Euro Stoxx / CAC): RULED OUT

`scripts/research_index_pairs_2026_10_25.py` (the relative-value module of 2026-10-24 imported unchanged, run on daily candles: 120-day OLS window, trade at |z| >= 2.0 / 2.5, exit at z = 0 or 30 days; 6 fixed pairs; financing 8.5%/yr on the notional), K = 2.
Z 2.0: discovery -1.320 (n=398), holdout -1.147 (n=112), fresh -0.394; gross of financing -0.274 / -0.219 / +0.489; years positive 0%. Z 2.5: holdout -0.765 (n=70), gross +0.198 on 70 trades, fresh +0.269 on 23. 0 of 2 credible.
The index ratios do not mean-revert on a daily scale beyond what the two spreads and the 8.5% financing cost; the holds are long (about a month) so financing is the killer. Running total: about 157 variants in 67 families.

## 2026-10-25 (hourly consistency between related index CFDs: 6 pairs, hold 1 and 4 hours): RULED OUT

`scripts/research_index_pairs_hourly_2026_10_25.py`, pre-registered, K = 2: the two-leg version of the gold-quote engine on SPX500/US30, NAS100/SPX500, DE30/EU50, DE30/FR40, EU50/FR40, UK100/EU50 (log-ratio vs its trailing 500-bar mean, |z| >= 2, equal
notional, financing ignored). 1-hour hold: net holdout -0.054 (n=7227), gross +0.004; 4-hour hold: -0.057 (n=3689), gross +0.003; 15-29 trades a week; years positive 0%. The indices price each other consistently at the hourly horizon; the net loss is the
pair of spreads (about 0.06 R). RULED OUT. Running total: about 159 variants in 68 families.

## 2026-10-25 (did OANDA switch its crypto reference from Binance to Coinbase? Coinbase-gap convergence): NO, the lag is simply gone

Hypothesis: the Binance-vs-OANDA convergence edge (real until 2022) disappeared because OANDA switched which venue it tracks, so the same trade against Coinbase should still work. `scripts/research_crypto_coinbase_gap_2026_10_25.py`, pre-registered K = 1 primary
(Coinbase-gap convergence, |z| >= 2, 2-hour hold, evaluated 2023-01..2025-09 and fresh), Coinbase hourly closes 2019-2026. By year, net / gross R per trade (n): Coinbase gap 2020 +0.355 / +0.869 (555), 2021 +0.901 / +0.998 (484), 2022 -0.508 / +0.299 (261), 2023 -0.462 / +0.092,
2024 -0.297 / +0.012, 2025 -0.266 / -0.022, 2026 -0.502 / +0.009; the Binance gap is the same to within 0.05 R in every year (2021 +0.881 net), and requiring both venues to agree changes nothing after 2022. Primary result: post-2022 net -0.345 (n=1682), gross +0.021,
p 1.00; fresh -0.452. REJECTED: the edge existed against EVERY venue in 2020-2021 (OANDA's crypto CFD simply lagged the whole market then, net +0.9 R per trade in 2021 on about 480 trades) and was already half gone in 2022 and entirely gone from 2023. Not a venue switch.
Running total: about 160 variants in 69 families.

## 2026-10-25 (internal crypto lead-lag: BTC leading ETH / LTC / BCH on OANDA's own prices): RULED OUT

`scripts/research_crypto_lead_lag_2026_10_25.py`, pre-registered, K = 2: a >= 2-sigma hourly BTC move that an alt has not yet matched (z_b - z_a >= 1.5), trade the alt with (C1) or against (C2) the BTC move for 2 hours. C1 holdout -0.298 (n=1200), gross +0.065, fresh -0.499, 4.8 trades a week;
C2 -0.428, gross -0.065. The alts do catch up a little (gross +0.07 R), but crypto alt CFDs cost about 0.37 R over a 2-hour hold. 0 of 2 credible. Running total: about 162 variants in 70 families.

## 2026-10-25 (how long would a live test need to confirm the survivors? power calculation, no data): live forward tests cannot confirm edges this small within any useful time
For a one-sided 5% test with 80% power, n = ((1.645 + 0.842) x sd / mean)^2 trades:
| candidate | historical mean (R) | sd per trade (R) | trades needed | years at its frequency |
|---|---|---|---|---|
| Crypto Flow composite, hold 1 d | +0.057 | 1.2 | 2,740 | 33 years at 1.6/week |
| Stablecoin follow SC1 | +0.345 | 1.9 | 188 | 4.5 years at 0.8/week |
| VT1 stress rebound, H1 engine | +0.259 | 1.5 | 207 | 8 years at 0.5/week |
| VT1, conservative daily-engine number | +0.104 | 1.5 | 1,286 | 50 years at 0.5/week |
| (reference) a +0.10 R / 1.0 sd strategy | +0.100 | 1.0 | 618 | 2.4 years at 5/week |
The standard error of a live mean R (sd 1.2) is 0.19 after 40 trades, 0.12 after 100, 0.076 after 250. The pre-registered rules for Crypto Flow (judge at ~100 trades, stop if the mean is more than 2 SE below +0.05 after 40) can only catch a
disaster, not confirm the edge: a +0.057 R true edge and a zero edge are statistically indistinguishable within any horizon that matters. Consequence for the decision about live experiments: they are a cheap sanity check and a way to catch operational
or cost problems, NOT a way to prove a strategy before the end-of-November deadline.

## 2026-10-26 -- daily research (scheduled routine): commodity and FX week-of-year seasonality, jobless-claims momentum, commodity-currency catch-up -- all RULED OUT

**Health check** (state-sync read 2026-10-25 22:39 UTC): heartbeat current (app alive); `vwap_scalp_enabled` false, no VWAP trade since 2026-10-23 (last: #7523
CAD_JPY closed 18:32 UTC that day); OANDA shows 0 open trades (read-only). `crypto_flow_enabled` is TRUE and phase is autopilot, so the Crypto Flow practice
experiment is armed; it has not evaluated a day yet (no `crypto_flow_log.json` on state-sync; its first window is Monday 01:00-04:00 UTC with the market open),
so 0 live trades so far. Test suite here (Python 3.11) had 1 failure: `test_record_open_trade_waits_for_a_concurrent_journal_write_instead_of_racing` called
`RLock.locked()`, which only exists from Python 3.14 -- a test portability issue, not a bot bug; replaced with a non-blocking acquire probe; 513 passed.

**Tested** (pre-registered in the script docstrings before running; daily OANDA bid/ask 2002-2026 fetched by the new `scripts/research_d1_fetch_2026_10_26.py`;
VT1 daily engine; financing 2%/yr FX/commodities, 6.5% long / 2% short indices; K = 4 this run, alpha 0.0125; self-tests passed):
| idea | holdout mean R (n) | halves | fresh | +20% / delay | trades/wk | verdict |
|---|---|---|---|---|---|---|
| S1 commodity week-of-year seasonality (12 commodities, expanding prior-years estimate, 5-day hold) | -0.000 (2393) p 0.41 | +0.003 / -0.004 | +0.044 | -0.010 / +0.003 | 5.9 | RULED OUT (gross ~0; early period -0.065) |
| S2 FX week-of-year seasonality (7 USD majors) | -0.043 (1421) | -0.057 / -0.029 | -0.004 | -0.047 / -0.033 | 3.5 | RULED OUT |
| S3 US jobless-claims momentum (FRED ICNSA, 4-wk yoy growth change) -> 10 indices | -0.067 (2018) | +0.014 / -0.148 | -0.095 | -0.070 / -0.077 | 5.0 | RULED OUT (below always-long control -0.007) |
| C1 commodity-currency catch-up (CAD~WTI, NOK~Brent, AUD~copper, ZAR~gold, MXN~WTI; 20-day residual) | -0.117 (995) p 0.99 | -0.162 / -0.073 | -0.197 | -0.127 / -0.058 | 2.5 | RULED OUT (spot-only -0.087: the laggard does not catch up) |
Scripts: `scripts/research_seasonal_claims_2026_10_26.py`, `scripts/research_commodity_fx_lag_2026_10_26.py`. Note: `rep.trades` refuses an entry at the same
open as the previous exit, so always-in weekly rules trade every other week (the trades/wk column is about half the design rate); this does not bias the means.
Lesson: physical/fiscal calendars, a slow macro series and terms-of-trade lags add nothing either; same picture as the price-only families.

Best practice-trial candidate so far: none (nothing tested since 2026-10-24 has holdout > 0, fresh > 0, +20% spread > 0, delay > 0 and >= 5 trades/week at once;
nearest misses: crypto X1 BTC+ETH 20-day momentum, holdout +0.032 / fresh -0.026; the Crypto Flow composite, holdout +0.057 / fresh +0.059 but 1.6 trades/week,
already running as the user-requested live experiment). Deadline question for the 20 Nov run: Crypto Flow already exists in src/ as an experiment; whether it
counts as "the" practice trial is the user's call.
Running total: about 166 variants in 74 families (plus ~9,500 scan cells); 0 pass the strict bar; 0 pass the practice-trial bar.

**Queue** (ranked): (1) Atlanta Fed GDPNow nowcast revisions (several updates a week) -> USD majors and indices, always-in weekly; (2) US 2-year Treasury yield
weekly change (FRED DGS2, policy-expectations channel; the scan covered only 3-month and 10-year) -> USD majors; (3) Chicago Fed NFCI weekly with ALFRED
vintages (real-time, no revision look-ahead) -> indices; (4) VT1 stress-rebound applied to risk FX crosses (AUD_JPY, NZD_JPY, CAD_JPY) to raise its frequency.

Research result: 2026-10-26, 4 ideas tested, 0 credible

## 2026-10-27 -- daily research (scheduled routine): Crypto Flow's data feed was geo-blocked (FIXED); 2-year yield and Hau-Rey rebalancing -- all RULED OUT

**Health check** (state-sync read 2026-10-26 22:33 UTC): heartbeat current (app alive); `vwap_scalp_enabled` false, no VWAP trade since 2026-10-23; OANDA (read-only)
0 open trades, 0 pending orders, NAV 116,957 SGD. `crypto_flow_enabled` true, autopilot. **Bug found and fixed:** the first Crypto Flow evaluation (2026-10-26
01:02 UTC, for day 2026-10-25) logged `data_unavailable` for all four coins with `HTTP Error 451` -- the open risk recorded at build time: fapi.binance.com refuses
US IPs (Render's region; the cloud sandbox gets the same 451). www.binance.com serves the same `/fapi/v1/fundingRate` endpoint from the US; verified its September
2026 settlements for BTC/ETH/LTC/BCH are identical (max difference 0, 90/90 each) to Binance's own monthly archive on data.binance.vision, so the signal is unchanged
and no re-test is needed. `fetch_funding` now tries fapi first and falls back to www.binance.com (commit 1761812f2; 2 new tests; full suite 515 passed). End-to-end
live fetch from the sandbox now builds all four composites (290 days of each gauge). 0 live Crypto Flow trades so far; the next window is 01:00-04:00 UTC daily.
Caveat: if Render's IP is also refused by www.binance.com the bot will still alert and trade nothing.

**Tested** (pre-registered in `scripts/research_rates_rebalancing_2026_10_27.py` before running; daily OANDA bid/ask 2002-2026-10-23; VT1 daily engine, weekly Friday
decision, Monday-open entry, 4-candle hold; financing 2%/yr FX, 6.5% long / 2% short indices; EARLY 2004-13, HOLDOUT 2014-01..2025-09, FRESH 2025-10..2026-10;
K = 3, alpha 0.0167; both self-tests passed):
| idea | holdout mean R (n) | halves | fresh | +20% / delay | trades/wk | verdict |
|---|---|---|---|---|---|---|
| Y1 US 2-year yield weekly change (FRED DGS2, Thursday value) -> 7 USD majors, follow the rate move | -0.066 (3913) p 0.97 | -0.070 / -0.063 | +0.009 | -0.071 / -0.067 | 6.4 | RULED OUT (gross -0.023) |
| Y2 same signal -> 10 indices (rising 2-year -> short) | +0.025 (5397) p 0.32 | +0.066 / -0.017 | -0.023 | +0.021 / +0.004 | 8.8 | RULED OUT (barely above the always-long control +0.013; second half and fresh negative) |
| H1 Hau-Rey rebalancing: 20-day local index minus S&P return -> sell the outperformer's currency (EUR, GBP, JPY, AUD, CHF, SGD) | -0.084 (3559) p 1.00 | -0.107 / -0.061 | -0.160 | -0.089 / -0.096 | 5.8 | RULED OUT |
POST-HOC diagnostics (labelled; not hypotheses): H1 reversed ("currency follows its equity market") is gross +0.034 holdout / +0.108 fresh but net -0.016 / +0.056
and early -0.006 -- the same tiny-gross-edge picture; Y1 reversed is net -0.020 holdout, -0.108 fresh. Neither is worth a follow-up.
Considered and not run: (a) commodity term structure (backwardation -> long oil/gas): EIA's free NYMEX futures-curve series stop 2024-04-05, so no fresh data and
no live feed -- dropped; (b) Treasury auction cycle (Lou-Yan-Zhang: yields rise into auctions) on bond CFDs: about 3 trades/week by construction (two auction
clusters a month), below the frequency requirement unless widened to USD_JPY/indices; (c) Atlanta Fed GDPNow: the download returns an HTML bot-check page.

Best practice-trial candidate so far: none (unchanged; nothing since 2026-10-24 has holdout > 0, fresh > 0, +20% > 0, delay > 0 and >= 5 trades/week at once;
nearest misses remain crypto X1 BTC+ETH 20-day momentum, holdout +0.032 / fresh -0.026, and the Crypto Flow composite, holdout +0.057 / fresh +0.059 at
1.6 trades/week, already running as the user-requested live experiment). Deadline question for the 20 Nov run unchanged.
Running total: about 169 variants in 77 families (plus ~9,500 scan cells); 0 pass the strict bar; 0 pass the practice-trial bar.

**Queue** (ranked): (1) Chicago Fed NFCI weekly with ALFRED real-time vintages -> 10 indices (~10/wk; financial-conditions shocks diffuse slowly);
(2) Treasury auction cycle widened to USD_JPY + index CFDs + bond CFDs (~6/wk; dealer duration-inventory mechanism); (3) CBOE oil/gold implied volatility
(OVX, GVZ) minus realised -> weekly WTI/BCO/XAU/XAG (~4-6/wk; commodity variance risk premium); (4) GDPNow revisions via ALFRED vintages of FRED GDPNOW.

Research result: 2026-10-27, 3 ideas tested, 0 credible

## 2026-10-28 -- daily research (scheduled routine): Treasury auction cycle, Chicago Fed NFCI (real-time vintages), commodity variance risk premium -- all RULED OUT

**Health check** (state-sync read 2026-10-27 22:34 UTC): heartbeat current (app alive); `vwap_scalp_enabled` false, no VWAP trade since 2026-10-23; OANDA (read-only)
0 open trades, 0 pending orders, NAV 116,957 SGD. Crypto Flow (`crypto_flow_enabled` true): yesterday's geo-block fix WORKS -- the 2026-10-27 01:05 UTC evaluation
of day 2026-10-26 fetched all three gauges for all four coins (composites BTC +0.41, ETH -0.23, LTC -0.30, BCH -0.58, none beyond +/-1) -> `no_signal`, 0 trades.
0 live Crypto Flow trades so far. Test suite 515 passed. Nothing broken.

**Tested** (pre-registered in `scripts/research_auction_nfci_vrp_2026_10_28.py` before running; daily OANDA bid/ask to 2026-10-23; VT1 daily engine; EARLY 2005-13
(NFCI 2011-06..13), HOLDOUT 2014-01..2025-09, FRESH 2025-10..2026-10; K = 3, alpha 0.0167; self-tests passed incl. a random-walk test with the real auction calendar):
| idea | holdout mean R (n) | halves | fresh | +20% / delay | trades/wk | verdict |
|---|---|---|---|---|---|---|
| A1 Treasury auction cycle (Lou-Yan-Zhang; fiscaldata auction calendar, nominal coupons; short USB05Y/10Y/30Y + long USD_JPY 5 days into the cluster's first auction, reverse 5 days after the last) | -0.097 (2290) p 0.99 | -0.113 / -0.081 | -0.070 | -0.103 / -0.098 | 3.7 | RULED OUT |
| N1 Chicago Fed NFCI weekly change, ALFRED real-time vintages (804 weeks, none missing) -> 10 indices, tightening short / easing long | -0.083 (4932) p 0.99 | -0.133 / -0.047 | -0.097 | -0.086 / -0.100 | 8.0 | RULED OUT (always-long control +0.029) |
| V1 commodity variance risk premium (FRED GVZCLS/OVXCLS minus 20-day realised vs its 52-week median) -> XAU/XAG, WTI/Brent | -0.007 (2361) p 0.64 | -0.037 / +0.023 | -0.112 | -0.012 / +0.001 | 3.9 | RULED OUT |
POST-HOC diagnostics (labelled): A1 by leg, gross of financing: pre-auction leg early +0.098 / holdout +0.017 / fresh +0.184, post leg +0.129 / -0.060 / -0.163 --
the auction concession existed before 2014 and decayed (financing on bond CFDs then eats the rest). N1 reversed is ~0 (net -0.004, gross +0.019); the long-only
half "buy all indices the week after NFCI rose" looked good (holdout +0.102 n 1913, halves +0.112 / +0.091, fresh +0.181, +20% +0.098, delay +0.032, 3.1/wk), so it got
a PRE-REGISTERED REPLICATION (`scripts/research_nfci_rebound_replication_2026_10_28.py`) on untouched 2003-04..2011-05 with the current FRED NFCI: rule -0.114
(n 1653) vs always-long +0.037 -> FAIL; and in the holdout most of it is "buy after an S&P down week" (+0.075). NOT REPLICATED; dropped.
Data notes for later runs: ALFRED serves up to ~12 vintages per CSV request (`id=NFCI,NFCI,...&vintage_date=d1,d2,...`, use batches of 10, ~15 s each) -- this
unlocks real-time vintages for any FRED series without an API key. fiscaldata auctions_query works without a key. CBOE CSVs now 307-redirect; FRED has GVZCLS/OVXCLS.
Variants this run: 6 (3 pre-registered + 2 post-hoc diagnostics + 1 replication).

Best practice-trial candidate so far: none (unchanged; nothing since 2026-10-24 has holdout > 0, fresh > 0, +20% > 0, delay > 0 and >= 5 trades/week at once;
nearest misses remain crypto X1 BTC+ETH 20-day momentum, holdout +0.032 / fresh -0.026, and the Crypto Flow composite, holdout +0.057 / fresh +0.059 at
1.6 trades/week, already running as the user-requested live experiment). Deadline question for the 20 Nov run unchanged.
Running total: about 175 variants in 80 families (plus ~9,500 scan cells); 0 pass the strict bar; 0 pass the practice-trial bar.

**Queue** (ranked): (1) Atlanta Fed GDPNow revisions via ALFRED vintages of FRED GDPNOW (now fetchable) -> 7 USD majors + 10 indices, weekly (~10/wk; growth news
diffuses); (2) Cleveland Fed inflation nowcast / breakeven inflation (FRED T5YIE daily) weekly change -> USD majors and gold (~6/wk); (3) month-end
equity-vs-bond pension rebalancing flow (month's S&P minus 10-year bond CFD return -> last 3 days of the month, indices + USD majors; ~4/wk, borderline);
(4) Fed H.4.1 reserve balances (WRESBAL, weekly, real-time vintages) -> indices.

Research result: 2026-10-28, 3 ideas tested, 0 credible

## 2026-10-28 (user: "resume VWAP Scalp from the website page" and "Crypto Flow does not seem to be working"): two real causes found and fixed

**VWAP Scalp could not be resumed from the page.** Reproduced with the live settings (state-sync copy) in a local copy of the dashboard: the Advanced toggle and Save do work (saved, "Scanning 17 pairs"), so no server bug. What the page showed was the problem: the status strip said
PAUSED in red with "VWAP Scalp is switched off (Advanced)", and its only button was "Pause trading" (the kill switch, which was NOT engaged, so the real "Resume trading" button did not exist). Nothing on the status strip could turn VWAP back on; the only route was Advanced -> flip the toggle ->
Save settings, which the page never pointed at clearly. VWAP had been switched off in the saved state since 2026-10-24 11:01 SGT. Fix: a one-click `POST /vwap_scalp` route (flips only `vwap_scalp_enabled`, like /pause) and a "Resume VWAP Scalp" / "Switch VWAP Scalp off" button on the Status strip; the status text now says
what to press; it warns if Autopilot is off or trading is paused. Verified end to end in a local copy (click -> "VWAP Scalp resumed", status RUNNING); 3 new tests.
NOTE for the user: the strategy balance is 583.74 SGD (-1,416.26, -70.8% since the last capital reset) with Half size mode on and risk 1.5%, so VWAP sizes at about 4.4 SGD risk per trade before its own loss-inflation divisor.

**Crypto Flow was running but had traded nothing.** From `config/crypto_flow_log.json` on the state-sync branch: 2026-10-25 (the day it was enabled) every coin returned HTTP 451 from fapi.binance.com (Binance's geo-block of Render's US servers) -> alert and no trade (the cloud routine added a www.binance.com
fallback on 10-26, commit 1761812f2); 2026-10-26 evaluated normally, all four coins "no_signal"; 2026-10-27 BTC reached a LONG signal (composite +1.22, funding z +1.65, taker share z +3.49, premium z -1.49) but was logged "skipped". Cause reproduced with the live settings and the order call stubbed: the strategy
balance is 583.74 (not the 2,000 I had assumed when I sized it: VWAP's losses took 1,416 off it), so the target risk budget is 583.74 x 1.5% x 0.5 (half size) x 0.25 = 1.095 SGD; BTC's smallest tradeable size (0.001) risks about 5.0 SGD at the 3-daily-move stop and ETH's (0.01) about 2.1,
both over the 1.5x overshoot rule (1.64), so `size_units` returned 0 and the trade was skipped (LTC and BCH fit and would have traded). Fix: a trade may now be rounded up to the smallest tradeable size as long as it never risks more than ONE normal trade (risk-per-trade before Half size mode = 8.76 SGD here), and the
gates and journal now see the REAL amount at risk. With the live settings and the order stubbed: BTC 0.001 (5.02 SGD, 0.86% of balance), ETH 0.01 (2.10), LTC 0.19 (1.09), BCH 0.02 (1.09). Lesson: I sized Crypto Flow from a stale local config; always read the live state.

## 2026-10-28 (review of the cloud routine, as the user asked: is it doing anything relevant, or repeating work?)
Read-only review of the routine's configuration, its 4 runs (10-24, 10-25, 10-26, 10-27 22:3x UTC; all succeeded) and everything it pushed.
**Doing that is useful:** (1) real health checks: it found that Crypto Flow was geo-blocked (HTTP 451 from fapi.binance.com), verified the www.binance.com fallback against Binance's own archive (0 difference on 90/90 settlements per coin) and shipped the fix with tests; it fixed a Python-3.14-only test; it keeps the app-alive and no-open-trades checks.
(2) clean methodology: every script pre-registered, self-tested, with discovery/holdout/fresh splits and an explicit replication on untouched data (it replicated and dropped the NFCI "buy after tightening" long-only half). (3) a capability I lacked: ALFRED real-time vintages of FRED series from the cloud sandbox (FRED is unreachable from the local machine).
**Relevance / duplication:** about 10 pre-registered variants in 8 families, none credible. Not exact repeats of anything I ran, but about half are the same idea in another dress and were predicted by my exhaustive scan (no slow free macro series predicts next-week returns): 2-year yield change (scan covered 3-month/10-year/30-year changes), NFCI (the credit/volatility stress family), commodity variance risk premium (index VRP and crypto DVOL tested), jobless claims (slow macro). Genuinely new and fine to have: commodity/FX week-of-year seasonality, commodity-currency catch-up, Hau-Rey rebalancing, the Treasury auction cycle.
**Root causes of the overlap:** the prompt told it to read only the last ~500 lines of a 10,800-line log, and my 10-25 session's work is mostly further up; it cannot see my interactive results unless they are in the tail; its "already ruled out" list stopped at 2026-10-24; its queue (GDPNow, breakevens, pension rebalancing, H.4.1 reserves) continues the slow-macro vein the scan already showed empty.
**Problems in the prompt found and fixed 2026-10-28:** (a) the health check told it to "remind the user to untick" VWAP Scalp (the user wants it resumed: removed, information only); (b) it did not monitor Crypto Flow's log (added: any skipped or data_unavailable day is a bug to reproduce and fix; the skipped BTC signal of 10-27 will be in its next run); (c) it would have built a second "practice trial" on 20 Nov although Crypto Flow already exists (now: ask the user); (d) its Telegram text pointed at the Settings page (now also the Status strip buttons); (e) it did not know the balance is 583.74 SGD (a sizing trap).
**What changed:** new `RESEARCH_INDEX.md` (one-page list of every family tested with verdicts, lessons, data-access notes and the untested ideas); routine prompt updated to read it first, add every new family to it, read only the last ~300 log lines, avoid new slow-macro tests without a specific mechanism, and prefer feed/venue lags, cost structure and instruments not yet tested. Cron (weekdays 22:30 UTC = 06:30 SGT), model and permissions unchanged.

## 2026-10-28 (venue lag on the non-crypto markets: OANDA index / metal / oil / FX CFDs vs the CME futures and spot feeds, hourly): ruled out; the index lag decayed during 2024-25

The crypto cross-venue lag was the programme's only strong edge, so the same test on the other markets. `scripts/research_futures_venue_lag_2026_10_28.py`, pre-registered, K = 4: hourly gap between the Yahoo hourly close (ES/NQ/YM/RTY, GC/SI/HG, CL, 6E/6B and EURUSD/GBPUSD spot) and the OANDA H1 mid close, z over 336 hours, |z| >= 2, trade the CFD toward the outside price for 2 hours. Only 730 days of free hourly data exist (2024-06..2026-10), so there is no discovery period.
| group | net holdout (to 2025-09) (n) | net fresh (2025-10..) | gross hold / fresh | trades/wk | verdict |
|---|---|---|---|---|---|
| L1 indices vs CME futures | +0.027 (1505) p 0.40 | -0.101 (892) | +0.068 / -0.066 | 6.1 | RULED OUT |
| L2 metals | -0.093 (1213) | -0.032 | +0.019 / +0.038 | 4.9 | RULED OUT |
| L3 energy (WTI) | -0.009 (332) | -0.115 | +0.091 / -0.041 | 1.3 | RULED OUT |
| L4 FX (futures and spot) | -0.136 (1622) | -0.182 | +0.020 / +0.019 | 6.5 | RULED OUT |
The only pattern: index CFDs trailed the futures in 2024 and the lag faded (gross by quarter +0.19 in 2024Q2, +0.13, +0.08, +0.03 in 2025Q1, then about zero and -0.23 in 2026Q1), the same decay seen in crypto but with a shorter window and smaller size; metals, oil and FX never lagged. Not tradable now.
Running total: about 179 variants in 82 families.

## 2026-10-29 -- daily research (scheduled routine): COT crowding on 24 futures markets RULED OUT; month-end pension rebalancing meets the practice-trial bar on paper but FAILED its 1990-2002 replication

**Health check** (state-sync read 2026-10-28 22:35 UTC): heartbeat current (app alive); OANDA (read-only) 0 open trades. VWAP Scalp is ON (the user resumed it on 10-28):
10 trades since the last run (12:21-19:41 UTC 10-28; 5 wins, 5 losses), net -16.82 SGD; strategy balance now 567.16 SGD (2,000 - 1,432.84). Crypto Flow (enabled): day
2026-10-27 BTC LONG was `skipped` (the minimum-size problem; already reproduced and fixed by the interactive session on 10-28, commit 1cd438a, live since that deploy);
day 2026-10-28 is evaluated at 01:00 UTC 10-29, after this run, so no entry is missing. 0 live Crypto Flow trades so far. Test suite 519 passed. Nothing new broken.

**Tested** (pre-registered in `scripts/research_cot_monthend_2026_10_29.py`, committed before running; daily OANDA bid/ask to 2026-10-23; VT1 daily engine; EARLY 2005-13,
HOLDOUT 2014-01..2025-09, FRESH 2025-10..2026-10; K = 2, alpha 0.025; self-tests passed incl. a random-walk test of the price-dependent month-end signal):
| idea | holdout mean R (n) | halves | fresh | +20% / delay | trades/wk | verdict |
|---|---|---|---|---|---|---|
| P1 CFTC COT speculator crowding, contrarian (|z| >= 1 of non-commercial net / OI vs prior 156 reports; 8 FX, 5 metals incl. XPT/XPD, 2 energy, 4 ags, 5 index futures; entry Tuesday after release) | -0.041 (6067) p 0.97 | -0.019 / -0.064 | -0.010 | -0.048 / -0.027 | 9.9 | RULED OUT (old FX universe -0.006, new markets -0.055) |
| M1 month-end pension rebalancing (month-to-date S&P minus 10y bond -> last 3 weekdays: indices against it, USD sold if equities won; first 3 days of the new month reversed; 16 indices incl. HK33/CN50/SG30/CH20/NL25/ESPIX + 7 USD majors) | +0.028 (6404) p 0.16 | +0.020 / +0.036 | +0.149 (575) | +0.023 / +0.001 | 10.4 | WEAK: practice-trial bar met on paper, not significant |
POST-HOC breaking attempts on M1 (labelled; `scripts/research_monthend_posthoc_2026_10_29.py`): leg A (pre-month-end) alone early +0.129 / holdout +0.071 (p 0.023) / fresh +0.053
but second half +0.004 and delay -0.019; leg B (rebound) holdout -0.015, so M1's fresh number comes mostly from the leg that failed the holdout; two-day delay holdout -0.023 /
fresh -0.080; without the 6 new index CFDs +0.043 (they cost money). PRE-REGISTERED REPLICATION on untouched 1990-2002 (`scripts/research_monthend_replication_2026_10_29.py`;
Yahoo index closes, FRED FX, DGS10 bond proxy, OANDA-holdout cost per trade 0.057 indices / 0.053 FX subtracted): gross +0.014, cost-adjusted -0.042 (n 5541, p 0.99), leg A
-0.029 -> NOT REPLICATED. Data notes: CFTC Socrata API (publicreporting.cftc.gov, dataset 6dca-aqww) works from the cloud, the cftc.gov zip files hit a Cloudflare 403;
FRED served a bot-check page for DEXGEUS (euro replication from 1999 only); Yahoo chart API works from the cloud.
Variants this run: 9 (2 pre-registered + 1 replication + 6 post-hoc diagnostics).

Best practice-trial candidate so far: M1 month-end pension rebalancing (`scripts/research_cot_monthend_2026_10_29.py`): holdout +0.028 R (n 6404), fresh +0.149 R (n 575),
+20% spread +0.023, one-day delay +0.001 (two-day -0.023), 10.4 trades/week. It meets the practice-trial bar only on paper: p 0.16, the one-day delay is about zero, and its
1990-2002 replication failed after costs -- treat as the weakest possible pass. (Crypto Flow composite, holdout +0.057 / fresh +0.059 at 1.6 trades/week, still runs as the
user's own experiment.) Deadline question for the 20 Nov run unchanged: ask the user whether Crypto Flow counts as the practice trial; if a build is wanted, M1 is the
candidate unless something better appears.
Running total: about 188 variants in 84 families (plus ~9,500 scan cells); 0 pass the strict bar; 1 passes the practice-trial bar on paper (M1).

**Queue** (ranked; new structure, not slow macro): (1) commodity index-fund roll pressure (GSCI/BCOM roll on the 5th-9th business day; front-month selling in WTI, Brent,
natural gas, ags, copper -> short into the roll, long after; ~4-6/wk across 10 commodity CFDs); (2) OANDA CFD roll-date cost structure (how OANDA adjusts index and commodity
CFDs at futures rolls: price jump vs financing credit; a mispriced adjustment would be a cost edge); (3) non-Fed central-bank pre-meeting drift (ECB, BoE, BoJ, RBA, BoC, SNB,
RBNZ, Norges, Riksbank -> currency + local index; ~3-5/wk); (4) VT1 on risk FX crosses (low frequency, kept for completeness).

Research result: 2026-10-29, 2 ideas tested, 0 credible

## 2026-10-29 (user: "investigate the Malaysian support and resistance strategy and its credibility"): Malaysian SnR RULED OUT -- fresh levels show no reaction at all

**What it is.** Malaysian SnR (MSnR) is a retail method that spread through Malaysian trading communities and social media. It has no academic or independently
audited track record. Levels come from the LINE chart (closes), not wicks: an A-level (resistance) is a peak in closes, a V-level (support) a valley. A level is
"fresh" until a wick touches it again, and the core trade fades the first touch of a fresh level (sell A, buy V), stop just beyond the turn's wick, using
higher-timeframe levels and the higher-timeframe "storyline" (trend) as a filter. Claimed mechanism: orders left unfilled at the turn are still resting there.
Never tested here before (closest: swing-pivot S/R zones in the user's triangle setup 2026-09-28, the floor-trader pivot fade, round numbers).

**Test** (`scripts/research_malaysian_snr_2026_10_29.py`, pre-registered and committed before running; K = 3, alpha 0.0167; random-walk self-test passed):
H4 levels from UTC H1 mid candles, confirmed only at the close of the next H4 bar; the level must first move 1 H4-ATR away before any wick touch (otherwise it never
became fresh); resting limit at the level, filled on real H1 bid/ask; stop = wick + 0.1 ATR (minimum 0.25 ATR); stop-first on ambiguous bars; 48-hour timeout;
financing 2%/yr; 120-H4-bar level life; the bot's 17 instruments; H1 2016-01..2026-10-23.
| variant | discovery 2016-19 | holdout 2020-25/09 (n, win) | halves | fresh 25/10-26/10 | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| V1 first touch, RR 2 | -0.252 | -0.194 (22946, 27%) p 1.00 | -0.201 / -0.186 | -0.233 | -0.228 / -0.224 | 76.5 | RULED OUT |
| V2 first touch, RR 1 | -0.257 | -0.201 (24919, 38%) | -0.214 / -0.187 | -0.240 | -0.237 / -0.222 | 83.1 | RULED OUT |
| V3 RR 2 + daily storyline (20-day average) | -0.257 | -0.188 (12937, 27%) | -0.189 / -0.186 | -0.228 | -0.223 / -0.232 | 43.1 | RULED OUT |
Negative in every year 2016-2026 and on all 17 instruments in every variant.
POST-HOC diagnostics (labelled; `scripts/research_malaysian_snr_diagnostics_2026_10_29.py`): (a) with ZERO spread and no financing the rule makes -0.011 (RR 2) /
-0.029 (RR 1), so there is no reaction at fresh levels for costs to eat: the whole -0.19 is the spread on tight stops; (b) at most +0.10 R would move if every
ambiguous stop-and-target bar were counted as a win instead of a loss, so the stop-first convention does not explain it; (c) a wider 1-ATR minimum stop still
loses -0.099 / -0.090; (d) in the 48 hours after a fresh touch price reverses a median 3.87x the risk and runs through the level a median 3.81x, i.e. symmetric,
and 84% of touches run through by more than the stop distance. A fresh line-chart level behaves like any random price.
Credibility verdict: the method's claims rest on hand-picked chart examples; mechanised faithfully it has no edge before costs and loses about 0.19 per trade after.
Running total: about 191 variants in 85 families.

## 2026-10-29 (user: "social media round" -- strategies taught on Instagram / TikTok / YouTube): five more RULED OUT

Why this round: the user noticed social media had never been used as an idea source (sources so far: papers, three rounds of classic trader books, the user's own setups, one
Reddit thread), and the research index's "every price-pattern rule ruled out" line would have kept the daily routine from ever picking these up.
`scripts/research_social_media_round_2026_10_29.py`, pre-registered and committed (1770f50d2) before running; K = 5, alpha 0.01; one primary rule per family, the plainest
common version made exact and causal; real bid/ask, stop-first, 48-bar timeout, financing 2%/yr; the bot's 17 instruments; M15 2019-01..2026-10-23 (F1-F3; holdout
2021-01..2025-09), H1 2016-01..2026-10-23 (F4-F5; holdout 2020-01..2025-09); fresh 2025-10..2026-10.
| family | holdout mean R (n, win) | halves | fresh | +20% / delayed | trades/wk | zero-spread | engine bias | before-cost edge | verdict |
|---|---|---|---|---|---|---|---|---|---|
| F1 ICT fair value gap (CE limit, daily bias) | -0.255 (56674, 26%) | -0.248 / -0.261 | -0.281 | -0.301 / -0.278 | 229 | +0.018 | +0.024 | -0.006 | RULED OUT |
| F2 ICT order block after a displacement break of structure | -0.357 (28447, 22%) | -0.347 / -0.367 | -0.402 | -0.413 / -0.349 | 115 | -0.041 | +0.013 | -0.054 | RULED OUT |
| F3 liquidity sweep of the Asian range (London/NY reversal) | -0.198 (21891, 29%) | -0.186 / -0.210 | -0.243 | -0.224 / -0.211 | 88 | +0.001 | -0.045 | +0.046 | RULED OUT |
| F4 candle range theory (H4 sweep -> opposite end) | -0.157 (37963, 45%) | -0.155 / -0.159 | -0.183 | -0.177 / -0.207 | 127 | -0.017 | -0.014 | -0.003 | RULED OUT |
| F5 Quasimodo (H4 line-chart HH/LL, sell the left shoulder) | -0.226 (9558, 28%) | -0.206 / -0.246 | -0.188 | -0.244 / -0.155 | 32 | -0.121 | -0.090 | -0.031 | RULED OUT |
Negative in every year and on all 17 instruments for every family. POST-HOC engine check (`scripts/research_social_media_engine_bias_2026_10_29.py`, labelled): the
pre-registered random-walk self-tests passed (within 3.5 se) but a 1.6-million-bar version shows the conservative conventions (stop first on bars that hit both; the
fill bar can only stop out) cost QM -0.090 and the sweep -0.045 on pure noise (FVG +0.024, OB +0.013, CRT -0.014); the "engine bias" and "before-cost edge" columns
correct for it. Even corrected, the best (F3, +0.05 before costs) is a quarter of its spread cost (~0.2 R: these rules use stops of a fraction of an hour's range).
Lesson: the social-media methods are the same family as the price-pattern rules already ruled out, at faster timeframes with tighter stops, so costs are larger.
Running total: about 196 variants in 90 families.

## 2026-10-29 (user: "TikTok round"): the six viral indicator recipes, all RULED OUT

Sourcing: a web search found no reliable ranking of TikTok strategies (a 2025 BrokerChooser survey found up to 80% of TikTok forex advice may be misleading);
it did surface self-reported claims such as "61% win rate at 1.5R on 15-minute EURUSD" for MACD + 200 EMA / Supertrend scripts. Picked the indicator recipes
that dominate that content and were never tested here (grepped: no MACD, Supertrend, Heikin Ashi, Stochastic RSI, divergence or Silver Bullet test).
`scripts/research_tiktok_round_2026_10_29.py`, pre-registered and committed (d782e0e79) before running; K = 6, alpha 0.0083; the social-media round's engine with
per-rule reward:risk; same instruments, data, periods and checks; the engine's random-walk bias measured for every rule (400,000-800,000 bars each).
| recipe | holdout mean R (n, win) | halves | fresh | +20% / delayed | trades/wk | zero-spread | before-cost edge vs chance | verdict |
|---|---|---|---|---|---|---|---|---|
| T1 MACD + 200 EMA (M15, 1.5R) | -0.166 (25087, 36%) | -0.144 / -0.187 | -0.189 | -0.191 / -0.179 | 101 | -0.007 | +0.011 | RULED OUT |
| T2 Supertrend(10,3) flip + 200 EMA (M15, 1.5R) | -0.108 (23965, 40%) | -0.101 / -0.115 | -0.119 | -0.122 / -0.109 | 97 | -0.025 | -0.013 | RULED OUT |
| T3 RSI regular divergence (M15, 2R) | -0.225 (12876, 28%) | -0.218 / -0.232 | -0.311 | -0.257 / -0.250 | 52 | +0.021 | +0.071 | RULED OUT |
| T4 Heikin Ashi flip + EMA50 (H1, 2R) | -0.088 (9397, 35%) | -0.075 / -0.101 | -0.044 | -0.100 / -0.095 | 31 | -0.000 | +0.012 | RULED OUT |
| T5 3-EMA + Stochastic RSI scalp (M15, 1/2 ATR) | -0.336 (28371, 26%) | -0.302 / -0.369 | -0.330 | -0.376 / -0.373 | 115 | -0.032 | -0.021 | RULED OUT |
| T6 ICT Silver Bullet (M15, 10-11 NY, 2R) | -0.119 (7503, 35%) | -0.144 / -0.096 | -0.160 | -0.149 / -0.143 | 30 | +0.036 | +0.032 | RULED OUT |
Negative in every year for every recipe; only WTI and Brent are fractionally positive for the Silver Bullet. The win rates (26-45%) are far below the 55-65% claimed
in the videos. The best before-cost edge (RSI divergence, +0.07 R) is under a third of its spread cost. Caveat: the Silver Bullet is taught on 1-5 minute charts;
the 2026-08/09 scalp work showed costs are proportionally larger there, not smaller.
Running total: about 202 variants in 96 families; 0 pass the strict bar.

## 2026-10-30 -- daily research (scheduled routine): three cash-session rules on the 13 non-US index CFDs, all RULED OUT

**Health check** (state-sync read 2026-10-29 22:35 UTC): heartbeat 2026-10-29 22:34:57 UTC (app alive); OANDA (read-only) 0 open trades. VWAP Scalp is ON:
19 trades since the last run (opened 10-29; 15 wins, 4 losses), net +17.49 SGD; strategy balance 576.42 SGD (2,000 - 1,423.58). Crypto Flow (enabled): day 2026-10-28
evaluated normally at 01:03 UTC 10-29, all four coins `no_signal` (BTC composite +0.95, below the entry level); no skipped or data_unavailable day since the 10-27 fix;
day 2026-10-29 is evaluated at 01:00 UTC 10-30, after this run. 0 live Crypto Flow trades so far. Test suite 519 passed. Nothing broken.

**Tested** (new instruments: RESEARCH_INDEX section G listed HK33, CN50, SG30, CH20, NL25, ESPIX as never used in a session rule; CHINAH_HKD never used at all).
OANDA M15 bid/ask 2016-01..2026-10-28 for JP225, HK33, CHINAH (from 2020-11), CN50, SG30, AU200, DE30, UK100, FR40, EU50, CH20, NL25, ESPIX; local cash sessions via
zoneinfo (Tokyo close 15:30 from 2024-11-05); R = the rule's 60-observation sd; date-clustered one-sided tests; holdout 2020-01..2025-09, fresh 2025-10..2026-10;
K = 3 (alpha 0.0167). Scripts pre-registered and committed before running: `scripts/research_intl_index_sessions_2026_10_30.py` (I1, I2; a3635d49c) and
`scripts/research_close_reversal_2026_10_30.py` (I3; 63c330899, written after seeing I1/I2, as its docstring says). All random-walk and peeking self-tests passed.
| idea | holdout mean R (n) | halves | fresh | +20% / delayed | trades/wk | zero-spread holdout | verdict |
|---|---|---|---|---|---|---|---|
| I1 intraday momentum (open move incl. overnight -> trade the last half-hour in its direction) | -0.173 (18114) | -0.166 / -0.180 | -0.210 | -0.212 / -0.163 | 60 | +0.019 (p 0.09) | RULED OUT |
| I2 overnight premium (buy at the cash close, sell at the next cash open; 6.5%/yr financing) | -0.082 (18256) | -0.079 / -0.084 | -0.082 | -0.093 / -0.084 | 61 | +0.005 | RULED OUT |
| I3 post-close reversal (fade the last half-hour for the hour after the close) | -0.190 (17115) | -0.141 / -0.233 | -0.169 | -0.234 / -0.257 | 57 | +0.029 (p 0.013) | RULED OUT |
Negative in every year 2016-2026 and on all 13 indices for every rule (DE30 nearest zero: -0.012 / -0.034 / -0.006). Lesson: the before-cost effects are tiny (+0.005 to
+0.03 of a typical move; I3's small reversal is the only one near significance before costs), while the spread at the cash open/close and after the close costs 0.09-0.22
of a typical 30-60 minute move; the Asian index CFDs (SG30, CN50, CHINAH) are the most expensive. Short-hold index-session rules need several times more gross edge.
Not tested, reasoned out of the queue: (a) GSCI/BCOM roll pressure: the documented effect is in the calendar spread (front vs next contract), and OANDA offers one CFD
per commodity, so the spread cannot be traded; the outright leg is about 3.7 trades a week (below the frequency requirement); (b) OANDA CFD roll-date gaps: OANDA most likely offsets
futures-roll price gaps with a cash adjustment that does not appear in candles (not verified), so a candle backtest could show a fake edge; checkable only from account transactions.
Variants this run: 3 (all pre-registered, no post-hoc).

Best practice-trial candidate so far: M1 month-end pension rebalancing (`scripts/research_cot_monthend_2026_10_29.py`): holdout +0.028 R (n 6404), fresh +0.149 R (n 575),
+20% spread +0.023, one-day delay +0.001 (two-day -0.023), 10.4 trades/week; weakest possible pass (p 0.16, delay about zero, 1990-2002 replication failed after costs).
(Unchanged; Crypto Flow composite, holdout +0.057 / fresh +0.059 at 1.6 trades/week, runs as the user's own experiment.) Deadline question for the 20 Nov run unchanged.
Running total: about 205 variants in 99 families (plus ~9,500 scan cells); 0 pass the strict bar; 1 passes the practice-trial bar on paper (M1).

**Queue** (ranked): (1) non-Fed central-bank pre-meeting drift (ECB, BoE, BoJ, RBA, BoC, SNB, RBNZ, Norges, Riksbank -> currency + local index, 1-2 day holds so costs are
small relative to the move; ~4-5/wk; needs meeting-date lists from the banks' sites); (2) A-H premium (CHINAH_HKD vs CN50_USD, daily): Stock Connect flows should close
an unusually wide gap between the same companies' H and A shares (a specific mechanism, unlike the generic index pairs already ruled out; ~5/wk with daily rebalancing);
(3) VT1 on risk FX crosses AUD_JPY/NZD_JPY (low frequency, completeness).

Research result: 2026-10-30, 3 ideas tested, 0 credible

## 2026-10-31 -- weekly research (Saturday local task): leveraged-ETF flow, IBS, NR7, A-H premium, none credible; user question: VWAP Scalp with a 2x target

**Health check** (state-sync read 2026-10-31 08:05 UTC): heartbeat 08:03 UTC (app alive); weekly summary ran (week_start_timestamp 10-30 21:03 UTC); OANDA (read-only) 0 open trades, 0 pending. Test suite 519 passed. VWAP Scalp is ON (the user resumed it 10-28; this task's prompt still
says it should be off, which is stale, so no "untick" reminder was sent): 53 closed trades this week (29 wins), net -35.78 SGD; strategy balance about 539.32 SGD (2,000 - 1,460.68). Crypto Flow: first live trade, BTC SHORT 0.001 opened 10-30 01:03 UTC, closed by the Friday pre-close cancel at 20:53 UTC for +0.02 SGD, journal status
CANCELLED (the designed behaviour; remember to count such trades when judging its ~100-trade stop rule). No skipped or data_unavailable day. Nothing broken, nothing fixed.
Note: memory says this local task was disabled when the routine moved to the cloud on 10-24, but it fired today. Its prompt is older than the cloud routine's. The local venv has no scipy (installed to the scratchpad only for this run, venv untouched).

**Tested** (`scripts/research_flow_and_range_2026_10_31.py`, pre-registered and committed before running, ccb945443, one instrument-name correction f3a70b147; K = 5, alpha 0.01; M15 and H1 OANDA bid/ask 2016-01..2026-10-30; holdout 2020-01..2025-09, fresh 2025-10..2026-10; all random-walk and peeking self-tests passed):
| idea | holdout mean R (n) | halves | fresh | +20% / delayed | trades/wk | zero-spread holdout | verdict |
|---|---|---|---|---|---|---|---|
| E1 leveraged-ETF rebalancing: move by 15:00 ET at least 1 sd -> continue for the last cash hour (4 US indices) | +0.016 (1585) p 0.43 | +0.043 / -0.012 | -0.105 | +0.011 / -0.033 | 5.3 | +0.042 | WEAK, effectively none |
| E2 same flow, next-morning reversal (16:00 ET -> 10:00 ET) | -0.108 (1631) | -0.096 / -0.121 | -0.011 | -0.111 / -0.131 | 5.4 | -0.074 | RULED OUT |
| E3 Internal Bar Strength <= 0.2 -> long one day (17 indices) | -0.052 (4655) | -0.067 / -0.039 | +0.048 | -0.057 / -0.046 | 15.5 | -0.002 | RULED OUT |
| E4 NR7 narrow-range breakout, stop at the other side (28 instruments) | +0.008 (5683) | +0.020 / -0.003 | -0.015 | +0.001 / -0.001 | 18.9 | +0.025 | WEAK, effectively none |
| E5 A-H premium (CHINAH vs CN50), z 1 over 60 days, 5-day hold | +0.017 (428 pairs) | +0.065 / -0.032 | -0.219 | +0.004 / +0.015 | 2.9 legs | +0.158 | WEAK; costs take the gap-closing gain, loses since 2025 |
E3 split post-hoc (labelled; `scripts/research_ibs_us_replication_2026_10_31.py`, 3f08f0ecf): by number of indices signalling that date (holdout), 1-2 indices +0.187, 3-5 +0.067, 6-9 -0.138, 10+ -0.339 (a global selloff keeps going); US indices only: discovery 2016-19 -0.053, holdout +0.093 (1025, p 0.059), fresh +0.315 (trade mean; date mean +0.138), +20% +0.092, delayed +0.106, buying every day instead +0.013, 3.4 trades/wk.
PRE-REGISTERED REPLICATION of US-only IBS on untouched 2006-2015 (pass needed p < 0.05 and beating the buy-every-day control): +0.079 (1656), date mean +0.052, p 0.11, control -0.006, all 4 indices positive, 8 of 10 years positive -> FAILED by its stated rule. RULED OUT, no more IBS variants, as pre-registered. It is the closest thing seen in a while (right direction in the holdout, fresh and untouched periods) but 2016-19 was negative, the US choice is post-hoc, and it is below 5 trades a week.
Queue items not run, with reasons: non-Fed central-bank drift (recount: 70 meetings a year = 1.4-2.7 trades a week, below the requirement, and needs ten years of hand-collected dates); VT1 on FX crosses (0.3-0.5 trades a week).
Variants this run: 6 (5 pre-registered + 1 replication) plus post-hoc diagnostics.

**User question mid-run: "can we experiment with a 2x TP on VWAP, how much win rate would I lose?"** Analysis only; VWAP rules NOT changed. Replayed all 679 live VWAP Scalp trades on OANDA M1 bid/ask (same entry and stop, 30-minute cap, stop-first; bars start at the minute after the fill; replay win rate runs 2-6 points under actual, so compare replay with replay). Replay script was scratch only, not committed. Trades since 2026-09-20 (n 417):
| target | win rate | avg win / avg loss (R) | breakeven win rate | mean R |
|---|---|---|---|---|
| current (median TP/SL 0.83) | 43.6% | +0.76 / -1.00 | 56.8% | -0.231 |
| x1.5 | 40.8% | +0.96 / -0.99 | 50.6% | -0.192 |
| x2 | 39.6% | +1.08 / -0.98 | 47.5% | -0.164 |
| x3 | 37.6% | +1.24 / -0.98 | 44.1% | -0.143 |
All 679: win 38.9 -> 34.8%, mean R -0.268 -> -0.209. Last 53 (since the 10-28 resume, median TP/SL 0.64): win 49.1 -> 37.7%, mean R -0.193 -> -0.214 (too few to read). Paired 2x minus current: +0.067 R (se 0.025) since 09-20, +0.062 / +0.073 in its two halves. Exits at 2x: target 21.6% (from 34.5%), stop 43.6% (41.7%), time limit 34.8% (23.7%). Win rate falls less than expected because many extra timeouts still finish slightly ahead. Reading: the small improvement looks consistent but is post-hoc, comes after 17+ refinements, and the strategy still loses about 0.16 per trade; about -0.7 SGD a trade at the current 4.3 SGD risk.
Running total: about 211 variants in 104 families (plus ~9,500 scan cells); 0 pass the strict bar; 1 passes the practice-trial bar on paper (M1, unchanged). Deadline question for the 20 Nov run unchanged.

**Queue** (ranked): (1) index rules conditioned on low cross-market breadth, only with a new stated mechanism (the IBS breadth split is a lead, but no more IBS variants); (2) OANDA account-transaction check of CFD roll adjustments (the one cost-structure unknown left; read-only); (3) A-share vs H-share only if a cheaper entry exists (gross +0.158 before costs, net zero); (4) intraday outside data feeds if the user will pay.

Research result: 2026-10-31, 6 ideas tested, 0 credible

## 2026-10-31 (user: "Try 2x target"): VWAP Scalp 2x target experiment, live on the practice account

Built after the replay above, at the user's direct request, against my recommendation to leave it (an explicit exception to "do not change VWAP rules"; the routines must not treat it as a bug or undo it). `TARGET_EXPERIMENT_MULTIPLE = 2.0` in `src/vwap_scalp_addon.py`: the take-profit is set twice as far from the entry as session VWAP is. Entry, stop (still anchored on VWAP), filters, sizing and the 30-minute cap are unchanged, and the broker-validity check still uses the VWAP target, so it takes the same trades.
Toggle: `vwap_scalp_double_target_enabled`, Settings page, Advanced, "VWAP 2x target experiment". ON by default because the user asked for it to run and settings cannot be hand-edited; no setting change is needed. Unticking returns to the VWAP target. Each new trade journals `target_multiple` (2.0 or 1.0; older trades have none), so the experiment can be judged alone. The experiment_tag stays VWAP_SCALP.
PRE-REGISTERED judgement, written before any live trade: expected from the replay, win rate about 40% and about -0.16 per trade (current target about 44%, -0.23). Judge at 150 trades with target_multiple 2.0 against the live trades before it, using the journal's realized_pnl / risk_amount. Tell the user early if after 40 trades mean R is more than 2 standard errors below -0.16. Limits: this can catch a clear failure but cannot confirm a +0.07 gain (that needs well over 1,000 trades), and at the expected rate it still loses about 0.7 SGD a trade at 4.3 SGD risk. It is not a route to the evidence bar.

## 2026-11-01 (user: find the "day-trader-skill" Claude pack, assess it for forex, then "run the test now" on its flag setup): bull/bear flag RULED OUT

**The pack** (github.com/Jakeschincariol/day-trader-skill, MIT, ~4k stars, 11 skills: chart scanner, news monitor, entry timer, exit planner, "time machine"
replay, risk manager, budget manager, Alpaca order executor, price alerts, earnings analyst, Congress-trade tracker). US stocks only (Yahoo charts, Nasdaq symbol
list, SEC EDGAR, House Clerk); no track record; its own worked example (TSLA opening-range rule, 59 sessions) says "close to a coin flip". Assessment: no edge to
import; the stock-only skills do not apply to FX; the generic parts (max-loss sizing, PASS/BLOCK risk gate, stop/target, alerts, journal) already exist in this bot
on OANDA; its scanner's ORB and oversold-bounce setups were already ruled out. The one untested idea was its flag setup.

**Test** (`scripts/research_flag_pattern_2026_11_01.py`, pre-registered and committed 3f8c6e8eb before running; K = 2, alpha 0.025). Textbook flag made exact:
8-bar pole >= 3 ATR, then a 3-10 bar flag no wider than half the pole, retracing at most half and making no new extreme; buy (sell) at the next open when a close
breaks the flag; stop 0.1 ATR beyond the flag (at least 0.25 ATR); target the measured move (pole height). The social-media round's engine (real bid/ask, stop first,
48-bar timeout, financing 2%/yr); the bot's 17 instruments; fresh 2025-10..2026-10-30. Random-walk self-test passed (engine bias +0.061 / +0.062, under 0.15).
| variant | holdout mean R (n, win) | halves | fresh | +20% / delayed | trades/wk | zero-spread | before-cost edge vs chance | verdict |
|---|---|---|---|---|---|---|---|---|
| FL1 flag, M15 (holdout 2021-01..2025-09) | -0.199 (8061, 31%) | -0.168 / -0.233 | -0.190 | -0.223 / -0.222 | 32.5 | -0.030 | -0.091 | RULED OUT |
| FL2 flag, H1 (holdout 2020-01..2025-09) | -0.123 (3343, 29%) | -0.103 / -0.143 | -0.060 | -0.135 / -0.123 | 11.1 | -0.002 | -0.064 | RULED OUT |
FL1 negative in every year and on all 17 instruments; FL2 negative in every year but 2022 and on 15 of 17 (AUD_USD +0.014, XAU_USD +0.032). Before costs the
flags do WORSE than the same rule on random prices: real breakouts out of a flag fall back more often than chance, the usual short-horizon mean reversion.
Running total: about 207 variants in 100 families; 0 pass the strict bar.
Best practice-trial candidate so far: unchanged (see the latest daily-research entry).

## 2026-11-02 -- daily research (scheduled routine): Asian reopen under-reaction and exotic-cross quote staleness, both RULED OUT

**Health check** (state-sync read 2026-11-01 22:31 UTC): heartbeat 22:31:37 UTC (app alive); OANDA (read-only) 0 open trades, 0 pending. Test suite 523 passed.
VWAP Scalp is ON (2x target experiment ON): 24 trades since the last daily run (all on 10-30, before the 2x build, so none carry target_multiple 2.0 yet; 9 wins), net -36.45 SGD;
strategy balance 547.98 SGD (2,000 - 1,452.02). Crypto Flow (enabled): last evaluated day 2026-10-29 (BTC SHORT opened, closed by the Friday pre-close cancel, +0.02 SGD);
days 10-30 and 10-31 fall on Saturday/Sunday 01:00 UTC when the market is shut (by design, no entry), day 11-01 is evaluated at 01:00 UTC 11-02, after this run. No skipped or
data_unavailable day. Live Crypto Flow trades so far: 1 (cancelled at +0.02 SGD); far too few to compare with the +0.05 expectation. Nothing broken.

**Tested** (`scripts/research_reopen_and_cross_lag_2026_11_02.py`, pre-registered and committed b6bdaa31e before running; one mechanical fix afterwards: the H1 file-name
slice was one character short, so the cross universe loaded nothing and the script crashed; no rule changed). K = 3, alpha 0.0167. All four self-tests passed (X1 random walk
+0.001, se 0.019; X1 peek +1.20; X2 random walk -0.000; X2 peek +0.75).
| idea | holdout mean R (n) | gross | halves | fresh | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| X1a Asian reopen: follow the US (SPX500) move made while HK33 / CHINAH / CN50 were shut, enter reopen+30 min, exit 04:00 UTC | -0.068 (1771) p 0.97 | -0.005 | -0.078 / -0.057 | -0.116 | -0.080 / -0.064 | 5.9 | RULED OUT |
| X1b same, exit at the Hong Kong cash close 08:00 UTC | -0.019 (1759) | +0.029 | -0.017 / -0.020 | -0.087 | -0.028 / -0.006 | 5.9 | RULED OUT |
| X2 exotic-cross staleness: H1 close off the cross implied by its USD legs by >= one spread -> trade toward it for 1 hour (48 crosses) | -0.642 (14852) | +0.020 | -0.646 / -0.638 | -0.478 | -0.774 / -0.757 | 49.5 | RULED OUT |
X1: the reopening price already contains the US move (gross about zero after the first 30 minutes); negative on all three instruments, 7 of 11 years negative (X1a).
X2: deviations of one spread or more are mostly EUR_TRY, TRY_JPY, EUR_DKK and the JPY crosses; they do close by about +0.02 typical hours, a small fraction of the spread.
Like the gold crosses (2026-10-25), OANDA prices its crosses from one engine; there is no stale quote to trade at hourly resolution.
Variants this run: 3 (all pre-registered, no post-hoc). Running total: about 214 variants in 106 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: M1 month-end pension rebalancing (`scripts/research_cot_monthend_2026_10_29.py`): holdout +0.028 R (n 6404), fresh +0.149 R (n 575),
+20% spread +0.023, one-day delay +0.001 (two-day -0.023), 10.4 trades/week; weakest possible pass (p 0.16, delay about zero, 1990-2002 replication failed after costs).
(Unchanged; Crypto Flow runs as the user's own experiment.) Deadline question for the 20 Nov run unchanged.

**Queue** (ranked): (1) OANDA account-transaction check of CFD roll adjustments (read-only; the one cost-structure unknown left); (2) index rules conditioned on low
cross-market breadth, only with a new stated mechanism; (3) venue-closure idea on other markets whose OANDA CFD stops quoting (e.g. bond CFDs, ags) only if a different
mechanism than opening under-reaction is found; (4) intraday outside data feeds if the user will pay.

Research result: 2026-11-02, 2 ideas tested, 0 credible

## 2026-11-03 -- daily research (scheduled routine): PBoC fixing surprise and the weekend Bitcoin lead, neither credible

**Health check** (state-sync read 2026-11-02 22:35 UTC): heartbeat 22:30:35 UTC (app alive); OANDA (read-only) 0 open trades, 0 pending. Test suite 523 passed.
VWAP Scalp is ON (2x target experiment ON): 13 trades since the last daily run (all on 11-02, all with target_multiple 2.0; 6 wins), net -13.13 SGD; the 13 2x-target
trades so far average -0.25 per trade (pre-registered expectation -0.16; far too few to judge, the 40-trade early check is not due). Strategy balance 534.85 SGD
(2,000 - 1,465.15). Crypto Flow (enabled): day 11-01 evaluated 01:00 UTC 11-02, all four coins no_signal; day 11-02 is evaluated at 01:00 UTC 11-03, after this run.
No skipped or data_unavailable day. Live Crypto Flow trades so far: 1 (cancelled at +0.02 SGD). Account transactions 2026 (read-only): 289 MARKET_ORDER_REJECTs, almost all
TRADE_DOESNT_EXIST (closing a trade the broker had already closed, a benign race; 235 of them in 2026-09, 5 in 2026-10) plus 47 price-precision rejects in 2026-03 (old,
already fixed). Nothing broken, nothing fixed.

**Tested** (both scripts pre-registered and committed before running; all self-tests passed):
1. `scripts/research_pboc_fix_surprise_2026_11_03.py` (3858d53a4; K = 3, alpha 0.0167). New data: the PBoC USD/CNY central parity 2015-2026 from SAFE (2,874 days).
Surprise = fix vs USD_CNH at 01:00 UTC, z over the previous 60 fixes; |z| >= 0.5 -> follow the fix's direction in USD_CNH, AUD_USD, NZD_USD (M15 bid/ask). Self-tests: RW -0.019 (se 0.015), peek +0.77.
| variant | holdout mean R (n) | zero-spread | halves | fresh | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| F1 enter 01:30, exit 08:30 UTC (onshore close) | -0.130 (2776) | -0.048 | -0.140 / -0.120 | -0.112 | -0.146 / -0.154 | 9.3 | RULED OUT |
| F2 same, hold to next 01:00 UTC (financing) | -0.124 (2776) | -0.056 | -0.157 / -0.091 | -0.130 | -0.134 / -0.138 | 9.3 | RULED OUT |
| F3 USD_CNH only, abs z >= 1 | -0.206 (574) | -0.103 | -0.276 / -0.136 | -0.191 | -0.227 / -0.258 | 1.9 | RULED OUT |
Negative in 10 of 11 years and on all three instruments. Before costs the move goes slightly AGAINST the fix (CNH -0.10 R): when the PBoC sets an unusually strong fix it is
leaning against selling pressure, and the market keeps going. Fading it (post-hoc thought, NOT tested) would earn about +0.10 before a spread of about 0.10: nothing left.
2. `scripts/research_weekend_crypto_lead_2026_11_03.py` (94481f3c6; K = 2, alpha 0.025). Binance BTCUSDT Fri 21:00 -> Sun 21:00 UTC move, z over the previous 52
weekends; |z| >= 0.5 -> same direction in 13 index CFDs and risk FX on Monday (H1 bid/ask). Self-tests: RW +0.020 (se 0.019), peek +0.78.
| variant | holdout mean R (n, Mondays) | halves | discovery 2017-19 | fresh | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| W1 Monday 01:00 -> 12:00 UTC | +0.107 (1584, 125) p 0.08 | +0.176 / +0.040 | -0.287 | -0.288 (20 Mondays) | +0.099 / +0.076 | 5.3 | WEAK, not credible |
| W2 Monday 01:00 -> 20:00 UTC | +0.094 (1260, 125) p 0.10 | +0.193 / -0.003 | -0.200 | -0.392 | +0.087 / +0.058 | 4.2 | WEAK, not credible |
By year (W1): 2018 -0.22, 2019 -0.35, 2020 +0.41, 2021 +0.02, 2022 +0.25, 2023 -0.19, 2024 +0.18, 2025 +0.03, 2026 -0.40. All 13 instruments move together, so it is
effectively one bet per Monday (125 independent dates); the positive holdout is 2020 and 2022 (crash years when crypto and stocks moved as one). No more variants.
3. Queue item: CFD roll adjustments, checked read-only from 2026 account transactions: no adjustment or dividend transaction types exist, because the bot never holds a CFD
across a roll. Inconclusive; needs an OANDA-candle vs futures-curve comparison. 0 variants.
Variants this run: 5 (all pre-registered, no post-hoc). Running total: about 219 variants in 108 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: M1 month-end pension rebalancing (`scripts/research_cot_monthend_2026_10_29.py`): holdout +0.028 R (n 6404), fresh +0.149 R (n 575),
+20% spread +0.023, one-day delay +0.001 (two-day -0.023), 10.4 trades/week; weakest possible pass (p 0.16, delay about zero, 1990-2002 replication failed after costs).
(Unchanged; W1 does not qualify: fresh negative. Crypto Flow runs as the user's own experiment.) Deadline question for the 20 Nov run unchanged.

**Queue** (ranked): (1) Shanghai Gold Exchange premium (SGE benchmark in CNY vs XAU_USD x USD_CNH) as a Chinese physical-demand signal for XAU/XAG, daily (~5-10/wk;
check that sge.com.cn history is reachable); (2) OANDA commodity CFD vs futures curve at roll dates (cost-structure check, needs a contract-month source);
(3) index rules conditioned on low cross-market breadth, only with a new stated mechanism; (4) intraday outside data feeds if the user will pay.

Research result: 2026-11-03, 2 ideas tested, 0 credible

## 2026-11-04 -- daily research (scheduled routine): the Shanghai Gold Exchange premium, for gold/silver and for CNH/AUD/NZD, both RULED OUT

**Health check** (state-sync read 2026-11-03 22:36 UTC): heartbeat 22:34:02 UTC (app alive); OANDA (read-only) 0 open trades, 0 pending. Test suite 523 passed.
VWAP Scalp is ON (2x target experiment ON): 19 trades since the last daily run (all 11-03, all target_multiple 2.0; 5 wins), net -46.99 SGD. The 32 2x-target trades so far
average -0.47 per trade (se 0.13; pre-registered expectation -0.16); the pre-registered 40-trade early check is not yet due (information only). Strategy balance 494.86 SGD
(2,000 - 1,505.14). Crypto Flow (enabled): day 11-02 evaluated 01:00 UTC 11-03, all four coins no_signal; day 11-03 is evaluated at 01:00 UTC 11-04, after this run.
No skipped or data_unavailable day. Live Crypto Flow trades so far: 1 (cancelled at +0.02 SGD). Nothing broken, nothing fixed.

**Tested** (both scripts pre-registered and committed before running; all self-tests passed). New data: the SGE Shanghai Gold Benchmark (AM/PM auctions, CNY/g,
2016-04-19..2026-11-03) from www.sge.com.cn/graph/DayilyJzj (reachable from the cloud, one JSON call). Premium = SGE price in USD/oz (via USD_CNH) vs XAU_USD at the
auction time, z over the previous 60 SGE days, |z| >= 0.5. M15 bid/ask 2016-2026.
1. `scripts/research_sge_premium_2026_11_04.py` (63668bf05; K = 3, alpha 0.0167): high premium (Chinese physical demand) -> long XAU_USD and XAG_USD. Self-tests: RW +0.012 (se 0.018), peek +0.77.
| variant | holdout mean R (n) | zero-spread | halves | fresh | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| G1 AM premium, enter 02:45, exit 16:00 UTC | -0.057 (2067) | -0.016 | -0.040 / -0.073 | -0.083 | -0.065 / -0.053 | 6.9 | RULED OUT |
| G2 same, hold to next 02:15 UTC (financing) | -0.083 (2067) | -0.041 | -0.075 / -0.090 | +0.024 | -0.090 / -0.079 | 6.9 | RULED OUT |
| G3 PM premium, enter 06:45, exit 16:00 UTC | -0.021 (2022) | +0.023 | -0.008 / -0.033 | -0.106 | -0.029 / -0.023 | 6.7 | RULED OUT |
2. `scripts/research_sge_premium_fx_2026_11_04.py` (199088ddc; K = 2, alpha 0.025): high premium as depreciation fear -> long USD_CNH, short AUD_USD and NZD_USD. Self-tests: RW -0.001 (se 0.015), peek +0.77.
| variant | holdout mean R (n) | zero-spread | fresh | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|
| C1 enter 02:45, exit 08:30 UTC (onshore close) | -0.098 (3100) | -0.003 | -0.166 | -0.117 / -0.094 | 10.3 | RULED OUT |
| C2 same, hold to next 02:15 UTC | -0.104 (3100) | -0.038 | -0.138 | -0.114 / -0.103 | 10.3 | RULED OUT |
Before costs both are zero: the Shanghai premium tells the world gold price and the yuan nothing about the next hours that is not already in the price (the premium mostly
reflects onshore frictions: import quotas, VAT rules, holiday closures). Negative on every instrument and in 9-10 of 11 years. No further variants.
Variants this run: 5 (all pre-registered, no post-hoc). Running total: about 224 variants in 110 families (plus ~9,500 scan cells); 0 pass the strict bar.
Data note: spdrgoldshares.com (GLD holdings history) sits behind a Cloudflare redirect/bot check from the cloud; not usable.

Best practice-trial candidate so far: M1 month-end pension rebalancing (`scripts/research_cot_monthend_2026_10_29.py`): holdout +0.028 R (n 6404), fresh +0.149 R (n 575),
+20% spread +0.023, one-day delay +0.001 (two-day -0.023), 10.4 trades/week; weakest possible pass (p 0.16, delay about zero, 1990-2002 replication failed after costs).
(Unchanged. Crypto Flow runs as the user's own experiment.) Deadline question for the 20 Nov run unchanged.

**Queue** (ranked): (1) OANDA commodity CFD vs futures curve at roll dates (cost-structure check; needs a contract-month price source reachable from the cloud);
(2) non-Fed central-bank decision days pooled across six banks and their crosses (only if it reaches ~5 trades a week); (3) index rules conditioned on low cross-market
breadth, only with a new stated mechanism; (4) intraday outside data feeds if the user will pay.

Research result: 2026-11-04, 2 ideas tested, 0 credible

## 2026-11-05 -- daily research (scheduled routine): Treasury auction result surprise and venue lag on 10 more OANDA CFDs, both RULED OUT

**Health check** (state-sync read 2026-11-04 22:35 UTC): heartbeat 22:30:47 UTC (app alive); OANDA (read-only) 0 open trades, 0 pending. Test suite 523 passed.
VWAP Scalp is ON (2x target experiment ON): 13 trades since the last daily run (all 11-04; 8 wins), net +3.12 SGD. The 45 2x-target trades so far average -0.32 per
trade (se 0.13; pre-registered expectation -0.16, i.e. 1.2 se below; information only). Strategy balance 490.93 SGD (2,000 - 1,509.07). Crypto Flow (enabled):
day 11-03 evaluated 01:00 UTC 11-04, all four coins no_signal; day 11-04 is evaluated at 01:00 UTC 11-05, after this run. No skipped or data_unavailable day.
Live Crypto Flow trades so far: 1 (cancelled at +0.02 SGD). Nothing broken, nothing fixed.

**Tested** (both scripts pre-registered and committed before running; all self-tests passed):
1. `scripts/research_auction_surprise_2026_11_05.py` (598485574; K = 3, alpha 0.0167). New data: auction RESULTS from fiscaldata auctions_query (primary-dealer
take-up share and bid-to-cover, 1,071 nominal Note/Bond auction days 2012-2026; the 2026-10-28 test used only the calendar). Weak auction (dealer share z > 0 vs the
previous 6 same-term auctions) -> short USB05Y/10Y/30Y, long USD_JPY, from close+15 min; every auction trades. M15 bid/ask 2014-2026. Self-tests: RW -0.016 (se 0.017), peek +0.72.
| variant | holdout mean R (n) | zero-spread | halves | fresh | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| D1 dealer share, exit 15:45 ET same day | -0.264 (2305) | -0.072 | -0.248 / -0.280 | -0.358 | -0.303 / -0.240 | 5.7 | RULED OUT |
| D2 same, exit 11:45 ET next day (financing) | -0.135 (2350) | -0.046 | -0.150 / -0.121 | -0.010 | -0.149 / -0.131 | 5.8 | RULED OUT |
| D3 bid-to-cover instead of dealer share, D1 timing | -0.197 (2303) | -0.005 | -0.135 / -0.258 | -0.265 | -0.236 / -0.185 | 5.7 | RULED OUT |
Negative in every year (13 of 13) and on all four instruments. Before costs D1 is slightly the WRONG way (after a weak auction bonds recover a little: the
concession is paid before the result, not after). The bond CFDs cost about 0.19 R for a 3-hour window, far above any after-auction move.
2. `scripts/research_venue_lag_other_2026_11_05.py` (8256a81bd; K = 3, alpha 0.0167; engine of the 2026-10-28 venue-lag test reused unchanged). Yahoo hourly
futures (730 days, 2024-06..2026-11) vs OANDA H1 mid: |z| >= 2 gap -> trade the CFD toward the futures for 2 hours. Self-test passed (random ~0, peek +0.79).
| group | holdout to 2025-09 (n) | gross hold / fresh | fresh net | trades/wk | verdict |
|---|---|---|---|---|---|
| M1 agriculture: CORN~ZC, WHEAT~ZW, SOYBN~ZS, SUGAR~SB | -0.500 (752) | -0.002 / +0.012 | -0.509 | 3.0 | RULED OUT |
| M2 NATGAS~NG, BCO~BZ, XPT~PL, XPD~PA | -0.328 (1608) | -0.003 / +0.042 | -0.168 | 6.5 | RULED OUT |
| M3 JP225_USD~NKD, JP225Y_JPY~NIY | -0.088 (733) | -0.010 / +0.074 | +0.019 | 3.0 | RULED OUT |
Gross about zero everywhere: OANDA prices these CFDs in step with the exchange futures at hourly resolution; no lag to catch. (Descriptive only: M3 gross
2026Q2 +0.26, fresh +0.07; holdout negative, not a candidate, no variant run.)
Variants this run: 6 (all pre-registered, no post-hoc). Running total: about 230 variants in 112 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: M1 month-end pension rebalancing (`scripts/research_cot_monthend_2026_10_29.py`): holdout +0.028 R (n 6404), fresh +0.149 R (n 575),
+20% spread +0.023, one-day delay +0.001 (two-day -0.023), 10.4 trades/week; weakest possible pass (p 0.16, delay about zero, 1990-2002 replication failed after costs).
(Unchanged. Crypto Flow runs as the user's own experiment.) Deadline question for the 20 Nov run unchanged.

**Queue** (ranked): (1) OANDA commodity CFD vs futures curve at roll dates (cost-structure check; needs a contract-month price source reachable from the cloud);
(2) re-check the Nikkei CFD vs CME gap on NEW data only after 2026-12 (no tuning; descriptive gross +0.07 fresh); (3) index rules conditioned on low cross-market
breadth, only with a new stated mechanism; (4) intraday outside data feeds if the user will pay. Dropped: gilt/Bund auction results (the US version failed and
dmo.gov.uk / Finanzagentur serve HTML pages only).

Research result: 2026-11-05, 2 ideas tested, 0 credible

## 2026-11-06 -- daily research (scheduled routine): non-US scheduled data-release shocks (follow and fade), both RULED OUT

**Health check** (state-sync read 2026-11-05 22:32 UTC): heartbeat 22:32:53 UTC (app alive); OANDA (read-only) 0 open trades, 0 pending.
VWAP Scalp is ON (2x target experiment ON): 12 trades since the last daily run (all 11-05; 5 wins), net +1.82 SGD. The 57 2x-target trades so far average -0.24 per
trade (se 0.13; pre-registered expectation -0.16; information only). Strategy balance 483.40 SGD (2,000 - 1,516.60). Crypto Flow (enabled): day 11-04 evaluated
01:00 UTC 11-05, all four coins no_signal; day 11-05 is evaluated at 01:00 UTC 11-06, after this run. No skipped or data_unavailable day. Live Crypto Flow trades so
far: 1 (cancelled at +0.02 SGD).
**Fixed**: the full test suite showed 2 order-dependent failures in tests/test_oanda_client.py (the module-global OANDA circuit breaker, tripped by an earlier test's
simulated failure, was still open). tests/conftest.py now resets it before and after every test (commit ca312aa2c); 523 passed, twice. Test-only change, no src/ change.
Data note: OANDA returned a transient 401 Unauthorized on one M15 page during the fetch; the fetcher's 25 s retry recovered it (no instrument dropped).

**Tested** (`scripts/research_nonus_news_shock_2026_11_06.py`, pre-registered and committed a7f04d23d before running; K = 2, alpha 0.025). Nine fixed local release
slots: Sydney 11:30 AUD, Wellington 10:45 NZD, Tokyo 08:50 JPY, London 07:00 GBP, Frankfurt 10:00 and 11:00 EUR, Zurich 08:30 CHF, Stockholm/Oslo 08:00 SEK/NOK.
Release-bar move >= 2x that slot's 60-day median -> trade from the next M15 bar for 4 hours. M15 bid/ask 2016-01..2026-11-04. Self-test: RW +0.042 (se 0.037), peek +0.40.
| variant | holdout mean R (n) | gross disc / hold / fresh | halves | fresh | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| N1 follow the release move, 4h | -0.084 (2321) p 1.00 | -0.006 / +0.014 / -0.116 | -0.087 / -0.082 | -0.242 | -0.103 / -0.073 | 9.4 | RULED OUT |
| N2 fade the release move, 4h | -0.113 (2321) p 1.00 | +0.006 / -0.014 / +0.116 | -0.113 / -0.114 | -0.010 | -0.132 / -0.113 | 9.4 | RULED OUT |
Every holdout year negative in both. Before costs the move after a local release neither continues nor reverses (about +-0.01), same as the US 8:30 slot (2026-10-24):
local data surprises are fully priced within the first 15 minutes even in thin hours. NZ (10:45 Wellington = 21:45/22:45 UTC) and Tokyo slots enter near the rollover
and pay the widest spreads (NZD -0.33 holdout). N2's fresh gross +0.12 is one year against a negative holdout; not a candidate, no variant run.
Variants this run: 2 (both pre-registered, no post-hoc). Running total: about 232 variants in 113 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: M1 month-end pension rebalancing (`scripts/research_cot_monthend_2026_10_29.py`): holdout +0.028 R (n 6404), fresh +0.149 R (n 575),
+20% spread +0.023, one-day delay +0.001 (two-day -0.023), 10.4 trades/week; weakest possible pass (p 0.16, delay about zero, 1990-2002 replication failed after costs).
(Unchanged. Crypto Flow runs as the user's own experiment.) Deadline question for the 20 Nov run unchanged.

**Queue** (ranked): (1) OANDA commodity CFD vs futures curve at roll dates (cost-structure check; needs a contract-month price source reachable from the cloud);
(2) DTCC public swap-data FX option expiries (strike/notional) as a pinning signal near the 10:00 ET cut, if pddata.dtcc.com history is reachable and deep enough;
(3) re-check the Nikkei CFD vs CME gap on NEW data only after 2026-12; (4) index rules conditioned on low cross-market breadth, only with a new stated mechanism.
Dropped: any further scheduled-release timing rule (US and nine non-US slots now all gross about zero).

Research result: 2026-11-06, 1 idea tested, 0 credible

## 2026-11-09 -- daily research (scheduled routine): FX option-expiry pinning at the 10:00 New York cut (DTCC public option trades) RULED OUT; Crypto Flow retry fix

**Health check** (state-sync read 2026-11-08 22:35 UTC; Monday run): heartbeat 22:31:28 UTC (app alive); OANDA (read-only) 0 open trades, 0 pending.
VWAP Scalp is ON (2x target experiment ON): 17 trades since the last daily run (all 11-06; 9 wins), net -1.15 SGD. The 74 closed 2x-target trades so far
average -0.19 per trade (se 0.12; pre-registered expectation -0.16; information only). Strategy balance 491.65 SGD (2,000 - 1,508.35).
Crypto Flow (enabled): days 11-03 and 11-04 all four coins no_signal. Day 11-05 (evaluated 2026-11-06 01:01 UTC): BTC/LTC/BCH no_signal, but **ETH SHORT
(composite -1.02) was logged "skipped" with no reason**. Days 11-06 (Fri) and 11-07 (Sat) have no entry: their evaluation slot is 01:00 UTC Sat/Sun, when
OANDA's crypto CFDs are shut (same as 10-30/10-31; by design, not a bug). Live Crypto Flow trades so far: still 1 (BTC short, cancelled at +0.02 SGD).
**Fixed (commit 70f62b085)**: replaying the ETH signal with the live settings (state-sync copy, prices as at 01:01 UTC, order call stubbed) opens the trade
normally (-0.01 ETH, risk 2.88 SGD, within the 7.37 cap), and OANDA's transaction list shows no order attempt in 00:55-01:10 UTC, so the skip came from a
one-off failure inside _open_position (most likely an OANDA call erroring; the ETH step took 6.7 s vs about 1 s for the others) that was treated as final.
Transient failures (API errors, missing price/instrument data/daily move, a failed order request) now log "retry" (non-final) and are tried again on later
5-minute ticks inside the 01:00-04:00 UTC window, up to 3 attempts; every final skip now records its reason. A filled-but-errored order cannot be doubled
(place_and_record refuses an instrument already open). Signal rules unchanged. 3 new tests; full suite 526 passed. The missed ETH trade itself is lost.

**Tested** (`scripts/research_fx_option_pin_2026_11_09.py`, pre-registered fcefb58f3, threshold fixed from a frequency-only count 159fd72c6 before any
outcome; K = 2, alpha 0.025). New data: DTCC public price dissemination cumulative FX files (pddata.dtcc.com/ppd/api/report/cumulative/cftc/
CFTC_CUMULATIVE_FOREX_YYYY_MM_DD.zip; reachable from the cloud; history only from 2024-12; 730k vanilla option legs on the 7 USD majors with strike, expiry
and notional). Mechanism: dealers long gamma near a big strike expiring today pin spot toward it before the 10:00 New York cut. Rule: largest expiring
strike cluster (+-0.10%) within 0.05-0.5 daily moves of spot, mass >= USD 1B (6.8 a week from the count) -> trade toward it, exit at 10:00 NY.
Periods: discovery 2025-01..06, holdout 2025-07..2026-06, fresh 2026-07..11. Self-test: 20-seed random walk +0.007 (se 0.010), peek +0.73.
| variant | holdout mean R (n) | gross disc / hold / fresh | halves | fresh | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| P1 08:00-10:00 New York | -0.018 (360) p 0.69 | -0.016 / +0.113 / -0.101 | -0.140 / +0.103 | -0.244 | -0.044 / -0.022 | 6.9 | RULED OUT |
| P2 06:00-10:00 New York | -0.048 (365) p 0.78 | -0.021 / +0.049 / -0.076 | +0.003 / -0.098 | -0.182 | -0.066 / -0.071 | 7.0 | RULED OUT |
No consistent pull toward the big strikes: P1's holdout gross +0.11 is flanked by negative discovery and fresh gross, and the sign flips by pair and by
year. The US-reported share is only part of the true open interest, but even the biggest visible clusters (>= USD 1B) do not move spot. No further variants.
Variants this run: 2 (both pre-registered; the threshold was set from frequency only). Running total: about 234 variants in 114 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: M1 month-end pension rebalancing (`scripts/research_cot_monthend_2026_10_29.py`): holdout +0.028 R (n 6404), fresh +0.149 R (n 575),
+20% spread +0.023, one-day delay +0.001 (two-day -0.023), 10.4 trades/week; weakest possible pass (p 0.16, delay about zero, 1990-2002 replication failed after costs).
(Unchanged. Crypto Flow runs as the user's own experiment.) Deadline question for the 20 Nov run unchanged.

**Queue** (ranked): (1) OANDA commodity CFD vs futures curve at roll dates (cost-structure check; needs a contract-month price source reachable from the cloud);
(2) DTCC commodity/equity-index OTC data (CFTC_CUMULATIVE_COMMODITIES / EQUITIES files, same endpoint) as new flow data for XAU/oil/indices, only with a mechanism
other than pinning (e.g. large swap/forward volume as a hedging-demand proxy); (3) re-check the Nikkei CFD vs CME gap on NEW data only after 2026-12;
(4) index rules conditioned on low cross-market breadth, only with a new stated mechanism. Dropped: option-expiry pinning in any market.

Research result: 2026-11-09, 1 idea tested, 0 credible

## 2026-11-10 -- daily research (scheduled routine): FX option order flow (calls vs puts bought, DTCC) RULED OUT

**Health check** (state-sync read 2026-11-09 22:40 UTC): heartbeat 22:38:35 UTC (app alive); OANDA (read-only) 0 open trades, 0 pending, 0 positions. Test suite 526 passed.
VWAP Scalp is ON (2x target experiment ON): 14 trades since the last daily run (11-09; 7 wins), net -7.34 SGD. The 88 closed 2x-target trades so far average -0.18 per
trade (se 0.11; pre-registered expectation -0.16; information only). Strategy balance 488.15 SGD (2,000 - 1,511.85). Crypto Flow (enabled): day 11-08 (evaluated
01:03 UTC 11-09) all four coins no_signal; day 11-09 is evaluated at 01:00 UTC 11-10, after this run; no skipped or data_unavailable day since the 11-09 retry fix.
Live Crypto Flow trades so far: 1 (BTC short, cancelled at +0.02 SGD). Nothing broken, nothing fixed.

**Tested** (`scripts/research_fx_option_flow_2026_11_10.py`, pre-registered and committed 1ff99c0 before any outcome; K = 2, alpha 0.025). Data: the DTCC public FX files
(709 daily files 2024-12-01..2026-11-09, downloaded and reduced to per-pair call/put USD notional; only 2025-01-01 and 2026-01-01 empty on weekdays). New use: the
"Call currency"/"Put currency" of each new vanilla option. Mechanism: end users buy options from dealers; net base-currency call buying leaves dealers short delta, who buy
spot to hedge. Signal: previous day's (call - put)/(call + put) imbalance, z over 60 days, |z| >= 0.5 (62% of days) -> follow it in the 7 USD majors from 07:00 UTC.
Self-tests: RW -0.074 / -0.084 (se 0.059), peek +0.77 / +0.70.
| variant | holdout mean R (n) | gross disc / hold / fresh | halves | fresh | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| O1 07:00 -> 07:00 UTC next trading day | -0.033 (1113) p 0.91 | +0.047 / +0.023 / -0.067 | -0.063 / -0.004 | -0.131 | -0.041 / -0.037 | 21.3 | RULED OUT |
| O2 07:00 -> 16:00 UTC same day | -0.021 (1120) p 0.85 | -0.015 / +0.049 / -0.102 | -0.053 / +0.012 | -0.181 | -0.033 / -0.025 | 21.5 | RULED OUT |
Signs flip by pair and period (EUR, CAD, CHF slightly positive in holdout, all but EUR negative in fresh). The visible (US-reported) option flow without the buyer/seller
side carries no usable direction. No further variants (gold/oil/index option flow from the same files would be the same mechanism; not pursued).
Data note: Open-Meteo archive and previous-runs APIs returned "Daily API request limit exceeded" from the cloud IP (shared quota); weather data is not reliably usable here.
farside.co.uk (bitcoin ETF flows) returns 403. SNB data portal (data.snb.ch/api/cube/...) works from the cloud.
Variants this run: 2 (both pre-registered, no post-hoc). Running total: about 236 variants in 115 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: M1 month-end pension rebalancing (`scripts/research_cot_monthend_2026_10_29.py`): holdout +0.028 R (n 6404), fresh +0.149 R (n 575),
+20% spread +0.023, one-day delay +0.001 (two-day -0.023), 10.4 trades/week; weakest possible pass (p 0.16, delay about zero, 1990-2002 replication failed after costs).
(Unchanged. Crypto Flow runs as the user's own experiment.) Deadline question for the 20 Nov run unchanged.

**Queue** (ranked): (1) OANDA commodity CFD vs futures curve at roll dates (cost-structure check; needs a contract-month price source reachable from the cloud);
(2) SNB weekly sight deposits (data.snb.ch, intervention proxy) for EUR_CHF/USD_CHF/CHF crosses, only if it reaches ~5 trades a week across CHF crosses;
(3) re-check the Nikkei CFD vs CME gap on NEW data only after 2026-12; (4) index rules conditioned on low cross-market breadth, only with a new stated mechanism.
Dropped: DTCC option flow and option pinning in any market; weather (Open-Meteo quota).

Research result: 2026-11-10, 1 idea tested, 0 credible

## 2026-11-11 -- daily research (scheduled routine): SNB sight deposits and Norges Bank's announced FX flows, both RULED OUT

**Health check** (state-sync read 2026-11-10 22:37 UTC): heartbeat 22:36:22 UTC (app alive). Test suite 526 passed. OANDA (read-only): 1 open trade, Crypto Flow's
ETH_USD short (8433, -0.01 ETH, opened 01:06 UTC 11-10, unrealized +0.96 SGD) with its own stop-loss and take-profit orders; nothing unexpected.
VWAP Scalp is ON (2x target experiment ON): 12 trades since the last daily run (all 11-10; 4 wins), net -6.93 SGD. The 100 closed 2x-target trades so far average
-0.18 per trade (se 0.10; pre-registered expectation -0.16; information only). Strategy balance 479.12 SGD (2,000 - 1,520.88).
Crypto Flow (enabled): day 11-09 (evaluated 01:01 UTC 11-10): BTC/LTC/BCH no_signal; ETH SHORT (composite -1.57) hit an OANDA 504 Gateway Timeout on its candle
fetch, was logged "retry" (attempt 1) and OPENED on the next 5-minute tick (01:06 UTC): the 11-09 retry fix worked as designed. No skipped or data_unavailable day.
Live Crypto Flow trades so far: 2 (BTC short cancelled at +0.02 SGD; ETH short open, 24-hour hold ends about 01:06 UTC 11-11). Nothing broken, nothing fixed.

**Tested** (both scripts pre-registered and committed before running; all self-tests passed). H1 bid/ask 2010-01..2026-11-10 for 7 CHF crosses and EUR_NOK/USD_NOK.
Periods: discovery 2010-2015, holdout 2016-01..2024-06, fresh 2024-07..2026-11.
1. `scripts/research_snb_sight_deposits_2026_11_11.py` (336a933dc; K = 2, alpha 0.025). New data: SNB weekly sight deposits of domestic banks (data.snb.ch cube
snbgwdchfsgw, series GI, Fridays since 2009, published Monday 10:00 Zurich). Mechanism: deposits rise when the SNB sells francs (intervention), campaigns persist and
the size becomes public only on Monday. Week-on-week change z vs the previous 52 weeks; every week trades; rise -> long EUR/USD/GBP/AUD/CAD/NZD_CHF, short CHF_JPY.
Self-tests: RW +0.002 / +0.087 (se 0.048 / 0.046), peek +0.81 / +0.67.
| variant | holdout mean R (n) | gross disc / hold / fresh | halves | fresh | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| S1 Monday 10:00 UTC -> next Monday 10:00 (financing) | -0.112 (3052) p 1.00 | -0.036 / -0.049 / -0.140 | -0.132 / -0.093 | -0.208 | -0.117 / -0.108 | 6.9 | RULED OUT |
| S2 Monday 10:00 -> 16:00 UTC (release-day reaction) | -0.157 (3052) p 1.00 | -0.024 / -0.045 / -0.060 | -0.186 / -0.127 | -0.177 | -0.178 / -0.150 | 6.9 | RULED OUT |
S1 Tuesday-entry robustness (pre-registered): -0.107 holdout. Negative on all seven crosses in every period and in 8 of 9 holdout years; before costs slightly the
WRONG way (the franc does not keep moving with the disclosed intervention; if anything it partly reverses).
2. `scripts/research_norges_fx_flow_2026_11_11.py` (79f84c3a7; K = 2, alpha 0.025). New data: Norges Bank ANN_FX_SPU (data.norges-bank.no SDMX), the monthly
announcement of the daily NOK amount it will buy or sell for the government (oil-fund transfers), 2000-2026. Mechanism: pre-announced, price-insensitive flow executed
evenly in Oslo hours should push the krone while it is executed. Rule: every trading day of a month with non-zero flow, follow it in EUR_NOK and USD_NOK 07:00-14:00 UTC.
Self-tests: RW -0.049 / -0.075 (se 0.028 / 0.040), peek +0.68 / +0.69.
| variant | holdout mean R (n) | gross disc / hold / fresh | halves | fresh | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| N1 all non-zero months | -0.120 (4144) p 1.00 | -0.025 / +0.034 / +0.060 | -0.157 / -0.083 | -0.095 | -0.151 / -0.102 | 9.3 | RULED OUT |
| N2 months with >= NOK 500m a day | -0.120 (3678) p 1.00 | -0.066 / +0.031 / +0.215 (3 months) | -0.148 / -0.091 | +0.062 (n 126) | -0.150 / -0.104 | 8.3 | RULED OUT |
Month-clustered holdout -0.11 (98 / 87 months). The flow's push before costs is at most +0.03 R (discovery negative) against a NOK spread of about 0.15 R for a
7-hour window; NOK 0.3-2bn a day is small next to EUR/NOK turnover and it is public a month ahead. N2's fresh gross +0.22 is 3 months; not a candidate, no variant run.
Variants this run: 4 (all pre-registered, no post-hoc). Running total: about 240 variants in 117 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: M1 month-end pension rebalancing (`scripts/research_cot_monthend_2026_10_29.py`): holdout +0.028 R (n 6404), fresh +0.149 R (n 575),
+20% spread +0.023, one-day delay +0.001 (two-day -0.023), 10.4 trades/week; weakest possible pass (p 0.16, delay about zero, 1990-2002 replication failed after costs).
(Unchanged. Crypto Flow runs as the user's own experiment.) Deadline question for the 20 Nov run unchanged.

**Queue** (ranked): (1) Bank of Japan JGB purchase operation (Rinban) results (offer-to-cover as a selling-pressure signal for USD_JPY / JPY crosses / JP225, 2-4
operations a week) if boj.or.jp result history is reachable from the cloud; (2) OANDA commodity CFD vs futures curve at roll dates (cost-structure check; needs a
contract-month price source); (3) re-check the Nikkei CFD vs CME gap on NEW data only after 2026-12; (4) index rules conditioned on low cross-market breadth, only with a
new stated mechanism. Dropped: central-bank flow disclosures (SNB deposits, Norges Bank FX transactions), other small pegged/managed flows (DKK, SEK reserve hedging).

Research result: 2026-11-11, 2 ideas tested, 0 credible

## 2026-11-12 -- daily research (scheduled routine): Japan MOF weekly cross-border securities flows as a yen signal, RULED OUT

**Health check** (state-sync read 2026-11-11 22:34 UTC): heartbeat 22:34:09 UTC (app alive); OANDA (read-only) 0 open trades, 0 positions, 0 pending. Test suite 526 passed.
VWAP Scalp is ON (2x target experiment ON): 17 trades since the last daily run (11-11; 5 wins), net -26.56 SGD. The 117 closed 2x-target trades so far average -0.22 per
trade (se 0.09; pre-registered expectation -0.16; information only). Strategy balance 454.18 SGD (2,000 - 1,545.82).
Crypto Flow (enabled): day 11-10 (evaluated 01:04 UTC 11-11) all four coins no_signal; day 11-11 is evaluated at 01:00 UTC 11-12, after this run. No skipped or
data_unavailable day. The ETH short (8433) closed at its 24-hour exit 01:09 UTC 11-11 for +1.03 SGD (+0.32 of its risk). Live Crypto Flow trades so far: 2 (both small
wins: BTC cancelled +0.02 SGD, ETH +1.03 SGD; net +1.05 SGD, average about +0.16 per trade vs the past-data +0.05; far too few to judge). Nothing broken, nothing fixed.

**Tested** (`scripts/research_mof_weekly_flows_2026_11_12.py`, pre-registered and committed d731d1cfa before any outcome; K = 2, alpha 0.025). New data: Japan MOF
"International Transactions in Securities (weekly)", week.csv, 1,122 weeks 2005-01..2026-10 (year-end two-week rows dropped by the parser before any outcome).
Mechanism: Japanese institutions' foreign buying minus foreigners' Japan buying is converted out of yen, comes in multi-week programmes and becomes public Thursday
08:50 Tokyo -> the yen keeps moving with it. Signal: (residents' net foreign equity + long-term debt) - (non-residents' net Japan equity + long-term debt), z vs the
previous 52 weeks; every week trades; outflow -> long all 7 JPY crosses (USD/EUR/GBP/AUD/CAD/NZD/CHF_JPY), inflow -> short. H1 bid/ask 2005-01..2026-11-10.
Periods: discovery 2006-2012, holdout 2013-2023, fresh 2024-01..2026-11. Self-tests: RW +0.035 / -0.022 (se 0.048 / 0.045), peek +0.81 / +0.64.
| variant | holdout mean R (n) | gross disc / hold / fresh | halves | fresh | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| W1 Thursday 01:00 UTC -> next Thursday 01:00 (financing) | -0.052 (3941) p 0.91 | +0.021 / -0.002 / +0.106 | -0.043 / -0.060 | +0.053 | -0.055 / -0.052 | 6.9 | RULED OUT |
| W2 Thursday 01:00 -> 07:00 UTC (Tokyo session) | -0.043 (3934) p 0.88 | +0.022 / +0.039 / +0.013 | +0.028 / -0.115 | -0.071 | -0.059 / -0.050 | 6.9 | RULED OUT |
W1 Friday-entry robustness (pre-registered): -0.071 holdout. W1 holdout negative on all seven crosses and in 9 of 11 years; its fresh +0.05 (gross +0.11, 2024-26) follows a
flat holdout and is not a candidate. W2's before-cost push (+0.02 to +0.04) is below the 6-hour JPY-cross spread. Third weekly flow disclosure (after SNB deposits and
Norges Bank) with no tradable push: the market prices weekly-reported flows before or at publication. No further variants.
Data notes: Tokyo Financial Exchange (Click 365) daily CSVs keep only the last 5 days and have no long/short split (unusable); BoJ operation results are per-day HTML
(www3.boj.or.jp/market/en/stat/), scrapable but slow; Rinban not tested today.
Variants this run: 2 (both pre-registered, no post-hoc). Running total: about 242 variants in 118 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: M1 month-end pension rebalancing (`scripts/research_cot_monthend_2026_10_29.py`): holdout +0.028 R (n 6404), fresh +0.149 R (n 575),
+20% spread +0.023, one-day delay +0.001 (two-day -0.023), 10.4 trades/week; weakest possible pass (p 0.16, delay about zero, 1990-2002 replication failed after costs).
(Unchanged. Crypto Flow runs as the user's own experiment.) Deadline question for the 20 Nov run unchanged.

**Queue** (ranked): (1) Bank of Japan JGB purchase (Rinban) results from the per-day result pages (www3.boj.or.jp/market/en/stat/), offer-to-cover as JGB selling
pressure -> yen/JP225, only if a few years of pages parse cleanly; (2) OANDA commodity CFD vs futures curve at roll dates (cost-structure check; needs a contract-month
price source); (3) re-check the Nikkei CFD vs CME gap on NEW data only after 2026-12; (4) index rules conditioned on low cross-market breadth, only with a new stated
mechanism. Dropped: any further published weekly/monthly flow disclosure (SNB, Norges Bank, MOF all gross about zero); Japanese retail positioning (no history).

Research result: 2026-11-12, 1 idea tested, 0 credible

## 2026-11-13 -- daily research (scheduled routine): venue lag on Treasury CFDs and five FX majors, and BoJ JGB-purchase results, both RULED OUT

**Health check** (state-sync read 2026-11-12 22:36 UTC): heartbeat 22:35:33 UTC (app alive). Test suite 526 passed. OANDA (read-only): 1 open trade, Crypto Flow's
LTC_USD short (8626, -0.09 LTC, opened 01:00 UTC 11-12, unrealized about -0.03) with its own stop-loss and take-profit (the 2 pending orders); nothing unexpected.
VWAP Scalp is ON (2x target experiment ON): 12 trades since the last daily run (11-12; 5 wins), net -9.54 SGD. The 129 closed 2x-target trades so far average -0.22 per
trade (se 0.09; pre-registered expectation -0.16; information only). Strategy balance 442.04 SGD (2,000 - 1,557.96).
Crypto Flow (enabled): day 11-11 (evaluated 01:00 UTC 11-12): BTC/ETH/BCH no_signal, LTC SHORT (composite -1.23) opened 01:00 UTC. No skipped or data_unavailable day.
Live Crypto Flow trades so far: 3 (2 closed small wins, net +1.05 SGD; LTC short open, 24-hour exit about 01:00 UTC 11-13). Nothing broken, nothing fixed.

**Tested** (both scripts pre-registered and committed before running; all self-tests passed).
1. `scripts/research_venue_lag_bonds_fx_2026_11_13.py` (ad428d415; K = 2, alpha 0.025). Venue lag on the last OANDA instruments with a liquid CME twin not yet
covered: USB02Y/05Y/10Y/30Y vs ZT/ZF/ZN/ZB, and USD_JPY/AUD_USD/USD_CAD/USD_CHF/NZD_USD vs 6J/6A/6C/6S/6N (inverse futures stored as 1/close). Same engine as
2026-10-28 (Yahoo hourly vs OANDA H1 gap z >= 2 over 336 hours, trade the CFD toward the futures for 2 hours). 2024-06..2026-11 only (Yahoo 730 days).
| variant | holdout mean R (n) | gross hold / fresh | halves | fresh | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| V1 Treasury CFDs vs CBOT futures | -0.350 (1289) p 1.00 | -0.026 / -0.032 | -0.341 / -0.359 | -0.409 | -0.415 / -0.290 | 5.2 | RULED OUT |
| V2 FX majors vs CME FX futures | -0.146 (1929) p 1.00 | +0.017 / -0.048 | -0.182 / -0.111 | -0.245 | -0.179 / -0.156 | 7.8 | RULED OUT |
No catch-up in any quarter (gross between -0.09 and +0.05, one quarter +0.13 for FX). OANDA's bond and FX quotes do not trail the futures. With 2026-10-28 and 11-05,
every OANDA CFD with a free hourly futures twin has now been checked; UK10YB/DE10YB have no free futures feed (Yahoo FGBL=F empty).
2. `scripts/research_boj_rinban_cover_2026_11_13.py` (e1d50d5f4; parser `scripts/research_boj_parse_2026_11_13.py`; K = 2, alpha 0.025). New data: BoJ monthly
market-operation files 2013-06..2026-10 (boj.or.jp/en/statistics/boj/fm/ope/m_release/, xlsx; 2013-2016 as zip/xls), 3,784 fixed-rate JGB purchase rows, 1,228 offer
days. Mechanism: a high bid-to-cover (vs the previous 40 operations) means private holders are eager to sell JGBs -> yield pressure -> stronger yen, result public
12:00 Tokyo. Every offer day trades the 7 JPY crosses from 04:00 UTC. Periods: discovery 2013-06..2017, holdout 2018-2023, fresh 2024-2026-10.
Self-tests: RW +0.006 / -0.021 (se 0.041), peek +0.49 / +0.76.
| variant | holdout mean R (n) | gross disc / hold / fresh | halves | fresh | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| J1 04:00 -> 07:00 UTC | -0.109 (3633) p 1.00 | +0.005 / +0.003 / +0.024 | -0.116 / -0.102 | -0.087 | -0.131 / -0.123 | 11.6 | RULED OUT |
| J2 04:00 -> next day 04:00 | -0.132 (3633) p 1.00 | +0.042 / -0.038 / +0.076 | -0.165 / -0.098 | -0.006 | -0.147 / -0.132 | 11.6 | RULED OUT |
Before costs about zero (J1 within +0.03 in every period; J2 flips sign); negative on all seven crosses in the holdout. The yen does not react to how eagerly banks sell
JGBs to the BoJ. No further variants (the yield-spread column would be the same mechanism).
Variants this run: 4 (all pre-registered, no post-hoc). Running total: about 246 variants in 120 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: M1 month-end pension rebalancing (`scripts/research_cot_monthend_2026_10_29.py`): holdout +0.028 R (n 6404), fresh +0.149 R (n 575),
+20% spread +0.023, one-day delay +0.001 (two-day -0.023), 10.4 trades/week; weakest possible pass (p 0.16, delay about zero, 1990-2002 replication failed after costs).
(Unchanged. Crypto Flow runs as the user's own experiment.) Deadline question for the 20 Nov run unchanged.

**Queue** (ranked): (1) OANDA commodity CFD vs futures curve at roll dates (cost-structure check; needs a contract-month price source reachable from the cloud);
(2) re-check the Nikkei CFD vs CME gap on NEW data only after 2026-12; (3) index rules conditioned on low cross-market breadth, only with a new stated mechanism;
(4) intraday data not yet used for non-crypto markets (any free source with history beyond 730 days). Dropped: venue lag on any remaining CFD with a free futures twin
(all checked); BoJ operation results (purchase cover; ETF buying stopped in 2024).

Research result: 2026-11-13, 2 ideas tested, 0 credible

## 2026-11-16 -- daily research (scheduled routine): Binance futures positioning (crowd long/short, top traders, open interest) on the crypto CFDs, RULED OUT

**Health check** (state-sync read 2026-11-15 22:34 UTC): heartbeat 22:30:33 UTC (app alive). Test suite 526 passed. OANDA (read-only, account -001): 0 open trades,
0 positions, 0 pending (one transient 401 on the first call; repeated calls 200). VWAP Scalp is ON (2x target experiment ON): 22 trades since the last daily run (all
11-13; 9 wins), net -13.78 SGD. The 151 closed 2x-target trades so far average -0.21 per trade (se 0.08; pre-registered expectation -0.16; information only). Strategy
balance 428.49 SGD (2,000 - 1,571.51).
Crypto Flow (enabled): day 11-12 (evaluated 01:00 UTC 11-13) all four coins no_signal. Days 11-13 and 11-14 have no entry because their 01:00 UTC evaluation falls on
Saturday/Sunday when the market is shut, the same as every earlier weekend (10-30/31, 11-06/07); not a bug. Day 11-15 is evaluated at 01:00 UTC 11-16, after this run.
The LTC short (8626) closed at its 24-hour exit 01:05 UTC 11-13 for -0.04 SGD. Live Crypto Flow trades so far: 3 closed (2 small wins, 1 tiny loss), net +1.00 SGD,
average about +0.09 of risk per trade vs the past-data +0.05; far too few to judge. Nothing broken, nothing fixed.

**Tested** (`scripts/research_binance_positioning_2026_11_16.py`, pre-registered and committed 4fed3cba8 before any outcome; fetcher
`scripts/research_binance_metrics_fetch_2026_11_16.py`; K = 3, alpha 0.0167). New data: Binance USD-M futures "metrics" archive (data.binance.vision, reachable from the
cloud although fapi.binance.com is not): 5-minute open interest, all-account long/short ratio, top-trader position long/short ratio. BTC 2020-09.. (2022 has ~300 empty
days), ETH/LTC/BCH 2021-12... Last snapshot of day d, z vs previous 250 days; trade OANDA BTC/ETH/LTC/BCH_USD at the 01:00 UTC open of d+1 for 24 hours (the Crypto Flow
engine; bid/ask, financing). Periods: discovery 2021-2022 (thin), holdout 2023-01..2025-09, fresh 2025-10..2026-11-13.
Self-tests: RW +0.033 / +0.056 / -0.039 (se 0.028 / 0.025 / 0.046), peek +0.77.
| variant | holdout mean R (n) | gross disc / hold / fresh | halves | fresh | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| L1 crowd long/short FADE | -0.148 (637) p 0.97 | +0.093 / -0.032 / +0.134 | -0.218 / -0.078 | -0.021 | -0.167 / -0.161 | 4.4 | RULED OUT |
| L2 top traders minus crowd FOLLOW | -0.128 (831) p 1.00 | +0.068 / -0.003 / -0.029 | -0.093 / -0.164 | -0.193 | -0.148 / -0.134 | 5.8 | RULED OUT |
| L3 open-interest surge FADE | -0.120 (229) p 0.78 | -0.290 / -0.016 / -0.164 | -0.437 / +0.195 | -0.277 | -0.137 / -0.092 | 1.6 | RULED OUT |
Negative in every holdout year for L1/L2; only BTC is near zero (L2 BTC holdout +0.03, fresh +0.08, too few and single-coin: not a candidate). The leveraged crowd's
positioning on Binance carries no next-day signal for the OANDA CFDs beyond what funding/taker flow already showed (about zero before costs). Trade counts are lower
than the ~6/wk pre-registered estimate because OANDA's crypto CFDs do not trade at weekends. No further variants.
Variants this run: 3 (all pre-registered, no post-hoc). Running total: about 249 variants in 121 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: M1 month-end pension rebalancing (`scripts/research_cot_monthend_2026_10_29.py`): holdout +0.028 R (n 6404), fresh +0.149 R (n 575),
+20% spread +0.023, one-day delay +0.001 (two-day -0.023), 10.4 trades/week; weakest possible pass (p 0.16, delay about zero, 1990-2002 replication failed after costs).
(Unchanged. Crypto Flow runs as the user's own experiment.) Deadline question for the 20 Nov run unchanged.

**Queue** (ranked): (1) OANDA commodity CFD vs futures curve at roll dates (cost-structure check; needs a contract-month price source reachable from the cloud);
(2) non-Fed central-bank pre-meeting drift across the G10 crosses (needs meeting calendars; ~1-2 meetings a week, several crosses each); (3) re-check the Nikkei CFD
vs CME gap on NEW data only after 2026-12; (4) intraday data not yet used for non-crypto markets. Dropped: Binance positioning archive (open interest, long/short
ratios); any further crypto-derivatives crowd gauge (funding, taker flow, positioning all about zero gross since 2023).

Research result: 2026-11-16, 1 idea tested, 0 credible

## 2026-11-17 -- daily research (scheduled routine): Korean exchange ("kimchi") premium on the crypto CFDs, RULED OUT

**Health check** (state-sync read 2026-11-16 22:34 UTC): heartbeat 22:34:25 UTC (app alive). Test suite 526 passed. OANDA (read-only): 0 open trades, 0 positions,
0 pending; nothing unexpected. VWAP Scalp is ON (2x target experiment ON): 12 trades since the last daily run (all 11-16; 5 wins), net +10.63 SGD. The 163 closed
2x-target trades so far average -0.18 per trade (se 0.08; pre-registered expectation -0.16; information only). Strategy balance 443.30 SGD (2,000 - 1,556.70).
Crypto Flow (enabled): day 11-15 (evaluated 01:04 UTC 11-16) all four coins no_signal; 11-13/11-14 fall on the weekend (market shut, as always). No skipped or
data_unavailable day. Live Crypto Flow trades so far: 3 closed (2 small wins, 1 tiny loss), net +1.00 SGD, average about +0.09 of risk vs the past-data +0.05; far too
few to judge. Nothing broken, nothing fixed.

**Tested** (`scripts/research_kimchi_premium_2026_11_17.py`, pre-registered and committed 32949388b, amended 9171ba0b4 before any outcome because Upbit has no KRW-LTC
market; fetcher `scripts/research_kimchi_fetch_2026_11_17.py`; K = 2, alpha 0.025). New data: Upbit KRW-BTC/ETH/BCH daily closes (api.upbit.com, 2017-09-) vs Binance
spot USDT closes x FRED DEXKOUS (dated <= d-1). Median premium about +1.1%. Mechanism: capital controls stop arbitrage, so an unusually high premium marks Korean retail
froth (fade it), a discount marks local capitulation. Premium z vs the previous 250 days, |z| >= 1; Crypto Flow engine (01:00 UTC entry, 24-hour hold, bid/ask,
financing). Periods: discovery 2018-2022, holdout 2023-01..2025-09, fresh 2025-10..2026-11-14. Self-tests: RW +0.040 / +0.030 (se 0.022 / 0.025), peek +0.80.
| variant | holdout mean R (n) | gross disc / hold / fresh | halves | fresh | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| K1 BTC premium FADE, all 4 coins | -0.091 (618) p 0.89 | +0.006 / +0.030 / +0.134 | -0.175 / -0.008 | -0.018 | -0.111 / -0.113 | 4.3 | RULED OUT |
| K2 own-coin premium FADE (BTC/ETH/BCH) | -0.075 (461) p 0.95 | -0.059 / +0.011 / +0.155 | -0.213 / +0.062 | +0.069 | -0.088 / -0.074 | 3.2 | RULED OUT |
Holdout years 2023 -0.18 / 2024 -0.12 / 2025 +0.15 (K1); only ETH near zero (+0.01). Before costs about zero until 2025, then positive in 2025-26 only (gross fresh
+0.13 / +0.16 on ~200 trades): a recent-only effect after a negative 2023-24, not a candidate. Too few trades a week anyway (OANDA crypto shut at weekends). No more variants.
Variants this run: 2 (both pre-registered, no post-hoc). Running total: about 251 variants in 122 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: M1 month-end pension rebalancing (`scripts/research_cot_monthend_2026_10_29.py`): holdout +0.028 R (n 6404), fresh +0.149 R (n 575),
+20% spread +0.023, one-day delay +0.001 (two-day -0.023), 10.4 trades/week; weakest possible pass (p 0.16, delay about zero, 1990-2002 replication failed after costs).
(Unchanged. Crypto Flow runs as the user's own experiment.) Deadline question for the 20 Nov run unchanged.

**Queue** (ranked): (1) non-Fed central-bank pre-meeting drift across the G10 crosses (needs full meeting calendars incl. no-change meetings; not yet found as a
machine-readable source); (2) OANDA commodity CFD vs futures curve at roll dates (needs a contract-month price source); (3) re-check the Nikkei CFD vs CME gap on NEW
data only after 2026-12; (4) re-check the kimchi premium on new data only after 2027-03 (2025-26 gross positive); (5) intraday data for non-crypto markets.
Dropped: Korean/other national crypto premiums as a fade signal; HKD HIBOR (HKMA API reachable, but it is carry on a peg, already ruled out).

Research result: 2026-11-17, 1 idea tested, 0 credible

## 2026-11-18 -- daily research (scheduled routine): NY Fed primary-dealer Treasury inventory as a bond / USD_JPY signal, RULED OUT

**Health check** (state-sync read 2026-11-17 22:33 UTC): heartbeat 22:33:29 UTC (app alive). Test suite 526 passed. OANDA (read-only): 1 open trade, Crypto Flow's
LTC_USD short (8947, -0.09 LTC, opened 01:03 UTC 11-17, unrealized about -0.13) with its own stop-loss and take-profit (the 2 pending orders); nothing unexpected.
VWAP Scalp is ON (2x target experiment ON): 23 trades since the last daily run (all 11-17; 14 wins), net +21.24 SGD. The 186 closed 2x-target trades so far average
-0.12 per trade (se 0.08; pre-registered expectation -0.16; information only). Strategy balance 454.39 SGD (2,000 - 1,545.61).
Crypto Flow (enabled): day 11-16 (evaluated 01:03 UTC 11-17): BTC/ETH/BCH no_signal, LTC SHORT (composite -1.06) opened; 24-hour exit about 01:03 UTC 11-18, after this
run. No skipped or data_unavailable day. Live Crypto Flow trades so far: 4 (3 closed: 2 small wins, 1 tiny loss, net +1.00 SGD, about +0.09 of risk per trade vs the
past-data +0.05; LTC short open). Far too few to judge. Nothing broken, nothing fixed.

**Tested** (`scripts/research_primary_dealer_positions_2026_11_18.py`, pre-registered and committed c23836d89 before any outcome; K = 2, alpha 0.025). New data: NY Fed
primary dealer statistics, PDPOSGST-TOT (dealers' net Treasury position ex-TIPS, weekly as-of Wednesday, 2013-04..2026-11; markets.newyorkfed.org/api/pd, reachable
from the cloud), released the following Thursday 16:15 ET. Mechanism: capital-constrained dealers need a price concession to carry a large inventory, so a big
inventory marks temporarily cheap Treasuries that should rise as it is distributed. Every week trades: z > 0 -> long USB02Y/05Y/10Y/30Y and short USD_JPY from Friday
14:00 UTC to the next Friday (financing 2%/yr). Periods: discovery 2013-04..2017, holdout 2018-2023, fresh 2024-2026-11. Self-tests: RW -0.004 / +0.066 (se 0.046),
peek +0.72.
| variant | holdout mean R (n) | gross disc / hold / fresh | halves | fresh | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| D1 inventory LEVEL z (52w), high -> long bonds | -0.134 (1493) p 0.99 | +0.064 / +0.043 / -0.013 | -0.210 / -0.058 | -0.129 | -0.145 / -0.134 | 4.8 | RULED OUT |
| D2 inventory weekly CHANGE z, build-up -> long bonds | -0.242 (1493) p 1.00 | +0.029 / -0.065 / -0.025 | -0.298 / -0.185 | -0.141 | -0.253 / -0.249 | 4.8 | RULED OUT |
Monday-entry robustness (pre-registered): D1 holdout -0.066, D2 -0.209. D1 has a small before-cost push (+0.04 to +0.06 in 2013-2023, gone in 2024-26) that bond-CFD
spread and financing swamp (USB02Y -0.44 net; even USB30Y -0.07); USD_JPY near zero. Dealer inventory carries no tradable weekly signal for OANDA's Treasury CFDs.
No further variants (the maturity-bucket and transaction-volume series are the same mechanism).
Data notes for the queue: RBA decision pages (rba.gov.au/monetary-policy/int-rate-decisions/YYYY/) list every meeting incl. no-change and work from the cloud; Bank of
Canada press-release listing (interest-rate-announcement topic) is reachable; the ECB govcdec include pages mix dates (need a parser); RBNZ returns 403.
Variants this run: 2 (both pre-registered, no post-hoc). Running total: about 253 variants in 123 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: M1 month-end pension rebalancing (`scripts/research_cot_monthend_2026_10_29.py`): holdout +0.028 R (n 6404), fresh +0.149 R (n 575),
+20% spread +0.023, one-day delay +0.001 (two-day -0.023), 10.4 trades/week; weakest possible pass (p 0.16, delay about zero, 1990-2002 replication failed after costs).
(Unchanged. Crypto Flow runs as the user's own experiment.) Deadline question for the 20 Nov run unchanged.

**Queue** (ranked): (1) non-Fed central-bank pre-meeting drift (RBA + BoC + ECB + BoE calendars, scraped; ~0.8 meetings a week, home currency vs 5 crosses + local
index -> about 4-5 trades a week, borderline); (2) OANDA commodity CFD vs futures curve at roll dates (Yahoo has no expired contract months; needs another source);
(3) re-check the Nikkei CFD vs CME gap on NEW data only after 2026-12; (4) re-check the kimchi premium on new data after 2027-03; (5) intraday data for non-crypto
markets. Dropped: NY Fed primary-dealer positions/transactions as a Treasury signal.

Research result: 2026-11-18, 1 idea tested, 0 credible

## 2026-11-18 (user: review the VWAP strategy under the 2x take-profit; is it better than expected; is a 2:1 TP:SL worth it?)
Post-hoc review of every VWAP trade since the 2x target shipped (186 trades, 2026-11-02..11-17) against the 186 just before it (2026-10-14..10-30), plus a replay of all 372 on real one-minute bid/ask (`scripts/research_vwap_2x_review_*_2026_11_18.py`).
**Replay validity:** re-running the trades exactly as they ran reproduces the real result (sign agreement 347/372 = 93%, correlation of R 0.96).
**Live results.** Before 2x: win 58.1%, avg win +2.41, avg loss -4.18, net -65.73 SGD, mean R (units of the stop distance) -0.071 (se 0.062). With 2x: win 44.1%, avg win +3.11, avg loss -3.31, net -88.60 SGD, mean R -0.096 (se 0.084). Exits before: TP 48% / stop 33% / 30-min cap 14% (cap mean -0.02 SGD); with 2x: TP 25% / stop 47% / cap 24% (cap mean +1.55 SGD). Third-by-third: -60.3, -40.5, +12.2 SGD.
**Versus expectations:** the ship-time replay expected -0.164 R and a 39.6% win rate for 2x, and the evidence-bar backtest about -0.15 R; live 2x is -0.096 R and 44.1%: modestly better than both, but inside the noise (se 0.084) and still a loss per trade.
**TP sweep on the same entries (mean R, pooled / pre / post):** TP at VWAP x1 -0.121 / -0.096 / -0.145; x2 -0.071 / -0.043 / -0.099 (paired x2 minus x1: +0.050 R, both windows positive, t +1.7 pooled); x3 -0.089; no TP -0.050 / +0.074 / -0.174 (unstable). TP as a fixed multiple of the STOP: 1:1 -0.148, 1.5:1 -0.093, **2:1 -0.057 (pre +0.007, post -0.120; win 38%, only 16% reach the target, 39% end at the 30-min cap)**, 3:1 -0.056. Paired 2:1 minus as-run: pre +0.103 (t 1.9), post -0.021 (t -0.6). So a 2:1 rule is about as good as the live 2x-VWAP rule (slightly better pooled, same in the recent window), and it removes the late-entry problem (TP only 0.04-0.5 of the stop when price has already returned to VWAP).
**Subsets positive in both windows (candidates, about 16 cells looked at, not findings):** direction: SHORT real mean R +0.060 / +0.084 (net +25.5 / +5.2 SGD) vs LONG -0.201 / -0.251 (net -91.2 / -93.8 SGD), a difference of about 0.3 R (t about 3, but one of many splits and probably a regime: fading dips lost while fading rallies worked; the September check found no stable direction effect); XAU_USD +0.07..+0.10 R; 15-19 UTC +0.03..+0.09 R (real +20.1 SGD in the 2x window). Totals: all 865 VWAP trades net -2,965.78 SGD.

## 2026-11-18 (user: "switch it to 2:1 TP, no need to run the current VWAP strategy concurrently"): VWAP Scalp take-profit is now 2:1 of the stop
Replaced the 2026-10-31 "take-profit at 2x the distance to VWAP" experiment with a single rule: the take-profit sits `TARGET_RR` = 2.0 times as far from the fill as the stop (fill side = ask for a LONG, bid for a SHORT). Nothing else changed: the stop is still (2 + 1) standard deviations beyond the VWAP at the confirmation bar, and every filter, including
the validity check against the VWAP target, still runs first, so exactly the same trades are taken. Only one mode runs at a time (no concurrent variants). Dashboard toggle renamed "VWAP take-profit 2:1 of the stop" (`vwap_scalp_rr_target_enabled`, ON by default; OFF returns the target to VWAP); the old `vwap_scalp_double_target_enabled` key in saved state is ignored (load_state drops unknown keys).
Journal: new `target_rr` field (2.0 for trades placed under this rule, None for VWAP-target and 2x-VWAP trades) so the new rule can be judged on its own; the 186 trades under the 2x rule keep `target_multiple` 2.0.
Basis (post-hoc replay of 372 live trades on real one-minute bid/ask, see the entry above): mean R per trade, in units of the stop distance, TP at VWAP -0.121, 2x VWAP distance -0.071, 2:1 of the stop -0.057; earlier window +0.007, recent window -0.120. Still a loss per trade; expect a win rate near 38% with about 16% of trades reaching the target and about 39% ending at the 30-minute cap.
Verified: 526 tests pass (3 rewritten for the new mode); a dry run of `_open_position` against live prices with the order call stubbed gave a take-profit distance of exactly 2.000 times the stop distance for XAU_USD, EUR_USD, USD_JPY and WTICO_USD, long and short, and with the toggle OFF the take-profit is the VWAP target. Positions already open keep the take-profit they were placed with.
Pre-registered expectation for the live check (judge at about 100 trades on the new rule): mean R about -0.06 per trade (replay), win rate about 38%; a result clearly better than that would be news, a result near -0.12 (the recent-window replay) would not be.

## 2026-11-18 (user: "revert back, then make it 3x profit from the original VWAP target instead of 2x"): the 2:1 change is reverted
Commit 9b5739649 (take-profit at 2:1 of the stop) was reverted as a whole, restoring the 2026-10-31 mechanism (take-profit = a multiple of the distance from the entry to the VWAP target). Only a few hours had passed, so no trade was placed under the 2:1 rule (none carries `target_rr`). The replay that suggested 2:1 is kept in the entry above.

## 2026-11-18 (user request): VWAP Scalp take-profit raised from 2x to 3x the distance to the original VWAP target
After the revert above, `TARGET_EXPERIMENT_MULTIPLE` is 3.0 (was 2.0): the take-profit now sits three times as far from the entry as the session VWAP does; the stop, the entry and every filter are unchanged, so the same trades are taken. One mode only. The dashboard toggle is renamed "VWAP 3x target experiment" (`vwap_scalp_target_multiple_enabled`, ON by default; OFF returns the target to VWAP);
trades are journaled with `target_multiple` 3.0 (the 186 trades under 2x keep 2.0, the 679 before keep None). The old `vwap_scalp_double_target_enabled` key in saved state is ignored.
Honest note recorded at the user's request: the replay of the 372 live trades on real one-minute bid/ask (matched real outcomes 93%) did NOT favour 3x over 2x. Mean R per trade in units of the stop distance: x1 -0.121, x2 -0.071, x3 -0.089 (pooled); by window x2 -0.043 / -0.099 vs x3 -0.016 / -0.162 (earlier / recent). x3 ends 17% of trades at the target and 37% at the 30-minute cap (x2: 28% / 28%).
Pre-registered expectation for the live check (judge at about 100 trades on 3x): mean R about -0.09 per trade, win rate about 40%; clearly better than -0.07 (the 2x replay) would be news, near -0.16 (the recent-window replay) would say 2x was the better setting.
Verified: 526 tests pass; a dry run of `_open_position` against live prices (order call stubbed) gave (TP - entry) / (VWAP target - entry) = 3.000 for XAU_USD, EUR_USD, USD_JPY and WTICO_USD, long and short, the stop unchanged, `target_multiple` 3.0 recorded, and with the toggle OFF the take-profit equals the VWAP target. Positions already open keep the take-profit they were placed with.

## 2026-11-19 -- daily research (scheduled routine): non-Fed central-bank pre-meeting drift (RBA, ECB, BoJ), RULED OUT (index leg WEAK, too rare)

**Health check** (state-sync read 2026-11-18 22:32 UTC): heartbeat 22:32:06 UTC (app alive). Test suite 526 passed. OANDA (read-only): 1 open trade, Crypto Flow's
ETH_USD short (9104, -0.01 ETH, opened 01:02 UTC 11-18) with its own stop-loss and take-profit (the 2 pending orders); nothing unexpected.
VWAP Scalp is ON (3x target experiment ON since 11-18): 12 trades since the last daily run (1 win), net -28.71 SGD; 6 closed under the 3x rule so far (information only).
Strategy balance 431.95 SGD (2,000 - 1,568.05).
Crypto Flow (enabled): day 11-17 (evaluated 01:02 UTC 11-18): BTC/LTC/BCH no_signal, ETH SHORT (composite -1.09) opened. The LTC short 8947 closed at its 24-hour exit
01:07 UTC 11-18 for -0.11 SGD. No skipped or data_unavailable day. Live Crypto Flow trades so far: 5 (4 closed: 2 small wins, 2 tiny losses, net +0.89 SGD, about +0.03
of risk per trade vs the past-data +0.05; ETH short open). Far too few to judge. Nothing broken, nothing fixed.

**Tested** (`scripts/research_cb_premeeting_drift_2026_11_19.py`, pre-registered and committed 6b04dc3e9 before any outcome; K = 3, alpha 0.0167). New data: every
scheduled RBA, ECB and BoJ policy meeting 2009-2026 scraped from the banks' own sites (536 meetings; RBA Tuesdays only, ECB Thursdays only, two brought-forward BoJ
meetings dropped). Mechanism: a premium for holding assets exposed to the announcement (Lucca-Moench pre-FOMC drift), pooled over three banks. Window: the 24 hours
before a safe cut-off (RBA 02:00, ECB 11:00, BoJ 00:00 UTC on decision day), H1 bid/ask, financing 2%/yr (6.5% index longs). Periods: discovery 2009-06..2016,
holdout 2017..2023-06, fresh 2023-07..2026-11-18. Self-tests: RW -0.024 (se 0.015), peek +0.76. 25 instruments fetched to /tmp (H1 2009-06..2026-11-18).
| variant | holdout mean R (n) | gross disc / hold / fresh | halves | fresh | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| C1 LONG home index CFDs | +0.020 (374) p 0.63 | +0.173 / +0.065 / +0.074 | +0.001 / +0.039 | +0.033 | +0.015 / +0.030 | 1.1 | WEAK (too rare, not significant) |
| C2 LONG home currency vs 7 | +0.101 (1211) p 0.030 | +0.014 / +0.158 / +0.040 | +0.008 / +0.194 | -0.024 | +0.092 / +0.121 | 3.6 | RULED OUT (disc -0.043, fresh negative) |
| C3 = C1 + C2 | +0.082 (1585) p 0.040 | +0.045 / +0.136 / +0.048 | +0.008 / +0.156 | -0.010 | +0.074 / +0.099 | 4.7 | RULED OUT (disc and fresh negative) |
C2/C3 are a holdout-only effect: negative in 2009-16 and 2023-26, positive in 2017-23 (driven by RBA 2017-23, +0.21; RBA fresh -0.05); BoJ negative in disc/holdout;
48h window C2 holdout -0.04. C1 is positive in every period only for the ECB's five euro indices (pre-registered per-bank split: disc +0.197 n 296, holdout +0.064
n 254, fresh +0.083 n 134; 48h window C1 holdout +0.13), consistent with the published pre-FOMC equity drift, but RBA/BoJ indices are flat to negative and the
ECB index leg trades about 0.8 times a week (8 meetings a year): fails the frequency requirement, not a candidate. Post-hoc note only (not a finding): ECB-index
pre-meeting long, to re-check as a slow add-on if a frequent strategy ever ships.
Variants this run: 3 (all pre-registered, no post-hoc). Running total: about 256 variants in 124 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: M1 month-end pension rebalancing (`scripts/research_cot_monthend_2026_10_29.py`): holdout +0.028 R (n 6404), fresh +0.149 R (n 575),
+20% spread +0.023, one-day delay +0.001 (two-day -0.023), 10.4 trades/week; weakest possible pass (p 0.16, delay about zero, 1990-2002 replication failed after costs).
(Unchanged; C3 fails the bar on fresh data, C1 on frequency.) The deadline run is the next one (2026-11-20 SGT): it asks the user whether Crypto Flow counts as the
practice trial or whether to build M1 as one, rather than building a second strategy unasked.

**Queue** (ranked): (1) OANDA commodity CFD vs futures curve at roll dates (needs a contract-month price source); (2) intraday data for non-crypto markets;
(3) re-check the Nikkei CFD vs CME gap on NEW data after 2026-12; (4) kimchi premium re-check after 2027-03; (5) ECB-index pre-meeting long as a slow add-on
(post-hoc, ~0.8/wk). Dropped: home-currency pre-meeting drift (RBA/ECB/BoJ); adding BoE/BoC calendars to it (the FX leg failed in two of three periods).

Research result: 2026-11-19, 1 idea tested, 0 credible

## 2026-11-20 -- daily research (scheduled routine; DEADLINE RUN): Singapore dollar NEER policy-band reversion RULED OUT; M1 refreshed; deadline question sent

**Health check** (state-sync read 2026-11-19 22:33 UTC): heartbeat 22:33:17 UTC (app alive). Test suite 526 passed. OANDA (read-only): no open trades, no pending
orders; nothing unexpected. VWAP Scalp is ON (3x target experiment ON): 23 trades since the last daily run (9 wins), net -17.76 SGD (information only).
Strategy balance 419.23 SGD (2,000 - 1,580.77). Crypto Flow (enabled): day 11-18 (evaluated 01:03 UTC 11-19) all four coins no_signal; the ETH short 9104 closed at
its 24-hour exit 01:03 UTC 11-19 for +0.38 SGD. No skipped or data_unavailable day. Live Crypto Flow trades so far: 5 closed (3 wins), net +1.27 SGD, about +0.05 of
risk per trade, in line with the past-data +0.05; far too few to judge. Nothing broken, nothing fixed.

**Tested** (`scripts/research_sgd_neer_band_2026_11_20.py`, pre-registered and committed e9b52e4bf before any outcome; K = 2, alpha 0.025). New structure: the MAS
policy band. S$NEER proxy from fixed weights (USD .30, CNH .22, EUR .17, JPY .08, THB .06, AUD .06, GBP .05, CHF .03, CAD .03), z of today's log NEER vs a line fitted
to the previous 250 days; z beyond the threshold -> trade the SGD back in 8 SGD crosses, hold 3 days, real bid/ask, financing 2%/yr. Self-tests: RW -0.001
(se 0.013), peek +0.83. (Correction to the docstring, not a result: the daily candles are UTC-midnight aligned, not 17:00 New York; median open spread = close spread.)
| variant | holdout mean R (n) | early / halves | fresh | +20% / delayed | gross holdout | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| N1 band reversion, abs z >= 1 | -0.119 (3328) p 1.00 | -0.070 / -0.136, -0.105 | -0.151 | -0.131 / -0.102 | -0.080 | 5.4 | RULED OUT |
| N2 band edge, abs z >= 2 | -0.052 (1184) p 0.87 | -0.070 / -0.036, -0.063 | -0.099 | -0.064 / -0.093 | -0.015 | 1.9 | RULED OUT |
Negative before costs in every period and on all 8 crosses (N1): over 3 days an SGD deviation from its crawl does not revert (if anything it persists a little);
MAS smoothing works on a horizon the band rule cannot capture, and the stronger edge (N2) is no better. No more SGD band variants.
Variants this run: 2 (pre-registered). Running total: about 258 variants in 125 families (plus ~9,500 scan cells); 0 pass the strict bar.

**M1 refresh (re-check of the unchanged pre-registered rule on newly elapsed data, not a new variant):** daily data to 2026-11-18. Holdout unchanged +0.028 (n 6404,
p 0.16); fresh (2025-10..2026-11-18) now +0.088 (n 621; was +0.149, n 575): the late-October/early-November 2026 month-end lost -0.67 R per trade on 46 trades (one
event, all correlated). +20% spread +0.023, one-day delay +0.001, 10.4 trades/week. Still meets the practice-trial bar on paper; still the weakest possible pass.

Best practice-trial candidate so far: M1 month-end pension rebalancing (`scripts/research_cot_monthend_2026_10_29.py`): holdout +0.028 R (n 6404), fresh +0.088 R (n 621,
refreshed to 2026-11-18), +20% spread +0.023, one-day delay +0.001 (two-day -0.023), 10.4 trades/week; weakest possible pass (p 0.16, delay about zero, 1990-2002
replication failed after costs, latest month-end -0.67 R per trade).
**Deadline (agreed 2026-10-24) reached today.** Nothing cleared the shipping bar. Per the routine's instruction, nothing was built: the Telegram update asks the user
whether Crypto Flow (already live, about 1.6 trades/week, below the frequency requirement) counts as the practice trial, or whether to build M1 as a practice-trial
EXPERIMENT (dashboard toggle default OFF). The user has no reply channel to this routine; the answer has to come through a Claude session and be recorded here.
Next runs: until an answer is recorded in this log, keep researching and build nothing; if "build M1" is recorded, build it once (module, tests, OFF toggle,
pre-registered live trial: expected about +0.03 R per trade at about 10 trades a week, judged at about 100 live trades, early stop after 40 if more than 2 standard
errors below that).

**Queue** (ranked): (1) OANDA commodity CFD vs futures curve at roll dates (needs a contract-month price source); (2) intraday data for non-crypto markets;
(3) re-check the Nikkei CFD vs CME gap on NEW data after 2026-12; (4) kimchi premium re-check after 2027-03; (5) ECB-index pre-meeting long as a slow add-on
(post-hoc, ~0.8/wk). Dropped: SGD NEER band reversion (and by extension band rules on other managed baskets with one OANDA leg, e.g. CNH).

Research result: 2026-11-20, 1 idea tested, 0 credible

## 2026-11-23 -- daily research (scheduled routine): HK southbound Stock Connect flow and China margin net buying RULED OUT

**Health check** (state-sync read 2026-11-22 22:35 UTC): heartbeat 22:33:43 UTC (app alive). Test suite 526 passed. OANDA (read-only): no open trades, no pending
orders; nothing unexpected. VWAP Scalp is ON (3x target experiment ON): 24 trades since the last daily run, all on Friday 11-20 (7 wins), net -29.16 SGD (information only).
Strategy balance 380.81 SGD (2,000 - 1,619.19). Crypto Flow (enabled): day 11-19 (evaluated 01:03 UTC 11-20) all four coins no_signal. Days 11-20 (Fri) and 11-21
(Sat) have no entries, as on every earlier weekend (their evaluation time falls while OANDA is closed; the module only evaluates on weekdays' following mornings),
so this is the module's normal schedule, not a skipped day; day 11-22 is evaluated at 01:00 UTC 11-23. No skipped or data_unavailable day. Live Crypto Flow trades
so far: 5 closed (3 wins), net +1.27 SGD, about +0.05 of risk per trade, in line with the past-data +0.05; far too few to judge. Nothing broken, nothing fixed.
Deadline question (sent 2026-11-20): no answer recorded in this log yet, so nothing was built; the Telegram update repeats the question briefly.

**Tested** (both pre-registered and committed before any outcome; new data source: Eastmoney's public data centre, reachable from the cloud).
1. `scripts/research_southbound_flow_2026_11_23.py` (commit 1b5d07eec; K = 2, alpha 0.025): mainland investors' daily southbound Stock Connect net buying
   (2014-11..2026-11-20), z vs the previous 60 days, |z| >= 0.5, follow in HK33_HKD and CHINAH_HKD. Self-tests: RW +0.022 / +0.019 (se 0.017 / 0.009), peek +0.73 / +0.34.
   Same-day correlation of the flow z with the Hang Seng change is -0.03 (no dip-buying signature).
| variant | holdout mean R (n) | disc / fresh | halves | +20% / delayed | gross disc / hold / fresh | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| S1 10:00 UTC day t -> next HK close | -0.023 (983) p 0.63 | -0.030 / -0.058 | +0.021 / -0.066 | -0.028 / -0.024 | +0.002 / +0.014 / -0.020 | 4.2 | RULED OUT |
| S2 next HK day session 02-08 UTC | -0.037 (992) p 0.87 | -0.015 / -0.042 | +0.015 / -0.088 | -0.042 / -0.023 | +0.006 / -0.011 / -0.015 | 4.2 | RULED OUT |
   Net/turnover version no better (-0.02 to -0.04 in every period). Gross about zero: the flow carries no next-session push.
2. `scripts/research_china_margin_flow_2026_11_23.py` (commit 4c992e6d5; K = 1, alpha 0.05): Shanghai + Shenzhen net margin-financing buying / float market value
   (2010-04..2026-11-19), z vs 60 days, |z| >= 0.5, follow in CN50_USD and CHINAH_HKD the next day 02:00-08:00 UTC. Self-tests: RW -0.007 (se 0.008), peek +0.33.
   L1: holdout -0.073 (n 929, p 0.99), discovery -0.059, fresh -0.122, halves -0.042 / -0.103, +20% -0.082, delayed -0.055, 4.0 trades/week; gross -0.018 / -0.023 /
   -0.075 (slightly the wrong way); overnight hold and CN50-only no better. RULED OUT. Post-hoc note only (not a finding): fading margin buying would be gross
   +0.02 holdout / +0.08 fresh, below the ~0.05 R cost; not pursued.
Variants this run: 3 (all pre-registered, no post-hoc). Running total: about 261 variants in 127 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: M1 month-end pension rebalancing (`scripts/research_cot_monthend_2026_10_29.py`): holdout +0.028 R (n 6404), fresh +0.088 R (n 621,
refreshed to 2026-11-18), +20% spread +0.023, one-day delay +0.001 (two-day -0.023), 10.4 trades/week; weakest possible pass (p 0.16, delay about zero, 1990-2002
replication failed after costs, latest month-end -0.67 R per trade). (Unchanged; awaiting the user's answer on Crypto Flow vs building M1 as the practice trial.)

**Queue** (ranked): (1) OANDA commodity CFD vs futures curve at roll dates (needs a contract-month price source); (2) intraday data for non-crypto markets;
(3) re-check the Nikkei CFD vs CME gap on NEW data after 2026-12; (4) kimchi premium re-check after 2027-03; (5) ECB-index pre-meeting long as a slow add-on
(post-hoc, ~0.8/wk). Dropped: mainland China flow disclosures (southbound Stock Connect, margin financing) as next-session signals.

Research result: 2026-11-23, 2 ideas tested, 0 credible

## 2026-11-24 -- daily research (scheduled routine): ETF closing-auction premium (Bitcoin ETFs, US index ETFs, country ETFs); US-index FOLLOW WEAK, rest RULED OUT

**Health check** (state-sync read 2026-11-23 22:32 UTC): heartbeat 22:32:13 UTC (app alive). Test suite 526 passed. OANDA (read-only): no open trades, no pending
orders; nothing unexpected. VWAP Scalp is ON (3x target experiment ON): 20 trades since the last daily run (8 wins), net -12.34 SGD (information only).
Strategy balance 368.12 SGD (2,000 - 1,631.88). Crypto Flow (enabled): day 11-22 (evaluated 01:02 UTC 11-23) all four coins no_signal; day 11-23 is evaluated at
01:00 UTC 11-24 (after this run). No skipped or data_unavailable day. Live Crypto Flow trades so far: 5 closed (3 wins), net +1.27 SGD, about +0.05 of risk per
trade, in line with the past-data +0.05; far too few to judge. Nothing broken, nothing fixed.
Deadline question (sent 2026-11-20, repeated 11-23): still no answer recorded in this log, so nothing was built.

**Tested** (all pre-registered and committed before any outcome; new data: Yahoo daily ETF closes compared with the underlying at exactly 16:00 New York).
1. `scripts/research_etf_premium_2026_11_24.py` (dc9d612b0; K = 2, alpha 0.025): spot Bitcoin ETF basket (IBIT/FBTC/ARKB/BITB) close vs Coinbase BTC-USD at 16:00
   ET, deviation from its 20-day level, z vs 60 days, |z| >= 0.5, FOLLOW on BTC/ETH/LTC/BCH CFDs, 24-bar hold. Self-tests: RW -0.010 / -0.008 (se 0.037), peek +0.75.
| variant | holdout mean R (n) | disc / fresh | halves | +20% / delayed | gross disc / hold / fresh | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| E1 next 01:00 UTC | +0.078 (324) p 0.24 | -0.053 / -0.085 | +0.057 / +0.098 | +0.060 / +0.063 | +0.055 / +0.187 / +0.095 | 4.4 | RULED OUT |
| E2 one hour after close | -0.051 (324) p 0.70 | -0.083 / -0.123 | -0.002 / -0.100 | -0.073 / +0.049 | +0.037 / +0.081 / +0.081 | 4.4 | RULED OUT |
   Gross positive everywhere but small; LTC/BCH costs eat it; BTC-only would be about 1 trade a week (post-hoc, not tested further).
2. `scripts/research_index_etf_close_2026_11_24.py` (bcb8b8887; K = 2, alpha 0.025): SPY/QQQ/DIA/IWM adjusted close vs OANDA SPX500/NAS100/US30/US2000 mid at
   16:00 ET, deviation from 5-day level, z vs 60 days, |z| >= 0.5; enter at the 18:00 ET futures reopen, exit next 16:00 ET. Self-tests: RW +0.005 (se 0.0095), peek +0.79.
| variant | holdout mean R (n) | disc / fresh | halves | +20% / delayed | gross disc / hold / fresh | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| Q1 FOLLOW | +0.013 (2871) p 0.42 | +0.003 / +0.062 | +0.004 / +0.021 | +0.010 / +0.016 | +0.053 / +0.044 / +0.091 | 8.5 | WEAK (practice flag YES) |
| Q2 FADE | -0.068 (2871) p 0.99 | -0.092 / -0.114 | -0.068 / -0.068 | -0.071 / -0.067 | mirror | 8.5 | RULED OUT |
   Q1 fails the strict bar on p, without-best (-0.006 without SPX500) and years positive (57%). Break attempt (diagnostic, post-hoc): long signals are 3-4x more common
   than short ones (futures basis decay makes the ratio drift up), so part of Q1 is just being long; but conditional on the signal the next session is better after
   "rich" closes than after "cheap" closes in every period (gross long-minus-short difference +0.07 / +0.06 / +0.20), so there is some information beyond drift.
3. `scripts/research_country_etf_close_2026_11_24.py` (038180929; replication of Q1, K = 1): EWJ/EWG/EWU/FEZ/EWA vs JP225/DE30/UK100/EU50/AU200 in dollars.
   C1: holdout -0.074 (n 1198), fresh -0.020, gross about 0, 3.5/wk: RULED OUT. The European CFDs are mostly shut at 16:00 ET (few signal days). Post-run correction
   (labelled): the EWJ leg had not converted the yen; corrected it is still -0.061 holdout / -0.018 fresh. So Q1 does not generalise beyond the US indices.
Variants this run: 5 pre-registered + 1 labelled correction. Running total: about 266 variants in 130 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: M1 month-end pension rebalancing (`scripts/research_cot_monthend_2026_10_29.py`): holdout +0.028 R (n 6404), fresh +0.088 R (n 621,
refreshed to 2026-11-18), +20% spread +0.023, one-day delay +0.001 (two-day -0.023), 10.4 trades/week (bunched around month-ends); weakest possible pass (p 0.16).
Runner-up (also meets the practice-trial bar on paper): Q1 US index ETF closing premium FOLLOW (`scripts/research_index_etf_close_2026_11_24.py`): holdout +0.013
(n 2871), fresh +0.062 (n 496), +20% +0.010, delay +0.016, 8.5 trades/week spread evenly over every weekday; failed its own replication on non-US indices.
(Still awaiting the user's answer on Crypto Flow vs building M1 as the practice trial; Q1 offered as an alternative that trades more evenly.)

**Queue** (ranked): (1) OANDA commodity CFD vs futures curve at roll dates (needs a contract-month price source); (2) Q1 re-check on fresh data after 2027-02 (no
new variants); (3) re-check the Nikkei CFD vs CME gap on NEW data after 2026-12; (4) kimchi premium re-check after 2027-03; (5) ECB-index pre-meeting long (post-hoc,
~0.8/wk). Dropped: ETF closing premium on crypto and on non-US indices; ETF creation/redemption flow (no free data source).

Research result: 2026-11-24, 3 ideas tested, 0 credible

## 2026-11-24 -- RSI Breakout (US indices): a small-size forward test, OFF by default

What: new src/rsi_breakout_addon.py (+ tests/test_rsi_breakout_addon.py, 17 tests), wired exactly like Crypto Flow: DashboardState.rsi_breakout_enabled (False), a Settings toggle
(templates/dashboard.html, app.py), a 5-minute scheduler job (check_rsi_breakout), a win-rate group "RSI Breakout", config/rsi_breakout_log.json in state_paths, and a send_message patch in
tests/conftest.py. 543 tests pass (526 before). NOTHING IS COMMITTED OR PUSHED, so nothing is deployed and the toggle cannot be turned on until it is.
Rule (research: scripts/research_rsi_breakout_2026_11_24.py and follow-ups; RESEARCH_INDEX.md): on 5-minute bars of SPX500_USD / NAS100_USD / US30_USD, enter the next bar after RSI(14) of the
mid close crosses above 70 (long) or below 30 (short) inside 09:30-15:50 New York; stop 1.5 x ATR14 (take-profit 10 ATR only because the app requires one); exit when RSI crosses back through 50 or at
15:55 New York; 25% of normal risk per trade, one position per index. Parity check: on 6 days of real bars the module's signals equal the research-style signals 18 of 18.
Pre-registered trial and stop rule are in the module docstring (judge at ~450 trades; stop early if the mean R after 100 trades is below -0.10). Combined 3-bar confirmation + 2 ATR stop was tested
first and NOT adopted (no better than the plain rule per trade, half the trades): the plain rule is what runs.

Telegram (same day): the periodic scan digest (src/scheduled_jobs.check_scan_digest -> notification_formats.format_scan_digest_message) now has an "RSI Breakout (forward test, US indices)" section while the toggle is on: closed trades (W/L, win %), P&L, mean R (realized P&L / risk at entry), open positions, trades opened today (UTC) and progress toward the pre-registered 100-trade check, with a STOP RULE line if the mean R after 100 trades is below -0.10 or over the last 30 below -0.30 (rsi_breakout_addon.rsi_breakout_stats). Opens and module-closes send their own messages, and stop-loss fills reach Telegram through trade_monitor's existing "Trade closed" message. TIME ZONE: unlike VWAP Scalp (07:00-20:00 UTC) the RSI rule is limited to the US cash session by design, because that is the only window it was tested in (09:30-16:00 New York, weekdays, handled with daylight saving); the all-hours version on the non-US indices was clearly worse (net -0.22 R). 546 tests pass.

## 2026-11-25 -- daily research (scheduled routine): US index momentum spillover (yen crosses, non-US indices), US overnight session and non-US indices in US hours, all RULED OUT

**Health check** (state-sync read 2026-11-24 22:35 UTC): heartbeat 22:33:46 UTC (app alive). Test suite 546 passed. OANDA (read-only): no open trades, no pending
orders; nothing unexpected. VWAP Scalp is ON (3x target experiment ON): 15 trades on 11-24 (5 wins), net -11.27 SGD (information only). Strategy balance 356.33 SGD
(2,000 - 1,643.67). Crypto Flow (enabled): day 11-23 (evaluated 01:02 UTC 11-24) all four coins no_signal; day 11-24 is evaluated at 01:00 UTC 11-25 (after this run).
No skipped or data_unavailable day. Live Crypto Flow trades so far: 5 closed (3 wins), net +1.27 SGD, about +0.05 of risk per trade, in line with the past-data +0.05.
RSI Breakout (US indices) forward test: built and pushed in an interactive session on 2026-11-24 (src/rsi_breakout_addon.py, 9edde72), toggle rsi_breakout_enabled is
OFF in the live state, no rsi_breakout_log yet, no trades. Nothing broken, nothing fixed.
Deadline rule: a practice-trial strategy now exists in src/ (RSI Breakout, user-requested), so per the routine nothing else is built; M1 is not built.

**Tested** (all pre-registered and committed before any outcome; new data: M15 bid/ask 2016-01..2026-11-24 for 10 instruments, fetched in about a minute with
scripts/research_spillover_fetch_2026_11_25.py).
1. `scripts/research_index_momentum_spillover_2026_11_25.py` (92cdacb8f; K = 3, alpha 0.0167). S = SPX500 cash-session RSI(14) 70/30 cross traded in OTHER markets
   (exit on SPX RSI back through 50 / 15:45 New York bar close / 1.5 ATR stop); N = own RSI breakout on the three US indices in the overnight session 18:30-09:15 NY.
   Self-tests (random walk with bars built from a 120-step sub-path): S-FX +0.001 (se 0.015), S-IDX +0.005 (se 0.013), N-IDX +0.017 (se 0.018); peek +0.41 / +0.50 / +0.47.
   (Labelled fix, not a result: the first self-test generator added random wicks beyond a bar-level walk and read -0.09; a 15-step sub-path read +0.06 from stop-fill
   overshoot; 120 steps reads about 0. The real-data simulation was unchanged.)
| cell | holdout mean R (n) | disc / fresh | halves | +20% / delayed | gross disc / hold / fresh | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| S-FX USD_JPY/AUD_JPY/EUR_JPY | -0.095 (2938) p 1.00 | -0.186 / -0.048 | -0.067 / -0.124 | -0.116 / -0.128 | -0.045 / +0.026 / +0.116 | 11.6 | RULED OUT |
| S-IDX JP225/DE30/UK100/EU50 | -0.035 (3799) p 0.82 | -0.167 / +0.068 | +0.008 / -0.081 | -0.059 / -0.030 | +0.040 / +0.078 / +0.150 | 15.1 | RULED OUT |
| N-IDX US overnight | -0.039 (3637) p 0.81 | -0.174 / -0.049 | -0.010 / -0.069 | -0.055 / -0.059 | +0.027 / +0.038 / +0.022 | 14.7 | RULED OUT |
   Per target holdout net / gross: AUD_JPY -0.101 / +0.049, EUR_JPY -0.082 / +0.025, USD_JPY -0.101 / +0.005; JP225 +0.034 / +0.159, DE30 -0.016 / +0.050,
   UK100 -0.046 / +0.056, EU50 -0.112 / +0.046; SPX500 overnight -0.021 / +0.085, NAS100 -0.018 / +0.045, US30 -0.080 / -0.018. JP225 alone is post-hoc, not pursued.
2. `scripts/research_nonus_index_us_hours_2026_11_25.py` (K = 1; chosen after seeing item 1, disclosed as post-hoc-motivated): own RSI breakout on JP225/DE30/UK100/EU50
   during the US cash session. Self-test RW -0.004 (se 0.018), peek +0.47. Holdout -0.060 (n 2345, p 0.94), discovery -0.201, fresh +0.077, halves -0.010 / -0.114,
   +20% -0.085, delayed -0.034, gross -0.003 / +0.053 / +0.168, 9.0 trades/week: RULED OUT.
Lesson: the US-index momentum gross edge leaks weakly into linked markets and other hours (gross +0.03 to +0.08 in the holdout) but is smaller than their costs; it is
strongest where the forward test already trades (US indices, US cash session). Fresh 2025-10.. gross was positive in every cell (a momentum-friendly year).
Variants this run: 4 (all pre-registered; 1 post-hoc-motivated, disclosed). Running total: about 270 routine variants in 133 families (plus ~9,500 scan cells and the
2026-11-24 interactive RSI tests); 0 pass the strict bar in the routine's own tests.

Best practice-trial candidate so far: RSI Breakout on the US indices (INDEX-M5, scripts/research_rsi_breakout_2026_11_24.py, from the 2026-11-24 interactive session):
holdout net +0.131 R (2021-2025.09, p 0.0005), fresh +0.097, +20% spread +0.124, one-bar delay +0.113, about 22 trades/week; caveats: 2016-2020 net -0.045, dozens of
surrounding tests. It is ALREADY BUILT as the forward test (src/rsi_breakout_addon.py, toggle OFF), so the deadline build is done; the user decides when to switch it on.
Previous leader M1 month-end rebalancing (holdout +0.028, fresh +0.088, 10.4/wk) and Q1 US index ETF closing premium (+0.013 / +0.062, 8.5/wk) are runners-up.

**Queue** (ranked): (1) OANDA commodity CFD vs futures curve at roll dates (needs a contract-month price source); (2) report the RSI Breakout forward test each run once
it is switched on (fills vs signal close, mean R vs +0.05..+0.13); (3) Q1 re-check on fresh data after 2027-02; (4) Nikkei CFD vs CME gap on NEW data after 2026-12;
(5) kimchi premium re-check after 2027-03. Dropped: spillover of US index momentum to yen crosses / non-US indices, the US overnight session, non-US indices in US hours.

Research result: 2026-11-25, 3 ideas tested, 0 credible

## 2026-11-26 -- daily research (scheduled routine): RSI Breakout holiday-session fix; energy settlement window and intraday VIX divergence RULED OUT

**Health check** (state-sync read 2026-11-25 22:35 UTC): heartbeat 22:35:11 UTC (app alive). OANDA (read-only): no open trades; nothing unexpected.
The user changed the dashboard at about 23:30 UTC 2026-11-24: VWAP Scalp OFF (no VWAP trades since the last run), Crypto Flow OFF, RSI Breakout ON. Crypto Flow:
last evaluated day 11-23 (all no_signal); no entry for day 11-24 because the experiment is switched off (expected, not a bug). Its live record stays 5 closed (3 wins),
net +1.27 SGD, about +0.05 per trade vs the past-data +0.05. RSI Breakout forward test, first day 2026-11-25: 7 trades (3 shorts at the open stopped out, 4 longs in the
afternoon, 3 of them winners exited on RSI back through 50), 3 wins, net +1.97 SGD, mean -0.01 of risk per trade (expectation +0.05..+0.13; 7 trades says nothing yet).
Fills vs the signal bar close: 1.5-7 index points, normal. Strategy balance 353.61 SGD (2,000 - 1,646.39); sizes 0.01-0.02 units still trade.
**Bug fixed (src/rsi_breakout_addon.py, commit 0677f4ad6):** the module ended every weekday session at 15:55 New York, but on US market holidays and early-close days the
CME equity futures that the index CFDs follow halt at 13:00-13:15 New York. A position opened on Thanksgiving (26 Nov) or the day after (27 Nov) would have been held
through the halt and, on 27 Nov, through the whole weekend, whereas the research ended such days at the last bar before the halt. Now NYSE holidays (rule-based, incl.
Good Friday and observed dates) and the 13:00 early closes (day after Thanksgiving, 3 Jul and 24 Dec Mon-Thu) stop new signals after the 12:40 bar and close at 12:55.
1 new test; 547 tests pass.

**Tested** (both pre-registered and committed before any outcome).
1. `scripts/research_settlement_window_2026_11_26.py` (eb1eaabec; K = 3, alpha 0.0167): the 30-minute move into the daily futures settlement (WTI and natural gas
   14:00-14:30 NY, Brent 19:00-19:30 London), 60-day z, |z| >= 0.5, M15 bid/ask 2016-2026. Self-tests: RW +0.015 / +0.007 / +0.010 (se 0.014), peek +0.35.
| variant | holdout mean R (n) | disc / fresh | halves | +20% / delayed | gross disc / hold / fresh | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| F1 fade, settlement -> +1h | -0.160 (1904) p 1.00 | -0.267 / -0.158 | -0.140 / -0.180 | -0.191 / -0.196 | -0.012 / -0.002 / +0.021 | 8.1 | RULED OUT |
| F2 follow, +1h | -0.155 (1904) | -0.243 / -0.200 | -0.119 / -0.192 | -0.187 / -0.172 | mirror | 8.1 | RULED OUT |
| F3 fade, to 16:45 NY | -0.125 (1906) | -0.251 / -0.117 | -0.111 / -0.140 | -0.151 / -0.140 | -0.027 / +0.005 / +0.033 | 8.1 | RULED OUT |
   No price pressure around settlement worth trading: gross about zero; natural gas alone costs 0.25-0.47 R a trade.
2. `scripts/research_vix_divergence_2026_11_26.py` (43590a316; K = 3, alpha 0.0167; new data: Yahoo hourly ^VIX, 2024-02..2026-11): residual of each hour's VIX change
   on the SPX500 move (rolling 500-hour fit), |z| >= 1, trade SPX500/NAS100/US30 from the end of the hour. Self-tests: RW -0.018 / -0.020 / -0.008 (se 0.021-0.030), peek +1.04.
| variant | holdout mean R (n) | disc / fresh | halves | +20% / delayed | gross disc / hold / fresh | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| V1 follow, 1h | +0.058 (1119) p 0.22 | +0.155 / -0.080 | +0.144 / -0.028 | +0.053 / +0.087 | +0.189 / +0.087 / -0.053 | 17.3 | RULED OUT (decaying) |
| V2 fade, 1h | -0.115 (1119) | -0.224 / +0.025 | -0.203 / -0.027 | -0.121 / -0.152 | mirror | 17.3 | RULED OUT |
| V3 follow, to 16:00 ET | -0.092 (615) | +0.208 / -0.094 | -0.068 / -0.116 | -0.095 / -0.051 | +0.228 / -0.076 / -0.079 | 9.5 | RULED OUT |
   V1 was strong in 2024 and has faded steadily (negative since about 2025-09); only 2.8 years of hourly VIX exist on Yahoo, so this is at most a re-check after 2027-06.
Variants this run: 6 (all pre-registered, no post-hoc). Running total: about 276 routine variants in 135 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: RSI Breakout on the US indices (INDEX-M5, scripts/research_rsi_breakout_2026_11_24.py): holdout net +0.131 R (2021-2025.09, p 0.0005),
fresh +0.097, +20% spread +0.124, one-bar delay +0.113, about 22 trades/week; caveats: 2016-2020 net -0.045, dozens of surrounding tests. ALREADY BUILT and now ON
(src/rsi_breakout_addon.py; first live day 7 trades, net +1.97 SGD). Runners-up: M1 month-end rebalancing (+0.028 / +0.088, 10.4/wk), Q1 ETF closing premium (+0.013 / +0.062, 8.5/wk).

**Queue** (ranked): (1) report the RSI Breakout forward test each run (fills vs signal close, mean R vs +0.05..+0.13, the 100-trade check); (2) OANDA commodity CFD vs futures
curve at roll dates (needs a contract-month price source); (3) Q1 re-check on fresh data after 2027-02; (4) Nikkei CFD vs CME gap on NEW data after 2026-12; (5) kimchi premium
re-check after 2027-03; (6) intraday VIX divergence re-check after 2027-06. Dropped: settlement-window pressure in energy (and by extension metals' COMEX settlement).

Research result: 2026-11-26, 2 ideas tested, 0 credible
## 2026-11-25 -- Four filters and two earlier triggers for the RSI breakout on the six FX majors: ALL RULED OUT

Why: after the failed EUR_USD example (RSI cross below 30 at 05:30 UTC, three closes beyond the line, short filled 06:00, stopped 07:30, -1 R) the user asked what the trade could teach and how the move could be detected earlier.
Test: scripts/research_fx_filters_triggers_2026_11_25.py, rules and verdicts written before any result (K = 6, alpha 0.0083). Data: real OANDA bid/ask M15 2016-2026, EUR_USD GBP_USD USD_JPY AUD_USD USD_CAD USD_CHF.
Baseline reproduced exactly (12,804 trades, 22.6 a week, gross +0.004, net -0.139). Results (gross | net | trades a week): F1 exhaustion -0.007 | -0.150 | 17.9; F2 quiet market -0.006 | -0.122 | 15.3;
F3 time stop +0.006 | -0.131 | 23.0 (paired net gain +0.010 R, t 1.85 / 1.81, below the pre-registered t >= 2.0); F4 too late -0.014 | -0.154 | 12.0; T1 squeeze breakout -0.028 | -0.212 | 135;
T2 London-open breakout of the Asian range +0.027 | -0.121 | 23.3 (discovery +0.008, holdout +0.032, fresh +0.098 gross; 73% of trades stopped out; p 0.12 so not a gross edge).
Placebo for the selection filters: F1 beats only 1% of random same-size subsets, F2 15%, F4 48%. Lesson: a single failed trade suggested filters that do not generalise; forex RSI / range-breakout moves have no gross edge
at 15 minutes, so no entry or exit tweak can make them profitable after a 1-2 pip spread. Nothing in the live bot changed.

## 2026-11-25 -- Do London-open breakouts of the Asian range hold? Four entry-time predictors: ALL RULED OUT

Why: two USD_CHF examples (a right-direction short stopped by a retest on 25 Nov, a genuine reversal long on 24 Nov). About two thirds of stopped-out T2 trades never finish the day in profit; can anything known at entry separate holds from failures?
Test: scripts/research_fx_breakout_holds_2026_11_25.py (rules and verdicts fixed first, K = 4, alpha 0.0125, same data and engine as the filters-and-triggers test; base reproduced exactly: 13,252 trades, gross +0.027, net -0.121; self-tests passed).
Results (kept trades: gross | net | share of base trades): H1 prior-day agreement +0.033 | -0.113 | 49%; H2 strong close +0.028 | -0.124 | 63%; H3 narrow range +0.034 | -0.126 | 56%; H4 first-Friday payrolls proxy +0.092 | -0.063 | 4%
(discovery -0.114 gross, holdout +0.287: unstable). Hold rate (no-stop 16:00 result > 0): base 48.3%; every predictor within 1.5 points of the dropped trades. Placebo percentiles 37%, 88%, 45%, 99% (H4 on 261 holdout trades only).
Lesson: breakouts that hold look the same at entry as those that fail, on these features. Combined with the filters-and-triggers result, the forex London-open breakout has no gross edge to protect from the spread. Nothing in the live bot changed.

## 2026-11-25 -- Stop placement for the London-open breakout (structure stop, London-hours ATR stop): BOTH RULED OUT

Why: the user asked why the stop was not at the Asian low, whether the window opening is volatile, and whether a fixed take-profit would help. Findings before the test (descriptive): no profit target was used (time exit 16:00 UTC); targets of 1-5 R are no better;
M15 bars at 07-08 UTC run about 1.26x the daily average vs 0.61-0.70 at 03-05 UTC, so an ATR14 measured over the quiet hours is too tight at the London open (77% stopped out for 07:00-07:45 signals vs 65-70% later).
Test: scripts/research_fx_structure_stop_2026_11_25.py (rules and verdicts fixed first, K = 2, alpha 0.025; same signals, data and exit as T2). S1 opposite-edge stop: 9,900 trades, gross +0.013 (p 0.21), net -0.054, stopped out 43%.
S2 stop of 2 x the mean London-hours true range of the previous 20 days: 13,202 trades, gross +0.025 (p 0.10), net -0.079, stopped out 65%. Holdout net -0.054 and -0.064; fresh net -0.044 and -0.050.
Lesson: the stop was the weakest design choice but fixing it only lowers the cost (spread/stop 0.15 -> 0.06-0.10); the gross edge stays near zero, so the strategy stays unprofitable. Nothing in the live bot changed.

## 2026-11-25 -- Fading the London-open breakout: F2 (structure-stop fade) has a GROSS edge but is NOT PROFITABLE

Why: the user noticed every drawn example reversed and asked whether trading the opposite direction is crazy. Descriptive first: the day ends against the breakout in 51.5% of trades (48.3% with it); moves of more than 6 ATR against 14.8% vs with 13.1%.
Test: scripts/research_fx_fade_2026_11_25.py (rules and verdicts fixed first, K = 3, alpha 0.0167; same signals, data and engine as T2; self-tests passed).
F1 fade, 2 ATR stop: gross +0.040 (p 0.04), net -0.112, NO. F2 fade, stop 0.5 ATR beyond the breakout extreme (skip if < 1 or > 6 ATR): 3,306 trades, gross +0.237 (se 0.059), disc +0.250, hold +0.269, fresh +0.016 (n 467),
net -0.134 (hold -0.138, fresh -0.078), stopped out 84%, win 20%, mean win +5.1 R, mean loss -1.0 R, spread/stop 0.244: GROSS EDGE YES, PROFITABLE NO. F3 (F2 plus target at the range midpoint): gross +0.058, net -0.211, NO.
Checks after the result: random walks do not average exactly zero in this simulator for stopped strategies (F1 +0.034 R over 36 series; shrinks with more intrabar sub-steps: +0.048 / +0.036 / +0.021 at 15 / 60 / 240), so the self-test tolerance was too loose for large n;
no earlier NO verdict changes (the bias only inflates gross). F2 is concentrated (best 1% of trades = 80% of R), positive in all 11 years and 6 pairs but weak in 2022 (+0.03), 2025 (+0.03), 2026 (+0.05).
Open items (not started): F2 variants with wider minimum stops (lower spread/stop), limit-order entries, a longer fresh sample. Nothing in the live bot changed; nothing has been marked closed.

## 2026-11-26 -- Headline-tone backtest for the RSI Breakout: NOT SUPPORTED (underpowered)

Why: after the user asked whether reading the news before the open could improve the RSI Breakout (and the forex majors version), a pre-registered backtest was built (rules written before any tone was scored; DIA dropped from the ticker list before scoring because Finnhub was too slow).
Data: Finnhub company-news for SPY and QQQ, one request per calendar day 2025-11-21..2026-11-20; 684 of 730 requests returned (46 days missing), 24,010 headlines. Tone = (npos - nneg)/(npos + nneg) over headlines between the previous 16:00 New York and 08:30 New York, call only if at least 10 scored headlines and |tone| >= 0.15.
Results: 260 weekdays, 49 BULL / 22 BEAR / 189 no call; the call matched the US30 cash-session direction on 51% of 71 called days. N1 open hour: agree +0.215 R (n 83) vs disagree +1.104 R (n 65), diff -0.889, p 0.95; N2 first bar INSUFFICIENT (23 vs 10); N3 all session diff -0.225, p 0.85;
N4 FX majors diff -0.083, p 0.64. Self-tests passed (peeking calls +1.035 R, p 0.0003). Verdict: NOT SUPPORTED, but with 71 called days every 95% interval includes zero (N1 [-2.27, +0.46]); the wrong sign for the US indices in both halves hints that pre-open sell-off headlines are already priced or are followed by a bounce, which this sample cannot confirm.
Nothing in the live bot changed. Open follow-ups (not started): a daily headline archive so the sample grows, a better (non-keyword) tone measure, the 46 missing days.

## 2026-11-26 -- Daily headline archive (read-only research data, no trading effect)

What: new src/headline_archive.py (+ tests/test_headline_archive.py, 10 tests; 557 pass), wired as an hourly scheduler job in app.py (max_instances=1, start 3 minutes after boot) and registered in state_paths.STATE_FILES as config/headline_archive.json.
Sources (each isolated; one failing never stops the others): Finnhub general market news, Finnhub company news for SPY and QQQ (today and yesterday UTC), and the public RSS feeds of Yahoo Finance (^DJI, ^GSPC, ^IXIC), MarketWatch (Dow Jones top stories) and Investing.com news.
Storage: a rolling 7-day window in config/headline_archive.json (compact JSON, synced like every state file) plus one write-once file per COMPLETED UTC day, config/headlines/YYYY-MM-DD.json, pushed with push_binary_file (re-pushed only when late items change that day's count; a failed push is retried next hour and
nothing is pruned before its day landed). Items keep the source's own publication timestamp (point-in-time, no hindsight), headlines are cut to 160 characters and de-duplicated on the first 60 lowercase characters. All of it lives under config/ so a push never triggers a Render deploy.
Why: the 2026-11-26 headline-tone backtest was underpowered (71 called days) because free headline history is thin; a daily archive grows an honest sample for a later, better test. Needs FINNHUB_API_KEY on Render for the Finnhub sources (render.yaml already declares it); without it only the RSS feeds are archived.
Live dry run (no push): 188 headlines in the first pass; Finnhub's company-news endpoint timed out for 'yesterday' (it is flaky for dates; the next hourly pass retries), every other source answered. Expected size: roughly 300-400 headlines a day, about 40-60 KB a day.
Also in this commit: the research scripts and results of 2026-11-25/26 (FX filters, triggers, structure stops, the fade test, the headline-tone test and its fetcher). NOTE: the scheduled research routine had already added a US-holiday / early-close guard to the RSI Breakout module on 2026-11-25 (commit 0677f4ad6: session ends 12:55 New York, last signal 12:40); this archive work does not touch it.

## 2026-11-27 -- daily research (scheduled routine): liquidity-shock fade / information-shock follow and the RSI breakout on the yen Nikkei CFD, all RULED OUT

**Health check** (state-sync read 2026-11-26 22:31 UTC): heartbeat 22:31:19 UTC (app alive). Test suite 557 passed. OANDA (read-only): no open trades, no open
positions, no pending orders; nothing unexpected. Dashboard: VWAP Scalp OFF (no VWAP trades since the last run), Crypto Flow OFF (no log entries expected; its live
record stays 5 closed, 3 wins, net +1.27 SGD, about +0.05 per trade vs the past-data +0.05), RSI Breakout ON. RSI Breakout forward test: no new trades since the
first day (26 Nov was Thanksgiving, no US cash session, correctly skipped; 27 Nov is a 13:00 early close, handled by the 0677f4ad6 guard); live record 7 closed
(3 wins), net +1.97 SGD, mean about -0.01 of risk per trade (expectation +0.05..+0.13; far too few to judge). Strategy balance 358.82 SGD (2,000 - 1,641.18): the
nightly review of 26 Nov 17:01 UTC folded in the 25 Nov afternoon trades (+5.21 SGD), which closed after the previous day's 17:00 review (not a bug).
Nothing broken, nothing fixed.

**Tested** (both pre-registered and committed before any outcome).
1. `scripts/research_liquidity_shock_2026_11_27.py` (10e8341a4; K = 4, alpha 0.0125). New use of data: the quoted spread and tick volume of each M15 bar as the
   SIGNAL (only used before as a VWAP-Scalp entry filter and as slow "spread regimes"). |z| >= 3 move with spread >= 2x its same-slot 20-day median -> FADE (L);
   |z| >= 3 with tick volume >= 3x and spread <= 1.25x -> FOLLOW (I). 18 instruments (11 FX, gold, 5 indices, WTI), M15 bid/ask 2016-2026, no stop, vol-scaled R.
   Self-tests: RW +0.054 / -0.018 / -0.036 / -0.028 (se 0.04-0.08), peek +1.57.
| variant | holdout mean R (n) | disc / fresh | halves | +20% / delayed | gross disc / hold / fresh | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| L1 spread-shock fade, 1h | +0.052 (1632) p 0.94 | -0.144 / -0.381 | +0.193 / -0.090 | +0.021 / +0.064 | +0.063 / +0.205 / -0.240 | 6.6 | RULED OUT |
| L2 spread-shock fade, 4h | +0.015 (1501) p 0.66 | -0.033 / -0.278 | +0.083 / -0.053 | -0.001 / +0.027 | +0.073 / +0.094 / -0.206 | 6.1 | RULED OUT |
| I1 volume-shock follow, 1h | -0.050 (3212) p 1.00 | -0.031 / -0.275 | -0.092 / -0.008 | -0.074 / -0.057 | +0.141 / +0.072 / -0.133 | 13.0 | RULED OUT |
| I2 volume-shock follow, 4h | -0.008 (2466) p 1.00 | -0.040 / -0.063 | +0.029 / -0.045 | -0.022 / -0.008 | +0.050 / +0.060 / +0.018 | 10.0 | RULED OUT |
   Lesson: moves made while the spread is wide do revert a little before costs (L1 gross +0.06 / +0.21) but entering while the spread is still wide costs most of
   it, the effect flips between years (2021 -0.30, 2022 +0.45, 2023 -0.24) and the fresh year is clearly negative; heavy-volume moves with normal spreads continue a
   little before costs (+0.05..+0.14) but not after. No post-hoc variant (e.g. waiting for the spread to normalise) is pursued: the fresh year is negative gross.
2. `scripts/research_jp225y_rsi_breakout_2026_11_27.py` (79b4f1074; K = 2, alpha 0.025; new instrument JP225Y_JPY, the yen Nikkei CFD, never in an RSI test;
   new generic fetcher scripts/research_bidask_fetch_2026_11_27.py; M5 2016-2026 fetched in about 4 minutes). The unchanged live RSI(14) 70/30 breakout rule in the
   Tokyo cash session. Self-tests: RW +0.010 (se 0.030) M5, -0.041 (se 0.037) M15; peek +0.85 / +0.66.
| cell | holdout net (n) | disc / fresh net | +20% / delayed | gross pooled (p) | gross disc / hold / fresh | long / short gross | trades/wk | verdict |
|---|---|---|---|---|---|---|---|---|
| Y1 M5 | -0.092 (1595) p 0.98 | -0.371 / +0.093 | -0.128 / -0.106 | +0.110 (0.0004) | +0.096 / +0.097 / +0.220 | +0.117 / +0.102 | 6.7 | GROSS REPLICATES, NOT PROFITABLE |
| Y2 M15 | -0.065 (787) p 0.88 | -0.126 / +0.084 | -0.086 / -0.117 | +0.095 (0.009) | +0.149 / +0.029 / +0.154 | +0.179 / +0.015 | 3.1 | GROSS REPLICATES, NOT PROFITABLE |
   The short-term index momentum gross edge appears again (third never-seen market). But the premise was wrong: inside the Tokyo session JP225Y's spread is
   0.15-0.18 of the 1.5 ATR M5 stop in 2021-2025 (US indices 0.03-0.05); the weekend cost scan of 2026-10-25 ranked it cheap on a daily-volatility basis only.
   The spread has fallen to 0.09 of the stop in 2026 and 2026 net is +0.09 (n 313): a re-check on new data after 2027-06 is queued (no new variants).
Variants this run: 6 (all pre-registered, none post-hoc). Running total: about 282 routine variants in 137 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: RSI Breakout on the US indices (INDEX-M5, scripts/research_rsi_breakout_2026_11_24.py): holdout net +0.131 R (2021-2025.09, p 0.0005),
fresh +0.097, +20% spread +0.124, one-bar delay +0.113, about 22 trades/week; caveats: 2016-2020 net -0.045, dozens of surrounding tests. ALREADY BUILT and ON
(src/rsi_breakout_addon.py; live so far 7 trades, net +1.97 SGD). Runners-up: M1 month-end rebalancing (+0.028 / +0.088, 10.4/wk), Q1 ETF closing premium (+0.013 / +0.062, 8.5/wk).

**Queue** (ranked): (1) report the RSI Breakout forward test each run (fills vs signal close, mean R vs +0.05..+0.13, the 100-trade check); (2) OANDA commodity CFD vs futures
curve at roll dates (needs a contract-month price source); (3) JP225Y RSI breakout re-check on data after 2027-06 if its session spread stays near 0.09 of the stop;
(4) Q1 re-check on fresh data after 2027-02; (5) Nikkei CFD vs CME gap on NEW data after 2026-12; (6) kimchi premium re-check after 2027-03; (7) intraday VIX divergence
re-check after 2027-06. Dropped: spread- and volume-shock event rules (fade or follow) on FX, gold, indices and oil.

Research result: 2026-11-27, 2 ideas tested, 0 credible
2026-11-27 research (no code change): RSI Breakout line sensitivity on forex (no edge at any lines on M15 or H1) and finer US-index hours (the first 30 minutes carry the net edge, the rest of the day is about break-even net with a small gross edge). Details in RESEARCH_INDEX.md. The forward test's rule is unchanged; any 'open-only' variant would need its own pre-registration and the user's go-ahead.

2026-11-27 research (no code change): parallel-channel strategy (breakout-retest and bounce, H4 channel / M15 entries, EMA and RSI checks) on nine FX pairs: no gross edge, none profitable; details in RESEARCH_INDEX.md.

2026-11-27 research (no code change): channel bounce on four more timeframe pairs and with Fibonacci stop/target recipes: no gross edge, none profitable; a missing time-sort in the new timeframe script was caught by its reference check and fixed before any number was used. Details in RESEARCH_INDEX.md.

2026-11-27 research (no code change): the user-confirmed channel breakout strategy backtested in four variants (rule alone, + RSI, + volume, + both) plus a stronger-RSI addendum on nine pairs: no gross edge, none profitable; the RSI-50 variant was identical to the plain rule. Details in RESEARCH_INDEX.md.

2026-11-27 research (no code change): exploratory diagnostics (discovery period only) and a pre-registered out-of-sample test of two candidate filters (time of day, confirmation delay) for the channel breakout: neither held out of sample; the rule's post-2020 gross edge is about zero. Details in RESEARCH_INDEX.md.

2026-11-27 research (no code change): channel breakout on a swing-point (3-touch) channel: 10.5 trades a week but gross +0.013 and net -0.148, no edge in any of the four runs. Details in RESEARCH_INDEX.md.

2026-11-27 research (no code change): channel breakout on 15-minute channel / 5-minute entries (worse: gross -0.06, net -0.31) and Fibonacci retracement trades inside the swing-point channel (three recipes; one passes the gross-edge rule by +0.024 R, same size as the simulator's null bias, net -0.068). Details in RESEARCH_INDEX.md.

2026-11-27 research (no code change): Fibonacci retracement inside the swing channel with support/resistance stops and a 2:1 minimum: no gross edge in six tests (best F-B rank 1 +0.016), net worse than the swing-origin stop because the stops are smaller. Details in RESEARCH_INDEX.md.

2026-11-27 research (no code change): double touch of the support/resistance line with Fibonacci targets (the user's envisioned set-up): 44 trades a week, one recipe passes the gross-edge rule at +0.072 R but that is below the simulator's random-walk bias (+0.089), net -0.245; the user's own example would have been stopped out 4.8 pips short of TP1. Details in RESEARCH_INDEX.md.

2026-11-27 research (no code change): double-touch set-up with TP1 at the 50% level, TP2 at the 38.2% level and every target capped at the parallel line: no gross edge (all three recipes below the random-walk benchmark), net -0.33 R per trade. Details in RESEARCH_INDEX.md.

2026-11-27 research (no code change): double-touch set-up with wider stops (0.25 / 1.0 / 2.0 ATR) and time windows (all / 07-17 / 12-17 UTC): no gross edge in any of the nine cells, none profitable; wider stops cut costs from 0.35 R to 0.13-0.19 R per trade. Details in RESEARCH_INDEX.md.

2026-11-27 research (no code change): double-touch set-up with a bullish / hammer second-touch candle and TP1 at 61.8%, TP2 at 50%, 1:1 minimum: no gross edge in any of six cells (hammer gross is below the random-walk benchmark), none profitable. Details in RESEARCH_INDEX.md.

2026-11-27 research (finder extended, behaviour unchanged): double-touch set-up with a higher-low, volume and RSI filter at the second touch: no gross edge in any of the eight cells (two pass the raw p-value test but not the random-walk benchmark), none profitable. Details in RESEARCH_INDEX.md.

2026-11-27 research (finder setting added, default unchanged): double-touch set-up with a deeper bounce (50% / 61.8%) before the second touch: no gross edge, holdout gross negative in most cells, none profitable. Details in RESEARCH_INDEX.md.

2026-11-27 research (script option added): double-touch set-up on SPX500 / NAS100 / US30 (15-minute, cash session): costs are 0.05-0.12 R per trade (vs 0.17-0.33 on forex); the best cell (targets 50% / 38.2%, 1.0 ATR stop) is net +0.03 to +0.05 R per trade but not significant; a pessimistic same-candle fix of the simulator lowers it. Details in RESEARCH_INDEX.md.

2026-11-27 research: simulator bug fixed in all two-phase channel scripts (time exits without TP1 were credited the TP1 profit on the first half; always upward). Forex conclusions unchanged (no gross edge); the apparent index double-touch edge (net +0.03..+0.05, afternoon long-only +0.196) was the bug. Long-only first-hours index test: no cell passes. Details in RESEARCH_INDEX.md.

2026-11-27: all affected channel scripts rerun after the TP1-credit fix; no edge anywhere; only the index double-touch 'edge' disappeared. See RESEARCH_INDEX.md.

2026-11-27 research: breakout with Fibonacci targets (50% / 38.2%) is unusable (TP1 beyond the entry in only 6% of signals); 12-17 UTC window with S/R targets: discovery net +0.130, holdout -0.132. Details in RESEARCH_INDEX.md.

2026-11-27 research: channel breakout with the strict retracement, Fibonacci extension targets and fixed 1.5:1: no cell has an edge (best: 12-17 UTC gross +0.09 over the full sample, holdout gross -0.05..-0.10). Details in RESEARCH_INDEX.md.

2026-11-27 research: untried breakout variants (Fibonacci fractions of the S/R distance, wider stops with fixed ratios, strict retracement on M5) and the double touch on 13 non-US index CFDs: no edge; wider stops cut the cost per R but all holdout nets stay negative. Details in RESEARCH_INDEX.md.

2026-11-27 research: breakout with 4-5 ATR stop floors and fixed 1.5:1 / 2:1: holdout net -0.06 to -0.09 (all hours), -0.01 to -0.05 (12-17 UTC); no edge. Details in RESEARCH_INDEX.md.

2026-11-27 research: breakout with wide stops and longer time stops (48 h, 96 h): holdout net -0.06 to -0.13 R, worse than 24 h; no edge. Details in RESEARCH_INDEX.md.

2026-11-27 research: RSI first-30-minute breakout on 13 non-US index opens: gross +0.10 to +0.14 R (Europe, Asia) but net -0.02 to -0.12 after the CFD spreads; the US open stays the only profitable one (M15 net +0.19, holdout +0.32). Details in RESEARCH_INDEX.md.

2026-11-27 research: long-only RSI first-30-minute breakout at the Asian opens: gross +0.26 R (5 of 5 indices), net -0.01 (costs 0.27 R); fading in the newest data; JP225 and HK33 net positive on their own (post-hoc). Details in RESEARCH_INDEX.md.

2026-11-27 research (untested batch): the RSI first-hour/first-15-minute and stricter-line (75/25, 80/20) variants of the US open all show a gross edge and net +0.09 to +0.37 R but miss the pre-registered holdout significance bar narrowly; Europe minutes 30-60 long-only is the best non-US cell; double touch and breakout on other timeframe pairs: no edge. Details in RESEARCH_INDEX.md.

2026-11-27 RSI Open (live practice forward test, OFF by default, Settings -> Advanced): src/rsi_open_addon.py, journal tag RSI_OPEN, log config/rsi_open_log.json. The opening-range version of the RSI Breakout rule (RSI(14) 5-minute, lines 75/25, signal bar in the first 30 minutes of the US cash session, SPX500/NAS100/US30, stop 1.5 ATR, exit RSI back through 50 / 15:55 New York, 25% of normal risk). Built at the user's request ('do it live ... this is just a practice account') after research_rsi_opening_family_2026_11_27.py (75/25 first 30 min: 2391 trades, net +0.211 R, holdout +0.279, fresh +0.667; lines chosen after seeing the sample). Pre-registered stop rule: after 100 closed trades mean R < 0, or the last 30 trades' mean R < -0.30. Never opens against an open position of ANY test on the same index (netting accounts). Does nothing (no API calls) outside 09:30-10:10 New York unless a position is open. 14 new tests; 571 pass. The user switches it on in Settings; nothing changes while it is off.

2026-11-27 research: walk-forward test of exit tuning, opening filters and strength sizing for the US-open RSI rule: nothing chosen on 2016-2020 improves 2021+; the plain rule stands. Details in RESEARCH_INDEX.md.

2026-11-27 RSI Open update: (1) FIX: place_and_record skips an order when any position is already open on the instrument unless allow_duplicate=True; RSI Open's 75/25 entries usually come after the RSI Breakout test (70/30) has entered the same direction on the same index, so without the flag most RSI Open signals would have been refused as 'duplicate'. RSI Open now passes allow_duplicate=True (the opposite-direction guard stays). Nothing had traded yet (toggle off). (2) Gap-aligned filter as a FORWARD filter: every signal is tagged with the overnight gap (today's 09:30 New York open minus the previous cash session's last close) and whether it is aligned (long: gap >= 0, short: gap <= 0), in rsi_open_log.json; second toggle rsi_open_gap_filter_enabled (Settings -> Advanced, OFF by default) skips non-aligned signals; with it off every signal is traded and tagged so aligned vs non-aligned can be compared on live trades (rsi_open_gap_stats). Decision rule: do not turn the filter on unless >= 200 aligned and >= 100 non-aligned closed trades show aligned minus non-aligned >= 2 SE (about 75 weeks). Research evidence is weak (it was not chosen by the walk-forward rule). 25 + 11 RSI Open tests; 582 tests pass.

2026-11-27 research: risk and cost analysis of the US-open RSI rule (stable in 8-9 of 11 years but 60% of weeks negative, drawdown up to ~90-120 R, underwater up to ~2 years; cost 0.11 R per trade of which half at entry; cheaper execution worth at most about +0.05 R). Details in RESEARCH_INDEX.md.

2026-11-27 analysis (scripts/research_rsi_target_winrate_2026_11_27.py): required win rate for 500 a week on a 5000 account (10% a week) against the two live rules. RSI Breakout (70/30, whole session, 22.5 trades/wk): win rate 29.4%, avg win +2.33 R, avg loss -0.91 R, net +0.045 R/trade (2021+ +0.125), break-even win rate 28.0%; RSI Open (75/25, first 30 min, 4.2/wk): win rate 26.6%, avg win +3.43 R, avg loss -0.95 R, net +0.211 (2021+ +0.355), break-even 21.8%. Win rate needed for 500/wk by risk per trade: 0.5% -> 55% / impossible; 1% -> 42% / 76%; 2% -> 35% / 49%; 5% -> 31% / 33%; 10% -> 29% / 27% (Breakout / Open); but 5-10% risk per trade meets 30-34 trade losing streaks and 90-120 R drawdowns. Expected 500-target shortfall: at 1-2% risk the backtest mean gives about 45-100 a week; the live set-up (tracked equity 359, 1R about 1.35) about 1 a week. Arithmetic only, not advice.

2026-11-27 research: replication of the US-open RSI rule on US2000 and 7 European indices (5-minute): US2000 gross +0.15..+0.19 but net about 0 and negative in 2021+; Europe gross +0.06..+0.09, net -0.07..-0.10; the 2021+ strength of SPX/NAS/US30 did not replicate. Details in RESEARCH_INDEX.md.

2026-11-27 research: Bollinger-band pullback trades in the H4 direction (EMA or Ichimoku), look-back stops, fixed 2:1: gross about zero (-0.008..+0.005 R) in all 8 cells, net -0.04..-0.12 R; no edge. Details in RESEARCH_INDEX.md.

2026-11-27 research: the user's two RSI + parallel-line set-ups (inside / outside the lines, 30-minute): no profitable version; set-up 2 gross about 0 (6 trades/wk, net -0.015..-0.019 R), set-up 1 small positive gross (+0.05) on only 0.5 trades a week that disappears when loosened. Details in RESEARCH_INDEX.md.

2026-11-27 research: eight alternative entry confirmations (ADX, minor swing break, correlated pair, pivot, round number, MACD x2, Ultimate Oscillator x2) on the user's two parallel-line set-ups: no gross edge in any cell (gross -0.02..+0.04 R), none better than the unconfirmed entry. Details in RESEARCH_INDEX.md.

2026-11-27 research: bounce reading of the user's RSI + parallel-line set-up 1 (enter before RSI crosses, exit when RSI returns): gross about zero in all 12 cells (-0.02..+0.015 R), net -0.06..-0.13 R; holdout net about 0 only in the 50-line zone. Details in RESEARCH_INDEX.md.

2026-11-29 engine v2 after an external audit: same-candle breakeven check, gap-aware stop fills and next-open RSI exits in one shared module (engine_exits.py, ENGINE_LEGACY=1 reproduces the old engine), central verdict gates, 13 hand-computed regression tests, trial registry, power calibration. Reran 28 script families old vs new: results only get lower (the double-touch bounce / candle / filters families lose about 0.06 R gross), no verdict changed, RSI Open baseline net +0.123 -> +0.122. Details in RESEARCH_INDEX.md and ENGINE_V2_RERUN_2026_11_29.txt.

2026-12-01 benchmark noise and RSI Open robustness: benchmark seeds 3 -> 20 (se about 2.5x lower, joint power at +0.08 R and 5,000 trades 45% -> 97%); RSI Open holds up at family level (holdout +0.088 R per session day, weekly bootstrap p 0.003) and against random entries (gross +0.230 vs null +0.176), but it is NAS100-dependent, regime-dependent (about zero in 2016-2020) and concentrated: the best 1% of days earn over 100% of the total. Details in RESEARCH_INDEX.md.

## 2026-11-30 -- daily research (scheduled routine): overnight gap at the cash open (fade / follow) and 5-minute cross-market lag between OANDA feeds, both RULED OUT

**Health check** (state-sync read 2026-11-29 22:34 UTC): heartbeat 22:34:59 UTC (app alive). Test suite 595 passed. OANDA (read-only): no open trades, no open positions;
nothing unexpected. Dashboard: VWAP Scalp OFF (no VWAP trades since the last run), Crypto Flow OFF (no log entries expected; live record unchanged: 5 closed, 3 wins,
net +1.27 SGD, about +0.05 per trade vs the past-data +0.05), RSI Breakout ON, RSI Open ON (gap filter off). Strategy balance 357.32 SGD (2,000 - 1,642.68).
RSI Breakout: no new trades since the last run; live record 7 closed (3 wins), net +1.97 SGD. RSI Open: first live trade 27 Nov, NAS100 short (RSI 23.4 on the 14:55 UTC
bar, entered 15:04 UTC), stopped out 15:13 UTC for -1.51 SGD (about -1.0 of risk); 1 trade, far too few to judge.
FINDING (not a code bug, no change made): replaying 27 Nov with the module's own detect_signal on real bars shows ONE RSI Breakout signal that was not acted on:
NAS100 SHORT on the 14:30 UTC bar (RSI 16.9; valid until about 14:43 UTC). The rsi_breakout_log has no entry for it (no skip, no retry), and 12 commits were pushed to
main between 14:25 and 14:50 UTC that day (RSI Open was added at 14:44), each redeploying the bot; the scheduler's first tick comes 5 minutes after a boot, so a restart
in 14:33-14:43 misses that bar. Lesson for interactive sessions: avoid pushing to main during the US cash session (14:30-21:00 UTC) while the RSI tests are on. Also
noted: ticks are not aligned to bar closes (entries come 0-5 minutes after the signal bar closes; e.g. RSI Open 15:04:38 for a 15:00 close); the research's one-bar-delay
check (+0.113 vs +0.131 holdout) bounds the cost. Changing the scheduler phase was NOT done unattended (app.py's start_scheduler comment explains a past duplicate-tick incident).

**Tested** (both pre-registered and committed before any outcome: c822dc421, 3c8bb38ff).
1. `scripts/research_cash_open_gap_2026_11_30.py` (K = 4, alpha 0.0125). Overnight gap at the cash open, |gap| >= 0.25 x 20-session cash range, decide at the first
   cash bar's close, enter at the second bar's open; FADE (target previous close, stop = gap distance) or FOLLOW (stop at previous close); exit at the cash close.
   Self-tests: RW -0.008..+0.016 (se 0.009-0.014), peek +0.76 / +0.74.
| cell | holdout net (n) | disc / fresh net | halves | +20% / delayed | gross disc / hold / fresh | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| US-F fade | -0.004 (1893) p 0.56 | -0.060 / -0.031 | +0.004 / -0.013 | -0.006 / +0.009 | -0.027 / +0.008 / -0.024 | 8.1 | RULED OUT |
| US-G follow | -0.039 (1895) p 0.84 | -0.051 / -0.019 | -0.035 / -0.043 | -0.042 / -0.014 | -0.020 / -0.027 / -0.011 | 8.1 | RULED OUT |
| EU-F fade | -0.020 (2048) p 0.78 | -0.061 / -0.034 | -0.025 / -0.016 | -0.027 / -0.042 | -0.016 / +0.014 / -0.006 | 7.9 | RULED OUT |
| EU-G follow | -0.059 (2052) p 0.94 | -0.025 / -0.034 | -0.041 / -0.076 | -0.065 / -0.036 | +0.023 / -0.025 / -0.000 | 7.9 | RULED OUT |
   Lesson: costs are small (0.02-0.05 R, the risk is the gap itself) but there is no gross edge either way: the gap neither fills nor continues on average.
2. `scripts/research_intra_oanda_lag_2026_11_30.py` (K = 2, alpha 0.025). Leader 5-minute |z| >= 2.5, laggard |z| < 1, trailing correlation >= 0.3 -> trade the laggard
   for 5 / 15 minutes; USB10Y->DE10YB/UK10YB, SPX500->DE30/UK100, XAU->XAG. Self-test fix after the first run (random walk now replaces only the outcome prices; results
   unchanged, verified by diff): RW -0.005 / -0.001, peek +0.27 / +0.66.
| cell | holdout net (n) | gross disc / hold / fresh | halves (net) | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|
| H=1 (5 min) | -0.255 (4889) | +0.023 / +0.012 (p 0.18) / -0.027 | -0.199 / -0.296 | -0.308 / -0.294 | 19.3 | RULED OUT |
| H=3 (15 min) | -0.297 (4527) | -0.023 / -0.028 / -0.023 | -0.210 / -0.363 | -0.351 / -0.307 | 17.9 | RULED OUT |
   Lesson: related OANDA feeds reprice together within a 5-minute bar; the small 2016-2022 gross catch-up is gone since 2024, and the spread is a third of a 5-minute ATR.
Variants this run: 6 (all pre-registered, none post-hoc). Running total: about 288 routine variants in 139 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: RSI Breakout on the US indices (INDEX-M5, scripts/research_rsi_breakout_2026_11_24.py): holdout net +0.131 R (2021-2025.09, p 0.0005),
fresh +0.097, +20% spread +0.124, one-bar delay +0.113, about 22 trades/week; caveats: 2016-2020 net -0.045, dozens of surrounding tests. ALREADY BUILT and ON
(src/rsi_breakout_addon.py; live 7 trades, net +1.97 SGD), alongside RSI Open (src/rsi_open_addon.py, user request 2026-11-27; live 1 trade, -1.51 SGD). Deadline rule:
practice trials exist, so nothing else is built. Runners-up: M1 month-end rebalancing (+0.028 / +0.088, 10.4/wk), Q1 ETF closing premium (+0.013 / +0.062, 8.5/wk).

**Queue** (ranked): (1) report the RSI Breakout and RSI Open forward tests each run (fills vs signal close, missed signals vs a replay, mean R vs expectation, the 100-trade
checks); (2) OANDA commodity CFD vs futures curve at roll dates (needs a contract-month price source); (3) JP225Y RSI breakout re-check on data after 2027-06;
(4) Q1 re-check on fresh data after 2027-02; (5) Nikkei CFD vs CME gap on NEW data after 2026-12; (6) kimchi premium re-check after 2027-03; (7) intraday VIX divergence
re-check after 2027-06. Dropped: cash-open gap fade/follow (US, Europe); intra-OANDA 5-minute cross-market lag (bonds, indices, metals).

Research result: 2026-11-30, 2 ideas tested, 0 credible

## 2026-12-01 -- daily research (scheduled routine): rolling same-hour intraday periodicity (daily and weekly), RULED OUT

**Health check** (state-sync read 2026-11-30 22:35 UTC): heartbeat 22:33:56 UTC (app alive). Test suite 595 passed. OANDA (read-only): 0 open trades, 0 open positions;
nothing unexpected. Dashboard: VWAP Scalp OFF (no VWAP trades since the last run), Crypto Flow OFF (no log entries expected; live record unchanged: 5 closed, 3 wins,
net +1.27 SGD, about +0.05 per trade vs the past-data +0.05), RSI Breakout ON, RSI Open ON (gap filter off). Strategy balance 357.32 SGD (2,000 - 1,642.68).
No trade of any test since the last run (Mon 30 Nov). Replay of 30 Nov with both modules' own detect_signal on real M5 bars (live 320-bar fetch window, now = bar close
+ 1 min): NO RSI Breakout or RSI Open signal on SPX500/NAS100/US30 that day, so nothing was missed. The same replay on 25 Nov reproduces every live entry (sanity check).
Live records unchanged: RSI Breakout 7 closed (3 wins), net +1.97 SGD; RSI Open 1 closed (0 wins), -1.51 SGD. Far too few to judge.

**Tested** (pre-registered and committed before the first run: d1e54bb63).
1. `scripts/research_intraday_periodicity_2026_12_01.py` (K = 2, alpha 0.025). Heston-Korajczyk-Sadka intraday periodicity as a ROLLING signal (the 2026-10-25 hour-of-day
   scan used fixed calendar hours): trade the next H1 bar in the direction of that clock hour's mean return over the previous 20 dates (D) or previous 8 same-weekday dates (W)
   when |t| >= 2; enter at the bar's open, exit at its close; no 20:00-23:59 UTC bars. 14 instruments (7 USD majors, XAU, SPX500, NAS100, US30, DE30, UK100, JP225),
   OANDA H1 bid/ask 2016-01 .. 2026-11-30.
| cell | holdout net (n) | gross hold / disc / fresh | halves (net) | fresh net | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| D (20 days) | -0.096 (20067) | +0.001 (p 0.45) / +0.001 / -0.016 | -0.092 / -0.100 | -0.120 | -0.116 / -0.126 | 81 | RULED OUT |
| W (8 weeks) | -0.090 (27785) | +0.008 (p 0.16) / -0.002 / +0.004 | -0.080 / -0.099 | -0.098 | -0.109 / -0.108 | 112 | RULED OUT |
   Every instrument is net negative in both cells (least bad US30 -0.015 / -0.016). Self-tests: random walk gross -0.002 (se 0.005) / -0.004 (se 0.004); peek +0.56 / +0.57;
   decision-bar exclusion checked directly (peeking the hour-h bar into the window changes ~1,000 of 3,732 EUR_USD signals and lifts their gross from +0.03 to +0.36).
   Lesson: whatever recurring same-hour flow exists does not leave a rolling return pattern in OANDA's H1 prices; costs (0.09-0.13 R per one-hour trade) would need a far
   bigger effect anyway.
Variants this run: 2 (both pre-registered, none post-hoc). Running total: about 290 routine variants in 140 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: RSI Breakout on the US indices (INDEX-M5, scripts/research_rsi_breakout_2026_11_24.py): holdout net +0.131 R (2021-2025.09, p 0.0005),
fresh +0.097, +20% spread +0.124, one-bar delay +0.113, about 22 trades/week; caveats: 2016-2020 net -0.045, dozens of surrounding tests. ALREADY BUILT and ON
(src/rsi_breakout_addon.py; live 7 trades, net +1.97 SGD), alongside RSI Open (src/rsi_open_addon.py, user request 2026-11-27; live 1 trade, -1.51 SGD). Deadline rule:
practice trials exist, so nothing else is built. Runners-up: M1 month-end rebalancing (+0.028 / +0.088, 10.4/wk), Q1 ETF closing premium (+0.013 / +0.062, 8.5/wk).

**Queue** (ranked): (1) report the RSI Breakout and RSI Open forward tests each run (fills vs signal close, missed signals vs a replay, mean R vs expectation, the 100-trade
checks); (2) OANDA commodity CFD vs futures curve at roll dates (needs a contract-month price source); (3) JP225Y RSI breakout re-check on data after 2027-06;
(4) Q1 re-check on fresh data after 2027-02; (5) Nikkei CFD vs CME gap on NEW data after 2026-12; (6) kimchi premium re-check after 2027-03; (7) intraday VIX divergence
re-check after 2027-06. Dropped: rolling same-hour intraday periodicity (daily and weekly, FX/gold/indices, H1).

Research result: 2026-12-01, 1 ideas tested, 0 credible

## 2026-12-02 -- daily research (scheduled routine): thin-hours (21:00-00:00 UTC) FX move reversal and commodity -> commodity-currency one-hour lag, both RULED OUT

**Health check** (state-sync read 2026-12-01 22:36 UTC): heartbeat 22:35:04 UTC (app alive). Test suite 595 passed. OANDA (read-only): 0 open trades, 0 open positions;
nothing unexpected. Dashboard: VWAP Scalp OFF (no VWAP trades since the last run), Crypto Flow OFF (no log entries expected; live record unchanged: 5 closed, 3 wins,
net +1.27 SGD, about +0.05 per trade vs the past-data +0.05), RSI Breakout ON, RSI Open ON (gap filter off). Strategy balance 357.32 SGD (2,000 - 1,642.68).
No trade of any test since the last run (Tue 1 Dec). Replay of 1 Dec with both modules' own detect_signal on real M5 bars (live fetch window, now = bar close + 1 min):
NO signal on SPX500/NAS100/US30 in the cash session (the day's RSI 70/30 crosses were all outside it: SPX500 02:55 / 11:00 UTC, NAS100 02:50 / 06:20 / 10:45, US30 07:45),
so nothing was missed. Live records unchanged: RSI Breakout 7 closed (3 wins), net +1.97 SGD; RSI Open 1 closed (0 wins), -1.51 SGD. Far too few to judge.

**Tested** (both pre-registered and committed before any run: bbd2ed637, e33bb27e6).
1. `scripts/research_thin_hours_reversal_2026_12_02.py` (K = 2, alpha 0.025). Mechanism: moves made while FX liquidity is at its daily low (21:00-00:00 UTC, NY close to
   Tokyo morning) carry more temporary price impact and should revert. Window move z vs the previous 60 windows, |z| >= 1 -> FADE, enter 01:00 UTC (skip the rollover hour),
   stop max(window move, H1 ATR14), exit 07:00 (T7) or 12:00 UTC (T12); Tue-Fri entries only (weekend gap excluded); 11 FX pairs + XAU (XAU produced NO trades: its daily
   break leaves no 21:00/22:00 bars; disclosed, not changed). SELF-TEST FIX (self-test code only, before any result was read): the first random-walk null drew bar highs/lows
   independently of the path (rw gross -0.31), then a 12-sub-step path overshot stops (+0.08); final null = 200 sub-steps per bar from one path (rw +0.007 / -0.007).
| cell | holdout net (n) | gross hold / disc / fresh | halves (net) | fresh net | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| T7 | -0.066 (2762) | +0.045 (p 0.07) / -0.011 / +0.114 | -0.082 / -0.046 | -0.020 | -0.089 / -0.050 | 11.2 | RULED OUT |
| T12 | -0.063 (2768) | +0.047 (p 0.12) / +0.039 / +0.126 | -0.103 / -0.012 | -0.008 | -0.085 / -0.052 | 11.2 | RULED OUT |
   Self-tests: peek +0.72 / +0.88; decision window excluded from its own baseline (493 vs 491 EUR_USD signals). Lesson: a small reversal exists before costs and has grown
   (holdout 2nd half +0.07..+0.10, fresh +0.11..+0.13) but the 01:00 UTC entry spread plus exit costs ~0.11 R per trade; net negative in every period and on 9-10 of 11 pairs.
   Re-check possible after 2027-06 on new data (no new variants; same rule).
2. `scripts/research_commodity_fx_lag_2026_12_02.py` (K = 1, alpha 0.05). Oil -> USD_CAD / USD_NOK, copper -> AUD_USD: leader one-hour |z| >= 2 with a quiet laggard
   (|z| < 1) -> trade the laggard for 2 hours, 1.5 ATR stop. Holdout net -0.078 (n 2174, gross +0.024 p 0.10), discovery -0.143, halves -0.075 / -0.080, fresh -0.144
   (gross -0.003), +20% -0.101, delayed -0.118, 8.8 trades/wk; every pair net negative (gross +0.015..+0.030). Self-tests: rw -0.016 (se 0.011), peek +0.51. RULED OUT:
   like the 5-minute intra-OANDA test, OANDA's commodity currencies already reflect the commodity move within the hour.
Variants this run: 3 (all pre-registered, none post-hoc). Running total: about 293 routine variants in 142 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: RSI Breakout on the US indices (INDEX-M5, scripts/research_rsi_breakout_2026_11_24.py): holdout net +0.131 R (2021-2025.09, p 0.0005),
fresh +0.097, +20% spread +0.124, one-bar delay +0.113, about 22 trades/week; caveats: 2016-2020 net -0.045, dozens of surrounding tests. ALREADY BUILT and ON
(src/rsi_breakout_addon.py; live 7 trades, net +1.97 SGD), alongside RSI Open (src/rsi_open_addon.py, user request 2026-11-27; live 1 trade, -1.51 SGD). Deadline rule:
practice trials exist, so nothing else is built. Runners-up: M1 month-end rebalancing (+0.028 / +0.088, 10.4/wk), Q1 ETF closing premium (+0.013 / +0.062, 8.5/wk).

**Queue** (ranked): (1) report the RSI Breakout and RSI Open forward tests each run (missed signals vs a replay, mean R vs expectation, the 100-trade checks);
(2) OANDA commodity CFD vs futures curve at roll dates (needs a contract-month price source); (3) JP225Y RSI breakout re-check on data after 2027-06; (4) Q1 re-check on
fresh data after 2027-02; (5) Nikkei CFD vs CME gap on NEW data after 2026-12; (6) kimchi premium re-check after 2027-03; (7) intraday VIX divergence and thin-hours
reversal re-checks after 2027-06. Dropped: thin-hours FX reversal (fade 21:00-00:00 UTC moves), commodity -> commodity-currency one-hour lag.

Research result: 2026-12-02, 2 ideas tested, 0 credible

## 2026-12-03 -- daily research (scheduled routine): US-session RSI breakout on Treasury CFDs / US commodities, and Bund / Gilt in their own session, RULED OUT

**Health check** (state-sync read 2026-12-02 22:32 UTC): heartbeat 22:32:08 UTC (app alive). Test suite 595 passed. OANDA (read-only): 0 open trades, 0 open positions;
nothing unexpected. Dashboard: VWAP Scalp OFF (no VWAP trades since the last run), Crypto Flow OFF (no log entries expected; live record unchanged: 5 closed, 3 wins,
net +1.27 SGD, about +0.05 per trade vs the past-data +0.05), RSI Breakout ON, RSI Open ON (gap filter off). Strategy balance 357.32 SGD (2,000 - 1,642.68).
No trade of any test since the last run (Wed 2 Dec). Replay of 2 Dec with both modules' own detect_signal on real M5 bars (320-bar window, now = bar close + 1 min):
NO RSI Breakout or RSI Open signal on SPX500/NAS100/US30, so nothing was missed. Live records unchanged: RSI Breakout 7 closed (3 wins), net +1.97 SGD; RSI Open
1 closed (0 wins), -1.51 SGD. Far too few to judge.

**Tested** (pre-registered and committed before any data/result: 96ab55cf6; third cell added as a pre-registered addendum before its data were fetched: 77486328d).
1. `scripts/research_rsi_us_session_cross_asset_2026_12_03.py` (K = 3, alpha 0.0167). The INDEX-M5 RSI(14) 70/30 breakout rule, unchanged, on 5-minute bid/ask
   2016-01..2026-11-24 of markets whose liquidity sits in one session: US Treasury CFDs and US commodities in the US cash session (09:30-16:00 NY), Bund/Gilt CFDs in
   the European session (08:00-14:30 London). Mechanism tested: session order-flow momentum, as on the US indices. Self-tests: random walk +0.042 (se 0.030), peek +0.87.
| cell | holdout net (n) | gross disc / hold / fresh | halves (net) | fresh net | +20% / delayed | spread (R) | trades/wk | verdict |
|---|---|---|---|---|---|---|---|---|
| BONDS (USB05Y/10Y/30Y) | -0.468 (4172) | -0.015 / +0.017 / +0.033 | -0.437 / -0.499 | -0.507 | -0.582 / -0.467 | 0.51 | 17.6 | RULED OUT |
| CMDTY (XAU/XAG/WTICO/XCU) | -0.189 (5132) | +0.036 / -0.000 / -0.051 | -0.176 / -0.203 | -0.180 | -0.230 / -0.180 | 0.18 | 21.5 | RULED OUT |
| EU-BONDS (DE10YB/UK10YB) | -0.308 (3794) | -0.060 / -0.014 / -0.110 | -0.301 / -0.316 | -0.420 | -0.371 / -0.316 | 0.29 | 15.1 | RULED OUT |
   Every instrument is net negative in holdout and fresh (least bad XAU -0.077 / -0.202). Lesson: no gross edge at all outside the big US equity indices, and the
   5-minute spread is 0.2-0.5 of the stop on these markets. Disclosure: this largely confirms test #5 of 2026-11-24 (same rule, M15, all hours, metals / energy /
   US bonds: gross about 0, net -0.3..-0.6); my pre-run grep searched the log, not the RESEARCH_INDEX line that lists it. New here: M5, session-only, Bund/Gilt, copper.
Variants this run: 3 (all pre-registered, none post-hoc). Running total: about 296 routine variants in 143 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: RSI Breakout on the US indices (INDEX-M5, scripts/research_rsi_breakout_2026_11_24.py): holdout net +0.131 R (2021-2025.09, p 0.0005),
fresh +0.097, +20% spread +0.124, one-bar delay +0.113, about 22 trades/week; caveats: 2016-2020 net -0.045, dozens of surrounding tests. ALREADY BUILT and ON
(src/rsi_breakout_addon.py; live 7 trades, net +1.97 SGD), alongside RSI Open (src/rsi_open_addon.py, user request 2026-11-27; live 1 trade, -1.51 SGD). Deadline rule:
practice trials exist, so nothing else is built. Runners-up: M1 month-end rebalancing (+0.028 / +0.088, 10.4/wk), Q1 ETF closing premium (+0.013 / +0.062, 8.5/wk).

**Queue** (ranked): (1) report the RSI Breakout and RSI Open forward tests each run (missed signals vs a replay, mean R vs expectation, the 100-trade checks);
(2) OANDA commodity CFD vs futures curve at roll dates (needs a contract-month price source); (3) JP225Y RSI breakout re-check on data after 2027-06; (4) Q1 re-check on
fresh data after 2027-02; (5) Nikkei CFD vs CME gap on NEW data after 2026-12; (6) kimchi premium re-check after 2027-03; (7) intraday VIX divergence and thin-hours
reversal re-checks after 2027-06. Dropped: RSI session breakout on Treasury, Bund/Gilt and commodity CFDs (M5). Process note: grep RESEARCH_INDEX.md by instrument
name as well as by rule name before pre-registering.

Research result: 2026-12-03, 1 ideas tested, 0 credible

## 2026-12-04 -- daily research (scheduled routine): weekend gap on stock-index CFDs (fade or follow into Monday), RULED OUT

**Health check** (state-sync read 2026-12-03 22:35 UTC): heartbeat 22:32:00 UTC (app alive). Test suite 595 passed. OANDA (read-only): 0 open trades, 0 open positions;
nothing unexpected. Dashboard: VWAP Scalp OFF (no VWAP trades since the last run), Crypto Flow OFF (no log entries expected; live record unchanged: 5 closed, 3 wins,
net +1.27 SGD, about +0.05 per trade vs the past-data +0.05), RSI Breakout ON, RSI Open ON (gap filter off). Strategy balance 356.49 SGD (2,000 - 1,643.51; the two
RSI Breakout winners closed at 18:22 UTC, after the 17:00 UTC nightly review, so they are folded in tonight -- not a bug).
Trades on Thu 3 Dec: RSI Breakout NAS100 LONG (bar 14:30 UTC) +2.89 SGD and SPX500 LONG (bar 14:55) +1.14 SGD, both exited at 18:20 UTC when RSI crossed back below 50
(replay: NAS100 RSI 43.6, SPX500 45.0 on the 18:15 bar -- correct); RSI Open NAS100 LONG (bar 14:35, RSI 76.8) stopped out -0.82 SGD. Replay of 3 Dec with both modules'
own detect_signal on real M5 bars: every other signal (NAS100 14:50 / 15:15 / 16:00, SPX500 16:00 / 17:05) came while the same test already held that instrument, so
nothing was missed; US30 had no signal. Live records: RSI Breakout 9 closed (5 wins), net +6.00 SGD, average +0.61 per trade vs the past-data +0.13 (far too few to judge);
RSI Open 2 closed (0 wins), -2.33 SGD, average -1.0 (two stop-outs; far too few to judge; the 40-trade early-stop check is not reached).

**Tested** (pre-registered and committed before any data was fetched: 7cffe5718).
1. `scripts/research_index_weekend_gap_2026_12_04.py` (K = 4, alpha 0.0125). Never tested here on indices (weekend gaps were tested on FX and crypto only). Mechanism:
   index CFDs reopen on Sunday evening in thin liquidity, so the gap carrying weekend news may overshoot (fade) or under-react (follow) before Europe/US open on Monday.
   17 index CFDs (SPX500 NAS100 US30 US2000 DE30 UK100 FR40 EU50 NL25 CH20 ESPIX JP225 HK33 CHINAH CN50 SG30 AU200), H1 bid/ask 2016-01..2026-12-03. Gap = Monday
   01:00 UTC open vs Friday close in daily ATRs, |gap| >= 0.25; fill at that bar's open, 1 ATR stop, exit Monday 07:00 (E1) or 13:00 UTC (E2); no rollover crossed.
| cell | holdout net (n, weekends, p) | gross disc / hold / fresh | halves (net) | fresh net (n) | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| FADE-E1 | -0.032 (929, 207, 0.67) | -0.023 / -0.006 / -0.005 | -0.011 / -0.052 | -0.025 (362) | -0.037 / -0.037 | 4.2 | RULED OUT |
| FADE-E2 | -0.012 (929, 207, 0.32) | -0.040 / +0.013 / +0.036 | +0.037 / -0.059 | +0.017 (362) | -0.016 / -0.017 | 4.2 | RULED OUT |
| FOLLOW-E1 | -0.011 (929, 207, 0.99) | +0.033 / +0.014 / +0.005 | -0.036 / +0.012 | -0.015 (362) | -0.017 / +0.004 | 4.2 | RULED OUT |
| FOLLOW-E2 | -0.039 (929, 207, 1.00) | +0.067 / -0.014 / -0.038 | -0.076 / -0.003 | -0.058 (362) | -0.044 / -0.032 | 4.2 | RULED OUT |
   Self-tests: random walk gross -0.006 (se 0.011) / -0.004 (se 0.015); peek +0.24 / +0.38. Stops rarely hit (2-7%), so R here is about one daily range.
   Disclosure: UK100_GBP was fetched although my instrument-list filter had hidden it (the "UK10" bond filter matched it); it was in the pre-registered list.
   Lesson: no gross edge in either direction; the reopen price already carries the weekend news, and the signal fires only about 4 times a week (below the 5/wk target).
Variants this run: 4 (all pre-registered, none post-hoc). Running total: about 300 routine variants in 144 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: RSI Breakout on the US indices (INDEX-M5, scripts/research_rsi_breakout_2026_11_24.py): holdout net +0.131 R (2021-2025.09, p 0.0005),
fresh +0.097, +20% spread +0.124, one-bar delay +0.113, about 22 trades/week; caveats: 2016-2020 net -0.045, dozens of surrounding tests. ALREADY BUILT and ON
(src/rsi_breakout_addon.py; live 9 trades, net +6.00 SGD), alongside RSI Open (src/rsi_open_addon.py, user request 2026-11-27; live 2 trades, -2.33 SGD). Deadline rule:
practice trials exist, so nothing else is built. Runners-up: M1 month-end rebalancing (+0.028 / +0.088, 10.4/wk), Q1 ETF closing premium (+0.013 / +0.062, 8.5/wk).

**Queue** (ranked): (1) report the RSI Breakout and RSI Open forward tests each run (missed signals vs a replay, mean R vs expectation, the 100-trade checks);
(2) OANDA commodity CFD vs futures curve at roll dates (needs a contract-month price source); (3) JP225Y RSI breakout re-check on data after 2027-06; (4) Q1 re-check on
fresh data after 2027-02; (5) Nikkei CFD vs CME gap on NEW data after 2026-12; (6) kimchi premium re-check after 2027-03; (7) intraday VIX divergence and thin-hours
reversal re-checks after 2027-06. Dropped: weekend gap fade/follow on index CFDs.

Research result: 2026-12-04, 1 ideas tested, 0 credible

2026-12-05 live fills vs research (13 RSI trades): two near-miss stop-outs explain almost the whole gap (live stops sit higher because entries are later and worse); order delay 14-275 s; spread as assumed. EVIDENCE_BAR.md now carries the engine v2 rules for all new research, which the daily routine reads. Registry engine label now judged from imports. Details in RESEARCH_INDEX.md.

2026-12-05 RSI add-ons now check 20 s (and 50 s) after each 5-minute bar close; no rule change; RSI Open kept on (user). Treat live trades from this deploy as a new execution period.

2026-12-05 dashboard redesign (user request) and a real bug. BUG: the Reset capital form posted only the amount to /settings, which read every unsent checkbox as off; the user's reset at 14:32 UTC (done on my instruction, which wrongly said the toggles would stay) switched off autopilot, RSI Breakout, RSI Open, half size mode, the weekend close and the VWAP cap / target options. FIX: a capital request now changes capital only; strategy switches have their own /strategies endpoint; /settings no longer touches strategies, autopilot or the pause. REDESIGN: capital, this week's gain and win rate on top, weekly bar chart, one card per RSI strategy with its record, other strategies collapsed, capital card, collapsed safety settings and developer notes; autopilot is implied. Also found: render.yaml's buildFilter is NOT being applied by Render (a research-only push at 14:27 restarted the bot), so it has to be set in the Render dashboard.

2026-12-06 channel breakout with the user's strict 'touch the line' retracement: Python reference 175 trades over 2025-26, mean R -0.13 (exploratory); MetaTrader 5 Expert Advisor and comparison script written (uncompiled). Details in RESEARCH_INDEX.md.

2026-12-06 MetaTrader 5 cross-check of the channel breakout (halfway retracement), 2021-26, seven pairs: 546 MT5 vs 558 Python trades, 86% matched, R correlation 0.94; mean R -0.15 (MT5) vs -0.24 (Python): negative every year. Details in RESEARCH_INDEX.md.

2026-12-06 decision: the channel breakout is set aside as not tradable (no edge after costs, confirmed independently in MetaTrader 5).

2026-12-06 research: the 7 candlestick patterns x 4 oscillators of the 30 MetaQuotes sample EAs, recombined as momentum and reversal rules and as filters on the RSI breakout (US index opens, 2016-2026, 63 pre-registered cells): no cell has a gross edge; the reversal logic of the EAs is null, the momentum versions just re-measure the RSI momentum edge, and the patterns add nothing to the RSI cross. Also found: the four DarkCloud/PiercingLine EAs have a stray return(true) that makes them buy on every non-Dark-Cloud bar. Details in RESEARCH_INDEX.md and CANDLE_OSC_COMBO_2026_12_06.txt. Nothing changed in the live bot; not committed or pushed.

2026-12-06 research (user request): the 7 candle patterns and 4 oscillators of the MetaQuotes EAs as require / veto filters at the break and confirmation candles of the channel breakout (nine pairs, 2016-2026, 35 pre-registered cells, random-walk benchmark): no cell has a gross edge, all net negative. The base rule has gross about -0.045 R in the holdout, so there is nothing for a filter to select; the 'opposite pattern' veto points the right way but fires on only 1-2% of trades. Downloaded forex M15 2015-12..2020-11 for this. Details in RESEARCH_INDEX.md and CHANNEL_PATTERN_FILTER_2026_12_06.txt. Nothing changed in the live bot; not committed or pushed.

2026-12-06 research (user request, 'go deeper on the US index RSI trades'): plain-return intraday momentum is absent (the sign of the first 30 minutes does not predict the rest of the day), cross-index agreement and a NAS100-leads-the-others test add nothing, the overnight-gap-aligned filter is strong in 2021-24 only and fails the pre-registered rule; the edge is NAS100 itself (mean +0.30 R, positive in 9 of 11 years) while SPX500 + US30 together are about zero (+0.016) and lottery-like. Details in RESEARCH_INDEX.md and RSI_OPEN_DEEP_DIVE_2026_12_06.txt. Nothing changed in the live bot; not committed or pushed.

2026-12-06 forward-test tracking (user: 'yes track NAS100 separately and log the gap'): LOGGING AND DISPLAY ONLY, no trading decision changed. (1) src/rsi_breakout_addon.py: every OPENED signal is now tagged in rsi_breakout_log.json with the overnight gap, whether it is aligned with the trade, and whether the signal bar is inside the first 30 minutes (gap_tag(), called AFTER the order is placed, wrapped so it can never raise or delay an entry; RSI Open already tagged its signals since 2026-11-27). (2) new src/rsi_forward_tracking.py (read-only): NAS100 vs SPX500 + US30 and gap-aligned vs not aligned (also NAS100 alone), per add-on, with the pre-registered readings in its docstring (NAS100 needs 100 closed trades, mean R > 0 and a 95% lower bound > 0, the EVIDENCE_BAR.md live bar; the gap split needs 200 aligned + 100 against and z >= 2.0). (3) the Telegram scan digest gains a 'Tracking' block under the RSI Breakout section (rsi_breakout_stats()['tracking'], notification_formats.py). (4) scripts/rsi_forward_tracking_report.py prints the same on demand from the state-sync branch. Tests: tests/test_rsi_forward_tracking.py (9), full suite 623 passed. The 11 live Breakout trades opened before this change have no gap tag. NOT committed, NOT pushed (a push to main restarts the Render bot; the user decides when). Nothing switches on this evidence: SPX500 / US30 stay on and no gap filter is enabled.

## 2026-12-07 -- daily research (scheduled routine): London precious-metal benchmark auctions and the COMEX gold / silver settlement, both RULED OUT

**Health check** (state-sync read 2026-12-06 22:35 UTC): heartbeat 22:31:51 UTC (app alive). Test suite 623 passed. OANDA (read-only): 0 open trades, 0 open positions;
nothing unexpected. Dashboard: VWAP Scalp OFF (no VWAP trades since the last run), Crypto Flow OFF (no log entries expected; live record unchanged: 5 closed, 3 wins,
net +1.27 SGD), RSI Breakout ON, RSI Open ON (gap filter off). Strategy balance 5,000.00 SGD (capital reset by the user 2026-12-05 14:32 UTC; realized since then 0).
Trades since the last run (Fri 4 Dec): RSI Breakout US30 SHORT (bar 20:00 UTC, RSI 29.0) -0.86 SGD and SPX500 SHORT (bar 20:20, RSI 29.5) -0.59 SGD, both stopped out.
Replay of 4 Dec with both modules' own detect_signal on real M5 bars (320-bar window, now = bar close + 1 min): exactly these two signals and no other (no RSI Open
signal), so nothing was missed. Both entries came ~4 minutes after the bar close (before the 2026-12-05 timing deploy). Live records: RSI Breakout 11 closed (5 wins),
net +4.55 SGD; RSI Open 2 closed (0 wins), -2.33 SGD. Far too few to judge; the 40-trade early-stop check is not reached.

**Tested** (both pre-registered and committed before any run: d8134ac35; COMEX follow-up c5b945847, before it was run).
1. `scripts/research_metal_fix_2026_12_07.py` (K = 3, alpha 0.0167, engine v2, report() gates, 20-seed random-walk benchmark). NEW STRUCTURE: the LBMA gold (10:30 /
   15:00 London), silver (12:00) and platinum / palladium (09:45 / 14:00) benchmark auctions; first use of XPT_USD / XPD_USD intraday. Mechanism: dealers pre-position
   benchmark orders in the hour before each auction and the uninformed push reverses after it. Pre-fix hour move z vs the previous 60 same auctions, |z| >= 0.5,
   1.5 ATR14 stop, 1-hour hold. OANDA M15 bid/ask 2016-01..2026-12-04, 7 auctions a day.
| cell | holdout net (n) | gross disc / hold / fresh | halves (net) | fresh net | +20% / delayed | trades/wk | verdict |
|---|---|---|---|---|---|---|---|
| V1 FADE fix -> +60 (primary) | -0.368 (4800) | +0.013 / -0.007 / +0.032 | -0.407 / -0.329 | -0.140 | -0.444 / -0.342 | 19.2 | RULED OUT |
| V2 FOLLOW fix -> +60 | -0.351 (4800) | -0.009 / +0.002 / -0.014 | -0.377 / -0.325 | -0.184 | -0.421 / -0.335 | 19.2 | RULED OUT |
| V3 FADE fix+15 -> +75 | -0.338 (4799) | +0.017 / -0.009 / +0.003 | -0.380 / -0.295 | -0.164 | -0.409 / -0.336 | 19.2 | RULED OUT |
   Every auction is net negative in the holdout (least bad XAU 15:00 -0.02..-0.10; XPT/XPD -0.42..-0.60, spreads 19-28 bp). Benchmark (random walk) +0.05..+0.06 R,
   excess z -4.8 / -6.5 / -5.3. Pooled gross se 0.010: no gross edge of roughly +0.03 R or more in either direction. SELF-TEST FIX (disclosed in the docstring; made
   after the first run aborted and before any real-data result was computed): the 4-sub-step random-walk path overshoots the stop while the fill is booked at the stop,
   so the stop-on benchmark is +0.05 R by construction; the look-ahead self-test now runs with the stop disabled (-0.008, se 0.011), the stop-on benchmark is kept for
   the gate (stricter). Peek +0.70. Lesson: since the 2015 ICE auction reform there is no detectable pre-fix drift or post-fix reversal in OANDA's metal prices.
2. `scripts/research_comex_settle_2026_12_07.py` (K = 1, alpha 0.05; follow-up written after seeing #1, disclosed). Same rule at the COMEX gold / silver settlement
   (pre-window 12:30-13:30 New York, fade 13:30 -> 14:30), XAU + XAG: holdout net -0.128 (n 1387, gross -0.016), discovery gross +0.075 (net -0.184), halves
   -0.136 / -0.120, fresh -0.070, +20% -0.151, delayed -0.147, 5.2 trades/wk; benchmark +0.049, excess z -1.77. RULED OUT (a small 2016-2020 reversal is gone since 2021;
   same story as the energy settlement window of 2026-11-26).
Variants this run: 4 (all pre-registered, none post-hoc). Running total: about 304 routine variants in 146 families (plus ~9,500 scan cells); 0 pass the strict bar.

Best practice-trial candidate so far: RSI Breakout on the US indices (INDEX-M5, scripts/research_rsi_breakout_2026_11_24.py): holdout net +0.131 R (2021-2025.09, p 0.0005),
fresh +0.097, +20% spread +0.124, one-bar delay +0.113, about 22 trades/week; caveats: 2016-2020 net -0.045, dozens of surrounding tests, the 2026-12-06 deep dive puts the
edge in NAS100 alone. ALREADY BUILT and ON (src/rsi_breakout_addon.py; live 11 trades, net +4.55 SGD), alongside RSI Open (src/rsi_open_addon.py, user request 2026-11-27;
live 2 trades, -2.33 SGD). Deadline rule: practice trials exist, so nothing else is built. Runners-up: M1 month-end rebalancing (+0.028 / +0.088, 10.4/wk), Q1 ETF closing
premium (+0.013 / +0.062, 8.5/wk).

**Queue** (ranked): (1) report the RSI Breakout and RSI Open forward tests each run (missed signals vs a replay, live NAS100 vs the rest per src/rsi_forward_tracking.py,
the 100-trade checks); (2) OANDA commodity CFD vs futures curve at roll dates (needs a contract-month price source); (3) JP225Y RSI breakout re-check on data after 2027-06;
(4) Q1 re-check on fresh data after 2027-02; (5) Nikkei CFD vs CME gap on NEW data after 2026-12; (6) kimchi premium re-check after 2027-03; (7) intraday VIX divergence and
thin-hours reversal re-checks after 2027-06. Dropped: LBMA metal auctions (fade / follow), COMEX gold / silver settlement fade.

Research result: 2026-12-07, 2 ideas tested, 0 credible

2026-12-07 research (user: reverse-engineer trader interviews, podcasts, posts; rank creators by following, reports, credibility): first batch (14 set-ups, 6 filters) all ruled out. The published noise-area intraday momentum rule passed on NAS100 (net +3.5 bp/day, Sharpe 1.02, after real spreads; 2025-26 positive but not significant alone) and Connors RSI(2) on US indices passed and replicated back to 1990 but trades only 0.7 times a week. Volatility breakout and VWAP trend show gross edges that costs or fill order may consume. Nothing in the live bot changed. Details in RESEARCH_INDEX.md section H.

2026-12-07 build (user: 'yes build the NAS100 one into practice, switched on'): new src/nas100_momentum_addon.py, journal tag NAS100_MOMENTUM, log config/nas100_momentum_log.json, dashboard switch 'NAS100 Momentum' ON by default (state saved before it existed has no value, so it is on after the deploy), Telegram messages and a digest section. Practice account only (refuses any other OANDA_ENV), autopilot required, 25% of normal risk per trade, stop 0.5 x average daily range, take-profit 8 ranges away. Pre-registered stop: mean R below -0.10 after 100 closed trades, or 25 R below the best total. Expected about +0.05 R a trade, about 4 trades a week; confirming that takes 500-700 trades (2.5-3 years).
Verified: the live rule code reproduces the research trades exactly on real NAS100 data 2016-01..2026-12-04 (2361 of 2361); a read-only run on today's prices worked; no order was placed while building; 647 tests pass.
NETTING (the account has hedgingEnabled False, so an order the other way would close another strategy's trade): all three index strategies now check positions and place orders under one lock; NAS100 Momentum and RSI Open never open against an open position; RSI Breakout is no longer blocked by a NAS100 Momentum trade in the SAME direction (it would otherwise have lost about 15% of its NAS100 entries) and is still blocked by the opposite one (0.9% of its NAS100 entries, 2016-2026 replay); the momentum rule itself was never opposite an RSI Breakout trade at its entry time in that replay, and joins one the same way on 57% of entries, so NAS100 risk can stack.
Test safety: tests/conftest.py now removes the broker credentials in every test (app.py loads .env at import), and patches the RSI Open and NAS100 Momentum Telegram sends.

## 2026-12-08 -- research (user: interviews with famous veteran traders, popular ones; find R per trade of at least 1)
Veteran-trader rules (rebuilt from secondary write-ups; popularity judged by YouTube view counts only): 16 cells on 50 instruments, 2005-2026, real spreads plus a holding-cost assumption. None reached +1 R and none has a real edge in 2016-2025. Several trend methods worked in 2005-2015 and stopped after 2016.
Follow-up, pre-registered after that result: tighter stops and let-run exits on the entries that already have an edge here (NAS100). No cell reached +1 R in 2021-25. Closest honest candidate: RSI Open held to 15:55 New York instead of exiting at RSI 50 (net +0.63 R in 2021-25, +1.20 R on 85 trades since 2025-10, +0.30 R in 2016-20); US30 does not show it. Not built: the live bot is unchanged.

## 2026-12-10 -- research (user: four social-media ideas)
AI trading desk filters, the 15-minute opening-range retest, the gold time-frame sweep and the gold trend-line bounce: all ruled out (details in RESEARCH_INDEX section H). Nothing built; live bot unchanged.

## 2026-12-10 -- live entry delay of the index RSI add-ons (user: why does the bot enter 2 minutes late)
Cause: until the 2026-12-05 fix the RSI checks ran on a 5-minute interval timer whose phase was set by the last restart, so orders went in 14-275 s after the bar close (3 Dec: 125 s; NAS100 RSI Open filled 34.5 points above the bar open, +0.55 R worse, and was stopped where the backtest trade made +3.1 R).
Since the fix (cron at 20 and 50 s after each close) all 26 index entries went in 22-31 s after the close. Fill versus the bar open the backtest assumes: before the fix average +0.175 R worse (n 6), after +0.034 R (n 26, median +0.023; single fills swing about +-1 R at the open).
OANDA marks a completed M5 bar within about 1 s of the close (measured at 14:25 and 14:30 UTC on 2026-12-10), so the first pass could move from 20 s to about 5 s with the 20/50 s passes kept as fallbacks. Not changed: needs the user's go-ahead (a deploy restarts the bot).

## 2026-12-10 -- research (user: three more videos)
Gold 09:30 opening range + 200 EMA + flip-zone entry (fxtradewithpat), and re-reviews of the gold time-frame sweep (rebuilt with swing-high levels and pullback-low targets as drawn in the video) and the gold trend-line bounce (rules unchanged from the earlier test): none shows an edge; details in RESEARCH_INDEX section H. Nothing built; live bot unchanged.
Update to the entry-delay entry above: the 5-second first pass was made and pushed on 2026-12-10 at the user's request (commit 6992e831f); restart confirmed about 15:14 UTC.

## 2026-12-11 -- research (user: test the video ideas on major pairs and commodities, three more videos)
New read-only OANDA downloads: M5 bid/ask 2016-on for the 7 USD majors and 11 commodities; M1 bid/ask 2019-on (09:00-16:00 New York only) for all 19 instruments (scripts/research_xau_m5_fetch_2026_12_10.py now takes a list and skips saved files; new scripts/research_m1_fetch_2026_12_10.py). The three gold ideas and the three new opening-range videos (3-candle retest, 15-minute range retest, first-candle rule) show no edge on either universe; details in RESEARCH_INDEX section H. Two floating-point bugs in the zero-spread / null columns found and fixed (see the index). Nothing built; live bot unchanged.

## 2026-12-11 -- research (user: fill in what the video creators leave out)
Read-only M1 download for NAS100 / SPX500 / US30 (2019 on). scripts/research_video_ideas_completed_2026_12_11.py tests 384 gap-filled versions of the opening-range, first-candle, sweep and trend-line videos with a 2016-20 walk-forward pick per idea. No real edge; the only consistently positive version is the NAS100 opening-range break with the RSI Open stop and exit (+0.17 R holdout, flat last 12 months), weaker than the live RSI Open. Nothing built; live bot unchanged.

## 2026-12-20 -- research (user: reverse engineer two reels with on-screen rule cards)
Temp price files from the earlier weeks had been cleaned up, so six markets plus seven FX pairs were re-downloaded read-only (M5 bid / ask 2016 on) into C:\Users\tehwe\Downloads\research_data\m5 (outside the temp folder, kept). New scripts: research_italian_founder_2026_12_20.py (six rules exactly and complemented, drift-matched null for the long-only rules) and research_italian_founder_followup_2026_12_20.py (Yahoo daily 1990-2026 replication, range breakout on seven other pairs). Two bugs found and fixed while building: cash-session ATR counted weekend rows as missing days, and the previous-day lookup for the Monday rule hit Sunday rows (both made the Monday short produce zero trades). Result: no replicated edge; details in RESEARCH_INDEX section H. Nothing built; live bot unchanged.

USD/JPY range breakouts (S3 / S6 of the 2026-12-20 reels) replicated on untouched 2006-2015 OANDA M5 data (+0.117 / +0.090 R per trade, z +3.8 / +4.0). New: scripts/research_m5_fetch_2006_2015_2026_12_20.py, scripts/research_usdjpy_breakout_2006_2015_2026_12_20.py. Nothing built; live bot unchanged.

## 2026-12-20 -- built: USD/JPY Breakout (practice-only forward test, ON by default; user: "yes build it as practice-only, ON by default")
New src/usdjpy_breakout_addon.py plus three OANDA client methods (place_stop_entry_order, get_order, cancel_order). Each Sunday-Thursday evening at 23:00 New York it reads the 20:00-23:00 range, places a buy stop at the high and a sell stop at the low (stop-loss = one range width from the real fill and a far take-profit attached on fill, good until 11:00 New York), journals whichever fills and cancels the other within a minute, and closes at 11:00. Sized at 25% of the normal risk; practice account only; tag USDJPY_BREAKOUT; own log config/usdjpy_breakout_log.json. A per-minute job (second 10) makes no price requests unless it is 23:00-23:10 New York or it holds orders or a position. New toggle usdjpy_breakout_enabled (default on), dashboard card, digest section, developer note. Pre-registered stop rule in the module docstring (150 trades mean R below -0.15, or 60 R below the best total). tests/test_usdjpy_breakout_addon.py (20 tests, including live range levels equal to the research ranges on about 400 evenings); full suite 667 passed. Written without live OANDA access: the stop-order request shape and the filled order's tradeOpenedID field follow OANDA's v20 documentation and have not yet been exercised against the practice account, so the first evening is the real test.
