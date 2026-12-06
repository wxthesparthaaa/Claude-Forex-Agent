"""
Research, 2026-12-06 (user: 'go deeper on the US index RSI trades'). PRE-REGISTERED before any result of this script was read. No new trading rule is proposed; every part asks WHY the live rule works and whether anything
measurable BEFORE the signal separates better trades from worse ones. Data: OANDA real bid/ask M5 SPX500_USD, NAS100_USD, US30_USD, 2016-01 .. 2026-12-05 (refetched today). Base rule = research_rsi_open_improve BASE-70
(RSI(14) crosses 70/30 on a signal bar starting in the first 30 minutes after 09:30 New York, entry at the next open at the real ask / bid, stop 1.5 x ATR14, exit when RSI crosses back through 50 (filled at the next open)
or at the session's last bar; one position per index; engine v2). Periods: discovery 2016-2020, HOLDOUT 2021-01..2025-09, fresh 2025-10 on.
WHAT IS ALREADY KNOWN (RESEARCH_INDEX.md): the net edge is mostly NAS100 (SPX500 +0.002, US30 +0.029 per trade, NAS100 +0.303), about zero in 2016-2020 and positive after; four unrelated momentum triggers show the same sign
(so it is index momentum, not an RSI quirk); the payoff is convex (best 5% of trades = 215-334% of the total R). Not yet tested: the plain-return version of the effect, cross-index agreement, NAS100 as the leader, pre-open conditions.
K = 6 pre-registered cells, alpha = 0.05 / 6 = 0.0083 one-sided (z 2.39):
 PART 1 - MECHANISM IN PLAIN RETURNS (no RSI, no stop; K = 2). Per regular session day (78 five-minute bars) and index: d = sign of the move from the 09:30 open to the 10:00 open.
    S1 = d x (10:00 open -> 16:00 close) and S2 = d x (15:30 open -> 16:00 close), in basis points of the entry price, GROSS at mid prices and NET at the real ask / bid. Day value = mean over the three indices. Test: HOLDOUT mean
    of the family day value > 0 with a 1-week block-bootstrap (10,000 draws) one-sided p < alpha AND fresh mean > 0. 'TRADABLE' additionally needs the NET holdout mean > 0 with p < alpha. Descriptive: by index, by period, and the
    correlation of the first-30-minute move with the rest-of-day move.
 PART 2 - CROSS-INDEX AGREEMENT (K = 1). For every base trade, A = how many of the OTHER two indices have RSI(14) beyond 55 (long) / below 45 (short) on the SAME signal bar. Hypothesis: A = 2 trades are better than A <= 1.
 PART 3 - PRE-OPEN CONDITIONS (K = 2): (a) the overnight gap is in the trade's direction (today's open >= the previous close for a long, <= for a short; the filter research_rsi_open_improve called F1, which was descriptive-best but not
    chosen on discovery); (b) a BIG gap: |gap| / ATR14 at the signal in the top tercile (the cut point is computed on 2016-2020 trades only). Hypothesis: both improve.
   FILTER VERDICT (Parts 2 and 3): IMPROVES iff holdout (keep minus drop) z >= 2.39 (unpaired, date-clustered, conservative) AND discovery keep > drop AND fresh keep >= fresh drop AND keep > drop in at least 70% of the calendar years
   that have >= 15 trades in both groups (the year-by-year sign test is printed for every filter). Not IMPROVES otherwise. Printed: n, trades a week, holdout / fresh net of keep and drop, per index.
 PART 4 - IS NAS100 THE LEADER? (K = 1). Trade SPX500 and US30 on NAS100's signal bars (the same timestamps and directions as NAS100's base trades; each index uses its own ATR, its own RSI-50 exit and one position at a time) and
   compare with their own-trigger base trades. LEADS iff the holdout net of the pooled SPX500 + US30 follower trades is > 0 with p < alpha AND beats their own-trigger holdout net by z >= 2.39 AND fresh > 0. Control, no verdict:
   NAS100 traded on SPX500's signals.
SELF-TESTS (before anything is read): (1) the base trade list reproduces research_rsi_open_improve.simulate (counts per index, sum of R); (2) a forced-entry run with NAS100's own signals reproduces NAS100's base trades;
(3) Part 1 on a random walk built on the real SPX500 timestamps (60 sub-steps per bar): S1 and S2 gross day means have |t| < 3.5.
DISCLOSURE: the base rule, window and exit come from earlier looks at the full sample; Parts 2-4 are new; the gap filter was seen descriptively on the holdout before (that is why Part 3 also requires the discovery sign and the
year-by-year test, and why a pass would still only be a candidate for the forward test, never a live change). Nothing here changes the live bot.
Run: venv/Scripts/python.exe scripts/research_rsi_open_deep_dive_2026_12_06.py <dir with SPX500_USD_M5.npz, NAS100_USD_M5.npz, US30_USD_M5.npz>
"""
import math
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import engine_exits as ENG  # noqa: E402
import research_rsi_open_improve_2026_11_27 as IM  # noqa: E402
import research_rsi_open_robustness_2026_12_01 as RO  # noqa: E402

S, BH, RB, E, V = IM.S, IM.BH, IM.RB, IM.E, IM.V
disc, hold, fresh = BH.disc, BH.hold, BH.fresh
ALPHA, Z_NEEDED = 0.05 / 6, 2.39
NAMES = ["SPX500_USD", "NAS100_USD", "US30_USD"]


def pval_z(z):
    return 0.5 * math.erfc(z / math.sqrt(2))


# ------------------------------------------------------------------ PART 1: plain-return intraday momentum
def day_table(inst):
    t = inst.t
    mid = inst.P["mid"]
    mo, mc = np.asarray(mid["o"], dtype=float), np.asarray(mid["c"], dtype=float)
    d = inst.d
    idx = np.flatnonzero(inst.last >= 0)
    g = inst.last[idx]
    out = []
    for seg in np.split(idx, np.flatnonzero(np.diff(g)) + 1):
        off = inst.mod[seg] - inst.open
        if len(seg) != 78 or not np.array_equal(off, np.arange(78) * 5):
            continue                                            # regular full sessions only (no half days, no holes)
        b0, b30, b360, bl = seg[0], seg[6], seg[72], seg[-1]
        p0, p30, p360, pend = mo[b0], mo[b30], mo[b360], mc[bl]
        r = math.log(p30 / p0)
        if r == 0:
            continue
        dd = 1 if r > 0 else -1

        def net(b_in):
            ent = d["ask_o"][b_in] if dd == 1 else d["bid_o"][b_in]
            ext = d["bid_c"][bl] if dd == 1 else d["ask_c"][bl]
            return dd * (ext - ent) / ent * 1e4

        out.append(dict(date=datetime.fromtimestamp(int(t[b0]), timezone.utc).date().isoformat(), r_open=r,
                        r_rest=math.log(pend / p30), r_last=math.log(pend / p360),
                        g1=dd * math.log(pend / p30) * 1e4, g2=dd * math.log(pend / p360) * 1e4, n1=net(b30), n2=net(b360)))
    return out


def part1(insts, rng):
    tabs = {i.name: day_table(i) for i in insts}
    print(f"\n######## PART 1: plain-return intraday momentum (sign of the first 30 minutes -> the rest of the day / the last 30 minutes), basis points per day ########")
    print("   sessions used: " + ", ".join(f"{k} {len(v)}" for k, v in tabs.items()))
    byday = defaultdict(lambda: defaultdict(list))
    for nm, tab in tabs.items():
        for r in tab:
            for k in ("g1", "g2", "n1", "n2"):
                byday[r["date"]][k].append(r[k])
    days = sorted(d for d in byday if len(byday[d]["g1"]) == 3)
    fam = {k: np.array([np.mean(byday[d][k]) for d in days]) for k in ("g1", "g2", "n1", "n2")}
    res = {}
    for lab, per in (("DISCOVERY 2016-2020", disc), ("HOLDOUT 2021-01..2025-09", hold), ("FRESH 2025-10..", fresh), ("ALL", ("2000-01-01", "2100-01-01"))):
        sel = np.array([per[0] <= d < per[1] for d in days])
        dd_ = [d for d, s_ in zip(days, sel) if s_]
        if sel.sum() < 30:
            continue
        line = f"   {lab:26s} days {int(sel.sum()):4d}"
        for k, nm in (("g1", "S1 gross"), ("n1", "S1 net"), ("g2", "S2 gross"), ("n2", "S2 net")):
            v = fam[k][sel]
            m, se = v.mean(), v.std(ddof=1) / math.sqrt(len(v))
            b = RO.block_boot(v, dd_, 1, rng)
            p = float((b <= 0).mean()) if b is not None else float("nan")
            res[(lab[:4], k)] = (m, p)
            line += f" | {nm} {m:+6.2f} bp (t {m / se:+.2f}, p {p:.4f})"
        print(line)
    for nm, tab in tabs.items():
        for lab, per in (("disc", disc), ("hold", hold), ("fresh", fresh)):
            rows = [r for r in tab if per[0] <= r["date"] < per[1]]
            if len(rows) < 30:
                continue
            ro = np.array([r["r_open"] for r in rows])
            rr = np.array([r["r_rest"] for r in rows])
            print(f"     {nm:11s} {lab:5s} n {len(rows):4d}: S1 gross {np.mean([r['g1'] for r in rows]):+6.2f} bp, S2 gross {np.mean([r['g2'] for r in rows]):+6.2f} bp, corr(first 30 min, rest of day) {np.corrcoef(ro, rr)[0, 1]:+.3f}")
    h = {k: res.get(("HOLD", k)) for k in ("g1", "n1", "g2", "n2")}
    f = {k: res.get(("FRES", k)) for k in ("g1", "g2")}
    for cell, g, n_ in (("S1 (rest of the day after 10:00)", "g1", "n1"), ("S2 (last 30 minutes)", "g2", "n2")):
        eff = h[g] and h[g][0] > 0 and h[g][1] < ALPHA and f[g] and f[g][0] > 0
        trad = eff and h[n_][0] > 0 and h[n_][1] < ALPHA
        print(f"   VERDICT {cell}: EFFECT {'YES' if eff else 'NO'} (holdout gross {h[g][0]:+.2f} bp, p {h[g][1]:.4f}; fresh {f[g][0]:+.2f}) | TRADABLE {'YES' if trad else 'NO'} (holdout net {h[n_][0]:+.2f} bp, p {h[n_][1]:.4f})")
    return fam, days


# ------------------------------------------------------------------ trade lists and features
def base_rows(insts):
    out = {}
    for inst in insts:
        rows = IM.simulate(inst, 70.0, 30.0)
        for r in rows:
            r["inst"] = inst.name
        out[inst.name] = rows
    return out


def add_features(insts, rows_by):
    by_name = {i.name: i for i in insts}
    all_rows = [r for rs in rows_by.values() for r in rs]
    for r in all_rows:
        X = by_name[r["inst"]]
        i, d = r["sig"], r["dir"]
        ts = X.t[i]
        a = 0
        for Y in insts:
            if Y.name == X.name:
                continue
            j = int(np.searchsorted(Y.t, ts))
            if j < len(Y.t) and Y.t[j] == ts and np.isfinite(Y.rsi[j]):
                a += int(Y.rsi[j] > 55) if d == 1 else int(Y.rsi[j] < 45)
        r["agree"] = a
        gap, _, _, _ = X.features(i)
        r["gap"] = gap
        r["gapmag"] = (abs(gap) / X.atr[i]) if gap is not None and np.isfinite(X.atr[i]) and X.atr[i] > 0 else None
        r["gap_al"] = None if gap is None else (gap * d >= 0)
    return all_rows


def year_sign(keep, drop):
    yrs = sorted({r["date"][:4] for r in keep} | {r["date"][:4] for r in drop})
    pos = tot = 0
    for y in yrs:
        a = [r["R"] for r in keep if r["date"][:4] == y]
        b = [r["R"] for r in drop if r["date"][:4] == y]
        if len(a) >= 15 and len(b) >= 15:
            tot += 1
            pos += int(np.mean(a) > np.mean(b))
    return pos, tot


def filter_verdict(label, rows, pred):
    sub = [r for r in rows if pred(r) is not None]
    keep = [r for r in sub if pred(r)]
    drop = [r for r in sub if not pred(r)]
    wk = BH.weeks_of(rows)
    print(f"\n  {label}: keep {len(keep)} ({len(keep) / wk:.1f}/wk), drop {len(drop)}")
    zs = {}
    for lab, per in (("discovery", disc), ("HOLDOUT", hold), ("fresh", fresh)):
        km, kse, kn = E.stats(E.win(keep, *per))
        dm, dse, dn = E.stats(E.win(drop, *per))
        z = (km - dm) / math.sqrt(kse ** 2 + dse ** 2) if kse == kse and dse == dse else float("nan")
        zs[lab] = (km, dm, z)
        print(f"     {lab:10s} keep n {kn:5d} net {km:+.3f} (se {kse:.3f}) | drop n {dn:5d} net {dm:+.3f} (se {dse:.3f}) | difference {km - dm:+.3f}, z {z:+.2f}")
    for nm in NAMES:
        km = E.stats([r for r in E.win(keep, *hold) if r["inst"] == nm])
        dm = E.stats([r for r in E.win(drop, *hold) if r["inst"] == nm])
        print(f"        {nm:11s} holdout keep {km[0]:+.3f} (n {km[2]}) vs drop {dm[0]:+.3f} (n {dm[2]})")
    pos, tot = year_sign(keep, drop)
    ok = zs["HOLDOUT"][2] >= Z_NEEDED and zs["discovery"][2] == zs["discovery"][2] and zs["discovery"][0] > zs["discovery"][1] and zs["fresh"][0] >= zs["fresh"][1] and tot > 0 and pos / tot >= 0.7
    print(f"     years keep > drop: {pos} of {tot} | VERDICT: {'IMPROVES' if ok else 'NOT IMPROVES'}")
    return ok


# ------------------------------------------------------------------ PART 4: lead-lag
def lead_follow(insts, leader, followers, rows_by):
    by_name = {i.name: i for i in insts}
    L = by_name[leader]
    out = []
    for fname in followers:
        F = by_name[fname]
        forced = {}
        for r in rows_by[leader]:
            ts = L.t[r["sig"]]
            j = int(np.searchsorted(F.t, ts))
            if j < len(F.t) and F.t[j] == ts:
                forced[j] = r["dir"]
        rows = IM.simulate(F, 70.0, 30.0, forced=forced)
        for r in rows:
            r["inst"] = fname
        out += rows
    return out


def report_period_line(label, rows):
    parts = []
    for lab, per in (("disc", disc), ("HOLD", hold), ("fresh", fresh)):
        m, se, n = E.stats(E.win(rows, *per))
        parts.append(f"{lab} n {n:4d} net {m:+.3f} (se {se:.3f}, p {RO.pval(m, se):.4f})")
    print(f"   {label:46s} " + " | ".join(parts))


def part4(insts, rows_by):
    print(f"\n######## PART 4: is NAS100 the leader? SPX500 + US30 traded on NAS100's signals (K = 1) ########")
    own = rows_by["SPX500_USD"] + rows_by["US30_USD"]
    fol = lead_follow(insts, "NAS100_USD", ["SPX500_USD", "US30_USD"], rows_by)
    report_period_line("SPX500 + US30 on their OWN signals", own)
    report_period_line("SPX500 + US30 on NAS100's signals", fol)
    for nm in ("SPX500_USD", "US30_USD"):
        report_period_line(f"   {nm} on NAS100's signals", [r for r in fol if r["inst"] == nm])
    ctl = lead_follow(insts, "SPX500_USD", ["NAS100_USD"], rows_by)
    report_period_line("control: NAS100 on SPX500's signals", ctl)
    report_period_line("reference: NAS100 on its OWN signals", rows_by["NAS100_USD"])
    om, ose, _ = E.stats(E.win(own, *hold))
    fm, fse, fn = E.stats(E.win(fol, *hold))
    z = (fm - om) / math.sqrt(ose ** 2 + fse ** 2)
    ffresh = E.stats(E.win(fol, *fresh))[0]
    leads = fm > 0 and RO.pval(fm, fse) < ALPHA and z >= Z_NEEDED and ffresh > 0
    print(f"   VERDICT: followers holdout net {fm:+.3f} (p {RO.pval(fm, fse):.4f}) vs own {om:+.3f}, z {z:+.2f}, fresh {ffresh:+.3f} -> NAS100 LEADS: {'YES' if leads else 'NO'}")


# ------------------------------------------------------------------ self-tests
def selftest(insts, rows_by):
    for inst in insts:
        ref = IM.simulate(inst, 70.0, 30.0)
        assert len(ref) == len(rows_by[inst.name]) and abs(sum(r["R"] for r in ref) - sum(r["R"] for r in rows_by[inst.name])) < 1e-9
    nas = next(i for i in insts if i.name == "NAS100_USD")
    forced = {r["sig"]: r["dir"] for r in rows_by["NAS100_USD"]}
    again = IM.simulate(nas, 70.0, 30.0, forced=forced)
    assert len(again) == len(rows_by["NAS100_USD"]) and abs(sum(r["R"] for r in again) - sum(r["R"] for r in rows_by["NAS100_USD"])) < 1e-6, "forced replay of NAS100's own signals differs"
    print(f"self-test 1+2 passed: base trade lists reproduce research_rsi_open_improve.simulate ({[len(rows_by[n]) for n in NAMES]} trades) and a forced replay of NAS100's own signals reproduces them", flush=True)


def selftest_rw(us_dir):
    d = V.load(us_dir, "SPX500_USD", "M5")
    t = d["t"]
    mid = (d["bid_c"] + d["ask_c"]) / 2
    dl = np.diff(np.log(mid))
    sig = float(1.4826 * np.median(np.abs(dl - np.median(dl))))
    rng = np.random.default_rng(11)
    n, K = len(t), 60
    steps = rng.normal(ENG.null_log_mean(sig, K), sig / math.sqrt(K), (n, K))
    path = 4000.0 * np.exp(np.cumsum(steps.reshape(-1)).reshape(n, K))
    cl = path[:, -1]
    op = np.concatenate([[4000.0], cl[:-1]])
    syn = {"t": t, "vol": d["vol"]}
    for side in ("bid", "ask"):
        syn[f"{side}_o"], syn[f"{side}_c"], syn[f"{side}_h"], syn[f"{side}_l"] = op, cl, *ENG.with_open_extrema(op, path.max(axis=1), path.min(axis=1))
    tab = day_table(IM.Inst("SPX500_USD", syn, S.US["SPX500_USD"]))
    out = []
    for k in ("g1", "g2"):
        v = np.array([r[k] for r in tab])
        tt = v.mean() / (v.std(ddof=1) / math.sqrt(len(v)))
        assert abs(tt) < 3.5, f"random walk: {k} t {tt:+.2f}"
        out.append(f"{k} {v.mean():+.2f} bp (t {tt:+.2f})")
    print(f"self-test 3 passed: Part 1 on a random walk ({len(tab)} sessions): " + ", ".join(out), flush=True)


def posthoc(rows):
    """POST-HOC DESCRIPTIVE, added after Parts 1-4 had been read; no verdict, nothing here is a test."""
    print("\n######## POST-HOC (written after reading Parts 1-4; descriptive only, NOT a test) ########")
    yrs = sorted({r["date"][:4] for r in rows})
    print("   net R per trade by year: own trades of NAS100 | SPX500 + US30 | gap-aligned keep / drop (all three indices) | NAS100 gap-aligned keep / drop")
    for y in yrs:
        def m(sel):
            v = [r["R"] for r in sel]
            return (f"{np.mean(v):+.2f} ({len(v):3d})" if len(v) else "   -      ")
        ry = [r for r in rows if r["date"][:4] == y]
        nas = [r for r in ry if r["inst"] == "NAS100_USD"]
        oth = [r for r in ry if r["inst"] != "NAS100_USD"]
        ka = [r for r in ry if r["gap_al"] is True]
        da = [r for r in ry if r["gap_al"] is False]
        kn = [r for r in nas if r["gap_al"] is True]
        dn = [r for r in nas if r["gap_al"] is False]
        print(f"   {y}: NAS {m(nas)} | SPX+US30 {m(oth)} | gap-aligned {m(ka)} / against {m(da)} | NAS aligned {m(kn)} / against {m(dn)}")
    nas = [r for r in rows if r["inst"] == "NAS100_USD"]
    for lab, per in (("discovery", disc), ("holdout", hold), ("fresh", fresh)):
        a = E.stats([r for r in E.win(nas, *per) if r["gap_al"] is True])
        b = E.stats([r for r in E.win(nas, *per) if r["gap_al"] is False])
        print(f"   NAS100 {lab:9s}: gap-aligned n {a[2]:4d} net {a[0]:+.3f} (se {a[1]:.3f}) | against n {b[2]:4d} net {b[0]:+.3f} (se {b[1]:.3f})")
    for lab, sel in (("NAS100", nas), ("SPX500 + US30", [r for r in rows if r["inst"] != "NAS100_USD"])):
        R = np.array(sorted((r["R"] for r in sel), reverse=True))
        k = max(int(round(0.05 * len(R))), 1)
        print(f"   {lab}: {len(R)} trades, win rate {np.mean(R > 0):.0%}, mean {R.mean():+.3f}, best 5% of trades earn {R[:k].sum() / R.sum():.0%} of the total R, mean without them {R[k:].mean():+.3f}")


def main(us_dir):
    print(ENG.ctl(), flush=True)
    rng = np.random.default_rng(20261206)
    selftest_rw(us_dir)
    BH.set_lines(70, 30)
    insts = [IM.Inst(n, V.load(us_dir, n, "M5"), S.US[n]) for n in NAMES]
    rows_by = base_rows(insts)
    selftest(insts, rows_by)
    part1(insts, rng)
    rows = add_features(insts, rows_by)
    print(f"\nbase rule: {len(rows)} trades, net {E.stats(rows)[0]:+.3f}; holdout {E.stats(E.win(rows, *hold))[0]:+.3f} (n {len(E.win(rows, *hold))}); by A (agreement): " + ", ".join(f"A={a}: n {sum(1 for r in rows if r['agree'] == a)}" for a in (0, 1, 2)))
    print(f"\n######## PART 2: cross-index agreement (K = 1) ########")
    ok2 = filter_verdict("A = 2 (both other indices' RSI beyond 55 / 45 on the same bar) vs A <= 1", rows, lambda r: r["agree"] == 2)
    print("   descriptive splits of the holdout by A: " + " | ".join(f"A={a}: n {len(E.win([r for r in rows if r['agree'] == a], *hold))} net {E.stats(E.win([r for r in rows if r['agree'] == a], *hold))[0]:+.3f}" for a in (0, 1, 2)))
    print(f"\n######## PART 3: pre-open conditions (K = 2) ########")
    ok3a = filter_verdict("(a) overnight gap in the trade's direction vs against", rows, lambda r: r["gap_al"])
    thr = float(np.quantile([r["gapmag"] for r in E.win(rows, *disc) if r["gapmag"] is not None], 2 / 3))
    print(f"   big-gap cut point (top tercile of |gap| / ATR14 over 2016-2020 trades): {thr:.2f}")
    ok3b = filter_verdict("(b) BIG gap (|gap| / ATR14 in the top tercile) vs the rest", rows, lambda r: None if r["gapmag"] is None else r["gapmag"] >= thr)
    part4(insts, rows_by)
    posthoc(rows)
    print(f"\nSUMMARY: Part 2 agreement {'IMPROVES' if ok2 else 'no'}; Part 3 gap aligned {'IMPROVES' if ok3a else 'no'}, big gap {'IMPROVES' if ok3b else 'no'} (Part 1 and Part 4 verdicts above).")


if __name__ == "__main__":
    main(sys.argv[1])
