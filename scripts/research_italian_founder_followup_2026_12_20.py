"""
Research, 2026-12-20, FOLLOW-UP to research_italian_founder_2026_12_20.py (same user request). PRE-REGISTERED before any number below was computed; the first script had shown
(a) the video's IBS and Turnaround Tuesday rules positive but with holdout z 1.3 / 1.1, (b) both USD/JPY range breakouts positive after costs in every period (holdout z 2.7, just under the 2.88 bar).
The question here is whether those two survive DATA THEY WERE NOT BUILT ON.

F1 INDEPENDENT HISTORY FOR THE TWO LONG-ONLY RULES (Yahoo daily ^NDX 1985-, ^GSPC, ^DJI, ^GDAXI 1987-; 1990-2008, 2009-2015, 2016-2026).
   IBS (video rule on daily bars): IBS = (close - low) / (high - low) of the day; flat and IBS < 0.10 -> buy at that close; later close with IBS > 0.5 -> sell at that close. (Deciding at the close stands in for 15:55.)
   Note: an IBS rule was ruled out on 2026-10-31 (a different exit: sell the next morning, line 0.2, M15, p 0.11 on 2006-15). This exit (hold until IBS > 0.5) is the video's; it is tested because the user asked.
   TT (video rule approximated on daily bars): Monday open below the mean of the previous 40 closes -> buy the Monday open, sell the Tuesday close. Null for TT = every Monday open to Tuesday close.
   NULL (drift-matched): the same holding length from every other day (IBS), every Monday (TT). R = P&L / (1.5 x the 14-day ATR before entry). Cost proxies: 0.03% round trip (spread / commission proxy; Yahoo has no
   bid / ask) and financing 0.02% per night; the pass bar uses BOTH subtracted.
   PASS = pooled net-of-both-costs mean R > 0 in 1990-2008 AND in 2009-2015 with the drift-matched excess z > 2.24 (K = 2 rules, alpha 0.05/2) on 1990-2015 combined. Indices pooled at trade level (they overlap in time: SEs are
   date-clustered).
F2 THE RANGE BREAKOUTS ON PAIRS THE VIDEO DID NOT USE (OANDA M5 2016-): EUR_USD, GBP_USD, AUD_USD, USD_CAD, USD_CHF (non-JPY) and EUR_JPY, GBP_JPY (JPY crosses), with S3 and S6 EXACTLY as in the first script (no tuning).
   Per group (non-JPY, JPY crosses) and rule: pooled net R by period, 10 sign-flip surrogates per pair, K = 4 groups-by-rule, z > 2.50 on 2021-25 for 'replicates'.
   Descriptive on USD_JPY (not a test): year-by-year net R, long versus short, and the correlation of S3 and S6 daily results (they share the move from 03:00 to 06:00).
Run: venv/Scripts/python.exe scripts/research_italian_founder_followup_2026_12_20.py <dir with the M5 files>
"""
import json
import math
import os
import sys
import urllib.request
from datetime import datetime, timezone
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import research_italian_founder_2026_12_20 as M  # noqa: E402

T, TI, C = M.T, M.TI, M.C
SEEDS = 10
COST_RT, FIN = 0.0003, 0.0002
YPER = (("1990-2008", "1990-01-01", "2009-01-01"), ("2009-2015", "2009-01-01", "2016-01-01"), ("1990-2015", "1990-01-01", "2016-01-01"), ("2016-2026", "2016-01-01", "2027-01-01"))
FXPER = (("2016-20", "2016-01-01", "2021-01-01"), ("2021-25", "2021-01-01", "2025-10-01"), ("2025-26", "2025-10-01", "2027-01-01"), ("last 12 mo", "2025-12-21", "2027-01-01"))
NONJPY, JPYX = ("EUR_USD", "GBP_USD", "AUD_USD", "USD_CAD", "USD_CHF"), ("EUR_JPY", "GBP_JPY")
RULES = {"S3": (180, 360, 1080, 1.0, None, "none"), "S6": (0, 360, 1260, 1.0, None, "none")}


# ------------------------------------------------------------------ F1
def yahoo(sym):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1=473385600&period2=1798761600&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    d = json.load(urllib.request.urlopen(req, timeout=60))["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    rows = [(datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d"), o, h, l, c) for t, o, h, l, c in zip(d["timestamp"], q["open"], q["high"], q["low"], q["close"]) if None not in (o, h, l, c)]
    dates, o, h, l, c = zip(*rows)
    return list(dates), np.array(o), np.array(h), np.array(l), np.array(c)


def atr_before(h, l, c):
    pc = np.concatenate([[c[0]], c[:-1]])
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    cs = np.concatenate([[0.0], np.cumsum(tr)])
    a = np.full(len(c), np.nan)
    a[14:] = (cs[14:-1] - cs[:-15]) / 14
    return a


def make_row(dates, i0, i1, entry, px, risk, null):
    nights = (datetime.fromisoformat(dates[i1]) - datetime.fromisoformat(dates[i0])).days
    cost = COST_RT * entry + FIN * nights * entry
    return {"date": dates[i0], "R": (px - entry) / risk, "Rg": (px - entry) / risk, "Rn": (px - entry - cost) / risk, "ret": (px - entry) / entry, "null": null}


def ibs_daily(sym):
    dates, o, h, l, c = yahoo(sym)
    atr = atr_before(h, l, c)
    rng = h - l
    ibs = np.where(rng > 0, (c - l) / np.where(rng > 0, rng, 1), np.nan)
    n = len(c)
    rows, pos, cache = [], None, {}
    for i in range(15, n):
        if not np.isfinite(ibs[i]):
            continue
        if pos is None:
            if ibs[i] < 0.10:
                pos = i
        elif ibs[i] > 0.5:
            hold = i - pos
            if hold not in cache:
                j = np.arange(15, n - hold)
                cache[hold] = float(np.nanmean((c[j + hold] - c[j]) / (1.5 * atr[j])))
            rows.append(make_row(dates, pos, i, c[pos], c[i], 1.5 * atr[pos], cache[hold]))
            pos = None
    return rows


def tt_daily(sym):
    dates, o, h, l, c = yahoo(sym)
    atr = atr_before(h, l, c)
    cc = np.concatenate([[0.0], np.cumsum(c)])
    n = len(c)
    wd = np.array([datetime.fromisoformat(d).weekday() for d in dates])
    rows, allm = [], []
    for i in range(41, n - 1):
        if wd[i] != 0 or wd[i + 1] != 1 or not np.isfinite(atr[i]):
            continue
        sma = (cc[i] - cc[i - 40]) / 40                              # the 40 closes before Monday
        risk = 1.5 * atr[i]
        allm.append((c[i + 1] - o[i]) / risk)
        if o[i] < sma:
            rows.append(make_row(dates, i, i + 1, o[i], c[i + 1], risk, 0.0))
    nm = float(np.mean(allm))
    for r in rows:
        r["null"] = nm
    return rows


def f1():
    print("######## F1: INDEPENDENT DAILY HISTORY FOR THE TWO LONG-ONLY RULES ########")
    for rule, fn, syms in (("IBS", ibs_daily, ("^NDX", "^GSPC", "^DJI")), ("TT", tt_daily, ("^GDAXI", "^NDX", "^GSPC", "^DJI"))):
        allrows = []
        print(f"\n   {rule}: pooled over {', '.join(syms)}")
        print("   symbol   period       |     n | gross R (se)    | drift-matched excess (z) | net R after cost+financing | win | mean ret % | claim")
        for sym in syms + ("POOLED",):
            rows = allrows if sym == "POOLED" else fn(sym)
            if sym != "POOLED":
                for r in rows:
                    r["sym"] = sym
                allrows += rows
            for plab, a, b in YPER:
                w = [r for r in rows if a <= r["date"] < b]
                if not w:
                    continue
                gm, gse, n = T.stats([{"date": r["date"], "R": r["Rg"]} for r in w])
                em, ese, _ = T.stats([{"date": r["date"], "R": r["Rg"] - r["null"]} for r in w])
                nm = T.stats([{"date": r["date"], "R": r["Rn"]} for r in w])[0]
                win = np.mean([r["Rg"] > 0 for r in w]) * 100
                print(f"   {sym:8s} {plab:12s} | {n:5d} | {gm:+.3f} ({gse:.3f}) | {em:+.3f} (z {em / ese if ese > 0 else float('nan'):+.1f})        | {nm:+.3f}                      | {win:3.0f}% | {np.mean([r['ret'] for r in w]) * 100:+.3f}")
        w = [r for r in allrows if "1990-01-01" <= r["date"] < "2016-01-01"]
        pm = T.stats([{"date": r["date"], "R": r["Rn"]} for r in w])[0]
        em, ese, n = T.stats([{"date": r["date"], "R": r["Rn"] - r["null"]} for r in w])
        by = {}
        for lab, a, b in YPER[:2]:
            by[lab] = T.stats([{"date": r["date"], "R": r["Rn"]} for r in allrows if a <= r["date"] < b])[0]
        z = em / ese if ese > 0 else float("nan")
        ok = by["1990-2008"] > 0 and by["2009-2015"] > 0 and z > 2.24
        print(f"   {rule} replication 1990-2015 (net of cost and financing): net {pm:+.3f} R, excess over matched days {em:+.3f} (z {z:+.1f}, n {n}); 1990-2008 {by['1990-2008']:+.3f}, 2009-2015 {by['2009-2015']:+.3f} -> {'PASS' if ok else 'FAIL'}")


# ------------------------------------------------------------------ F2
def fx_task(args):
    pair, rule, key = args
    raw = M.load(pair)
    opt = RULES[rule]
    X = raw if key == "net" else TI.widen(raw, 0.0) if key == "gross" else TI.widen(raw, 1.2) if key == "stress" else C.qflip(raw, 977 + sum(map(ord, pair)) + 31 * int(key[4:]))
    return pair, rule, key, M.range_breakout(X, opt)


def f2(m5dir):
    print("\n######## F2: THE RANGE BREAKOUTS ON PAIRS THE VIDEO DID NOT USE (K=4, z > 2.50) ########")
    pairs = [p for p in NONJPY + JPYX if os.path.exists(os.path.join(m5dir, f"{p}_M5.npz"))]
    missing = [p for p in NONJPY + JPYX if p not in pairs]
    if missing:
        print(f"   missing data (not tested): {missing}")
    keys = ["net", "gross", "stress"] + [f"null{k}" for k in range(SEEDS)]
    jobs = [(p, r, k) for p in pairs for r in RULES for k in keys] + [("USD_JPY", r, k) for r in RULES for k in ["net"]]
    with Pool(min(8, os.cpu_count() or 2), initializer=M.set_dir, initargs=(dict(m5=m5dir),)) as pool:
        out = {}
        for pair, rule, key, tr in pool.map(fx_task, jobs):
            out[(pair, rule, key)] = tr
    print("   group / rule          period     |     n | net R (se)      | +20% spr | gross-null edge (z) | win | PF   | per-pair net R")
    results = []
    for rule in RULES:
        for gname, grp in (("non-JPY pairs", NONJPY), ("JPY crosses", JPYX)):
            gp = [p for p in grp if p in pairs]
            if not gp:
                continue
            for plab, a, b in FXPER:
                def sel(key, ps=gp):
                    return [r for p in ps for r in out[(p, rule, key)] if a <= r["date"] < b]
                mm, se, n = T.stats(sel("net"))
                x = np.array([r["R"] for r in sel("net")])
                nulls = [T.stats(sel(f"null{k}"))[0] for k in range(SEEDS)]
                edge = T.stats(sel("gross"))[0] - float(np.nanmean(nulls))
                z = edge / math.sqrt(se ** 2 + float(np.nanstd(nulls)) ** 2) if n > 1 else float("nan")
                per = " ".join(f"{p[:3]}{p[4:7] if p[3] == '_' else ''}:{T.stats([r for r in out[(p, rule, 'net')] if a <= r['date'] < b])[0]:+.2f}" for p in gp)
                print(f"   {gname + ' ' + rule:21s} {plab:10s} | {n:5d} | {mm:+.3f} ({se:.3f}) | {T.stats(sel('stress'))[0]:+.3f} | {edge:+.3f} (z {z:+.1f})     | {100 * np.mean(x > 0):3.0f}% | {M.pf(x):4.2f} | {per}")
                results.append((gname, rule, plab, mm, z))
    print("\n   VERDICT F2:")
    for gname in ("non-JPY pairs", "JPY crosses"):
        for rule in RULES:
            rr = {r[2]: r for r in results if r[0] == gname and r[1] == rule}
            if "2021-25" in rr:
                h, d = rr["2021-25"], rr["2016-20"]
                print(f"   {gname} {rule}: replicates = {'YES' if (h[4] > 2.5 and h[3] > 0 and d[3] > 0) else 'NO'} (2016-20 {d[3]:+.3f}, 2021-25 {h[3]:+.3f} z {h[4]:+.1f})")
    # descriptive USD_JPY
    print("\n   USD_JPY descriptive (not a test): year-by-year net R and long versus short")
    X = M.load("USD_JPY")
    for rule, opt in RULES.items():
        p = M.prep(X)
        tr = out[("USD_JPY", rule, "net")]
        by = {}
        for r in tr:
            by.setdefault(r["date"][:4], []).append(r["R"])
        print(f"   {rule} by year: " + "  ".join(f"{y} {np.mean(v):+.2f}({len(v)})" for y, v in sorted(by.items())))
    s3, s6 = ({r["date"]: r["R"] for r in out[("USD_JPY", k, "net")]} for k in ("S3", "S6"))
    common = sorted(set(s3) & set(s6))
    print(f"   S3 vs S6: {len(common)} common days, correlation of daily R {np.corrcoef([s3[d] for d in common], [s6[d] for d in common])[0, 1]:+.2f}")


def long_short_split(m5dir):
    """direction of each S3 / S6 trade on USD_JPY (re-run with the side recorded)."""
    X = M.load("USD_JPY")
    print("\n   USD_JPY long vs short (net R, 2016-26): ", end="")
    for rule, (r0, r1, out_min, stop_f, tgt, trend) in RULES.items():
        p = M.prep(X)
        res = {1: [], -1: []}
        ao, bo, ah, bl = X["ask_o"], X["bid_o"], X["ask_h"], X["bid_l"]
        for di in range(len(p.ud)):
            if p.wd[di] >= 5:
                continue
            s, e = p.first[di], p.ends[di]
            sm = p.smin[s:e]
            rb, wb = np.flatnonzero((sm >= r0) & (sm < r1)), np.flatnonzero((sm >= r1) & (sm < out_min))
            if len(rb) < 0.8 * ((r1 - r0) // 5) or len(wb) < 5:
                continue
            H, L = p.mh[s + rb].max(), p.ml[s + rb].min()
            width = H - L
            if width <= 0:
                continue
            last = s + int(wb[-1])
            for k in (s + wb).tolist():
                up, dn = ah[k] >= H, bl[k] <= L
                if up and dn:
                    up = abs(ao[k] - H) <= abs(bo[k] - L)
                    dn = not up
                if up or dn:
                    d = 1 if up else -1
                    entry = max(H, ao[k]) if up else min(L, bo[k])
                    stop = entry - d * width
                    px = C.walk(X, d, k, entry, stop, None, last, True)
                    res[d].append((px - entry) * d / (entry - stop) / d if False else (px - entry) * d / ((entry - stop) * d))
                    break
        print(f"{rule}: long {np.mean(res[1]):+.3f} (n {len(res[1])}), short {np.mean(res[-1]):+.3f} (n {len(res[-1])});  ", end="")
    print()


def main(m5dir):
    M.set_dir(dict(m5=m5dir))
    f1()
    f2(m5dir)
    long_short_split(m5dir)


if __name__ == "__main__":
    main(sys.argv[1])
