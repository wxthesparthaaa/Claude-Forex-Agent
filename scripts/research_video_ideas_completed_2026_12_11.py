"""
Research, 2026-12-11 (user: "assume the videos are clickbait and the ideas weren't 100%; reverse engineer, with what we know so far, the gaps the creators don't share,
so as to achieve 100% of each idea"). PRE-REGISTERED before any number was computed.

WHAT WE ALREADY KNOW (RESEARCH_INDEX), USED AS THE GAP-FILLS
  K1 Market: the only verified gross edge is at the US index cash open (RSI Open; the edge belongs to the instrument, NAS100 most). A 09:30 New York rule shown on
     gold or forex borrows the stock-market open -> candidate markets NAS100 / SPX500 / US30 next to the creators' gold (and EUR_USD / GBP_USD for the non-open ideas).
  K2 Exit: the RSI Open profit is a convex, heavy-tailed trade structure; holding to 15:55 beat fixed targets descriptively -> exit "hold" next to the creators' 2R / 3R.
  K3 Stop: 1.5 x ATR14 (M5) survived; very tight structure stops fail the execution stress -> stop "atr" next to the creators' structure stop.
  K4 Strength: stricter momentum lines were monotonically better; the creators' "displacement / gap formation" is a strength requirement (kept where the video has it).
  K5 Day filter: trading only in the direction of the overnight gap was the best descriptive filter (not proven) -> filter "gap" next to none (and EMA200 for ORB).
  K6 Timing (ICT-style killzones, the usual unstated part of sweep / trend-line videos): London 02:00-05:00 and New York 08:30-11:00 New York time.
  K7 Level choice (sweep videos): previous-day high / low and the Asian range (20:00-24:00 New York) next to the video's swing high.
  The AI-desk idea is not re-done: its missing piece is a language model reading news, which has no point-in-time history to test; its testable filters were null.

IDEAS AND GAP-FILL GRIDS (every config run on real bid / ask; selection on 2016-2020 net R only)
  I1 OPENING-RANGE RETEST (caveman, fxtradewithpat ORB+EMA, 3-candle, 10-years-in-42-seconds): 09:30-09:45 New York range (three M5 bars), first M5 close outside it
     by 12:00. entry {retest = limit at the broken edge, cancelled by a close beyond the other side or after 12:00 | break = next bar open} x filter {none, ema200 = with the
     M5 EMA(200), gap = with the 09:30-open-vs-previous-16:00-close gap} x stop {range = other side of the range, atr = 1.5 x ATR14 at the breakout bar} x exit {2R, hold to
     15:55}. Markets NAS100, SPX500, US30, XAU. 96 configs. M5 2016-01 on.
  I2 FIRST-CANDLE RULE (itslegendofscalp): research_open_range_videos_2026_12_10 rule C (09:30-09:35 range, M1 break with a fair value gap by 10:30, retest into the gap,
     engulfing by 12:00) x stop {engulf = above the engulfing pair, atr = 1.5 x M5 ATR14 from the real M5 file at the last closed M5 bar} x exit {3R, hold to 15:55}
     x filter {none, gap}. Markets NAS100, SPX500, US30, XAU. 32 configs. M1 2019-01 on, so its discovery is 2019-2020 only (weak; stated in the output).
  I3 LIQUIDITY SWEEP (shellsignals 'Power of timeframes'): level {pdhl = previous New York day high / low, asia = 20:00-24:00 previous evening high / low, swing = most
     recent confirmed H1 pivot (3 bars each side) still untouched, at most 50 H1 bars old} must be intact at the window start; window {london 02:00-05:00, ny 08:30-11:00};
     the first M5 bar in the window trading beyond the level must close back inside (else the level is broken, no trade) -> enter the next bar's open the other way;
     stop {wick = that bar's extreme (skipped if risk <= 2 spreads), atr = 1.5 x ATR14}; exit {2R, hold to 15:55}. First trade of the day only. Markets XAU, NAS100,
     EUR_USD, GBP_USD. 96 configs. M5 2016-01 on.
  I4 TREND-LINE BOUNCE (BeWell): research_gold_structure_2026_12_10.bounce x touches {2, 3 = an earlier known pivot within 0.25 ATR of the extended line} x trend filter
     {h4 = H4 bearish structure as before, d1 = last completed New York day's close below its EMA50 and EMA50 lower than 5 days earlier} x time {any, sessions = entry bar
     02:00-05:00 or 08:00-12:00 New York} x exit {tl = rising line, 2r, hold = 24 H1 bars}. Markets XAU, NAS100, EUR_USD, GBP_USD. 96 configs. H1 from M5, 2016-01 on.
  Longs are the same code on the price-negated series (I2, I3, I4) or both directions in code (I1). I3 / I2 keep the earliest trade of the day across both sides.

SELECTION AND TEST
  Per idea, the PICK = the config with the highest 2016-2020 net mean R among configs with >= 100 discovery trades (I2: >= 40). Nothing after 2020 is looked at to pick.
  The pick is then run on net, zero-spread gross, +20% spread and 10 sign-flip surrogates (rounded to the quote precision) of its market.
  FAMILY K = 4 picks, alpha 0.05/4 (z > 2.50). REAL EDGE = holdout (2021-01..2025-09) gross-null z > 2.50, discovery gross-null > 0, holdout net > 0 also with +20% spread,
  holdout n >= 100. User's goal bar: holdout net >= +1.0 R (n >= 50). Fresh (2025-10 on) and last 12 months (2025-12-10 on; index M5 data end 2026-12-04) printed.
  DESCRIPTIVE ONLY: each idea's five best discovery configs with their holdout net, and the best holdout config in hindsight (labelled HINDSIGHT: that is what a
  curve-fitter would show; it is not evidence).
DISCLOSURE: the gap-fills are drawn from what earlier tests on overlapping data found, so the holdout is not fully independent of them (K2, K5 were seen on 2021+);
  the walk-forward pick is made on 2016-2020 only to limit this. 384 configs are searched; only the 4 picks are tested.
Run: venv/Scripts/python.exe scripts/research_video_ideas_completed_2026_12_11.py <xau dir> <index M5 dir> <fx M5 dir> <M1 dir>
"""
import itertools
import math
import os
import sys
from datetime import datetime, timezone
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import research_gold_orb_ema_2026_12_10 as O  # noqa: E402
import research_gold_structure_2026_12_10 as G  # noqa: E402

T, TI = G.T, G.TI
SEEDS, Z_NEEDED = 10, 2.50
PER = T.PER + (("last 12 mo", "2025-12-10", "2026-12-11"),)
DISC = ("2016-01-01", "2021-01-01")
WEEKS = {"2016-20": 261, "2021-25": 247, "2025-26": 62, "last 12 mo": 52}
DIRS = {}

GRIDS = {
    "I1 opening-range retest": dict(markets=("NAS100_USD", "SPX500_USD", "US30_USD", "XAU_USD"),
                                    opts=list(itertools.product(("retest", "break"), ("none", "ema200", "gap"), ("range", "atr"), ("2R", "hold")))),
    "I2 first-candle rule": dict(markets=("NAS100_USD", "SPX500_USD", "US30_USD", "XAU_USD"),
                                 opts=list(itertools.product(("engulf", "atr"), ("3R", "hold"), ("none", "gap")))),
    "I3 liquidity sweep": dict(markets=("XAU_USD", "NAS100_USD", "EUR_USD", "GBP_USD"),
                               opts=list(itertools.product(("pdhl", "asia", "swing"), ("london", "ny"), ("wick", "atr"), ("2R", "hold")))),
    "I4 trend-line bounce": dict(markets=("XAU_USD", "NAS100_USD", "EUR_USD", "GBP_USD"),
                                 opts=list(itertools.product((2, 3), ("h4", "d1"), ("any", "sessions"), ("tl", "2r", "hold")))),
}


# ------------------------------------------------------------------ data
def load(market, tf):
    if tf == "M1":
        return TI.load_npz(os.path.join(DIRS["m1"], f"{market}_M1.npz"))
    d = DIRS["xau"] if market == "XAU_USD" else DIRS["idx"] if market in ("NAS100_USD", "SPX500_USD", "US30_USD") else DIRS["fx"]
    return TI.load_npz(os.path.join(d, f"{market}_M5.npz"))


def price_decimals(raw):
    x = np.concatenate([raw["bid_c"][::97], raw["ask_c"][::97]])
    for d in range(8):
        if np.all(np.abs(x * 10 ** d - np.round(x * 10 ** d)) < 1e-6):
            return d
    return 8


def qflip(raw, seed):
    X = TI.flip(raw, seed)
    d = price_decimals(raw)
    return {k: (np.round(v, d) if k[:4] in ("bid_", "ask_") else v) for k, v in X.items()}


def mids(X):
    return tuple((X["bid_" + k] + X["ask_" + k]) / 2 for k in "ohlc")


def atr_m5(X):
    _, mh, ml, mc = mids(X)
    return G.atr14({"mh": mh, "ml": ml, "mc": mc})


def days(t):
    ny_min, ny_day, _, _ = TI.clock(t)
    ud, first = np.unique(ny_day, return_index=True)
    ends = np.concatenate([first[1:], [len(t)]])
    return ny_min, ny_day, ud, first, ends


def iso(x):
    return datetime.fromtimestamp(int(x), timezone.utc).date().isoformat()


def walk(X, d, f, entry, stop, target, last, tgt_in_first):
    """exit price of a position opened at bar f (d=+1 long, -1 short); stop first; closes at bar `last`."""
    bo, bh, bl, bc = (X["bid_" + k] for k in "ohlc")
    ao, ah, al, ac = (X["ask_" + k] for k in "ohlc")
    k = f
    while True:
        if d == 1 and bl[k] <= stop:
            return min(stop, bo[k]) if k > f else stop
        if d == -1 and ah[k] >= stop:
            return max(stop, ao[k]) if k > f else stop
        if target is not None and (k > f or tgt_in_first):
            if d == 1 and bh[k] >= target:
                return max(target, bo[k]) if k > f else target
            if d == -1 and al[k] <= target:
                return min(target, ao[k]) if k > f else target
        if k >= last:
            return bc[k] if d == 1 else ac[k]
        k += 1


def gap_signs(X, ny_min, first, ends, open_min=570):
    """per day index: sign of (mid open of the 09:30 bar - mid close of the previous day's last bar before 16:00); 0 if unknown."""
    mo, _, _, mc = mids(X)
    out = np.zeros(len(first))
    for di in range(1, len(first)):
        s, e = first[di], ends[di]
        ps, pe = first[di - 1], ends[di - 1]
        w = np.flatnonzero(ny_min[s:e] == open_min)
        pc = np.flatnonzero(ny_min[ps:pe] < 960)
        if len(w) and len(pc):
            out[di] = np.sign(mo[s + w[0]] - mc[ps + pc[-1]])
    return out


# ------------------------------------------------------------------ I1
def orb2(X, entry_mode, filt, stop_mode, exit_mode, atr=None, e200=None):
    t = X["t"]
    ny_min, ny_day, ud, first, ends = days(t)
    wd = (ny_day + 3) % 7
    bo, ao = X["bid_o"], X["ask_o"]
    _, mh, ml, mc = mids(X)
    atr = atr_m5(X) if atr is None else atr
    e200 = O.ema(mc) if e200 is None else e200
    gs = gap_signs(X, ny_min, first, ends) if filt == "gap" else None
    out = []
    for di, (s, e) in enumerate(zip(first.tolist(), ends.tolist())):
        if wd[s] >= 5 or di < 4:
            continue
        w = np.flatnonzero(ny_min[s:e] == 570)
        if not len(w):
            continue
        p = s + int(w[0])
        if p + 4 >= e or ny_min[p + 1] != 575 or ny_min[p + 2] != 580 or p < 300:
            continue
        rh, rl = mh[p:p + 3].max(), ml[p:p + 3].min()
        if rh - rl <= 0:
            continue
        j, d = p + 3, 0
        while j < e and ny_min[j] <= 720:
            if mc[j] > rh:
                d = 1
                break
            if mc[j] < rl:
                d = -1
                break
            j += 1
        if d == 0 or j + 1 >= e:
            continue
        if filt == "ema200" and (mc[j] - e200[j]) * d <= 0:
            continue
        if filt == "gap" and gs[di] * d <= 0:
            continue
        last = j
        while last + 1 < e and ny_min[last + 1] <= 955:
            last += 1
        if entry_mode == "break":
            f = j + 1
            entry = ao[f] if d == 1 else bo[f]
            tgt_first = True
        else:
            edge, far = (rh, rl) if d == 1 else (rl, rh)
            f = None
            for k in range(j + 1, last + 1):
                if ny_min[k] > 720 or (d == 1 and mc[k] < far) or (d == -1 and mc[k] > far):
                    break
                if d == 1 and X["ask_l"][k] <= edge:
                    f, entry = k, min(edge, ao[k])
                    break
                if d == -1 and X["bid_h"][k] >= edge:
                    f, entry = k, max(edge, bo[k])
                    break
            if f is None:
                continue
            tgt_first = False
        if atr[j] != atr[j]:
            continue
        stop = (rl if d == 1 else rh) if stop_mode == "range" else entry - d * 1.5 * atr[j]
        risk = (entry - stop) * d
        if risk <= 1e-9 * abs(entry):
            continue
        target = entry + d * 2 * risk if exit_mode == "2R" else None
        px = walk(X, d, f, entry, stop, target, last, tgt_first)
        out.append({"date": iso(t[p]), "R": (px - entry) * d / risk})
    return out


# ------------------------------------------------------------------ I2
def fcr2_side(X, stop_mode, exit_mode, filt, atr_t, atr_v):
    t = X["t"]
    ny_min, ny_day, ud, first, ends = days(t)
    mo, mh, ml, mc = mids(X)
    gs = gap_signs(X, ny_min, first, ends) if filt == "gap" else None
    out = {}
    for di, (day, s, e) in enumerate(zip(ud.tolist(), first.tolist(), ends.tolist())):
        mins = ny_min[s:e]
        w = np.flatnonzero((mins >= 570) & (mins < 575))
        if len(w) != 5 or (day + 3) % 7 >= 5:
            continue
        a = s + int(w[0])
        lo = ml[a:a + 5].min()
        lastw = np.flatnonzero(mins <= 955)
        if not len(lastw):
            continue
        last = s + int(lastw[-1])
        j, brk = a + 5, None
        while j + 1 <= last and ny_min[j] <= 630:
            if mc[j] < lo and mh[j + 1] < ml[j - 1]:
                brk = j
                break
            j += 1
        if brk is None:
            continue
        if filt == "gap" and gs[di] >= 0:                     # short side: only with a down gap
            out[day] = (int(t[brk]), None)
            continue
        gb, gt = mh[brk + 1], ml[brk - 1]
        trade, touched, k = None, False, brk + 2
        while k + 1 <= last and ny_min[k] <= 720:
            if mc[k] > gt:
                break
            touched = touched or mh[k] >= gb
            if touched and mc[k - 1] > mo[k - 1] and mc[k] < mo[k] and mo[k] >= mc[k - 1] and mc[k] <= mo[k - 1]:
                f = k + 1
                entry = X["bid_o"][f]
                if stop_mode == "engulf":
                    stop = max(X["ask_h"][k - 1], X["ask_h"][k])
                else:
                    ai = int(np.searchsorted(atr_t, t[f], side="right")) - 2        # last M5 bar fully closed before the entry minute
                    if ai < 0 or atr_v[ai] != atr_v[ai]:
                        break
                    stop = entry + 1.5 * atr_v[ai]
                risk = stop - entry
                if risk > 1e-9 * abs(entry) and risk > 2 * (X["ask_o"][f] - X["bid_o"][f]):
                    target = entry - 3 * risk if exit_mode == "3R" else None
                    px = walk(X, -1, f, entry, stop, target, last, True)
                    trade = {"date": iso(t[f]), "R": (entry - px) / risk}
                break
            k += 1
        out[day] = (int(t[brk]), trade)
    return out


def fcr2(X, stop_mode, exit_mode, filt, atr_t, atr_v):
    s = fcr2_side(X, stop_mode, exit_mode, filt, atr_t, atr_v)
    l = fcr2_side(G.mirror(X), stop_mode, exit_mode, filt, atr_t, atr_v)
    res = []
    for day in set(s) | set(l):
        pick = min((v for v in (s.get(day), l.get(day)) if v is not None), key=lambda v: v[0])
        if pick[1] is not None:
            res.append(pick[1])
    return res


# ------------------------------------------------------------------ I3
WINDOWS = {"london": (120, 300), "ny": (510, 660)}


def sweep3_side(X, level_mode, window, stop_mode, exit_mode, atr):
    t = X["t"]
    ny_min, ny_day, ud, first, ends = days(t)
    _, mh, ml, mc = mids(X)
    wd = (ny_day + 3) % 7
    w0, w1 = WINDOWS[window]
    if level_mode == "swing":
        H = G.agg(X, 3600)
        ph, _ = G.pivots(H)
    out = {}
    for di, (day, s, e) in enumerate(zip(ud.tolist(), first.tolist(), ends.tolist())):
        if di < 2 or wd[s] >= 5:
            continue
        mins = ny_min[s:e]
        inw = np.flatnonzero((mins >= w0) & (mins < w1))
        if not len(inw):
            continue
        ws = s + int(inw[0])
        ps, pe = first[di - 1], ends[di - 1]
        if level_mode == "pdhl":
            level = mh[ps:pe].max()
        elif level_mode == "asia":
            ev = np.flatnonzero(ny_min[ps:pe] >= 1200)
            if not len(ev):
                continue
            level = mh[ps + ev].max()
        else:
            hb = int(np.searchsorted(H["t"] + 3600, t[ws], side="right")) - 1          # last H1 bar closed by the window start
            kp = G.known(ph, hb)
            level = None
            for pv in kp[::-1].tolist():
                if hb - pv > 50:
                    break
                if H["mh"][pv + 1:hb + 1].max(initial=-np.inf) < H["mh"][pv]:
                    level = H["mh"][pv]
                    break
            if level is None:
                continue
        if mh[s:ws].max(initial=-np.inf) >= level:                                    # already taken out today before the window
            continue
        last = s + int(np.flatnonzero(mins <= 955)[-1]) if (mins <= 955).any() else None
        if last is None:
            continue
        for j in (s + inw).tolist():
            if mh[j] > level:
                if mc[j] < level and j + 1 <= last:
                    f = j + 1
                    entry = X["bid_o"][f]
                    if stop_mode == "wick":
                        stop = X["ask_h"][j]
                        if stop - entry <= 2 * (X["ask_o"][f] - X["bid_o"][f]):
                            break
                    else:
                        if atr[j] != atr[j]:
                            break
                        stop = entry + 1.5 * atr[j]
                    risk = stop - entry
                    if risk <= 1e-9 * abs(entry):
                        break
                    target = entry - 2 * risk if exit_mode == "2R" else None
                    px = walk(X, -1, f, entry, stop, target, last, True)
                    out[day] = (int(t[j]), {"date": iso(t[f]), "R": (entry - px) / risk})
                break
    return out


def sweep3(X, level_mode, window, stop_mode, exit_mode, atr):
    s = sweep3_side(X, level_mode, window, stop_mode, exit_mode, atr)
    l = sweep3_side(G.mirror(X), level_mode, window, stop_mode, exit_mode, atr)
    return [min((v for v in (s.get(d), l.get(d)) if v is not None), key=lambda v: v[0])[1] for d in set(s) | set(l)]


# ------------------------------------------------------------------ I4
def bounce2(X, touches, filt, timing, exit_mode):
    H1, H4 = G.agg(X, 3600), G.agg(X, 14400)
    a1 = G.atr14(H1)
    ph, pl = G.pivots(H1)
    qh, ql = G.pivots(H4)
    h1_min, h1_day, _, _ = TI.clock(H1["t"])
    if filt == "d1":
        _, ny_day, ud, first, ends = days(X["t"])
        _, _, _, mc = mids(X)
        dclose = mc[ends - 1]
        dema = O.ema(dclose, 50)
        day_pos = {int(dd): i for i, dd in enumerate(ud.tolist())}
    out, used = [], set()
    for b in range(120, len(H1["t"]) - 1):
        if a1[b] != a1[b]:
            continue
        kh = G.known(ph, b)
        if len(kh) < 2:
            continue
        p1, p2 = int(kh[-2]), int(kh[-1])
        if (p1, p2) in used or p2 - p1 > 100 or H1["mh"][p2] >= H1["mh"][p1]:
            continue
        slope = (H1["mh"][p2] - H1["mh"][p1]) / (p2 - p1)
        line = lambda i: H1["mh"][p2] + slope * (i - p2)  # noqa: E731
        seg = np.arange(p2 + 1, b)
        if len(seg) and (H1["mc"][seg] > line(seg)).any():
            used.add((p1, p2))
            continue
        lv = line(b)
        if not (H1["mh"][b] >= lv - 0.1 * a1[b] and H1["mc"][b] < lv and b > p2 + 3):
            continue
        used.add((p1, p2))
        if touches == 3:
            if len(kh) < 3 or p1 - int(kh[-3]) > 100 or abs(H1["mh"][int(kh[-3])] - line(int(kh[-3]))) > 0.25 * a1[b]:
                continue
        m5 = int(H1["last"][b]) + 1
        if m5 >= len(X["t"]):
            continue
        if timing == "sessions":
            mm = int(TI.clock(X["t"])[0][m5])
            if not (120 <= mm < 300 or 480 <= mm < 720):
                continue
        if filt == "h4":
            t4 = int(np.searchsorted(H4["t"], H1["t"][b] + 3600, side="right")) - 2
            kq, kl = G.known(qh, t4), G.known(ql, t4)
            if len(kq) < 2 or len(kl) < 2 or not (H4["mh"][kq[-1]] < H4["mh"][kq[-2]] and H4["ml"][kl[-1]] < H4["ml"][kl[-2]]):
                continue
        else:
            pos = day_pos.get(int(h1_day[b]))
            i = None if pos is None else pos - 1                                      # last completed New York day
            if i is None or i < 55 or not (dclose[i] < dema[i] and dema[i] < dema[i - 5]):
                continue
        entry = X["bid_o"][m5]
        stop = max(H1["ask_h"][b], lv) + 0.25 * a1[b]
        risk = stop - entry
        if risk <= 1e-9 * abs(entry):
            continue
        if exit_mode == "tl":
            kl1 = G.known(pl, b)
            if len(kl1) < 2 or H1["ml"][kl1[-1]] <= H1["ml"][kl1[-2]]:
                continue
            q1, q2 = int(kl1[-2]), int(kl1[-1])
            target = H1["ml"][q2] + (H1["ml"][q2] - H1["ml"][q1]) / (q2 - q1) * (b + 1 - q2)
            if entry - target < risk:
                continue
        elif exit_mode == "2r":
            target = entry - 2 * risk
        else:
            target = None
        px = G.exit_short(X, m5, entry, stop, target, X["t"][m5] + 24 * 3600)
        out.append({"date": G.iso(X["t"][m5]), "R": (entry - px) / risk})
    return out


def bounce2_both(X, *a):
    return bounce2(X, *a) + bounce2(G.mirror(X), *a)


# ------------------------------------------------------------------ running
def run_config(idea, X, opt, ctx):
    if idea.startswith("I1"):
        return orb2(X, *opt, atr=ctx.get("atr"), e200=ctx.get("e200"))
    if idea.startswith("I2"):
        return fcr2(X, opt[0], opt[1], opt[2], ctx["atr_t"], ctx["atr_v"])
    if idea.startswith("I3"):
        return sweep3(X, *opt, ctx["atr"])
    return bounce2_both(X, *opt)


def context(idea, market, X):
    if idea.startswith("I2"):
        R5 = load(market, "M5")
        return {"atr_t": R5["t"], "atr_v": atr_m5(R5)}
    if idea.startswith("I4"):
        return {}
    _, _, _, mc = mids(X)
    return {"atr": atr_m5(X), "e200": O.ema(mc)}


def grid_task(args):
    idea, market = args
    X = load(market, "M1" if idea.startswith("I2") else "M5")
    ctx = context(idea, market, X)
    res = [(market, opt, run_config(idea, X, opt, ctx)) for opt in GRIDS[idea]["opts"]]
    print(f"   [{idea} / {market}: {len(res)} configs]", flush=True)
    return idea, res


def version_task(args):
    idea, market, opt, key = args
    raw = load(market, "M1" if idea.startswith("I2") else "M5")
    seed = 977 + sum(map(ord, market))
    X = raw if key == "net" else TI.widen(raw, 0.0) if key == "gross" else TI.widen(raw, 1.2) if key == "stress" else qflip(raw, seed + 31 * int(key[4:]))
    ctx = context(idea, market, X)
    if idea.startswith("I2"):
        ctx = context(idea, market, raw)                     # volatility level from the real M5 file in every version
    return idea, key, run_config(idea, X, opt, ctx)


def set_dirs(d):
    DIRS.update(d)


def mean_n(rows, a, b):
    x = [r["R"] for r in rows if a <= r["date"] < b]
    return (float(np.mean(x)) if x else float("nan")), len(x)


def main(xau, idx, fx, m1):
    DIRS.update(xau=xau, idx=idx, fx=fx, m1=m1)
    tasks = [(idea, m) for idea, g in GRIDS.items() for m in g["markets"]]
    with Pool(min(len(tasks), 8, os.cpu_count() or 2), initializer=set_dirs, initargs=(dict(xau=xau, idx=idx, fx=fx, m1=m1),)) as pool:
        grid = {}
        for idea, res in pool.map(grid_task, tasks):
            grid.setdefault(idea, []).extend(res)
        picks = {}
        print("\n######## WALK-FORWARD SELECTION (2016-2020 net R; I2 2019-2020) ########")
        for idea, res in grid.items():
            min_n = 40 if idea.startswith("I2") else 100
            rows = []
            for market, opt, tr in res:
                dm, dn = mean_n(tr, *DISC)
                hm, hn = mean_n(tr, "2021-01-01", "2025-10-01")
                lm, ln = mean_n(tr, "2025-12-10", "2026-12-11")
                rows.append((dm, dn, hm, hn, lm, ln, market, opt))
            ok = sorted([r for r in rows if r[1] >= min_n], key=lambda r: -r[0])
            print(f"\n   {idea}: {len(rows)} configs, {len(ok)} with >= {min_n} discovery trades")
            print("      rank  market       config                              | disc net (n)    | holdout net (n) | last 12 mo (n)")
            for i, r in enumerate(ok[:5]):
                print(f"      {i + 1:4d}  {r[6]:12s} {str(r[7]):36s}| {r[0]:+.3f} ({r[1]:4d}) | {r[2]:+.3f} ({r[3]:4d}) | {r[4]:+.3f} ({r[5]:3d})")
            hind = max([r for r in rows if r[3] >= 100], key=lambda r: r[2], default=None)
            if hind:
                print(f"      HINDSIGHT best holdout (not evidence): {hind[6]} {hind[7]} holdout {hind[2]:+.3f} ({hind[3]}), discovery {hind[0]:+.3f} ({hind[1]}), last 12 mo {hind[4]:+.3f} ({hind[5]})")
            pos = sum(1 for r in rows if r[3] >= 50 and r[2] > 0)
            print(f"      configs with holdout net > 0 (n >= 50): {pos} of {sum(1 for r in rows if r[3] >= 50)}")
            if ok:
                picks[idea] = (ok[0][6], ok[0][7])
        vt = [(idea, m, opt, key) for idea, (m, opt) in picks.items() for key in ["net", "gross", "stress"] + [f"null{k}" for k in range(SEEDS)]]
        ver = {}
        for idea, key, tr in pool.map(version_task, vt):
            ver.setdefault(idea, {})[key] = tr
    print("\n######## THE PICKS, TESTED (K=4) ########")
    print("   pick                                                        period     |     n | net R (se)      | +20% spr | gross-null      | win | avg win | trades/wk")
    summary = []
    for idea, (m, opt) in picks.items():
        res, keep = ver[idea], {}
        for plab, a, b in PER:
            w = {k: [r for r in v if a <= r["date"] < b] for k, v in res.items()}
            mm, se, n = T.stats(w["net"])
            nulls = [T.stats(w[f"null{k}"])[0] for k in range(SEEDS)]
            edge = T.stats(w["gross"])[0] - float(np.nanmean(nulls))
            z = edge / math.sqrt(se ** 2 + float(np.nanstd(nulls)) ** 2) if n > 1 else float("nan")
            x = np.array([r["R"] for r in w["net"]])
            keep[plab] = {"n": n, "net": mm, "stress": T.stats(w["stress"])[0], "edge": edge, "z": z}
            lab = f"{idea}: {m} {opt}"
            print(f"   {lab if plab == PER[0][0] else '':60s} {plab:10s} | {n:5d} | {mm:+.3f} ({se:.3f}) | {keep[plab]['stress']:+.3f} | {edge:+.3f} (z {z:+.1f}) | "
                  f"{100 * np.mean(x > 0) if n else 0:3.0f}% | {x[x > 0].mean() if (x > 0).any() else 0:+.2f} | {n / WEEKS[plab]:5.1f}", flush=True)
        summary.append((idea, m, opt, keep))
    print("\n######## VERDICT ########")
    for idea, m, opt, k in summary:
        real = k["2021-25"]["z"] > Z_NEEDED and k["2016-20"]["edge"] > 0 and k["2021-25"]["net"] > 0 and k["2021-25"]["stress"] > 0 and k["2021-25"]["n"] >= 100
        goal = k["2021-25"]["net"] >= 1.0 and k["2021-25"]["n"] >= 50
        print(f"   {idea}: pick {m} {opt} -> REAL EDGE {'YES' if real else 'NO'}, +1 R goal {'YES' if goal else 'NO'}; "
              f"holdout {k['2021-25']['net']:+.3f} (z {k['2021-25']['z']:+.1f}, n {k['2021-25']['n']}), last 12 mo {k['last 12 mo']['net']:+.3f} (n {k['last 12 mo']['n']})")


if __name__ == "__main__":
    main(*sys.argv[1:5])
