"""
Research, 2026-12-07. PRE-REGISTERED: written before any result of these rules was seen.

QUESTION (user, 2026-12-07): take the trade set-ups that well-known forex / short-term traders describe in interviews, podcasts, videos and their own books, reverse-engineer them into mechanical rules and, with the set-ups and
indicators already studied here, decide whether any of them has a GROSS edge (an edge before costs).
HOW FAITHFUL THIS CAN BE: interviews are mostly discretionary. The rules below come from secondary write-ups of each trader's published set-ups (searched 2026-12-07); where sources disagree or say nothing, ONE choice was fixed here.
A null says nothing about a trader's discretion, order-flow reading or news judgement - only about the mechanical skeleton.
ALREADY RULED OUT HERE, so not repeated: Turtle Soup on daily bars, Oops gap reversal, round numbers / double zeros, pivot fade, opening-range breakouts (incl. Hougaard), Asian-range sweep / London fakeout, ICT FVG and order
block, S/R + engulfing / pin bar, scheduled-news continuation and fade, MACD / Supertrend / RSI-divergence recipes, Bollinger squeeze and fade, Donchian, NR7 breakout.

PART A - stand-alone set-ups, each on two groups: FX (EUR/GBP/AUD/NZD_USD, USD_JPY/CAD/CHF, EUR_JPY, GBP_JPY; M15) and IDX (SPX500, NAS100, US30; M5 aggregated to M15). Day = 17:00-17:00 New York for FX, the 09:30-16:00 cash session
for IDX. Intraday entry window FX 08:00 London - 12:00 New York, forced exit 16:45 New York; IDX 09:30-15:00, forced exit 16:00. D-ATR = 14-day average true range, ATR = 14-bar M15 ATR.
 PINBALL  (L. Raschke, Momentum Pinball) RSI(3) of the 1-day close change on the PRIOR day < 30 -> buy stop at today's first-hour high (FX: 08:00-09:00 London), stop at the first-hour low, exit at the day's end; > 70 mirrored.
 8020     (Raschke, 80-20) prior day opened in the top 20% and closed in the bottom 20% of its range; today price trades >= 0.1 D-ATR below the prior low -> buy stop back at the prior low, stop at today's low, day trade; mirrored.
 HG-H1, HG-H4 (Raschke, Holy Grail) ADX(14) > 30, higher than 10 bars ago, +DI > -DI, first bar whose low touches the EMA20 -> buy stop at that bar's high (3 bars), stop at its low, target the highest high of the previous 20 bars,
          time stop 40 bars; mirrored.
 INSIDE2  (K. Lien) two inside days in a row -> next day stop orders 10 pips (IDX 0.1 D-ATR) beyond the last inside day's high and low, stop = the other level, reverse once if stopped, target 2R, at most 5 days.
 FAKEY-D, FAKEY-H4 (N. Fuller) inside bar, then a bar that breaks the inside bar's high but closes back below it (and holds the mother bar's low) -> sell next open, stop above that bar, target 2R, at most 5 bars; mirrored.
 PD-SWEEP (common YouTube / podcast 'liquidity sweep') first bar of the day trading >= 0.05 D-ATR above the previous day's high and closing back below it -> sell, stop above the day's high, target 2R, day trade; mirrored.
 PD-BREAK (the opposite reading) first close above the previous day's high -> buy, stop 1.5 ATR, no target, exit at the day's end; mirrored.
 VA-80    (market profile '80% rule') the day opens above the previous day's value area (70% of tick volume) and then closes two consecutive 30-minute blocks inside it -> sell toward the value-area low, stop above the day's high; mirrored.
 VA-FAIL  (F. Valentini, mean-reversion model, without order flow) price trades >= 0.05 D-ATR above the previous value area and closes back inside -> sell toward the point of control, stop above the day's high; mirrored.
 VA-RETEST (Valentini / Dalton trend model, without order flow) first close above the value area, then within 8 bars a retest of its edge that closes above it -> buy, stop 1 ATR under the edge, target 2R; mirrored.
 DBB-D    (Lien, double Bollinger bands) daily close crosses above SMA20 + 1 sd -> buy next open, 2 D-ATR stop, exit after the first daily close back inside +1 sd (at most 40 days); mirrored.
 NEWSFAIL (B. Donnelly, 'a move on news that fails'; FX only) the 08:30 or 10:00 New York bar moves >= 2.5 x its usual size and within 4 bars price closes back past that bar's open -> trade the reversal, stop beyond the spike, day trade.
Minimum risk 0.5 ATR (M15) for intraday rules, 0.25 x timeframe ATR for the others. One position per set-up per instrument.

PART B - their ideas as FILTERS on the live RSI trades (M5, SPX500 / NAS100 / US30; BRK = 70/30 whole session, OPEN = 75/25 first 30 minutes; the live exits unchanged). Judged on kept MINUS removed trades:
 BALANCE price already beyond the previous session's value area in the trade's direction ('out of balance' trend model) | PDX beyond the previous session's high / low | ADX ADX(14, M5) > 30 | NARROW previous session was an inside day or
 the narrowest of 4 | PINB the prior day's pinball reading agrees (< 30 long, > 70 short) | NOFAIL no failed break of the previous high / low in the trade's direction earlier today.

DATA: OANDA real bid/ask 2016 .. 2026-12-04. Discovery 2016-2020, HOLDOUT 2021-01..2025-09 (halves split 2023-06-01), FRESH 2025-10 on. Exits: engine v2 conventions (gap-aware stops; in an entry-by-stop bar the stop counts first and
the target only if the bar CLOSES beyond it).
FAMILY: K = 27 Part A cells + 12 Part B cells = 39, alpha = 0.05 / 39 = 0.00128 one-sided (z 3.02).
NULL for Part A: the SAME rule at zero spread on 10 'sign-flip' surrogates of each instrument (every real bar mirrored up/down at random: same timestamps, volatility, bar shapes and volume, no direction). A cell's gross result is
judged as (real gross - surrogate gross), because stop / target / entry-order conventions bias the raw mean.
DECISION, Part A:  GROSS EDGE = holdout (real gross - null) > 0 with p < alpha, discovery (real - null) > 0, holdout gross long and short each above their null, >= 100 holdout trades.
  SHIP = GROSS EDGE and holdout NET > 0 with p < alpha, both holdout halves net > 0, fresh net > 0, +20% spread > 0, orders activated one bar late > 0. 'LEAD' (listed, not a pass) = real - null > 0 in discovery, holdout and fresh
  with holdout p < 0.05.
DECISION, Part B:  PASS = holdout gross kept - removed > 0 with z >= 3.02, same sign in discovery and fresh, >= 100 kept holdout trades, and kept net > 0 in the holdout.
SELF-TESTS before anything is read: (1) no look-ahead: every rule's signals on data cut at a point equal the full-data signals before it; (2) random entries on real zero-spread data average about 0 R; (3) a peeking rule is strongly positive.
DISCLOSURE: the RSI base rules were chosen on these periods already; Part B filters were not looked at. Nothing here changes the live bot.
Run: venv/Scripts/python.exe scripts/research_trader_interviews_2026_12_07.py <fx dir 2016-2020> <fx dir 2020-11..> <index M5 dir>
"""
import math
import os
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import engine_exits as ENG  # noqa: E402
import research_rsi_open_improve_2026_11_27 as IM  # noqa: E402

S, RB, E = IM.S, IM.RB, IM.E
FX = ["EUR_USD", "GBP_USD", "USD_JPY", "AUD_USD", "USD_CAD", "USD_CHF", "NZD_USD", "EUR_JPY", "GBP_JPY"]
IDX = ["SPX500_USD", "NAS100_USD", "US30_USD"]
DISC, HOLD, HALF, FRESH = ("2016-01-01", "2021-01-01"), ("2021-01-01", "2025-10-01"), "2023-06-01", ("2025-10-01", "2027-01-01")
SETUPS = ["PINBALL", "8020", "HG-H1", "HG-H4", "INSIDE2", "FAKEY-D", "FAKEY-H4", "PD-SWEEP", "PD-BREAK", "VA-80", "VA-FAIL", "VA-RETEST", "DBB-D", "NEWSFAIL"]
FILTERS = ["BALANCE", "PDX", "ADX", "NARROW", "PINB", "NOFAIL"]
K_CELLS = 39
ALPHA, Z_NEEDED = 0.05 / K_CELLS, 3.02
SEEDS = 10
KEYS = tuple(f"{s}_{k}" for s in ("bid", "ask") for k in "ohlc")
NY, LON = ZoneInfo("America/New_York"), ZoneInfo("Europe/London")


# ------------------------------------------------------------------ data
def load_npz(path):
    z = np.load(path)
    return {k: (z[k].astype(np.int64) if k == "t" else z[k].astype(float)) for k in z.files}


def load_fx(dirs, pair):
    parts = [load_npz(os.path.join(d, f"{pair}_M15.npz")) for d in dirs]
    t = np.concatenate([p["t"] for p in parts])
    _, idx = np.unique(t, return_index=True)
    return {k: np.concatenate([p[k] for p in parts])[idx] for k in parts[0]}


def to_m15(raw):
    g = raw["t"] // 900
    first = np.concatenate([[0], np.flatnonzero(np.diff(g)) + 1])
    last = np.concatenate([first[1:] - 1, [len(g) - 1]])
    out = {"t": g[first] * 900, "vol": np.add.reduceat(raw["vol"], first)}
    for s in ("bid", "ask"):
        out[f"{s}_o"], out[f"{s}_c"] = raw[f"{s}_o"][first], raw[f"{s}_c"][last]
        out[f"{s}_h"], out[f"{s}_l"] = np.maximum.reduceat(raw[f"{s}_h"], first), np.minimum.reduceat(raw[f"{s}_l"], first)
    return out


def widen(raw, f):
    out = {"t": raw["t"], "vol": raw["vol"]}
    for k in "ohlc":
        mid, half = (raw["ask_" + k] + raw["bid_" + k]) / 2, (raw["ask_" + k] - raw["bid_" + k]) / 2 * f
        out["bid_" + k], out["ask_" + k] = mid - half, mid + half
    return out


def flip(raw, seed):
    """sign-flip surrogate at zero spread: each bar (relative to the previous close) is mirrored with probability 1/2."""
    o, h, l, c = ((raw["bid_" + k] + raw["ask_" + k]) / 2 for k in "ohlc")
    pc = np.concatenate([[o[0]], c[:-1]])
    ro, rh, rl, rc = (np.log(x / pc) for x in (o, h, l, c))
    up = np.random.default_rng(seed).random(len(o)) < 0.5
    no, nc = np.where(up, ro, -ro), np.where(up, rc, -rc)
    nh, nl = np.where(up, rh, -rl), np.where(up, rl, -rh)
    close = o[0] * np.exp(np.cumsum(nc))
    prev = np.concatenate([[o[0]], close[:-1]])
    vals = {"o": prev * np.exp(no), "h": prev * np.exp(nh), "l": prev * np.exp(nl), "c": close}
    out = {"t": raw["t"], "vol": raw["vol"]}
    for k in "ohlc":
        out["bid_" + k] = out["ask_" + k] = vals[k]
    return out


_CLOCK = {}


def clock(t):
    """(New York minute of day, New York date ordinal, London minute of day) per bar; cached on the timestamp array."""
    key = (len(t), int(t[0]), int(t[-1]))
    if key not in _CLOCK:
        hours = t // 3600
        uh, inv = np.unique(hours, return_inverse=True)
        off_ny = np.array([datetime.fromtimestamp(int(h) * 3600, NY).utcoffset().total_seconds() for h in uh], dtype=np.int64)[inv]
        off_ld = np.array([datetime.fromtimestamp(int(h) * 3600, LON).utcoffset().total_seconds() for h in uh], dtype=np.int64)[inv]
        ny, ld = t + off_ny, t + off_ld
        _CLOCK[key] = ((ny % 86400) // 60, ny // 86400, (ld % 86400) // 60, ny)
    return _CLOCK[key]


# ------------------------------------------------------------------ indicators
def sma_atr(h, l, c, n=14):
    pc = np.concatenate([[c[0]], c[:-1]])
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    out = np.full(len(c), np.nan)
    if len(c) >= n:
        cs = np.cumsum(np.concatenate([[0.0], tr]))
        out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


def ema(x, n):
    a = 2.0 / (n + 1)
    out = np.empty(len(x))
    v = float(x[0])
    for i, y in enumerate(x.tolist()):
        v += a * (y - v)
        out[i] = v
    return out


def adx(h, l, c, n=14):
    """Wilder ADX, +DI, -DI."""
    m = len(c)
    ax, pdi, mdi = np.full(m, np.nan), np.full(m, np.nan), np.full(m, np.nan)
    hh, ll, cc = h.tolist(), l.tolist(), c.tolist()
    st = sp = sm = 0.0
    dxs, a = [], None
    for i in range(1, m):
        up, dn = hh[i] - hh[i - 1], ll[i - 1] - ll[i]
        p = up if (up > dn and up > 0) else 0.0
        q = dn if (dn > up and dn > 0) else 0.0
        tr = max(hh[i] - ll[i], abs(hh[i] - cc[i - 1]), abs(ll[i] - cc[i - 1]))
        if i <= n:
            st, sp, sm = st + tr, sp + p, sm + q
            if i < n:
                continue
        else:
            st, sp, sm = st - st / n + tr, sp - sp / n + p, sm - sm / n + q
        if st <= 0:
            continue
        pdi[i], mdi[i] = 100 * sp / st, 100 * sm / st
        tot = pdi[i] + mdi[i]
        dx = 100 * abs(pdi[i] - mdi[i]) / tot if tot > 0 else 0.0
        if a is None:
            dxs.append(dx)
            if len(dxs) == n:
                a = sum(dxs) / n
                ax[i] = a
        else:
            a = (a * (n - 1) + dx) / n
            ax[i] = a
    return ax, pdi, mdi


def value_area(h, l, vol, bins=60):
    """(VAL, POC, VAH) from bar ranges: each bar's tick volume spread evenly over the price bins it covers; 70% around the largest bin."""
    lo, hi = float(l.min()), float(h.max())
    if not hi > lo:
        return None
    w = (hi - lo) / bins
    a = np.minimum(((l - lo) / w).astype(int), bins - 1)
    b = np.minimum(((h - lo) / w).astype(int), bins - 1)
    diff = np.zeros(bins + 1)
    share = np.maximum(vol, 1.0) / (b - a + 1)
    np.add.at(diff, a, share)
    np.add.at(diff, b + 1, -share)
    prof = np.cumsum(diff[:bins])
    poc = int(np.argmax(prof))
    i = j = poc
    acc, need = prof[poc], 0.7 * prof.sum()
    while acc < need and (i > 0 or j < bins - 1):
        below = prof[i - 1] if i > 0 else -1.0
        above = prof[j + 1] if j < bins - 1 else -1.0
        if above >= below:
            j += 1
            acc += prof[j]
        else:
            i -= 1
            acc += prof[i]
    return lo + i * w, lo + (poc + 0.5) * w, lo + (j + 1) * w


# ------------------------------------------------------------------ bar sets
class Bars:
    def __init__(self, raw, name, group):
        self.name, self.group = name, group
        self.raw, self.t = raw, raw["t"]
        self.o, self.h, self.l, self.c = ((raw["bid_" + k] + raw["ask_" + k]) / 2 for k in "ohlc")
        self.vol = raw["vol"]
        self.n = len(self.t)
        self.ny_min, ny_day, self.ld_min, ny_secs = clock(self.t)
        self.atr = sma_atr(self.h, self.l, self.c)
        self.pip = 0.01 if name.endswith("JPY") else 0.0001
        if group == "FX":
            key = (ny_secs + 7 * 3600) // 86400
            sel = np.ones(self.n, bool)
            need = 60
        else:
            key = ny_day
            sel = (self.ny_min >= 570) & (self.ny_min < 960)
            need = 20
        idx = np.flatnonzero(sel)
        segs = np.split(idx, np.flatnonzero(np.diff(key[idx])) + 1)
        self.days = [s for s in segs if len(s) >= need]
        self.dO = np.array([self.o[s[0]] for s in self.days])
        self.dH = np.array([self.h[s].max() for s in self.days])
        self.dL = np.array([self.l[s].min() for s in self.days])
        self.dC = np.array([self.c[s[-1]] for s in self.days])
        self.dlast = np.array([s[-1] for s in self.days])
        self.datr = sma_atr(self.dH, self.dL, self.dC)
        self._va = {}

    def va(self, d):
        if d not in self._va:
            s = self.days[d]
            self._va[d] = value_area(self.h[s], self.l[s], self.vol[s])
        return self._va[d]

    def window(self, d):
        """(entry-window bar indices, forced-exit bar index) of day d."""
        s = self.days[d]
        m = self.ny_min[s]
        if self.group == "FX":
            w = s[(self.ld_min[s] >= 480) & (m >= 120) & (m < 720)]
            e = s[(m >= 120) & (m <= 990)]
        else:
            w = s[(m >= 570) & (m < 900)]
            e = s
        if len(w) == 0 or len(e) == 0:
            return w, -1
        return w, int(e[-1])

    def htf(self, kind):
        """(O, H, L, C, last base index) of H1 or H4 bars (H4 anchored on 17:00 New York)."""
        _, _, _, ny_secs = clock(self.t)
        key = self.t // 3600 if kind == "H1" else (ny_secs + 7 * 3600) // (4 * 3600)
        first = np.concatenate([[0], np.flatnonzero(np.diff(key)) + 1])
        last = np.concatenate([first[1:] - 1, [self.n - 1]])
        return self.o[first], np.maximum.reduceat(self.h, first), np.minimum.reduceat(self.l, first), self.c[last], last


# ------------------------------------------------------------------ signals
def sg(i, d, stop, end, minrisk, kind="mkt", level=None, expire=None, tgt=None, tgt_r=None, dayext=None, level2=None):
    return {"i": int(i), "d": int(d), "stop": stop, "end": int(end), "minrisk": float(minrisk), "kind": kind, "level": level, "expire": expire, "tgt": tgt, "tgt_r": tgt_r, "dayext": dayext, "level2": level2}


def gen_intraday(B, name):
    out = []
    lbr = None
    if name == "PINBALL":
        roc = np.concatenate([[0.0], np.diff(B.dC)])
        lbr = RB.rsi_arr(roc, 3)
    if name == "NEWSFAIL":
        return gen_newsfail(B)
    for d in range(15, len(B.days)):
        p = d - 1
        datr = B.datr[p]
        if not datr == datr:
            continue
        w, end = B.window(d)
        if len(w) == 0 or end < 0:
            continue
        day = B.days[d]
        first = int(day[0])
        PDH, PDL = B.dH[p], B.dL[p]
        if name == "PINBALL":
            x = lbr[p]
            if not (x < 30 or x > 70):
                continue
            side = 1 if x < 30 else -1
            lm = B.ld_min[day] if B.group == "FX" else B.ny_min[day]
            a, b = (480, 540) if B.group == "FX" else (570, 630)
            fh = day[(lm >= a) & (lm < b) & ((B.ny_min[day] >= 120) & (B.ny_min[day] < 720))]
            if len(fh) < 4:
                continue
            i = int(fh[-1])
            if i >= end:
                continue
            hi, lo = float(B.h[fh].max()), float(B.l[fh].min())
            out.append(sg(i, side, lo if side == 1 else hi, end, 0.5 * B.atr[i], kind="stop", level=hi if side == 1 else lo, expire=int(w[-1])))
        elif name == "8020":
            rng = B.dH[p] - B.dL[p]
            if rng <= 0:
                continue
            po, pc = (B.dO[p] - B.dL[p]) / rng, (B.dC[p] - B.dL[p]) / rng
            if po >= 0.8 and pc <= 0.2:
                side = 1
            elif po <= 0.2 and pc >= 0.8:
                side = -1
            else:
                continue
            for q in w:
                if (side == 1 and B.l[q] <= PDL - 0.1 * datr) or (side == -1 and B.h[q] >= PDH + 0.1 * datr):
                    if q < end:
                        out.append(sg(q, side, None, end, 0.5 * B.atr[q], kind="stop", level=PDL if side == 1 else PDH, expire=int(w[-1]), dayext=first))
                    break
        elif name in ("PD-SWEEP", "PD-BREAK"):
            done = {1: False, -1: False}
            for q in w:
                if q >= end or q == 0 or not B.atr[q] == B.atr[q]:
                    continue
                for side in (1, -1):
                    if done[side]:
                        continue
                    if name == "PD-SWEEP":
                        hit = (side == -1 and B.h[q] >= PDH + 0.05 * datr and B.c[q] < PDH) or (side == 1 and B.l[q] <= PDL - 0.05 * datr and B.c[q] > PDL)
                        if hit:
                            ext = B.l[first:q + 1].min() if side == 1 else B.h[first:q + 1].max()
                            out.append(sg(q, side, float(ext - side * 0.1 * B.atr[q]), end, 0.5 * B.atr[q], tgt_r=2.0))
                            done[side] = True
                    else:
                        hit = (side == 1 and B.c[q] > PDH and B.c[q - 1] <= PDH) or (side == -1 and B.c[q] < PDL and B.c[q - 1] >= PDL)
                        if hit:
                            out.append(sg(q, side, ("atr", float(1.5 * B.atr[q])), end, 0.5 * B.atr[q]))
                            done[side] = True
        else:
            va = B.va(p)
            if va is None:
                continue
            val, poc, vah = va
            if name == "VA-80":
                start = float(B.o[w[0]])
                if start > vah:
                    side = -1
                elif start < val:
                    side = 1
                else:
                    continue
                inside = 0
                for q in w:
                    if B.ny_min[q] % 30 != 15:                                # only the bar that closes a 30-minute block
                        continue
                    inside = inside + 1 if val <= B.c[q] <= vah else 0
                    if inside >= 2:
                        if q < end:
                            ext = B.l[first:q + 1].min() if side == 1 else B.h[first:q + 1].max()
                            out.append(sg(q, side, float(ext - side * 0.1 * B.atr[q]), end, 0.5 * B.atr[q], tgt=float(vah if side == 1 else val)))
                        break
            elif name == "VA-FAIL":
                done, been = {1: False, -1: False}, {1: False, -1: False}
                for q in w:
                    been[-1] = been[-1] or B.h[q] >= vah + 0.05 * datr
                    been[1] = been[1] or B.l[q] <= val - 0.05 * datr
                    if q >= end:
                        continue
                    for side in (1, -1):
                        if been[side] and not done[side] and ((side == -1 and B.c[q] < vah) or (side == 1 and B.c[q] > val)) and val <= B.c[q] <= vah:
                            ext = B.l[first:q + 1].min() if side == 1 else B.h[first:q + 1].max()
                            out.append(sg(q, side, float(ext - side * 0.1 * B.atr[q]), end, 0.5 * B.atr[q], tgt=float(poc)))
                            done[side] = True
            elif name == "VA-RETEST":
                broke, done = {1: None, -1: None}, {1: False, -1: False}
                for q in w:
                    if q == 0:
                        continue
                    for side in (1, -1):
                        edge = vah if side == 1 else val
                        if done[side]:
                            continue
                        if broke[side] is None:
                            if (B.c[q] - edge) * side > 0 and (B.c[q - 1] - edge) * side <= 0:
                                broke[side] = q
                            continue
                        if q - broke[side] > 8:
                            done[side] = True
                            continue
                        touch = B.l[q] <= edge + 0.1 * B.atr[q] if side == 1 else B.h[q] >= edge - 0.1 * B.atr[q]
                        if touch and (B.c[q] - edge) * side > 0 and q < end:
                            out.append(sg(q, side, float(edge - side * 1.0 * B.atr[q]), end, 0.5 * B.atr[q], tgt_r=2.0))
                            done[side] = True
    out.sort(key=lambda s: s["i"])
    return out


def gen_newsfail(B):
    out = []
    absmove = np.abs(B.c - B.o)
    hist = {510: [], 600: []}
    dayend = {}
    for d in range(len(B.days)):
        _, end = B.window(d)
        for q in B.days[d]:
            dayend[int(q)] = end
    for i in np.flatnonzero((B.ny_min == 510) | (B.ny_min == 600)):
        i = int(i)
        slot = int(B.ny_min[i])
        h = hist[slot]
        usual = float(np.median(h[-60:])) if len(h) >= 30 else None
        h.append(float(absmove[i]))
        end = dayend.get(i, -1)
        if usual is None or usual <= 0 or end < 0 or absmove[i] < 2.5 * usual:
            continue
        m = 1 if B.c[i] > B.o[i] else -1
        for q in range(i + 1, min(i + 5, end)):
            if (B.c[q] - B.o[i]) * m < 0:
                ext = B.h[i:q + 1].max() if m == 1 else B.l[i:q + 1].min()
                out.append(sg(q, -m, float(ext + m * 0.1 * B.atr[q]), end, 0.5 * B.atr[q]))
                break
    out.sort(key=lambda s: s["i"])
    return out


def gen_swing(B, name):
    out = []
    N = B.n
    if name == "INSIDE2":
        H, L = B.dH, B.dL
        for p in range(15, len(B.days) - 1):
            if not (H[p] <= H[p - 1] and L[p] >= L[p - 1] and H[p - 1] <= H[p - 2] and L[p - 1] >= L[p - 2] and B.datr[p] == B.datr[p]):
                continue
            buf = 10 * B.pip if B.group == "FX" else 0.1 * B.datr[p]
            i = int(B.dlast[p])
            end = int(B.dlast[min(p + 5, len(B.days) - 1)])
            out.append(sg(i, 0, None, end, 0.25 * B.datr[p], kind="oco", level=float(H[p] + buf), level2=float(L[p] - buf), expire=int(B.dlast[p + 1]), tgt_r=2.0))
        return out
    if name == "DBB-D":
        C = B.dC
        n = len(C)
        up, dn = np.full(n, np.nan), np.full(n, np.nan)
        for k in range(19, n):
            x = C[k - 19:k + 1]
            m, s = x.mean(), x.std()
            up[k], dn[k] = m + s, m - s
        for k in range(21, n - 1):
            if not B.datr[k] == B.datr[k]:
                continue
            side = 1 if (C[k] > up[k] and C[k - 1] <= up[k - 1]) else (-1 if (C[k] < dn[k] and C[k - 1] >= dn[k - 1]) else 0)
            if not side:
                continue
            j = k + 1
            while j < n - 1 and j - k < 40 and (C[j] > up[j] if side == 1 else C[j] < dn[j]):
                j += 1
            end = int(min(B.dlast[j] + 1, N - 1))
            out.append(dict(sg(B.dlast[k], side, ("atr", float(2.0 * B.datr[k])), end, 0.25 * B.datr[k]), exit_open=True))
        return out
    if name in ("FAKEY-D", "FAKEY-H4"):
        if name == "FAKEY-D":
            H, L, C, last = B.dH, B.dL, B.dC, B.dlast
            atr = B.datr
        else:
            _, H, L, C, last = B.htf("H4")
            atr = sma_atr(H, L, C)
        n = len(C)
        for k in range(16, n - 1):
            a, b = k - 2, k - 1
            if not (H[b] <= H[a] and L[b] >= L[a] and atr[k] == atr[k]):
                continue
            upf = H[k] > H[b] and C[k] < H[b] and L[k] >= L[b]
            dnf = L[k] < L[b] and C[k] > L[b] and H[k] <= H[b]
            if not (upf or dnf):
                continue
            side = -1 if upf else 1
            stop = float(H[k] + 0.1 * atr[k]) if side == -1 else float(L[k] - 0.1 * atr[k])
            out.append(sg(last[k], side, stop, int(last[min(k + 5, n - 1)]), 0.25 * atr[k], tgt_r=2.0))
        return out
    tf = "H1" if name == "HG-H1" else "H4"
    _, H, L, C, last = B.htf(tf)
    n = len(C)
    ax, pdi, mdi = adx(H, L, C)
    e20 = ema(C, 20)
    atr = sma_atr(H, L, C)
    for k in range(60, n - 4):
        if not (ax[k] == ax[k] and ax[k - 10] == ax[k - 10] and ax[k] > 30 and ax[k] > ax[k - 10]):
            continue
        if pdi[k] > mdi[k] and L[k] <= e20[k] and L[k - 1] > e20[k - 1]:
            side = 1
        elif mdi[k] > pdi[k] and H[k] >= e20[k] and H[k - 1] < e20[k - 1]:
            side = -1
        else:
            continue
        tgt = float(H[k - 20:k].max()) if side == 1 else float(L[k - 20:k].min())
        out.append(sg(last[k], side, float(L[k] if side == 1 else H[k]), int(last[min(k + 40, n - 1)]), 0.25 * atr[k], kind="stop", level=float(H[k] if side == 1 else L[k]), expire=int(last[k + 3]), tgt=tgt))
    return out


SWING = {"HG-H1", "HG-H4", "INSIDE2", "FAKEY-D", "FAKEY-H4", "DBB-D"}


def signals(B, name):
    return gen_swing(B, name) if name in SWING else gen_intraday(B, name)


# ------------------------------------------------------------------ execution
class Px:
    def __init__(self, raw):
        self.bo, self.bh, self.bl, self.bc = (raw["bid_" + k].tolist() for k in "ohlc")
        self.ao, self.ah, self.al, self.ac = (raw["ask_" + k].tolist() for k in "ohlc")
        self.t = raw["t"].tolist()


def manage(P, d, m, fill, stop, tgt, end, by_stop, exit_open=False):
    """(exit bar, exit price, stopped?) of a position filled in bar m."""
    for q in range(m, end + 1):
        if exit_open and q == end and q > m:
            return q, (P.bo[q] if d == 1 else P.ao[q]), False
        if d == 1:
            if P.bl[q] <= stop:
                return q, (stop if q == m else min(stop, P.bo[q])), True
            if tgt is not None and P.bh[q] >= tgt and (q > m or not by_stop or P.bc[q] >= tgt):
                return q, tgt, False
        else:
            if P.ah[q] >= stop:
                return q, (stop if q == m else max(stop, P.ao[q])), True
            if tgt is not None and P.al[q] <= tgt and (q > m or not by_stop or P.ac[q] <= tgt):
                return q, tgt, False
    return end, (P.bc[end] if d == 1 else P.ac[end]), False


def trade_row(P, name, d, m, fill, ex, px, risk):
    return {"date": datetime.fromtimestamp(P.t[m], timezone.utc).date().isoformat(), "pair": name, "R": (px - fill) * d / risk, "dir": d, "bar": m, "exit": ex}


def simulate(B, P, sigs, delay=0):
    out, free = [], 0
    n = B.n
    for s in sigs:
        i, end = s["i"], s["end"]
        a = i + 1 + delay
        if i < free or a >= n or a > end or P.t[a] - P.t[i] > 4 * 86400 or not s["minrisk"] == s["minrisk"]:
            continue
        if s["kind"] == "oco":
            up, dn = s["level"], s["level2"]
            for m in range(a, min(s["expire"], n - 1) + 1):
                hu, hd = P.ah[m] >= up, P.bl[m] <= dn
                if not (hu or hd):
                    continue
                d = 1 if hu and (not hd or up - P.ao[m] <= P.ao[m] - dn) else -1
                lvl, other = (up, dn) if d == 1 else (dn, up)
                fill = max(lvl, P.ao[m]) if d == 1 else min(lvl, P.bo[m])
                risk = max((fill - other) * d, s["minrisk"])
                ex, px, stopped = manage(P, d, m, fill, fill - d * risk, fill + d * 2 * risk, end, True)
                out.append(trade_row(P, B.name, d, m, fill, ex, px, risk))
                if stopped:
                    d2, fill2 = -d, px
                    risk2 = max((fill2 - lvl) * d2, s["minrisk"])
                    ex2, px2, _ = manage(P, d2, ex, fill2, fill2 - d2 * risk2, fill2 + d2 * 2 * risk2, end, True)
                    out.append(trade_row(P, B.name, d2, ex, fill2, ex2, px2, risk2))
                    ex = ex2
                free = ex
                break
            continue
        d = s["d"]
        if s["kind"] == "stop":
            m = None
            for q in range(a, min(s["expire"], end) + 1):
                if (d == 1 and P.ah[q] >= s["level"]) or (d == -1 and P.bl[q] <= s["level"]):
                    m = q
                    break
            if m is None:
                continue
            fill = max(s["level"], P.ao[m]) if d == 1 else min(s["level"], P.bo[m])
            by_stop = True
        else:
            m = a
            fill = P.ao[m] if d == 1 else P.bo[m]
            by_stop = False
        stop = s["stop"]
        if s["dayext"] is not None:                                           # the day's extreme known when the order fills
            hi_i = max(m, s["dayext"] + 1)
            stop = float(B.l[s["dayext"]:hi_i].min()) if d == 1 else float(B.h[s["dayext"]:hi_i].max())
        if isinstance(stop, tuple):
            stop = fill - d * stop[1]
        risk = (fill - stop) * d
        if risk < s["minrisk"]:
            risk = s["minrisk"]
            stop = fill - d * risk
        tgt = s["tgt"]
        if s["tgt_r"] is not None:
            tgt = fill + d * s["tgt_r"] * risk
        if tgt is not None and (tgt - fill) * d <= 0:
            continue
        ex, px, _ = manage(P, d, m, fill, stop, tgt, end, by_stop, s.get("exit_open", False))
        out.append(trade_row(P, B.name, d, m, fill, ex, px, risk))
        free = ex
    return out


# ------------------------------------------------------------------ self-tests
def selftests(raw_fx, raw_idx):
    for raw, name, group in ((raw_fx, "EUR_USD", "FX"), (raw_idx, "NAS100_USD", "IDX")):
        full = Bars(raw, name, group)
        cut = int(full.n * 0.6)
        part = Bars({k: v[:cut] for k, v in raw.items()}, name, group)
        for s in SETUPS:
            if s == "NEWSFAIL" and group == "IDX":
                continue
            key = lambda x: (x["i"], x["d"], x["kind"], str(x["level"]), str(x["stop"]), str(x["tgt"]))
            a = [key(x) for x in signals(full, s) if x["i"] < cut - 600]
            b = [key(x) for x in signals(part, s) if x["i"] < cut - 600]
            assert a == b and a, f"look-ahead or empty: {s} {name}: {len(a)} vs {len(b)}"
    print("self-test 1 passed: all signals are identical on cut data (no look-ahead)", flush=True)
    B = Bars(widen(raw_fx, 0.0), "EUR_USD", "FX")
    P = Px(B.raw)
    rng = np.random.default_rng(1)
    picks = np.sort(rng.choice(np.arange(2000, B.n - 200), 4000, replace=False))
    rand = [sg(i, 1 if rng.random() < 0.5 else -1, ("atr", float(1.5 * B.atr[i])), i + 32, 0.5 * B.atr[i], tgt_r=2.0) for i in picks]
    m, se, nn = E.stats(simulate(B, P, rand))
    assert abs(m) < 3.5 * se + 0.02, (m, se)
    print(f"self-test 2 passed: random entries at zero spread {m:+.4f} R (se {se:.4f}, n {nn})", flush=True)
    peek = [sg(i, 1 if B.c[i + 8] > B.c[i] else -1, ("atr", float(1.5 * B.atr[i])), i + 8, 0.5 * B.atr[i]) for i in picks]
    m, se, nn = E.stats(simulate(B, P, peek))
    assert m > 0.5, m
    print(f"self-test 3 passed: peeking rule {m:+.3f} R (n {nn})", flush=True)


# ------------------------------------------------------------------ Part A
def run_part_a(load, names, group):
    cells = [s for s in SETUPS if not (group == "IDX" and s == "NEWSFAIL")]
    modes = ["net", "gross", "wide", "late"] + [f"null{k}" for k in range(SEEDS)]
    res = {s: {m: [] for m in modes} for s in cells}
    for ni, name in enumerate(names):
        raw = load(name)
        for mode in modes:
            if mode == "net" or mode == "late":
                r = raw
            elif mode == "gross":
                r = widen(raw, 0.0)
            elif mode == "wide":
                r = widen(raw, 1.2)
            else:
                r = flip(raw, 1000 * ni + int(mode[4:]) + 7)
            B, P = Bars(r, name, group), Px(r)
            for s in cells:
                sigs = signals(B, s)
                res[s][mode] += simulate(B, P, sigs, delay=1 if mode == "late" else 0)
        print(f"   done {name}", flush=True)
    return res


def edge(real_rows, null_sets):
    m, se, n = E.stats(real_rows)
    means = [E.stats(x)[0] for x in null_sets if len(x) > 2]
    nm = float(np.mean(means))
    nse = float(np.std(means, ddof=1) / math.sqrt(len(means)))
    tot = math.sqrt(se * se + nse * nse)
    return m - nm, tot, m, nm, n


def report_a(res, group):
    weeks = (datetime.fromisoformat(HOLD[1]) - datetime.fromisoformat(HOLD[0])).days / 7
    print(f"\n######## PART A, {group}: gross = zero spread; edge = gross minus the same rule on sign-flip surrogates ########")
    print("   set-up     | holdout n  /wk | disc edge | HOLD gross   null    EDGE      p   | long edge short edge | fresh edge | net hold  net fresh | verdict")
    verdicts = {}
    for s, M in res.items():
        nulls = [M[f"null{k}"] for k in range(SEEDS)]
        per = {lab: edge(E.win(M["gross"], *p), [E.win(x, *p) for x in nulls]) for lab, p in (("disc", DISC), ("hold", HOLD), ("fresh", FRESH))}
        sides = {}
        for side in (1, -1):
            f = lambda rows: [r for r in E.win(rows, *HOLD) if r["dir"] == side]
            sides[side] = edge(f(M["gross"]), [f(x) for x in nulls])[0]
        e, se, g, nm, n = per["hold"]
        p = E.pval(e, se)
        net_h = E.stats(E.win(M["net"], *HOLD))[0]
        net_f = E.stats(E.win(M["net"], *FRESH))[0]
        gross_edge = e > 0 and p < ALPHA and per["disc"][0] > 0 and sides[1] > 0 and sides[-1] > 0 and n >= 100
        hn = E.win(M["net"], *HOLD)
        mn, sn, _ = E.stats(hn)
        ship = (gross_edge and mn > 0 and E.pval(mn, sn) < ALPHA and E.stats(E.win(hn, HOLD[0], HALF))[0] > 0 and E.stats(E.win(hn, HALF, HOLD[1]))[0] > 0 and net_f > 0
                and E.stats(E.win(M["wide"], *HOLD))[0] > 0 and E.stats(E.win(M["late"], *HOLD))[0] > 0)
        lead = per["disc"][0] > 0 and e > 0 and per["fresh"][0] > 0 and p < 0.05
        v = "SHIP" if ship else ("GROSS EDGE" if gross_edge else ("LEAD (not a pass)" if lead else "ruled out"))
        verdicts[s] = v
        print(f"   {s:10s} | {n:8d} {n / weeks:5.1f} | {per['disc'][0]:+8.3f}  | {g:+7.3f}  {nm:+7.3f}  {e:+7.3f}  {p:7.4f} | {sides[1]:+8.3f}  {sides[-1]:+8.3f}  | {per['fresh'][0]:+8.3f}   | {net_h:+8.3f}  {net_f:+8.3f}  | {v}")
    return verdicts


# ------------------------------------------------------------------ Part B
def part_b(idx_dir):
    insts_net, insts_gross, feats = {}, {}, {}
    for name in IDX:
        raw = load_npz(os.path.join(idx_dir, f"{name}_M5.npz"))
        X = IM.Inst(name, raw, S.US[name])
        insts_net[name], insts_gross[name] = X, IM.Inst(name, widen(raw, 0.0), S.US[name])
        B = Bars(raw, name, "IDX")                                              # M5 bars, cash-session days
        a, _, _ = adx(B.h, B.l, B.c)
        roc = np.concatenate([[0.0], np.diff(B.dC)])
        lbr = RB.rsi_arr(roc, 3)
        day_of = {}
        for d, s in enumerate(B.days):
            for q in s:
                day_of[int(q)] = d
        feats[name] = (B, a, lbr, day_of)

    def features(name, i, d):
        B, a, lbr, day_of = feats[name]
        k = day_of.get(i)
        if k is None or k < 5:
            return None
        p = k - 1
        va = B.va(p)
        if va is None:
            return None
        val, _, vah = va
        pdh, pdl = B.dH[p], B.dL[p]
        rng = B.dH - B.dL
        first = int(B.days[k][0])
        h, l, c = B.h[first:i], B.l[first:i], B.c[first:i]
        failed = bool(np.any((h > pdh) & (c < pdh))) if d == 1 else bool(np.any((l < pdl) & (c > pdl)))
        return {"BALANCE": bool(B.c[i] > vah if d == 1 else B.c[i] < val),
                "PDX": bool(B.c[i] > pdh if d == 1 else B.c[i] < pdl),
                "ADX": bool(a[i] > 30),
                "NARROW": bool((B.dH[p] <= B.dH[p - 1] and B.dL[p] >= B.dL[p - 1]) or rng[p] <= rng[p - 3:p + 1].min()),
                "PINB": bool(lbr[p] < 30 if d == 1 else lbr[p] > 70),
                "NOFAIL": not failed}

    print("\n######## PART B: interview ideas as filters on the live RSI trades (kept minus removed) ########")
    out = {}
    for base, hi, lo, win_min in (("BRK 70/30 whole session", 70.0, 30.0, 390), ("OPEN 75/25 first 30 min", 75.0, 25.0, 30)):
        IM.OPEN_WIN = win_min
        sets = {}
        for lab, insts in (("net", insts_net), ("gross", insts_gross)):
            rows = []
            for name, X in insts.items():
                for r in IM.simulate(X, hi, lo):
                    f = features(name, r["sig"], r["dir"])
                    if f is None:
                        continue
                    r["f"] = f
                    rows.append(r)
            sets[lab] = rows
        g, nt = sets["gross"], sets["net"]
        print(f"\n   {base}: unfiltered holdout gross {E.stats(E.win(g, *HOLD))[0]:+.3f}, net {E.stats(E.win(nt, *HOLD))[0]:+.3f} (n {len(E.win(nt, *HOLD))}); disc net {E.stats(E.win(nt, *DISC))[0]:+.3f}; fresh net {E.stats(E.win(nt, *FRESH))[0]:+.3f}")
        print("   filter  | kept share | disc gross kept-removed | HOLD gross kept  removed   diff     z  | fresh diff | kept net: disc   hold  fresh | verdict")
        for flt in FILTERS:
            diffs = {}
            for lab, per in (("disc", DISC), ("hold", HOLD), ("fresh", FRESH)):
                w = E.win(g, *per)
                mk, sk, nk = E.stats([r for r in w if r["f"][flt]])
                mr, sr, nr = E.stats([r for r in w if not r["f"][flt]])
                diffs[lab] = (mk - mr, math.sqrt(sk * sk + sr * sr), mk, mr, nk, nr)
            d, se, mk, mr, nk, nr = diffs["hold"]
            z = d / se if se == se and se > 0 else float("nan")
            kept = {lab: E.stats(E.win([r for r in nt if r["f"][flt]], *per))[0] for lab, per in (("disc", DISC), ("hold", HOLD), ("fresh", FRESH))}
            ok = d > 0 and z >= Z_NEEDED and diffs["disc"][0] > 0 and diffs["fresh"][0] > 0 and nk >= 100 and kept["hold"] > 0
            out[(base, flt)] = ok
            print(f"   {flt:7s} | {100 * nk / max(nk + nr, 1):8.0f}%  | {diffs['disc'][0]:+12.3f}            | {mk:+11.3f}  {mr:+7.3f}  {d:+7.3f}  {z:+5.2f} | {diffs['fresh'][0]:+8.3f}   | {kept['disc']:+9.3f} {kept['hold']:+6.3f} {kept['fresh']:+6.3f} | {'PASS' if ok else 'no'}")
    return out


def main(fx_old, fx_new, idx_dir):
    print(ENG.ctl(f"K={K_CELLS}, alpha={ALPHA:.5f}"), flush=True)

    def load_pair(p):
        return load_fx([fx_old, fx_new], p)

    def load_idx(n):
        return to_m15(load_npz(os.path.join(idx_dir, f"{n}_M5.npz")))

    selftests(load_pair("EUR_USD"), load_idx("NAS100_USD"))
    for group, names, load in (("FX", FX, load_pair), ("IDX", IDX, load_idx)):
        print(f"\n== running Part A {group} ==", flush=True)
        report_a(run_part_a(load, names, group), group)
        sys.stdout.flush()
    part_b(idx_dir)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
