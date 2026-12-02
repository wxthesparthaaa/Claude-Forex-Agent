"""
Research, 2026-12-03 (daily routine). PRE-REGISTERED before any data for these instruments were downloaded or any result seen.

QUESTION. The only rule with a positive holdout in this programme is the RSI(14) 70/30 BREAKOUT on 5-minute bars in the US cash session on the US index CFDs
(scripts/research_rsi_breakout_2026_11_24.py, INDEX-M5; now a live practice trial). It was replicated on non-US indices and US2000 (2026-11-27) and found absent on
FX (M15/H1). It has NEVER been run on US-session instruments outside equities. MECHANISM (one sentence): if the index result comes from intraday trend continuation
driven by US-hours institutional order flow (order splitting, hedging flows that build through the session), the same rule should show it on the other markets
whose main liquidity sits in US hours: US Treasury CFDs and US-traded commodities.

RULE: exactly the INDEX-M5 rule, unchanged (simulate(..., variant "B") of research_rsi_breakout_2026_11_24 with kind "idx"): Wilder RSI(14) of the 5-minute mid
close on the continuous series; LONG when RSI crosses above 70, SHORT when it crosses below 30, signal bars starting 09:30-15:55 New York; entry at the NEXT bar's
open at the real ask / bid; hard stop 1.5 x ATR14; exit at the next open after RSI crosses back through 50, or at the 16:00 New York cash close. One position per
instrument. Intraday only, so no financing. R = result / stop distance.

CELLS (K = 2, alpha = 0.05 / 2 = 0.025, one-sided, trade-weighted, date-clustered):
  BONDS : USB05Y_USD, USB10Y_USD, USB30Y_USD
  CMDTY : XAU_USD, XAG_USD, WTICO_USD, XCU_USD
DATA: OANDA real bid/ask M5 2016-01 .. 2026-11-24 (scripts/research_bidask_fetch_2026_11_27.py). Discovery 2016-2020, HOLDOUT 2021-01..2025-09 (halves split
2023-06-01), FRESH 2025-10..2026-11-24.
EXPECTED TRADES PER WEEK: about 7 per instrument (as on the indices): ~20/week BONDS, ~28/week CMDTY.

DECISION RULE (fixed now):
  SHIP (strict bar): holdout net mean R > 0 with p < 0.025 and >= 300 trades; both holdout halves > 0; fresh > 0; +20% spread > 0; entry delayed one bar > 0;
                     >= 5 trades/week; and still > 0 when the best instrument is dropped.
  PRACTICE-TRIAL BAR (reported only; a practice trial already exists, so nothing is built from this): holdout net > 0 with >= 300 trades, fresh > 0, +20% > 0,
                     delayed > 0, >= 5/week.
  Otherwise RULED OUT. Gross (zero spread) results are reported to separate 'no effect' from 'effect eaten by costs'.
SELF-TESTS (must pass before results are read): on a random walk built on the real USB10Y timestamps (60 sub-steps per bar, path-consistent highs/lows) the
zero-spread mean R is ~0 (|m| < 3.5 se + 0.02); a peeking rule (direction from the close 8 bars ahead) is strongly positive (> +0.15).
ADDENDUM (pre-registered 2026-12-03 BEFORE any result of this script was read and before the DE10YB / UK10YB data were downloaded; only the BONDS /
CMDTY data files existed): a third cell, the European government-bond CFDs in THEIR OWN session.
  EU-BONDS : DE10YB_EUR (Bund), UK10YB_GBP (Gilt); same rule, signal window = the first 6.5 hours of the European session, 03:00-09:30 New York (08:00-14:30
             London; implemented by shifting timestamps +6.5 h so the unchanged 09:30-16:00 NY session code applies; DST-mismatch weeks accepted as is).
  K becomes 3, alpha = 0.05 / 3 = 0.0167 for every cell. Expected ~14 trades/week.
Run: python3 scripts/research_rsi_us_session_cross_asset_2026_12_03.py /tmp/research/m5
"""
import math
import os
import statistics
import sys
from datetime import datetime

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import engine_exits as ENG  # noqa: E402
import research_ema9_50_2026_11_22 as E  # noqa: E402
import research_rsi_breakout_2026_11_24 as RB  # noqa: E402

V = E.V
ALPHA = 0.05 / 3
CELLS = {"BONDS": ["USB05Y_USD", "USB10Y_USD", "USB30Y_USD"], "CMDTY": ["XAU_USD", "XAG_USD", "WTICO_USD", "XCU_USD"], "EU-BONDS": ["DE10YB_EUR", "UK10YB_GBP"]}
SHIFT = {"EU-BONDS": 23400}   # seconds added to timestamps so 03:00 NY maps onto the 09:30 NY session code
DISC, HOLD, HALF, FRESH, END = "2016-01-01", "2021-01-01", "2023-06-01", "2025-10-01", "2027-01-01"


def selftest(dirpath):
    d = V.load(dirpath, "USB10Y_USD", "M5")
    t = d["t"]
    mid = (d["bid_c"] + d["ask_c"]) / 2
    dl = np.diff(np.log(mid))
    sig = float(1.4826 * np.median(np.abs(dl - np.median(dl))))
    rng = np.random.default_rng(3)
    n, K = len(t), 60
    steps = rng.normal(ENG.null_log_mean(sig, K), sig / math.sqrt(K), (n, K))
    path = 100.0 * np.exp(np.cumsum(steps.reshape(-1)).reshape(n, K))
    cl = path[:, -1]
    op = np.concatenate([[100.0], cl[:-1]])
    syn = {"t": t, "vol": d["vol"]}
    for side in ("bid", "ask"):
        syn[f"{side}_o"], syn[f"{side}_c"], syn[f"{side}_h"], syn[f"{side}_l"] = op, cl, *ENG.with_open_extrema(op, path.max(axis=1), path.min(axis=1))
    P = E.prep(syn, "idx", 300)
    m, se, nn = E.stats(RB.simulate(P, "RW", "B"))
    pk = E.stats(RB.simulate(P, "RW", "B", peek=True))[0]
    assert abs(m) < 3.5 * se + 0.02, f"random walk not ~0: {m:+.4f} (se {se:.4f})"
    assert pk > 0.15, f"peeking rule not caught: {pk:+.3f}"
    print(f"self-test passed: random walk at zero spread {m:+.4f} R (se {se:.4f}, n {nn}), peeking rule {pk:+.2f} R", flush=True)


def run_cell(dirpath, insts, shift=0):
    res = {k: [] for k in ("net", "gross", "stress", "delay")}
    for name in insts:
        p = os.path.join(dirpath, f"{name}_M5.npz")
        if not os.path.exists(p):
            print(f"  MISSING DATA: {name}", flush=True)
            continue
        raw = V.load(dirpath, name, "M5")
        if shift:
            raw = dict(raw, t=raw["t"] + shift)
        for tag, f, delay in (("net", 1.0, 0), ("gross", 0.0, 0), ("stress", 1.2, 0), ("delay", 1.0, 1)):
            P = E.prep(E.widen_raw(raw, f) if f != 1.0 else raw, "idx", 300)
            res[tag] += RB.simulate(P, name, "B", delay=delay)
    return res


def main(dirpath):
    selftest(dirpath)
    for cname, insts in CELLS.items():
        res = run_cell(dirpath, insts, SHIFT.get(cname, 0))
        net = res["net"]
        if not net:
            print(cname, "no trades")
            continue
        weeks = (datetime.fromisoformat(max(r["date"] for r in net)) - datetime.fromisoformat(min(r["date"] for r in net))).days / 7
        print(f"\n######## {cname} ({', '.join(insts)}) ########")
        print(f"trades {len(net)} ({len(net) / weeks:.1f}/week), median hold {statistics.median(r['bars'] for r in net):.0f} bars, median spread {statistics.median(r['spr'] for r in net):.3f} R")
        out = {}
        for lab, a, b in (("discovery", DISC, HOLD), ("HOLDOUT", HOLD, FRESH), ("  half 1", HOLD, HALF), ("  half 2", HALF, FRESH), ("fresh", FRESH, END)):
            m, se, n = E.stats(E.win(net, a, b))
            g = E.stats(E.win(res["gross"], a, b))[0]
            s = E.stats(E.win(res["stress"], a, b))[0]
            dd = E.stats(E.win(res["delay"], a, b))[0]
            out[lab.strip()] = (m, se, n, g, s, dd)
            print(f"  {lab:10s} n={n:5d} net {m:+.3f} (se {se:.3f}, p {E.pval(m, se):.4f}) gross {g:+.3f} +20% {s:+.3f} delay {dd:+.3f}")
        for name in insts:
            hn = [r for r in E.win(net, HOLD, FRESH) if r["pair"] == name]
            hg = [r for r in E.win(res["gross"], HOLD, FRESH) if r["pair"] == name]
            fn = [r for r in E.win(net, FRESH, END) if r["pair"] == name]
            print(f"    {name:11s} holdout net {E.stats(hn)[0]:+.3f} (n {len(hn)}) gross {E.stats(hg)[0]:+.3f} | fresh net {E.stats(fn)[0]:+.3f} (n {len(fn)})")
        hm, hse, hn_, hg, hs, hd = out["HOLDOUT"]
        per = {nm: E.stats([r for r in E.win(net, HOLD, FRESH) if r["pair"] == nm])[0] for nm in insts}
        best = max((k for k in per if per[k] == per[k]), key=lambda k: per[k])
        drop = E.stats([r for r in E.win(net, HOLD, FRESH) if r["pair"] != best])[0]
        print(f"  holdout without the best instrument ({best}): {drop:+.3f}")
        trial = hm > 0 and hn_ >= 300 and out["fresh"][0] > 0 and hs > 0 and hd > 0 and len(net) / weeks >= 5
        ship = trial and E.pval(hm, hse) < ALPHA and out["half 1"][0] > 0 and out["half 2"][0] > 0 and drop > 0
        print(f"  VERDICT {cname}: {'SHIP' if ship else ('PRACTICE-TRIAL BAR ONLY' if trial else 'RULED OUT')}")


if __name__ == "__main__":
    main(sys.argv[1])
