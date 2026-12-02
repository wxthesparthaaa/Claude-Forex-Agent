"""
Daily research routine, 2026-11-30 (Singapore date). PRE-REGISTERED before any result was seen (this docstring is committed before the first run).

FAMILY (new structure): CROSS-MARKET LAG BETWEEN TWO OANDA FEEDS AT 5 MINUTES. Earlier venue-lag tests compared an OANDA CFD with an OUTSIDE venue (Binance/Coinbase for crypto,
CME futures via Yahoo hourly for Treasuries, FX and the Nikkei). This test compares two closely related OANDA instruments with each other: when the "leader" makes a large
5-minute move and the related "laggard" has not moved yet, does the laggard catch up in the next 5-15 minutes?
MECHANISM: cross-asset information diffuses with a delay (Hou 2007 lead-lag; Bund/Gilt futures react to US Treasury moves; DAX/FTSE to S&P; silver to gold), and OANDA's
quote for the second market might update or reprice more slowly. Trade the laggard in the leader's direction (all five pairs are positively correlated by construction).

PAIRS (leader -> laggard): USB10Y_USD -> DE10YB_EUR, USB10Y_USD -> UK10YB_GBP, SPX500_USD -> DE30_EUR, SPX500_USD -> UK100_GBP, XAU_USD -> XAG_USD.
DATA: OANDA real bid/ask M5 2016-01..2026-11-24 (scripts/research_bidask_fetch_2026_11_27.py). Only bars where leader and laggard have the same timestamp and the previous
bar of both is exactly 5 minutes earlier.
SIGNAL at the CLOSE of bar t (all statistics from bars before t only):
  r = log(mid close t / mid close t-1) for each; sd = standard deviation of that instrument's r over the previous 2000 aligned bars; z = r / sd.
  rho = correlation of leader and laggard r over the previous 2000 aligned bars. Trigger: |z_leader| >= 2.5 and |z_laggard| < 1.0 and rho >= 0.3.
  No signal when bar t starts in 20:45-23:15 UTC (the rollover window where spreads are known to be huge; a known cost fact, not tuned here).
TRADE: laggard, direction sign(r_leader), enter at the OPEN of bar t+1 (ask for longs, bid for shorts), exit at the OPEN of bar t+1+H (bid for longs, ask for shorts);
  if the laggard's bars are not contiguous to that point, no trade. No stop (the hold is 5-15 minutes). One position per laggard at a time (a new signal while a trade is open is ignored).
  R unit = laggard ATR14 (mean true range of the 14 mid bars ending at t). Gross = the same trade at mid prices.
CELLS: H = 1 bar (5 min) and H = 3 bars (15 min). K = 2, alpha = 0.025 one-sided, standard errors clustered by date.
PERIODS: discovery 2016-01..2020-12; holdout 2021-01..2025-09 (halves split at 2023-05-15); fresh 2025-10..2026-11-24.
VERDICT per cell (fixed now): STRICT PASS = holdout >= 300 trades, holdout net > 0 with p < 0.025, both holdout halves net > 0, fresh net > 0, +20% spread holdout net > 0,
  one-bar-delayed entry (enter at the open of t+2, same exit length) holdout net > 0, >= 5 trades a week. PRACTICE-TRIAL BAR = same without the p condition. Else RULED OUT.
  Also reported: GROSS (mid) holdout mean and p; a lag that exists gross but not net is reported as "gross lag, not tradeable".
EXPECTED FREQUENCY: roughly 0.3-0.6% of aligned bars -> about 15-40 trades a week over the five pairs.
SELF-TESTS: (1) the laggard replaced by an independent driftless random walk with its own per-bar volatility and real spreads: gross must be within 3 se of 0.
  (2) peeking rule: direction = sign of the laggard's own mid move over the holding bars (look-ahead on purpose) must be strongly positive.
SELF-TEST FIX (2026-11-30, after the first run, does not touch any result): the first version replaced the laggard by a random walk BEFORE computing the signal, so the
  correlation filter removed every trade (n 0). The random walk now supplies only the outcome prices; the signals come from the real data.
DISCLOSURE: no intra-OANDA 5-minute cross-market lag of these pairs has been looked at in this programme (the 2026-10-24 bond-lead test used 4-hour rate differentials into FX).
Run: python3 scripts/research_intra_oanda_lag_2026_11_30.py <dir with *_M5.npz>
"""
import os
import sys
from datetime import date, datetime, timezone

import numpy as np
from scipy.stats import norm

PAIRS = [("USB10Y_USD", "DE10YB_EUR"), ("USB10Y_USD", "UK10YB_GBP"), ("SPX500_USD", "DE30_EUR"), ("SPX500_USD", "UK100_GBP"), ("XAU_USD", "XAG_USD")]
K, ALPHA = 2, 0.05 / 2
ZL, ZF, RHO, N = 2.5, 1.0, 0.3, 2000
DISC = (date(2016, 1, 1), date(2020, 12, 31))
HOLD = (date(2021, 1, 1), date(2025, 9, 30))
H1, H2 = (date(2021, 1, 1), date(2023, 5, 14)), (date(2023, 5, 15), date(2025, 9, 30))
FRESH = (date(2025, 10, 1), date(2026, 12, 31))


def load(d, name):
    z = np.load(os.path.join(d, f"{name}_M5.npz"))
    return {k: z[k] for k in z.files}


def rolling_stats(x, y, n):
    """Std of x, std of y and corr(x, y) over the n values BEFORE each index (excluded)."""
    cs = lambda a: np.concatenate([[0.0], np.cumsum(a)])
    Sx, Sy, Sxx, Syy, Sxy = cs(x), cs(y), cs(x * x), cs(y * y), cs(x * y)
    m = len(x)
    i = np.arange(m)
    lo = i - n
    ok = lo >= 0
    lo = np.clip(lo, 0, None)
    sx, sy = Sx[i] - Sx[lo], Sy[i] - Sy[lo]
    sxx, syy, sxy = Sxx[i] - Sxx[lo], Syy[i] - Syy[lo], Sxy[i] - Sxy[lo]
    vx = sxx / n - (sx / n) ** 2
    vy = syy / n - (sy / n) ** 2
    cxy = sxy / n - sx * sy / n / n
    sdx, sdy = np.sqrt(np.maximum(vx, 1e-30)), np.sqrt(np.maximum(vy, 1e-30))
    return np.where(ok, sdx, np.nan), np.where(ok, sdy, np.nan), np.where(ok, cxy / (sdx * sdy), np.nan)


def rw_raw(raw, seed):
    rng = np.random.default_rng(seed)
    mc = (raw["bid_c"] + raw["ask_c"]) / 2
    lr = np.diff(np.log(mc))
    sig = float(np.std(lr[np.isfinite(lr)]))
    steps = rng.normal(-0.5 * sig * sig / 4, sig / 2, size=(len(mc), 4))
    path = np.exp(np.log(mc[0]) + np.cumsum(steps.reshape(-1))).reshape(len(mc), 4)
    o = np.concatenate([[mc[0]], path[:-1, -1]])
    c = path[:, -1]
    h, l_ = np.maximum(path.max(axis=1), o), np.minimum(path.min(axis=1), o)
    new = {"t": raw["t"]}
    for x, arr in zip("ohlc", (o, h, l_, c)):
        hs = (raw["ask_" + x] - raw["bid_" + x]) / 2
        new["bid_" + x], new["ask_" + x] = arr - hs, arr + hs
    return new


def trades(L, F, H, cost_f=1.0, delay=0, mid=False, peek=False, Fo=None):
    tl, tf = L["t"].astype(np.int64), F["t"].astype(np.int64)
    common, il, jf = np.intersect1d(tl, tf, return_indices=True)
    mcl = (L["bid_c"][il] + L["ask_c"][il]) / 2
    mcf_all = (F["bid_c"] + F["ask_c"]) / 2
    mcf = mcf_all[jf]
    cont = np.concatenate([[False], np.diff(common) == 300])
    rl = np.where(cont, np.log(mcl / np.roll(mcl, 1)), 0.0)
    rf = np.where(cont, np.log(mcf / np.roll(mcf, 1)), 0.0)
    sdl, sdf, rho = rolling_stats(rl, rf, N)
    # laggard ATR14 on its own bars (Fo = outcome prices: the real laggard, or the random walk in the self-test; signals always from the real data)
    F = Fo if Fo is not None else F
    mcf_all = (F["bid_c"] + F["ask_c"]) / 2
    mo = (F["bid_o"] + F["ask_o"]) / 2
    mh = (F["bid_h"] + F["ask_h"]) / 2
    ml = (F["bid_l"] + F["ask_l"]) / 2
    pc = np.roll(mcf_all, 1)
    tr = np.maximum(mh - ml, np.maximum(abs(mh - pc), abs(ml - pc)))
    atr = np.convolve(tr, np.ones(14) / 14, mode="full")[: len(tr)]
    hs = (F["ask_o"] - F["bid_o"]) / 2 * cost_f
    bid_o, ask_o = mo - hs, mo + hs
    if mid:
        bid_o = ask_o = mo
    tfx = tf
    out = []
    busy_until = -1
    with np.errstate(invalid="ignore", divide="ignore"):
        zl, zf = rl / sdl, rf / sdf
    sigs = np.where(cont & (abs(zl) >= ZL) & (abs(zf) < ZF) & (rho >= RHO))[0]
    for k in sigs:
        ts = int(common[k])
        hm = datetime.fromtimestamp(ts, timezone.utc)
        mm = hm.hour * 60 + hm.minute
        if mm >= 20 * 60 + 45 and mm <= 23 * 60 + 15:
            continue
        j = int(jf[k])
        e, x = j + 1 + delay, j + 1 + delay + H
        if x >= len(tfx) or tfx[x] - tfx[j] != 300 * (1 + delay + H):
            continue
        if j < busy_until:
            continue
        d = 1 if rl[k] > 0 else -1
        if peek:
            d = 1 if mo[x] > mo[e] else -1
        a = atr[j]
        if not np.isfinite(a) or a <= 0 or j < 15:
            continue
        ent = ask_o[e] if d > 0 else bid_o[e]
        ex = bid_o[x] if d > 0 else ask_o[x]
        out.append({"date": hm.date(), "R": float((ex - ent) * d / a), "dir": d, "spr": float(2 * hs[e] / a)})
        busy_until = x
    return out


def stats(rows):
    if not rows:
        return 0.0, float("nan"), 0, float("nan")
    R = np.array([r["R"] for r in rows])
    m = float(R.mean())
    by = {}
    for r in rows:
        by[r["date"]] = by.get(r["date"], 0.0) + r["R"] - m
    se = float(np.sqrt(sum(v * v for v in by.values()))) / len(R)
    return m, se, len(R), float(1 - norm.cdf(m / se)) if se > 0 else float("nan")


def win(rows, per):
    return [r for r in rows if per[0] <= r["date"] <= per[1]]


def weeks(rows):
    ds = sorted(r["date"] for r in rows)
    return max(1.0, (ds[-1] - ds[0]).days / 7) if ds else 1.0


def collect(data, H, outcome=None, **kw):
    rows = []
    for a, b in PAIRS:
        for r in trades(data[a], data[b], H, Fo=(outcome or {}).get(b), **kw):
            r["pair"] = f"{a}->{b}"
            rows.append(r)
    return rows


def main(d):
    names = sorted({x for p in PAIRS for x in p})
    data = {n: load(d, n) for n in names}
    print("SELF-TESTS")
    rwd = dict(data)
    for i, (_, b) in enumerate(PAIRS):
        rwd[b] = rw_raw(data[b], 77 + i)
    for H in (1, 3):
        m, se, n, _ = stats(collect(data, H, outcome=rwd, mid=True))
        print(f"  random-walk laggard H={H}: gross {m:+.4f} (se {se:.4f}, n {n}) {'OK' if abs(m) < 3 * se else 'FAIL'}")
        print(f"  peeking rule H={H}: net {stats(collect(data, H, peek=True))[0]:+.3f} (must be strongly positive)")
    for H in (1, 3):
        net, gross = collect(data, H), collect(data, H, mid=True)
        stress, delayed = collect(data, H, cost_f=1.2), collect(data, H, delay=1)
        wk = weeks(net)
        print(f"\n=== LAG H={H} ({5 * H} min): {len(net)} trades, {len(net) / wk:.1f}/wk, mean spread/ATR {np.mean([r['spr'] for r in net]):.3f}")
        for lab, per in (("disc", DISC), ("hold", HOLD), ("hold-h1", H1), ("hold-h2", H2), ("fresh", FRESH)):
            m, se, n, p = stats(win(net, per))
            gm, gse, _, gp = stats(win(gross, per))
            print(f"  {lab:8s} n={n:6d} net {m:+.4f} (p {p:.4f}) gross {gm:+.4f} (se {gse:.4f}, p {gp:.4f})")
        hm, _, hn, hp = stats(win(net, HOLD))
        s20, dl = stats(win(stress, HOLD))[0], stats(win(delayed, HOLD))[0]
        dg = stats(win(collect(data, H, delay=1, mid=True), HOLD))[0]
        h1, h2, fr = stats(win(net, H1))[0], stats(win(net, H2))[0], stats(win(net, FRESH))[0]
        print(f"  holdout +20% {s20:+.4f} | delayed net {dl:+.4f} gross {dg:+.4f}")
        for p in sorted({r["pair"] for r in net}):
            print(f"    {p:24s} n={len([r for r in net if r['pair'] == p]):6d} net {stats([r for r in net if r['pair'] == p])[0]:+.4f} gross {stats([r for r in gross if r['pair'] == p])[0]:+.4f} "
                  f"hold gross {stats(win([r for r in gross if r['pair'] == p], HOLD))[0]:+.4f} fresh gross {stats(win([r for r in gross if r['pair'] == p], FRESH))[0]:+.4f}")
        yrs = sorted({r["date"].year for r in gross})
        print("    gross by year: " + " ".join(f"{y}:{stats([r for r in gross if r['date'].year == y])[0]:+.3f}" for y in yrs))
        base = hn >= 300 and hm > 0 and h1 > 0 and h2 > 0 and fr > 0 and s20 > 0 and dl > 0 and len(net) / wk >= 5
        print(f"  -> VERDICT: {'STRICT PASS' if base and hp < ALPHA else ('PRACTICE-TRIAL BAR MET' if base else 'RULED OUT')}")


if __name__ == "__main__":
    main(sys.argv[1])
