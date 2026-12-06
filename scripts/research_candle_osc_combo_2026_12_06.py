"""
Research, 2026-12-06. PRE-REGISTERED before any data for this test was downloaded or any result seen (the three index M5 files were being fetched when this was written).

QUESTION (user, 2026-12-06): can the 7 candlestick patterns and 4 oscillator confirmations of the MetaQuotes sample Expert Advisors be recombined, together with what already works
(RSI momentum at the US cash open), into a rule with a real gross edge?  MECHANISM (one sentence): the only edge found in this programme is trend continuation of the first half
hour of the US session; a continuation candle pattern (engulfing, soldiers ...) with the oscillator in the same direction should pick out the continuation more cleanly than the
RSI cross alone - and the original EAs' reverse logic (pattern AGAINST an oscillator extreme) is run as the contrast.

DATA: OANDA real bid/ask M5 of SPX500_USD, NAS100_USD, US30_USD, 2016-01 .. 2026-12-05. Discovery 2016-2020, HOLDOUT 2021-01..2025-09 (halves split 2023-06-01), FRESH 2025-10 on.
WINDOW: the signal bar (the bar whose close completes the pattern) starts in the first 30 minutes after the 09:30 New York open (6 bars); entry at the NEXT bar's open at the real ask / bid;
hard stop 1.5 x ATR14 (at the signal bar) from the fill; one position per index; everything closes at the 16:00 cash close at the latest. R = result / stop distance. Same engine conventions as
research_rsi_open_improve_2026_11_27.py (engine v2: same-candle pessimistic checks, gap-aware stop fills, RSI exits at the next open).

PATTERNS (7, bullish form on the mid candles A = bar i-2, B = bar i-1, C = bar i; the bearish form is the same detector on the price-negated series; AB = mean |close-open| of bars i-12..i-1;
bars i-2..i must be contiguous in time). Where the MQL5 library asks for a gap I do not (index CFDs open 24 h, gaps are rare) - a deliberate simplification:
  ENG   engulfing: B bearish, C bullish, C.close > B.open, C.open < B.close, body(C) > AB
  HAM   hammer (bearish form: shooting star): range(C) >= AB, lower shadow >= 2 x body, upper shadow <= 0.25 x range
  PIE   piercing line (bearish: dark cloud) WITH the MetaQuotes bug fixed (the sample returns true unconditionally): B bearish with body > AB, C bullish, C.open < B.close, B.mid < C.close < B.open
  MST   morning star (bearish: evening star): A bearish with body > AB, body(B) < 0.5 AB and B's mid-point below A.close, C bullish and C.close > A's body mid-point
  MEE   meeting lines: B bearish with body > AB, C bullish with body > AB, |C.close - B.close| < 0.1 AB
  HAR   harami: B bearish with body > AB, C bullish, C.open > B.close, C.close < B.open, body(C) < 0.5 body(B)
  SOL   three white soldiers (bearish: three black crows): A, B, C bullish, each body >= 0.5 AB, closes rising, each open inside the previous body
OSCILLATORS (4, on the mid candles, the library defaults): RSI(14) Wilder, thresholds 60 / 40; Stochastic(8,3,3) main line, 70 / 30; MFI(14) with tick volume, 60 / 40; CCI(14) on the typical price, +50 / -50.
MODES: MOM (momentum): long = bullish pattern AND oscillator above its upper threshold (short mirrored); exit = hard stop, or RSI(14) crossing back through 50 against the trade (as the live RSI add-ons), or the close.
       REV (reversal, the original EAs): long = bullish pattern AND oscillator below its lower threshold (short mirrored); exit = hard stop, or RSI crossing 50 in the trade's favour (the EAs' "close on oscillator cross"), or the close.
FAMILY A (K = 56 cells): 7 patterns x 4 oscillators x 2 modes.
FAMILY B (K = 7 cells): the existing RSI breakout trigger (RSI(14) crosses 70 / 30 in the same first-30-minute window, MOM exit, i.e. the live rule's BASE-70) taken ONLY when pattern X is present on the
  signal bar in the signal's direction (7 patterns).  Descriptive controls (no verdict, no K): the RSI trigger without any pattern, each oscillator zone alone (8), each pattern alone (7 x 2 modes).
K = 63, alpha = 0.05 / 63 = 0.00079 one-sided (trade-weighted, date-clustered standard errors as everywhere else).
DECISION RULE (fixed now), per cell:
  GROSS EDGE: zero-spread holdout mean R > 0 with p < alpha, discovery gross > 0, long and short gross both > 0, >= 150 holdout trades.
  SHIP (strict bar): GROSS EDGE and holdout NET > 0 with p < alpha and >= 300 holdout trades, both holdout halves net > 0, fresh net > 0, +20% spread > 0, entry delayed one bar > 0, >= 5 trades / week.
  PRACTICE-TRIAL BAR (reported only): holdout net > 0 with >= 300 trades, fresh > 0, +20% > 0, delayed > 0, >= 5 / week, p < 0.05 (uncorrected). Otherwise RULED OUT.
  FAMILY-LEVEL: also printed - how many of the 56 cells have holdout net > 0 and p < 0.05 (about 2.8 would be expected by chance with 56 independent cells; cells overlap, so more clustering is normal).
SELF-TESTS (must pass before results are read): (1) each pattern detector fires on a hand-built example and its mirror, and not on its opposite; (2) the RSI-trigger entries run through this script's simulator
  reproduce research_rsi_open_improve.simulate exactly; (3) on a random walk built on the real SPX500 timestamps (60 sub-steps per bar) the 56 cells at zero spread show no cell with |t| > 3.6 and 3000 random entries (random
  direction, both exit modes) average ~0 (|m| < 3.5 se + 0.02) [criterion amended 2026-12-06 before any real-data result: a first 'mean of cell means < 0.03' bound failed on pure noise]; a peeking rule (direction from the close 8 bars ahead, at the same entry bars) is strongly positive.
DISCLOSURE: the open window, the RSI-50 exit and the 1.5 ATR stop come from earlier looks at the whole sample (the RSI breakout result); the patterns, thresholds and modes above are the MetaQuotes defaults and
have not been looked at on this data. Nothing here changes the live bot.
Run: venv/Scripts/python.exe scripts/research_candle_osc_combo_2026_12_06.py <dir with SPX500_USD_M5.npz, NAS100_USD_M5.npz, US30_USD_M5.npz>
"""
import math
import os
import sys
from datetime import datetime, timezone

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

sys.path.insert(0, os.path.dirname(__file__))
import engine_exits as ENG  # noqa: E402
import research_rsi_open_improve_2026_11_27 as IM  # noqa: E402

S, BH, RB, E, V = IM.S, IM.BH, IM.RB, IM.E, IM.V
disc, hold, fresh = BH.disc, BH.hold, BH.fresh
HALF = "2023-06-01"
ALPHA = 0.05 / 63
OPEN_WIN = 30
PATS = ("ENG", "HAM", "PIE", "MST", "MEE", "HAR", "SOL")
OSCS = ("RSI", "STOCH", "MFI", "CCI")
ZONES = {"RSI": (60.0, 40.0), "STOCH": (70.0, 30.0), "MFI": (60.0, 40.0), "CCI": (50.0, -50.0)}   # (upper, lower)


# ---------------------------------------------------------------- indicators
def sma(x, n):
    out = np.full(len(x), np.nan)
    c = np.cumsum(np.concatenate([[0.0], x]))
    out[n - 1:] = (c[n:] - c[:-n]) / n
    return out


def shift(x, k):
    if k == 0:
        return x
    out = np.full(len(x), np.nan)
    out[k:] = x[:-k]
    return out


def stoch_main(h, l, c, kp=8, slow=3):
    hh = np.full(len(c), np.nan)
    ll = np.full(len(c), np.nan)
    hh[kp - 1:] = sliding_window_view(h, kp).max(axis=1)
    ll[kp - 1:] = sliding_window_view(l, kp).min(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        raw = np.where(hh > ll, (c - ll) / (hh - ll) * 100.0, 50.0)
    raw[np.isnan(hh)] = np.nan
    out = np.full(len(c), np.nan)
    ok = ~np.isnan(raw)
    first = int(np.argmax(ok))
    out[first + slow - 1:] = sma(raw[first:], slow)[slow - 1:]
    return out


def mfi(h, l, c, vol, n=14):
    tp = (h + l + c) / 3.0
    flow = tp * vol
    d = np.diff(tp, prepend=tp[0])
    pos = np.where(d > 0, flow, 0.0)
    neg = np.where(d < 0, flow, 0.0)
    cp = np.cumsum(np.concatenate([[0.0], pos]))
    cn = np.cumsum(np.concatenate([[0.0], neg]))
    out = np.full(len(c), np.nan)
    ps = cp[n:] - cp[:-n]
    ns = cn[n:] - cn[:-n]
    with np.errstate(invalid="ignore", divide="ignore"):
        out[n - 1:] = np.where(ps + ns > 0, 100.0 * ps / (ps + ns), 50.0)
    return out


def cci(h, l, c, n=14):
    tp = (h + l + c) / 3.0
    m = sma(tp, n)
    md = np.full(len(c), np.nan)
    w = sliding_window_view(tp, n)
    md[n - 1:] = np.abs(w - m[n - 1:, None]).mean(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(md > 0, (tp - m) / (0.015 * md), 0.0) * np.where(np.isnan(m), np.nan, 1.0)


# ---------------------------------------------------------------- patterns (bullish; bearish = same detector on the negated series)
def bull_patterns(o, h, l, c, t, step=300):
    n = len(c)
    body = np.abs(c - o)
    ab = np.full(n, np.nan)
    ab[1:] = sma(body, 12)[:-1]
    sm = shift
    oA, hA, lA, cA = sm(o, 2), sm(h, 2), sm(l, 2), sm(c, 2)
    oB, hB, lB, cB = sm(o, 1), sm(h, 1), sm(l, 1), sm(c, 1)
    oC, hC, lC, cC = o, h, l, c
    bodyA, bodyB, bodyC = np.abs(cA - oA), np.abs(cB - oB), np.abs(cC - oC)
    rngC = hC - lC
    tcont = (t - sm(t.astype(float), 2)) <= 3 * step
    with np.errstate(invalid="ignore"):
        P = {}
        P["ENG"] = (cB < oB) & (cC > oC) & (cC > oB) & (oC < cB) & (bodyC > ab)
        lows = np.minimum(oC, cC) - lC
        ups = hC - np.maximum(oC, cC)
        P["HAM"] = (rngC >= ab) & (lows >= 2 * bodyC) & (ups <= 0.25 * rngC) & (rngC > 0)
        P["PIE"] = (cB < oB) & (bodyB > ab) & (cC > oC) & (oC < cB) & (cC > (oB + cB) / 2) & (cC < oB)
        P["MST"] = (cA < oA) & (bodyA > ab) & (bodyB < 0.5 * ab) & ((oB + cB) / 2 < cA) & (cC > oC) & (cC > (oA + cA) / 2)
        P["MEE"] = (cB < oB) & (bodyB > ab) & (cC > oC) & (bodyC > ab) & (np.abs(cC - cB) < 0.1 * ab)
        P["HAR"] = (cB < oB) & (bodyB > ab) & (cC > oC) & (oC > cB) & (cC < oB) & (bodyC < 0.5 * bodyB)
        P["SOL"] = ((cA > oA) & (cB > oB) & (cC > oC) & (bodyA >= 0.5 * ab) & (bodyB >= 0.5 * ab) & (bodyC >= 0.5 * ab) & (cB > cA) & (cC > cB)
                    & (oB > oA) & (oB < cA) & (oC > oB) & (oC < cB))
    return {k: np.asarray(v & tcont) for k, v in P.items()}


def both_patterns(o, h, l, c, t, step=300):
    bull = bull_patterns(o, h, l, c, t, step)
    bear = bull_patterns(-o, -l, -h, -c, t, step)
    return bull, bear


# ---------------------------------------------------------------- per-instrument features
class Feat:
    def __init__(self, inst, raw):
        mid = inst.P["mid"]
        o, h, l, c = (np.asarray(mid[k], dtype=float) for k in "ohlc")
        self.inst = inst
        self.bull, self.bear = both_patterns(o, h, l, c, inst.t)
        vol = np.asarray(raw["vol"], dtype=float)
        self.osc = {"RSI": inst.rsi, "STOCH": stoch_main(h, l, c), "MFI": mfi(h, l, c, vol), "CCI": cci(h, l, c)}
        n = len(c)
        self.window = (inst.last >= 0) & ((inst.mod - inst.open) < OPEN_WIN) & np.isfinite(inst.atr) & np.isfinite(inst.rsi)
        prev = np.concatenate([[np.nan], inst.rsi[:-1]])
        contiguous = np.concatenate([[False], (inst.t[1:] - inst.t[:-1]) <= 3 * 300])
        ok = contiguous & ~np.isnan(prev) & ~np.isnan(inst.rsi)
        self.cross_l = ok & (prev <= 70.0) & (inst.rsi > 70.0)
        self.cross_s = ok & (prev >= 30.0) & (inst.rsi < 30.0)

    def zone(self, osc, mode, d):
        """boolean array: oscillator in the zone that allows a trade in direction d under the mode"""
        up, lo = ZONES[osc]
        x = self.osc[osc]
        with np.errstate(invalid="ignore"):
            if mode == "MOM":
                return (x > up) if d == 1 else (x < lo)
            return (x < lo) if d == 1 else (x > up)


def entries_for(F, pat, osc, mode):
    """sorted list of (signal bar, direction) for a Family A cell (pat / osc may be None for the controls)"""
    ents = []
    for d, P in ((1, F.bull), (-1, F.bear)):
        m = F.window.copy()
        if pat is not None:
            m &= P[pat]
        if osc is not None:
            m &= F.zone(osc, mode, d)
        ents += [(int(i), d) for i in np.flatnonzero(m)]
    return sorted(ents)


def entries_family_b(F, pat):
    ents = []
    for d, cross, P in ((1, F.cross_l, F.bull), (-1, F.cross_s, F.bear)):
        m = F.window & cross
        if pat is not None:
            m &= P[pat]
        ents += [(int(i), d) for i in np.flatnonzero(m)]
    return sorted(ents)


# ---------------------------------------------------------------- simulator (same conventions as research_rsi_open_improve.simulate)
def sim(inst, ents, exit_mode, delay=0, stop_mult=1.5):
    raw_d = inst.d
    t, rsi, atr, last = inst.t, inst.rsi, inst.atr, inst.last
    n = len(t)
    bo, bl, bh, bc = raw_d["bid_o"], raw_d["bid_l"], raw_d["bid_h"], raw_d["bid_c"]
    ao, ah, al, ac = raw_d["ask_o"], raw_d["ask_h"], raw_d["ask_l"], raw_d["ask_c"]
    out, free = [], 0
    for i, d in ents:
        if i < free or not np.isfinite(atr[i]) or last[i] < 0:
            continue
        e = i + 1 + delay
        if e >= n or e > last[i] or t[e] - t[i] > 3 * 300 * (1 + delay):
            continue
        fill = ao[e] if d == 1 else bo[e]
        dist = stop_mult * atr[i]
        hard = fill - d * dist
        end = int(last[i])
        exit_px, m_exit = None, end
        for m in range(e, end + 1):
            if d == 1:
                if bl[m] <= hard:
                    exit_px, m_exit = min(hard, bo[m]), m
                    break
                if (exit_mode == "MOM" and rsi[m] < 50) or (exit_mode == "REV" and rsi[m] > 50):
                    m_exit, exit_px = ENG.rsi_exit_index_and_px(1, m, end, raw_d)
                    break
            else:
                if ah[m] >= hard:
                    exit_px, m_exit = max(hard, ao[m]), m
                    break
                if (exit_mode == "MOM" and rsi[m] > 50) or (exit_mode == "REV" and rsi[m] < 50):
                    m_exit, exit_px = ENG.rsi_exit_index_and_px(-1, m, end, raw_d)
                    break
        if exit_px is None:
            exit_px = bc[end] if d == 1 else ac[end]
        pnl = (exit_px - fill) * d
        out.append({"date": datetime.fromtimestamp(int(t[e]), timezone.utc).date().isoformat(), "pair": inst.name, "R": pnl / dist, "dir": d, "sig": i, "ent": e})
        free = m_exit
    return out


# ---------------------------------------------------------------- evaluation of one cell
def evaluate(label, feats4, ents_fn, exit_mode, verbose_detail=False):
    """feats4 = {tag: [Feat per instrument]} for tag in net / gross / stress; ents_fn(Feat) -> entries. Returns summary dict (and prints a one-line summary)."""
    res = {}
    for tag in ("net", "gross", "stress"):
        rows = []
        for F in feats4[tag]:
            rows += sim(F.inst, ents_fn(feats4["net"][[f.inst.name for f in feats4["net"]].index(F.inst.name)]), exit_mode)
        res[tag] = rows
    res["delay"] = []
    for F in feats4["net"]:
        res["delay"] += sim(F.inst, ents_fn(F), exit_mode, delay=1)
    return res


def summarize(label, res, quiet=False):
    net, gross, stress, delayed = res["net"], res["gross"], res["stress"], res["delay"]
    out = {"label": label, "n": len(net)}
    if len(net) < 20:
        out["ok"] = False
        if not quiet:
            print(f"  {label:34s} trades {len(net):5d} -> too few", flush=True)
        return out
    wk = BH.weeks_of(net)
    hn, hg = E.win(net, *hold), E.win(gross, *hold)
    m, se, n = E.stats(hn)
    gm, gse, gn = E.stats(hg)
    dg = E.stats(E.win(gross, *disc))[0]
    fm, _, fn = E.stats(E.win(net, *fresh))
    h1 = E.stats(E.win(net, hold[0], HALF))[0]
    h2 = E.stats(E.win(net, HALF, hold[1]))[0]
    st = E.stats(E.win(stress, *hold))[0]
    dl = E.stats(E.win(delayed, *hold))[0]
    gl = E.stats([r for r in hg if r["dir"] == 1])[0]
    gs = E.stats([r for r in hg if r["dir"] == -1])[0]
    pn, pg = E.pval(m, se), E.pval(gm, gse)
    gross_edge = gn >= 150 and gm > 0 and pg < ALPHA and dg > 0 and gl > 0 and gs > 0
    ship = gross_edge and m > 0 and pn < ALPHA and n >= 300 and h1 > 0 and h2 > 0 and fm > 0 and st > 0 and dl > 0 and len(net) / wk >= 5
    trial = m > 0 and n >= 300 and fm > 0 and st > 0 and dl > 0 and len(net) / wk >= 5 and pn < 0.05
    out.update(ok=True, wk=len(net) / wk, hn=n, hm=m, hse=se, hp=pn, hg=gm, hgp=pg, dg=dg, fm=fm, fn=fn, h1=h1, h2=h2, st=st, dl=dl, gl=gl, gs=gs, gross_edge=gross_edge, ship=ship, trial=trial)
    if not quiet:
        flag = "SHIP" if ship else ("TRIAL-BAR" if trial else ("gross-edge" if gross_edge else ""))
        print(f"  {label:34s} n {len(net):5d} ({len(net) / wk:4.1f}/wk) | HOLD n {n:4d} net {m:+.3f} (p {pn:.3f}) gross {gm:+.3f} (p {pg:.3f}) | disc gross {dg:+.3f} | fresh n {fn:3d} net {fm:+.3f} | {flag}", flush=True)
    return out


def detail(label, res):
    net, gross, stress, delayed = res["net"], res["gross"], res["stress"], res["delay"]
    print(f"\n  DETAIL {label}")
    for lab, per in (("DISCOVERY 2016-2020", disc), ("HOLDOUT 2021-01..2025-09", hold), ("  half 1", (hold[0], HALF)), ("  half 2", (HALF, hold[1])), ("FRESH 2025-10..", fresh)):
        sn = E.win(net, *per)
        m, se, n = E.stats(sn)
        print(f"     {lab:26s} n={n:5d} net {m:+.3f} (se {se:.3f}, p {E.pval(m, se):.4f}) gross {E.stats(E.win(gross, *per))[0]:+.3f} +20% {E.stats(E.win(stress, *per))[0]:+.3f} delay {E.stats(E.win(delayed, *per))[0]:+.3f} win {sum(1 for r in sn if r['R'] > 0) / max(n, 1):4.0%}")
    for nm in sorted({r["pair"] for r in net}):
        hn = [r for r in E.win(net, *hold) if r["pair"] == nm]
        print(f"        {nm:11s} holdout net {E.stats(hn)[0]:+.3f} (n {len(hn)})")


# ---------------------------------------------------------------- self-tests
def mk(rows):
    a = np.array(rows, dtype=float)
    return a[:, 0], a[:, 1], a[:, 2], a[:, 3]


def selftest_patterns():
    # 14 flat-ish history bars with body 1.0 each (AB = 1.0), then the pattern bars A, B, C
    hist = [[10.0, 10.6, 9.4, 10.0 + (1.0 if k % 2 else -1.0)] for k in range(14)]
    hist = [[100.0, 101.2, 98.8, 101.0] if k % 2 else [101.0, 101.2, 98.8, 100.0] for k in range(14)]
    cases = {
        "ENG": [[100, 100.3, 99.4, 99.5], [99.8, 100.0, 98.2, 98.5], [98.2, 100.6, 98.1, 100.4]],
        "HAM": [[100, 100.2, 99.0, 99.2], [99.2, 99.4, 98.5, 98.6], [98.6, 98.7, 96.6, 98.5]],
        "PIE": [[100, 100.2, 99.0, 99.2], [100.0, 100.2, 98.0, 98.2], [97.8, 99.6, 97.7, 99.4]],
        "MST": [[101.0, 101.2, 98.8, 99.0], [98.6, 98.9, 98.3, 98.7], [98.7, 100.7, 98.6, 100.5]],
        "MEE": [[100, 100.2, 99.0, 99.2], [100.0, 100.2, 98.0, 98.2], [96.8, 98.3, 96.7, 98.2]],
        "HAR": [[100, 100.2, 99.0, 99.2], [101.0, 101.2, 98.8, 99.0], [99.5, 100.4, 99.4, 100.3]],
        "SOL": [[98.0, 99.2, 97.8, 99.0], [98.8, 100.3, 98.7, 100.1], [99.8, 101.3, 99.7, 101.2]],
    }
    for name, bars in cases.items():
        rows = hist + bars
        o, h, l, c = mk(rows)
        t = np.arange(len(rows)) * 300
        b, s = both_patterns(o, h, l, c, t)
        assert b[name][-1], f"{name} not detected on its own example"
        assert not s[name][-1], f"{name}: bearish form fired on the bullish example"
        # mirror: negate prices
        o2, h2, l2, c2 = -o, -l, -h, -c
        b2, s2 = both_patterns(o2, h2, l2, c2, t)
        assert s2[name][-1] and not b2[name][-1], f"{name} mirror not detected as bearish"
    print("self-test 1 passed: all 7 pattern detectors fire on a hand-built example, and only in the right direction (mirror gives the bearish form)", flush=True)


def build(us_dir, f, names):
    out = []
    for n in names:
        raw = V.load(us_dir, n, "M5")
        inst = IM.Inst(n, E.widen_raw(raw, f) if f != 1.0 else raw, S.US[n])
        out.append(Feat(inst, raw))
    return out


def selftest_repro(net_feats):
    for F in net_feats:
        ref = IM.simulate(F.inst, 70.0, 30.0)
        mine = sim(F.inst, entries_family_b(F, None), "MOM")
        assert len(ref) == len(mine), (F.inst.name, len(ref), len(mine))
        assert abs(sum(r["R"] for r in ref) - sum(r["R"] for r in mine)) < 1e-6, F.inst.name
    print(f"self-test 2 passed: the RSI-70/30 first-30-minute trigger through this simulator reproduces research_rsi_open_improve.simulate exactly ({[len(sim(F.inst, entries_family_b(F, None), 'MOM')) for F in net_feats]} trades)", flush=True)


def selftest_randomwalk(us_dir):
    d = V.load(us_dir, "SPX500_USD", "M5")
    t = d["t"]
    mid = (d["bid_c"] + d["ask_c"]) / 2
    dl = np.diff(np.log(mid))
    sig = float(1.4826 * np.median(np.abs(dl - np.median(dl))))
    rng = np.random.default_rng(6)
    n, K = len(t), 60
    steps = rng.normal(ENG.null_log_mean(sig, K), sig / math.sqrt(K), (n, K))
    path = 4000.0 * np.exp(np.cumsum(steps.reshape(-1)).reshape(n, K))
    cl = path[:, -1]
    op = np.concatenate([[4000.0], cl[:-1]])
    syn = {"t": t, "vol": d["vol"]}
    for side in ("bid", "ask"):
        syn[f"{side}_o"], syn[f"{side}_c"], syn[f"{side}_h"], syn[f"{side}_l"] = op, cl, *ENG.with_open_extrema(op, path.max(axis=1), path.min(axis=1))
    inst = IM.Inst("SPX500_USD", syn, S.US["SPX500_USD"])
    F = Feat(inst, syn)
    ts, cells = [], 0
    for pat in PATS:
        for osc in OSCS:
            for mode in ("MOM", "REV"):
                rows = sim(inst, entries_for(F, pat, osc, mode), mode)
                if len(rows) >= 60:
                    m, se, nn = E.stats(rows)
                    ts.append((m, m / se))
                    cells += 1
    ms = np.array([x[0] for x in ts])
    tt = np.array([x[1] for x in ts])
    assert np.abs(tt).max() < 3.6, f"random walk: a cell has |t| {np.abs(tt).max():.2f}"
    # (the first draft also required |mean of cell means| < 0.03; four random-walk seeds gave +0.057, -0.014, -0.033, +0.068: the cells share most of their trades and few reach 60, so that
    #  average has no valid null distribution and the bound was arbitrary. Replaced, BEFORE any real-data result was read, by the house criterion on a random-entry control.)
    rr = np.random.default_rng(1)
    idx = np.flatnonzero(F.window)
    ctl = sorted((int(i), 1 if rr.random() < 0.5 else -1) for i in rr.choice(idx, 3000, replace=False))
    for mode in ("MOM", "REV"):
        cm, cse, cn = E.stats(sim(inst, ctl, mode))
        assert abs(cm) < 3.5 * cse + 0.02, f"random walk: random-entry control {mode} {cm:+.4f} (se {cse:.4f})"
    pk_rows = []
    close = np.asarray(inst.P["mid"]["c"], dtype=float)
    ents = []
    for pat in PATS:
        for i, dd in entries_for(F, pat, None, "MOM"):
            f = close[min(i + 8, len(close) - 1)] - close[i]
            if f != 0:
                ents.append((i, 1 if f > 0 else -1))
    ents = sorted(set(ents))
    pk = E.stats(sim(inst, ents, "MOM"))[0]
    assert pk > 0.15, f"peeking rule not caught: {pk:+.3f}"
    print(f"self-test 3 passed: random walk at zero spread, {cells} cells with >= 60 trades: mean of cell means {ms.mean():+.4f}, largest |t| {np.abs(tt).max():.2f}; a peeking rule gives {pk:+.2f} R", flush=True)


# ---------------------------------------------------------------- main
def main(us_dir):
    print(ENG.ctl(), flush=True)
    selftest_patterns()
    names = [n for n in S.US if os.path.exists(os.path.join(us_dir, n + "_M5.npz"))]
    print("instruments:", names, flush=True)
    selftest_randomwalk(us_dir)
    feats = {tag: build(us_dir, f, names) for tag, f in (("net", 1.0), ("gross", 0.0), ("stress", 1.2))}
    selftest_repro(feats["net"])

    def run_cell(ents_fn, exit_mode):
        res = {}
        for tag in ("net", "gross", "stress"):
            rows = []
            for k, F in enumerate(feats[tag]):
                rows += sim(F.inst, ents_fn(feats["net"][k]), exit_mode)
            res[tag] = rows
        res["delay"] = []
        for F in feats["net"]:
            res["delay"] += sim(F.inst, ents_fn(F), exit_mode, delay=1)
        return res

    summaries, details = [], {}
    print(f"\n######## FAMILY A: 7 patterns x 4 oscillators x 2 modes (K = 56 of 63; alpha {ALPHA:.5f}); signal bar in the first 30 minutes of the US session, SPX500 + NAS100 + US30 ########", flush=True)
    for mode in ("MOM", "REV"):
        for pat in PATS:
            for osc in OSCS:
                lab = f"A {mode} {pat}+{osc}"
                res = run_cell(lambda F, p=pat, o=osc, m=mode: entries_for(F, p, o, m), mode)
                details[lab] = res
                s = summarize(lab, res)
                s["fam"] = "A"
                summaries.append(s)
    print(f"\n######## FAMILY B: the RSI 70/30 first-30-minute trigger (live BASE-70, MOM exit) taken only with a pattern on the signal bar (K = 7) ########", flush=True)
    res = run_cell(lambda F: entries_family_b(F, None), "MOM")
    summarize("B control: RSI trigger, any bar", res)
    for pat in PATS:
        lab = f"B RSI70 + {pat}"
        res = run_cell(lambda F, p=pat: entries_family_b(F, p), "MOM")
        details[lab] = res
        s = summarize(lab, res)
        s["fam"] = "B"
        summaries.append(s)
    print("\n######## CONTROLS (descriptive, no verdict): oscillator zone alone, pattern alone ########", flush=True)
    for mode in ("MOM", "REV"):
        for osc in OSCS:
            res = run_cell(lambda F, o=osc, m=mode: entries_for(F, None, o, m), mode)
            summarize(f"ctl {mode} zone {osc} alone", res)
        for pat in PATS:
            res = run_cell(lambda F, p=pat, m=mode: entries_for(F, p, None, m), mode)
            summarize(f"ctl {mode} pattern {pat} alone", res)

    ok = [s for s in summaries if s.get("ok")]
    print("\n######## SUMMARY ########")
    for fam in ("A", "B"):
        sel = [s for s in ok if s["fam"] == fam]
        sig05 = [s for s in sel if s["hm"] > 0 and s["hp"] < 0.05]
        ge = [s for s in sel if s["gross_edge"]]
        print(f"  family {fam}: {len(sel)} cells with trades; holdout net > 0 with p < 0.05: {len(sig05)} (chance expectation about {0.05 * len(sel):.1f}); holdout gross > 0 with p < 0.05: {sum(1 for s in sel if s['hg'] > 0 and s['hgp'] < 0.05)}; GROSS EDGE (strict): {len(ge)}; trial bar: {sum(1 for s in sel if s['trial'])}; SHIP: {sum(1 for s in sel if s['ship'])}")
    hm = np.array([s["hm"] for s in ok if s["fam"] == "A"])
    hg = np.array([s["hg"] for s in ok if s["fam"] == "A"])
    print(f"  family A: mean of the cells' holdout net {hm.mean():+.3f}, gross {hg.mean():+.3f}; cells with positive holdout net {int((hm > 0).sum())} of {len(hm)}, positive gross {int((hg > 0).sum())} of {len(hg)}")
    best = sorted(ok, key=lambda s: -(s["hm"] / s["hse"]))[:5]
    print("  five best cells by holdout net t (selection-biased; judge against alpha, not 0.05):")
    for s in best:
        print(f"     {s['label']:34s} holdout net {s['hm']:+.3f} (t {s['hm'] / s['hse']:+.2f}, p {s['hp']:.4f}) n {s['hn']} gross {s['hg']:+.3f} ({s['wk']:.1f}/wk)")
    for s in ok:
        if s["gross_edge"] or s["ship"] or s["trial"]:
            detail(s["label"], details[s["label"]])
    print("\nVERDICT: " + ("; ".join(f"{s['label']}: {'SHIP' if s['ship'] else ('TRIAL-BAR' if s['trial'] else 'GROSS EDGE only')}" for s in ok if s['gross_edge'] or s['ship'] or s['trial']) or "no cell reaches the gross-edge bar: all 63 cells RULED OUT."))


if __name__ == "__main__":
    main(sys.argv[1])
