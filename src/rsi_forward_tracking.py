"""
Forward-test TRACKING for the two RSI add-ons (user request 2026-12-06, after scripts/research_rsi_open_deep_dive_2026_12_06.py). READ-ONLY: this module only reads the journal and the add-on logs; it places, skips and
changes nothing, and no trading decision depends on it.

WHY: the 2026-12-06 deep dive found (a) the net edge of the US-open RSI rule sits in NAS100 (1,523 research trades, mean +0.30 R, positive in 9 of 11 years) while SPX500 + US30 together are about zero (+0.016 R); (b) the
overnight-gap-aligned trades looked much better in 2021-2024 but the filter failed its pre-registered rule (no difference in 2016-2020, fresh data went the other way). Both are HYPOTHESES from one sample, chosen after
looking, so they are tracked on live data and nothing is switched.
TRACKED, for each add-on separately:
  * NAS100 alone vs SPX500 + US30 together (closed trades, mean R = realized P&L / risk at entry, win rate, 95% lower bound of the mean).
  * Gap-aligned vs not aligned: every opened signal is tagged in the add-on's log with the overnight gap (today's 09:30 New York open minus the previous cash session's last close, mid prices) and whether it is aligned
    with the trade (long: gap >= 0, short: gap <= 0); closed trades are matched to their log entry on the instrument and the opening time (within 3 minutes). Also for NAS100 alone.
PRE-REGISTERED READINGS (fixed 2026-12-06, before any live data on these splits):
  * NAS100 EVIDENCE: the group passes the live bar of EVIDENCE_BAR.md only with at least 100 closed trades, mean R > 0 and the 95% lower bound of mean R above 0. Fewer is 'too few to judge', whatever the mean.
    A pass would justify a PRE-REGISTERED proposal to trade NAS100 only; it never switches anything by itself, and SPX500 / US30 stay on until the user decides.
  * GAP EVIDENCE: aligned minus not aligned counts only with at least 200 aligned and 100 not-aligned closed trades and z >= 2.0 (the rule already used by rsi_open_addon.rsi_open_gap_stats). Below that, 'too few'.
At the live rate (13 closed trades in the first 10 days, about 35% on NAS100) 100 NAS100 trades take on the order of 7-9 months; the gap split needs longer.
"""
from __future__ import annotations

import math
from datetime import datetime

from trade_journal import FAILED, SUCCESSFUL

NAS = "NAS100_USD"
MIN_TRADES_PASS = 100
GAP_MIN_ALIGNED, GAP_MIN_NOT, GAP_Z = 200, 100, 2.0
MATCH_SECONDS = 180


def _closed(entries: list, tag: str) -> list:
    return [e for e in entries if e.get("experiment_tag") == tag and e.get("status") in (SUCCESSFUL, FAILED)
            and e.get("realized_pnl") is not None and e.get("risk_amount")]


def _r(e: dict) -> float:
    return e["realized_pnl"] / e["risk_amount"]


def summarize(xs: list) -> dict:
    n = len(xs)
    if n == 0:
        return {"n": 0, "wins": 0, "mean_r": None, "se": None, "lcb95": None, "total_r": 0.0}
    m = sum(xs) / n
    se = (sum((x - m) ** 2 for x in xs) / (n - 1)) ** 0.5 / math.sqrt(n) if n > 1 else None
    return {"n": n, "wins": sum(1 for x in xs if x > 0), "mean_r": m, "se": se, "lcb95": (m - 1.96 * se) if se is not None else None, "total_r": sum(xs)}


def instrument_split(entries: list, tag: str) -> dict:
    """Closed trades of one add-on: NAS100 alone, SPX500 + US30 together, and each instrument."""
    closed = _closed(entries, tag)
    out = {"NAS100": summarize([_r(e) for e in closed if e["instrument"] == NAS]),
           "OTHERS": summarize([_r(e) for e in closed if e["instrument"] != NAS])}
    for ins in sorted({e["instrument"] for e in closed}):
        out[ins] = summarize([_r(e) for e in closed if e["instrument"] == ins])
    return out


def _match(entries: list, log: list, tag: str, only_instrument: str = None) -> list:
    """[(entry, log entry)] closed trades of this add-on matched to the 'opened' log entry that carries a gap tag."""
    opened = [l for l in log if l.get("result") == "opened" and l.get("gap_aligned") is not None]
    out = []
    for e in _closed(entries, tag):
        if only_instrument and e["instrument"] != only_instrument:
            continue
        try:
            t_open = datetime.fromisoformat(e["opened_at"])
        except Exception:
            continue
        best = None
        for l in opened:
            if l["instrument"] != e["instrument"]:
                continue
            try:
                dt = abs((datetime.fromisoformat(l["at"]) - t_open).total_seconds())
            except Exception:
                continue
            if dt <= MATCH_SECONDS and (best is None or dt < best[0]):
                best = (dt, l)
        if best:
            out.append((e, best[1]))
    return out


def gap_split(entries: list, log: list, tag: str, only_instrument: str = None) -> dict:
    pairs = _match(entries, log, tag, only_instrument)
    a = summarize([_r(e) for e, l in pairs if l["gap_aligned"]])
    b = summarize([_r(e) for e, l in pairs if not l["gap_aligned"]])
    diff = z = None
    if a["mean_r"] is not None and b["mean_r"] is not None and a["se"] and b["se"]:
        diff = a["mean_r"] - b["mean_r"]
        z = diff / math.sqrt(a["se"] ** 2 + b["se"] ** 2)
    ready = a["n"] >= GAP_MIN_ALIGNED and b["n"] >= GAP_MIN_NOT
    return {"aligned": a, "not_aligned": b, "difference": diff, "z": z, "ready": ready, "supports_filter": bool(ready and z is not None and z >= GAP_Z)}


def nas_verdict(s: dict) -> str:
    if s["n"] < MIN_TRADES_PASS:
        return f"too few to judge ({s['n']}/{MIN_TRADES_PASS} closed trades)"
    return "PASSES the live bar" if (s["mean_r"] > 0 and s["lcb95"] is not None and s["lcb95"] > 0) else "does not pass the live bar"


def _fmt_mean(s: dict) -> str:
    return "no closed trades" if not s["n"] else f"{s['n']} closed, mean {s['mean_r']:+.2f} R, {100 * s['wins'] / s['n']:.0f}% win"


def tracking_lines(entries: list, logs: dict) -> list:
    """Lines for the Telegram digest. entries = the journal; logs = {tag: add-on log}. [] when nothing has closed yet."""
    from rsi_breakout_addon import RSI_BREAKOUT_TAG
    from rsi_open_addon import RSI_OPEN_TAG
    names = {RSI_BREAKOUT_TAG: "Breakout", RSI_OPEN_TAG: "Open"}
    lines = []
    for tag, name in names.items():
        sp = instrument_split(entries, tag)
        if not (sp["NAS100"]["n"] or sp["OTHERS"]["n"]):
            continue
        lines.append(f"  {name}: NAS100 {_fmt_mean(sp['NAS100'])} ({nas_verdict(sp['NAS100'])}) | SPX500+US30 {_fmt_mean(sp['OTHERS'])}")
        g = gap_split(entries, logs.get(tag, []), tag)
        if g["aligned"]["n"] or g["not_aligned"]["n"]:
            lines.append(f"  {name} gap: aligned {_fmt_mean(g['aligned'])} | against {_fmt_mean(g['not_aligned'])}" + ("" if g["ready"] else " (too few to judge)"))
    return (["  Tracking (nothing is switched by these):"] + lines) if lines else []
