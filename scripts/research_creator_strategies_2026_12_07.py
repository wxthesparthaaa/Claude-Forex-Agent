"""
Research, 2026-12-07, second batch. PRE-REGISTERED: written before any result of these rules was seen.
(user: keep finding interview / podcast / social strategies of a DIFFERENT type, prioritised by following, reports and credibility.)
Framework, data, periods, null (10 sign-flip surrogates), execution and decision rules are exactly those of research_trader_interviews_2026_12_07.py. Rules taken from the sources found on 2026-12-07; where a source is silent one
choice was fixed here.
 ORB5      (A. Aziz / Zarattini paper 2023, QQQ; IDX only, M5) direction of the 09:30-09:35 candle -> enter at 09:35, stop at the other end of that candle, target 10 R, else the 16:00 close.
 VWAPTREND (same authors' VWAP paper 2023, QQQ on 1-minute bars; IDX only, here on M5) always long above the session VWAP, short below, reversing on each close across it; flat at 16:00. R unit = 1.5 ATR (the rule has no stop).
 VOLBO     (L. Williams volatility breakout, 1987 World Cup winner) day open +- 0.5 x previous day's range, first side touched in the entry window, stop back at the day open, exit at the day's end; skipped if price is already beyond a
           level when the window starts.
 RSI2      (L. Connors) daily close above SMA200 and RSI(2) < 10 -> buy; exit after the first daily close above SMA5 (at most 10 days), 3 D-ATR disaster stop; mirrored below SMA200 with RSI(2) > 90.
 EMACLOUD  (Ripster; 10-minute bars for IDX, M15 for FX) price above the 34/50 EMA cloud (EMA34 > EMA50) and EMA5 crosses above EMA12 -> buy, stop under the slow cloud, exit on the cross back or at the day's end; mirrored.
 STRAT212  (R. Smith, 'The Strat', H1) a directional ('2') bar, then an inside ('1') bar, with price above the day, week and month opens (full time-frame continuity) -> buy stop at the inside bar's high for one bar, stop at its low,
           target 2 R, 8-bar time stop; mirrored.
FAMILY: K = 10 cells (ORB5, VWAPTREND on IDX; VOLBO, RSI2, EMACLOUD, STRAT212 on FX and IDX), alpha = 0.005.
Run: venv/Scripts/python.exe scripts/research_creator_strategies_2026_12_07.py <fx dir 2016-2020> <fx dir 2020-11..> <index M5 dir>
"""
import os
import sys
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import research_trader_interviews_2026_12_07 as TI  # noqa: E402

TI.ALPHA = 0.05 / 10
sg, Bars, Px = TI.sg, TI.Bars, TI.Px


def to_secs(raw, secs):
    g = raw["t"] // secs
    first = np.concatenate([[0], np.flatnonzero(np.diff(g)) + 1])
    last = np.concatenate([first[1:] - 1, [len(g) - 1]])
    out = {"t": g[first] * secs, "vol": np.add.reduceat(raw["vol"], first)}
    for s in ("bid", "ask"):
        out[f"{s}_o"], out[f"{s}_c"] = raw[f"{s}_o"][first], raw[f"{s}_c"][last]
        out[f"{s}_h"], out[f"{s}_l"] = np.maximum.reduceat(raw[f"{s}_h"], first), np.minimum.reduceat(raw[f"{s}_l"], first)
    return out


def orb5(B):
    out = []
    for d in range(15, len(B.days)):
        s = B.days[d]
        i, end = int(s[0]), int(s[-1])
        if B.ny_min[i] != 570 or B.c[i] == B.o[i] or not B.atr[i] == B.atr[i]:
            continue
        side = 1 if B.c[i] > B.o[i] else -1
        out.append(sg(i, side, float(B.l[i] if side == 1 else B.h[i]), end, 0.25 * B.atr[i], tgt_r=10.0))
    return out


def volbo(B):
    out = []
    for d in range(15, len(B.days)):
        p = d - 1
        w, end = B.window(d)
        if len(w) == 0 or end < 0:
            continue
        first = int(w[0]) if B.group == "IDX" else int(B.days[d][0])
        open0 = float(B.o[first])
        rng = B.dH[p] - B.dL[p]
        up, dn = open0 + 0.5 * rng, open0 - 0.5 * rng
        start = int(w[0])
        if rng <= 0 or start < 1 or not (dn < B.o[start] < up):
            continue
        for q in w:
            hu, hd = B.h[q] >= up, B.l[q] <= dn
            if hu or hd:
                side = 1 if hu and (not hd or up - B.o[q] <= B.o[q] - dn) else -1
                out.append(sg(start - 1, side, open0, end, 0.5 * B.atr[start - 1], kind="stop", level=float(up if side == 1 else dn), expire=int(w[-1])))
                break
    return out


def rsi2(B):
    out = []
    C = B.dC
    n = len(C)
    r = TI.RB.rsi_arr(C, 2)
    for k in range(200, n - 1):
        s200, s5 = C[k - 199:k + 1].mean(), None
        if not B.datr[k] == B.datr[k]:
            continue
        side = 1 if (C[k] > s200 and r[k] < 10) else (-1 if (C[k] < s200 and r[k] > 90) else 0)
        if not side:
            continue
        j = k + 1
        while j < n - 1 and j - k < 10:
            s5 = C[j - 4:j + 1].mean()
            if (C[j] - s5) * side > 0:
                break
            j += 1
        end = int(min(B.dlast[j] + 1, B.n - 1))
        out.append(dict(sg(B.dlast[k], side, ("atr", float(3.0 * B.datr[k])), end, 0.25 * B.datr[k]), exit_open=True))
    return out


def emacloud(B):
    e5, e12, e34, e50 = (TI.ema(B.c, n) for n in (5, 12, 34, 50))
    out = []
    for d in range(15, len(B.days)):
        w, end = B.window(d)
        if len(w) == 0 or end < 0:
            continue
        for q in w:
            if q < 60 or q >= end or not B.atr[q] == B.atr[q]:
                continue
            up = e34[q] > e50[q] and B.c[q] > e34[q] and e5[q] > e12[q] and e5[q - 1] <= e12[q - 1]
            dn = e34[q] < e50[q] and B.c[q] < e34[q] and e5[q] < e12[q] and e5[q - 1] >= e12[q - 1]
            if not (up or dn):
                continue
            side = 1 if up else -1
            stop = float(min(e34[q], e50[q]) if side == 1 else max(e34[q], e50[q]))
            x, crossed = q + 1, False
            while x < end:
                if (e5[x] - e12[x]) * side < 0:
                    crossed = True
                    break
                x += 1
            out.append(dict(sg(q, side, stop, x + 1 if crossed else end, 0.5 * B.atr[q]), exit_open=crossed))
    return out


def strat212(B):
    _, H, L, C, last = B.htf("H1")
    first = np.concatenate([[0], last[:-1] + 1])
    _, ny_day, _, ny_secs = TI.clock(B.t)
    day = (ny_secs + 7 * 3600) // 86400 if B.group == "FX" else ny_day
    week = (day + 3) // 7
    month = (day.astype("datetime64[D]")).astype("datetime64[M]").astype(np.int64)

    def period_open(key):
        start = np.concatenate([[0], np.flatnonzero(np.diff(key)) + 1])
        return B.o[start][np.searchsorted(start, np.arange(B.n), side="right") - 1]

    od, ow, om = period_open(day), period_open(week), period_open(month)
    atr = TI.sma_atr(H, L, C)
    n = len(C)
    out = []
    for k in range(30, n - 9):
        a, b = k - 2, k - 1                                       # a = the '2' bar, b = the inside bar; the order works during bar k
        two = (H[a] > H[a - 1]) != (L[a] < L[a - 1])
        inside = H[b] <= H[a] and L[b] >= L[a]
        if not (two and inside and atr[b] == atr[b]):
            continue
        q = int(last[b])
        price = B.c[q]
        if price > od[q] and price > ow[q] and price > om[q]:
            side = 1
        elif price < od[q] and price < ow[q] and price < om[q]:
            side = -1
        else:
            continue
        out.append(sg(q, side, float(L[b] if side == 1 else H[b]), int(last[k + 8]), 0.25 * atr[b], kind="stop", level=float(H[b] if side == 1 else L[b]), expire=int(last[k]), tgt_r=2.0))
    return out


def vwaptrend_rows(B, P, delay=0):
    rows = []
    typ = (B.h + B.l + B.c) / 3
    w = np.maximum(B.vol, 1.0)
    for d in range(15, len(B.days)):
        s = B.days[d]
        vwap = np.cumsum(typ[s] * w[s]) / np.cumsum(w[s])
        want = np.sign(B.c[s] - vwap).astype(int)
        end = int(s[-1])
        pos, entry, m, unit = 0, None, None, None
        for j in range(len(s) - 1):
            side = int(want[j])
            if side == 0 or side == pos:
                continue
            x = j + 1 + delay
            if x >= len(s):
                break
            q = int(s[x])
            if pos:
                px = P.bo[q] if pos == 1 else P.ao[q]
                rows.append(TI.trade_row(P, B.name, pos, m, entry, q, px, unit))
            if not B.atr[int(s[j])] == B.atr[int(s[j])]:
                pos = 0
                continue
            pos, m, unit = side, q, 1.5 * float(B.atr[int(s[j])])
            entry = P.ao[q] if side == 1 else P.bo[q]
        if pos:
            rows.append(TI.trade_row(P, B.name, pos, m, entry, end, P.bc[end] if pos == 1 else P.ac[end], unit))
    return rows


GENS = {"ORB5": orb5, "VOLBO": volbo, "RSI2": rsi2, "EMACLOUD": emacloud, "STRAT212": strat212, "VWAPTREND": None}
CELLS = {"FX": ["VOLBO", "RSI2", "EMACLOUD", "STRAT212"], "IDX": ["ORB5", "VWAPTREND", "VOLBO", "RSI2", "EMACLOUD", "STRAT212"]}


def bars_for(cell, group, raw):
    """base bars for a cell: FX uses M15; IDX uses M5 (ORB5, VWAPTREND), M10 (EMACLOUD) or M15 (the rest)."""
    if group == "FX":
        return raw
    if cell in ("ORB5", "VWAPTREND"):
        return raw
    return to_secs(raw, 600 if cell == "EMACLOUD" else 900)


def evaluate(cell, B, P, delay=0):
    if cell == "VWAPTREND":
        return vwaptrend_rows(B, P, delay)
    return TI.simulate(B, P, GENS[cell](B), delay=delay)


def selftest(raws):
    for raw, name, group in raws:
        for cell in CELLS[group]:
            r = bars_for(cell, group, raw)
            B = Bars(r, name, group)
            cut = int(B.n * 0.6)
            B2 = Bars({k: v[:cut] for k, v in r.items()}, name, group)
            if cell == "VWAPTREND":
                a = [x for x in vwaptrend_rows(B, Px(B.raw)) if x["bar"] < cut - 600]
                b = [x for x in vwaptrend_rows(B2, Px(B2.raw)) if x["bar"] < cut - 600]
            else:
                key = lambda x: (x["i"], x["d"], x["kind"], str(x["level"]), str(x["stop"]), str(x["tgt"]))
                a = [key(x) for x in GENS[cell](B) if x["i"] < cut - 600]
                b = [key(x) for x in GENS[cell](B2) if x["i"] < cut - 600]
            assert a == b and a, f"look-ahead or empty: {cell} {name}: {len(a)} vs {len(b)}"
    print("self-test passed: signals identical on cut data (no look-ahead)", flush=True)


def main(fx_old, fx_new, idx_dir):
    load_fx = lambda p: TI.load_fx([fx_old, fx_new], p)
    load_ix = lambda n: TI.load_npz(os.path.join(idx_dir, f"{n}_M5.npz"))
    selftest([(load_fx("EUR_USD"), "EUR_USD", "FX"), (load_ix("NAS100_USD"), "NAS100_USD", "IDX")])
    modes = ["net", "gross", "wide", "late"] + [f"null{k}" for k in range(TI.SEEDS)]
    for group, names, load in (("FX", TI.FX, load_fx), ("IDX", TI.IDX, load_ix)):
        res = {s: {m: [] for m in modes} for s in CELLS[group]}
        for ni, name in enumerate(names):
            raw = load(name)
            for mode in modes:
                if mode in ("net", "late"):
                    r = raw
                elif mode == "gross":
                    r = TI.widen(raw, 0.0)
                elif mode == "wide":
                    r = TI.widen(raw, 1.2)
                else:
                    r = TI.flip(raw, 1000 * ni + int(mode[4:]) + 7)
                made = {}
                for cell in CELLS[group]:
                    br = bars_for(cell, group, r)
                    key = len(br["t"])
                    if key not in made:
                        made[key] = (Bars(br, name, group), Px(br))
                    B, P = made[key]
                    res[cell][mode] += evaluate(cell, B, P, delay=1 if mode == "late" else 0)
            print(f"   done {name}", flush=True)
        TI.report_a(res, group)
        if group == "IDX":
            for cell in CELLS[group]:
                for name in names:
                    g = [r for r in res[cell]["gross"] if r["pair"] == name]
                    n_ = [r for r in res[cell]["net"] if r["pair"] == name]
                    print(f"     {cell:9s} {name:11s} gross: disc {TI.E.stats(TI.E.win(g, *TI.DISC))[0]:+.3f}, hold {TI.E.stats(TI.E.win(g, *TI.HOLD))[0]:+.3f}, fresh {TI.E.stats(TI.E.win(g, *TI.FRESH))[0]:+.3f} | net hold {TI.E.stats(TI.E.win(n_, *TI.HOLD))[0]:+.3f} (n {len(TI.E.win(n_, *TI.HOLD))})")
        sys.stdout.flush()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
