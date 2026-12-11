"""
Research, 2026-12-08. PRE-REGISTERED: written before any result of these rules was computed.
User: "famous old forex traders that are being interviewed ... popular ... My goal is to find R per trade that is at least 1".

SOURCES (rules rebuilt from secondary write-ups of the traders' interviews and books; discretion cannot be reproduced):
  BRANDT (Peter Brandt, Chat With Traders): flat-boundary rectangle of 8 or 16 weeks, buy the close breakout; Last Day Rule stop; exit at the measured move (MM) or by his 3-day trailing stop rule (TR).
  SOUP   (Linda Raschke, Turtle Soup): a new 20-day low (the old one at least 4 days earlier) that fails: buy stop back at the old low, stop under today's low; 2-day-low trail up to 10 days (TRAIL) or a 5 R target up to 20 days (5R).
  PTJ    (Paul Tudor Jones): only with the 200-day average, risk 1 to make 5; entry on a 20-day breakout (BRK) or a turn after a 10-day low (PULL).
  KOVNER (Bruce Kovner, Market Wizards): breakout from a tight 15-day congestion, stop at its middle, 20-day-low trail.
  SEYKOTA (Ed Seykota): 100-day closing breakout, tight 1 ATR stop, 5 ATR trail from the best close, no target (cut losses, ride winners).
  TURTLE (Richard Dennis' turtles): 20/10 and 55/20 channel breakouts, 2 N stop; one unit (1U) or adding every 0.5 N up to four units (4U). R is measured on the FIRST unit's risk, so 4U carries up to four times the position.
  SCHOOLRUN (Tom Hougaard): the second 15-minute bar after the cash open, stop order above and below, stop at the other side, out at the close; with (ADD) or without adding a unit every one bar-range.

DATA: OANDA H1 real bid / ask, 2005-2026, 50 instruments (28 G10 pairs, 5 other USD pairs, metals, energy, grains, sugar, 6 indices, US 10-year bond). Days end 17:00 New York. Orders from daily-close signals are filled at 03:00 New York next
day (liquid hours). Stops and targets are watched hour by hour on bid (long) / ask (short); a gap through a stop fills at the open; stop and target in one hour counts as the stop. SCHOOLRUN uses M5 (DE30, UK100, US30), 2016-2026.
COSTS: the real spread, plus holding cost of 1% a year of the position value on currencies and 3% a year on everything else, both directions (interest differences are ignored).
PERIODS: discovery 2005-2015, holdout 2016-01..2025-09, fresh 2025-10 on (SCHOOLRUN: 2016-2020, 2021-01..2025-09, 2025-10 on).
NULL: the same rule at zero spread and zero holding cost on 5 sign-flip surrogates (each bar mirrored up or down at random: same volatility, no direction to find).
FAMILY: K = 16 cells, alpha = 0.05 / 16.
DECISION (fixed now):
  USER'S GOAL met = holdout net mean R >= +1.0 with at least 50 holdout trades, and discovery net mean R > 0.
  REAL EDGE (reported whatever its size) = holdout gross minus null > 0 with p < alpha, discovery gross minus null > 0, holdout net > 0 and still > 0 with the spread 20% wider.
Also printed: win rate, average win and loss, share of trades of +1 R or more and +5 R or more, net mean without the best 1% of trades, largest fall in R, trades a week.
SELF-TESTS: (1) no look-ahead: trades closed before a cut date are identical on data cut there; (2) the surrogates average near zero; (3) a version told the next five days' direction is strongly positive.
Nothing here changes the live bot.
Run: venv/Scripts/python.exe scripts/research_veteran_traders_2026_12_08.py <H1 dir> <M5 dir with DE30_EUR, UK100_GBP, US30_USD>
"""
import math
import os
import sys
from collections import defaultdict
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

sys.path.insert(0, os.path.dirname(__file__))
import research_trader_interviews_2026_12_07 as TI  # noqa: E402
from research_h1_fetch_long_2026_12_08 import CFD, EM, G10  # noqa: E402

SEEDS = 5
K_CELLS, ALPHA = 16, 0.05 / 16
PER = (("2005-15", "2005-01-01", "2016-01-01"), ("2016-25", "2016-01-01", "2025-10-01"), ("2025-26", "2025-10-01", "2027-01-01"))
SR_PER = (("2016-20", "2016-01-01", "2021-01-01"), ("2021-25", "2021-01-01", "2025-10-01"), ("2025-26", "2025-10-01", "2027-01-01"))
EPOCH = date(1970, 1, 1).toordinal()


def roll(x, n, fn):
    """fn over the n values BEFORE each index (the index itself excluded)."""
    out = np.full(len(x), np.nan)
    if len(x) > n:
        out[n:] = fn(sliding_window_view(x, n), axis=1)[:len(x) - n]
    return out


class Inst:
    """H1 bars plus the 17:00-New-York days built from them."""

    def __init__(self, raw, name, rate, mirrored=False):
        self.name, self.rate = name, rate
        _, _, _, ny = TI.clock(raw["t"])
        day = (ny + 7 * 3600) // 86400
        keys, first, count = np.unique(day, return_index=True, return_counts=True)
        keep = count >= 6
        sel = np.concatenate([np.arange(f, f + c) for f, c, k in zip(first, count, keep) if k])
        a = {k: raw[k][sel] for k in TI.KEYS}
        if mirrored:                                     # a short in the real market is a long in the upside-down one
            a = {"bid_o": -a["ask_o"], "bid_h": -a["ask_l"], "bid_l": -a["ask_h"], "bid_c": -a["ask_c"],
                 "ask_o": -a["bid_o"], "ask_h": -a["bid_l"], "ask_l": -a["bid_h"], "ask_c": -a["bid_c"]}
        self.bo, self.bh, self.bl, self.bc, self.ao, self.ah, self.al, self.ac = (a[k] for k in TI.KEYS)
        day = day[sel]
        self.start = np.flatnonzero(np.concatenate([[True], np.diff(day) != 0]))
        self.end = np.concatenate([self.start[1:], [len(day)]])
        self.D = len(self.start)
        self.date = [date.fromordinal(EPOCH + int(d)).isoformat() for d in day[self.start]]
        self.cal = day[self.start]
        hour = (ny[sel] % 86400) // 3600
        liquid = np.flatnonzero((hour >= 3) & (hour < 17))
        pos = np.searchsorted(liquid, self.start)
        self.exe = np.array([liquid[p] if p < len(liquid) and liquid[p] < e else s for p, s, e in zip(pos, self.start, self.end)])
        mo, mh, ml, mc = ((a["bid_" + k] + a["ask_" + k]) / 2 for k in "ohlc")
        self.O, self.C = mo[self.start], mc[self.end - 1]
        self.H, self.L = np.maximum.reduceat(mh, self.start), np.minimum.reduceat(ml, self.start)
        self.dbl = np.minimum.reduceat(self.bl, self.start)          # lowest bid of the day (long stops)
        self.dbh = np.maximum.reduceat(self.bh, self.start)          # highest bid (long targets)
        self.dah = np.maximum.reduceat(self.ah, self.start)          # highest ask (buy stops)
        pc = np.concatenate([[self.C[0]], self.C[:-1]])
        tr = np.maximum(self.H - self.L, np.maximum(np.abs(self.H - pc), np.abs(self.L - pc)))
        self.atr = np.full(self.D, np.nan)                            # 20-day average true range up to and including day d
        if self.D >= 20:
            self.atr[19:] = sliding_window_view(tr, 20).mean(axis=1)
        self.sma200 = np.full(self.D, np.nan)
        if self.D >= 200:
            self.sma200[199:] = sliding_window_view(self.C, 200).mean(axis=1)


def record(I, out, d, exit_day, entry, risk, pnl_points, units_notional=1):
    days = max(int(I.cal[min(exit_day, I.D - 1)] - I.cal[d]), 0)
    cost = I.rate * days / 365.0 * abs(entry) * units_notional
    out.append({"date": I.date[d], "exit": I.date[min(exit_day, I.D - 1)], "pair": I.name, "R": (pnl_points - cost) / risk, "days": days})


def manage(I, d, i, entry, stop, target, on_close, max_days):
    """Follow a long from H1 bar i of day d. on_close(day) returns a new stop, "exit" or None. -> (exit price, exit day)."""
    last = min(d + max_days, I.D) - 1
    for day in range(d, last + 1):
        a = i if day == d else I.start[day]
        if day == d or I.dbl[day] <= stop or (target is not None and I.dbh[day] >= target):
            b = I.end[day]
            hs = np.flatnonzero(I.bl[a:b] <= stop)
            ht = np.flatnonzero(I.bh[a:b] >= target) if target is not None else hs[:0]
            if len(hs) and (not len(ht) or hs[0] <= ht[0]):
                j = a + hs[0]
                return (stop if j == i else min(stop, I.bo[j])), day
            if len(ht):
                j = a + ht[0]
                return (target if j == i else max(target, I.bo[j])), day
        res = on_close(day) if on_close else None
        if res == "exit":
            if day + 1 < I.D:
                return I.bo[I.exe[day + 1]], day + 1
            return I.bc[I.end[day] - 1], day
        if res is not None:
            stop = max(stop, res)
    return I.bc[I.end[last] - 1], last


def run_daily(I, signal, max_days):
    """signal(d) -> None or (stop, target_fn(entry) or None, on_close factory(entry, d)) decided at the close of day d; entry next day at the liquid open."""
    out, free = [], 0
    for d in range(201, I.D - 1):
        if d < free:
            continue
        s = signal(d)
        if s is None:
            continue
        stop, target_fn, factory = s
        e = d + 1
        i = I.exe[e]
        entry = I.ao[i]
        if not (stop < I.bo[i] and entry - stop > 0.05 * I.atr[d]):
            continue
        target = target_fn(entry) if target_fn else None
        if target is not None and target <= entry:
            continue
        px, x = manage(I, e, i, entry, stop, target, factory(entry, e) if factory else None, max_days)
        record(I, out, e, x, entry, entry - stop, px - entry)
        free = x
    return out


# ------------------------------------------------------------------ the strategies (long side; the short side is the mirrored instrument)

def brandt(I, n, trail):
    top, bot = roll(I.H, n, np.max), roll(I.L, n, np.min)
    limit = 6.0 if n == 40 else 8.0

    def signal(d):
        atr, t = I.atr[d - 1], top[d]
        if not (I.C[d] > t + 0.1 * atr and I.C[d - 1] <= t and t - bot[d] <= limit * atr):
            return None
        near = np.flatnonzero(I.H[d - n:d] >= t - 0.5 * atr)
        if near[-1] - near[0] < 10:                                   # the flat top must have been tested twice, weeks apart
            return None
        stop = I.L[d] if (t - I.L[d]) >= 0.5 * (I.H[d] - I.L[d]) else I.L[d - 1]
        if not trail:
            height = t - bot[d]
            return stop, (lambda entry: t + height), None

        def factory(entry, e):
            state = {"high": e, "setup": None}

            def on_close(day):
                if I.H[day] > I.H[state["high"]]:
                    state["high"], state["setup"] = day, None
                elif state["setup"] is None:
                    if I.C[day] < I.L[state["high"]]:
                        state["setup"] = day
                elif I.C[day] < I.L[state["setup"]]:
                    return "exit"
                return None
            return on_close
        return stop, None, factory
    return run_daily(I, signal, 250)


def ptj(I, pull):
    hi20, lo11 = roll(I.H, 20, np.max), roll(I.L, 11, np.min)

    def signal(d):
        if not I.C[d] > I.sma200[d]:
            return None
        if pull:
            if not (I.L[d - 1] <= lo11[d] and I.C[d] > I.H[d - 1]):
                return None
            stop = min(I.L[d - 1], I.L[d])
        else:
            if not (I.C[d] > hi20[d] and I.C[d - 1] <= hi20[d - 1]):
                return None
            stop = None
        atr = I.atr[d]
        if stop is None:
            entry_guess = I.C[d]
            stop = entry_guess - atr
        return stop, (lambda entry, s=stop: entry + 5 * (entry - s)), None
    return run_daily(I, signal, 60)


def kovner(I):
    top, bot, lo20 = roll(I.H, 15, np.max), roll(I.L, 15, np.min), roll(I.L, 20, np.min)

    def signal(d):
        atr = I.atr[d - 16]
        if not (I.C[d] > top[d] and I.C[d - 1] <= top[d] and top[d] - bot[d] <= 3.5 * atr):
            return None
        return (top[d] + bot[d]) / 2, None, lambda entry, e: (lambda day: lo20[day + 1] if day + 1 < I.D else None)
    return run_daily(I, signal, 250)


def seykota(I):
    hc = roll(I.C, 100, np.max)

    def signal(d):
        if not (I.C[d] > hc[d] and I.C[d - 1] <= hc[d - 1]):
            return None
        atr = I.atr[d]

        def factory(entry, e):
            best = [entry]

            def on_close(day):
                best[0] = max(best[0], I.C[day])
                return best[0] - 5 * I.atr[day]
            return on_close
        return I.C[d] - atr, None, factory
    return run_daily(I, signal, 500)


def soup(I, five_r):
    lo20 = roll(I.L, 20, np.min)
    out, free = [], 0
    for d in range(201, I.D - 1):
        if d < free:
            continue
        old = lo20[d]
        if not I.L[d] < old:
            continue
        window = I.L[d - 20:d]
        if 20 - np.flatnonzero(window <= old)[-1] < 4:
            continue
        atr = I.atr[d - 1]
        level = old + 0.05 * atr
        a, b = I.start[d], I.end[d]
        under = np.flatnonzero((I.bl[a:b] + I.al[a:b]) / 2 < old)
        if not len(under):
            continue
        back = np.flatnonzero(I.ah[a + under[0] + 1:b] >= level)
        if not len(back):
            continue
        i = a + under[0] + 1 + back[0]
        entry = max(level, I.ao[i])
        stop = I.bl[a:i].min() - 0.05 * atr
        if not entry - stop > 0.05 * atr:
            continue
        if I.bl[i] <= stop:                                           # the entry hour also reached the stop: counted as stopped
            record(I, out, d, d, entry, entry - stop, stop - entry)
            free = d + 1
            continue
        target = entry + 5 * (entry - stop) if five_r else None
        trail = None if five_r else (lambda day, d0=d: min(I.L[day], I.L[day - 1]) - 0.05 * atr if day > d0 else None)
        if i + 1 < b:
            px, x = manage(I, d, i + 1, entry, stop, target, trail, 20 if five_r else 10)
        else:
            px, x = manage(I, d + 1, I.start[d + 1], entry, stop, target, trail, 20 if five_r else 10)
        record(I, out, d, x, entry, entry - stop, px - entry)
        free = x + 1
    return out


def turtle(I, n_in, n_out, units):
    hi, lo = roll(I.H, n_in, np.max), roll(I.L, n_out, np.min)
    out, d = [], 201
    while d < I.D - 1:
        if not I.dah[d] >= hi[d]:
            d += 1
            continue
        a, b = I.start[d], I.end[d]
        hit = np.flatnonzero(I.ah[a:b] >= hi[d])
        if not len(hit) or I.O[d] > hi[d]:                            # no fill price at the channel if the day opened beyond it
            d += 1
            continue
        i = a + hit[0]
        n = I.atr[d - 1]
        fills = [max(hi[d], I.ao[i])]
        stop = fills[0] - 2 * n
        day, j, exit_px = d, i, None
        while day < I.D:
            b = I.end[day]
            floor = max(stop, lo[day]) if day > d else stop
            full = len(fills) >= units
            if not (I.dbl[day] <= floor or (not full and I.dah[day] >= fills[-1] + 0.5 * n) or day == d):
                day += 1
                j = I.start[day] if day < I.D else 0
                continue
            while j < b:
                floor = max(stop, lo[day]) if day > d else stop
                if I.bl[j] <= floor:
                    exit_px = floor if j == i else min(floor, I.bo[j])
                    break
                while len(fills) < units and I.ah[j] >= fills[-1] + 0.5 * n and j > i:
                    fills.append(max(fills[-1] + 0.5 * n, I.ao[j]))
                    stop = fills[-1] - 2 * n
                j += 1
            if exit_px is not None:
                break
            day += 1
            j = I.start[day] if day < I.D else 0
        if exit_px is None:
            day = I.D - 1
            exit_px = I.bc[-1]
        record(I, out, d, day, fills[0], 2 * n, sum(exit_px - f for f in fills), len(fills))
        d = day + 1
    return out


CELLS = [
    ("BRANDT 8wk MM", lambda I: brandt(I, 40, False)), ("BRANDT 8wk TR", lambda I: brandt(I, 40, True)),
    ("BRANDT 16wk MM", lambda I: brandt(I, 80, False)), ("BRANDT 16wk TR", lambda I: brandt(I, 80, True)),
    ("SOUP TRAIL", lambda I: soup(I, False)), ("SOUP 5R", lambda I: soup(I, True)),
    ("PTJ BRK", lambda I: ptj(I, False)), ("PTJ PULL", lambda I: ptj(I, True)),
    ("KOVNER", kovner), ("SEYKOTA", seykota),
    ("TURTLE 20 1U", lambda I: turtle(I, 20, 10, 1)), ("TURTLE 20 4U", lambda I: turtle(I, 20, 10, 4)),
    ("TURTLE 55 1U", lambda I: turtle(I, 55, 20, 1)), ("TURTLE 55 4U", lambda I: turtle(I, 55, 20, 4)),
]


# ------------------------------------------------------------------ Hougaard's school run (M5)
def school_run(raw, name, add, zone, opening, closing):
    tz = ZoneInfo(zone)
    t = raw["t"]
    hours = t // 3600
    uh, inv = np.unique(hours, return_inverse=True)
    off = np.array([datetime.fromtimestamp(int(h) * 3600, tz).utcoffset().total_seconds() for h in uh], dtype=np.int64)[inv]
    local = t + off
    minute, day = (local % 86400) // 60, local // 86400
    out = []
    sel = np.flatnonzero((minute >= opening) & (minute < closing))
    keys, first = np.unique(day[sel], return_index=True)
    ends = np.concatenate([first[1:], [len(sel)]])
    for key, f, e in zip(keys, first, ends):
        idx = sel[f:e]
        m = minute[idx]
        sig = idx[(m >= opening + 15) & (m < opening + 30)]
        rest = idx[m >= opening + 30]
        if len(sig) < 2 or len(rest) < 12:
            continue
        high = ((raw["bid_h"][sig] + raw["ask_h"][sig]) / 2).max()
        low = ((raw["bid_l"][sig] + raw["ask_l"][sig]) / 2).min()
        size = high - low
        if size <= 0:
            continue
        pos, fills, stop = 0, [], 0.0
        for j in rest:
            bo, bh, bl, ao, ah, al = (raw[k][j] for k in ("bid_o", "bid_h", "bid_l", "ask_o", "ask_h", "ask_l"))
            if pos == 0:
                up, down = ah >= high, bl <= low
                if not (up or down):
                    continue
                if up and down:                                       # both sides in one bar: a full loss
                    pos, fills, stop = 1, [high], low
                    break
                pos = 1 if up else -1
                fills, stop = [max(high, ao) if up else min(low, bo)], low if up else high
                continue
            if (pos == 1 and bl <= stop) or (pos == -1 and ah >= stop):
                break
            while add and len(fills) < 4 and ((pos == 1 and ah >= fills[-1] + size) or (pos == -1 and al <= fills[-1] - size)):
                level = fills[-1] + pos * size
                fills.append(max(level, ao) if pos == 1 else min(level, bo))
                stop = fills[-1] - pos * size
        else:
            j = None
        if pos == 0:
            continue
        if j is None:
            px = raw["bid_c"][rest[-1]] if pos == 1 else raw["ask_c"][rest[-1]]
        else:
            px = min(stop, raw["bid_o"][j]) if pos == 1 else max(stop, raw["ask_o"][j])
        when = date.fromordinal(EPOCH + int(key)).isoformat()
        out.append({"date": when, "exit": when, "pair": name, "R": sum((px - fl) * pos for fl in fills) / size, "days": 0})
    return out


SR_MARKETS = (("DE30_EUR", "Europe/Berlin", 540, 1050), ("UK100_GBP", "Europe/London", 480, 990), ("US30_USD", "America/New_York", 570, 960))


# ------------------------------------------------------------------ statistics
def stats(rows):
    n = len(rows)
    if n == 0:
        return float("nan"), float("nan"), 0
    m = float(np.mean([r["R"] for r in rows]))
    by = defaultdict(float)
    for r in rows:
        by[r["date"][:7]] += r["R"] - m                           # clustered by month: trades of one month share the same market moves
    return m, math.sqrt(sum(v * v for v in by.values())) / n, n


def win(rows, a, b):
    return [r for r in rows if a <= r["date"] < b]


def report(label, res, periods):
    print(f"\n######## {label} ########")
    print("   period  |     n   /wk | net R (se)      | gross R   null  gross-null  p     | +20% spread | win%  avg win  avg loss | >=1R  >=5R | net without best 1% | largest fall R")
    keep = {}
    for plab, a, b in periods:
        net, gross, wide = win(res["net"], a, b), win(res["gross"], a, b), win(res["wide"], a, b)
        if len(net) < 2:
            print(f"   {plab} | too few trades")
            keep[plab] = None
            continue
        m, se, n = stats(net)
        g, gse, _ = stats(gross)
        nulls = [stats(win(res[f"null{k}"], a, b))[0] for k in range(SEEDS)]
        nm, nse = float(np.mean(nulls)), float(np.std(nulls, ddof=1) / math.sqrt(SEEDS))
        e, ese = g - nm, math.sqrt(gse ** 2 + nse ** 2)
        p = 0.5 * math.erfc((e / ese) / math.sqrt(2))
        w = stats(wide)[0]
        x = np.array([r["R"] for r in sorted(net, key=lambda r: r["exit"])])
        wins, losses = x[x > 0], x[x <= 0]
        eq = np.concatenate([[0.0], np.cumsum(x)])
        fall = float((np.maximum.accumulate(eq) - eq).max())
        trimmed = np.sort(x)[:max(len(x) - max(1, len(x) // 100), 1)].mean()
        weeks = max((date.fromisoformat(max(r["date"] for r in net)) - date.fromisoformat(min(r["date"] for r in net))).days / 7, 1)
        keep[plab] = {"n": n, "net": m, "edge": e, "p": p, "wide": w, "wk": n / weeks}
        print(f"   {plab} | {n:6d} {n / weeks:5.1f} | {m:+.3f} ({se:.3f}) | {g:+.3f}  {nm:+.3f}  {e:+.3f}  {p:.4f} | {w:+9.3f}   | {100 * len(wins) / n:3.0f}%  {wins.mean() if len(wins) else 0:+6.2f}  {losses.mean() if len(losses) else 0:+6.2f}   "
              f"| {100 * np.mean(x >= 1):3.0f}%  {100 * np.mean(x >= 5):3.0f}% | {trimmed:+8.3f}            | {fall:8.1f}")
    return keep


def verdict(keep, periods):
    d, h = keep.get(periods[0][0]), keep.get(periods[1][0])
    if not d or not h:
        return "too few trades"
    goal = h["net"] >= 1.0 and h["n"] >= 50 and d["net"] > 0
    real = h["edge"] > 0 and h["p"] < ALPHA and d["edge"] > 0 and h["net"] > 0 and h["wide"] > 0
    return f"USER'S GOAL (+1 R): {'MET' if goal else 'not met'} | REAL EDGE: {'YES' if real else 'no'}"


def load(h1_dir):
    out = {}
    for name in G10 + EM + CFD:
        path = os.path.join(h1_dir, f"{name}_H1.npz")
        if os.path.exists(path):
            out[name] = TI.load_npz(path)
    return out


def selftests(raws):
    raw = raws["EUR_USD"]
    cut_t = int(raw["t"][int(len(raw["t"]) * 0.6)])
    cut = {k: v[raw["t"] < cut_t] for k, v in raw.items()}
    full_i, cut_i = Inst(raw, "EUR_USD", 0.01), Inst(cut, "EUR_USD", 0.01)
    limit = cut_i.date[-5]
    total = 0
    for label, fn in CELLS:
        a = [r for r in fn(full_i) if r["exit"] < limit]
        b = [r for r in fn(cut_i) if r["exit"] < limit]
        assert a == b, (label, len(a), len(b))
        total += len(a)
    print(f"self-test 1 passed: {total} trades identical on data cut at {limit} (no look-ahead)")
    peeked = []
    for name in ("EUR_USD", "XAU_USD"):
        I = Inst(raws[name], name, 0.0)

        def signal(d, I=I):
            if d + 6 >= I.D or not I.C[d + 5] > I.C[d]:
                return None
            return I.C[d] - 2 * I.atr[d], None, lambda entry, e: (lambda day: "exit" if day >= e + 4 else None)
        peeked += run_daily(I, signal, 10)
    m = stats(peeked)[0]
    assert m > 0.3, m
    print(f"self-test 3 passed: the version that knows the next five days earns {m:+.2f} R a trade")


def main(h1_dir, m5_dir):
    raws = load(h1_dir)
    print(f"{len(raws)} instruments loaded")
    selftests(raws)
    variants = ["gross", "net", "wide"] + [f"null{k}" for k in range(SEEDS)]
    res = {label: {v: [] for v in variants} for label, _ in CELLS}
    for ni, (name, raw) in enumerate(raws.items()):
        rate = 0.01 if name in G10 + EM else 0.03
        for v in variants:
            if v == "net":
                data, r = raw, rate
            elif v == "wide":
                data, r = TI.widen(raw, 1.2), rate
            elif v == "gross":
                data, r = TI.widen(raw, 0.0), 0.0
            else:
                data, r = TI.flip(raw, 1000 * ni + int(v[4:]) + 1), 0.0
            for mirrored in (False, True):
                I = Inst(data, name, r, mirrored)
                for label, fn in CELLS:
                    rows = fn(I)
                    for row in rows:
                        row["side"] = -1 if mirrored else 1
                    res[label][v] += rows
        print(f"   done {name}", flush=True)

    summary = []
    for label, _ in CELLS:
        keep = report(label, res[label], PER)
        surrogate = stats([r for k in range(SEEDS) for r in res[label][f"null{k}"]])[0]
        print(f"   self-test 2: surrogate mean {surrogate:+.3f} R")
        v = verdict(keep, PER)
        print(f"   {v}")
        for side, lab in ((1, "long"), (-1, "short")):
            h = [r for r in win(res[label]["net"], *PER[1][1:]) if r["side"] == side]
            print(f"      holdout {lab}: {stats(h)[0]:+.3f} R (n {len(h)})")
        by_class = defaultdict(list)
        for r in win(res[label]["net"], *PER[1][1:]):
            by_class["currencies" if r["pair"] in G10 + EM else "indices" if r["pair"].split("_")[0] in ("SPX500", "NAS100", "US30", "DE30", "UK100", "JP225") else "commodities and bond"].append(r)
        print("      holdout by market: " + " | ".join(f"{k} {stats(v_)[0]:+.3f} (n {len(v_)})" for k, v_ in sorted(by_class.items())))
        print(f"      holdout mean days held: {np.mean([r['days'] for r in win(res[label]['net'], *PER[1][1:])]):.0f}")
        summary.append((label, keep, v))

    m5 = {name: TI.load_npz(os.path.join(m5_dir, f"{name}_M5.npz")) for name, *_ in SR_MARKETS}
    for add, label in ((False, "SCHOOLRUN"), (True, "SCHOOLRUN ADD")):
        r_ = {v: [] for v in variants}
        for ni, (name, zone, opening, closing) in enumerate(SR_MARKETS):
            for v in variants:
                data = m5[name] if v == "net" else TI.widen(m5[name], 1.2) if v == "wide" else TI.widen(m5[name], 0.0) if v == "gross" else TI.flip(m5[name], 1000 * ni + int(v[4:]) + 1)
                r_[v] += school_run(data, name, add, zone, opening, closing)
        keep = report(label, r_, SR_PER)
        v = verdict(keep, SR_PER)
        print(f"   {v}")
        summary.append((label, keep, v))

    print("\n######## SUMMARY (holdout years, after costs) ########")
    print("   strategy        |  net R per trade |  trades/wk | discovery net | fresh net | verdict")
    for label, keep, v in sorted(summary, key=lambda s: -(s[1].get("2016-25", s[1].get("2021-25")) or {"net": -9})["net"]):
        periods = list(keep.values())
        d, h, f = periods[0], periods[1], periods[2]
        print(f"   {label:15s} | {h['net']:+16.3f} | {h['wk']:10.1f} | {d['net']:+13.3f} | {f['net'] if f else float('nan'):+9.3f} | {v}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
