"""
Pure message-formatting functions for the four Telegram touchpoints
agreed on: the 9:30pm SGT potential-trades list, execution/close
notices, the 1am SGT nightly review (a review checkpoint, NOT a forced
close -- trades can carry across sessions once broker-protected), and
the weekly summary. Kept separate from telegram_notifier.py
so message content is testable without any network call.
"""
from __future__ import annotations


def format_market_closed_message(reopen_sgt) -> str:
    """reopen_sgt: an SGT-tzinfo datetime -- the moment forex reopens.
    Sent once on the open-to-closed transition (see
    scheduled_jobs.check_market_status_transition), not on every tick."""
    return (
        f"🌙 <b>Forex market closed</b> for the weekend.\n"
        f"Reopens {reopen_sgt.strftime('%A %H:%M')} SGT."
    )


def format_market_open_message(close_sgt) -> str:
    """close_sgt: an SGT-tzinfo datetime -- the moment forex next closes."""
    return (
        f"🔔 <b>Forex market open</b>.\n"
        f"Trading until {close_sgt.strftime('%A %H:%M')} SGT."
    )


def format_scan_digest_message(scan_count: int, instruments: list, window_start_sgt=None,
                                open_trades: list | None = None, risk_skips: list | None = None,
                                vwap_buckets: list | None = None, rsi_stats: dict | None = None, noise_stats: dict | None = None, breakout_stats: dict | None = None) -> str:
    """The interval scanner is deliberately silent otherwise -- only an
    actual executed trade notifies -- so this periodic digest is the only
    proof-of-life during a stretch where nothing qualified. window_start_sgt:
    an SGT-tzinfo datetime (the previous digest's own send time) or None on
    the very first digest, when there's no prior "since" to report.

    Real feedback this addresses: "Scan check-in" / "N scans ... covering
    X, Y, Z" read as ambiguous -- unclear whether it meant each pair got
    scanned N times, or that a scan simply completed. Reworded to lead with
    what actually happened (a periodic scan completed) and state the tick
    count as its own clearly-labeled detail, not the headline noun.

    open_trades: trade_monitor.live_trades_view()'s own row shape
    (instrument/direction/unrealized_pnl/account_currency), or None when
    that lookup itself failed (a transient OANDA hiccup) -- distinct from
    an empty list (successfully checked, genuinely nothing open). Only
    the None case omits this section entirely, since claiming "no trade
    open" when the check itself failed would be reporting something this
    app doesn't actually know. Second piece of real feedback this
    addresses: no visibility into whether a trade was quietly open (and
    how it was doing) between the sparser trade-executed/trade-closed
    alerts.

    risk_skips: dashboard_state.record_risk_limit_skip()'s own raw
    "{source}: {message}" strings accumulated since the last digest, or
    None/empty to omit this section. User request: the digest already
    says "no new trades" every ~3 hours but gave no indication a risk/
    tolerance limit was WHY -- that was only ever visible in Render's
    own logs.

    Two refinements (2026-09-10, user feedback -- the digest had
    "started to get too overwhelmed with irrelevant info"):

    1. Reward:risk-floor skips (VWAP Scalp's own MIN_REWARD_RISK_RATIO
       filter) are dropped from this section entirely -- they fire very
       often and aren't actionable the way an account-wide breaker is;
       still recorded in state and still printed at the call site in
       vwap_scalp_addon.py, just not worth a Telegram line every time.

    2. Grouped by REASON CATEGORY (source + the message's fixed prefix
       up to its second colon, numbers stripped), not exact string
       match. A plain count-by-exact-string here was close to useless
       for the messages that actually matter: "Max drawdown breaker
       tripped: 20.1% >= 20.0%..." and "...20.2%..." are the SAME
       underlying event repeating, but differ in their embedded live
       percentage every single time (same for daily-loss-limit and
       trades-per-day messages) -- an exact-match Counter almost never
       actually grouped a repeated trip, producing a wall of
       near-identical single-occurrence lines instead of one grouped,
       counted one. Still shows one full representative example (the
       most recent occurrence) per category, so the real numbers stay
       visible -- just counted correctly. Capped at the 5 most common
       categories so one especially noisy limit can't blow up the
       message length.

    vwap_buckets: vwap_scalp_addon.vwap_scalp_bucket_summary()'s own
    per-time-bucket rows (label_sgt/session/count/cap/wins/losses/
    win_rate_pct), or None to omit this section entirely (VWAP Scalp
    disabled, or the lookup failed -- distinct from "computed and
    genuinely zero everywhere", which still shows). User request: the
    daily/per-bucket caps this restricts trades to are otherwise
    invisible outside Render's own logs -- shown even when every count
    is 0 so the user can confirm this is actually being tracked, not
    just when something happened to trip a cap. win_rate_pct (2026-09-09
    user request) shows which time-of-day sessions are actually paying
    off today, not just how many trades landed there -- omitted per-
    bucket (not shown as 0%) when that bucket has no closed trades yet."""
    since = f" since {window_start_sgt.strftime('%H:%M')} SGT" if window_start_sgt else ""
    if scan_count == 0:
        base = f"✅ <b>Periodic scan complete</b>\nNo pairs were in their trading window{since}. No new trades."
    else:
        pairs = ", ".join(instruments) if instruments else "no pairs"
        plural = "cycle" if scan_count == 1 else "cycles"
        base = (
            f"✅ <b>Periodic scan complete</b>\n"
            f"Checked {pairs} across {scan_count} scan {plural}{since}.\n"
            f"No new trades from this window."
        )

    if open_trades is None:
        pass
    elif not open_trades:
        base += "\n\nNo trade currently open."
    else:
        lines = [
            f"  {t['instrument']} {t['direction']}: "
            f"{t['unrealized_pnl']:+.2f} {t.get('account_currency', '')}" if t.get("unrealized_pnl") is not None
            else f"  {t['instrument']} {t['direction']}: P&L unavailable"
            for t in open_trades
        ]
        header = "Open trade" if len(open_trades) == 1 else "Open trades"
        base += f"\n\n📈 <b>{header}</b>\n" + "\n".join(lines)

    actionable_skips = [s for s in (risk_skips or []) if "reward:risk" not in s]
    if actionable_skips:
        from collections import Counter
        category_counts = Counter()
        category_example = {}
        for s in actionable_skips:
            # Split on the first 2 colons: "{source}: {fixed message
            # prefix}: {live numbers}". Messages with only 1 colon total
            # (e.g. "Base strategy scan: Account equity is zero or
            # negative", no embedded number) fall through cleanly --
            # split(..., 2) just returns fewer parts, and joining
            # whatever's there reproduces the whole string, which is
            # already stable with nothing to strip.
            parts = s.split(":", 2)
            category = ":".join(parts[:2]).strip()
            category_counts[category] += 1
            category_example[category] = s  # most recent full message wins -- keeps the real numbers visible
        lines = [f"  {category_example[cat]}" + (f" (×{n})" if n > 1 else "")
                 for cat, n in category_counts.most_common(5)]
        base += (
            f"\n\n⚠️ <b>Risk limit reached, trades restricted</b> ({len(actionable_skips)} total this window)\n"
            + "\n".join(lines)
        )

    if vwap_buckets:
        lines = [
            f"  {b['label_sgt']}: {b['count']}/{b['cap']}"
            + (f" -- {b['win_rate_pct']:.0f}% win ({b['wins']}W/{b['losses']}L)"
               if b.get("win_rate_pct") is not None else "")
            for b in vwap_buckets
        ]
        base += "\n\n📊 <b>VWAP Scalp trades today by session (SGT)</b>\n" + "\n".join(lines)

    if rsi_stats:
        # RSI Breakout forward test (2026-11-24): running stats so the experiment can be followed on Telegram without opening the dashboard.
        n = rsi_stats["closed"]
        decided = rsi_stats["wins"] + rsi_stats["losses"]
        win = f", {100 * rsi_stats['wins'] / decided:.0f}% win" if decided else ""
        mean_r = f", mean {rsi_stats['mean_r']:+.2f} R" if rsi_stats.get("mean_r") is not None else ""
        lines = [
            f"  Closed: {n} ({rsi_stats['wins']}W/{rsi_stats['losses']}L{win}), P&L {rsi_stats['pnl']:+.2f} {rsi_stats.get('currency', '')}{mean_r}",
            f"  Open now: {rsi_stats['open']}, opened today (UTC): {rsi_stats['opened_today']}",
            f"  Trial: {min(n, 100)}/100 trades to the first check (stop if mean R is below -0.10); judged at about 450",
        ]
        if rsi_stats.get("stop_rule"):
            lines.append(f"  ⛔ {rsi_stats['stop_rule']}: switch it off and review")
        lines.extend(rsi_stats.get("tracking") or [])
        base += "\n\n🧪 <b>RSI Breakout (forward test, US indices)</b>\n" + "\n".join(lines)

    if noise_stats:
        n = noise_stats["closed"]
        decided = noise_stats["wins"] + noise_stats["losses"]
        win = f", {100 * noise_stats['wins'] / decided:.0f}% win" if decided else ""
        r = f", mean {noise_stats['mean_r']:+.2f} R, total {noise_stats['total_r']:+.1f} R" if noise_stats.get("mean_r") is not None else ""
        lines = [
            f"  Closed: {n} ({noise_stats['wins']}W/{noise_stats['losses']}L{win}), P&L {noise_stats['pnl']:+.2f} {noise_stats.get('currency', '')}{r}",
            f"  Open now: {noise_stats['open']}, opened today (UTC): {noise_stats['opened_today']}",
            f"  Trial: {min(n, 100)}/100 trades to the first check; the expected +0.05 R needs about 500-700 trades to confirm",
        ]
        if noise_stats.get("stop_rule"):
            lines.append(f"  ⛔ {noise_stats['stop_rule']}: switch it off and review")
        base += "\n\n🧭 <b>NAS100 Momentum (forward test)</b>\n" + "\n".join(lines)

    if breakout_stats:
        n = breakout_stats["closed"]
        decided = breakout_stats["wins"] + breakout_stats["losses"]
        win = f", {100 * breakout_stats['wins'] / decided:.0f}% win" if decided else ""
        r = f", mean {breakout_stats['mean_r']:+.2f} R, total {breakout_stats['total_r']:+.1f} R" if breakout_stats.get("mean_r") is not None else ""
        lines = [
            f"  Closed: {n} ({breakout_stats['wins']}W/{breakout_stats['losses']}L{win}), P&L {breakout_stats['pnl']:+.2f} {breakout_stats.get('currency', '')}{r}",
            f"  Open now: {breakout_stats['open']}, opened today (UTC): {breakout_stats['opened_today']}",
            f"  Trial: {min(n, 150)}/150 trades to the first check; the expected +0.10 R needs about 900 trades to confirm",
        ]
        if breakout_stats.get("stop_rule"):
            lines.append(f"  ⛔ {breakout_stats['stop_rule']}: switch it off and review")
        base += "\n\n🧭 <b>USD/JPY Breakout (forward test)</b>\n" + "\n".join(lines)

    return base


def format_trade_executed_message(trade: dict) -> str:
    return (
        f"<b>Trade executed</b>: {trade['instrument']} {trade['direction']}\n"
        f"Entry: {trade['entry_price']} | TP: {trade['take_profit']} | SL: {trade['stop_loss']}\n"
        f"Size: {trade['units']} units"
    )


def format_trade_closed_message(trade: dict) -> str:
    outcome = trade["outcome"]
    emoji = "✅" if outcome == "WIN" else ("❌" if outcome == "LOSS" else "⏳")
    return (
        f"{emoji} <b>Trade closed</b>: {trade['instrument']} {trade['direction']} -- {outcome}\n"
        f"Exit: {trade['exit_price']} | P&L: {trade['pnl']:+.2f} {trade.get('currency', '')}"
    )


def format_nightly_review_message(closed_trades: list, starting_equity: float, ending_equity: float) -> str:
    wins = sum(1 for t in closed_trades if t["outcome"] == "WIN")
    losses = sum(1 for t in closed_trades if t["outcome"] == "LOSS")
    pnl = ending_equity - starting_equity
    pnl_pct = 100 * pnl / starting_equity if starting_equity else 0.0

    lines = [
        "<b>Nightly review (1am SGT)</b>",
        f"Closed trades: {len(closed_trades)} ({wins}W / {losses}L)",
        f"P&L tonight: {pnl:+.2f} ({pnl_pct:+.2f}%)",
    ]
    for t in closed_trades[-20:]:
        lines.append(f"  {t['instrument']} {t['direction']}: {t['outcome']}")
    if len(closed_trades) > 20:
        lines.append(f"  ...and {len(closed_trades) - 20} earlier")
    if not closed_trades:
        lines.append("No trades closed tonight -- anything still open carries into tomorrow, broker-protected.")
    return "\n".join(lines)


def format_weekly_summary_message(week_stats: dict) -> str:
    """Sent once the forex week has closed (after the Friday pre-close
    cancel-all). Replaces the old "Friday self-reflection" (2026-10-02,
    user request: the pair-by-pair commentary wasn't relevant anymore --
    the weekly analysis is now Claude's own scheduled research routine,
    not a Telegram blurb). Absolute amounts only, not percentages:
    profit, loss and net in account currency, plus the win rate."""
    total = week_stats["total_trades"]
    if total == 0:
        return "<b>Weekly summary</b>\nNo trades closed this week."

    currency = week_stats.get("currency") or ""
    wins, losses = week_stats["wins"], week_stats["losses"]
    win_rate = week_stats.get("win_rate_pct")
    others = total - wins - losses  # breakeven / unrecoverable placeholders -- in neither W nor L

    trades_line = f"Trades: {total} ({wins}W / {losses}L)"
    if others:
        trades_line += f" + {others} breakeven/unrecoverable"
    if win_rate is not None:
        trades_line += f" -- {win_rate:.1f}% win rate"

    return "\n".join([
        "<b>Weekly summary</b>",
        trades_line,
        f"Profit: {week_stats['gross_profit']:+.2f} {currency} ({wins} wins)",
        f"Loss: {week_stats['gross_loss']:+.2f} {currency} ({losses} losses)",
        f"Net P&L: {week_stats['pnl']:+.2f} {currency}",
    ])
