"""
2026-12-10 (user: "review ALL strats so far and see how they perform in the last year").
SCOPE: every strategy version of the trader-interview / podcast / creator programme (RESEARCH_INDEX section H, 2026-12-07..10) whose code and data are on disk,
which also covers the live bot's rules (RSI Breakout, RSI Open, NAS100 Momentum). Older (Oct-Nov) research is NOT included: its data is no longer on disk.
  TI-FX / TI-IDX   trader-interview set-ups (Raschke, Lien, Fuller, market profile, ...), pooled over 9 FX pairs / 3 US indices (as tested)
  CR-FX / CR-IDX   creator strategies (5-min ORB, volatility breakout, RSI(2), EMA clouds, The Strat, VWAP trend), pooled
  VET              veteran traders (Brandt, PTJ, Kovner, Seykota, Turtle Soup, Turtles) pooled over 50 H1 markets; School Run (DE30 / UK100 / US30)
  RSI              RSI Breakout / RSI Open with 4 stop sizes x 2 exits, per index (includes the live rules); AI-desk filters (live exit)
  NOISE            noise-area momentum (NAS100 Momentum) with 0.5 / 0.25 / 0.1 daily-range stops, per index
  ORB / GOLD       today's caveman opening-range retest and the two gold set-ups
LAST YEAR = trades opened 2025-12-10 .. 2026-12-10 (FX and US-index data end 2026-12-04, H1 data 2026-12-08). EARLIER = every trade before that (2016 on; veteran H1 cells from 2005).
Net of real spreads (veteran cells also pay the holding-cost assumption). Random-direction check (gross minus 5 sign-flip surrogates at zero spread) is run for the 15 best last-year cells with >= 20 trades.
Run: venv/Scripts/python.exe scripts/research_review_all_last_year_2026_12_10.py <fx 2016-20 dir> <fx 2020-11.. dir> <index M5 dir> <H1 dir> <DE30/UK100/US30 M5 dir> <gold M5 dir>
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import research_ai_desk_2026_12_10 as D  # noqa: E402
import research_creator_strategies_2026_12_07 as C  # noqa: E402
import research_gold_structure_2026_12_10 as G  # noqa: E402
import research_orb_retest_2026_12_10 as O  # noqa: E402
import research_veteran_traders_2026_12_08 as V  # noqa: E402

T, TI = D.T, D.TI
LY = ("2025-12-10", "2026-12-11")
IDX = ("NAS100_USD", "SPX500_USD", "US30_USD")
NULLS = 5


def ident(raw, _k=0):
    return raw


def gross(raw, _k=0):
    return TI.widen(raw, 0.0)


def null(raw, k):
    return TI.flip(raw, 7919 * k + 13)


class Runner:
    def __init__(self, a):
        self.fx_old, self.fx_new, self.idx, self.h1, self.srm5, self.xau = a
        self._cache = {}

    def load(self, key, fn):
        if key not in self._cache:
            self._cache[key] = fn()
        return self._cache[key]

    def fx(self, p):
        return self.load(("fx", p), lambda: TI.load_fx([self.fx_old, self.fx_new], p))

    def ix(self, n):
        return self.load(("ix", n), lambda: TI.load_npz(os.path.join(self.idx, f"{n}_M5.npz")))

    # each family: fn(transform, k, wanted) -> {cell: rows}
    def ti(self, group, tf, k, wanted):
        out = {c: [] for c in wanted}
        names = TI.FX if group == "FX" else TI.IDX
        for name in names:
            raw = self.fx(name) if group == "FX" else TI.to_m15(self.ix(name))
            r = tf(raw, k)
            B, P = TI.Bars(r, name, group), TI.Px(r)
            for c in wanted:
                out[c] += TI.simulate(B, P, TI.signals(B, c.split(" ", 1)[1]))
        return out

    def cr(self, group, tf, k, wanted):
        out = {c: [] for c in wanted}
        names = TI.FX if group == "FX" else TI.IDX
        for name in names:
            r0 = tf(self.fx(name) if group == "FX" else self.ix(name), k)
            made = {}
            for c in wanted:
                cell = c.split(" ", 1)[1]
                br = C.bars_for(cell, group, r0)
                key = len(br["t"])
                if key not in made:
                    made[key] = (TI.Bars(br, name, group), TI.Px(br))
                B, P = made[key]
                out[c] += C.evaluate(cell, B, P)
        return out

    def vet(self, tf, k, wanted):
        out = {c: [] for c in wanted}
        labels = dict(V.CELLS)
        for name in V.G10 + V.EM + V.CFD:
            path = os.path.join(self.h1, f"{name}_H1.npz")
            if not os.path.exists(path):
                continue
            raw = self.load(("h1", name), lambda: TI.load_npz(path))
            rate = (0.01 if name in V.G10 + V.EM else 0.03) if tf is ident else 0.0
            data = tf(raw, k)
            for mirrored in (False, True):
                I = V.Inst(data, name, rate, mirrored)
                for c in wanted:
                    lab = c.split(" ", 1)[1]
                    if lab in labels:
                        out[c] += labels[lab](I)
        for c in wanted:
            lab = c.split(" ", 1)[1]
            if lab.startswith("SCHOOLRUN"):
                for name, zone, opening, closing in V.SR_MARKETS:
                    raw = self.load(("sr", name), lambda: TI.load_npz(os.path.join(self.srm5, f"{name}_M5.npz")))
                    out[c] += V.school_run(tf(raw, k), name, lab == "SCHOOLRUN ADD", zone, opening, closing)
        return out

    def rsi(self, tf, k, wanted):
        out = {c: [] for c in wanted}
        for name in IDX:
            mine = [c for c in wanted if c.split()[1] == name[:6]]
            if not mine:
                continue
            raw = tf(self.ix(name), k)
            P = T.Prep(raw)
            F = None
            for c in mine:
                _, _, entry, rest = c.split(" ", 3)
                hi, lo, opening = (70.0, 30.0, False) if entry == "BRK" else (75.0, 25.0, True)
                sig = P.signals(hi, lo, opening)
                if rest.startswith("filter"):
                    F = F or D.features(P, raw)
                    fl = rest.split()[1]
                    out[c] = T.trades(P, name, [(i, d) for i, d in sig if D.flag(F, fl, i, d)], 1.5, False)
                else:
                    stop, exitm = rest.split(" ATR ")
                    out[c] = T.trades(P, name, sig, float(stop), exitm == "let run")
        return out

    def noise(self, tf, k, wanted):
        full = {n[:6]: n for n in IDX}
        return {c: T.noise_trades(tf(self.ix(full[c.split()[1]]), k), float(c.split()[2])) for c in wanted}

    def orb(self, tf, k, wanted):
        out = {}
        for c in wanted:
            _, n, rest = c.split(" ", 2)
            raw = tf(self.ix(n + "_USD" if n != "US30_U" else "US30_USD"), k)
            if rest == "plain breakout":
                out[c] = O.simulate(raw, 0, "END", True)
            else:
                z, e = rest.split()[1], rest.split()[3]
                out[c] = O.simulate(raw, float(z), e)
        return out

    def gold(self, tf, k, wanted):
        raw = tf(self.load("xau", lambda: TI.load_npz(os.path.join(self.xau, "XAU_USD_M5.npz"))), k)
        out = {}
        for c in wanted:
            i = int(c.split("#")[1])
            label, fn, p, t = G.CELLS[i]
            out[c] = G.both(fn, raw, p, t)
        return out


def cells():
    fam = {}
    fam["TI-FX"] = [f"TI-FX {s}" for s in TI.SETUPS]
    fam["TI-IDX"] = [f"TI-IDX {s}" for s in TI.SETUPS if s != "NEWSFAIL"]
    fam["CR-FX"] = [f"CR-FX {s}" for s in C.CELLS["FX"]]
    fam["CR-IDX"] = [f"CR-IDX {s}" for s in C.CELLS["IDX"]]
    fam["VET"] = [f"VET {lab}" for lab, _ in V.CELLS] + ["VET SCHOOLRUN", "VET SCHOOLRUN ADD"]
    fam["RSI"] = [f"RSI {n[:6]} {e} {s:g} ATR {x}" for n in IDX for e in ("BRK", "OPEN") for s in (1.5, 1.0, 0.5, 0.25) for x in ("RSI50", "let run")] + \
                 [f"RSI {n[:6]} {e} filter {f}" for n in IDX for e in ("BRK", "OPEN") for f in D.FILTERS]
    fam["NOISE"] = [f"NOISE {n[:6]} {s:g}" for n in IDX for s in (0.5, 0.25, 0.1)]
    fam["ORB"] = [f"ORB {n[:6]} plain breakout" for n in IDX] + [f"ORB {n[:6]} retest {z} exit {e}" for n in IDX for z in (0.25, 0.5) for e in ("2R", "END")]
    fam["GOLD"] = [f"GOLD {G.CELLS[i][0]} {G.CELLS[i][2]} {G.CELLS[i][3]} #{i}" for i in range(len(G.CELLS))]
    return fam


def run_family(R, f, tf, k, wanted):
    if f in ("TI-FX", "TI-IDX"):
        return R.ti(f[3:], tf, k, wanted)
    if f in ("CR-FX", "CR-IDX"):
        return R.cr(f[3:], tf, k, wanted)
    return {"VET": R.vet, "RSI": R.rsi, "NOISE": R.noise, "ORB": R.orb, "GOLD": R.gold}[f](tf, k, wanted)


def summary(rows):
    ly = [r["R"] for r in rows if LY[0] <= r["date"] < LY[1]]
    old = [r["R"] for r in rows if r["date"] < LY[0]]
    m, se, n = T.stats([r for r in rows if LY[0] <= r["date"] < LY[1]])
    return {"n": n, "R": m, "se": se, "win": 100 * float(np.mean(np.array(ly) > 0)) if ly else float("nan"),
            "old": float(np.mean(old)) if old else float("nan"), "old_n": len(old)}


def main(*a):
    R = Runner(a)
    fam = cells()
    res = {}
    for f, wanted in fam.items():
        rows = run_family(R, f, ident, 0, wanted)
        for c in wanted:
            res[c] = (f, summary(rows[c]))
        print(f"done {f}: {len(wanted)} versions", flush=True)

    ok = [(c, f, s) for c, (f, s) in res.items() if s["n"] >= 20]
    top = sorted(ok, key=lambda x: -x[2]["R"])[:15]
    print("\nrandom-direction check for the 15 best ...", flush=True)
    edge = {}
    by_f = {}
    for c, f, s in top:
        by_f.setdefault(f, []).append(c)
    for f, wanted in by_f.items():
        g = run_family(R, f, gross, 0, wanted)
        ns = [run_family(R, f, null, k, wanted) for k in range(NULLS)]
        for c in wanted:
            sg = summary(g[c])
            nm = [summary(x[c])["R"] for x in ns]
            e = sg["R"] - float(np.nanmean(nm))
            edge[c] = (e, e / math.sqrt(res[c][1]["se"] ** 2 + float(np.nanstd(nm)) ** 2 + 1e-12))

    print(f"\n######## ALL {len(res)} VERSIONS, ranked by net R per trade in the last year ({LY[0]} .. 2026-12-10) ########")
    print("   version                                   | family | LY trades | LY net R (se)   | win  | earlier net R (trades) | random-direction check")
    for c, (f, s) in sorted(res.items(), key=lambda x: -(x[1][1]["R"] if x[1][1]["n"] >= 20 else -9 + x[1][1]["n"] / 1000)):
        label = c.split("#")[0].strip()
        chk = f"gross-null {edge[c][0]:+.3f} (z {edge[c][1]:+.1f})" if c in edge else ""
        flag = "" if s["n"] >= 20 else "  (<20 trades)"
        print(f"   {label[:42]:42s} | {f:6s} | {s['n']:9d} | {s['R']:+.3f} ({s['se']:.3f}) | {s['win']:3.0f}% | {s['old']:+.3f} ({s['old_n']:6d})     | {chk}{flag}")

    v = [s for _, (f, s) in res.items() if s["n"] >= 20]
    lyR = np.array([s["R"] for s in v])
    oldR = np.array([s["old"] for s in v])
    print("\n######## SUMMARY ########")
    print(f"   versions with >= 20 trades last year: {len(v)} of {len(res)}")
    print(f"   positive last year: {int((lyR > 0).sum())};  >= +0.5 R: {int((lyR >= 0.5).sum())};  >= +1.0 R: {int((lyR >= 1.0).sum())}")
    print(f"   positive in the earlier years: {int((oldR > 0).sum())};  positive in both: {int(((lyR > 0) & (oldR > 0)).sum())}")
    ra, rb = lyR.argsort().argsort(), oldR.argsort().argsort()
    print(f"   rank correlation, earlier years vs last year: {np.corrcoef(ra, rb)[0, 1]:+.2f}")
    for f in fam:
        x = [s["R"] for c, (ff, s) in res.items() if ff == f and s["n"] >= 20]
        if x:
            print(f"   {f:7s}: {len(x):3d} versions, last-year median {np.median(x):+.3f} R, best {max(x):+.3f}")
    print("   versions >= +1.0 R last year that ALSO beat the random-direction check (z > 2):",
          [c.split('#')[0].strip() for c, f, s in top if s["R"] >= 1.0 and edge[c][1] > 2] or "NONE")


if __name__ == "__main__":
    main(*sys.argv[1:7])
