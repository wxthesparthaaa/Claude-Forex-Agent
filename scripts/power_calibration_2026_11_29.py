"""
Statistical-gate power calibration (2026-11-29; follow-up audit item 'calibrate the complete research pipeline'). DESIGN FIXED BEFORE RUNNING.
QUESTION: if a rule has a TRUE mean gross expectancy of mu R per trade, how often does the GROSS-EDGE verdict of METHODOLOGY.md section 9 pass it, gate by gate and jointly?
SCOPE (stated limit): this calibrates only the STATISTICAL gates on synthetic trade results; it does NOT include the signal-search step, the simulator, or serial / cross-sectional dependence, so the real pipeline's power is LOWER than reported here.
MODEL: per-trade R ~ Normal(mu, sd), independent; 9 instruments of equal weight; half long, half short; trades split discovery : holdout : fresh = 46 : 43 : 9 percent (the split of the real breakout cell); the random-walk benchmark of the cell is
a draw from Normal(0, 0.04) (the observed se of the benchmark) and the gate needs (gross - benchmark) / sqrt(se_gross^2 + 0.04^2) >= 2.
GATES (pooled gross verdict, as report() v2): pooled p < alpha (one-sided, z-test on the pooled mean), discovery mean > 0, holdout mean > 0, long mean > 0 and short mean > 0, mean > 0 on a majority (>= 5) of the 9 instruments, benchmark excess z >= 2; INSUFFICIENT if holdout n < 150.
GRID: mu in {0, 0.02, 0.05, 0.08, 0.15, 0.25}; n_total in {1400 (the size of a typical forex cell), 5000}; sd in {1.0, 1.3}; alpha in {0.0042 (K = 12), 0.0028 (K = 18), 0.05 (a single pre-registered test)}. 20,000 simulations per cell, seeded.
ALSO printed: the number of independent trades needed for 80 % power on the pooled-p gate alone (normal approximation), and the joint pass rate of the PROFITABLE verdict when the same mu is the NET expectancy (holdout net p < alpha, +20 % cost and delay stress approximated by mu - 0.02, fresh net > 0).
Run: python scripts/power_calibration_2026_11_29.py [benchmark se, default 0.04]
"""
import math
import sys

import numpy as np

SIMS = 20000
BENCH_SE = float(sys.argv[1]) if len(sys.argv) > 1 else 0.04   # 0.04 = 3 seeds (original); 0.015 = 20 seeds (engine v2); 0 = no benchmark noise


def sim(mu, n, sd, alpha, rng, net=False):
    z_alpha = {0.0042: 2.637, 0.0028: 2.77, 0.05: 1.645}[alpha]
    nd, nh = int(0.46 * n), int(0.43 * n)
    nf = n - nd - nh
    # per-trade R drawn as group means: draw sums directly by Normal approximation for speed (exact for Normal trades)
    # build instrument x direction x period blocks: 9 instruments x 2 directions x 3 periods
    def block_mean(count):
        return rng.normal(mu, sd / math.sqrt(max(count, 1)), SIMS)
    per = {}
    tot_n = 0
    sums = {"pooled": np.zeros(SIMS), "disc": np.zeros(SIMS), "hold": np.zeros(SIMS), "fresh": np.zeros(SIMS), "long": np.zeros(SIMS), "short": np.zeros(SIMS)}
    cnt = {"pooled": 0, "disc": 0, "hold": 0, "fresh": 0, "long": 0, "short": 0}
    inst_sum = [np.zeros(SIMS) for _ in range(9)]
    inst_cnt = [0] * 9
    for pi, (name, npd) in enumerate((("disc", nd), ("hold", nh), ("fresh", nf))):
        for i in range(9):
            for dname in ("long", "short"):
                c = max(int(npd / 18), 1)
                m = block_mean(c)
                s = m * c
                sums["pooled"] += s
                sums[name] += s
                sums[dname] += s
                inst_sum[i] += s
                cnt["pooled"] += c
                cnt[name] += c
                cnt[dname] += c
                inst_cnt[i] += c
    gm = sums["pooled"] / cnt["pooled"]
    se = sd / math.sqrt(cnt["pooled"])
    g_p = gm / se >= z_alpha
    g_disc = sums["disc"] / cnt["disc"] > 0
    g_hold = sums["hold"] / cnt["hold"] > 0
    g_dir = (sums["long"] / cnt["long"] > 0) & (sums["short"] / cnt["short"] > 0)
    npos = sum((inst_sum[i] / inst_cnt[i] > 0).astype(int) for i in range(9))
    g_maj = npos >= 5
    bm = rng.normal(0, BENCH_SE, SIMS)
    g_bench = (gm - bm) / math.sqrt(se ** 2 + BENCH_SE ** 2) >= 2.0
    suff = cnt["hold"] >= 150
    allg = g_p & g_disc & g_hold & g_dir & g_maj & g_bench & suff
    out = dict(p=g_p.mean(), disc=g_disc.mean(), hold=g_hold.mean(), dir=g_dir.mean(), maj=g_maj.mean(), bench=g_bench.mean(), joint=allg.mean(), suff=suff)
    if net:
        hm = sums["hold"] / cnt["hold"]
        hse = sd / math.sqrt(cnt["hold"])
        prof = allg & (hm / hse >= z_alpha) & (hm - 0.02 > 0) & (sums["fresh"] / cnt["fresh"] > 0)
        out["prof"] = prof.mean()
    return out


def main():
    rng = np.random.default_rng(20261129)
    print("SD 1.0 and 1.3 | gates pass rates (independent normal trades; real power is lower)")
    print(f"{'alpha':>7s} {'n':>5s} {'sd':>4s} {'mu':>5s} | {'pooled p':>8s} {'disc>0':>6s} {'hold>0':>6s} {'L&S>0':>6s} {'major.':>6s} {'bench':>6s} | {'JOINT':>6s} {'PROFIT(net=mu)':>14s}")
    for alpha in (0.0042, 0.0028, 0.05):
        for n in (1400, 5000):
            for sd in (1.0, 1.3):
                for mu in (0.0, 0.02, 0.05, 0.08, 0.15, 0.25):
                    r = sim(mu, n, sd, alpha, rng, net=True)
                    print(f"{alpha:7.4f} {n:5d} {sd:4.1f} {mu:5.2f} | {r['p']:8.1%} {r['disc']:6.1%} {r['hold']:6.1%} {r['dir']:6.1%} {r['maj']:6.1%} {r['bench']:6.1%} | {r['joint']:6.1%} {r['prof']:14.1%}")
    print("\nIndependent trades needed for 80% power on the pooled-p gate alone (one-sided, normal approximation):")
    for alpha, za in ((0.0042, 2.637), (0.0028, 2.77), (0.05, 1.645)):
        for sd in (1.0, 1.3):
            print(f"  alpha {alpha}: sd {sd}: " + ", ".join(f"mu {mu:.2f} -> {int(((za + 0.8416) * sd / mu) ** 2):,}" for mu in (0.02, 0.05, 0.08, 0.15, 0.25)))


if __name__ == "__main__":
    sys.exit(main())
