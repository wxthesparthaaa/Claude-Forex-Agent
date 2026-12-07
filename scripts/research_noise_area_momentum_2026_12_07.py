"""
Research, 2026-12-07. PRE-REGISTERED: written before any result of this rule was seen on our data.

SOURCE (found while ranking trader / creator strategies for the user): Zarattini, Aziz, Barbon, "Beat the Market: An Effective Intraday Momentum Strategy for S&P500 ETF (SPY)", working paper (first version May 2024, data to
Dec 2024). Reported: SPY 2007-2024, Sharpe 1.33 with volatility sizing (0.61 at 100% size), net of costs; the same rules on index futures Nasdaq Sharpe 1.23, S&P 500 1.32. Nothing here had tested it (the earlier 'intraday momentum'
test was the first-half-hour -> last-half-hour rule, a different one).
THE RULE as implemented (cash session 09:30-16:00 New York, OANDA M5 mid prices, tick volume):
  sigma(t, k)  = average of |close of slot k / that day's 09:30 open - 1| over the previous 14 sessions
  UB = max(today's open, previous 16:00 close) x (1 + sigma);  LB = min(open, previous close) x (1 - sigma);  VWAP = session VWAP of (h+l+c)/3.
  Decisions ONLY at 10:00, 10:30, ... 15:30; filled at the next bar's open at the real bid / ask; everything closed at the 16:00 close.
  FINAL (the paper's headline exit, PRIMARY): long exits when price < max(UB, VWAP), short when price > min(LB, VWAP). Flat -> long if price > max(UB, VWAP), short if price < min(LB, VWAP). (Requiring VWAP at entry is the one
  choice made here: otherwise the trade would already be through its own stop. After an exit the opposite side may be entered at the same mark.)
  BASE (secondary, descriptive): long if price > UB, short if price < LB, held until the opposite band is crossed (then reversed).
INSTRUMENTS: SPX500, NAS100, US30 and their equal-weight PORTFOLIO. Returns are daily, in basis points of notional (100% size); a volatility-sized version (2% daily target / 14-day volatility, cap 4x) is printed too.
DATA / PERIODS: 2016-01..2026-12-04. P1 2016-2020 and P2 2021-2024 lie inside the paper's sample (replication on another broker's prices); OOS 2025-01..2026-12 is AFTER the paper's data.
NULL: the same rule at zero spread on 20 sign-flip surrogates (each M5 bar mirrored up / down at random: same volatility and time-of-day pattern, no direction).
FAMILY: K = 4 (three indices and the portfolio, FINAL rule), alpha = 0.0125 one-sided.
DECISION (fixed now):
  GROSS EDGE = full-sample (real gross - null) > 0 with p < alpha, and real gross - null > 0 in each of P1, P2 and OOS.
  CANDIDATE FOR A FORWARD TEST = GROSS EDGE and net > 0 with p < alpha full sample, net > 0 in P2 and OOS, net > 0 with +20% spread and with fills one bar later. Never a live change without the user.
ALSO PRINTED (descriptive): yearly net, long / short, trades per day, correlation of daily net with the live RSI Breakout rule (70/30 whole session) on the same index.
SELF-TESTS: (1) sigma, bands, VWAP and trades up to a cut date are identical on data cut there (no look-ahead); (2) the surrogate gross is near zero; (3) a peeking version (trades the sign of the rest of the day) is strongly positive.
Run: venv/Scripts/python.exe scripts/research_noise_area_momentum_2026_12_07.py <dir with SPX500_USD_M5.npz, NAS100_USD_M5.npz, US30_USD_M5.npz>
"""
import math
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import research_rsi_open_improve_2026_11_27 as IM  # noqa: E402
import research_trader_interviews_2026_12_07 as TI  # noqa: E402

NAMES = ["SPX500_USD", "NAS100_USD", "US30_USD"]
PERIODS = (("P1 2016-20", "2016-01-01", "2021-01-01"), ("P2 2021-24", "2021-01-01", "2025-01-01"), ("OOS 2025-26", "2025-01-01", "2027-01-01"))
ALPHA, SEEDS, SLOTS = 0.05 / 4, 20, 78
MARKS = list(range(5, 72, 6))                                   # bar slots that END at 10:00, 10:30, ... 15:30


def sessions(raw):
    """arrays (days x 78) of the cash session, NaN where a bar is missing."""
    ny_min, ny_day, _, _ = TI.clock(raw["t"])
    sel = np.flatnonzero((ny_min >= 570) & (ny_min < 960))
    days, row = np.unique(ny_day[sel], return_inverse=True)
    col = (ny_min[sel] - 570) // 5
    A = {}
    for k in TI.KEYS:
        a = np.full((len(days), SLOTS), np.nan)
        a[row, col] = raw[k][sel]
        A[k] = a
    v = np.zeros((len(days), SLOTS))
    v[row, col] = raw["vol"][sel]
    A["vol"] = v
    keep = ~np.isnan(A["bid_o"][:, 0]) & ((~np.isnan(A["bid_c"])).sum(axis=1) >= 36)
    A = {k: a[keep] for k, a in A.items()}
    A["date"] = [datetime.fromtimestamp(int(d) * 86400, timezone.utc).date().isoformat() for d in days[keep]]
    return A


def derived(A):
    o, h, l, c = ((A["bid_" + k] + A["ask_" + k]) / 2 for k in "ohlc")
    D = len(A["date"])
    last = np.array([np.flatnonzero(~np.isnan(c[d]))[-1] for d in range(D)])
    day_close = c[np.arange(D), last]
    move = np.abs(c / o[:, :1] - 1)
    sigma = np.full((D, SLOTS), np.nan)
    for d in range(14, D):
        w = move[d - 14:d]
        cnt = (~np.isnan(w)).sum(axis=0)
        tot = np.nansum(w, axis=0)
        sigma[d] = np.where(cnt >= 10, tot / np.maximum(cnt, 1), np.nan)
    prev = np.concatenate([[np.nan], day_close[:-1]])
    ub = np.maximum(o[:, 0], prev)[:, None] * (1 + sigma)
    lb = np.minimum(o[:, 0], prev)[:, None] * (1 - sigma)
    typ = np.nan_to_num((h + l + c) / 3)
    vol = np.where(np.isnan(c), 0.0, np.maximum(A["vol"], 1.0))
    vwap = np.cumsum(typ * vol, axis=1) / np.maximum(np.cumsum(vol, axis=1), 1.0)
    rets = np.concatenate([[np.nan], day_close[1:] / day_close[:-1] - 1])
    size = np.full(D, np.nan)
    for d in range(15, D):
        sd = np.std(rets[d - 14:d], ddof=1)
        size[d] = min(4.0, 0.02 / sd) if sd > 0 else 4.0
    return {"o": o, "c": c, "ub": ub, "lb": lb, "vwap": vwap, "last": last, "size": size}


def run(A, X, rule="final", delay=0, peek=False):
    """list of (day index, direction, entry slot, exit slot, return in bp of notional)."""
    bo, bc, ao, ac = A["bid_o"], A["bid_c"], A["ask_o"], A["ask_c"]
    out = []
    for d in range(15, len(A["date"])):
        c, ub, lb, vw, last, o0 = X["c"][d].tolist(), X["ub"][d].tolist(), X["lb"][d].tolist(), X["vwap"][d].tolist(), int(X["last"][d]), float(X["o"][d, 0])
        pos, entry, ei = 0, None, None

        def fill(slot, buy):
            s = slot
            while s <= last and ao[d, s] != ao[d, s]:
                s += 1
            if s > last:
                return None, None
            return float(ao[d, s] if buy else bo[d, s]), s

        def close(slot_fill):
            nonlocal pos
            px, s = (None, None) if slot_fill is None else fill(slot_fill, pos == -1)
            if px is None:
                px, s = float(bc[d, last] if pos == 1 else ac[d, last]), last
            out.append((d, pos, ei, s, (px - entry) * pos / o0 * 1e4))
            pos = 0

        for k in MARKS:
            if k >= last:
                break
            p, u, l_, v = c[k], ub[k], lb[k], vw[k]
            if p != p or u != u or l_ != l_:
                continue
            if peek:
                want = 1 if c[last] > p else -1
                if pos == 0:
                    px, s = fill(k + 1, want == 1)
                    if px is not None:
                        pos, entry, ei = want, px, s
                continue
            hi_line, lo_line = (max(u, v), min(l_, v)) if rule == "final" else (u, l_)
            closed = 0
            if pos == 1 and p < (hi_line if rule == "final" else l_):
                close(k + 1 + delay)
                closed = 1
            elif pos == -1 and p > (lo_line if rule == "final" else u):
                close(k + 1 + delay)
                closed = -1
            if pos == 0:
                want = 1 if p > hi_line else (-1 if p < lo_line else 0)
                if want and want != closed:
                    px, s = fill(k + 1 + delay, want == 1)
                    if px is not None:
                        pos, entry, ei = want, px, s
        if pos:
            close(None)
    return out


def daily(A, trades, size=None):
    D = len(A["date"])
    v = np.zeros(D)
    for d, _, _, _, r in trades:
        v[d] += r * (1.0 if size is None else size[d])
    return v[15:]


def tstat(v):
    se = v.std(ddof=1) / math.sqrt(len(v))
    return v.mean(), se


def sharpe(v):
    return v.mean() / v.std(ddof=1) * math.sqrt(252) if v.std(ddof=1) > 0 else float("nan")


def pval(m, se):
    return 0.5 * math.erfc((m / se) / math.sqrt(2)) if se > 0 else float("nan")


def selftests(raw):
    A = sessions(raw)
    X = derived(A)
    cut_t = int(raw["t"][int(len(raw["t"]) * 0.6)])
    cut = {k: v[raw["t"] < cut_t] for k, v in raw.items()}
    A2 = sessions(cut)
    X2 = derived(A2)
    n = len(A2["date"]) - 1                                       # the last session of the cut file may be partial
    assert A["date"][:n] == A2["date"][:n]
    for k in ("ub", "lb", "vwap"):
        assert np.allclose(X[k][:n], X2[k][:n], equal_nan=True), k
    t1 = [t for t in run(A, X) if t[0] < n]
    t2 = [t for t in run(A2, X2) if t[0] < n]
    assert t1 == t2 and t1, (len(t1), len(t2))
    print(f"self-test 1 passed: bands, VWAP and {len(t1)} trades identical on cut data (no look-ahead)")
    S = sessions(TI.flip(raw, 5))
    m, se = tstat(daily(S, run(S, derived(S))))
    assert abs(m) < 3.5 * se + 0.5, (m, se)
    print(f"self-test 2 passed: surrogate gross {m:+.2f} bp/day (se {se:.2f})")
    G = sessions(TI.widen(raw, 0.0))
    m, se = tstat(daily(G, run(G, derived(G), peek=True)))
    assert m > 15, m
    print(f"self-test 3 passed: peeking rule {m:+.1f} bp/day")


def main(us_dir):
    raws = {n: TI.load_npz(os.path.join(us_dir, f"{n}_M5.npz")) for n in NAMES}
    selftests(raws["SPX500_USD"])
    res = {}
    for ni, name in enumerate(NAMES):
        raw = raws[name]
        R = {}
        for lab, r, rule, delay in (("net", raw, "final", 0), ("gross", TI.widen(raw, 0.0), "final", 0), ("wide", TI.widen(raw, 1.2), "final", 0), ("late", raw, "final", 1),
                                    ("base_net", raw, "base", 0), ("base_gross", TI.widen(raw, 0.0), "base", 0)):
            A = sessions(r)
            X = derived(A)
            tr = run(A, X, rule, delay)
            R[lab] = (A["date"][15:], daily(A, tr), tr, daily(A, tr, X["size"]))
        for k in range(SEEDS):
            A = sessions(TI.flip(raw, 100 * ni + k + 1))
            X = derived(A)
            R[f"null{k}"] = (A["date"][15:], daily(A, run(A, X)), None, None)
        res[name] = R
        print(f"   done {name}", flush=True)

    # equal-weight portfolio on common dates
    port = {}
    keys = list(res[NAMES[0]].keys())
    for lab in keys:
        maps = []
        for n in NAMES:
            dates, v, _, sv = res[n][lab]
            maps.append((dict(zip(dates, v)), dict(zip(dates, sv)) if sv is not None else None))
        common = sorted(set(maps[0][0]) & set(maps[1][0]) & set(maps[2][0]))
        port[lab] = (common, np.array([np.mean([m[0][d] for m in maps]) for d in common]), None,
                     None if maps[0][1] is None else np.array([np.mean([m[1][d] for m in maps]) for d in common]))
    res["PORTFOLIO"] = port

    for name, R in res.items():
        dates = R["net"][0]
        print(f"\n######## {name} ########  (bp of notional per day; Sharpe is annualised)")
        print("   period       days | FINAL gross   null    edge      p    | FINAL net   t    Sharpe | +20% spread  1 bar late | vol-sized net Sharpe | BASE gross  BASE net")
        verdict_parts = {}
        for lab, a, b in (("ALL", "2016-01-01", "2027-01-01"),) + PERIODS:
            sel = np.array([a <= d < b for d in dates])
            g, n_ = R["gross"][1][sel], R["net"][1][sel]
            nulls = [R[f"null{k}"][1][np.array([a <= d < b for d in R[f"null{k}"][0]])].mean() for k in range(SEEDS)]
            nm, nse = float(np.mean(nulls)), float(np.std(nulls, ddof=1) / math.sqrt(SEEDS))
            gm, gse = tstat(g)
            e, ese = gm - nm, math.sqrt(gse ** 2 + nse ** 2)
            netm, netse = tstat(n_)
            sv = R["net"][3][sel]
            verdict_parts[lab] = (e, pval(e, ese), netm, pval(netm, netse), R["wide"][1][sel].mean(), R["late"][1][sel].mean())
            print(f"   {lab:11s} {int(sel.sum()):5d} | {gm:+10.2f}  {nm:+6.2f}  {e:+6.2f}  {pval(e, ese):7.4f} | {netm:+8.2f}  {netm / netse:+5.2f}  {sharpe(n_):+5.2f} | {R['wide'][1][sel].mean():+9.2f}  {R['late'][1][sel].mean():+9.2f}   | {sharpe(sv):+14.2f}       | "
                  f"{R['base_gross'][1][sel].mean():+8.2f}  {R['base_net'][1][sel].mean():+7.2f}")
        gross = verdict_parts["ALL"][0] > 0 and verdict_parts["ALL"][1] < ALPHA and all(verdict_parts[p[0]][0] > 0 for p in PERIODS)
        v = verdict_parts["ALL"]
        cand = gross and v[2] > 0 and v[3] < ALPHA and verdict_parts[PERIODS[1][0]][2] > 0 and verdict_parts[PERIODS[2][0]][2] > 0 and v[4] > 0 and v[5] > 0
        print(f"   VERDICT {name}: GROSS EDGE {'YES' if gross else 'NO'} | CANDIDATE FOR A FORWARD TEST {'YES' if cand else 'NO'}")
        yearly = defaultdict(list)
        for d, x in zip(dates, R["net"][1]):
            yearly[d[:4]].append(x)
        print("   net by year (% of notional): " + "  ".join(f"{y} {sum(v_) / 100:+.1f}" for y, v_ in sorted(yearly.items())))
        if name != "PORTFOLIO":
            tr = R["net"][2]
            nd = len(dates)
            longs, shorts = [t[4] for t in tr if t[1] == 1], [t[4] for t in tr if t[1] == -1]
            allr = [t[4] for t in tr]
            print(f"   trades {len(tr)} ({len(tr) / nd:.2f} a day, {5 * len(tr) / nd:.1f} a week), win {100 * np.mean([x > 0 for x in allr]):.0f}%, mean {np.mean(allr):+.1f} bp a trade; long {np.mean(longs):+.1f} bp (n {len(longs)}), short {np.mean(shorts):+.1f} bp (n {len(shorts)})")

    # overlap with the live RSI breakout
    print("\n######## overlap with the live RSI Breakout (70/30, whole session), daily net ########")
    IM.OPEN_WIN = 390
    for name in NAMES:
        rows = IM.simulate(IM.Inst(name, raws[name], IM.S.US[name]), 70.0, 30.0)
        by = defaultdict(float)
        for r in rows:
            by[r["date"]] += r["R"]
        dates, v = res[name]["net"][0], res[name]["net"][1]
        r = np.array([by.get(d, 0.0) for d in dates])
        both = [(x, y) for x, y in zip(v, r) if x != 0 and y != 0]
        print(f"   {name}: correlation of daily results {np.corrcoef(v, r)[0, 1]:+.2f}; days both traded {len(both)}, same sign on {100 * np.mean([x * y > 0 for x, y in both]):.0f}% of them")


if __name__ == "__main__":
    main(sys.argv[1])
