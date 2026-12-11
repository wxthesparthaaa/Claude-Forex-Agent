"""
Research, 2026-12-10 (user: "test out this idea": the 'caveman' opening-range breakout with a retest entry). PRE-REGISTERED before any number was computed.

RULE (US indices NAS100 / SPX500 / US30, M5 real bid / ask 2016-01..2026-12, New York time):
  1. Range = the first 15-minute candle: M5 bars 09:30, 09:35, 09:40. High = highest mid high, low = lowest mid low. width = high - low.
  2. From 09:45, the FIRST M5 bar whose mid CLOSE is outside the range is the breakout (above = long only, below = short only). 'Caveman no chase': no entry on the breakout bar.
  3. Zone (the broken edge turned support / resistance), depth Z x width: long zone = [high - Z*width, high]; short zone = [low, low + Z*width]. Z in {0.25, 0.5}.
  4. Entry: LIMIT at the near edge of the zone (long: at the high; short: at the low), filled on the first later bar that touches it (at the open if the bar opens through it). Cancelled if a bar closes beyond the far edge of the zone first, or after 15:00. Stop = far edge of the zone (a stop and an entry in the same bar = loss).
  5. Exit: TARGET 2R (fixed) or hold to 15:55 (END). Stop first if both are touched in one bar; gaps fill at the open. Max one trade a day.
BASELINE (not in the family, for reference): the plain breakout, enter at the next open after the breakout close, stop at the opposite end of the range, hold to 15:55.
FAMILY: 3 indices x 2 depths x 2 exits = 12 cells, Bonferroni alpha 0.05/12. Periods: discovery 2016-20, holdout 2021-01..2025-09, fresh 2025-10 on.
NULL: 10 sign-flip surrogates at zero spread (same rule). Gross = zero spread.
DECISION (fixed now): REAL EDGE = holdout gross-null > 0 with p < alpha AND discovery same sign AND holdout net > 0 and net with +20% spread > 0 AND n >= 100. User's goal bar (mean net R >= +1.0 in the holdout, n >= 50) printed too.
BUG FOUND AND FIXED BEFORE REPORTING: the first run let the 2R target count inside the bar where the limit filled, although that bar's high may have come before the fill (look-ahead; the random-direction null showed +0.2 R). Now only the stop can trigger in the fill bar.
DISCLOSURE: the strategy is the user's idea as told, so there is no selection on these years, but the zone depths and the 2R target are my reading of 'recent support zone' and 'smash take profit'.
Run: venv/Scripts/python.exe scripts/research_orb_retest_2026_12_10.py <index M5 dir>
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import research_tight_stop_R_2026_12_08 as T  # noqa: E402

TI = T.TI
SEEDS, K = 10, 12
PER = T.PER
DATES = {}


def day_dates(raw):
    key = (len(raw["t"]), int(raw["t"][0]))
    if key not in DATES:
        from datetime import datetime, timezone
        DATES[key] = [datetime.fromtimestamp(int(x), timezone.utc).date().isoformat() for x in raw["t"][::1]]
    return DATES[key]


def simulate(raw, Z, exit_mode, baseline=False):
    ny_min, ny_day, _, _ = TI.clock(raw["t"])
    wd = (ny_day + 3) % 7
    bo, bh, bl, bc = (raw["bid_" + k] for k in "ohlc")
    ao, ah, al, ac = (raw["ask_" + k] for k in "ohlc")
    mh, ml, mc = (bh + ah) / 2, (bl + al) / 2, (bc + ac) / 2
    dates = day_dates(raw)
    ud, first = np.unique(ny_day, return_index=True)
    ends = np.concatenate([first[1:], [len(ny_day)]])
    out = []
    for s, e in zip(first.tolist(), ends.tolist()):
        if wd[s] >= 5:
            continue
        mins = ny_min[s:e]
        w = np.flatnonzero(mins == 570)
        if not len(w):
            continue
        p = s + int(w[0])
        if p + 4 >= e or ny_min[p + 1] != 575 or ny_min[p + 2] != 580:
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
        last = j
        while last + 1 < e and ny_min[last + 1] <= 955:
            last += 1
        if baseline:
            k = j + 1
            entry = ao[k] if d == 1 else bo[k]
            stop = rl if d == 1 else rh
            fill_bar = k
        else:
            top, bot = (rh, rh - Z * width) if d == 1 else (rl + Z * width, rl)
            far = bot if d == 1 else top
            fill_bar, entry = None, None
            for k in range(j + 1, last + 1):
                if ny_min[k] > 900:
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
        if risk <= 0:
            continue
        target = entry + d * 2 * risk if exit_mode == "2R" and not baseline else None
        px = None
        k = fill_bar
        while True:
            lo_hit = (bl[k] <= stop) if d == 1 else (ah[k] >= stop)
            if lo_hit:
                gap = bo[k] if d == 1 else ao[k]
                px = (min(stop, gap) if d == 1 else max(stop, gap)) if k > fill_bar else stop
                break
            if target is not None and k > fill_bar and ((d == 1 and bh[k] >= target) or (d == -1 and al[k] <= target)):
                px = target
                break
            if k >= last:
                px = bc[k] if d == 1 else ac[k]
                break
            k += 1
        out.append({"date": dates[p], "R": (px - entry) * d / risk})
    return out


def line(label, res):
    keep = {}
    for plab, a, b in PER:
        w = {k: [r for r in v if a <= r["date"] < b] for k, v in res.items()}
        m, se, n = T.stats(w["net"])
        null = float(np.mean([T.stats(w[f"null{k}"])[0] for k in range(SEEDS)]))
        nullsd = float(np.std([T.stats(w[f"null{k}"])[0] for k in range(SEEDS)]) + 1e-9)
        edge = T.stats(w["gross"])[0] - null
        keep[plab] = {"n": n, "net": m, "stress": T.stats(w["stress"])[0], "edge": edge, "z": edge / math.sqrt(se ** 2 + nullsd ** 2) if n else float("nan")}
        x = np.array([r["R"] for r in w["net"]])
        print(f"   {label if plab == PER[0][0] else '':26s} {plab:7s} | {n:5d} | {m:+.3f} ({se:.3f}) | {keep[plab]['stress']:+.3f} | {edge:+.3f} (z {keep[plab]['z']:+.1f}) | win {100 * np.mean(x > 0) if n else 0:3.0f}% | avg win {x[x > 0].mean() if (x > 0).any() else 0:+.2f}")
    return keep


def main(us_dir):
    summary = []
    for name in ("NAS100_USD", "SPX500_USD", "US30_USD"):
        raw = TI.load_npz(os.path.join(us_dir, f"{name}_M5.npz"))
        gross = TI.widen(raw, 0.0)
        wide = TI.widen(raw, 1.2)
        nulls = [TI.flip(raw, 31 * k + len(name)) for k in range(SEEDS)]
        print(f"\n######## {name} ########\n   cell                       period  |     n | net R (se)      | +20% spr | gross-null            | win | avg win")
        res = {"net": simulate(raw, 0, "END", baseline=True), "gross": simulate(gross, 0, "END", baseline=True), "stress": simulate(wide, 0, "END", baseline=True)}
        for k, nr in enumerate(nulls):
            res[f"null{k}"] = simulate(nr, 0, "END", baseline=True)
        line("BASELINE plain breakout", res)
        for Z in (0.25, 0.5):
            for ex in ("2R", "END"):
                res = {"net": simulate(raw, Z, ex), "gross": simulate(gross, Z, ex), "stress": simulate(wide, Z, ex)}
                for k, nr in enumerate(nulls):
                    res[f"null{k}"] = simulate(nr, Z, ex)
                summary.append((name, f"Z{Z} {ex}", line(f"RETEST zone {Z} exit {ex}", res)))
    alpha_z = 2.88                                   # two-sided-ish z for 0.05/12 (one-sided ~0.0042)
    print("\n######## VERDICT ########")
    real = [(n, c) for n, c, k in summary if k["2021-25"]["z"] > alpha_z and k["2016-20"]["edge"] > 0 and k["2021-25"]["net"] > 0 and k["2021-25"]["stress"] > 0 and k["2021-25"]["n"] >= 100]
    goal = [(n, c) for n, c, k in summary if k["2021-25"]["net"] >= 1.0 and k["2021-25"]["n"] >= 50]
    print(f"   REAL EDGE cells: {real or 'NONE'}")
    print(f"   cells with holdout net R >= +1.0 (n>=50): {goal or 'NONE'}")
    best = max(summary, key=lambda s: s[2]["2021-25"]["net"])
    print(f"   best holdout cell: {best[0]} {best[1]} holdout net {best[2]['2021-25']['net']:+.3f}, discovery {best[2]['2016-20']['net']:+.3f}, fresh {best[2]['2025-26']['net']:+.3f}")


if __name__ == "__main__":
    main(sys.argv[1])
