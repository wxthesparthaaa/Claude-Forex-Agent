"""Daily research 2026-12-04: WEEKEND GAP ON STOCK-INDEX CFDs (fade or follow into Monday).

PRE-REGISTERED (written and committed before any data was fetched or any result seen).

Never tested here: weekend gaps were tested on FX and crypto only (RESEARCH_INDEX line 19), the cash-open gap on US/European
indices was dropped, and the weekend Bitcoin move was tested as a LEAD for Monday index direction. This tests the index CFDs'
OWN weekend gap.

Mechanism (one sentence): index futures/CFDs reopen on Sunday evening in very thin, mostly Asian/retail liquidity, so the price
gap that carries weekend news may overshoot (and partly revert, FADE) or under-react (and continue, FOLLOW) before the
European and US cash markets open on Monday.

Data: OANDA H1 bid/ask/mid (UTC-aligned) 2016-01-01 .. latest complete bar, 16 index CFDs: SPX500 NAS100 US30 US2000 DE30 UK100
(not on this account's list -> skipped if absent) FR40 EU50 NL25 CH20 ESPIX JP225(USD) HK33 CHINAH CN50 SG30 AU200 (JP225Y dropped
as a duplicate of JP225).

Rule (causal):
- Friday close F = mid close of the last H1 bar before a gap of more than 24 hours that starts on a Friday (UTC).
- ATR = mean of the 20 previous complete UTC-weekday daily true ranges built from H1 mids, all ending at or before F.
- Entry bar = first H1 bar of the new week starting at or after Monday 01:00 UTC (after the rollover spreads; must start on Monday).
  Gap G = (mid open of the entry bar - F) / ATR; trade only when |G| >= 0.25.
- FADE: direction = -sign(G); FOLLOW: direction = +sign(G). Fill at the entry bar's open, ask for longs / bid for shorts.
- Stop 1.0 x ATR from the fill (checked on bid lows for longs / ask highs for shorts, from the entry bar on; stop checked first).
- Exit E1: open of the first bar starting at or after Monday 07:00 UTC (before the European cash open);
  Exit E2: open of the first bar starting at or after Monday 13:00 UTC (before the US cash open). Bid for longs / ask for shorts.
  Exit must be on the same Monday, otherwise the trade is skipped. No daily rollover is crossed, so no financing.
- R = (exit - fill) * dir / (1.0 x ATR).

Cells (K = 4, alpha = 0.05 / 4 = 0.0125 one-sided): FADE-E1, FADE-E2, FOLLOW-E1, FOLLOW-E2. Primary hypothesis: FADE.
Periods: discovery 2016-01..2020-12; HOLDOUT 2021-01..2025-09; FRESH 2025-10..now. Inference: trades on the same weekend share a
date, so the statistic is the mean over WEEKENDS of the per-weekend average R (one-sided t-test across weekends).
Decision rule: a cell PASSES the practice-trial bar if holdout net mean R > 0 with >= 300 trades, fresh > 0, +20% spread > 0,
one-bar delayed entry (02:00 UTC bar, same signal) > 0, and >= ~5 trades a week; it passes the SHIPPING bar if additionally
p < 0.0125 and both chronological halves of the holdout are positive. Otherwise RULED OUT.
Self-tests: (1) random walk with the same bar volatility and constant spread: gross mean R must be about 0; (2) a peeking rule
that picks the direction from the realised exit price must be strongly positive.
Expected trades per week (stated before the run): about 16 instruments x roughly half the weekends -> about 6-9 a week.
"""
import json
import math
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import numpy as np
from scipy import stats

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "src"))
from oanda_client import OandaClient

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/research/h1idx"
INSTR = ["SPX500_USD", "NAS100_USD", "US30_USD", "US2000_USD", "DE30_EUR", "UK100_GBP", "FR40_EUR", "EU50_EUR", "NL25_EUR",
         "CH20_CHF", "ESPIX_EUR", "JP225_USD", "HK33_HKD", "CHINAH_HKD", "CN50_USD", "SG30_SGD", "AU200_AUD"]
START = "2016-01-01T00:00:00Z"
THRESH, STOP_ATR = 0.25, 1.0
DISC_END, HOLD_END = datetime(2021, 1, 1, tzinfo=timezone.utc), datetime(2025, 10, 1, tzinfo=timezone.utc)


def fetch(client, inst):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"{inst}_H1.json")
    if os.path.exists(path):
        return json.load(open(path))
    out, frm = [], START
    while True:
        for _ in range(10):
            try:
                got = client._request("GET", f"/v3/instruments/{inst}/candles", params={
                    "granularity": "H1", "price": "MBA", "from": frm, "count": 5000,
                    "alignmentTimezone": "UTC", "dailyAlignment": 0}).get("candles", [])
                break
            except Exception as e:
                print(f"  retry {inst}: {e}", flush=True)
                time.sleep(25)
        else:
            raise RuntimeError(f"fetch failed {inst} {frm}")
        got = [c for c in got if c.get("complete") and (not out or c["time"] > out[-1]["time"])]
        if not got:
            break
        out.extend(got)
        frm = got[-1]["time"]
        if len(got) < 100:
            break
        time.sleep(0.3)
    json.dump(out, open(path, "w"))
    return out


def to_arrays(cs):
    t = np.array([datetime.fromisoformat(c["time"][:19]).replace(tzinfo=timezone.utc) for c in cs])
    g = lambda k, f: np.array([float(c[k][f]) for c in cs])
    return dict(t=t, mo=g("mid", "o"), mh=g("mid", "h"), ml=g("mid", "l"), mc=g("mid", "c"),
                bo=g("bid", "o"), bl=g("bid", "l"), ao=g("ask", "o"), ah=g("ask", "h"))


def daily_atr(d):
    """Per UTC weekday date: true range from H1 mids; returns {date: TR} in order."""
    days = {}
    for i, t in enumerate(d["t"]):
        if t.weekday() >= 5:
            continue
        k = t.date()
        h, l, c = d["mh"][i], d["ml"][i], d["mc"][i]
        if k not in days:
            days[k] = [h, l, c]
        else:
            days[k][0] = max(days[k][0], h); days[k][1] = min(days[k][1], l); days[k][2] = c
    keys = sorted(days)
    tr, prev_c = {}, None
    for k in keys:
        h, l, c = days[k]
        tr[k] = max(h - l, abs(h - prev_c), abs(l - prev_c)) if prev_c is not None else h - l
        prev_c = c
    return keys, tr


def trades(d, inst, delay=0, spread_mult=1.0, peek=False):
    keys, tr = daily_atr(d)
    t = d["t"]
    out = []
    for i in range(1, len(t)):
        if (t[i] - t[i - 1]) <= timedelta(hours=24) or t[i - 1].weekday() != 4:
            continue
        fri_close, fri_date = d["mc"][i - 1], t[i - 1].date()
        prior = [k for k in keys if k <= fri_date][-20:]
        if len(prior) < 20:
            continue
        atr = float(np.mean([tr[k] for k in prior]))
        if atr <= 0:
            continue
        # entry bar: first bar starting on Monday at/after 01:00 UTC
        j = i
        while j < len(t) and not (t[j].weekday() == 0 and t[j].hour >= 1):
            j += 1
            if j < len(t) and (t[j] - t[i]) > timedelta(days=3):
                break
        if j >= len(t) or t[j].weekday() != 0 or t[j].hour >= 7:
            continue
        gap = (d["mo"][j] - fri_close) / atr
        if abs(gap) < THRESH:
            continue
        je = j + delay
        if je >= len(t) or t[je].date() != t[j].date():
            continue
        res = {}
        for name, hh in (("E1", 7), ("E2", 13)):
            k = je
            while k < len(t) and t[k].date() == t[j].date() and t[k].hour < hh:
                k += 1
            if k >= len(t) or t[k].date() != t[j].date() or k <= je:
                res[name] = None
                continue
            for mode in ("FADE", "FOLLOW"):
                dr = -np.sign(gap) if mode == "FADE" else np.sign(gap)
                if peek:
                    dr = np.sign(d["mo"][k] - d["mo"][je]) or 1.0
                half_extra = lambda a, b: (a - b) / 2 * (spread_mult - 1)
                if dr > 0:
                    fill = d["ao"][je] + half_extra(d["ao"][je], d["bo"][je])
                    stop = fill - STOP_ATR * atr
                    hit = np.where(d["bl"][je:k] <= stop)[0]
                    px = stop if len(hit) else d["bo"][k] - half_extra(d["ao"][k], d["bo"][k])
                    gross_px = d["mo"][k] if not len(hit) else stop + (d["ao"][je] - d["bo"][je]) / 2
                    gross = (gross_px - d["mo"][je]) / (STOP_ATR * atr)
                else:
                    fill = d["bo"][je] - half_extra(d["ao"][je], d["bo"][je])
                    stop = fill + STOP_ATR * atr
                    hit = np.where(d["ah"][je:k] >= stop)[0]
                    px = stop if len(hit) else d["ao"][k] + half_extra(d["ao"][k], d["bo"][k])
                    gross_px = d["mo"][k] if not len(hit) else stop - (d["ao"][je] - d["bo"][je]) / 2
                    gross = (d["mo"][je] - gross_px) / (STOP_ATR * atr)
                net = (px - fill) * dr / (STOP_ATR * atr)
                out.append(dict(inst=inst, date=t[j].date().isoformat(), when=t[j], cell=f"{mode}-{name}",
                                net=float(net), gross=float(gross), gap=float(gap), stopped=bool(len(hit))))
    return out


def summarize(rows, label):
    if not rows:
        return dict(n=0, mean=float("nan"), p=float("nan"), weeks=0)
    by = {}
    for r in rows:
        by.setdefault(r["date"], []).append(r["net"])
    wk = np.array([np.mean(v) for v in by.values()])
    m = float(np.mean([r["net"] for r in rows]))
    if len(wk) > 2 and wk.std(ddof=1) > 0:
        tt = wk.mean() / (wk.std(ddof=1) / math.sqrt(len(wk)))
        p = float(1 - stats.t.cdf(tt, len(wk) - 1))
    else:
        p = float("nan")
    return dict(n=len(rows), mean=m, p=p, weeks=len(wk), gross=float(np.mean([r["gross"] for r in rows])))


def period(r):
    w = r["when"]
    return "disc" if w < DISC_END else ("hold" if w < HOLD_END else "fresh")


def random_walk(d, seed):
    rng = np.random.default_rng(seed)
    n = len(d["t"])
    sd = float(np.nanstd(np.diff(np.log(d["mc"]))))
    lvl = d["mc"][0] * np.exp(np.cumsum(rng.normal(0, sd, n)))
    sp = float(np.median(d["ao"] - d["bo"]))
    mo = np.concatenate([[d["mc"][0]], lvl[:-1]])
    hi = np.maximum(mo, lvl) * np.exp(np.abs(rng.normal(0, sd / 2, n)))
    lo = np.minimum(mo, lvl) * np.exp(-np.abs(rng.normal(0, sd / 2, n)))
    return dict(t=d["t"], mo=mo, mh=hi, ml=lo, mc=lvl, bo=mo - sp / 2, bl=lo - sp / 2, ao=mo + sp / 2, ah=hi + sp / 2)


def main():
    client = OandaClient()
    data = {}
    for inst in INSTR:
        try:
            cs = fetch(client, inst)
        except Exception as e:
            if "Invalid value specified for 'instrument'" in str(e) or "400" in str(e):
                print(f"{inst}: not available on this account, skipped (disclosed)")
                continue
            raise
        if not cs:
            print(f"{inst}: no data, skipped")
            continue
        data[inst] = to_arrays(cs)
        print(inst, len(cs), cs[0]["time"][:10], cs[-1]["time"][:16], flush=True)
    base, plus20, delayed, rw, pk = [], [], [], [], []
    for s, (inst, d) in enumerate(data.items()):
        base += trades(d, inst)
        plus20 += trades(d, inst, spread_mult=1.2)
        delayed += trades(d, inst, delay=1)
        rw += trades(random_walk(d, s), inst)
        pk += trades(d, inst, peek=True)
    last = max(r["when"] for r in base)
    total_weeks = (last - datetime(2016, 2, 1, tzinfo=timezone.utc)).days / 7
    print(f"\nlatest signal {last:%Y-%m-%d}; weeks covered {total_weeks:.0f}")
    print("cell | holdout net (n, weekends, p) | gross disc/hold/fresh | holdout halves | fresh net (n) | +20% | delayed | trades/wk")
    for cell in ("FADE-E1", "FADE-E2", "FOLLOW-E1", "FOLLOW-E2"):
        rows = [r for r in base if r["cell"] == cell]
        P = {p: [r for r in rows if period(r) == p] for p in ("disc", "hold", "fresh")}
        h = summarize(P["hold"], "hold")
        hs = sorted(P["hold"], key=lambda r: r["when"])
        mid = hs[len(hs) // 2]["when"] if hs else None
        h1 = summarize([r for r in hs if r["when"] < mid], "")["mean"] if hs else float("nan")
        h2 = summarize([r for r in hs if r["when"] >= mid], "")["mean"] if hs else float("nan")
        f = summarize(P["fresh"], "fresh")
        p20 = summarize([r for r in plus20 if r["cell"] == cell and period(r) == "hold"], "")["mean"]
        dl = summarize([r for r in delayed if r["cell"] == cell and period(r) == "hold"], "")["mean"]
        g = [summarize(P[p], "")["gross"] for p in ("disc", "hold", "fresh")]
        print(f"{cell} | {h['mean']:+.3f} ({h['n']}, {h['weeks']}, p {h['p']:.3f}) | {g[0]:+.3f} / {g[1]:+.3f} / {g[2]:+.3f} | "
              f"{h1:+.3f} / {h2:+.3f} | {f['mean']:+.3f} ({f['n']}) | {p20:+.3f} | {dl:+.3f} | {len(rows) / total_weeks:.1f}")
        print(f"   discovery net {summarize(P['disc'], '')['mean']:+.3f} (n {len(P['disc'])}); stopped {np.mean([r['stopped'] for r in rows]):.0%}")
        per = {}
        for r in P["hold"]:
            per.setdefault(r["inst"], []).append(r["net"])
        print("   holdout per instrument:", ", ".join(f"{k.split('_')[0]} {np.mean(v):+.3f}" for k, v in sorted(per.items())))
    for name, rows in (("random walk", rw), ("peek", pk)):
        for cell in ("FADE-E1", "FADE-E2"):
            x = [r["gross"] for r in rows if r["cell"] == cell]
            print(f"self-test {name} {cell}: gross {np.mean(x):+.3f} (se {np.std(x) / math.sqrt(len(x)):.3f}, n {len(x)})")


if __name__ == "__main__":
    main()
