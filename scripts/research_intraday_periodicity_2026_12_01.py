"""
Daily research routine, 2026-12-01 (Singapore date). PRE-REGISTERED before any result was seen (this file is committed before its first run).

FAMILY (new): INTRADAY RETURN PERIODICITY (Heston, Korajczyk and Sadka 2010, "Intraday patterns in the cross-section of stock returns"; later shown for futures and FX).
An instrument's return in a given clock hour tends to repeat in the SAME clock hour on the following days (and weeks), because institutional order flow recurs at the same
time (fixings, scheduled rebalancing, regional desks splitting orders through the same hours). The earlier 432-cell hour-of-day scan (2026-10-25) tested FIXED calendar hours
over the whole sample; this test is a ROLLING signal: only the last 20 days (or 8 weeks) at that hour decide, so a pattern may come and go.
MECHANISM (one sentence): recurring same-time-of-day order flow from institutions makes a recent same-hour return pattern persist for a few more days.

INSTRUMENTS (14): EUR_USD, GBP_USD, USD_JPY, AUD_USD, USD_CAD, USD_CHF, NZD_USD, XAU_USD, SPX500_USD, NAS100_USD, US30_USD, DE30_EUR, UK100_GBP, JP225_USD.
DATA: OANDA real bid/ask H1 candles (UTC-aligned) 2016-01-01 .. the latest complete bar at run time (scripts/research_h1_fetch_2026_10_24.py fetcher, END overridden).
SIGNAL for the bar starting at clock hour h (UTC) on date d, computed at the close of the previous bar (nothing from date d's hour-h bar or later):
  x(d', h) = log(mid close / mid open) of the hour-h bar on an earlier date d' (only dates where that bar exists).
  Cell D (daily periodicity): the previous L = 20 dates with an hour-h bar; Cell W (weekly periodicity): the previous L = 8 same-weekday dates with an hour-h bar.
  t = mean(x) / (sd(x) / sqrt(L)); trade if |t| >= 2.0, direction = sign(mean).
  No signal for bars starting 20:00-23:59 UTC (rollover hours with known huge spreads; a fixed cost fact, not tuned here) or on Saturday/Sunday dates.
TRADE: enter at the OPEN of the hour-h bar (ask for longs, bid for shorts), exit at its CLOSE (bid for longs, ask for shorts); one hour, no stop. A trade needs the hour-h bar
  to be the bar directly after the previous bar (contiguous, 1 hour apart).
  R unit = ATR14 of the 14 mid H1 bars ending with the bar BEFORE hour h. Gross = the same trade at mid prices.
CELLS: D and W. K = 2, alpha = 0.025 one-sided, standard errors clustered by date.
PERIODS: discovery 2016-01..2020-12; holdout 2021-01..2025-09 (halves split at 2023-05-15); fresh 2025-10..end.
VERDICT per cell (fixed now): STRICT PASS = holdout >= 300 trades, holdout net > 0 with p < 0.025, both holdout halves net > 0, fresh net > 0, +20% spread holdout net > 0,
  delayed entry holdout net > 0, >= 5 trades a week. PRACTICE-TRIAL BAR = the same without the p condition. Else RULED OUT.
  Delayed entry = enter at the open of the bar AFTER hour h and hold one hour (so it tests whether the edge lives only in that exact hour; expected to hurt by design).
  Also reported: gross (mid) holdout mean and p; a gross edge smaller than the cost is reported as "gross pattern, not tradeable".
EXPECTED FREQUENCY: |t| >= 2 on noise is about 6% of instrument-hours -> about 14 x 20 x 5 x 0.06 = 80 trades a week per cell (far above the 5/week requirement).
SELF-TESTS: (1) the outcome bar replaced by a driftless random walk with the instrument's own hourly volatility and the real spreads: gross must be within 3 se of 0.
  (2) peeking rule: direction = sign of the hour-h bar's own mid move (look-ahead on purpose) must be strongly positive.
  (3) signal-construction check: recomputing the signal with the hour-h bar of date d itself included must change it (proves the decision bar is excluded).
DISCLOSURE: no rolling same-hour periodicity signal has been tested in this programme (grep: Heston, same hour, periodicity: none). The fixed-hour scan found one cell of 432.
Run: python3 scripts/research_intraday_periodicity_2026_12_01.py <data dir>
"""
import json
import os
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

import numpy as np
from scipy.stats import norm

sys.path.insert(0, os.path.dirname(__file__))
INSTR = ["EUR_USD", "GBP_USD", "USD_JPY", "AUD_USD", "USD_CAD", "USD_CHF", "NZD_USD", "XAU_USD",
         "SPX500_USD", "NAS100_USD", "US30_USD", "DE30_EUR", "UK100_GBP", "JP225_USD"]
K, ALPHA, TMIN = 2, 0.05 / 2, 2.0
CELLS = {"D": ("daily", 20), "W": ("weekly", 8)}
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
    return dict(t=t, mo=g("mid", "o"), mh=g("mid", "h"), ml=g("mid", "l"), mc=g("mid", "c"),
                bo=g("bid", "o"), bc=g("bid", "c"), ao=g("ask", "o"), ac=g("ask", "c"))


def signals(a, cell, include_today=False):
    """Yield (index of hour-h bar, direction) for every triggered bar. History per (hour) or (weekday, hour)."""
    kind, L = CELLS[cell]
    hist = defaultdict(list)
    out = []
    x = np.log(a["mc"] / a["mo"])
    for i, t in enumerate(a["t"]):
        key = (t.hour,) if kind == "daily" else (t.weekday(), t.hour)
        h = hist[key]
        if include_today:
            h = h + [x[i]]
        if len(h) >= L and t.hour < 20 and t.weekday() < 5 and i >= 15 and a["t"][i] - a["t"][i - 1] == timedelta(hours=1):
            w = np.array(h[-L:])
            sd = w.std(ddof=1)
            if sd > 0:
                tt = w.mean() / (sd / np.sqrt(L))
                if abs(tt) >= TMIN:
                    out.append((i, 1 if tt > 0 else -1))
        if not include_today:
            hist[key].append(x[i])
        else:
            hist[key].append(x[i])
    return out


def atr(a, i):
    """Mean true range of the 14 bars ending at i-1 (before the traded bar)."""
    h, l, c = a["mh"][i - 14:i], a["ml"][i - 14:i], a["mc"][i - 15:i - 1]
    return float(np.mean(np.maximum(h, c) - np.minimum(l, c)))


def trade(a, i, d, spread_mult=1.0, rw=None):
    j = i
    if j >= len(a["t"]):
        return None
    r = atr(a, i)
    if r <= 0:
        return None
    mo, mc = a["mo"][j], a["mc"][j]
    if rw is not None:
        mc = mo * np.exp(rw)
    hs_o = (a["ao"][j] - a["bo"][j]) / 2 * spread_mult
    hs_c = (a["ac"][j] - a["bc"][j]) / 2 * spread_mult
    gross = d * (mc - mo) / r
    net = gross - (hs_o + hs_c) / r
    return gross, net


def collect(data, cell, mode="base", seed=1):
    rows = []
    rng = np.random.default_rng(seed)
    for inst, a in data.items():
        sig = float(np.std(np.log(a["mc"] / a["mo"])))
        for i, d in signals(a, cell):
            day = a["t"][i].date()
            if mode == "delay":
                k = i + 1
                if k >= len(a["t"]) or a["t"][k] - a["t"][i] != timedelta(hours=1):
                    continue
                res = trade(a, k, d)
            elif mode == "wide":
                res = trade(a, i, d, 1.2)
            elif mode == "rw":
                res = trade(a, i, d, rw=rng.normal(-0.5 * sig * sig, sig))
            elif mode == "peek":
                res = trade(a, i, 1 if a["mc"][i] >= a["mo"][i] else -1)
            else:
                res = trade(a, i, d)
            if res:
                rows.append((day, inst, res[0], res[1]))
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
    # self-test 3: signal construction excludes the decision bar
    a0 = data["EUR_USD"]
    s_ex, s_in = signals(a0, "D"), signals(a0, "D", include_today=True)
    assert s_ex != s_in, "self-test 3 failed: including the decision bar did not change the signal"
    print(f"self-test 3 ok (signals {len(s_ex)} vs {len(s_in)} with the decision bar peeked in)")
    out = {}
    for cell in CELLS:
        base = collect(data, cell)
        n, m, se, p = stat(base, HOLD, 3)
        ng, mg, seg, pg = stat(base, HOLD, 2)
        res = {"hold_net": (n, m, se, p), "hold_gross": (ng, mg, seg, pg)}
        for nm, per in (("disc", DISC), ("ha", HA), ("hb", HB), ("fresh", FRESH)):
            res[nm + "_net"] = stat(base, per, 3)
            res[nm + "_gross"] = stat(base, per, 2)
        res["wide"] = stat(collect(data, cell, "wide"), HOLD, 3)
        res["delay"] = stat(collect(data, cell, "delay"), HOLD, 3)
        rw = collect(data, cell, "rw")
        res["rw_gross"] = stat(rw, (DISC[0], FRESH[1]), 2)
        res["peek_gross"] = stat(collect(data, cell, "peek"), HOLD, 2)
        res["per_week_hold"] = n / weeks(HOLD, base)
        res["by_inst_hold_net"] = {i: stat([r for r in base if r[1] == i], HOLD, 3)[:2] for i in INSTR}
        rwn, rwm, rwse, _ = res["rw_gross"]
        assert abs(rwm) < 3 * rwse, f"self-test 1 failed {cell}: rw gross {rwm} se {rwse}"
        assert res["peek_gross"][1] > 0.3, f"self-test 2 failed {cell}"
        strict = (n >= 300 and m > 0 and p < ALPHA and res["ha_net"][1] > 0 and res["hb_net"][1] > 0 and res["fresh_net"][1] > 0
                  and res["wide"][1] > 0 and res["delay"][1] > 0 and res["per_week_hold"] >= 5)
        trial = (n >= 300 and m > 0 and res["ha_net"][1] > 0 and res["hb_net"][1] > 0 and res["fresh_net"][1] > 0
                 and res["wide"][1] > 0 and res["delay"][1] > 0 and res["per_week_hold"] >= 5)
        res["verdict"] = "STRICT PASS" if strict else ("PRACTICE-TRIAL BAR" if trial else "RULED OUT")
        out[cell] = res
        f3 = lambda s: f"{s[1]:+.3f} (n {s[0]}, p {s[3]:.3f})"
        print(f"\n=== cell {cell} ({CELLS[cell][0]}, L={CELLS[cell][1]}) -> {res['verdict']}")
        print(f"  holdout net {f3(res['hold_net'])}  gross {f3(res['hold_gross'])}")
        for nm in ("disc", "ha", "hb", "fresh"):
            print(f"  {nm:5s} net {f3(res[nm + '_net'])}  gross {f3(res[nm + '_gross'])}")
        print(f"  +20% spread {f3(res['wide'])}  delayed {f3(res['delay'])}  trades/wk {res['per_week_hold']:.1f}")
        print(f"  self-tests: rw gross {rwm:+.4f} (se {rwse:.4f})  peek gross {res['peek_gross'][1]:+.3f}")
        print("  holdout net by instrument: " + ", ".join(f"{i} {v[1]:+.3f}({v[0]})" for i, v in res["by_inst_hold_net"].items()))
    json.dump(out, open(os.path.join(d, "periodicity_results.json"), "w"), default=str, indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
