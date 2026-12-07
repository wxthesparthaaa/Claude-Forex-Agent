"""
Post-hoc execution check (2026-12-07) of the VOLBO cell on US indices: the M15 run counted a stop in the ENTRY bar even when it was the bar's opening print (which comes before the entry). Same rule on M5 bars with two bounds:
HARSH (stop in the entry bar counts, as before) and GENEROUS (it counts only if the entry bar CLOSES beyond the stop). The truth lies between. Null = the same rule and bound on 10 sign-flip surrogates.
Run: venv/Scripts/python.exe scripts/research_volbo_m5_bounds_2026_12_07.py <index M5 dir>
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import research_creator_strategies_2026_12_07 as C  # noqa: E402

TI, E = C.TI, C.TI.E


def run(raw, name, generous):
    B, P = TI.Bars(raw, name, "IDX"), TI.Px(raw)
    original = TI.manage

    def manage(P_, d, m, fill, stop, tgt, end, by_stop, exit_open=False):
        beyond = P_.bc[m] <= stop if d == 1 else P_.ac[m] >= stop
        if generous and by_stop and not beyond and m < end:
            return original(P_, d, m + 1, fill, stop, tgt, end, False, exit_open)
        return original(P_, d, m, fill, stop, tgt, end, by_stop, exit_open)

    TI.manage = manage
    try:
        return TI.simulate(B, P, C.volbo(B))
    finally:
        TI.manage = original


def main(us_dir):
    raws = {n: TI.load_npz(os.path.join(us_dir, f"{n}_M5.npz")) for n in TI.IDX}
    for lab, gen in (("HARSH", False), ("GENEROUS", True)):
        res = {m: [] for m in ["gross", "net"] + [f"null{k}" for k in range(10)]}
        for ni, (name, raw) in enumerate(raws.items()):
            res["gross"] += run(TI.widen(raw, 0.0), name, gen)
            res["net"] += run(raw, name, gen)
            for k in range(10):
                res[f"null{k}"] += run(TI.flip(raw, 1000 * ni + k + 7), name, gen)
        print(f"\n{lab}: period | n | gross R (se) | surrogate | gross minus surrogate | net R (se)")
        for plab, per in (("2016-20", TI.DISC), ("2021-25", TI.HOLD), ("2025-26", TI.FRESH)):
            g, gse, n = E.stats(E.win(res["gross"], *per))
            nm = float(np.mean([E.stats(E.win(res[f"null{k}"], *per))[0] for k in range(10)]))
            net, nse, _ = E.stats(E.win(res["net"], *per))
            print(f"   {plab} | {n:5d} | {g:+.3f} ({gse:.3f}) | {nm:+.3f} | {g - nm:+.3f} | {net:+.3f} ({nse:.3f})")
        for name in TI.IDX:
            x = [r for r in E.win(res["net"], *TI.HOLD) if r["pair"] == name]
            print(f"      net 2021-25 {name}: {E.stats(x)[0]:+.3f} (n {len(x)})")


if __name__ == "__main__":
    main(sys.argv[1])
