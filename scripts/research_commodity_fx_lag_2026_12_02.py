"""
Daily research routine, 2026-12-02 (Singapore date). PRE-REGISTERED before any result was seen (this file is committed before its first run).

FAMILY (new pairs and horizon): COMMODITY -> COMMODITY-CURRENCY LAG AT ONE HOUR. Canada and Norway export oil, Australia exports copper; FX desks that price these currencies
are not the same desks that trade the commodity, so a large one-hour commodity move may reach the currency with a delay (slow cross-market information diffusion,
Hong-Torous-Valkanov 2007 'Do industries lead stock markets?' style; Ferraro-Rogoff-Rossi 2015 found the daily oil -> CAD link).
MECHANISM (one sentence): information in a big commodity move diffuses slowly to the currency of the country that exports it.
DISCLOSURE: the 2026-11-30 intra-OANDA lag test (5-minute bars, bonds / indices / gold -> silver) found related OANDA feeds reprice within one 5-minute bar; this test uses
different pairs (oil -> CAD, NOK; copper -> AUD) and a one-hour horizon, which that test did not cover. One primary hypothesis, K = 1.

PAIRS (leader -> laggard, sign): WTICO_USD -> USD_CAD (-1), WTICO_USD -> USD_NOK (-1), XCU_USD -> AUD_USD (+1). sign = direction of the laggard trade for a leader UP move.
DATA: OANDA real bid/ask H1 candles 2016-01-01 .. the latest complete bar. Bars are matched by timestamp.
SIGNAL at the close of hour bar t (both instruments have bar t and bar t-1 is contiguous; bar t starts 01:00-18:00 UTC on a weekday):
  zL = leader log(mid close / mid open) of bar t / sd of the leader's previous 500 bar returns (bar t excluded); zF = same for the laggard.
  Trade if |zL| >= 2.0 and |zF| < 1.0; laggard direction = sign * sign(zL).
TRADE: enter the laggard at the OPEN of bar t+1 (ask long / bid short), exit at the OPEN of bar t+3 (two hours); stop 1.5 x laggard ATR14 (14 bars ending at t), gap-aware,
  on bid low / ask high. R = the stop distance. No financing (no 21:00 UTC rollover is crossed: last entry 19:00, exit by 21:00).
PERIODS: discovery 2016-01..2020-12; holdout 2021-01..2025-09 (halves at 2023-05-15); fresh 2025-10..end.
VERDICT: STRICT PASS = holdout >= 300 trades, net > 0 with p < 0.05 (K = 1), both halves > 0, fresh > 0, +20% spread > 0, delayed entry (enter at the bar t+2 open, exit at the
  bar t+4 open, so the hold stays two hours) > 0, >= 5 trades a week. PRACTICE-TRIAL BAR = the same without p. Else RULED OUT. Date-clustered se.
EXPECTED FREQUENCY: |zL| >= 2 on about 5% of ~90 eligible hours a week x 3 pairs, about 70% with a quiet laggard -> about 9 trades a week.
SELF-TESTS: (1) laggard outcome prices after t replaced by a driftless random walk: gross within 3 se of 0; (2) peeking (direction = sign of the laggard's own move over
  the holding window) strongly positive; (3) including bar t in its own sd baseline changes some signals.
Run: python3 scripts/research_commodity_fx_lag_2026_12_02.py <data dir>
"""
import os
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import research_thin_hours_reversal_2026_12_02 as th   # arrays(), stat(), weeks() and period constants reused

PAIRS = [("WTICO_USD", "USD_CAD", -1), ("WTICO_USD", "USD_NOK", -1), ("XCU_USD", "AUD_USD", 1)]
ALPHA, LB, ZL, ZF, HOLDH, STOPATR = 0.05, 500, 2.0, 1.0, 2, 1.5


def zs(a, include_today=False):
    x = np.log(a["mc"] / a["mo"])
    z = np.full(len(x), np.nan)
    for i in range(LB, len(x)):
        w = x[i - LB + (1 if include_today else 0):i + (1 if include_today else 0)]
        sd = w.std(ddof=1)
        if sd > 0:
            z[i] = x[i] / sd
    return z


def signals(L, F, sign, include_today=False):
    zl, zf = zs(L, include_today), zs(F, include_today)
    out = []
    for i, t in enumerate(F["t"]):
        if i < 15 or t.weekday() > 4 or not (1 <= t.hour <= 18):
            continue
        j = L["ix"].get(t)
        if j is None or np.isnan(zl[j]) or np.isnan(zf[i]) or F["t"][i] - F["t"][i - 1] != timedelta(hours=1):
            continue
        if abs(zl[j]) >= ZL and abs(zf[i]) < ZF:
            out.append((i, sign * (1 if zl[j] > 0 else -1)))
    return out


def simulate(F, i, d, delay=0, spread_mult=1.0, rw=None, peek=False):
    ie, ix = i + 1 + delay, i + 1 + delay + HOLDH
    if ix >= len(F["t"]) or F["t"][ix] - F["t"][ie] != timedelta(hours=HOLDH):
        return None
    s = STOPATR * th.atr(F, i)
    if s <= 0:
        return None
    seg = list(range(ie, ix + 1))
    mo, mh, ml = F["mo"][seg].copy(), F["mh"][seg].copy(), F["ml"][seg].copy()
    hs_o = (F["ao"][seg] - F["bo"][seg]) / 2 * spread_mult
    hs_h, hs_l = (F["ah"][seg] - F["bh"][seg]) / 2 * spread_mult, (F["al"][seg] - F["bl"][seg]) / 2 * spread_mult
    if rw is not None:
        sig, rng = rw
        steps = rng.normal(-0.5 * sig * sig, sig, len(seg))
        path = F["mo"][ie] * np.exp(np.concatenate([[0.0], np.cumsum(steps[:-1])]))
        ext = np.abs(rng.normal(0, sig, len(seg))) * path
        nxt = np.append(path[1:], path[-1])
        mo, mh, ml = path, np.maximum(path + ext, nxt), np.minimum(path - ext, nxt)
    if peek:
        d = 1 if mo[-1] >= mo[0] else -1
    em, fill = mo[0], mo[0] + d * hs_o[0]
    stop = fill - d * s
    for k in range(len(seg) - 1):
        if k > 0:
            op = mo[k] - d * hs_o[k]
            if (d == 1 and op <= stop) or (d == -1 and op >= stop):
                return (mo[k] - em) * d / s, (op - fill) * d / s
        if (d == 1 and ml[k] - hs_l[k] <= stop) or (d == -1 and mh[k] + hs_h[k] >= stop):
            return (stop + d * hs_o[k] - em) * d / s, -1.0
    return (mo[-1] - em) * d / s, (mo[-1] - d * hs_o[-1] - fill) * d / s


def collect(data, mode="base", seed=11):
    rows, rng = [], np.random.default_rng(seed)
    for lead, lag, sign in PAIRS:
        L, F = data[lead], data[lag]
        sig = float(np.std(np.diff(np.log(F["mc"]))))
        for i, d in signals(L, F, sign):
            kw = {"wide": {"spread_mult": 1.2}, "delay": {"delay": 1}, "rw": {"rw": (sig, rng)}, "peek": {"peek": True}}.get(mode, {})
            r = simulate(F, i, d, **kw)
            if r:
                rows.append((F["t"][i].date(), lag, r[0], r[1]))
    return rows


def main(dd):
    import research_h1_fetch_2026_10_24 as f
    from oanda_client import OandaClient
    f.END = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:00:00Z")
    cl = OandaClient()
    names = sorted({p[0] for p in PAIRS} | {p[1] for p in PAIRS})
    data = {n: th.arrays(f.fetch(cl, n, dd)) for n in names}
    for n, a in data.items():
        print(f"{n}: {len(a['t'])} bars {a['t'][0]:%Y-%m-%d} .. {a['t'][-1]:%Y-%m-%d %H:%M}")
    p0 = PAIRS[0]
    assert signals(data[p0[0]], data[p0[1]], p0[2]) != signals(data[p0[0]], data[p0[1]], p0[2], True), "self-test 3 failed"
    print("self-test 3 ok")
    base = collect(data)
    res = {}
    for nm, per in (("hold", th.HOLD), ("disc", th.DISC), ("ha", th.HA), ("hb", th.HB), ("fresh", th.FRESH)):
        res[nm + "_net"], res[nm + "_gross"] = th.stat(base, per, 3), th.stat(base, per, 2)
    n, m, se, p = res["hold_net"]
    res["wide"], res["delay"] = th.stat(collect(data, "wide"), th.HOLD, 3), th.stat(collect(data, "delay"), th.HOLD, 3)
    rw = th.stat(collect(data, "rw"), (th.DISC[0], th.FRESH[1]), 2)
    pk = th.stat(collect(data, "peek"), th.HOLD, 2)
    wk = n / th.weeks(th.HOLD, base)
    assert abs(rw[1]) < 3 * rw[2], f"self-test 1 failed: {rw}"
    assert pk[1] > 0.3, "self-test 2 failed"
    trial = (n >= 300 and m > 0 and res["ha_net"][1] > 0 and res["hb_net"][1] > 0 and res["fresh_net"][1] > 0
             and res["wide"][1] > 0 and res["delay"][1] > 0 and wk >= 5)
    verdict = "STRICT PASS" if (trial and p < ALPHA) else ("PRACTICE-TRIAL BAR" if trial else "RULED OUT")
    f3 = lambda s: f"{s[1]:+.3f} (n {s[0]}, p {s[3]:.3f})"
    print(f"\n=== commodity -> FX lag, 2-hour hold -> {verdict}")
    for nm in ("hold", "disc", "ha", "hb", "fresh"):
        print(f"  {nm:5s} net {f3(res[nm + '_net'])}  gross {f3(res[nm + '_gross'])}")
    print(f"  +20% spread {f3(res['wide'])}  delayed {f3(res['delay'])}  trades/wk {wk:.1f}")
    print(f"  self-tests: rw gross {rw[1]:+.4f} (se {rw[2]:.4f})  peek gross {pk[1]:+.3f}")
    for lead, lag, _ in PAIRS:
        sub = [r for r in base if r[1] == lag]
        print(f"  {lead}->{lag}: holdout net {th.stat(sub, th.HOLD, 3)[1]:+.3f} gross {th.stat(sub, th.HOLD, 2)[1]:+.3f} (n {th.stat(sub, th.HOLD, 3)[0]})")


if __name__ == "__main__":
    main(sys.argv[1])
