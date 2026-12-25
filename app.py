"""
Run locally with:
    python app.py
On Render, gunicorn runs this via `gunicorn --workers 1 --bind 0.0.0.0:$PORT app:app`
-- workers MUST stay at 1 (same reasoning as the sibling project: a
second worker would duplicate any scheduled background jobs added later).

Order-placement boundary: the only orders this app places are VWAP Scalp's
own scheduled, autopilot-gated trades (src/vwap_scalp_addon.py) and the
"Cancel all trades"/per-trade close buttons. Every VWAP Scalp trade passes
risk_engine.validate_trade(). True Actual/live trading additionally requires
OANDA_ENV=live set as a separate credential-level change, not just the
dashboard's Demo/Actual label -- a UI toggle alone can never turn on
real-money trading.
"""
import io
import os
import sys
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo


sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from flask import Flask, render_template, redirect, url_for, request, flash, send_file
from dotenv import load_dotenv
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from apscheduler.triggers.interval import IntervalTrigger

# override=True: this project's own .env MUST win over any ambient
# global env var of the same name. Real incident, found and fixed: a
# leftover global GITHUB_REPO from a different local project (sibling
# stock-trading repo) silently took priority over this project's config
# under python-dotenv's default override=False, causing trade_journal.xlsx
# to get pushed to the WRONG GitHub repo entirely during local testing.
load_dotenv(encoding="utf-8-sig", override=True)

from dashboard_state import (
    load_state, save_state, risk_config_from_state, phase_state_from_state, tracked_equity_live,
    DEFAULT_STRATEGY_CAPITAL, check_cold_boot_gap,
)
from autopilot import PHASE_LABELS
from market_hours import is_forex_market_open, time_until_forex_reopen, format_duration
from risk_engine import is_out_of_recommended_range
from oanda_client import OandaClient
from scheduled_jobs import run_daily_dispatcher
from github_state_sync import pull_state_from_github, github_file_url, get_sync_status
from trade_journal import (
    load_journal, total_open_risk, win_loss_counts, closed_entries, realized_pnl_since,
    weekly_gain_series, daily_gain_series, JOURNAL_XLSX_REPO_PATH,
)
from trade_monitor import check_open_trades, live_trades_view, cancel_all_open_trades, reconcile_orphan_trades
from autopilot import PhaseState
from journal_export import build_journal_workbook
from crypto_flow_addon import check_crypto_flow, CRYPTO_FLOW_TAG
from rsi_breakout_addon import (check_rsi_breakout, RSI_BREAKOUT_TAG, STATUS as RSI_BREAKOUT_STATUS, RISK_FRACTION as RSI_RISK_FRACTION,
                                NEW_YORK, signal_window_ok)
from rsi_open_addon import check_rsi_open, RSI_OPEN_TAG, STATUS as RSI_OPEN_STATUS
from nas100_momentum_addon import check_nas100_momentum, NOISE_TAG, STATUS as NOISE_STATUS
from usdjpy_breakout_addon import check_usdjpy_breakout, BREAKOUT_TAG, STATUS as BREAKOUT_STATUS
from risk_engine import risk_amount_for_trade
from dashboard_state import tracked_equity
from headline_archive import archive_headlines
from vwap_scalp_addon import (check_vwap_scalp_opportunities, vwap_scalp_pacing_snapshot, VWAP_SCALP_TAG,
                              VWAP_SCALP_PAIRS, WATCH_START_HOUR, WATCH_END_HOUR)

app = Flask(__name__)
# Only used for flash-message signing (no login, no sensitive session data
# -- same "no auth, accepted tradeoff for a personal account" posture as
# the sibling project). A fixed local default is fine for that purpose;
# set FLASK_SECRET_KEY on Render if that default bothers you.
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "claude-forex-agent-local-dev")

# Shown in the dashboard's collapsible "Developer Notes" section -- the
# 5 MOST RECENT entries only (single-liner each), most-recent-first. The
# full history lives in DEVELOPMENT_LOG.md (linked below this list on the
# dashboard) -- add one line here per notable change when it ships, and
# a fuller problem/solution/date entry there.
DEVELOPER_NOTES = [
    ("2026-12-26", "Simpler safety limits panel: the settings that matter to the running strategies are shown in plain words, the rest are folded away. "
                    "RSI take-profit moved from 10 to 100 ATR so it no longer cuts winning trades short."),
    ("2026-12-20", "New strategy, switched on: USD/JPY Breakout, a small practice forward test. Each weekday evening it takes the 20:00-23:00 New York range, places a buy "
                    "stop above it and a sell stop below it, keeps whichever fills, and is out at 11:00 New York. It held up across 21 years of history at about +0.1 R "
                    "per trade, so judging it takes close to 900 trades."),
    ("2026-12-07", "New strategy, switched on: NAS100 Momentum, a small practice forward test of a published intraday rule. It checks every half hour in the US "
                    "session and is out by the close. Expected edge is small, so judging it takes hundreds of trades."),
    ("2026-12-05", "New dashboard: capital, this week's gain and win rate at the top, a weekly gain chart, one switch per strategy with its own record, "
                    "and capital reset on its own. Fixed: the old Reset capital button also switched off autopilot, the strategies and half size mode."),
    ("2026-09-19", "Dashboard redesign: a status strip at the top (RUNNING / WAITING / PAUSED with the reason, "
                    "trades today, P&L today, open trades, time until the next allowed entry), a one-click "
                    "Pause/Resume trading button, and your safety limits (half size, risk, VWAP trade limit, "
                    "cooldown, daily loss, drawdown) in one panel. Everything else moved under Advanced with "
                    "one-line explanations; the stats and charts moved below the settings."),
    ("2026-09-19", "Removed the old base strategy's scanner and its dead code (about 15 modules): the manual "
                    "Review/Execute pages, the candidates table, News sentiment, the confidence slider, the base "
                    "on/off toggle, the per-pair scan interval and the 9:30pm 'Potential trades' message. "
                    "Scan now still works (VWAP Scalp status) and the 3-hour digest is unchanged -- its scan "
                    "count now comes from VWAP Scalp's own 5-minute ticks. Nightly review, Friday reflection, "
                    "health check and market open/close notices are unchanged."),
    ("2026-09-19", "Archived ORB Fade, Range Confluence and the VWAP Scalp live trial (real-money mirror). "
                    "Re-testing them the way they actually trade showed no edge: ORB Fade's 76.5% win rate had "
                    "dropped every trade that hit its 8-hour cap (61% of signals) -- counting them it is 51% "
                    "win and significantly negative; Range Confluence's significance came from overlapping "
                    "windows; the live trial mirrored a strategy that isn't profitable. Only VWAP Scalp remains, "
                    "on demo. The removed code is recoverable from git tag archive/strategies-pre-prune-2026-09-19."),
    ("2026-09-17", "New Settings toggle: 'VWAP Scalp daily/bucket trade cap' -- switch it off to remove the "
                    "daily and per-session trade limits entirely instead of raising the number, relying on "
                    "half-size mode + the cooldown (which always still applies) as the safety mechanism instead. "
                    "Built to collect data faster for an ongoing time-of-day pattern check -- two days running "
                    "now show the 07:00-11:00 UTC window outperforming (4/6 win both days) versus the two days "
                    "before the VWAP Scalp reversion (1/5, 1/6) -- still early, not yet conclusive."),
    ("2026-09-16", "EXPERIMENTAL REVERSION, user-approved: VWAP Scalp reverted to its 2026-09-07 configuration "
                    "(its one clearly profitable live day) to test whether new data behaves differently -- watch "
                    "window back to 07:00-20:00 UTC, the reward:risk floor / 5-day trend filter / event-day pause "
                    "all removed (none existed on 09-07). Kept: half-size mode, the 09-10 pair-priority reorder "
                    "(commodities first -- itself motivated by 09-07's result), and two unrelated bug fixes. "
                    "This is a test, not a verdict that the removed filters were wrong -- see DEVELOPMENT_LOG.md "
                    "for the full reasoning, including why the backtest predicting a 74-75% win rate for this "
                    "config isn't trusted at face value."),
    ("2026-09-12", "The journal now records the REAL OANDA fill price on every new trade's open (entry_price), "
                    "not just the pre-order price estimate -- that estimate is kept too, as decision_entry_price, "
                    "so real slippage is finally directly measurable. Found while digging into why live VWAP "
                    "Scalp results have run so far below its own backtest. No change to risk management -- SL/TP "
                    "were always computed from the signal alone, independent of this."),
    ("2026-09-12", "Friday reflection's 'Confidence weight reassessment' section now says '(base strategy "
                    "only, all-time data)' -- it was never about VWAP Scalp (the only strategy actually "
                    "trading), so it'll keep saying 'not enough data' until the base strategy trades again. "
                    "Label-only change, no behavior affected."),
    ("2026-09-11", "VWAP Scalp now pauses ALL new entries for the whole day on known high-impact news days "
                    "(US CPI, US NFP, FOMC, ECB) -- today's US CPI day lost -$157 broadly across pairs, and a "
                    "narrow pause window around the exact release barely helped (checked first). The calendar "
                    "is hardcoded through Dec 2026 and needs periodic refreshing as new dates are published."),
    ("2026-09-11", "VWAP Scalp now skips a fade that bets against an already-established 5-day price trend "
                    "(>=2% move) -- the full-week review found real news-driven trends (BOJ/ECB) behind a big "
                    "share of last week's losses, all counter-trend fades. You'll see a one-liner in the "
                    "periodic digest when this fires: 'trend filter: skipped ...'."),
    ("2026-09-11", "Fixed a real bug: local test runs were leaking fake data into the OTHER (options-agent) "
                    "project's live GitHub repo via a leftover GITHUB_TOKEN/GITHUB_REPO in this machine's shell "
                    "environment. Tests can no longer reach real GitHub credentials at all now. That other "
                    "project's trade_journal.xlsx currently has fake test rows in it -- flagged separately, "
                    "not fixed here since it needs your input to recover correctly."),
    ("2026-09-11", "VWAP Scalp now logs same-tick 'ties' -- when two+ pairs signal at once and the priority "
                    "order picks a winner, the loser is now recorded (config/vwap_scalp_tie_log.json), not just "
                    "silently dropped. Previously there was no way to tell 'lost a tie' apart from 'never had a "
                    "signal' from the trade journal alone -- this makes the commodities-first reorder actually "
                    "measurable going forward."),
    ("2026-09-10", "Added cold-boot gap detection: if the process comes back after 10+ minutes of nothing "
                    "(a Render free-tier sleep, usually from a missed UptimeRobot ping), you now get an "
                    "immediate Telegram alert naming the gap length instead of silently losing hours of "
                    "trading with no explanation. Diagnosed a real 11-hour gap today this way -- the fix was "
                    "prompted by that, not the other way around."),
    ("2026-09-10", "VWAP Scalp's CAD_JPY/EUR_JPY/CHF_JPY weak-hour exclusion (04:00-07:00 UTC) removed -- "
                    "re-tested against a full year of data and the original 180-day weakness didn't replicate; "
                    "all 3 now land in the same range as every other pair in that bucket. They trade normally "
                    "there again."),
    ("2026-09-10", "Removed the unconditional stack-trace dump from every Telegram send -- it was added to "
                    "chase a since-unrepeated 'duplicate send' incident, was never gated behind a flag, and "
                    "was working against the digest-declutter fix above by spamming a full traceback to "
                    "stdout on every single message. No change to the actual send behavior."),
    ("2026-09-10", "Telegram digest decluttered: reward:risk floor skips no longer shown (routine, not "
                    "actionable), and breaker messages with a live drifting percentage (drawdown/daily-loss) "
                    "now group by category instead of exact string, so repeats collapse to one line with a "
                    "count instead of a wall of near-identical single-occurrence lines."),
    ("2026-09-10", "Max drawdown breaker now has real Settings visibility -- an on/off toggle plus an "
                    "adjustable percentage, right under Daily loss limit, with a collapsed one-liner "
                    "explaining the difference (daily resets nightly; drawdown never resets on its own). "
                    "It used to be a pure code constant with no Settings presence at all."),
    ("2026-09-10", "VWAP Scalp's pair-check order now puts commodities (XAU/XAG/WTICO/BCO) first -- the "
                    "full-year backtest showed them strongest in every session, but they sat LAST in the "
                    "list, so they structurally lost every same-tick tie to a major or JPY cross regardless "
                    "of either signal's own quality. Ties now favor the pairs the data says are strongest."),
    ("2026-09-10", "Fixed the max-drawdown breaker's own \"reset from the dashboard\" having no dashboard "
                    "control that actually did it -- Reset capital never touched the tracked high-water mark "
                    "the breaker measures against, so it could only ever get WORSE after a reset, never "
                    "clear. Reset capital now clears it too; the breaker's message now says exactly where."),
    ("2026-09-09", "Added Half size mode -- a top-level Settings toggle that halves every strategy's dollar "
                    "risk per trade, on top of Risk per trade itself. Meant to pair with raising trade "
                    "frequency for data collection: more observations, same downside budget."),
    ("2026-09-09", "VWAP Scalp's Telegram digest now shows each session's win rate, not just trade count vs. "
                    "cap -- e.g. \"15:00-20:00 SGT: 2/2 -- 75% win (3W/1L)\", so it's clear which time-of-day "
                    "windows are actually paying off."),
    ("2026-09-09", "Found the REAL cause of VWAP Scalp's same-tick trade clustering (yesterday's fix wasn't "
                    "enough): the per-pair loop reused one stale `now` for its cooldown check, so a pair that "
                    "just opened moments earlier could look like it opened 'in the future,' silently defeating "
                    "the cooldown. `now` now refreshes every pair; the guard also no longer inverts on a "
                    "negative gap."),
    ("2026-09-09", "Base strategy's interval scanner was silently producing no log output whenever nothing was "
                    "due yet (which can span hours) -- looked identical to 'not running' in Render's logs. "
                    "Confirmed it was actually scanning fine the whole time; added the missing log line."),
    ("2026-09-08", "Settings now warns if VWAP Scalp's own trades-per-day is set higher than the shared "
                    "Trades per day cap -- the shared cap counts every strategy combined and always binds "
                    "first, so anything above it was silently unreachable."),
    ("2026-09-05", "Retired the weekly loss limit -- redundant with daily since both drew from the same "
                    "account-wide P&L. Win-rate pie chart is now a carousel: Overall plus a dedicated slide "
                    "per strategy (Base, VWAP Scalp, ORB Fade, Range Confluence)."),
    ("2026-09-04", "Daily loss limit is now Settings-adjustable (0-100%, 0 disables it) alongside weekly, "
                    "a global cross-instrument cooldown (20-120 min, Settings) after 5 trades fired in one "
                    "scan tick since each was only on its own pair's separate cooldown clock. Also "
                    "shortened Developer Notes and the strategy descriptions above -- full detail is now "
                    "behind a \"More\" toggle instead of always shown."),
    ("2026-09-03", "Every fill now gets verified to actually have its stop-loss/take-profit attached on "
                    "OANDA, and is closed immediately with a CRITICAL alert if either is missing."),
    ("2026-09-03", "VWAP Scalp: daily trade cap is now Settings-adjustable (5-25) and spread across 3 "
                    "trading sessions so one burst can't use the whole day's allowance at once."),
    ("2026-09-03", "Fixed a lock contention bug that was silently hiding real stop-loss/take-profit fills "
                    "on the dashboard for 15+ minutes at a time."),
    ("2026-09-03", "VWAP Scalp: fixed live orders getting rejected by the broker when a fresh entry price "
                    "had drifted past its own frozen stop/target since the signal fired."),
    ("2026-09-03", "VWAP Scalp: gave it its own daily trade cap, separate from the shared account-wide "
                    "limit it was quietly monopolizing and tripping for every other strategy."),
    ("2026-09-02", "Fixed a duplicate-trade race that had double-counted ~$83 into equity; the journal "
                    "now self-heals any existing duplicates automatically."),
    ("2026-09-02", "Dashboard: 'Reset capital' now uses the typed amount instead of always forcing "
                    "$2,000, and the weekly gain chart correctly resets along with it."),
    ("2026-09-02", "VWAP Scalp: corrected the realized-loss compensation to cover all 17 pairs with real "
                    "evidence, not just the JPY ones originally (and wrongly) suspected."),
    ("2026-09-02", "VWAP Scalp: briefly removed JPY-quoted pairs after they showed larger real losses -- "
                    "restored the same day once the cause was found to be general, not JPY-specific."),
    ("2026-09-02", "VWAP Scalp: compensated position sizing after real losses landed ~18% bigger than "
                    "intended, scoped to this strategy only."),
    ("2026-08-30", "Shipped VWAP Scalp (src/vwap_scalp_addon.py) as a live Settings toggle, off by default: "
                    "the session's first genuine scalp (30-min max hold), fades a 2-stdev extension from the "
                    "session VWAP back toward it. Most rigorously tested result this session -- survived two "
                    "bug fixes, a pseudo-replication correction, cross-instrument pooling, and an artifact "
                    "check for delayed-entry execution, all before shipping. Runs on the existing 5-minute "
                    "scheduler; validated at exactly that execution delay, no new infra needed."),
    ("2026-08-30", "Shipped ORB Fade (src/orb_fade_addon.py) as a live Settings toggle, off by default: fades "
                    "the first London-session breakout of the overnight Asian range, RR=2.0 mirrored stop/target, "
                    "8-hour time cap if neither fires. Caveat stated plainly in the module and to the user: this "
                    "is the SAME finding as the ruled-out breakout test, expressed as a trade, not an independent "
                    "second discovery, and validated on a shorter ~270-day M15 window than Range Confluence."),
    ("2026-08-30", "London ORB breakout: RULED OUT with the cleanest significance all session -- RR=1.5/2.0 "
                    "both survive Bonferroni AND split-half (same negative sign both halves), win rates below "
                    "breakeven. The breakout direction is wrong more often than chance, not just absent. Fading "
                    "it is tempting but flagged, not built -- would be informed by seeing this exact result."),
    ("2026-08-30", "Shipped Range Confluence (src/range_confluence_addon.py) as a live Settings toggle, off by "
                    "default: dist_sma100/dist_from_252_high/dist_from_252_low, >=2-of-3 agree, wide backstop "
                    "stop, 40-trading-day time-based exit (not reversal-based). This is forward-tracking a "
                    "research finding, not a confirmed edge -- no more untouched historical data exists to test "
                    "it against retrospectively. Telegram messages and journal entries tag every trade clearly."),
    ("2026-08-30", "CLUSTERED combination search: strongest result all session. 7 correlation-collapsed features "
                    "(11/16 were one redundant momentum/SMA cluster), 130 holdout tests, ~35 validated vs ~6.5 "
                    "expected by chance (~11 sigma). EVERY validated combo includes dist_from_252_low -- but it "
                    "fails alone (sign flips); only conditioning on a 2nd signal makes it hold. No more virgin "
                    "data left -- next step is forward tracking, not more retrospective testing."),
    ("2026-08-30", "Combination search real run: 90% of 2800 comparisons survived FDR, hundreds 'validated' at "
                    "Stage 3 -- but almost all reduce to 2 signals (52wk range position, rv_percentile) counted "
                    "~14x over via redundant feature triples. Momentum combos reproduced the same inversion "
                    "failure. No new edge -- confirms need to cluster correlated features before combining."),
    ("2026-08-30", "Pattern discovery real run: a big reversal cluster (48/80 FDR survivors, mostly correlated "
                    "momentum/SMA-distance proxies) passed split-half but INVERTED on the true holdout -- exactly "
                    "the failure mode this design exists to catch. Only rv_percentile@20d/40d mildly credible "
                    "(2 shots of 33, base rate ~22% by chance). No validated edge. 26 hypotheses tested total."),
    ("2026-08-30", "Built pattern-discovery pipeline (no prior hypothesis): true 70/30 holdout, 16 features x 5 "
                    "horizons screened with Benjamini-Hochberg FDR (not the usual 5-comparison Bonferroni), then "
                    "split-half, then ONE-SHOT holdout test. Stricter than anything so far. Awaiting real-data run."),
    ("2026-08-30", "Multi-factor confluence (90d momentum + 252d value + 5d reversal, >=2-of-3 agree) failed -- "
                    "but diagnostic-only single-factor numbers were striking: momentum@60d p=0.0003, value@60d "
                    "p=0.0002, opposite signs. Reads as momentum-then-reversal. Flagged for a proper follow-up."),
    ("2026-08-30", "Trader-book round 3, candidate #3 (pivot point fade -- John Person): 21720 signals (highest "
                    "count all session), 2 horizons hit raw p<0.05 but neither survives Bonferroni. Ruled out -- "
                    "CLOSES round 3. 24 hypotheses tested this session total (15 statistical + 9 trader-book)."),
    ("2026-08-30", "Trader-book round 3, candidate #2 (Nison candlestick patterns -- engulfing/hammer/star): "
                    "1340 signals, 10d horizon hits raw p=0.024 but NOT Bonferroni (0.01) -- ruled out. Sign is "
                    "negative (worse than random), echoing Ichimoku's 96-bar result. Moving to a 3rd candidate."),
    ("2026-08-30", "Trader-book round 3, candidate #1 (Fibonacci retracement pullback): 1682 signals (highest "
                    "count all session), best horizon (20d) closest yet to significance but still misses raw "
                    "p=0.05 (p=0.0739). Ruled out. Moving to Nison candlestick reversal patterns next."),
    ("2026-08-30", "Trader-book round 2, candidate #3 (Oops gap reversal -- Larry Williams): 524 signals, "
                    "nothing survives even raw p<0.05 at any of 5 horizons. Ruled out -- CLOSES round 2 (Turtle "
                    "Soup, Bollinger squeeze, Oops gap). 21 hypotheses tested this session total, none survived."),
    ("2026-08-30", "Turtle Soup re-run with commodities added (17 instruments, was FX-only 13): 1142 signals, "
                    "closest horizon (1d) still misses raw p=0.05 (p=0.0519). Ruled out on the more faithful "
                    "universe too. Turtle trailing exit already used ALL_INSTRUMENTS, no gap there. Moving to a "
                    "third round-2 candidate next."),
    ("2026-08-30", "Trader-book round 2, candidate #2 (Bollinger squeeze breakout): 168 signals, best horizon "
                    "(40d) only reaches p=0.08 -- short of even raw significance. Ruled out. User flagged that "
                    "every trader-book script has FX-only universe (inherited from carry's CARRY_CANDIDATES); "
                    "src/universe.py's ALL_INSTRUMENTS (adds gold/silver/WTI/Brent) should be used going forward."),
    ("2026-08-30", "Trader-book round 2, candidate #1 (Turtle Soup -- Raschke/Connors failed-breakout fade): "
                    "921 signals across 13 pairs, NOTHING survives even raw p<0.05 at any of 5 holding horizons "
                    "(1/3/5/10/20 days). Cleanest null result all session. Moving to Bollinger squeeze breakout."),
    ("2026-08-30", "Trader-book candidate #3 (NFP event reaction) ruled out -- closes the ENTIRE trader-book "
                    "thread. 4h/24h both survived Bonferroni together (most consistent result all session) but "
                    "split-half dissolved both. 18 total hypotheses tested this session, none survived."),
    ("2026-08-30", "Trader-book candidate #2 (Turtle trailing exit): 12.3% win rate as expected, but avg_R "
                    "roughly breakeven (-0.006) and split-half SIGN FLIPS (-0.021 -> +0.009). Ruled out. FX vs "
                    "commodities split noted but not chased (after-the-fact slicing). Moving to #3, event-driven."),
    ("2026-08-30", "Trader-book candidate #1 (Ichimoku Cloud): a Bonferroni-significant 96-bar result (43.14% "
                    "acc., worse than random) failed split-half the same way reversal/Monday did -- one half "
                    "carries it all. Ruled out. Moving to candidate #2, the Turtle-style trailing exit."),
    ("2026-08-30", "Regime segmentation (session/volatility) of the base signal: nothing survives Bonferroni -- "
                    "closes out the ENTIRE post-coin-flip investigation. Momentum, reversal, seasonality, regime "
                    "splits all ruled out. No validated edge found in this account's current instruments/data."),
    ("2026-08-30", "Day-of-week seasonality: found a real, specific 'JPY weakens on Mondays' pattern (all 7 JPY "
                    "pairs individually significant, bootstrap excludes zero) -- but split-half fails (weak "
                    "2018-22, strong 2022-26, ties to the BOJ-Fed rate gap but untestable). Ruled out."),
    ("2026-08-30", "Audited all 16 other backtest scripts for the same look-ahead bug that broke trend-following "
                    "-- all clean (trade_simulator.py's shared resolve-from-next-bar-only pattern protects them "
                    "structurally). Coin-flip verdicts stand. Built cross-sectional FX momentum as new territory."),
    ("2026-08-30", "CORRECTION: trend-following's entire edge was a look-ahead bug (SMA computed inclusive of "
                    "today's own close). Honestly lagged: Sharpe 2.61->-0.07 (FX), 2.48->0.12 (comm/indices). "
                    "Retired trend_addon.py entirely. Base strategy remains the only signal, already a coin flip."),
    ("2026-08-30", "Commodities/indices trend-following survives cost modeling too (Sharpe 2.35->2.27 at 3x "
                    "live spread) -- even better proportionally than FX. Still missing: out-of-sample check, "
                    "and this account's data only goes back to 2019 (one long equity/gold bull run), so may not "
                    "be possible -- a calendar-year breakdown is the next best substitute."),
    ("2026-08-30", "Same bug, different file: auto_execute_candidates (base autopilot, currently LIVE) tracked "
                    "running trades/heat across a batch but never currency exposure -- 2 candidates sharing a "
                    "currency could both bypass the cap. Fixed with a running exposure dict, same as trend_addon."),
    ("2026-08-30", "Found+fixed a same-tick bug: trend_addon reused a stale account snapshot across a whole "
                    "tick, so 2 pairs sharing a currency could BOTH bypass the exposure cap if they signaled "
                    "together. Fixed by reloading fresh per-pair; also added durable risk-skip recording."),
    ("2026-08-30", "Shipped trend-following (13 pairs, SMA-200) as a live Settings toggle, replacing carry "
                    "entirely -- carry's own edge on AUD_JPY/CAD_JPY turned out to BE this same trend signal. "
                    "Wide backstop stop only, no risk-off filter; a flip closes now, reopens next 5-min tick."),
    ("2026-08-29", "Trend-following extended-history check: holds up on 11+ years (2007-2018) it never saw "
                    "before, OOS ann. actually HIGHER (+16.5%/yr) than the original window. Cleared every check "
                    "run on any strategy this session. Not shipped -- next is a live-architecture design decision."),
    ("2026-08-29", "Trend-following survives cost modeling too: even at 3x today's live spread (a deliberate "
                    "stress test), Sharpe only drops 2.48->2.21, ann. 11.68%->10.34%/yr. Low flip frequency "
                    "(5-9/200d) is why -- unlike the earlier fast signal families, this barely trades."),
    ("2026-08-29", "Pure FX trend-following (SMA-200, 13 pairs) is the FIRST result all session to survive full "
                    "rigor: Sharpe 2.61, bootstrap CI excludes zero at 2 block lengths, no pair carries the result. "
                    "Real caveats remain (no cost modeling, ~8yr = few macro regimes) -- not shipped, just logged."),
    ("2026-08-29", "Carry+momentum 'fix' for CHF_JPY was trend-following in disguise (proved via an unconstrained "
                    "trend test beating it on 12/12 pairs incl. one with no carry side at all). Not shipped -- but "
                    "surfaces pure trend-following (Sharpe 1.35, 13/13 pairs robust) as its own lead worth vetting."),
    ("2026-08-29", "Swept the carry trade's risk-off hysteresis/RV thresholds (108 configs) -- found the live "
                    "defaults aren't robust on the recent 8yr window, but the 'better' config failed a real "
                    "out-of-sample test on 2006-2018 data. Not shipped -- an in-sample winner, not a real edge."),
    ("2026-08-29", "Shipped carry trade (AUD_JPY/CAD_JPY) as a live Settings toggle, replacing the 2hr time "
                    "limit and pyramid toggles (both retested negative all session, no longer relevant). Exits "
                    "on a risk-off RV-percentile filter (hysteresis band) or a financing-direction flip, wide "
                    "ATR stop as a rare backstop only -- the existing per-currency exposure cap already caps "
                    "the two pairs' shared JPY-short risk, proven end-to-end by a real (non-mocked) test."),
    ("2026-08-29", "COT positioning (Ledger #2, final direction): thin result (Sharpe 0.29) does NOT survive "
                    "significance testing -- p=0.19, weekly bootstrap CI [-9.5%,+27.3%] spans zero. Closes out "
                    "the 3-direction investigation: only carry (AUD_JPY/CAD_JPY) held up under real scrutiny."),
    ("2026-08-29", "Reconstructed real historical rate differentials, closing out the carry investigation: "
                    "EUR_JPY had a NEGATIVE ECB-BOJ differential 2018-2021 (not a real carry trade until 2022's "
                    "hiking cycle); AUD_JPY/CAD_JPY stayed positive throughout -- the more credible candidates."),
    ("2026-08-29", "Carry stress-tested by calendar year: AUD_JPY/CAD_JPY/EUR_JPY show real persistence (positive "
                    "EVERY year 2020-2026), USD_JPY was concentrated in just 2021-2024, CHF_JPY lost money EVERY "
                    "single year (0/9) -- the aggregate number alone hid all of this nuance."),
    ("2026-08-29", "Carry trade (Ledger #3): first genuinely positive result all session. JPY-funded crosses "
                    "(USD_JPY +45%, GBP_JPY +47%, EUR_JPY +43% price-only over ~8yr) track real yen-weakness "
                    "history -- but it's one historical era, and non-JPY pairs' 'today's rate' caveat bites hard."),
    ("2026-08-29", "1h vs 2h loss-cut head-to-head: 2h wins clearly (+0.0174R/trade better). Cutting at 1h locks "
                    "in losses on trades that were just short-term noise and would've recovered by 2h -- 2 hours "
                    "is a real, better-calibrated cutoff, not an arbitrary one."),
    ("2026-08-29", "Profit-decay exit result: real improvement (-0.046R vs baseline's -0.067R, +0.02R/trade) but "
                    "still net negative -- reduces the bleeding, doesn't fix it, because the underlying signal "
                    "still has no edge. Also fixed a reporting bug: the backtest's own summary was WIN/LOSS-only "
                    "and silently excluded 70% of trades from its 'decay exit' line."),
    ("2026-08-29", "Built a profit-decay time exit (user's idea): cut a loser at 2h if still negative, cut a "
                    "winner at any later hourly checkpoint if it's below the PRIOR checkpoint (not the peak). "
                    "Reports paired baseline-vs-decay delta per trade, since either side's own number can mislead."),
    ("2026-08-29", "Index CFD test (Ledger #1): 15/17 candidates available, 4004 signals/679 days, 32.8% WR, "
                    "-0.016R, 47-50% directional accuracy -- identical failure signature to FX. Confirms it's "
                    "the signal, not the asset class."),
    ("2026-08-28", "RSI@1:1 lead does NOT survive rigor: not statistically significant (p=0.22), CI spans zero "
                    "once day-level correlation is accounted for, and real spread flips +0.011R to -0.097R. "
                    "Closes out the entire signal-family investigation -- all 5 families tested, all fail."),
    ("2026-08-28", "Full walk-forward on EMA crossover/RSI mean-reversion/breakout: EMA and breakout show no "
                    "real edge (noise or stably negative). RSI@1:1 R:R is the first result all session where "
                    "BOTH halves independently clear breakeven (+0.011R) -- thin, uncosted, not yet confirmed."),
    ("2026-08-28", "8-way TP/SL backtest series: distance scaling (90-50%) changes holding time but NOT win "
                    "rate (flat ~31%); no R:R ratio (1:1/1.5:1/2:1) escapes negative expectancy; Bollinger "
                    "mean-reversion's tradeable fixed-R:R form is worse than the existing signal at every ratio."),
    ("2026-08-28", "'Pre-evening health check failed / OANDA 401' fired twice in 2 days from a same-tick blip "
                    "that had cleared by the time autopilot traded 30 min later. Now retries once, 25s later "
                    "(past the circuit breaker's own cooldown), before alerting -- a genuinely dead token still "
                    "alerts after both attempts fail."),
    ("2026-08-27", "Backtested a much more elaborate volume/acceptance/reacceleration timing filter (user-"
                    "designed) on top of the existing signal -- 18 confirmed trades in 270 days, 22.2% win rate, "
                    "below the 30.9% baseline. 6th straight experiment finding no edge; filtering can't fix a "
                    "signal whose own direction call is coin-flip accurate."),
    ("2026-08-26", "Backtested 1h entry / Daily higher-timeframe -- worse than 15m/4h and 5m/1h, not better: "
                    "31.0% win rate, -0.071R expectancy, negative in BOTH halves of the split. 3/3 timeframe combos "
                    "now show the same coin-flip pattern; the signal itself, not the timeframe, is the bottleneck."),
    ("2026-08-26", "Backtested 5m entry / 1h higher-timeframe (vs the live 15m/4h) after being asked if it'd win "
                    "more -- it doesn't. 33.1% win rate (breakeven 33.3%), expectancy flips sign between halves "
                    "(+0.007R / -0.017R). Same no-stable-edge finding as 2026-08-14, just on a different timeframe."),
    ("2026-08-24", "A closed trade sat stuck OPEN in the journal for 45+ min across ~9 scheduled ticks with zero "
                    "explanation in the logs -- check_open_trades had no log line on ANY path (success, no-op, or "
                    "silently losing the JOURNAL_LOCK race), unlike the dispatcher/scan jobs. Added tick + skip "
                    "logging so a repeat is diagnosable instead of requiring another manual OANDA-vs-journal check."),
    ("2026-08-24", "Found via log review (not a pyramid bug -- ruled that out) that the circuit breaker tripped "
                    "on a routine 400 (CHF_SGD isn't a listed pair) and blocked every OTHER OANDA call for 20s, "
                    "skipping USD_CHF's scan all day. 400 now exempted from tripping it, same as 404."),
    ("2026-08-24", "Added auto-cancel of all open trades 10 min before the weekend close (on by default), so "
                    "nothing carries gap risk into Monday. Reuses the same 'Cancel all trades' path the manual "
                    "button already uses, deduped on the close's own timestamp, not a calendar date."),
    ("2026-08-23", "Dashboard was taking 5-10 min to load -- get_open_trades() alone is called 3x per page load "
                    "with no circuit breaker, each paying up to 20s independently while OANDA is degraded. Added "
                    "one, same pattern as GitHub's, so a stacked run of calls fails fast, not slow."),
    ("2026-08-23", "Shipped the pyramid add-on as an opt-in Settings toggle (off by default) despite both "
                    "backtests coming back negative -- explicit informed request to watch it live and judge for "
                    "themselves. Same risk checks as any trade, own journal tag to track it separately."),
    ("2026-08-22", "Follow-up backtest: RSI/volume as a hard BASE-ENTRY filter (not a pyramid trigger) also "
                    "doesn't help -- confirmed entries did slightly WORSE than unfiltered (-0.074R vs -0.066R) "
                    "while cutting volume 61%. Two independent tests of the same signal, both negative."),
    ("2026-08-21", "Backtested the proposed RSI/volume momentum pyramiding idea (add to a winner once momentum "
                    "confirms) before building it -- 2662 signals, 413 days: -0.011R/trade net effect, HURTS not "
                    "helps, and the sign flips between the two halves of the period. Not implemented."),
    ("2026-08-21", "Trades were wrongly marked LOST when OANDA's API itself failed mid-lookup (confirmed live: "
                    "practice API returning 503 on everything) -- now retried instead. Also fixed a LOST trade's "
                    "placeholder P&L reporting as 'BREAKEVEN' in the nightly review; now says 'UNRECOVERABLE'."),
    ("2026-08-20", "The scan digest had no market-open gate and kept firing all weekend ('0 scans, no pairs in "
                    "window'). Also stopped the 'Potential trades tonight' evening listing in autopilot mode -- "
                    "no longer relevant there since auto-executed trades already get their own message."),
    ("2026-08-20", "'Open for: 2.0h' still read as time-limit-flavored right under 'time limit is OFF'. Now shows "
                    "the same '—' placeholder Current/Unrealized P&L already use for n/a, instead of a real "
                    "hours figure, whenever the time limit is off."),
    ("2026-08-20", "Follow-up: hiding 'Auto-closes in' fixed the contradiction but left no way to tell from the "
                    "table whether a trade has a time limit at all. Added a single status line above Live trades "
                    "instead -- '2hr time limit is ON/OFF' -- since it's one global toggle, not per-trade."),
    ("2026-08-20", "'Open for' next to 'Auto-closes in: No limit' read as contradictory -- not a real conflict, "
                    "but with the time limit off that column is now a constant 'No limit' for every row. Now it "
                    "only renders at all when the time limit is actually on, where both columns are meaningful."),
    ("2026-08-20", "Added SL/TP columns to the Live trades table -- live_trades_view() already had the data, "
                    "just wasn't showing it. Verified the extra columns stay mobile-safe: the table scrolls "
                    "within its own card at a 375px viewport, the page itself never overflows sideways."),
    ("2026-08-20", "Correction: the dashboard chart should show gain PER WEEK by default (each week's own total, "
                    "across recent weeks), not a day-by-day breakdown of the current week. Added the real "
                    "per-week series and kept the daily one as a 'Per day' toggle on the same chart."),
    ("2026-08-20", "Added a Settings toggle to disable the 2hr force-close entirely (off by default -- SL/TP "
                    "alone decide now), a weekly-gain line chart above Scan Now, and live open-trade P&L in "
                    "the periodic scan digest."),
    ("2026-08-18", "Found the REAL driver of the climbing 'unrecoverable' count: get_trade() 404'd for trades "
                    "that had genuinely closed via a normal stop-loss -- confirmed against OANDA's own "
                    "transaction history, which had the real P&L the whole time. Added a fallback that searches "
                    "transaction history before giving up, and corrected the 4 already-mismarked entries."),
    ("2026-08-18", "Scan digests were STILL duplicating (a new shape -- paired sends 5 min apart, then quiet for "
                    "the full interval). Root cause: the lock only protects one process -- a second, separate "
                    "Render instance with its own stale local state can independently decide it's due too. Now "
                    "re-pulls from GitHub right before sending. Also reworded the message per direct feedback."),
    ("2026-08-18", "Trades that fully closed via the 2hr auto-expiry could still end up marked LOST/unrecoverable "
                    "if a restart landed mid-pass -- the close on OANDA was already irreversible but the journal "
                    "save was batched until the whole loop finished. Now saves immediately after each expiry-close."),
    ("2026-08-18", "The scan-digest fix didn't fully take -- yesterday's 'reload fresh before saving' narrowed "
                    "the race but save_state()'s own GitHub push is slow enough to still lose the reset. Added a "
                    "real lock instead. Also found and fixed a same-shaped real-clock bug in the market-open alert."),
    ("2026-08-17", "The interval scanner used to run completely silently unless a trade fired -- added log "
                    "lines so 'INFO: autopilot interval scan at ... -- due: ...' / 'finished -- N candidates' "
                    "now confirm in Render's logs that it's genuinely running, not just the scheduler heartbeat."),
    ("2026-08-17", "Confirmed today's instability was a real, major GitHub platform outage (via GitHub's own "
                    "status page), not an app bug. Added a circuit breaker so one dashboard load doesn't pay "
                    "several stacked 15s timeouts in a row while GitHub is degraded -- fails fast after the first."),
    ("2026-08-17", "Fixed why the app was crashing/unreachable: a GitHub outage crashed the whole app on "
                    "every boot attempt (unguarded pull at startup), which also made the new scan digest fire "
                    "every 5 min instead of 3hr via a stale-state race. Both fixed and isolated from the next one."),
    ("2026-08-17", "Added a periodic 'still scanning' Telegram digest (Settings-adjustable interval, 3hr "
                    "default, can be turned off) so quiet hours during the day don't look indistinguishable "
                    "from a dead scanner, plus reordered the dashboard: Settings moved below News sentiment."),
    ("2026-08-17", "Fixed two more Monday-reopen bugs: a duplicated 'market open' message (a concurrent scan "
                    "job -- AUD/NZD's own window also starts at 5am SGT -- could revert the status flag) and "
                    "a nightly review firing with 0 trades the instant the market reopens with nothing to review."),
    ("2026-08-17", "Fixed a Friday reflection double-send: it could fire again just after midnight Monday "
                    "(still closed) because the ISO calendar week flips ~5 hours before forex actually "
                    "reopens. Now gated on the real moment the weekend closure began, not the calendar."),
    ("2026-08-16", "Found why the trades-per-day fix didn't show up live: persisted state was freezing ALL "
                    "RiskConfig fields (including bounds nobody ever set), not just the 3 real user settings, "
                    "so any future code-level constant tuning would've silently never reached existing accounts."),
    ("2026-08-16", "Raised the trades-per-day slider ceiling from 10 to 50 -- autopilot now scans each pair "
                    "in its own real liquid window, so a full day can genuinely produce more setups than the "
                    "old cap allowed. Default stays wherever you've set it; only the ceiling moved."),
    ("2026-08-16", "Footer now just says 'Open' or 'Closed, reopens in Xh Ym' instead of four session badges "
                    "nobody was using, and Telegram now sends a message on every market open/closed "
                    "transition with the SGT day and time of the next boundary."),
    ("2026-08-16", "Aesthetic pass across all three pages: card depth, tabular-nums on every number, "
                    "right-aligned financial columns, custom disclosure chevrons, consistent banner/button "
                    "styling -- the diagnostic review is now fully closed out, all 29 findings fixed."),
    ("2026-08-16", "Diagnostic review complete, 29 of 29 fixed: last subsystem stopped a Finnhub key from "
                    "leaking into logs and broadened news-keyword matching after real headlines showed 94% "
                    "were going undetected -- added stem-aware matching plus Euro/Pound/UK/Bessent gaps."),
    ("2026-08-16", "Diagnostic review, persistence subsystem: fixed a journal race that could lose a real "
                    "trade, added a GitHub-sync failure banner, and 3 other findings -- 23 of 29 now fixed."),
    ("2026-08-16", "Diagnostic review, orchestration subsystem: added a real kill switch, fixed a Friday-"
                    "summary skip-a-week bug and a DST bug in Autopilot's hours -- 18 of 29 total now fixed."),
][:5]

# Strategies shown as switches on the dashboard: (DashboardState field, name, journal tag, one-line rule, main?)
STRATEGY_SWITCHES = [
    ("rsi_breakout_enabled", "RSI Breakout", RSI_BREAKOUT_TAG, "Follows 5-minute momentum: buys when RSI crosses above 70, sells below 30. SPX500, NAS100 and US30 during the US session.", True),
    ("rsi_open_enabled", "RSI Open", RSI_OPEN_TAG, "The same idea in the first 30 minutes of the US session only, with stricter lines (75 / 25). Often adds to a trade RSI Breakout already holds.", True),
    ("noise_momentum_enabled", "NAS100 Momentum", NOISE_TAG, "Checks NAS100 every half hour from 10:00 New York: buys when price breaks above its usual range for that time of day, sells below it, and is out by the close. About 4 trades a week.", True),
    ("usdjpy_breakout_enabled", "USD/JPY Breakout", BREAKOUT_TAG, "Each weekday evening, places orders just above and below the 20:00-23:00 New York USD/JPY range and keeps whichever one the price breaks first; out at 11:00 New York. About 5 trades a week, small edge.", True),
    ("vwap_scalp_enabled", "VWAP Scalp", VWAP_SCALP_TAG, "Fades a stretched move from the session average. Did not pass the evidence bar.", False),
    ("crypto_flow_enabled", "Crypto Flow", CRYPTO_FLOW_TAG, "Small one-day crypto experiment, about 1-2 trades a week. Unproven.", False),
]
SGT_ZONE = ZoneInfo("Asia/Singapore")


def _record(journal: list, tags) -> dict:
    """Closed trades, wins, losses, win rate and net P&L for the journal entries carrying any of these experiment tags (None = every entry)."""
    mine = journal if tags is None else [e for e in journal if e.get("experiment_tag") in tags]
    wins, losses = win_loss_counts(mine)
    closed = closed_entries(mine)
    return {"closed": len(closed), "wins": wins, "losses": losses,
            "win_rate": 100.0 * wins / (wins + losses) if wins + losses else None,
            "pnl": sum(e.get("realized_pnl") or 0.0 for e in closed), "open": len(mine) - len(closed)}


def _strategy_cards(state, journal: list) -> list:
    checks = {"rsi_breakout_enabled": RSI_BREAKOUT_STATUS, "rsi_open_enabled": RSI_OPEN_STATUS, "noise_momentum_enabled": NOISE_STATUS, "usdjpy_breakout_enabled": BREAKOUT_STATUS}
    return [{"field": field, "name": name, "rule": rule, "main": main, "enabled": bool(getattr(state, field)),
             "record": _record(journal, {tag}), "last_check": checks[field].lines() if field in checks else []}
            for field, name, tag, rule, main in STRATEGY_SWITCHES]


def _short_date(iso: str | None) -> str | None:
    """'5 Dec 2026' in Singapore time, or None."""
    if not iso:
        return None
    d = datetime.fromisoformat(iso).astimezone(SGT_ZONE)
    return f"{d.day} {d:%b %Y}"


def _us_session_text(now: datetime) -> str:
    """The US cash session (09:30-16:00 New York) expressed in Singapore time, which moves with US daylight saving."""
    day = now.astimezone(NEW_YORK).date()
    start = datetime(day.year, day.month, day.day, 9, 30, tzinfo=NEW_YORK).astimezone(SGT_ZONE)
    end = datetime(day.year, day.month, day.day, 16, 0, tzinfo=NEW_YORK).astimezone(SGT_ZONE)
    return f"{start:%H:%M} to {end:%H:%M} Singapore time"


def _header_status(state, phase_state, reopen_delta, now=None) -> dict:
    """One line for the top of the dashboard: will anything trade right now, and if not, why. tone: running / waiting / paused."""
    now = now or datetime.now(timezone.utc)
    on = [name for field, name, _, _, _ in STRATEGY_SWITCHES if getattr(state, field)]
    if phase_state.kill_switch_engaged:
        return {"tone": "paused", "label": "Paused", "detail": "No new trades. Open trades keep their stop and target."}
    if phase_state.phase != "autopilot":
        return {"tone": "paused", "label": "Autopilot off", "detail": "Nothing will trade. Press Save strategies to turn autopilot on."}
    if not on:
        return {"tone": "paused", "label": "All strategies off", "detail": "Switch a strategy on and save to start trading."}
    if reopen_delta is not None:
        return {"tone": "waiting", "label": "Market closed", "detail": f"Reopens in {format_duration(reopen_delta)}."}
    only_us = all(n in ("RSI Breakout", "RSI Open", "NAS100 Momentum") for n in on)
    if only_us and not signal_window_ok(now - timedelta(minutes=5)):
        return {"tone": "waiting", "label": "Waiting", "detail": f"US session: {_us_session_text(now)}, weekdays."}
    return {"tone": "running", "label": "Trading", "detail": f"{', '.join(on)} running."}


DEVELOPMENT_LOG_URL = f"https://github.com/{os.environ.get('GITHUB_REPO', 'wxthesparthaaa/Claude-Forex-Agent')}/blob/main/DEVELOPMENT_LOG.md"


def _trading_status(state, phase_state, journal: list, open_count: int, reopen_delta, now=None) -> dict:
    """What the dashboard's status strip shows: is anything actually going
    to trade right now, and why not if it isn't. tone: running / waiting
    (fine, just not the right time) / paused (needs the user)."""
    now = now or datetime.now(timezone.utc)
    snapshot = vwap_scalp_pacing_snapshot(journal, state.vwap_scalp_global_cooldown_minutes, now)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if phase_state.kill_switch_engaged:
        tone, label = "paused", "PAUSED"
        detail = "No new trades. Open trades keep their stop and target."
    elif phase_state.phase != "autopilot":
        tone, label = "paused", "PAUSED"
        detail = "Autopilot is off (Advanced) -- nothing will trade."
    elif not state.vwap_scalp_enabled:
        tone, label = "paused", "PAUSED"
        detail = "VWAP Scalp is switched off -- press Resume VWAP Scalp below to turn it back on."
    elif reopen_delta is not None:
        tone, label = "waiting", "WAITING"
        detail = f"Forex is closed -- reopens in {format_duration(reopen_delta)}."
    elif not (WATCH_START_HOUR <= now.hour < WATCH_END_HOUR):
        tone, label = "waiting", "WAITING"
        detail = (f"Outside VWAP's watch window -- resumes at {(WATCH_START_HOUR + 8) % 24:02d}:00 SGT "
                  f"(closes {(WATCH_END_HOUR + 8) % 24:02d}:00 SGT).")
    else:
        tone, label = "running", "RUNNING"
        detail = f"Scanning {len(VWAP_SCALP_PAIRS)} pairs every 5 minutes."
    return {
        "tone": tone, "label": label, "detail": detail,
        "trades_today": snapshot["trades_today"],
        "cap_label": ("no cap" if not state.vwap_scalp_daily_cap_enabled
                      else f"of {state.vwap_scalp_max_trades_per_day}"),
        "pnl_today": realized_pnl_since(journal, today_start.isoformat()),
        "open_count": open_count,
        "cooldown_remaining_minutes": snapshot["cooldown_remaining_minutes"],
    }


def _win_rate_breakdown(journal: list) -> list:
    """Per-strategy win/loss breakdown for the dashboard's win-rate pie
    chart carousel (user request, 2026-09-05; ORB Fade and Range Confluence
    were archived 2026-09-19 -- their old journal entries still count
    toward Overall but get no dedicated slide). "Overall" (index 0) covers every closed trade
    regardless of tag; the base strategy is identified by the ABSENCE
    of an experiment_tag, matching JournalEntry's own convention, not a
    tag of its own. Retired-experiment tags (PYRAMID_ADDON, CARRY_TRADE,
    TREND_FOLLOWING) still count toward Overall but get no dedicated
    slide -- those features are gone, there's nothing live to break out.
    """
    groups = [
        ("Overall", journal),
        ("Base Strategy", [e for e in journal if e.get("experiment_tag") is None]),
        ("VWAP Scalp", [e for e in journal if e.get("experiment_tag") == VWAP_SCALP_TAG]),
        ("Crypto Flow", [e for e in journal if e.get("experiment_tag") == CRYPTO_FLOW_TAG]),
        ("RSI Breakout", [e for e in journal if e.get("experiment_tag") == RSI_BREAKOUT_TAG]),
    ]
    breakdown = []
    for label, subset in groups:
        wins, losses = win_loss_counts(subset)
        breakdown.append({"label": label, "wins": wins, "losses": losses, "closed_trades": len(closed_entries(subset))})
    return breakdown


def _out_of_range_warnings(risk_config, vwap_scalp_max_trades_per_day) -> list:
    # daily_loss_limit_enabled is a real on/off switch (2026-09-08
    # redesign) -- max_daily_loss_pct itself is never a magic "disabled"
    # value anymore, so this checks the switch directly instead of
    # is_out_of_recommended_range's own "value > suggested" comparison
    # (which has no way to represent "the check doesn't run at all").
    # Real bug (found live 2026-09-08): the "more permissive than
    # suggested" check ran unconditionally, so a disabled daily loss
    # limit showed BOTH "DISABLED" and "is more permissive than
    # suggested" -- the second line is meaningless while the switch is
    # off (there's no threshold in effect to be permissive about). Now
    # strictly either/or: DISABLED when off, the permissiveness check
    # only when on.
    warnings = []
    if not risk_config.daily_loss_limit_enabled:
        warnings.append("Daily loss limit is DISABLED -- no automatic stop on daily losses")
    elif is_out_of_recommended_range(risk_config.max_daily_loss_pct, risk_config.suggested_max_daily_loss_pct):
        warnings.append(f"Daily loss limit ({risk_config.max_daily_loss_pct}%) is more permissive than "
                         f"the suggested {risk_config.suggested_max_daily_loss_pct}%")
    # Same either/or treatment as daily_loss_limit_enabled just above,
    # now that max_drawdown_enabled exists (2026-09-10) -- without this,
    # a disabled breaker would show BOTH "DISABLED" and "more permissive
    # than suggested" at once, the exact bug already fixed once for
    # daily loss limit.
    if not risk_config.max_drawdown_enabled:
        warnings.append("Max drawdown breaker is DISABLED -- no automatic stop on cumulative drawdown")
    elif is_out_of_recommended_range(risk_config.max_drawdown_pct, risk_config.suggested_max_drawdown_pct):
        warnings.append(f"Max drawdown ({risk_config.max_drawdown_pct}%) is more permissive than "
                         f"the suggested {risk_config.suggested_max_drawdown_pct}%")
    checks = [
        ("Portfolio heat", risk_config.max_portfolio_heat_pct, risk_config.suggested_max_portfolio_heat_pct),
    ]
    for label, value, suggested in checks:
        if value != 0 and is_out_of_recommended_range(value, suggested):
            warnings.append(f"{label} ({value}%) is more permissive than the suggested {suggested}%")
    # User-spotted interaction (2026-09-08): VWAP Scalp's own daily cap is
    # a strategy-specific SUB-limit meant to sit under the shared,
    # account-wide Trades per day cap (see DashboardState.vwap_scalp_max_
    # trades_per_day's own comment -- it exists specifically because VWAP
    # alone once burned most of the shared daily allowance). The shared
    # cap counts every strategy's trades combined, so it always binds
    # first once reached -- if VWAP's own number is set higher than the
    # shared cap, that extra room is unreachable and the setting silently
    # does nothing above the shared cap's value. Surfaced as a warning
    # rather than clamped, since clamping would make this slider's own
    # max jump around every time the unrelated Trades per day slider moves.
    if vwap_scalp_max_trades_per_day > risk_config.max_trades_per_day:
        warnings.append(f"VWAP Scalp trades per day ({vwap_scalp_max_trades_per_day}) is higher than the "
                         f"shared Trades per day ({risk_config.max_trades_per_day}) -- the shared cap counts "
                         f"every strategy combined and always binds first, so VWAP Scalp can never actually "
                         f"reach this many on its own")
    return warnings


@app.route("/health")
def health():
    return {"status": "ok"}, 200


@app.route("/")
def dashboard():
    state = load_state()
    risk_config = risk_config_from_state(state)
    phase_state = phase_state_from_state(state)

    broker_balance = None
    account_currency = ""
    live_trades = []
    try:
        client = OandaClient()
        summary = client.get_account_summary()
        broker_balance = float(summary.get("NAV", summary.get("balance", 0)))
        account_currency = summary.get("currency", "")
        check_open_trades(client)  # detect SL/TP closures
        reconcile_orphan_trades(client)  # catch any OANDA position this app never journaled
        live_trades = live_trades_view(client)
    except Exception as e:
        print(f"WARNING: could not fetch OANDA account summary: {e}", flush=True)

    # Loaded after check_open_trades() above so a trade that just closed
    # this request shows up immediately, not on the next page load.
    journal = load_journal()
    wins, losses = win_loss_counts(journal)
    closed_trades = len(closed_entries(journal))

    strategy_capital = tracked_equity_live(state, journal)
    # "Invested" for a margin account isn't a notional position value the
    # way it would be for a stock portfolio -- it's the capital actually
    # committed as risk on currently open trades (what would be lost if
    # every open stop-loss hit), which is the honestly-computable analog
    # already available here without a currency-conversion detour.
    invested = total_open_risk(journal)
    # The true fall from the highest balance reached (what the Max drawdown
    # breaker's setting is compared against), shown next to that setting.
    peak_equity = max(state.peak_tracked_equity or strategy_capital, strategy_capital)
    drawdown_now_pct = 100 * (peak_equity - strategy_capital) / peak_equity if peak_equity > 0 else 0.0
    week_gain = realized_pnl_since(journal, state.week_start_timestamp)
    week_start_capital = strategy_capital - week_gain  # equity before this week's trades
    week_gain_pct = 100 * week_gain / week_start_capital if week_start_capital else 0.0
    WEEKLY_GAIN_TARGET = 200.0
    weekly_gain_chart = weekly_gain_series(journal, since=state.capital_reset_at)
    daily_gain_chart = daily_gain_series(journal, state.week_start_timestamp)
    overall_gain = strategy_capital - state.strategy_starting_capital
    overall_gain_pct = (100 * overall_gain / state.strategy_starting_capital
                         if state.strategy_starting_capital else 0.0)

    reopen_delta = time_until_forex_reopen()
    trading_status = _trading_status(state, phase_state, journal, len(live_trades), reopen_delta)

    journal_url = github_file_url(JOURNAL_XLSX_REPO_PATH)
    # NOTE: trade_journal.xlsx is pushed to GitHub from save_journal()
    # whenever a trade actually opens/closes/expires/cancels -- not from
    # here. An earlier version also pushed unconditionally on every
    # dashboard page load as a safety net (the file hadn't existed yet
    # at the time), but that produced dozens of near-identical commits
    # in a short window once the real event-driven path was confirmed
    # working. Removed once the underlying mechanism was proven to fire
    # correctly on its own.

    strategies = _strategy_cards(state, journal)
    on_tags = {tag for field, _, tag, _, _ in STRATEGY_SWITCHES if getattr(state, field)}
    headline_record = _record(journal, on_tags or None)
    rsi_risk = risk_amount_for_trade(tracked_equity(state), risk_config) * RSI_RISK_FRACTION

    return render_template(
        "dashboard.html",
        strategies=strategies, headline_record=headline_record, headline_scope="switched-on strategies" if on_tags else "all trades",
        header=_header_status(state, phase_state, reopen_delta), rsi_risk=rsi_risk,
        starting_capital=state.strategy_starting_capital, capital_reset_label=_short_date(state.capital_reset_at),
        journal_url=journal_url,
        live_trades=live_trades, status=trading_status,
        peak_equity=peak_equity, drawdown_now_pct=drawdown_now_pct,
        phase_label=PHASE_LABELS[phase_state.phase], mode=state.mode, phase=phase_state.phase,
        kill_switch_engaged=phase_state.kill_switch_engaged, sync_status=get_sync_status(),
        risk_config=asdict(risk_config),
        out_of_range_warnings=_out_of_range_warnings(risk_config, state.vwap_scalp_max_trades_per_day),
        scan_digest_interval_minutes=state.scan_digest_interval_minutes,
        wins=wins, losses=losses, closed_trades=closed_trades,
        win_rate_breakdown=_win_rate_breakdown(journal),
        forex_open=reopen_delta is None,
        reopens_in=format_duration(reopen_delta) if reopen_delta is not None else None,
        strategy_capital=strategy_capital, broker_balance=broker_balance, account_currency=account_currency,
        invested=invested, week_gain=week_gain, week_gain_pct=week_gain_pct, weekly_gain_target=WEEKLY_GAIN_TARGET,
        weekly_gain_chart=weekly_gain_chart, daily_gain_chart=daily_gain_chart,
        overall_gain=overall_gain, overall_gain_pct=overall_gain_pct,
        friday_preclose_cancel_enabled=state.friday_preclose_cancel_enabled,
        vwap_scalp_enabled=state.vwap_scalp_enabled,
        crypto_flow_enabled=state.crypto_flow_enabled,
        rsi_breakout_enabled=state.rsi_breakout_enabled,
        rsi_open_enabled=state.rsi_open_enabled,
        rsi_status_lines=RSI_BREAKOUT_STATUS.lines() + RSI_OPEN_STATUS.lines(),
        rsi_open_gap_filter_enabled=state.rsi_open_gap_filter_enabled,
        vwap_scalp_daily_cap_enabled=state.vwap_scalp_daily_cap_enabled,
        vwap_scalp_target_multiple_enabled=state.vwap_scalp_target_multiple_enabled,
        vwap_scalp_max_trades_per_day=state.vwap_scalp_max_trades_per_day,
        vwap_scalp_max_trades_per_day_min=state.vwap_scalp_max_trades_per_day_min,
        vwap_scalp_max_trades_per_day_max=state.vwap_scalp_max_trades_per_day_max,
        vwap_scalp_global_cooldown_minutes=state.vwap_scalp_global_cooldown_minutes,
        vwap_scalp_global_cooldown_minutes_min=state.vwap_scalp_global_cooldown_minutes_min,
        vwap_scalp_global_cooldown_minutes_max=state.vwap_scalp_global_cooldown_minutes_max,
        vwap_scalp_global_cooldown_minutes_step=state.vwap_scalp_global_cooldown_minutes_step,
        vwap_scalp_global_cooldown_label=_format_cooldown_minutes(state.vwap_scalp_global_cooldown_minutes),
        default_strategy_capital=DEFAULT_STRATEGY_CAPITAL, developer_notes=DEVELOPER_NOTES,
        development_log_url=DEVELOPMENT_LOG_URL,
    )


@app.route("/scan", methods=["POST"])
def scan():
    """Scan Now: reports VWAP Scalp's current status (bucket usage, cooldown,
    last trade) -- the same line the periodic scan digest shows. VWAP Scalp
    itself scans on its own 5-minute schedule; this never places a trade."""
    if not is_forex_market_open():
        flash("Forex markets are closed right now (weekend) -- trading isn't available until they reopen.", "error")
        return redirect(url_for("dashboard"))

    state = load_state()
    if not state.vwap_scalp_enabled:
        flash("VWAP Scalp is switched off in Settings -- nothing is scanning right now.", "success")
        return redirect(url_for("dashboard"))
    try:
        from vwap_scalp_addon import vwap_scalp_status_line
        flash("VWAP Scalp scans automatically every 5 minutes. " + vwap_scalp_status_line(), "success")
    except Exception as e:
        print(f"WARNING: could not compute VWAP Scalp status for Scan Now: {e}", flush=True)
        flash(f"Couldn't read VWAP Scalp's status right now: {e}", "error")
    return redirect(url_for("dashboard"))


@app.route("/pause", methods=["POST"])
def pause():
    """One-click pause/resume: flips ONLY the kill switch. Deliberately not
    part of /settings -- that handler treats every absent checkbox as "off",
    so posting a single field there would reset the other settings."""
    state = load_state()
    phase_state = phase_state_from_state(state)
    engage = request.form.get("action") != "resume"
    if phase_state.kill_switch_engaged != engage:
        state.phase_state = asdict(PhaseState(
            phase=phase_state.phase, closed_trades_in_phase=phase_state.closed_trades_in_phase,
            kill_switch_engaged=engage))
        save_state(state)
    if engage:
        flash("Paused -- no new trades will be placed. Open trades keep their stop and target.", "success")
    else:
        flash("Resumed -- trading is back on.", "success")
    return redirect(url_for("dashboard"))


@app.route("/vwap_scalp", methods=["POST"])
def vwap_scalp_switch():
    """One-click VWAP Scalp on/off from the Status strip (added 2026-10-28 because turning it back on meant finding Advanced, flipping the toggle and pressing
    Save). Flips ONLY vwap_scalp_enabled -- like /pause, deliberately not part of /settings, whose handler treats every absent checkbox as off."""
    state = load_state()
    on = request.form.get("action") == "on"
    if state.vwap_scalp_enabled != on:
        state.vwap_scalp_enabled = on
        save_state(state)
    if on:
        if phase_state_from_state(state).phase != "autopilot":
            flash("VWAP Scalp is switched on, but Autopilot is off, so nothing will trade until you switch Autopilot on in Advanced.", "error")
        elif phase_state_from_state(state).kill_switch_engaged:
            flash("VWAP Scalp is switched on, but trading is paused -- press Resume trading as well.", "error")
        else:
            flash("VWAP Scalp resumed -- it scans every 5 minutes inside its watch window.", "success")
    else:
        flash("VWAP Scalp switched off. Open trades keep their stop and target.", "success")
    return redirect(url_for("dashboard"))


@app.route("/cancel_all_trades", methods=["POST"])
def cancel_all_trades():
    """Closes every currently open position immediately, regardless of
    SL/TP/expiry -- only ever reached by the user's own click (the
    dashboard requires a JS confirm() first, given this affects every
    open position at once)."""
    try:
        client = OandaClient()
        closed = cancel_all_open_trades(client)
        if closed:
            flash(f"Cancelled {len(closed)} trade(s): " +
                  ", ".join(f"{e['instrument']} ({e['realized_pnl']:+.2f})" for e in closed), "success")
        else:
            flash("No open trades to cancel.", "success")
    except Exception as e:
        print(f"WARNING: cancel_all_trades failed: {e}", flush=True)
        flash(str(e), "error")

    return redirect(url_for("dashboard"))


@app.route("/close_trade/<trade_id>", methods=["POST"])
def close_trade_route(trade_id):
    """Closes ONE open position immediately, regardless of SL/TP --
    explicit user request to be able to cherry-pick the timing of an
    individual live trade rather than only having the all-or-nothing
    "Cancel all trades" button. Reuses cancel_all_open_trades's exact
    close-and-journal path via its trade_ids filter, not a separate
    implementation -- only ever reached by the user's own click (the
    dashboard requires a JS confirm() first, same posture as the bulk
    cancel button)."""
    try:
        client = OandaClient()
        closed = cancel_all_open_trades(client, reason="manually", trade_ids={trade_id})
        if closed:
            entry = closed[0]
            flash(f"Closed {entry['instrument']} ({entry['realized_pnl']:+.2f}).", "success")
        else:
            flash("That trade is no longer open.", "error")
    except Exception as e:
        print(f"WARNING: close_trade_route failed for {trade_id}: {e}", flush=True)
        flash(str(e), "error")

    return redirect(url_for("dashboard"))


@app.route("/journal.xlsx")
def journal_export():
    """Generated on demand from the current trade journal, not a
    separately-persisted file -- always reflects the latest data, no
    second sync path to go stale. For weekend review of closed trades."""
    entries = load_journal()
    wb = build_journal_workbook(entries)
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    filename = f"trade_journal_{datetime.now().strftime('%Y%m%d')}.xlsx"
    return send_file(
        buffer, as_attachment=True, download_name=filename,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _format_cooldown_minutes(minutes: int) -> str:
    """Human-friendly slider label -- "20 min" below an hour, "1hr"/
    "1hr 20min" etc above it. Mirrors templates/dashboard.html's own
    formatCooldownMinutes() JS function exactly (that one drives the
    LIVE label as the slider moves; this one renders the INITIAL page
    load, since Jinja can't call a JS function server-side)."""
    minutes = int(minutes)
    if minutes < 60:
        return f"{minutes} min"
    h, m = divmod(minutes, 60)
    return f"{h}hr" if m == 0 else f"{h}hr {m}min"


@app.route("/strategies", methods=["POST"])
def save_strategies():
    """The dashboard's strategy switches. Sets exactly the four on/off flags and turns autopilot on (every strategy here trades on autopilot).
    It never touches capital, safety limits or the pause switch."""
    state = load_state()
    for field, _, _, _, _ in STRATEGY_SWITCHES:
        setattr(state, field, request.form.get(field) == "on")
    phase_state = phase_state_from_state(state)
    if phase_state.phase != "autopilot":
        state.phase_state = asdict(PhaseState(phase="autopilot", closed_trades_in_phase=0, kill_switch_engaged=phase_state.kill_switch_engaged))
    save_state(state)
    on = [name for field, name, _, _, _ in STRATEGY_SWITCHES if getattr(state, field)]
    paused = " Trading is still paused: press Resume." if phase_state.kill_switch_engaged else ""
    flash(("Saved. Switched on: " + ", ".join(on) + "." if on else "Saved. Every strategy is switched off.") + paused, "success")
    return redirect(url_for("dashboard"))


def _rebase_capital(state, amount: float) -> None:
    """Start again from `amount`: P&L, the week and the drawdown high-water mark restart; nothing else changes."""
    state.strategy_starting_capital = amount
    state.strategy_realized_pnl = 0.0
    state.last_review_timestamp = datetime.now(timezone.utc).isoformat()
    state.week_start_timestamp = state.last_review_timestamp
    state.capital_reset_at = state.last_review_timestamp
    state.peak_tracked_equity = amount


@app.route("/settings", methods=["POST"])
def settings():
    try:
        state = load_state()
        # CAPITAL IS ITS OWN ACTION. Real incident (2026-12-05): the Reset capital form posts only the amount, and this handler read every checkbox it did not
        # receive as "off", so resetting the capital also switched off autopilot, both RSI strategies, half size mode and the weekend close. A capital request
        # now changes capital and nothing else, and returns here.
        if "reset_capital" in request.form or "strategy_capital" in request.form:
            typed = request.form.get("strategy_capital")
            resetting = bool(request.form.get("reset_capital"))
            if typed not in (None, ""):
                amount = float(typed)
            elif resetting:
                amount = DEFAULT_STRATEGY_CAPITAL
            else:
                amount = None
            if amount is not None and amount <= 0:
                raise ValueError("capital must be above zero")
            if amount is not None and (resetting or abs(amount - tracked_equity_live(state)) > 0.01):
                _rebase_capital(state, amount)
                save_state(state)
                flash(f"Strategy capital reset to {amount:.2f}. Your switches and safety limits are unchanged.", "success")
            return redirect(url_for("dashboard"))

        risk_config = risk_config_from_state(state)

        # is_out_of_recommended_range only drives the dashboard's cosmetic
        # red warning -- nothing previously stopped an out-of-range value
        # (a slider quirk, a malformed direct POST) from actually being
        # saved and used for real position sizing. Clamped to the same
        # documented bounds the slider itself is built from.
        risk_config.risk_per_trade_pct = _clamp(
            float(request.form.get("risk_per_trade_pct", risk_config.risk_per_trade_pct)),
            risk_config.risk_per_trade_pct_min, risk_config.risk_per_trade_pct_max)
        risk_config.max_trades_per_day = int(_clamp(
            float(request.form.get("max_trades_per_day", risk_config.max_trades_per_day)),
            risk_config.max_trades_per_day_min, risk_config.max_trades_per_day_max))
        # User request (2026-09-09): a quick account-wide throttle for
        # periods where trade FREQUENCY is being raised deliberately (to
        # collect more timing/pair data) without proportionally raising
        # total dollar risk -- halves every strategy's risk_amount via
        # risk_engine.risk_amount_for_trade, on top of whatever Risk per
        # trade is saved at, not instead of it.
        risk_config.half_size_mode_enabled = request.form.get("half_size_mode_enabled") == "on"
        # Redesigned 2026-09-08: a real on/off switch, separate from the
        # percentage -- see RiskConfig's own comment for why (0%/100% both
        # quietly meaning "no limit" on one slider was confusing). Raising
        # the percentage is still the intended way to keep a candidate's
        # live data collection (e.g. VWAP Scalp) running past what a
        # normal day's losses would otherwise trip -- see RiskConfig's own
        # comment for why this is account-wide, not per-strategy.
        risk_config.daily_loss_limit_enabled = request.form.get("daily_loss_limit_enabled") == "on"
        risk_config.max_daily_loss_pct = _clamp(
            float(request.form.get("max_daily_loss_pct", risk_config.max_daily_loss_pct)),
            risk_config.max_daily_loss_pct_min, risk_config.max_daily_loss_pct_max)
        # Same on/off + adjustable-percentage pattern as daily loss limit
        # just above (2026-09-10) -- previously max_drawdown_pct had NO
        # Settings control at all, not even a toggle to temporarily
        # loosen it the way daily loss limit already could.
        risk_config.max_drawdown_enabled = request.form.get("max_drawdown_enabled") == "on"
        risk_config.max_drawdown_pct = _clamp(
            float(request.form.get("max_drawdown_pct", risk_config.max_drawdown_pct)),
            risk_config.max_drawdown_pct_min, risk_config.max_drawdown_pct_max)

        # Explicit user request: cancel every open trade 10 min before
        # the weekend close so nothing carries gap risk into Monday. On
        # by default (risk-reducing, not an experiment) -- same plain
        # checkbox pattern as the toggles above.
        state.friday_preclose_cancel_enabled = request.form.get("friday_preclose_cancel_enabled") == "on"

        # The strategy on/off switches live in /strategies, and autopilot / pause in /strategies and /pause: this form must not carry them.
        state.rsi_open_gap_filter_enabled = request.form.get("rsi_open_gap_filter_enabled") == "on"
        # 2026-09-17: toggle to disable the daily+bucket caps entirely,
        # rather than raising the number -- see DashboardState.vwap_
        # scalp_daily_cap_enabled's own comment. The slider below still
        # applies whenever this stays on (the normal case).
        state.vwap_scalp_daily_cap_enabled = request.form.get("vwap_scalp_daily_cap_enabled") == "on"
        state.vwap_scalp_target_multiple_enabled = request.form.get("vwap_scalp_target_multiple_enabled") == "on"
        state.vwap_scalp_max_trades_per_day = int(_clamp(
            float(request.form.get("vwap_scalp_max_trades_per_day", state.vwap_scalp_max_trades_per_day)),
            state.vwap_scalp_max_trades_per_day_min, state.vwap_scalp_max_trades_per_day_max))
        # 20-120 in 20-minute steps -- rounded to the nearest step (not just
        # clamped to the range) since a malformed direct POST could send an
        # off-step value the slider itself never would.
        raw_cooldown = _clamp(
            float(request.form.get("vwap_scalp_global_cooldown_minutes", state.vwap_scalp_global_cooldown_minutes)),
            state.vwap_scalp_global_cooldown_minutes_min, state.vwap_scalp_global_cooldown_minutes_max)
        step = state.vwap_scalp_global_cooldown_minutes_step
        state.vwap_scalp_global_cooldown_minutes = round(raw_cooldown / step) * step

        digest_interval = request.form.get("scan_digest_interval_minutes")
        if digest_interval is not None and int(digest_interval) in (0, 60, 120, 180, 240, 360):
            state.scan_digest_interval_minutes = int(digest_interval)

        state.risk_config = asdict(risk_config)
        state.mode = request.form.get("mode", state.mode)
        save_state(state)
        flash("Settings saved.", "success")
    except (ValueError, TypeError) as e:
        # Every sibling POST route (/scan, /execute, /cancel_all_trades)
        # already wraps its body this way -- /settings didn't. Real gap:
        # clearing a number field and saving submits an empty string,
        # which isn't None, so the form default never kicks in --
        # float("") raised, uncaught, producing a bare 500 with no
        # explanation of what went wrong instead of a clear message.
        print(f"WARNING: settings save failed: {e}", flush=True)
        flash(f"Couldn't save settings -- check that every number field has a valid value ({e}).", "error")

    return redirect(url_for("dashboard"))


def catch_up_rsi_checks():
    """One extra RSI Breakout + RSI Open (+ NAS100 Momentum, 2026-12-07) check shortly after every boot (added 2026-12-02). Every jobs' first regular tick is a full 5 minutes after boot (see
    start_scheduler), and an RSI signal is only valid for 8 minutes after its bar closes, so a restart during the US open (27 Nov: the 09:30 NAS100 short) could
    silently drop a signal. State is re-pulled first so this process cannot act on a bar another instance (e.g. the one being replaced during a deploy) already
    handled; the add-ons' own once-per-bar log, the open-position check and the 8-minute freshness rule are unchanged, and both return at once when their toggle is off."""
    try:
        pull_state_from_github()
    except Exception as e:
        print(f"WARNING: catch-up: pull_state_from_github failed, continuing with local state: {e}", flush=True)
    for name, fn in (("RSI Breakout", check_rsi_breakout), ("RSI Open", check_rsi_open), ("NAS100 Momentum", check_nas100_momentum), ("USD/JPY Breakout", check_usdjpy_breakout)):
        try:
            fn()
        except Exception as e:
            print(f"WARNING: catch-up check of {name} failed: {e}", flush=True)


def rsi_bar_close_trigger():
    """Fires 5, 20 and 50 seconds after each 5-minute bar close (:00, :05, :10 ... UTC), independent of when the process started. The 5-second pass was added
    2026-12-10: OANDA marked a finished M5 bar complete within about 1 second of the close when measured live, and the 20-second pass cost about +0.03 R per
    entry against the bar open the research uses. Every add-on acts only on bars the broker marks complete, so a pass that comes before the bar is published
    does nothing and the 20 / 50-second passes act as before; each bar is acted on once."""
    return CronTrigger(minute="*/5", second="5,20,50", timezone=timezone.utc)


def start_scheduler():
    scheduler = BackgroundScheduler()
    # Real incident: Render's free tier sleeps the whole process after
    # ~15 min idle and wakes it on the next incoming HTTP request (e.g.
    # someone opening the dashboard) -- every such wake re-runs this
    # whole function from scratch, registering brand new jobs. APScheduler's
    # IntervalTrigger fires ALMOST IMMEDIATELY upon registration by
    # default (next_run_time defaults to "now"), so a burst of wake-ups
    # in a short window (dashboard checks, a browser tab reloading, etc.)
    # each produced their own immediate dispatcher tick -- these could
    # land close enough together to race past the same once-per-day gate
    # before each other's state write was visible, producing duplicate
    # Telegram sends correlated with activity/traffic rather than any
    # fixed time of day. Giving every job an explicit start_date one full
    # interval in the future means a fresh boot waits for its first
    # natural tick instead of firing instantly, so back-to-back wake-ups
    # can no longer each get an immediate, unsynchronized first run.
    now = datetime.now(timezone.utc)
    scheduler.add_job(run_daily_dispatcher, IntervalTrigger(minutes=5, start_date=now + timedelta(minutes=5)))
    # Re-pull state from GitHub periodically so a locally-placed trade or
    # locally-run job shows up on the cloud dashboard without a manual restart.
    scheduler.add_job(pull_state_from_github, IntervalTrigger(minutes=10, start_date=now + timedelta(minutes=10)))
    # 2-hour expiry safeguard + SL/TP-closure detection -- runs even with
    # nobody looking at the dashboard (the dashboard also calls this on
    # every page load, but that alone wouldn't enforce anything unattended).
    scheduler.add_job(check_open_trades, IntervalTrigger(minutes=5, start_date=now + timedelta(minutes=5)))
    # Catches any OANDA position this app never journaled (e.g. an order
    # confirmation lost to a network timeout right after a real fill) --
    # same "runs unattended too, not just on page load" reasoning as
    # check_open_trades above.
    scheduler.add_job(reconcile_orphan_trades, IntervalTrigger(minutes=5, start_date=now + timedelta(minutes=5)))
    # VWAP Scalp: same uniform 5-minute cadence -- validated at exactly
    # this execution delay in the backtest (see src/vwap_scalp_addon.py's
    # module docstring), not a compromise made after the fact.
    scheduler.add_job(check_vwap_scalp_opportunities,
                       IntervalTrigger(minutes=5, start_date=now + timedelta(minutes=5)))
    # Crypto Flow (off by default): the same 5-minute cadence; it only does work inside its 01:00-04:00 UTC daily entry window
    # (one evaluation per day) and to close a position held 24 hours, and returns immediately otherwise.
    scheduler.add_job(check_crypto_flow, IntervalTrigger(minutes=5, start_date=now + timedelta(minutes=5)))
    # RSI Breakout (off by default): the same 5-minute cadence; each tick closes positions whose RSI crossed back through 50 (or at 15:55 New York) and
    # looks for a fresh RSI cross on the latest completed 5-minute bar of SPX500/NAS100/US30, returning immediately when the toggle is off.
    # TIMED TO THE BAR CLOSE (2026-12-05): with an interval trigger the check's phase was set by when the process last started, so orders went in 14 to 275 seconds after the
    # bar closed; two live stops were hit that the research version survived because the late, worse entry put the stop higher. Both RSI add-ons now run 5 seconds after every
    # 5-minute bar close (since 2026-12-10; 20 seconds from 2026-12-05), with passes at 20 and 50 seconds in case the broker had not yet published the completed bar (each bar
    # is acted on once, and a running check is not re-entered).
    scheduler.add_job(check_rsi_breakout, rsi_bar_close_trigger(), misfire_grace_time=30, coalesce=True)
    # RSI Open (off by default): the same timing; does nothing (no API calls) outside 09:30-10:10 New York unless one of its positions is open, and returns at once when the toggle is off.
    scheduler.add_job(check_rsi_open, rsi_bar_close_trigger(), misfire_grace_time=30, coalesce=True)
    # NAS100 Momentum (on by default, practice account only): decides at 10:00, 10:30 ... 15:30 New York and closes at 16:00; same bar-close timing.
    scheduler.add_job(check_nas100_momentum, rsi_bar_close_trigger(), misfire_grace_time=30, coalesce=True)
    # USD/JPY Breakout (on by default, practice account only): every minute at second 10, but no price requests unless it is 23:00-23:10 New York on a trading evening or it holds orders / a position.
    scheduler.add_job(check_usdjpy_breakout, CronTrigger(minute="*", second=10, timezone=timezone.utc), misfire_grace_time=30, coalesce=True, max_instances=1)
    # One-off catch-up check 60 seconds after boot for the two RSI add-ons (see catch_up_rsi_checks); misfire_grace_time keeps it from being dropped if the scheduler is briefly busy.
    scheduler.add_job(catch_up_rsi_checks, DateTrigger(run_date=now + timedelta(seconds=60)), misfire_grace_time=180)
    # Headline archive (read-only research data, no trading effect): hourly, collects market headlines from Finnhub and public RSS feeds into config/headline_archive.json
    # plus one write-once file per completed UTC day -- see src/headline_archive.py. It never raises, and max_instances=1 stops a slow run from overlapping the next.
    scheduler.add_job(archive_headlines, IntervalTrigger(minutes=60, start_date=now + timedelta(minutes=3)), max_instances=1, coalesce=True)
    scheduler.start()
    return scheduler


# Pull whatever state already exists in GitHub before anything else reads
# local files -- Render's free tier starts with an empty disk on every
# deploy. A no-op if GITHUB_TOKEN/GITHUB_REPO aren't set (local dev).
#
# Wrapped defensively (on top of pull_state_from_github's own internal
# per-file isolation) because this runs at bare module-import time,
# before Flask/gunicorn ever binds to the port -- real incident: a
# degraded GitHub API (504s) let an exception here crash the entire
# app on every boot attempt, which Render's own port-scanner then saw
# as "no open HTTP ports," retrying the same crashing import into a
# boot-crash loop for as long as GitHub stayed unavailable. Falling
# back to whatever's already on local disk (nothing, on a truly fresh
# instance) is strictly better than the app never starting at all.
try:
    pull_state_from_github()
except Exception as e:
    print(f"WARNING: pull_state_from_github failed at startup, continuing with local state: {e}", flush=True)

# RUN_SCHEDULER defaults off; set to "true" on Render once the rest of
# the system is verified, so real Telegram notifications don't start
# firing before that's deliberately turned on.
if os.environ.get("RUN_SCHEDULER", "false") == "true":
    # Detects and alerts on a Render free-tier sleep/cold-boot gap --
    # every wake re-runs this whole module from scratch (see
    # start_scheduler's own comment), so this is the one place that can
    # tell "just booted after a long gap" apart from "just booted
    # normally." See dashboard_state.check_cold_boot_gap.
    try:
        check_cold_boot_gap()
    except Exception as e:
        print(f"WARNING: check_cold_boot_gap failed at startup, continuing: {e}", flush=True)
    start_scheduler()


if __name__ == "__main__":
    # This block only runs for local `python app.py` -- Render's actual
    # startCommand is gunicorn (render.yaml), which never executes it.
    # Previously bound 0.0.0.0 with debug=True unconditionally: 0.0.0.0
    # exposes the dev server to every device on the local network (not
    # just localhost), and Werkzeug's debug mode ships an interactive
    # in-browser console that runs arbitrary Python -- together, anyone
    # else on the same network/VPN could get code execution against a
    # developer's machine. 127.0.0.1 keeps it local-only by default;
    # debug mode now needs an explicit opt-in via FLASK_DEBUG=1.
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    app.run(host="127.0.0.1", port=port, debug=debug)
