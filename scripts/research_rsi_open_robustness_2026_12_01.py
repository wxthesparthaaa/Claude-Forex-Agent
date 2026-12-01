"""
Research, 2026-12-01. PRE-REGISTERED before any result was seen. Follow-up audit items for the one lead (the RSI breakout in the first 30 minutes of the US cash session on SPX500 / NAS100 / US30): are the per-trade results an artefact of (a) counting three
highly related indices as three observations, (b) a few days or wide-spread bars, (c) the weekly dependence of days, or (d) the opening window and the exit rule alone (no RSI timing)?
RULES: exactly the two base rules of research_rsi_open_improve_2026_11_27.py (BASE-70 = RSI 70/30, the live RSI Breakout rule inside the opening range; BASE-75 = RSI 75/25, the live RSI Open rule), same data (M5, 2016-2026, real bid / ask), same stop (1.5 ATR), RSI-50 exit (engine v2: filled at the next open), end of session, one position per index.
No new trading rule is tested; this script only re-measures the existing rule. K = 2 (two base rules), alpha 0.05 / 2 = 0.025 one-sided where a flag is printed.
PART A (levels): net and gross mean R per trade by index, with date-clustered standard errors, in discovery 2016-2020, holdout 2021-01..2025-09 and fresh 2025-10...
PART B (market family): the three indices are ONE related group. Family return per session day = (sum of the R of all trades of the three indices that day) / 3 (each index gets a third of the risk budget; a day without a trade contributes 0; the calendar is the union of the cash-session days of the three indices).
Printed: mean per session day, its standard error across days, t, the same on days with at least one trade, and the mean per trade for comparison. Weekly block bootstrap (resample ISO weeks with replacement, 10,000 draws, and 4-week blocks): 95 % interval of the mean daily family return and the one-sided probability it is <= 0.
FLAG F1 (printed per base rule): holdout family net mean per session day > 0 with the weekly block-bootstrap one-sided p < 0.025.
PART C (concentration): share of the total net R earned by the best 1 % and 5 % of session days; mean per day after removing the best 10 days; net mean R by entry spread / stop distance tercile, by minutes after the open (first 5 minutes vs the rest), by ATR / price tercile at the signal, by year, by weekday, and leaving each index out.
PART D (matched random entries, 'is it the RSI timing?'): for every real trade, replace the entry by a RANDOM bar of the same index and same session inside the first 30 minutes (RSI and ATR defined) with a RANDOM direction; same stop, same RSI-50 exit, same end of session, one position per index. 200 draws; the null distribution of the pooled mean gross and net R per trade is compared with the real one.
FLAG F2 (printed per base rule): the real GROSS mean R is at or above the 95th percentile of the null gross means (empirical one-sided p <= 0.05). If not, the RSI cross adds nothing measurable beyond the opening window and the exit rule.
SELF-TEST first: the baseline of research_rsi_open_improve reproduces research_rsi_breakout_2026_11_24.simulate exactly (engine v2 for both), and a forced-entry run with the REAL entries reproduces the real trades exactly.
DISCLOSURE: the rule, the 75 / 25 lines and the window come from looks at the whole sample, so every historical period is exposed; this script cannot create clean evidence, it can only remove artefacts. Nothing here changes the live add-ons.
Run: venv/Scripts/python.exe scripts/research_rsi_open_robustness_2026_12_01.py <dir with SPX500_USD_M5.npz, NAS100_USD_M5.npz, US30_USD_M5.npz> [BASE-70|BASE-75]
"""
import math
import os
import sys
from collections import defaultdict
from datetime import date, datetime, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import engine_exits as ENG  # noqa: E402
import research_rsi_open_improve_2026_11_27 as IM  # noqa: E402

S, BH, RB, E, V = IM.S, IM.BH, IM.RB, IM.E, IM.V
disc, hold, fresh = IM.disc, IM.hold, IM.fresh
PERIODS = (("DISCOVERY 2016-2020", disc), ("HOLDOUT 2021-01..2025-09", hold), ("FRESH 2025-10..", fresh), ("ALL", ("2000-01-01", "2100-01-01")))
N_NULL, N_BOOT = 200, 10000


def d_of(t):
    return datetime.fromtimestamp(int(t), timezone.utc).date().isoformat()


def pval(m, se):
    return 0.5 * math.erfc((m / se) / math.sqrt(2)) if se and se == se else float("nan")


def build(us_dir, f):
    out = []
    for n, spec in S.US.items():
        if os.path.exists(os.path.join(us_dir, n + "_M5.npz")):
            raw = V.load(us_dir, n, "M5")
            out.append(IM.Inst(n, E.widen_raw(raw, f) if f != 1.0 else raw, spec))
    return out


def run(insts, hi, lo, forced=None):
    rows = []
    for inst in insts:
        rows += IM.simulate(inst, hi, lo, forced=None if forced is None else forced[inst.name])
    return rows


def session_days(insts):
    days = set()
    for inst in insts:
        for g in inst.glast:
            days.add(d_of(inst.t[inst.gfirst[g]]))
    return sorted(days)


def family_daily(rows, days):
    s = defaultdict(float)
    c = defaultdict(int)
    for r in rows:
        s[r["date"]] += r["R"]
        c[r["date"]] += 1
    return np.array([s.get(d, 0.0) / 3.0 for d in days]), np.array([c.get(d, 0) for d in days])


def in_per(days, per):
    return np.array([per[0] <= d < per[1] for d in days])


def block_boot(vals, days, block_weeks, rng):
    """resample blocks of ISO weeks; returns the bootstrap distribution of the mean daily value"""
    wk = defaultdict(list)
    for v, d in zip(vals, days):
        y, w, _ = date.fromisoformat(d).isocalendar()
        wk[(y, w)].append(v)
    keys = sorted(wk)
    sums = np.array([sum(wk[k]) for k in keys])
    cnts = np.array([len(wk[k]) for k in keys])
    nb = len(keys) // block_weeks
    bs = np.array([sums[i * block_weeks:(i + 1) * block_weeks].sum() for i in range(nb)])
    bc = np.array([cnts[i * block_weeks:(i + 1) * block_weeks].sum() for i in range(nb)])
    if nb < 10:
        return None
    idx = rng.integers(0, nb, (N_BOOT, nb))
    return bs[idx].sum(axis=1) / bc[idx].sum(axis=1)


def terciles(rows, key, label):
    vals = np.array([r[key] for r in rows])
    q1, q2 = np.quantile(vals, [1 / 3, 2 / 3])
    for lab, sel in (("low", [r for r in rows if r[key] <= q1]), ("mid", [r for r in rows if q1 < r[key] <= q2]), ("high", [r for r in rows if r[key] > q2])):
        m, se, n = E.stats(sel)
        print(f"     {label} {lab:4s}: n {n:5d} net {m:+.3f} (se {se:.3f})")


def part_a(name, net, gross):
    print(f"\n  PART A - by index and period (net / gross mean R per trade, date-clustered se)")
    for lab, per in PERIODS:
        line = f"   {lab:26s}"
        for inst in ("ALL", "SPX500_USD", "NAS100_USD", "US30_USD"):
            n_ = E.win(net if inst == "ALL" else [r for r in net if r["pair"] == inst], *per)
            g_ = E.win(gross if inst == "ALL" else [r for r in gross if r["pair"] == inst], *per)
            m, se, n = E.stats(n_)
            gm = E.stats(g_)[0]
            line += f" | {inst[:6]} n {n:4d} net {m:+.3f} (p {pval(m, se):.3f}) gross {gm:+.3f}"
        print(line)


def part_b(name, net, days, rng):
    fam, cnt = family_daily(net, days)
    print(f"\n  PART B - the three indices as ONE market family (family return per session day = sum of R / 3; no-trade days = 0)")
    out = {}
    for lab, per in PERIODS:
        sel = in_per(days, per)
        v, c = fam[sel], cnt[sel]
        if len(v) < 20:
            continue
        m, se = v.mean(), v.std(ddof=1) / math.sqrt(len(v))
        tr = [r for r in net if per[0] <= r["date"] < per[1]]
        pt = np.mean([r["R"] for r in tr]) if tr else float("nan")
        act = v[c > 0]
        print(f"   {lab:26s} session days {len(v):5d} (with a trade {int((c > 0).sum()):4d}) | mean per session day {m:+.4f} R (se {se:.4f}, t {m / se:+.2f}) | per trading day {act.mean():+.4f} | per trade {pt:+.3f} | trades/day {c.sum() / len(v):.2f}")
        bdays = [d for d, s_ in zip(days, sel) if s_]
        for bw in (1, 4):
            b = block_boot(v, bdays, bw, rng)
            if b is not None:
                lo_, hi_ = np.quantile(b, [0.025, 0.975])
                p1 = float((b <= 0).mean())
                print(f"      {bw}-week block bootstrap: 95% interval of the mean per session day [{lo_:+.4f}, {hi_:+.4f}], one-sided P(mean <= 0) = {p1:.4f}")
                out[(lab, bw)] = p1
    p_h = out.get(("HOLDOUT 2021-01..2025-09", 1))
    m_h = fam[in_per(days, hold)].mean()
    print(f"   FLAG F1 (holdout family net mean per session day > 0 and weekly bootstrap p < 0.025): {'YES' if (m_h > 0 and p_h is not None and p_h < 0.025) else 'NO'}  (mean {m_h:+.4f}, p {p_h})")
    return fam


def part_c(name, net, gross, fam, days, insts):
    print(f"\n  PART C - concentration")
    order = np.sort(fam)[::-1]
    tot = fam.sum()
    n1, n5 = max(int(round(0.01 * len(fam))), 1), max(int(round(0.05 * len(fam))), 1)
    print(f"   total family net R {tot:+.1f} over {len(fam)} session days | best 1% of days ({n1}) earn {order[:n1].sum() / tot:.0%} of it, best 5% ({n5}) earn {order[:n5].sum() / tot:.0%} | mean per session day after removing the best 10 days {order[10:].mean():+.4f}, after removing the best 1% {order[n1:].mean():+.4f}")
    ds = defaultdict(lambda: [0.0, 0])
    for r in net:
        ds[r["date"]][0] += r["R"]
        ds[r["date"]][1] += 1
    print(f"   worst day {order[-1] * 3:+.1f} R (sum over indices), best day {order[0] * 3:+.1f} R; days with a loss over 4 R: {sum(1 for v in ds.values() if v[0] < -4)}")
    print("   by entry spread / stop distance (wide spreads = costly entries):")
    terciles(net, "spr_rel", "spread/stop")
    print("   by ATR / price at the signal (volatility regime):")
    terciles(net, "volr", "atr/price  ")
    mod = {i.name: i for i in insts}
    early = [r for r in net if (mod[r["pair"]].mod[r["ent"]] - mod[r["pair"]].open) < 5]
    late = [r for r in net if (mod[r["pair"]].mod[r["ent"]] - mod[r["pair"]].open) >= 5]
    for lab, sel in (("entry in the first 5 minutes after the open", early), ("entry 5-30 minutes after the open", late)):
        m, se, n = E.stats(sel)
        print(f"     {lab}: n {n} net {m:+.3f} (se {se:.3f})")
    print("   by year (net mean R per trade, n):")
    yr = defaultdict(list)
    for r in net:
        yr[r["date"][:4]].append(r)
    print("     " + " | ".join(f"{y} {np.mean([r['R'] for r in v]):+.2f} ({len(v)})" for y, v in sorted(yr.items())))
    wd = defaultdict(list)
    for r in net:
        wd[date.fromisoformat(r["date"]).weekday()].append(r)
    print("   by weekday: " + " | ".join(f"{'MTWTF'[k]} {np.mean([r['R'] for r in v]):+.3f} ({len(v)})" for k, v in sorted(wd.items()) if k < 5))
    for inst in S.US:
        sel = [r for r in net if r["pair"] != inst]
        m, se, n = E.stats(sel)
        print(f"   leave out {inst}: n {n} net {m:+.3f} (se {se:.3f}, p {pval(m, se):.4f})")


def window_bars(inst):
    """for every session group the bars inside the first OPEN_WIN minutes with a finite ATR and RSI"""
    d = defaultdict(list)
    ok = np.isfinite(inst.atr) & np.isfinite(inst.rsi) & (inst.last >= 0) & ((inst.mod - inst.open) < IM.OPEN_WIN) & ((inst.mod - inst.open) >= 0)
    for i in np.flatnonzero(ok):
        d[int(inst.last[i])].append(int(i))
    return d


def part_d(name, hi, lo, net_i, gross_i, real_net, real_gross, rng):
    print(f"\n  PART D - matched random entries (200 draws): same count of entries per index and session, random bar inside the first 30 minutes, random direction; same stop and exits")
    wins = {i.name: window_bars(i) for i in net_i}
    by_inst = {i.name: [r["sig"] for r in real_net if r["pair"] == i.name] for i in net_i}
    # reproduction: the real entries forced reproduce the real trades
    forced = {i.name: {r["sig"]: r["dir"] for r in real_net if r["pair"] == i.name} for i in net_i}
    chk = run(net_i, hi, lo, forced=forced)
    assert len(chk) == len(real_net) and abs(sum(r["R"] for r in chk) - sum(r["R"] for r in real_net)) < 1e-6, "forced entries do not reproduce the real trades"
    print("   self-test: forced real entries reproduce the real trades exactly")
    nm, ng = [], []
    ins_g = {i.name: i for i in gross_i}
    for k in range(N_NULL):
        fc = {}
        for i in net_i:
            f = {}
            for sig in by_inst[i.name]:
                g = int(i.last[sig])
                cand = wins[i.name].get(g)
                if not cand:
                    continue
                f[int(cand[rng.integers(0, len(cand))])] = 1 if rng.random() < 0.5 else -1
            fc[i.name] = f
        nm.append(np.mean([r["R"] for r in run(net_i, hi, lo, forced=fc)]))
        ng.append(np.mean([r["R"] for r in run(gross_i, hi, lo, forced=fc)]))
    nm, ng = np.array(nm), np.array(ng)
    rn, rg = float(np.mean([r["R"] for r in real_net])), float(np.mean([r["R"] for r in real_gross]))
    pn, pg = float((nm >= rn).mean()), float((ng >= rg).mean())
    print(f"   null NET   mean {nm.mean():+.3f} (sd {nm.std():.3f}, 5-95% {np.quantile(nm, 0.05):+.3f}..{np.quantile(nm, 0.95):+.3f}) | real NET   {rn:+.3f} | empirical one-sided p {pn:.3f}")
    print(f"   null GROSS mean {ng.mean():+.3f} (sd {ng.std():.3f}, 5-95% {np.quantile(ng, 0.05):+.3f}..{np.quantile(ng, 0.95):+.3f}) | real GROSS {rg:+.3f} | empirical one-sided p {pg:.3f}")
    print(f"   FLAG F2 (real gross >= 95th percentile of the matched-random-entry null): {'YES' if pg <= 0.05 else 'NO'}")


def main(us_dir, only=None):
    print(ENG.ctl())
    rng = np.random.default_rng(20261201)
    BH.set_lines(70, 30)
    net_i, gross_i = build(us_dir, 1.0), build(us_dir, 0.0)
    IM.selftest(net_i)
    days = session_days(net_i)
    for bname, hi, lo in IM.BASES:
        if only and bname != only:
            continue
        BH.set_lines(int(hi), int(lo))
        print(f"\n######## {bname}: RSI {int(hi)}/{int(lo)}, first 30 minutes, SPX500 + NAS100 + US30", flush=True)
        net, gross = run(net_i, hi, lo), run(gross_i, hi, lo)
        for r in net:
            r["spr_rel"] = r["spr"] / r["dist"]
        print(f"  trades {len(net)}; net mean {np.mean([r['R'] for r in net]):+.3f}; gross mean {np.mean([r['R'] for r in gross]):+.3f}")
        part_a(bname, net, gross)
        fam = part_b(bname, net, days, rng)
        part_c(bname, net, gross, fam, days, net_i)
        part_d(bname, hi, lo, net_i, gross_i, net, gross, rng)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
