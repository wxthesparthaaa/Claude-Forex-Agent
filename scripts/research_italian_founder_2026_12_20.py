"""
Research, 2026-12-20 (user: two screen recordings, "review both videos to determine if it's possible to reverse engineer the trading strategies and complement it based on the
current knowledge"). Source: two short reels by one account (the 'italian_founder' reels: 'Can you make an ICT trading bot?' and 'Which strategy should I start with?').
PRE-REGISTERED before any number was computed.

WHAT THE VIDEOS SHOW (read off the on-screen rule cards; 'server time' = New York + 7 h, because the card says '15:55 New York' = '22:55 server'):
  S1 Internal Bar Strength, Nasdaq 100: at 15:55 New York, where is price in today's range (0 = low, 1 = high). Below 0.10: buy. Sell at a later 15:55 check above 0.5. No stop, no target.
     Claimed win 71%, PF 2.30, 11 of 11 years profitable, 2016-2026.
  S2 Turnaround Tuesday, DAX 40: Monday from 09:05 server time buy the first time price is under its 40-day average. Sell Tuesday 22:55 server. No stop, no target. 64%, PF 1.82, 10/11.
  S3 Range Breakout, USD/JPY: range 03:00-06:00 server time; buy stop at the high, sell stop at the low, the first fill cancels the other; stop on the other side of the range; out at 18:00. 44%, PF 1.21, 9/11.
  S4 Monday short, Nasdaq 100: Friday's high under Thursday's, Monday opens inside Friday's range: sell after the first 5 minutes. Stop 0.1x, target 1x the daily ATR(14). Out by the close. 24%, PF 1.52, 9/11.
  S5 ATR Candle Breakout, Gold: a 1-hour candle 2.5x the 200-bar ATR, closing in its outer 25%: enter its way. STOP AND EXIT NOT SHOWN. 17%, PF 1.24, 10/11.
  S6 Daily Range Breakout, USD/JPY: at 06:00 server, stop orders at the high and low of the last six hourly bars, out at 21:00. STOP NOT SHOWN. 48%, PF 1.19, 9/11.
  The video's four LOSERS (2021-26, PF < 1): gold order block + EMA 0.63, S&P fair-value gap after the opening range 0.88, Nasdaq support/resistance sweep 0.83, S&P Williams %R 0.56.

DECODING THE GAPS (reverse engineering from the claimed win rate and profit factor: avg win / avg loss = PF x (1 - w) / w):
  S5: 17% win, PF 1.24 -> 6.1 : a 1R stop and a ~6R target (or a trail that pays ~6R); S6: 48%, 1.19 -> 1.3 : stop about the size of the range, exit at the time stop;
  S3: 44%, 1.21 -> 1.5; S4: 24%, 1.52 -> 4.8 (below the 10 : 1 of 0.1x / 1x, so many winners are closed at the close before the target); S1: 71%, 2.30 -> 0.94; S2: 64%, 1.82 -> 1.0.
INTERPRETATION CHOICES (my reading; every one is a disclosed assumption):
  'Day' for S1 = the server day (00:00-22:55 server = 17:00 New York the day before to 15:55); the bar starting 15:50 NY is the last one in the range; trade at the open of the 15:55 bar.
  'x-day average' = mean of the previous x daily closes (server-day close, i.e. 17:00 NY); price test on the M5 mid close; buy at the next bar's ask open.
  S4: two readings: CASH (Friday / Thursday high and low = 09:30-15:55 NY session; Monday open = 09:30 NY; sell at the 09:35 bar's open; out at the 15:55 bar's close) and SERVER (days = server days; Monday open = the
      first bar of the server day; sell 5 minutes later; out at 22:55 server). ATR(14) = mean true range of the previous 14 days of the same kind. The primary spec is CASH.
  S5: 1-hour bars on the hour; the ATR(200) is the mean true range of the 200 bars BEFORE the candle; entry at the next M5 open; stop = the candle's far end; exit = 6R target (decoded above).
  S6: the 'last six hourly bars' before 06:00 server = 00:00-06:00 server; stop = the other side of the range (same as S3); out 21:00 server.
  Stop orders fill at the level (or the open when it gaps through); when both levels are touched inside one M5 bar the one closer to that bar's open fills first; stop checked first within a bar, also in the fill bar.
  R: stop-based trades: profit / initial risk. NO-STOP trades (S1, S2): profit / (1.5 x the 14-day daily ATR at entry) so that R is comparable (an assumption; the return in % is reported too).
  FINANCING: S1 and S2 hold overnight on index CFDs. Costs here are the real bid / ask only; the sensitivity line subtracts 0.02% per night held (an estimate of the CFD financing, not a measured value).

PART A (EXACT READING, K = 6): the six rules above, one market each as in the video (S1 NAS100, S2 DE30, S3 USD_JPY, S4 NAS100, S5 gold, S6 USD_JPY), M5 real bid / ask 2016-01 on.
PART B (COMPLEMENT WITH WHAT WE KNOW, K = 6 picks): a small grid per strategy from our own findings (index open/close structure, ATR-based stops, daily-trend filter, other US indices), the pick = the best
  2016-2020 net mean R with >= 60 discovery trades, then tested once. Grids: S1 {NAS100, SPX500, US30} x entry line {0.10, 0.20} x exit line {0.5, 0.7} x {no filter, close above 200-day mean} = 24; S2 {DE30, NAS100,
  SPX500, US30} x mean length {20, 40, 100} x {first time under the mean, every Monday} = 24; S3 and S6 {USD_JPY, gold} x stop {full range, half range} x target {none, 1R, 2R} x {no filter, with the 200-day trend} = 24 each;
  S4 {NAS100, SPX500, US30} x {CASH, SERVER} x stop {0.1, 0.25, 0.5 ATR} x target {1 ATR, none = close} x {the rule's filter, every Monday} = 72; S5 {gold, NAS100, USD_JPY} x threshold {2.0, 2.5} x stop {candle far end,
  candle midpoint} x exit {3R, 6R, trail 3 ATR(200), 24 bars} = 48.
FAMILY K = 12 (6 exact + 6 picks), alpha 0.05/12, z > 2.88. Periods: 2016-20 (discovery), 2021-01..2025-09 (holdout), 2025-10 on, last 12 months, and the full 2016-26 (the video's own window) for the comparison with the claim.
NULLS: S3, S4, S5, S6 (stops and targets): 10 sign-flip surrogates at zero spread rounded to the quote precision (the house null). S1, S2 (long-only, no stop, in a market that drifted up): sign-flip would flatter them, so the null is
  the SAME entry time and holding time on every other day (drift-matched): S1 = all days at 15:55 for the same number of trading days; S2 = every Monday at 09:05 server to Tuesday 22:55. Excess = gross R of each trade minus its matched value.
REAL EDGE = holdout gross-excess z > 2.88, discovery gross-excess > 0, holdout net > 0 also with +20% spread, n >= 60 (low-frequency rules). User's goal: holdout net mean R >= +1.0 (n >= 50). The claims (win rate, PF) are shown beside our numbers.
DISCLOSURE: the 'years profitable' claims come from the best of an unknown number of rules; the video's windows differ (winners 2016-26, losers 2021-26).
Run: venv/Scripts/python.exe scripts/research_italian_founder_2026_12_20.py <dir with the M5 files>
"""
import itertools
import math
import os
import sys
from datetime import datetime, timezone
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import research_video_ideas_completed_2026_12_11 as C  # noqa: E402

T, TI, G = C.T, C.TI, C.G
SEEDS, Z_NEEDED, MIN_N = 10, 2.88, 60
FIN = 0.0002                                                     # assumed index CFD financing per night held (fraction of price)
PER = (("2016-20", "2016-01-01", "2021-01-01"), ("2021-25", "2021-01-01", "2025-10-01"), ("2025-26", "2025-10-01", "2027-01-01"),
       ("last 12 mo", "2025-12-21", "2027-01-01"), ("full 2016-26", "2016-01-01", "2027-01-01"))
WEEKS = {"2016-20": 261, "2021-25": 247, "2025-26": 62, "last 12 mo": 52, "full 2016-26": 570}
CLAIMS = {"S1": (71, 2.30), "S2": (64, 1.82), "S3": (44, 1.21), "S4": (24, 1.52), "S5": (17, 1.24), "S6": (48, 1.19)}
DIR = {}
US = ("NAS100_USD", "SPX500_USD", "US30_USD")
TRENDS = ("none", "sma200")


def load(market):
    return TI.load_npz(os.path.join(DIR["m5"], f"{market}_M5.npz"))


# ------------------------------------------------------------------ calendar tables
class P:
    pass


def prep(X):
    p = P()
    p.X = X
    t = X["t"]
    nys = TI.clock(t)[3]
    sv = nys + 25200
    p.sday, p.smin = sv // 86400, (sv % 86400) // 60
    p.nymin, p.nyday = (nys % 86400) // 60, nys // 86400
    p.mo, p.mh, p.ml, p.mc = C.mids(X)
    ud, first = np.unique(p.sday, return_index=True)
    p.ud, p.first = ud, first
    p.ends = np.concatenate([first[1:], [len(t)]])
    nd = len(ud)
    p.dh = np.maximum.reduceat(p.mh, first)
    p.dl = np.minimum.reduceat(p.ml, first)
    p.dc = p.mc[p.ends - 1]
    p.wd = (ud + 3) % 7
    pc = np.concatenate([[p.dc[0]], p.dc[:-1]])
    tr = np.maximum(p.dh - p.dl, np.maximum(np.abs(p.dh - pc), np.abs(p.dl - pc)))
    p.atr = np.full(nd, np.nan)
    cs = np.concatenate([[0.0], np.cumsum(tr)])
    p.atr[14:] = (cs[14:-1] - cs[:-15]) / 14                        # mean true range of the 14 days before day d
    cc = np.concatenate([[0.0], np.cumsum(p.dc)])
    p.sma = lambda n: np.concatenate([np.full(n, np.nan), (cc[n:-1] - cc[:-n - 1]) / n])  # mean of the n closes before day d
    return p


def bar(p, di, minute, field="smin"):
    s, e = p.first[di], p.ends[di]
    w = np.flatnonzero(getattr(p, field)[s:e] == minute)
    return s + int(w[0]) if len(w) else None


def fin_cost(entry_px, nights):
    return FIN * nights * entry_px


# ------------------------------------------------------------------ S1 IBS
def s1_ibs(X, opt):
    lo_th, ex_th, trend = opt
    p = prep(X)
    sm200 = p.sma(200)
    t = X["t"]
    rows, pos = [], None
    valid = []                                                       # (di, mid open at 15:55)
    for di in range(len(p.ud)):
        if p.wd[di] >= 5 or not np.isfinite(p.atr[di]):
            continue
        k1, k2 = bar(p, di, 1370), bar(p, di, 1375)
        if k1 is None or k2 is None:
            continue
        s = p.first[di]
        H, L = p.mh[s:k1 + 1].max(), p.ml[s:k1 + 1].min()
        if H - L <= 0:
            continue
        ibs = (p.mc[k1] - L) / (H - L)
        valid.append((di, p.mo[k2], p.atr[di]))
        if pos is None:
            if ibs < lo_th and (trend == "none" or (di > 0 and p.dc[di - 1] > sm200[di])):
                pos = (len(valid) - 1, di, k2)
        elif ibs > ex_th or len(valid) - 1 - pos[0] >= 30:
            vi, d0, k0 = pos
            entry, px = X["ask_o"][k0], X["bid_o"][k2]
            risk = 1.5 * p.atr[d0]
            nights = p.ud[di] - p.ud[d0]
            rows.append({"date": C.iso(t[k0]), "R": (px - entry) / risk, "R_fin": (px - entry - fin_cost(entry, nights)) / risk,
                         "ret": (px - entry) / entry, "h": len(valid) - 1 - vi, "vi": vi})
            pos = None
    mid = np.array([v[1] for v in valid])
    at = np.array([v[2] for v in valid])
    cache = {}
    for r in rows:
        h = r["h"]
        if h not in cache:
            cache[h] = float(np.mean((mid[h:] - mid[:-h]) / (1.5 * at[:-h]))) if h > 0 and len(mid) > h else 0.0
        r["null"] = cache[h]
    return rows


# ------------------------------------------------------------------ S2 Turnaround Tuesday
def s2_tt(X, opt):
    n_ma, entry_mode = opt
    p = prep(X)
    sma = p.sma(n_ma)
    t = X["t"]
    rows, allm = [], []
    for di in range(len(p.ud) - 1):
        if p.wd[di] != 0 or not np.isfinite(p.atr[di]) or not np.isfinite(sma[di]):
            continue
        d2 = di + 1
        if p.wd[d2] != 1 or p.ud[d2] != p.ud[di] + 1:
            continue
        kx = bar(p, d2, 1375)
        if kx is None:
            continue
        s, e = p.first[di], p.ends[di]
        w = np.flatnonzero(p.smin[s:e] >= 545)
        if not len(w):
            continue
        k0 = s + int(w[0])
        risk = 1.5 * p.atr[di]
        allm.append((p.mo[kx] - p.mo[k0]) / risk)
        kb = None
        if entry_mode == "always":
            kb = k0
        else:
            for k in range(k0, e - 1):
                if p.mc[k] < sma[di]:
                    kb = k + 1
                    break
        if kb is None:
            continue
        entry, px = X["ask_o"][kb], X["bid_o"][kx]
        rows.append({"date": C.iso(t[kb]), "R": (px - entry) / risk, "R_fin": (px - entry - fin_cost(entry, 1)) / risk, "ret": (px - entry) / entry})
    nm = float(np.mean(allm)) if allm else 0.0
    for r in rows:
        r["null"] = nm
    return rows


# ------------------------------------------------------------------ S3 / S6 range breakouts
def range_breakout(X, opt):
    r0, r1, out_min, stop_f, tgt, trend = opt
    p = prep(X)
    sma200 = p.sma(200)
    t = X["t"]
    ao, bo, ah, bl, ahh = X["ask_o"], X["bid_o"], X["ask_h"], X["bid_l"], X["ask_l"]
    rows = []
    for di in range(len(p.ud)):
        if p.wd[di] >= 5:
            continue
        s, e = p.first[di], p.ends[di]
        sm = p.smin[s:e]
        rb = np.flatnonzero((sm >= r0) & (sm < r1))
        wb = np.flatnonzero((sm >= r1) & (sm < out_min))
        if len(rb) < 0.8 * ((r1 - r0) // 5) or len(wb) < 5:          # gold has a daily break; allow up to 20% missing range bars
            continue
        H, L = p.mh[s + rb].max(), p.ml[s + rb].min()
        width = H - L
        if width <= 0:
            continue
        last = s + int(wb[-1])
        fill = d = None
        for k in (s + wb).tolist():
            up, dn = ah[k] >= H, bl[k] <= L
            if up and dn:
                up = abs(ao[k] - H) <= abs(bo[k] - L)
                dn = not up
            if up:
                fill, d, entry = k, 1, max(H, ao[k])
                break
            if dn:
                fill, d, entry = k, -1, min(L, bo[k])
                break
        if fill is None:
            continue
        if trend == "sma200" and np.isfinite(sma200[di]) and (p.dc[di - 1] - sma200[di]) * d < 0:
            continue
        stop = entry - d * stop_f * width
        risk = (entry - stop) * d
        if risk <= 1e-9 * abs(entry):
            continue
        target = None if tgt is None else entry + d * tgt * risk
        px = C.walk(X, d, fill, entry, stop, target, last, True)
        rows.append({"date": C.iso(t[fill]), "R": (px - entry) * d / risk})
    return rows


# ------------------------------------------------------------------ S4 Monday short
def s4_monday(X, opt):
    reading, stop_atr, tgt_atr, filt = opt
    p = prep(X)
    t = X["t"]
    rows = []
    if reading == "server":
        days = [(di, p.first[di], bar(p, di, 1375)) for di in range(len(p.ud))]
        info = {}
        for di, s, kx in days:
            if kx is None or p.wd[di] >= 5:
                continue
            info[di] = dict(open=p.mo[s], high=p.dh[di], low=p.dl[di], entry_bar=s + 1, exit_bar=kx, atr=p.atr[di])
        keys = sorted(info)
    else:
        keys, info = [], {}
        nyd, uq = p.nyday, None
        uq, first = np.unique(nyd, return_index=True)
        ends = np.concatenate([first[1:], [len(nyd)]])
        pd_ = (uq + 3) % 7
        H, L, Cc = [], [], []
        for i, (s, e) in enumerate(zip(first.tolist(), ends.tolist())):
            w = np.flatnonzero((p.nymin[s:e] >= 570) & (p.nymin[s:e] <= 955))
            if pd_[i] >= 5 or len(w) < 60:
                H.append(np.nan)
                L.append(np.nan)
                Cc.append(np.nan)
                continue
            ks = s + w
            H.append(p.mh[ks].max())
            L.append(p.ml[ks].min())
            Cc.append(p.mc[ks[-1]])
        H, L, Cc = np.array(H), np.array(L), np.array(Cc)
        vi = np.flatnonzero(np.isfinite(H))                          # trading days only (weekend rows have no cash session)
        pcl = np.concatenate([[Cc[vi[0]]], Cc[vi][:-1]])
        trv = np.maximum(H[vi] - L[vi], np.maximum(np.abs(H[vi] - pcl), np.abs(L[vi] - pcl)))
        atr = np.full(len(uq), np.nan)
        for j in range(14, len(vi)):
            atr[vi[j]] = trv[j - 14:j].mean()                        # the 14 trading days before day j
        for i, (s, e) in enumerate(zip(first.tolist(), ends.tolist())):
            if not np.isfinite(H[i]):
                continue
            w = np.flatnonzero((p.nymin[s:e] >= 570) & (p.nymin[s:e] <= 955))
            ks = s + w
            k575 = np.flatnonzero(p.nymin[ks] == 575)
            if p.nymin[ks[0]] != 570 or not len(k575):
                continue
            info[i] = dict(open=p.mo[ks[0]], high=H[i], low=L[i], entry_bar=int(ks[k575[0]]), exit_bar=int(ks[-1]), atr=atr[i])
        keys = sorted(info)
        p.wd = pd_
    for ix, i in enumerate(keys):
        if p.wd[i] != 0 or ix < 2:
            continue
        i1, i2 = keys[ix - 1], keys[ix - 2]                          # the two previous trading days (Sunday rows are skipped)
        mon, fri, thu = info[i], info[i1], info[i2]
        if p.wd[i1] != 4 or p.wd[i2] != 3 or not np.isfinite(mon["atr"]):
            continue
        if filt == "spec" and not (fri["high"] < thu["high"] and fri["low"] <= mon["open"] <= fri["high"]):
            continue
        k, kx = mon["entry_bar"], mon["exit_bar"]
        if kx <= k:
            continue
        entry = X["bid_o"][k]
        stop = entry + stop_atr * mon["atr"]
        risk = stop - entry
        if risk <= 1e-9 * abs(entry):
            continue
        target = None if tgt_atr is None else entry - tgt_atr * mon["atr"]
        px = C.walk(X, -1, k, entry, stop, target, kx, True)
        rows.append({"date": C.iso(t[k]), "R": (entry - px) / risk})
    return rows


# ------------------------------------------------------------------ S5 ATR candle
def s5_atr_candle(X, opt):
    thr, stop_mode, exit_mode = opt
    H1 = G.agg(X, 3600)
    mh, ml, mc, mo = H1["mh"], H1["ml"], H1["mc"], H1["mo"]
    pc = np.concatenate([[mc[0]], mc[:-1]])
    tr = np.maximum(mh - ml, np.maximum(np.abs(mh - pc), np.abs(ml - pc)))
    cs = np.concatenate([[0.0], np.cumsum(tr)])
    atr = np.full(len(mc), np.nan)
    atr[200:] = (cs[200:-1] - cs[:-201]) / 200                      # mean true range of the 200 bars before bar b
    t = X["t"]
    n5 = len(t)
    rows, nxt_free = [], 0
    for b in range(200, len(mc) - 1):
        rng = mh[b] - ml[b]
        if not np.isfinite(atr[b]) or rng < thr * atr[b] or rng <= 0:
            continue
        pos = (mc[b] - ml[b]) / rng
        d = 1 if pos >= 0.75 else -1 if pos <= 0.25 else 0
        m5 = int(H1["last"][b]) + 1
        if d == 0 or m5 >= n5 - 1 or m5 < nxt_free:
            continue
        entry = X["ask_o"][m5] if d == 1 else X["bid_o"][m5]
        far, mid_ = (ml[b], (mh[b] + ml[b]) / 2) if d == 1 else (mh[b], (mh[b] + ml[b]) / 2)
        stop = far if stop_mode == "far" else mid_
        risk = (entry - stop) * d
        if risk <= 1e-9 * abs(entry):
            continue
        if exit_mode in ("tp3", "tp6"):
            target, tlim = entry + d * (3 if exit_mode == "tp3" else 6) * risk, t[m5] + 72 * 3600
        elif exit_mode == "trail":
            target, tlim = None, t[m5] + 72 * 3600
        else:
            target, tlim = None, t[m5] + 24 * 3600
        k, trail = m5, stop
        px = None
        while True:
            lo_hit = X["bid_l"][k] <= trail if d == 1 else X["ask_h"][k] >= trail
            if lo_hit:
                gap = X["bid_o"][k] if d == 1 else X["ask_o"][k]
                px = (min(trail, gap) if d == 1 else max(trail, gap)) if k > m5 else trail
                break
            if target is not None and ((d == 1 and X["bid_h"][k] >= target) or (d == -1 and X["ask_l"][k] <= target)):
                px = (max(target, X["bid_o"][k]) if d == 1 else min(target, X["ask_o"][k])) if k > m5 else target
                break
            if exit_mode == "trail":
                ext = (X["bid_h"][k] if d == 1 else X["ask_l"][k])
                trail = max(trail, ext - 3 * atr[b]) if d == 1 else min(trail, ext + 3 * atr[b])
            if k + 1 >= n5 or t[k + 1] >= tlim:
                px = X["bid_c"][k] if d == 1 else X["ask_c"][k]
                break
            k += 1
        nxt_free = k + 1
        rows.append({"date": C.iso(t[m5]), "R": (px - entry) * d / risk})
    return rows


FAMILIES = {
    "S1 IBS": dict(gen=s1_ibs, matched=True, markets=US, opts=list(itertools.product((0.10, 0.20), (0.5, 0.7), TRENDS)),
                   spec=("NAS100_USD", (0.10, 0.5, "none"))),
    "S2 Turnaround Tuesday": dict(gen=s2_tt, matched=True, markets=("DE30_EUR",) + US, opts=list(itertools.product((20, 40, 100), ("firstbelow", "always"))),
                                  spec=("DE30_EUR", (40, "firstbelow"))),
    "S3 Range Breakout": dict(gen=range_breakout, matched=False, markets=("USD_JPY", "XAU_USD"),
                              opts=[(180, 360, 1080, f, tg, tr) for f in (1.0, 0.5) for tg in (None, 1.0, 2.0) for tr in TRENDS],
                              spec=("USD_JPY", (180, 360, 1080, 1.0, None, "none"))),
    "S4 Monday short": dict(gen=s4_monday, matched=False, markets=US, opts=list(itertools.product(("cash", "server"), (0.1, 0.25, 0.5), (1.0, None), ("spec", "all"))),
                            spec=("NAS100_USD", ("cash", 0.1, 1.0, "spec"))),
    "S5 ATR Candle": dict(gen=s5_atr_candle, matched=False, markets=("XAU_USD", "NAS100_USD", "USD_JPY"),
                          opts=list(itertools.product((2.0, 2.5), ("far", "mid"), ("tp3", "tp6", "trail", "hold24"))), spec=("XAU_USD", (2.5, "far", "tp6"))),
    "S6 Daily Range Breakout": dict(gen=range_breakout, matched=False, markets=("USD_JPY", "XAU_USD"),
                                    opts=[(0, 360, 1260, f, tg, tr) for f in (1.0, 0.5) for tg in (None, 1.0, 2.0) for tr in TRENDS],
                                    spec=("USD_JPY", (0, 360, 1260, 1.0, None, "none"))),
}


# ------------------------------------------------------------------ running
def set_dir(d):
    DIR.update(d)


def mean_n(rows, a, b, key="R"):
    x = [r[key] for r in rows if a <= r["date"] < b]
    return (float(np.mean(x)) if x else float("nan")), len(x)


def grid_task(args):
    fam, market = args
    F = FAMILIES[fam]
    X = load(market)
    res = []
    for opt in F["opts"]:
        try:
            res.append((market, opt, F["gen"](X, opt)))
        except Exception as e:                                       # a bug must be visible, not silent
            print(f"   !! {fam} {market} {opt}: {type(e).__name__}: {e}", flush=True)
            res.append((market, opt, []))
    print(f"   [{fam} / {market}: {len(res)} configs]", flush=True)
    return fam, res


def version_task(args):
    fam, market, opt, key = args
    F = FAMILIES[fam]
    raw = load(market)
    if key == "net":
        X = raw
    elif key == "gross":
        X = TI.widen(raw, 0.0)
    elif key == "stress":
        X = TI.widen(raw, 1.2)
    else:
        X = C.qflip(raw, 977 + sum(map(ord, market)) + 31 * int(key[4:]))
    return fam, market, opt, key, F["gen"](X, opt)


def pf(x):
    w, l = x[x > 0].sum(), -x[x < 0].sum()
    return w / l if l > 0 else float("inf")


def main(m5dir):
    set_dir(dict(m5=m5dir))
    tasks = [(f, m) for f, F in FAMILIES.items() for m in F["markets"]]
    with Pool(min(len(tasks), 8, os.cpu_count() or 2), initializer=set_dir, initargs=(dict(m5=m5dir),)) as pool:
        grid = {}
        for fam, res in pool.map(grid_task, tasks):
            grid.setdefault(fam, []).extend(res)
        picks, specs = {}, {}
        print("\n######## WALK-FORWARD PICKS (2016-2020 net mean R, >= 60 discovery trades) ########")
        for fam, res in grid.items():
            rows = []
            for market, opt, tr in res:
                dm, dn = mean_n(tr, "2016-01-01", "2021-01-01")
                hm, hn = mean_n(tr, "2021-01-01", "2025-10-01")
                lm, ln = mean_n(tr, "2025-12-21", "2027-01-01")
                rows.append((dm, dn, hm, hn, lm, ln, market, opt))
            ok = sorted([r for r in rows if r[1] >= MIN_N and r[0] == r[0]], key=lambda r: -r[0])
            print(f"\n   {fam}: {len(rows)} configs, {len(ok)} with >= {MIN_N} discovery trades")
            print("      rank  market       config                                          | disc net (n)   | holdout net (n) | last 12 mo (n)")
            for i, r in enumerate(ok[:4]):
                print(f"      {i + 1:4d}  {r[6]:12s} {str(r[7]):46s}| {r[0]:+.3f} ({r[1]:4d}) | {r[2]:+.3f} ({r[3]:4d}) | {r[4]:+.3f} ({r[5]:3d})")
            hind = max([r for r in rows if r[3] >= 50 and r[2] == r[2]], key=lambda r: r[2], default=None)
            if hind:
                print(f"      HINDSIGHT best holdout (not evidence): {hind[6]} {hind[7]} holdout {hind[2]:+.3f} ({hind[3]}), discovery {hind[0]:+.3f} ({hind[1]}), last 12 mo {hind[4]:+.3f} ({hind[5]})")
            print(f"      configs with holdout net > 0 (n >= 50): {sum(1 for r in rows if r[3] >= 50 and r[2] > 0)} of {sum(1 for r in rows if r[3] >= 50)}")
            if ok:
                picks[fam] = (ok[0][6], ok[0][7])
            specs[fam] = FAMILIES[fam]["spec"]
        jobs = []
        for tag, sel in (("A", specs), ("B", picks)):
            for fam, (m, opt) in sel.items():
                keys = ["net", "gross", "stress"] + ([] if FAMILIES[fam]["matched"] else [f"null{k}" for k in range(SEEDS)])
                jobs += [(fam, m, opt, k) for k in keys]
        jobs = list({j: None for j in jobs})                         # a pick equal to the exact reading runs once
        ver = {}
        for fam, m, opt, key, tr in pool.map(version_task, jobs):
            ver[(fam, m, opt, key)] = tr
    summary = []
    for tag, sel in (("A", specs), ("B", picks)):
        print(f"\n######## PART {tag}: {'EXACT READING OF THE VIDEO' if tag == 'A' else 'THE 2016-20 PICKS (COMPLEMENTED)'} (K=12) ########")
        print("   rule                                                              period       |     n | net R (se)      | +20% spr | gross excess     | win | PF   | avg win/loss | trades/wk | fin.-adj. net")
        for fam, (m, opt) in sel.items():
            F = FAMILIES[fam]
            res = {k: ver[(fam, m, opt, k)] for k in ["net", "gross", "stress"] + ([] if F["matched"] else [f"null{j}" for j in range(SEEDS)])}
            keep = {}
            for plab, a, b in PER:
                w = {k: [r for r in v if a <= r["date"] < b] for k, v in res.items()}
                mm, se, n = T.stats(w["net"])
                x = np.array([r["R"] for r in w["net"]])
                if F["matched"]:
                    exc = [{"date": r["date"], "R": r["R"] - r["null"]} for r in w["gross"]]
                    em, ese, _ = T.stats(exc)
                    edge, z = em, (em / ese if n > 1 and ese == ese and ese > 0 else float("nan"))
                    fin = T.stats([{"date": r["date"], "R": r["R_fin"]} for r in w["net"]])[0]
                else:
                    nulls = [T.stats(w[f"null{j}"])[0] for j in range(SEEDS)]
                    edge = T.stats(w["gross"])[0] - float(np.nanmean(nulls))
                    z = edge / math.sqrt(se ** 2 + float(np.nanstd(nulls)) ** 2) if n > 1 else float("nan")
                    fin = float("nan")
                keep[plab] = dict(n=n, net=mm, stress=T.stats(w["stress"])[0], edge=edge, z=z)
                lab = f"{fam}: {m} {opt}"
                aw = (x[x > 0].mean() / abs(x[x < 0].mean())) if (x > 0).any() and (x < 0).any() else float("nan")
                print(f"   {lab[:66]:66s} {plab:12s} | {n:5d} | {mm:+.3f} ({se:.3f}) | {keep[plab]['stress']:+.3f} | {edge:+.3f} (z {z:+.1f}) | {100 * np.mean(x > 0) if n else 0:3.0f}% | "
                      f"{pf(x) if n else float('nan'):4.2f} | {aw:5.2f}        | {n / WEEKS[plab]:5.2f}     | {fin:+.3f}", flush=True)
            cw, cp = CLAIMS[fam[:2]]
            print(f"   {'':66s} claim in the video: win {cw}%, PF {cp:.2f}")
            summary.append((tag, fam, m, opt, keep))
    print("\n######## VERDICT (K=12, z > 2.88) ########")
    for tag, fam, m, opt, k in summary:
        h = k["2021-25"]
        real = h["z"] == h["z"] and h["z"] > Z_NEEDED and k["2016-20"]["edge"] > 0 and h["net"] > 0 and h["stress"] > 0 and h["n"] >= MIN_N
        goal = h["net"] >= 1.0 and h["n"] >= 50
        print(f"   {tag} {fam}: {m} {opt} -> REAL EDGE {'YES' if real else 'NO'}, +1 R goal {'YES' if goal else 'NO'}; holdout {h['net']:+.3f} (z {h['z']:+.1f}, n {h['n']}), "
              f"last 12 mo {k['last 12 mo']['net']:+.3f} (n {k['last 12 mo']['n']}), full {k['full 2016-26']['net']:+.3f} (n {k['full 2016-26']['n']})")


if __name__ == "__main__":
    main(sys.argv[1])
