"""
Daily research 2026-12-07 (Singapore date; scheduled routine): DRIFT INTO, AND REVERSAL AFTER, THE LONDON PRECIOUS-METAL BENCHMARK AUCTIONS.

PRE-REGISTERED (written and committed before any metal data was read or any result seen). K = 3, alpha = 0.05 / 3 = 0.0167 (one-sided).

NEW STRUCTURE (grep of RESEARCH_INDEX.md / DEVELOPMENT_LOG.md for 'gold fix', 'LBMA', 'fixing auction': nothing; the London 4pm FX fix and the
energy futures settlement window were tested, the metal auctions never were; XPT_USD / XPD_USD have appeared only in two daily-bar scans).
The LBMA Gold Price (10:30 and 15:00 London), LBMA Silver Price (12:00 London) and LBMA Platinum / Palladium Prices (09:45 and 14:00 London) are
electronic auctions that ETF creations, jewellery and mining hedges, central-bank and bullion-bank client orders are benchmarked to.
MECHANISM (one sentence): dealers pre-position / pre-hedge benchmark orders in the hour before each auction, pushing the price in the order's
direction, and that uninformed push partly REVERSES after the auction clears (primary hypothesis FADE; FOLLOW is registered as the mirror).
Literature: Caminschi & Heaney (2014) and Abrantes-Metz & Metz (2018) found pre-fix drift and post-fix reversal in the old telephone fix;
whether anything survives the 2015 ICE / 2017 auction reforms is the open question.

DATA: OANDA real bid/ask M15 candles 2016-01-01 .. 2026-12-05 for XAU_USD, XAG_USD, XPT_USD, XPD_USD (UTC-aligned, complete bars only).
SCHEDULE (London local time): XAU 10:30 and 15:00; XAG 12:00; XPT 09:45 and 14:00; XPD 09:45 and 14:00 (7 auctions per London weekday).
SIGNAL for auction a on day d: the four M15 bars starting fix-60, fix-45, fix-30, fix-15 and the bar starting at the fix must all exist and be
consecutive (no missing bar). m = log(mid close of the fix-15 bar / mid open of the fix-60 bar). z = m / population sd of m over the previous
60 occurrences of the same auction (current one excluded; >= 40 needed). Trade when |z| >= 0.5. Decided at the close of the fix-15 bar.
VARIANTS (K = 3):
  V1 FADE  (PRIMARY): direction = -sign(z); enter at the OPEN of the bar starting at the fix; exit at the OPEN of the bar starting at fix+60.
  V2 FOLLOW:          direction = +sign(z); same timing as V1.
  V3 FADE, after the auction bar: direction = -sign(z); enter at the open of the bar starting fix+15, exit at the open of the bar starting fix+75.
EXECUTION (engine v2): long fills at the ask, short at the bid; stop 1.5 x ATR14 of the M15 mid true range (bars before the entry bar) from the fill,
checked on bid lows (long) / ask highs (short) from the entry bar to the bar before the exit, filled gap-aware with engine_exits.stop_px.
Time exit at the exit bar's open (bid for longs, ask for shorts); every exit bar must lie at most 6 bars after the entry (else skipped).
No financing (intraday, no 17:00 New York rollover is crossed by any window). R = (exit - fill) x dir / (1.5 ATR).
MODES (research_parallel_channel_2026_11_27.MODES): net, gross (mid, zero spread), +20% spread, one-bar delayed entry (exit unchanged).
VERDICT: research_parallel_channel_2026_11_27.report() with its periods (discovery 2016-2020, HOLDOUT 2021-01..2025-09, FRESH 2025-10..), its gates
(pooled gross > 0 with p < alpha, gross > 0 in discovery and holdout, longs and shorts, majority of instruments, random-walk excess z >= 2;
profitable = holdout net > 0 with p < alpha, > 0 at +20% and delay, fresh > 0). Standard errors are date-clustered (E.stats).
Practice-trial bar (routine Step 3b) also printed: holdout net > 0 with >= 300 trades, fresh > 0, +20% > 0, delay > 0, >= ~5 trades/week.
RANDOM-WALK BENCHMARK (engine v2): 20 seeds from bench_seeds((71, 72, 73)); per bar 4 log sub-steps of sd sig/2 and mean null_log_mean(sig, 4) with
sig = the instrument's M15 mid log-return sd, real timestamps and real per-bar spreads, open included in the high / low (with_open_extrema).
SELF-TESTS (abort on failure): random-walk gross WITH THE STOP DISABLED within 3.5 se of 0 (SELF-TEST FIX, made after the first run aborted
and before any real-data result was computed: with the stop, the 4-sub-step synthetic path overshoots the stop level while the fill is booked at the
level, so the benchmark is +0.05 R by construction; that positive benchmark is kept unchanged for the gate, which makes the gate stricter); a peeking rule (direction = sign of the hold's own mid move) > +0.3 R.
EXPECTED TRADES PER WEEK (stated before the run): 7 auctions x 5 days x ~0.6 (share |z| >= 0.5) -> about 20 a week.
Usage: python3 scripts/research_metal_fix_2026_12_07.py /tmp/research/m15
"""
import math
import os
import statistics
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import engine_exits as ENG  # noqa: E402
import research_parallel_channel_2026_11_27 as PC  # noqa: E402

E = PC.E
K, ALPHA = 3, 0.05 / 3
LON = ZoneInfo("Europe/London")
FIXES = {"XAU_USD": [(10, 30), (15, 0)], "XAG_USD": [(12, 0)], "XPT_USD": [(9, 45), (14, 0)], "XPD_USD": [(9, 45), (14, 0)]}
TH, SD_N, SD_MIN, ATR_N, STOP_ATR = 0.5, 60, 40, 14, 1.5
VARIANTS = (("V1", -1, 0, 4, "FADE fix -> fix+60 (PRIMARY)"), ("V2", +1, 0, 4, "FOLLOW fix -> fix+60"), ("V3", -1, 1, 5, "FADE fix+15 -> fix+75"))


def load(d, inst):
    z = np.load(os.path.join(d, f"{inst}_M15.npz"))
    return {k: z[k] for k in z.files}


def schedule(inst, D):
    """Rows (auction key, date, a = fix-60 bar index, e = fix bar index) where the five bars fix-60 .. fix are consecutive."""
    t = D["t"]
    idx = {}
    for i, s in enumerate(t):
        lt = datetime.fromtimestamp(int(s), timezone.utc).astimezone(LON)
        idx[(lt.strftime("%Y-%m-%d"), lt.hour, lt.minute)] = i
    rows = []
    for (day, h, mi), e in idx.items():
        if (h, mi) not in FIXES[inst]:
            continue
        a = e - 4
        if a < 0 or int(t[e]) - int(t[a]) != 4 * 900:
            continue
        rows.append(((h, mi), day, a, e))
    rows.sort(key=lambda r: r[3])
    return rows


def atr_series(D):
    mh, ml, mc = (D["bid_h"] + D["ask_h"]) / 2, (D["bid_l"] + D["ask_l"]) / 2, (D["bid_c"] + D["ask_c"]) / 2
    pc = np.concatenate([[mc[0]], mc[:-1]])
    tr = np.maximum(mh - ml, np.maximum(abs(mh - pc), abs(ml - pc)))
    c = np.concatenate([[0.0], np.cumsum(tr)])
    out = np.full(len(tr), np.nan)
    # out[i] = mean TR of bars i-ATR_N .. i-1 (strictly before bar i)
    out[ATR_N:] = (c[ATR_N:len(tr)] - c[0:len(tr) - ATR_N]) / ATR_N
    return out


def signals(D, rows):
    mo, mc = (D["bid_o"] + D["ask_o"]) / 2, (D["bid_c"] + D["ask_c"]) / 2
    hist, z = {}, {}
    for k, (key, day, a, e) in enumerate(rows):
        m = math.log(mc[e - 1] / mo[a])
        prev = hist.setdefault(key, [])
        if len(prev) >= SD_MIN:
            sd = statistics.pstdev(prev[-SD_N:])
            if sd > 0:
                z[k] = m / sd
        prev.append(m)
    return z


def priced(D, mult):
    """bid / ask arrays with the half-spread scaled by mult around the mid (mult 0 = mid, 1 = real, 1.2 = +20%)."""
    r = {}
    for k in "ohlc":
        mid, half = (D["bid_" + k] + D["ask_" + k]) / 2, (D["ask_" + k] - D["bid_" + k]) / 2
        r["bid_" + k], r["ask_" + k] = mid - mult * half, mid + mult * half
    return r


def trades(inst, D, rows, z, atr, sign, off, hold, mult=1.0, delay=0, peek=False, nostop=False):
    r = priced(D, mult)
    t = D["t"]
    mo = (D["bid_o"] + D["ask_o"]) / 2
    out = []
    for k, v in z.items():
        if abs(v) < TH:
            continue
        key, day, a, e = rows[k]
        ei, xi = e + off + delay, e + hold
        if xi >= len(t) or ei >= xi or int(t[xi]) - int(t[e]) > 6 * 900 or not atr[ei] > 0:
            continue
        d = sign * (1 if v > 0 else -1)
        if peek:
            d = 1 if mo[xi] > mo[ei] else -1
        fill = r["ask_o"][ei] if d == 1 else r["bid_o"][ei]
        risk = STOP_ATR * atr[ei]
        level = fill - d * risk
        px, how = None, "time"
        for q in (range(ei, xi) if not nostop else ()):
            if (d == 1 and r["bid_l"][q] <= level) or (d == -1 and r["ask_h"][q] >= level):
                px, how = ENG.stop_px(d, level, r, q), "stop"
                break
        if px is None:
            px = r["bid_o"][xi] if d == 1 else r["ask_o"][xi]
        out.append({"R": float((px - fill) * d / risk), "date": day, "dir": d, "pair": inst, "how": how, "key": f"{inst} {key[0]:02d}:{key[1]:02d}"})
    return out


def random_walk(D, seed):
    rng = np.random.default_rng(seed)
    mc = (D["bid_c"] + D["ask_c"]) / 2
    lr = np.diff(np.log(mc))
    sig = float(np.std(lr[np.isfinite(lr)]))
    n, Ks = len(mc), 4
    steps = rng.normal(ENG.null_log_mean(sig, Ks), sig / math.sqrt(Ks), (n, Ks))
    path = np.cumsum(steps.ravel()).reshape(n, Ks)
    start = np.concatenate([[0.0], path[:-1, -1]])
    op = mc[0] * np.exp(start)
    cl = mc[0] * np.exp(path[:, -1])
    hi, lo = mc[0] * np.exp(path.max(axis=1)), mc[0] * np.exp(path.min(axis=1))
    hi, lo = ENG.with_open_extrema(op, hi, lo)
    W = {"t": D["t"]}
    for k, arr in (("o", op), ("h", hi), ("l", lo), ("c", cl)):
        half = (D["ask_" + k] - D["bid_" + k]) / 2
        W["bid_" + k], W["ask_" + k] = arr - half, arr + half
    return W


def run_variant(data, sched, zs, atrs, sign, off, hold, **kw):
    return [x for i, D in data.items() for x in trades(i, D, sched[i], zs[i], atrs[i], sign, off, hold, **kw)]


def main(d):
    data = {i: load(d, i) for i in FIXES}
    sched, zs, atrs = {}, {}, {}
    for inst, D in data.items():
        sched[inst], atrs[inst] = schedule(inst, D), atr_series(D)
        zs[inst] = signals(D, sched[inst])
        mo = (D["bid_o"] + D["ask_o"]) / 2
        sp = float(np.median((D["ask_o"] - D["bid_o"]) / mo))
        print(f"{inst}: {len(D['t'])} bars {datetime.fromtimestamp(int(D['t'][0]), timezone.utc):%Y-%m-%d}.."
              f"{datetime.fromtimestamp(int(D['t'][-1]), timezone.utc):%Y-%m-%d}; {len(sched[inst])} auctions, {len(zs[inst])} with z, "
              f"share |z|>={TH} {np.mean([abs(v) >= TH for v in zs[inst].values()]):.2f}; median spread {sp * 1e4:.1f} bp", flush=True)
    # benchmarks and self-tests first
    seeds = ENG.bench_seeds((71, 72, 73))
    bench = {}
    for v, sign, off, hold, _ in VARIANTS:
        means = []
        for s in seeds:
            W = {i: random_walk(D, s * 10 + j) for j, (i, D) in enumerate(data.items())}
            wz = {i: signals(W[i], sched[i]) for i in W}
            wa = {i: atr_series(W[i]) for i in W}
            means.append(E.stats(run_variant(W, sched, wz, wa, sign, off, hold, mult=0.0))[0])
        bm, bse = statistics.fmean(means), statistics.stdev(means) / math.sqrt(len(means))
        W0 = {i: random_walk(D, seeds[0] * 10 + j) for j, (i, D) in enumerate(data.items())}
        one = E.stats(run_variant(W0, sched, {i: signals(W0[i], sched[i]) for i in W0}, {i: atr_series(W0[i]) for i in W0}, sign, off, hold,
                                  mult=0.0, nostop=True))
        print(f"  benchmark {v}: random-walk gross {bm:+.4f} (se of {len(seeds)}-seed mean {bse:.4f}); look-ahead self-test, one seed WITHOUT the stop "
              f"{one[0]:+.4f} (se {one[1]:.4f}, n {one[2]})", flush=True)
        assert abs(one[0]) < 3.5 * one[1], f"look-ahead suspected in {v}"
        bench[v] = (bm, bse)
    pk = E.stats(run_variant(data, sched, zs, atrs, -1, 0, 4, mult=0.0, peek=True))[0]
    print(f"  self-test peek: {pk:+.3f}")
    assert pk > 0.3, "peeking rule not caught"
    print(ENG.ctl())
    for v, sign, off, hold, label in VARIANTS:
        res = {m: run_variant(data, sched, zs, atrs, sign, off, hold, mult=mult, delay=dl) for m, mult, dl in PC.MODES}
        print(f"\n{v} {label}")
        PC.report(f"{v} metal fix {label}", res, alpha=ALPHA, bench=bench[v])
        net = res["net"]
        hold_rows = E.win(net, *PC.hold)
        hs = sorted(hold_rows, key=lambda r: r["date"])
        mid = hs[len(hs) // 2]["date"]
        fresh = E.win(net, *PC.fresh)
        wk = PC.weeks_of(net)
        st, dl = E.stats(E.win(res["stress"], *PC.hold))[0], E.stats(E.win(res["delay"], *PC.hold))[0]
        hm, hse, hn = E.stats(hold_rows)
        print(f"   holdout halves net {E.stats([r for r in hs if r['date'] < mid])[0]:+.3f} / {E.stats([r for r in hs if r['date'] >= mid])[0]:+.3f}; "
              f"trades/wk {len(net) / wk:.1f}; stops {np.mean([r['how'] == 'stop' for r in net]):.0%}")
        per = {}
        for r in hold_rows:
            per.setdefault(r["key"], []).append(r["R"])
        print("   holdout net per auction:", ", ".join(f"{k} {statistics.fmean(x):+.3f} ({len(x)})" for k, x in sorted(per.items())))
        g = {k: E.stats(E.win(res["gross"], *getattr(PC, k)))[0] for k in ("disc", "hold", "fresh")}
        print(f"   gross disc / hold / fresh {g['disc']:+.3f} / {g['hold']:+.3f} / {g['fresh']:+.3f}")
        trial = hn >= 300 and hm > 0 and E.stats(fresh)[0] > 0 and st > 0 and dl > 0 and len(net) / wk >= 5
        print(f"   PRACTICE-TRIAL BAR: {'MET' if trial else 'not met'} (holdout {hm:+.3f} n {hn}, fresh {E.stats(fresh)[0]:+.3f} n {len(fresh)}, +20% {st:+.3f}, delay {dl:+.3f})")


if __name__ == "__main__":
    main(sys.argv[1])
