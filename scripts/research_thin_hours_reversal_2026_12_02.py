"""
Daily research routine, 2026-12-02 (Singapore date). PRE-REGISTERED before any result was seen (this file is committed before its first run).

FAMILY (new): THIN-HOURS REVERSAL ("dead-zone" price impact). Between the New York close and the Tokyo morning (21:00-00:00 UTC) FX liquidity is at its daily low
(dealers roll positions, spreads widen, few natural traders). Order flow in thin markets moves prices more per unit traded (larger temporary price impact), so a move made
in those hours should partly reverse once Tokyo and then London liquidity returns.
MECHANISM (one sentence): price moves made while liquidity is at its daily low carry more temporary price impact, which reverts when normal liquidity returns.
DISCLOSURE: grep of RESEARCH_INDEX.md / DEVELOPMENT_LOG.md for thin hours, dead zone, illiquid, New York close: nothing tested. Related but different families already ruled
out: weekend gap fade (the Friday-Monday window; EXCLUDED here), liquidity-shock fade 2026-11-27 (conditions on spread blowouts at ANY hour), fixed hour-of-day scans.

INSTRUMENTS (12): EUR_USD, GBP_USD, USD_JPY, AUD_USD, USD_CAD, USD_CHF, NZD_USD, EUR_JPY, GBP_JPY, AUD_JPY, EUR_GBP, XAU_USD.
DATA: OANDA real bid/ask H1 candles (UTC-aligned) 2016-01-01 .. the latest complete bar at run time.
SIGNAL (decided at the close of the 23:00 UTC bar on date d-1, i.e. 00:00 UTC of date d, d = Tuesday..Friday only; the Sunday/Monday window is the weekend gap, excluded):
  m = log(mid close of the 23:00 bar / mid open of the 21:00 bar), all three bars 21:00, 22:00, 23:00 of date d-1 must exist.
  z = m / sd(m over the previous 60 valid windows of the same instrument, excluding today's).  Trade if |z| >= 1.0, direction = -sign(m) (FADE).
ENTRY: the OPEN of the 01:00 UTC bar of date d (ask for longs, bid for shorts). The 00:00 bar is skipped on purpose: rollover spreads are still wide then (fixed cost fact).
STOP: distance S = max(|21:00 open - 23:00 close| in price, ATR14 of the 14 H1 mid bars ending with the 23:00 bar). Stop checked on each later bar's bid low (longs) /
  ask high (shorts), gap-aware (fills at the bar open if it opened beyond the stop). R unit = S.
EXIT (the two cells, K = 2, alpha 0.025 one-sided, date-clustered se): T7 = the OPEN of the 07:00 UTC bar (end of Tokyo), T12 = the OPEN of the 12:00 UTC bar (London morning),
  bid for longs, ask for shorts. A missing bar on the way ends the trade at the last available bar's close.
PERIODS: discovery 2016-01..2020-12; holdout 2021-01..2025-09 (halves split at 2023-05-15); fresh 2025-10..end.
VERDICT per cell (fixed now): STRICT PASS = holdout >= 300 trades, holdout net > 0 with p < 0.025, both holdout halves net > 0, fresh net > 0, +20% spread holdout net > 0,
  delayed entry holdout net > 0, >= 5 trades a week. PRACTICE-TRIAL BAR = the same without the p condition. Else RULED OUT.
  Delayed entry = enter at the open of the 02:00 UTC bar instead (same stop distance, same exit).
  Also reported: gross (mid, no spread) holdout mean; by instrument; no financing (every trade closes before the 21:00 UTC rollover).
EXPECTED FREQUENCY: |z| >= 1 on roughly normal moves is about 32% of windows -> 12 instruments x 4 windows a week x 0.32 = about 15 trades a week per cell.
SELF-TESTS: (1) outcome prices after the decision replaced by a driftless random walk with the instrument's own hourly volatility and the real spreads: gross within 3 se of 0.
  (2) peeking rule: direction = sign of the mid move from the entry open to the exit (look-ahead on purpose) must be strongly positive.
  (3) signal construction: including today's window in its own sd baseline must change some signals (proves today's window is excluded from the baseline).
Run: python3 scripts/research_thin_hours_reversal_2026_12_02.py <data dir>
"""
import json
import os
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

import numpy as np
from scipy.stats import norm

sys.path.insert(0, os.path.dirname(__file__))
INSTR = ["EUR_USD", "GBP_USD", "USD_JPY", "AUD_USD", "USD_CAD", "USD_CHF", "NZD_USD", "EUR_JPY", "GBP_JPY", "AUD_JPY", "EUR_GBP", "XAU_USD"]
K, ALPHA, ZMIN, LB = 2, 0.05 / 2, 1.0, 60
CELLS = {"T7": 7, "T12": 12}
DISC = (date(2016, 1, 1), date(2020, 12, 31))
HOLD = (date(2021, 1, 1), date(2025, 9, 30))
HA, HB = (date(2021, 1, 1), date(2023, 5, 14)), (date(2023, 5, 15), date(2025, 9, 30))
FRESH = (date(2025, 10, 1), date(2027, 12, 31))


def get_data(d):
    import research_h1_fetch_2026_10_24 as f
    from oanda_client import OandaClient
    f.END = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:00:00Z")
    cl = OandaClient()
    return {i: f.fetch(cl, i, d) for i in INSTR}


def arrays(cs):
    t = [datetime.fromisoformat(c["time"][:19]).replace(tzinfo=timezone.utc) for c in cs]
    g = lambda side, k: np.array([float(c[side][k]) for c in cs])
    a = dict(t=t, mo=g("mid", "o"), mh=g("mid", "h"), ml=g("mid", "l"), mc=g("mid", "c"),
             bo=g("bid", "o"), bh=g("bid", "h"), bl=g("bid", "l"), bc=g("bid", "c"),
             ao=g("ask", "o"), ah=g("ask", "h"), al=g("ask", "l"), ac=g("ask", "c"))
    a["ix"] = {x: i for i, x in enumerate(t)}
    return a


def rw_bars(start, sig, n, rng, K=200):
    """Driftless (in price) random walk with K sub-steps per bar (K=200: a coarse K=12 overshoots stops between sub-steps, +0.08 R bias seen): returns bar opens, highs, lows built from the SAME path (self-test fix 2026-12-02,
    the first version drew highs / lows independently of the path, which biased stop fills; disclosed in the log)."""
    s = sig / np.sqrt(K)
    steps = rng.normal(-0.5 * s * s, s, n * K)
    path = start * np.exp(np.concatenate([[0.0], np.cumsum(steps)]))
    mo = path[0:n * K:K]
    mh = np.array([path[k * K:(k + 1) * K + 1].max() for k in range(n)])
    ml = np.array([path[k * K:(k + 1) * K + 1].min() for k in range(n)])
    return mo, mh, ml


def atr(a, i):
    h, l, c = a["mh"][i - 13:i + 1], a["ml"][i - 13:i + 1], a["mc"][i - 14:i]
    return float(np.mean(np.maximum(h, c) - np.minimum(l, c)))


def signals(a, include_today=False):
    """List of (date d, index of the 23:00 bar of d-1, direction, stop distance)."""
    out, hist = [], []
    days = sorted({t.date() for t in a["t"]})
    for d0 in days:
        if d0.weekday() > 3:                     # d-1 must be Mon..Thu so d is Tue..Fri
            continue
        base = datetime(d0.year, d0.month, d0.day, tzinfo=timezone.utc)
        idx = [a["ix"].get(base + timedelta(hours=h)) for h in (21, 22, 23)]
        if any(i is None for i in idx) or idx[0] < 20:
            continue
        i21, i23 = idx[0], idx[2]
        m = float(np.log(a["mc"][i23] / a["mo"][i21]))
        h = hist + [m] if include_today else hist
        if len(h) >= LB:
            sd = float(np.std(h[-LB:], ddof=1))
            if sd > 0 and abs(m) / sd >= ZMIN:
                s = max(abs(a["mc"][i23] - a["mo"][i21]), atr(a, i23))
                out.append((d0 + timedelta(days=1), i23, -1 if m > 0 else 1, s))
        hist.append(m)
    return out


def simulate(a, d, i23, direc, s, exit_h, entry_h=1, spread_mult=1.0, rw=None, peek=False):
    day = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
    ie = a["ix"].get(day + timedelta(hours=entry_h))
    ix = a["ix"].get(day + timedelta(hours=exit_h))
    if ie is None or ix is None or ix <= ie:
        return None
    seg = list(range(ie, ix + 1))
    mo = a["mo"][seg].copy()
    hs_o = (a["ao"][seg] - a["bo"][seg]) / 2 * spread_mult
    mh, ml = a["mh"][seg].copy(), a["ml"][seg].copy()
    hs_h, hs_l = (a["ah"][seg] - a["bh"][seg]) / 2 * spread_mult, (a["al"][seg] - a["bl"][seg]) / 2 * spread_mult
    if rw is not None:                           # random walk replaces all outcome prices after the decision
        sig, rng = rw
        mo, mh, ml = rw_bars(a["mo"][ie], sig, len(seg), rng)
    if peek:
        direc = 1 if mo[-1] >= mo[0] else -1
    entry_mid = mo[0]
    fill = entry_mid + direc * hs_o[0]
    stop = fill - direc * s
    gross_exit = mo[-1]
    net_exit = mo[-1] - direc * hs_o[-1]
    for k in range(len(seg) - 1):                # bars from the entry bar up to the bar before the exit bar
        if k > 0:
            op = mo[k] - direc * hs_o[k]
            if (direc == 1 and op <= stop) or (direc == -1 and op >= stop):
                return (op + direc * hs_o[k] - entry_mid) * direc / s, (op - fill) * direc / s
        lo = ml[k] - hs_l[k] if direc == 1 else None
        hi = mh[k] + hs_h[k] if direc == -1 else None
        if (direc == 1 and lo <= stop) or (direc == -1 and hi >= stop):
            gstop = stop + direc * hs_o[k]
            return (gstop - entry_mid) * direc / s, -1.0
    return (gross_exit - entry_mid) * direc / s, (net_exit - fill) * direc / s


def collect(data, exit_h, mode="base", seed=7):
    rows, rng = [], np.random.default_rng(seed)
    for inst, a in data.items():
        sig = float(np.std(np.diff(np.log(a["mc"]))))
        for d, i23, direc, s in signals(a):
            kw = {}
            if mode == "wide":
                kw["spread_mult"] = 1.2
            elif mode == "delay":
                kw["entry_h"] = 2
            elif mode == "rw":
                kw["rw"] = (sig, rng)
            elif mode == "peek":
                kw["peek"] = True
            res = simulate(a, d, i23, direc, s, exit_h, **kw)
            if res:
                rows.append((d, inst, res[0], res[1]))
    return rows


def stat(rows, per, col):
    v = [(r[0], r[col]) for r in rows if per[0] <= r[0] <= per[1]]
    if len(v) < 2:
        return len(v), float("nan"), float("nan"), float("nan")
    x = np.array([q[1] for q in v])
    byd = defaultdict(float)
    for dd, q in v:
        byd[dd] += q - x.mean()
    se = np.sqrt(sum(s * s for s in byd.values())) / len(x)
    return len(x), float(x.mean()), float(se), float(1 - norm.cdf(x.mean() / se))


def weeks(per, rows):
    ds = [r[0] for r in rows if per[0] <= r[0] <= per[1]]
    return (max(ds) - min(ds)).days / 7 if ds else float("nan")


def main(d):
    raw = get_data(d)
    data = {i: arrays(cs) for i, cs in raw.items()}
    for i, a in data.items():
        print(f"{i}: {len(a['t'])} bars {a['t'][0]:%Y-%m-%d} .. {a['t'][-1]:%Y-%m-%d %H:%M}")
    s_ex, s_in = signals(data["EUR_USD"]), signals(data["EUR_USD"], include_today=True)
    assert s_ex != s_in, "self-test 3 failed"
    print(f"self-test 3 ok ({len(s_ex)} vs {len(s_in)} signals with today's window in its own baseline)")
    out = {}
    for cell, exit_h in CELLS.items():
        base = collect(data, exit_h)
        res = {}
        for nm, per in (("hold", HOLD), ("disc", DISC), ("ha", HA), ("hb", HB), ("fresh", FRESH)):
            res[nm + "_net"], res[nm + "_gross"] = stat(base, per, 3), stat(base, per, 2)
        n, m, se, p = res["hold_net"]
        res["wide"] = stat(collect(data, exit_h, "wide"), HOLD, 3)
        res["delay"] = stat(collect(data, exit_h, "delay"), HOLD, 3)
        rw = stat(collect(data, exit_h, "rw"), (DISC[0], FRESH[1]), 2)
        res["rw_gross"], res["peek_gross"] = rw, stat(collect(data, exit_h, "peek"), HOLD, 2)
        res["per_week_hold"] = n / weeks(HOLD, base)
        res["by_inst_hold_net"] = {i: stat([r for r in base if r[1] == i], HOLD, 3)[:2] for i in INSTR}
        assert abs(rw[1]) < 3 * rw[2], f"self-test 1 failed {cell}: rw gross {rw[1]} se {rw[2]}"
        assert res["peek_gross"][1] > 0.3, f"self-test 2 failed {cell}"
        trial = (n >= 300 and m > 0 and res["ha_net"][1] > 0 and res["hb_net"][1] > 0 and res["fresh_net"][1] > 0
                 and res["wide"][1] > 0 and res["delay"][1] > 0 and res["per_week_hold"] >= 5)
        res["verdict"] = "STRICT PASS" if (trial and p < ALPHA) else ("PRACTICE-TRIAL BAR" if trial else "RULED OUT")
        out[cell] = res
        f3 = lambda s: f"{s[1]:+.3f} (n {s[0]}, p {s[3]:.3f})"
        print(f"\n=== cell {cell} (exit {exit_h:02d}:00 UTC) -> {res['verdict']}")
        for nm in ("hold", "disc", "ha", "hb", "fresh"):
            print(f"  {nm:5s} net {f3(res[nm + '_net'])}  gross {f3(res[nm + '_gross'])}")
        print(f"  +20% spread {f3(res['wide'])}  delayed {f3(res['delay'])}  trades/wk {res['per_week_hold']:.1f}")
        print(f"  self-tests: rw gross {rw[1]:+.4f} (se {rw[2]:.4f})  peek gross {res['peek_gross'][1]:+.3f}")
        print("  holdout net by instrument: " + ", ".join(f"{i} {v[1]:+.3f}({v[0]})" for i, v in res["by_inst_hold_net"].items()))
    json.dump(out, open(os.path.join(d, "thin_hours_results.json"), "w"), default=str, indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
