"""
Research, 2026-12-06. PRE-REGISTERED before any result was seen and before the 2016-2020 forex data for this rule were downloaded.

QUESTION (user, 2026-12-06): can the 7 candlestick patterns or the 4 oscillators of the MetaQuotes sample EAs help recognise a REAL channel breakout - i.e. keep us OUT of the trade when there is no proper
confirmation, or when the candle pattern points the other way even though the candle closed outside the line (a bullish pattern on a candle that broke DOWN, and so on)? This is a new variant of the channel
breakout (set aside 2026-12-06 on the plain rule); the rule itself is NOT changed, only a veto / confirmation is added at the break candle and at the confirmation candle.
BASE RULE (unchanged, research_channel_breakout_v2_2026_11_27.find_events + plan_and_sim, retracement 'at least halfway' = the user's reading of 2026-12-06 and the MetaTrader 5 cross-checked version): H4 channel from the
last 36 H4 bars (1.5-6 ATR wide, >= 2 touches per line), M15 candle closes outside a line (the BREAK candle, bar k), retracement within 48 h without a close back inside, a later candle closes outside again beyond the
furthest close by 0.25 ATR (the CONFIRMATION candle, bar m); entry at the next open at the real bid / ask; TP1 = second M15 level, TP2 = second H4 level (half each, stop to entry after TP1); stop beyond the retracement
extreme (+0.25 ATR, at most half the distance to TP2, at least 1 ATR); 96-bar time stop; one position per pair; engine v2 same-candle pessimistic rule. Nine pairs EUR/GBP/AUD/NZD_USD, USD_JPY/CAD/CHF, EUR_JPY, GBP_JPY.
DATA: real OANDA bid/ask M15, 2015-12 .. 2026-12-04. Discovery 2016-2020 (never run through this rule before), HOLDOUT 2021-01..2025-09 (halves split 2023-06-01; the plain rule was looked at on 2020-11 onward, the filters never),
FRESH 2025-10 on.
FILTER FAMILY (everything is evaluated on the mid candles of the pair, pattern bars A = i-2, B = i-1, C = i completing AT the location bar i; bullish patterns confirm an UP break, bearish patterns a DOWN break; definitions and the
oscillator settings exactly as in research_candle_osc_combo_2026_12_06.py, with the 3-bar contiguity test at 15 minutes). Two locations: B = the break candle k, C = the confirmation candle m.
  REQ-<pat>@B|C   keep the trade only if pattern <pat> in the break's direction completes at the location bar (7 patterns x 2 locations = 14 cells)
  REQ-ANY@B|C     keep only if ANY of the 7 patterns in the break's direction completes at the location bar (2 cells)
  VETO-ANY@B|C    drop the trade if ANY of the 7 patterns in the OPPOSITE direction completes at the location bar (2 cells)  <- the user's 'the pattern says the other way' check
  OSCREQ-<osc>@B|C  keep only if the oscillator is in the break's direction beyond its zone line (RSI 60/40, Stochastic(8,3,3) 70/30, MFI(14, tick volume) 60/40, CCI(14) +-50; up-break: above the upper line, down-break: below the lower) (4 x 2 = 8 cells)
  OSCVETO-<osc>@B|C drop the trade if the oscillator is in the OPPOSITE zone (up-break: below the lower line) (8 cells)
  COMPOSITE       VETO-ANY@B and VETO-ANY@C and OSCVETO-RSI@C (1 cell)
K = 35, alpha = 0.05 / 35 = 0.00143 one-sided. The filter is applied to the events BEFORE the one-position-per-pair sequencing (a skipped event does not block a later one).
BENCHMARK (mandatory for this exit logic, see the 2026-11-27 correction): the same filter on a zero-spread RANDOM WALK built on each pair's real timestamps (60 sub-steps per bar, path-consistent highs / lows, real tick volume) with
two seeds; the two-phase exit has a known positive bias of about +0.07 to +0.09 R, so a cell's GROSS result is judged as (real gross - the cell's random-walk gross).
DECISION RULE (fixed now), per cell:
  GROSS EDGE: holdout (real gross minus random-walk gross) > 0 with one-sided p < alpha (real date-clustered se), discovery (gross minus benchmark) > 0, gross long > 0 and gross short > 0 in the holdout, >= 100 holdout trades.
  SHIP (strict): GROSS EDGE and holdout NET > 0 with p < alpha, both holdout halves net > 0, fresh net > 0, +20% spread > 0, entry delayed one bar > 0. Trades per week are reported (the rule gives about 2.4 a week with no filter, fewer with one).
  Otherwise RULED OUT. Also printed for every cell (descriptive): the kept trades vs the removed trades of the unfiltered rule (does the filter separate better from worse trades?).
SELF-TESTS: (1) the unfiltered rule through this script reproduces mt5_channel_reference.reference_trades (trade counts within 1) on EUR_USD and GBP_USD 2025-01..2026-12; (2) pattern detectors (shared script);
(3) the random-walk benchmark of the unfiltered rule lies between -0.05 and +0.20 R (the known bias range), cells' benchmark are printed.
DISCLOSURE: the base rule, the halfway retracement and the exits are the user's and were looked at on 2020-11..2026-11 (net -0.15 to -0.24 R); the patterns and zones above are the library defaults and were not looked at on forex.
The break needs about 0.2 R of extra gross edge to pay the costs, so a filter that merely removes trades cannot be expected to rescue it unless it picks out a genuinely different population.
Run: venv/Scripts/python.exe scripts/research_channel_pattern_filter_2026_12_06.py <dir 2016-2020> <dir 2020-11..2026-12>
"""
import math
import os
import sys
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import engine_exits as ENG  # noqa: E402
import research_candle_osc_combo_2026_12_06 as CO  # noqa: E402
import research_channel_breakout_v2_2026_11_27 as V2  # noqa: E402

PC = V2.PC
E, V, RB = PC.E, PC.V, PC.RB
PAIRS = ["EUR_USD", "GBP_USD", "USD_JPY", "AUD_USD", "USD_CAD", "USD_CHF", "NZD_USD", "EUR_JPY", "GBP_JPY"]
DISC, HOLD, HALF, FRESH, END = ("2016-01-01", "2021-01-01"), ("2021-01-01", "2025-10-01"), "2023-06-01", ("2025-10-01", "2027-01-01"), None
PATS, OSCS, ZONES = CO.PATS, CO.OSCS, CO.ZONES
K_CELLS = 35
ALPHA = 0.05 / K_CELLS


def load_pair(dirs, pair):
    parts = [V.load(d, pair, "M15") for d in dirs if os.path.exists(os.path.join(d, f"{pair}_M15.npz"))]
    t = np.concatenate([p["t"] for p in parts])
    _, idx = np.unique(t, return_index=True)
    return {k: np.concatenate([p[k] for p in parts])[idx] for k in parts[0]}


class State:
    def __init__(self, raw, pair):
        self.raw, self.pair = raw, pair
        S = V2.find_events(raw, 14400, 900)             # retest_mode "rebound" = at least halfway (the default, as in the EA)
        assert len(S["t"]) == len(raw["t"]), "bar arrays do not line up"
        self.S, self.events = S, S["events2"]
        mid = S["mid"]
        o, h, l, c = (np.asarray(mid[k], dtype=float) for k in "ohlc")
        self.bull, self.bear = CO.both_patterns(o, h, l, c, S["t"], 900)
        vol = np.asarray(raw["vol"], dtype=float)
        self.osc = {"RSI": np.asarray(S["rsi"], dtype=float), "STOCH": CO.stoch_main(h, l, c), "MFI": CO.mfi(h, l, c, vol), "CCI": CO.cci(h, l, c)}
        self.feat = [self.features(ev) for ev in self.events]

    def features(self, ev):
        d = ev["dir"]
        A, O = (self.bull, self.bear) if d == 1 else (self.bear, self.bull)
        out = {}
        for loc, i in (("B", ev["k"]), ("C", ev["m"])):
            out["ali" + loc] = {p: bool(A[p][i]) for p in PATS}
            out["opp" + loc] = {p: bool(O[p][i]) for p in PATS}
            strong, contra = {}, {}
            for o in OSCS:
                up, lo = ZONES[o]
                x = self.osc[o][i]
                if x != x:
                    strong[o], contra[o] = False, False
                elif d == 1:
                    strong[o], contra[o] = x > up, x < lo
                else:
                    strong[o], contra[o] = x < lo, x > up
            out["str" + loc], out["con" + loc] = strong, contra
        return out


def make_cells():
    cells = {"BASE (no filter)": lambda f: True}
    for loc in "BC":
        for p in PATS:
            cells[f"REQ-{p}@{loc}"] = (lambda f, p=p, loc=loc: f["ali" + loc][p])
        cells[f"REQ-ANY@{loc}"] = (lambda f, loc=loc: any(f["ali" + loc].values()))
        cells[f"VETO-ANY@{loc}"] = (lambda f, loc=loc: not any(f["opp" + loc].values()))
        for o in OSCS:
            cells[f"OSCREQ-{o}@{loc}"] = (lambda f, o=o, loc=loc: f["str" + loc][o])
            cells[f"OSCVETO-{o}@{loc}"] = (lambda f, o=o, loc=loc: not f["con" + loc][o])
    cells["COMPOSITE"] = lambda f: (not any(f["oppB"].values())) and (not any(f["oppC"].values())) and (not f["conC"]["RSI"])
    return cells


def run_sequence(st, raw_mode, events, delay=0):
    S, t = st.S, st.S["t"]
    out, free = [], -1
    for ev in events:
        p = V2.plan_and_sim(S, raw_mode, ev, delay)
        if p is None or p["e"] <= free:
            continue
        free = p["x2"]
        out.append({"date": datetime.fromtimestamp(int(t[p["e"]]), timezone.utc).date().isoformat(), "pair": st.pair, "R": float(p["R"]), "dir": ev["dir"], "ev": ev["m"]})
    return out


def kept_events(st, pred):
    return [ev for ev, f in zip(st.events, st.feat) if pred(f)]


def synth(raw, seed):
    t = raw["t"]
    mid = (raw["bid_c"] + raw["ask_c"]) / 2
    dl = np.diff(np.log(mid))
    sig = float(1.4826 * np.median(np.abs(dl - np.median(dl))))
    rng = np.random.default_rng(seed)
    n, K = len(t), 60
    steps = rng.normal(ENG.null_log_mean(sig, K), sig / math.sqrt(K), (n, K))
    path = float(mid[0]) * np.exp(np.cumsum(steps.reshape(-1)).reshape(n, K))
    cl = path[:, -1]
    op = np.concatenate([[mid[0]], cl[:-1]])
    syn = {"t": t, "vol": raw["vol"]}
    for side in ("bid", "ask"):
        syn[f"{side}_o"], syn[f"{side}_c"], syn[f"{side}_h"], syn[f"{side}_l"] = op, cl, *ENG.with_open_extrema(op, path.max(axis=1), path.min(axis=1))
    return syn


def selftest_reference(dirs, data_dir_recent):
    import mt5_channel_reference as MR
    for pair in ("EUR_USD", "GBP_USD"):
        raw = load_pair(dirs, pair)
        st = State(raw, pair)
        rows = [r for r in run_sequence(st, raw, st.events) if "2025-01-01" <= r["date"] < "2026-12-05"]
        ref, _ = MR.reference_trades(data_dir_recent, pair, "2025-01-01", "2026-12-05")
        assert abs(len(rows) - len(ref)) <= 1, f"{pair}: this script {len(rows)} trades vs the reference {len(ref)}"
        print(f"self-test 1 ({pair}): unfiltered rule {len(rows)} trades vs mt5_channel_reference {len(ref)} (2025-01..2026-12)", flush=True)


def per(rows, a, b):
    return E.win(rows, a, b)


def main(dir_old, dir_new):
    print(ENG.ctl(), flush=True)
    CO.selftest_patterns()
    dirs = [dir_old, dir_new]
    selftest_reference(dirs, dir_new)
    cells = make_cells()
    names = list(cells)
    real = {}
    rw = {nm: [] for nm in names}
    for pair in PAIRS:
        raw = load_pair(dirs, pair)
        st = State(raw, pair)
        g0, g12 = E.widen_raw(raw, 0.0), E.widen_raw(raw, 1.2)
        for nm in names:
            ev = kept_events(st, cells[nm])
            real.setdefault(nm, {"net": [], "gross": [], "stress": [], "delay": []})
            real[nm]["net"] += run_sequence(st, raw, ev)
            real[nm]["gross"] += run_sequence(st, g0, ev)
            real[nm]["stress"] += run_sequence(st, g12, ev)
            real[nm]["delay"] += run_sequence(st, raw, ev, delay=1)
        base_rows = run_sequence(st, raw, st.events)
        # kept vs removed on the unfiltered sequence (descriptive)
        idx_of = {ev["m"]: f for ev, f in zip(st.events, st.feat)}
        for nm in names:
            real[nm].setdefault("split", {"kept": [], "removed": []})
            for r in run_sequence(st, g0, st.events):
                (real[nm]["split"]["kept"] if cells[nm](idx_of[r["ev"]]) else real[nm]["split"]["removed"]).append(r)
        for seed in (101, 202):
            syn = synth(raw, seed + PAIRS.index(pair))
            sst = State(syn, pair)
            for nm in names:
                rw[nm] += run_sequence(sst, syn, kept_events(sst, cells[nm]))
            del sst
        print(f"  {pair}: {len(st.events)} events, {len(base_rows)} unfiltered trades; random-walk benchmark done", flush=True)
        del st

    base_rw = E.stats(rw["BASE (no filter)"])
    assert -0.05 < base_rw[0] < 0.20, f"random-walk benchmark of the unfiltered rule {base_rw[0]:+.3f} outside the known bias range"
    print(f"self-test 3 passed: random-walk benchmark of the unfiltered rule {base_rw[0]:+.3f} R (se {base_rw[1]:.3f}, n {base_rw[2]}), the known two-phase bias is about +0.07..+0.09\n", flush=True)

    print(f"{'cell':22s} {'n':>5s} {'/wk':>4s} | HOLD n  net     (p)   gross   bench  g-b    (p)  | disc g-b | fresh net | +20%   delay | kept-removed gross (hold)")
    summ = []
    for nm in names:
        net, gross, stress, delayed = (real[nm][k] for k in ("net", "gross", "stress", "delay"))
        bench = E.stats(rw[nm])[0] if len(rw[nm]) >= 30 else float("nan")
        if len(net) < 20:
            print(f"{nm:22s} {len(net):5d} too few")
            continue
        wk = (datetime.fromisoformat(max(r["date"] for r in net)) - datetime.fromisoformat(min(r["date"] for r in net))).days / 7
        hn, hg = per(net, *HOLD), per(gross, *HOLD)
        m, se, n = E.stats(hn)
        gm, gse, gn = E.stats(hg)
        gb = gm - bench
        pgb = E.pval(gb, gse)
        pn = E.pval(m, se)
        dgb = E.stats(per(gross, *DISC))[0] - bench
        fm = E.stats(per(net, *FRESH))[0]
        h1, h2 = E.stats(per(net, HOLD[0], HALF))[0], E.stats(per(net, HALF, HOLD[1]))[0]
        st_, dl_ = E.stats(per(stress, *HOLD))[0], E.stats(per(delayed, *HOLD))[0]
        gl, gs = E.stats([r for r in hg if r["dir"] == 1])[0], E.stats([r for r in hg if r["dir"] == -1])[0]
        gross_edge = gn >= 100 and gb > 0 and pgb < ALPHA and dgb > 0 and gl > 0 and gs > 0
        ship = gross_edge and m > 0 and pn < ALPHA and h1 > 0 and h2 > 0 and fm > 0 and st_ > 0 and dl_ > 0
        sp = real[nm]["split"]
        kr = E.stats(per(sp["kept"], *HOLD))
        rm = E.stats(per(sp["removed"], *HOLD))
        sepd = (kr[0] - rm[0]) / math.sqrt(kr[1] ** 2 + rm[1] ** 2) if kr[1] == kr[1] and rm[1] == rm[1] else float("nan")
        flag = "SHIP" if ship else ("GROSS-EDGE" if gross_edge else "")
        print(f"{nm:22s} {len(net):5d} {len(net) / wk:4.1f} | {n:5d} {m:+.3f} ({pn:.3f}) {gm:+.3f} {bench:+.3f} {gb:+.3f} ({pgb:.3f}) | {dgb:+.3f} | {fm:+.3f} | {st_:+.3f} {dl_:+.3f} | {kr[0]:+.3f} (n {kr[2]}) vs {rm[0]:+.3f} (n {rm[2]}) z {sepd:+.2f} {flag}", flush=True)
        summ.append(dict(nm=nm, gross_edge=gross_edge, ship=ship, gb=gb, pgb=pgb, m=m, pn=pn, n=n))
    cand = [s for s in summ if s["nm"] != "BASE (no filter)"]
    print(f"\nSUMMARY: {len(cand)} filter cells with trades; GROSS EDGE {sum(s['gross_edge'] for s in cand)}; SHIP {sum(s['ship'] for s in cand)}; cells with (gross - benchmark) > 0 and p < 0.05 uncorrected: {sum(1 for s in cand if s['gb'] > 0 and s['pgb'] < 0.05)} (about {0.05 * len(cand):.1f} expected by chance)")
    best = sorted(cand, key=lambda s: s["pgb"])[:5]
    print("five smallest p (gross minus benchmark, holdout; judge against alpha = %.5f):" % ALPHA)
    for s in best:
        print(f"   {s['nm']:22s} gross-bench {s['gb']:+.3f} p {s['pgb']:.4f}; holdout net {s['m']:+.3f} (p {s['pn']:.3f}) n {s['n']}")
    print("VERDICT: " + ("; ".join(f"{s['nm']} {'SHIP' if s['ship'] else 'GROSS EDGE only'}" for s in cand if s["gross_edge"] or s["ship"]) or "no filter reaches the gross-edge bar: all 35 cells RULED OUT."))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
