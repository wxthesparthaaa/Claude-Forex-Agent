"""
Research, 2026-12-10 (user: "review this idea and test": video by fxtradewithpat, "18 year trader's strategy", 14.2k likes / 9.5k saves / ~3k shares, gold 5-minute chart).
PRE-REGISTERED before any number was computed. Narration (read from the burned-in captions): "it starts with one 15 minute candle at 9:30 AM Eastern. I mark out the
high [and low] of the first 15 minute candle, that becomes my opening range. Then I drop to the 5 minute chart and wait. I need price to break and actually close outside
that range. Close above it, I'm looking for buys; close below it, sells. Still chopping inside? No trade. But the breakout alone isn't enough, I want the trend on my side,
so I'm only buying above the 200 period EMA. Then I wait for price to pull back to an obvious flip zone, an area that acted as resistance that's now support. That's where
I want my entry, stops below the zone, and my target is the next obvious level above the range."

RULE (XAU_USD, M5 real bid / ask 2016-01..2026-12-10, New York time; shorts mirrored):
  1. Range = M5 bars 09:30, 09:35, 09:40 (the first 15-minute candle), mid high / low; width = high - low.
  2. From 09:45 the FIRST M5 bar whose mid close is outside the range is the breakout. TREND: long only if that close is above the EMA(200) of M5 mid closes, short only if below;
     a breakout against the EMA means no trade that day (only the first breakout counts).
  3. Flip zone = the broken edge with depth Z x width (long: [high - Z*width, high]). Z in {0.25, 0.5}.
  4. Entry: limit at the near edge, filled on the first later bar touching it (at the open if it opens through); cancelled by a close beyond the far edge or after 12:00 New York.
     Stop = far edge of the zone. A stop and entry in the same bar = loss; the target can NOT count inside the fill bar (the 2026-12-10 caveman look-ahead lesson).
  5. Target: LEVEL = the next obvious level beyond the range: the nearest of (previous New York day's high, swing highs = M5 mid high above the 3 bars on each side,
     confirmed before 09:30, from the previous 3 sessions) above the range high (long; mirrored for shorts); skipped if under 1R from the entry or if none exists.
     Or 2R. Anything open at 15:55 New York is closed at the bid / ask.
FAMILY (gold): 2 depths x 2 targets = 4, alpha 0.05/4 (z > 2.50). Periods: discovery 2016-20, holdout 2021-01..2025-09, fresh 2025-10 on; last 12 months printed.
REFERENCE (not in the family): the same without the EMA filter; the same rule on NAS100 / SPX500 / US30 (12 cells, printed only).
NULL: 10 sign-flip surrogates at zero spread. REAL EDGE = holdout gross-null z > 2.50, discovery gross-null > 0, holdout net > 0 also with +20% spread, n >= 100.
DISCLOSURE: 'obvious flip zone' and 'next obvious level' are my mechanical reading of chart calls.
FIX 2026-12-11 (found on the commodities run of research_video_ideas_fx_majors_2026_12_10.py): the stop is computed (range edge - Z x width), so when it
  coincides with the entry tick the risk came out as ~1e-16 instead of 0 and one trade could score ~1e9 R (seen only in zero-spread gross / null columns).
  Trades with risk <= 1e-9 x price are now skipped. The gold results in GOLD_ORB_EMA_2026_12_10.txt were produced before this fix; they showed no such value.
Run: venv/Scripts/python.exe scripts/research_gold_orb_ema_2026_12_10.py <gold M5 dir> <index M5 dir>
"""
import math
import os
import sys
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import research_tight_stop_R_2026_12_08 as T  # noqa: E402

TI = T.TI
SEEDS, Z_NEEDED = 10, 2.50
PER = T.PER + (("last 12 mo", "2025-12-10", "2026-12-11"),)


def ema(x, n=200):
    a = 2.0 / (n + 1)
    out = np.empty_like(x)
    m = x[0]
    for i, v in enumerate(x.tolist()):
        m = m + a * (v - m)
        out[i] = m
    return out


def swings(h, l, n=3):
    hi, lo = np.zeros(len(h), bool), np.zeros(len(l), bool)
    for k in range(1, n + 1):
        pass
    from numpy.lib.stride_tricks import sliding_window_view as sw
    if len(h) > 2 * n + 1:
        wh, wl = sw(h, 2 * n + 1), sw(l, 2 * n + 1)
        c = np.arange(n, len(h) - n)
        hi[c] = (h[c] >= wh.max(axis=1)) & (h[c] > np.maximum(wh[:, :n].max(axis=1), -np.inf))
        lo[c] = (l[c] <= wl.min(axis=1)) & (l[c] < wl[:, :n].min(axis=1))
    return hi, lo


def simulate(raw, Z, tgt, use_ema=True):
    t = raw["t"]
    ny_min, ny_day, _, _ = TI.clock(t)
    wd = (ny_day + 3) % 7
    bo, bh, bl, bc = (raw["bid_" + k] for k in "ohlc")
    ao, ah, al, ac = (raw["ask_" + k] for k in "ohlc")
    mh, ml, mc = (bh + ah) / 2, (bl + al) / 2, (bc + ac) / 2
    e200 = ema(mc)
    shi, slo = swings(mh, ml)
    ud, first = np.unique(ny_day, return_index=True)
    ends = np.concatenate([first[1:], [len(ny_day)]])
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
        width = rh - rl
        if width <= 0:
            continue
        j, d = p + 3, 0
        while j < e and ny_min[j] <= 955:
            if mc[j] > rh:
                d = 1
                break
            if mc[j] < rl:
                d = -1
                break
            j += 1
        if d == 0 or j + 1 >= e:
            continue
        if use_ema and (mc[j] - e200[j]) * d <= 0:
            continue
        last = j
        while last + 1 < e and ny_min[last + 1] <= 955:
            last += 1
        top, bot = (rh, rh - Z * width) if d == 1 else (rl + Z * width, rl)
        far = bot if d == 1 else top
        fill_bar = entry = None
        for k in range(j + 1, last + 1):
            if ny_min[k] > 720:
                break
            if (d == 1 and mc[k] < far) or (d == -1 and mc[k] > far):
                break
            if d == 1 and al[k] <= top:
                fill_bar, entry = k, min(top, ao[k])
                break
            if d == -1 and bh[k] >= bot:
                fill_bar, entry = k, max(bot, bo[k])
                break
        if fill_bar is None:
            continue
        stop = far
        risk = (entry - stop) * d
        if risk <= 1e-9 * abs(entry):                          # zero risk up to floating-point noise (fix 2026-12-11)
            continue
        if tgt == "LEVEL":
            s3 = first[di - 3]
            prev_s, prev_e = first[di - 1], first[di]
            conf_end = p - 3                                  # swing confirmed 3 bars later, before 09:30
            if d == 1:
                cands = list(mh[s3:conf_end][shi[s3:conf_end]]) + [mh[prev_s:prev_e].max()]
                cands = [c for c in cands if c > rh]
                target = min(cands) if cands else None
            else:
                cands = list(ml[s3:conf_end][slo[s3:conf_end]]) + [ml[prev_s:prev_e].min()]
                cands = [c for c in cands if c < rl]
                target = max(cands) if cands else None
            if target is None or (target - entry) * d < risk:
                continue
        else:
            target = entry + d * 2 * risk
        k = fill_bar
        while True:
            if (d == 1 and bl[k] <= stop) or (d == -1 and ah[k] >= stop):
                gap = bo[k] if d == 1 else ao[k]
                px = (min(stop, gap) if d == 1 else max(stop, gap)) if k > fill_bar else stop
                break
            if k > fill_bar and ((d == 1 and bh[k] >= target) or (d == -1 and al[k] <= target)):
                px = max(target, bo[k]) if d == 1 else min(target, ao[k])
                break
            if k >= last:
                px = bc[k] if d == 1 else ac[k]
                break
            k += 1
        out.append({"date": datetime.fromtimestamp(int(t[p]), timezone.utc).date().isoformat(), "R": (px - entry) * d / risk})
    return out


def report(label, res):
    keep = {}
    for plab, a, b in PER:
        w = {k: [r for r in v if a <= r["date"] < b] for k, v in res.items()}
        m, se, n = T.stats(w["net"])
        nulls = [T.stats(w[f"null{k}"])[0] for k in range(SEEDS)]
        edge = T.stats(w["gross"])[0] - float(np.nanmean(nulls))
        z = edge / math.sqrt(se ** 2 + float(np.nanstd(nulls)) ** 2) if n > 1 else float("nan")
        x = np.array([r["R"] for r in w["net"]])
        keep[plab] = {"n": n, "net": m, "stress": T.stats(w["stress"])[0], "edge": edge, "z": z}
        print(f"   {label if plab == PER[0][0] else '':28s} {plab:10s} | {n:4d} | {m:+.3f} ({se:.3f}) | {keep[plab]['stress']:+.3f} | {edge:+.3f} (z {z:+.1f}) | "
              f"{100 * np.mean(x > 0) if n else 0:3.0f}% | {x[x > 0].mean() if (x > 0).any() else 0:+.2f}", flush=True)
    return keep


def run(raw, seed0, cells):
    versions = {"net": raw, "gross": TI.widen(raw, 0.0), "stress": TI.widen(raw, 1.2)}
    for k in range(SEEDS):
        versions[f"null{k}"] = TI.flip(raw, 31 * k + seed0)
    out = []
    for label, Z, tgt, ema_on in cells:
        res = {k: simulate(X, Z, tgt, ema_on) for k, X in versions.items()}
        out.append((label, report(label, res)))
    return out


HEAD = "   cell                         period     |    n | net R (se)      | +20% spr | gross-null      | win | avg win"


def main(xau_dir, idx_dir):
    cells = [(f"EMA zone {Z} target {t}", Z, t, True) for Z in (0.25, 0.5) for t in ("LEVEL", "2R")]
    print(f"######## XAU_USD (the video's market) ########\n{HEAD}")
    gold = run(TI.load_npz(os.path.join(xau_dir, "XAU_USD_M5.npz")), 7, cells + [(f"no EMA zone {Z} target {t} (ref)", Z, t, False) for Z in (0.25,) for t in ("LEVEL", "2R")])
    for name in ("NAS100_USD", "SPX500_USD", "US30_USD"):
        print(f"\n######## {name} (reference) ########\n{HEAD}")
        run(TI.load_npz(os.path.join(idx_dir, f"{name}_M5.npz")), len(name), cells)
    print("\n######## VERDICT (gold family, K=4) ########")
    fam = gold[:4]
    real = [l for l, k in fam if k["2021-25"]["z"] > Z_NEEDED and k["2016-20"]["edge"] > 0 and k["2021-25"]["net"] > 0 and k["2021-25"]["stress"] > 0 and k["2021-25"]["n"] >= 100]
    print(f"   REAL EDGE: {real or 'NONE'}")
    for l, k in fam:
        print(f"   {l}: 2016-20 {k['2016-20']['net']:+.3f} | 2021-25 {k['2021-25']['net']:+.3f} | since 2025-10 {k['2025-26']['net']:+.3f} | last 12 mo {k['last 12 mo']['net']:+.3f} (n {k['last 12 mo']['n']})")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
