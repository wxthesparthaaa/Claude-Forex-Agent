"""
Research, 2026-12-08, follow-up to research_veteran_traders (written AFTER that result: no interview method reached the user's +1 R). PRE-REGISTERED before any tight-stop number was computed.

IDEA: the veterans' common advice is a very tight stop and letting winners run. R is measured against the stop, so apply that to the entries that ALREADY have a verified edge here instead of to new ones.
ENTRIES (NAS100_USD, M5 real bid / ask 2016-01..2026-12):
  BRK   RSI(14) crosses above 70 / below 30, 09:30-15:50 New York (the live RSI Breakout)
  OPEN  RSI(14) crosses above 75 / below 25, 09:30-09:55 (the live RSI Open)
  NOISE the noise-area momentum decisions (the live NAS100 Momentum)
STOPS: BRK / OPEN: 1.5 (live), 1.0, 0.5, 0.25 x ATR14 of the 5-minute bars.  NOISE: 0.5 (live), 0.25, 0.1 x the average daily range.
EXITS: BRK / OPEN: RSI back through 50 (live), or LET RUN to 15:55 New York.  NOISE: its own rule.
Entry at the open of the bar after the signal. Only a stop (no target), so the order of events inside a bar is never ambiguous. A gap through the stop fills at the open.
FAMILY: K = 2 x 4 x 2 + 3 = 19.  PERIODS: discovery 2016-2020, holdout 2021-01..2025-09, fresh 2025-10 on.
STRESS (the point of a tight stop is that execution matters): entry one bar later AND every stop filled one full spread worse.
NULL: zero spread on 10 sign-flip surrogates.
DECISION (fixed now): USER'S GOAL = holdout net mean R >= +1.0 with >= 50 trades, discovery net > 0, and holdout stressed net >= +0.5. Also printed: what the best DISCOVERY cell of each entry did in the holdout.
DISCLOSURE: NAS100 was picked after seeing three indices; the entries were chosen on these same years. So even a pass would be a hypothesis for a forward test, not proof. SPX500 / US30 are printed for BRK and OPEN as a check.
Run: venv/Scripts/python.exe scripts/research_tight_stop_R_2026_12_08.py <index M5 dir>
"""
import math
import os
import sys
from datetime import datetime, timedelta, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import research_noise_area_momentum_2026_12_07 as NA  # noqa: E402
import research_trader_interviews_2026_12_07 as TI  # noqa: E402
import rsi_breakout_addon as rb  # noqa: E402

SEEDS = 10
PER = (("2016-20", "2016-01-01", "2021-01-01"), ("2021-25", "2021-01-01", "2025-10-01"), ("2025-26", "2025-10-01", "2027-01-01"))
STOPS, NOISE_STOPS = (1.5, 1.0, 0.5, 0.25), (0.5, 0.25, 0.1)


class Prep:
    def __init__(self, raw):
        self.raw = raw
        mid = {k: (raw["bid_" + k] + raw["ask_" + k]) / 2 for k in "hlc"}
        h, l, c = mid["h"], mid["l"], mid["c"]
        t = raw["t"].tolist()
        starts = [datetime.fromtimestamp(x, timezone.utc) for x in t]
        self.date = [s.date().isoformat() for s in starts]
        ny_min, ny_day, _, _ = TI.clock(raw["t"])
        self.day = ny_day.tolist()
        weekday = ((ny_day + 3) % 7).tolist()
        short = {d for d in set(self.day) if rb.is_short_session(datetime(1970, 1, 1, 12) + timedelta(days=int(d)))}
        m = ny_min.tolist()
        self.in_session = [w < 5 and 570 <= x <= (760 if d in short else 950) for x, d, w in zip(m, self.day, weekday)]
        self.opening = [w < 5 and 570 <= x <= 595 for x, w in zip(m, weekday)]
        self.exit_bar = [w >= 5 or x >= (775 if d in short else 955) or x < 570 for x, d, w in zip(m, self.day, weekday)]
        self.rsi = rb.rsi_series(c.tolist())
        pc = np.concatenate([[c[0]], c[:-1]])
        tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
        cs = np.cumsum(np.concatenate([[0.0], tr]))
        atr = np.full(len(c), np.nan)
        atr[14:] = (cs[15:] - cs[1:-14]) / 14
        self.atr = atr.tolist()
        self.a = {k: raw[k].tolist() for k in TI.KEYS}
        self.t = t

    def signals(self, hi, lo, opening_only):
        window = self.opening if opening_only else self.in_session
        out = []
        r = self.rsi
        for i in range(20, len(r) - 1):
            if not window[i] or self.t[i] - self.t[i - 1] > 900:
                continue
            if r[i - 1] <= hi < r[i]:
                out.append((i, 1))
            elif r[i - 1] >= lo > r[i]:
                out.append((i, -1))
        return out


def trades(P, name, signals, stop_atr, let_run, delay=0, slip=0.0):
    a, out, free = P.a, [], 0
    n = len(P.t)
    for i, d in signals:
        e = i + 1 + delay
        if i < free or e >= n - 1 or P.day[e] != P.day[i] or P.exit_bar[e] or P.atr[i] != P.atr[i]:
            continue
        entry = a["ask_o"][e] if d == 1 else a["bid_o"][e]
        risk = stop_atr * P.atr[i]
        stop = entry - d * risk
        px, j = None, e
        while True:
            spread = a["ask_o"][j] - a["bid_o"][j]
            if (d == 1 and a["bid_l"][j] <= stop) or (d == -1 and a["ask_h"][j] >= stop):
                gap = a["bid_o"][j] if d == 1 else a["ask_o"][j]
                px = (min(stop, gap) if d == 1 else max(stop, gap)) if j > e else stop
                px -= d * slip * spread
                break
            nxt = j + 1
            if nxt >= n or P.day[nxt] != P.day[i]:
                px = a["bid_c"][j] if d == 1 else a["ask_c"][j]
                break
            if P.exit_bar[nxt] or (not let_run and ((d == 1 and P.rsi[j] < 50) or (d == -1 and P.rsi[j] > 50))):
                px = a["bid_o"][nxt] if d == 1 else a["ask_o"][nxt]
                j = nxt
                break
            j = nxt
        out.append({"date": P.date[i], "pair": name, "R": (px - entry) * d / risk, "i": i})
        free = j
    return out


def noise_trades(raw, stop_k, delay=0, slip=0.0):
    A = NA.sessions(raw)
    X = NA.derived(A)
    bo, bl, bc, ao, ah, ac = (A[k] for k in ("bid_o", "bid_l", "bid_c", "ask_o", "ask_h", "ask_c"))
    h, l = ((A["bid_" + k] + A["ask_" + k]) / 2 for k in "hl")
    D = len(A["date"])
    datr = TI.sma_atr(np.nanmax(h, axis=1), np.nanmin(l, axis=1), X["c"][np.arange(D), X["last"]])
    out = []
    for d, side, ei, xs, bp in NA.run(A, X, delay=delay):
        risk = stop_k * datr[d - 1]
        entry = float(ao[d, ei] if side == 1 else bo[d, ei])
        px = entry + side * bp * float(X["o"][d, 0]) / 1e4
        level = entry - side * risk
        at_close = xs == X["last"][d] and abs(px - float(bc[d, xs] if side == 1 else ac[d, xs])) < 1e-7
        for s in range(ei, xs + 1 if at_close else xs):
            if bl[d, s] != bl[d, s]:
                continue
            if (side == 1 and bl[d, s] <= level) or (side == -1 and ah[d, s] >= level):
                px = level if s == ei else (min(level, float(bo[d, s])) if side == 1 else max(level, float(ao[d, s])))
                px -= side * slip * float(ao[d, s] - bo[d, s])
                break
        out.append({"date": A["date"][d], "pair": "NAS100_USD", "R": (px - entry) * side / risk})
    return out


def stats(rows):
    n = len(rows)
    if not n:
        return float("nan"), float("nan"), 0
    x = np.array([r["R"] for r in rows])
    m = float(x.mean())
    by = {}
    for r in rows:
        by[r["date"]] = by.get(r["date"], 0.0) + r["R"] - m
    return m, math.sqrt(sum(v * v for v in by.values())) / n, n


def line(label, res):
    cells = []
    keep = {}
    for plab, a, b in PER:
        w = {k: [r for r in v if a <= r["date"] < b] for k, v in res.items()}
        m, se, n = stats(w["net"])
        x = np.array([r["R"] for r in w["net"]])
        null = float(np.mean([stats(w[f"null{k}"])[0] for k in range(SEEDS)]))
        keep[plab] = {"n": n, "net": m, "stress": stats(w["stress"])[0], "edge": stats(w["gross"])[0] - null}
        eq = np.concatenate([[0.0], np.cumsum(x)])
        cells.append(f"   {label if plab == PER[0][0] else '':22s} {plab} | {n:5d} | {m:+.3f} ({se:.3f}) | {stats(w['stress'])[0]:+.3f} | {keep[plab]['edge']:+.3f} | {100 * np.mean(x > 0):3.0f}% | {x[x > 0].mean():+6.2f} | "
                     f"{np.sort(x)[:max(len(x) - max(1, len(x) // 100), 1)].mean():+.3f} | {float((np.maximum.accumulate(eq) - eq).max()):6.0f} | {longest_losing(x):4d}")
    print("\n".join(cells))
    return keep


def longest_losing(x):
    best = run = 0
    for v in x:
        run = run + 1 if v <= 0 else 0
        best = max(best, run)
    return best


HEAD = "   entry, stop, exit      period |     n | net R (se)      | stressed | gross-null | win% | avg win | net without best 1% | largest fall R | most losses in a row"


def main(us_dir):
    raws = {n: TI.load_npz(os.path.join(us_dir, f"{n}_M5.npz")) for n in ("NAS100_USD", "SPX500_USD", "US30_USD")}
    summary = []
    for name, raw in raws.items():
        versions = {"net": Prep(raw), "gross": Prep(TI.widen(raw, 0.0))}
        for k in range(SEEDS):
            versions[f"null{k}"] = Prep(TI.flip(raw, 31 * k + len(name)))
        print(f"\n######## {name} ########\n{HEAD}")
        for entry, hi, lo, opening in (("BRK", 70.0, 30.0, False), ("OPEN", 75.0, 25.0, True)):
            sig = {k: P.signals(hi, lo, opening) for k, P in versions.items()}
            for stop in STOPS:
                for let_run in (False, True):
                    res = {k: trades(P, name, sig[k], stop, let_run) for k, P in versions.items()}
                    res["stress"] = trades(versions["net"], name, sig["net"], stop, let_run, delay=1, slip=1.0)
                    label = f"{entry} {stop:g} ATR {'let run' if let_run else 'RSI50'}"
                    keep = line(label, res)
                    if name == "NAS100_USD":
                        summary.append((entry, label, keep))
        if name != "NAS100_USD":
            continue
        for stop in NOISE_STOPS:
            res = {"net": noise_trades(raw, stop), "gross": noise_trades(TI.widen(raw, 0.0), stop), "stress": noise_trades(raw, stop, delay=1, slip=1.0)}
            for k in range(SEEDS):
                res[f"null{k}"] = noise_trades(TI.flip(raw, 31 * k + 10), stop)
            label = f"NOISE {stop:g} daily"
            summary.append(("NOISE", label, line(label, res)))

    print("\n######## VERDICT (NAS100) ########")
    met = [label for _, label, k in summary if k["2021-25"]["net"] >= 1.0 and k["2021-25"]["n"] >= 50 and k["2016-20"]["net"] > 0 and k["2021-25"]["stress"] >= 0.5]
    print(f"   cells meeting the user's goal: {met or 'NONE'}")
    for entry in ("BRK", "OPEN", "NOISE"):
        best = max((s for s in summary if s[0] == entry), key=lambda s: s[2]["2016-20"]["net"])
        k = best[2]
        print(f"   {entry}: best in discovery = {best[1]} ({k['2016-20']['net']:+.3f}) -> holdout {k['2021-25']['net']:+.3f} (stressed {k['2021-25']['stress']:+.3f}), fresh {k['2025-26']['net']:+.3f}")


if __name__ == "__main__":
    main(sys.argv[1])
