"""
Daily research routine, 2026-11-30 (Singapore date). PRE-REGISTERED before any result was seen (this docstring is committed before the first run).

FAMILY (new; RESEARCH_INDEX.md has no test of it): the OVERNIGHT GAP AT THE CASH OPEN of the index CFDs, faded or followed.
MECHANISM to test: OANDA's index CFDs trade overnight on thin futures liquidity; the move between the previous cash close and the cash open is made with few participants.
  FADE reading ("tug of war", Lou-Polk-Skouras 2019; the floor-trader "gap fill"): when the full cash market arrives it partly reverses the overnight move.
  FOLLOW reading: the overnight move carries information that the cash session completes.
  The two readings are mutually exclusive, so both are tested; at most one can be true.

DATA: OANDA real bid/ask M5 candles 2016-01 .. 2026-11-24 (scripts/research_bidask_fetch_2026_11_27.py).
  US group: SPX500_USD, NAS100_USD, US30_USD; cash session 09:30-16:00 America/New_York; NYSE holidays and early-close days (src/rsi_breakout_addon.us_short_session_days)
  are skipped as signal days and as "previous session" days are replaced by the last full session before them.
  EU group: DE30_EUR, EU50_EUR (09:00-17:30 Europe/Berlin) and UK100_GBP (08:00-16:30 Europe/London); a session counts only if it has at least 90% of its 5-minute bars.

RULE (all thresholds fixed now, not tuned):
  PC = mid close of the previous session's last cash bar. O = mid open of today's first cash bar (bar start == session open, else no trade).
  A = mean of (cash high - cash low, mid) over the previous 20 qualifying sessions (today excluded). G = O - PC. Signal only if |G| >= 0.25 * A.
  Decision at the CLOSE of the first cash bar (09:30-09:35 New York etc.); entry at the OPEN of the second bar (real ask for longs, bid for shorts).
  FADE (cells US-F, EU-F): direction -sign(G); target = PC; stop = entry + sign(G) * |G| (distance = the gap); skip if the entry is already at or beyond PC.
  FOLLOW (cells US-G, EU-G): direction sign(G); stop = PC; no target; skip if the entry is already at or beyond PC (gap fully filled in the first bar).
  Both: exit at the close of the last cash bar (bid for longs, ask for shorts) if neither stop nor target hit. Stop fills gap-aware (stop level or the bar's open if it
  opened beyond it, engine v2 rule 2); target fills at the target level; a bar touching both counts as the STOP (pessimistic). One trade per index per day. Intraday: no financing.
  R = P&L / |entry - stop|. Gross = the same trade on mid prices (entry, exits and stop/target tests on mid).
  Long/short trades sharing a date across indices are clustered by date for the standard error.

PERIODS: discovery 2016-01..2020-12; holdout 2021-01..2025-09 (halves split at 2023-05-15); fresh 2025-10..2026-11-24.
K = 4 cells (US-F, US-G, EU-F, EU-G); alpha = 0.05 / 4 = 0.0125, one-sided, date-clustered.
VERDICT per cell (fixed now):
  STRICT PASS = holdout >= 300 trades, holdout net mean > 0 with p < 0.0125, both holdout halves net > 0, fresh net > 0, +20% spread holdout net > 0,
                one-bar-delayed entry holdout net > 0, >= 5 trades a week (the routine's shipping bar).
  PRACTICE-TRIAL BAR = the same without the p-value condition (leaderboard only; a practice trial already exists, so nothing would be built from this).
  Otherwise RULED OUT. Discovery is printed and must be > 0 for a credible reading (a cell that is negative in discovery is reported as unstable).
EXPECTED FREQUENCY: |G| >= 0.25 A on roughly 40-60% of days -> about 6-9 trades a week per group of three indices.
SELF-TESTS: (1) random walk: mid prices replaced by a driftless random walk with the same per-bar volatility and the real spreads, same timestamps; mean gross R must be within
  3 se of 0. (2) peeking rule: direction = sign(today's cash close - entry) (look-ahead on purpose) must give a strongly positive mean, proving the harness can see an edge.
DISCLOSURE: the RSI Open walk-forward work of 2026-11-27 looked at whether the RSI signal agrees with the overnight gap (a filter on a different rule); no gap-fade or gap-follow
  trade outcome on these instruments has been looked at in this programme. Printed without verdict: per index, per year, long vs short, trades per week, cost per trade.
Run: python3 scripts/research_cash_open_gap_2026_11_30.py <dir with *_M5.npz>
"""
import os
import sys
from datetime import datetime, timedelta, timezone, date
from zoneinfo import ZoneInfo

import numpy as np

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "src"))
from rsi_breakout_addon import us_short_session_days  # noqa: E402

NY, BER, LON = ZoneInfo("America/New_York"), ZoneInfo("Europe/Berlin"), ZoneInfo("Europe/London")
GROUPS = {
    "US": {"SPX500_USD": (NY, 9 * 60 + 30, 16 * 60), "NAS100_USD": (NY, 9 * 60 + 30, 16 * 60), "US30_USD": (NY, 9 * 60 + 30, 16 * 60)},
    "EU": {"DE30_EUR": (BER, 9 * 60, 17 * 60 + 30), "EU50_EUR": (BER, 9 * 60, 17 * 60 + 30), "UK100_GBP": (LON, 8 * 60, 16 * 60 + 30)},
}
K, ALPHA = 4, 0.05 / 4
TH, NA = 0.25, 20
DISC = (date(2016, 1, 1), date(2020, 12, 31))
HOLD = (date(2021, 1, 1), date(2025, 9, 30))
H1, H2 = (date(2021, 1, 1), date(2023, 5, 14)), (date(2023, 5, 15), date(2025, 9, 30))
FRESH = (date(2025, 10, 1), date(2026, 12, 31))
_US_SHORT = {}


def us_skip(d):
    if d.year not in _US_SHORT:
        _US_SHORT[d.year] = us_short_session_days(d.year)
    return d in _US_SHORT[d.year]


def load(dirpath, name):
    z = np.load(os.path.join(dirpath, f"{name}_M5.npz"))
    return {k: z[k].astype(float) if k != "t" else z[k].astype(np.int64) for k in z.files}


def sessions(raw, tz, o_min, c_min, is_us):
    """List of (date, index array of the cash bars) for qualifying sessions, in order."""
    t = raw["t"]
    loc = [datetime.fromtimestamp(int(x), timezone.utc).astimezone(tz) for x in t]
    mins = np.array([l.hour * 60 + l.minute for l in loc])
    days = np.array([l.date().toordinal() for l in loc])
    incash = (mins >= o_min) & (mins < c_min)
    need = (c_min - o_min) // 5
    out = []
    idx = np.where(incash)[0]
    if len(idx) == 0:
        return out
    splits = np.where(np.diff(days[idx]) != 0)[0] + 1
    for grp in np.split(idx, splits):
        d = date.fromordinal(int(days[grp[0]]))
        if d.weekday() >= 5 or (is_us and us_skip(d)):
            continue
        if len(grp) < 0.9 * need:
            continue
        out.append((d, grp, mins[grp[0]] == o_min))
    return out


def sim(raw, mid, sess, mode, cost_f=1.0, delay=0, peek=False, use_mid=False):
    """Trades for one instrument. mode 'F' fade or 'G' follow. Returns list of dicts (date, R, dir)."""
    bo, bh, bl, bc = raw["bid_o"], raw["bid_h"], raw["bid_l"], raw["bid_c"]
    ao, ah, al, ac = raw["ask_o"], raw["ask_h"], raw["ask_l"], raw["ask_c"]
    mo, mh, ml, mc = mid
    if cost_f != 1.0 and not use_mid:
        hs_o, hs_h, hs_l, hs_c = (ao - bo) / 2 * cost_f, (ah - bh) / 2 * cost_f, (al - bl) / 2 * cost_f, (ac - bc) / 2 * cost_f
        bo, bh, bl, bc = mo - hs_o, mh - hs_h, ml - hs_l, mc - hs_c
        ao, ah, al, ac = mo + hs_o, mh + hs_h, ml + hs_l, mc + hs_c
    if use_mid:
        bo = ao = mo
        bh = ah = mh
        bl = al = ml
        bc = ac = mc
    out = []
    ranges = []
    for k, (d, grp, starts_ok) in enumerate(sess):
        rng = float(mh[grp].max() - ml[grp].min())
        if k == 0:
            ranges.append(rng)
            continue
        prev_close = float(mc[sess[k - 1][1][-1]])
        if len(ranges) >= NA and starts_ok and len(grp) > 2 + delay:
            A = float(np.mean(ranges[-NA:]))
            G = float(mo[grp[0]]) - prev_close
            if A > 0 and abs(G) >= TH * A:
                e = grp[1 + delay]
                last = grp[-1]
                sg = 1.0 if G > 0 else -1.0
                dr = -sg if mode == "F" else sg
                if peek:
                    dr = 1.0 if mc[last] > mo[e] else -1.0
                entry = float(ao[e]) if dr > 0 else float(bo[e])
                if mode == "F":
                    stop, target = entry + sg * abs(G), prev_close
                    ok = (target - entry) * dr > 0
                else:
                    stop, target = prev_close, None
                    ok = (entry - stop) * dr > 0
                if peek:
                    stop, target, ok = entry - dr * abs(G), None, True
                if ok:
                    risk = abs(entry - stop)
                    px = None
                    for q in range(e, last + 1):
                        if dr > 0:
                            if bl[q] <= stop:
                                px = min(stop, float(bo[q]))
                                break
                            if target is not None and bh[q] >= target:
                                px = target
                                break
                        else:
                            if ah[q] >= stop:
                                px = max(stop, float(ao[q]))
                                break
                            if target is not None and al[q] <= target:
                                px = target
                                break
                    if px is None:
                        px = float(bc[last]) if dr > 0 else float(ac[last])
                    out.append({"date": d, "R": (px - entry) * dr / risk, "dir": int(dr), "spr": float(ao[e] - bo[e]) / risk})
        ranges.append(rng)
    return out


def stats(rows):
    if not rows:
        return 0.0, float("nan"), 0, float("nan")
    R = np.array([r["R"] for r in rows])
    m = float(R.mean())
    by = {}
    for r in rows:
        by.setdefault(r["date"], 0.0)
        by[r["date"]] += r["R"] - m
    se = float(np.sqrt(sum(v * v for v in by.values()))) / len(R)
    from scipy.stats import norm
    p = float(1 - norm.cdf(m / se)) if se > 0 else float("nan")
    return m, se, len(R), p


def win(rows, per):
    return [r for r in rows if per[0] <= r["date"] <= per[1]]


def mids(raw):
    return tuple((raw["bid_" + x] + raw["ask_" + x]) / 2 for x in "ohlc")


def rw_raw(raw, seed):
    """Driftless random-walk mid with the same per-bar volatility; real spreads kept."""
    rng = np.random.default_rng(seed)
    mc = (raw["bid_c"] + raw["ask_c"]) / 2
    lr = np.diff(np.log(mc))
    sig = float(np.std(lr[np.isfinite(lr)]))
    steps = rng.normal(-0.5 * sig * sig / 4, sig / 2, size=(len(mc), 4))
    path = np.log(mc[0]) + np.cumsum(steps.reshape(-1))
    path = np.exp(path).reshape(len(mc), 4)
    o = np.concatenate([[mc[0]], path[:-1, -1]])
    c = path[:, -1]
    h = np.maximum(path.max(axis=1), o)
    l_ = np.minimum(path.min(axis=1), o)
    new = {"t": raw["t"], "vol": raw.get("vol")}
    for x, arr in zip("ohlc", (o, h, l_, c)):
        hs = (raw["ask_" + x] - raw["bid_" + x]) / 2
        new["bid_" + x], new["ask_" + x] = arr - hs, arr + hs
    return new


def run_group(dirpath, gname, insts, mode, **kw):
    rows = []
    rwflag = kw.pop("_rw", False)
    for j, (name, (tz, o, c)) in enumerate(insts.items()):
        raw = load(dirpath, name)
        if rwflag:
            raw = rw_raw(raw, 1000 + j)
        s = sessions(raw, tz, o, c, gname == "US")
        kw2 = kw
        for r in sim(raw, mids(raw), s, mode, **kw2):
            r["inst"] = name
            rows.append(r)
    return rows


def weeks(rows):
    if not rows:
        return 1
    ds = sorted(r["date"] for r in rows)
    return max(1.0, (ds[-1] - ds[0]).days / 7)


def report(label, net, gross, stress, delayed):
    wk = weeks(net)
    print(f"\n=== {label}: {len(net)} trades, {len(net) / wk:.1f}/wk, mean spread/risk {np.mean([r['spr'] for r in net]):.3f}")
    for lab, per in (("disc", DISC), ("hold", HOLD), ("hold-h1", H1), ("hold-h2", H2), ("fresh", FRESH)):
        m, se, n, p = stats(win(net, per))
        g = stats(win(gross, per))[0]
        print(f"  {lab:8s} n={n:5d} net {m:+.3f} (se {se:.3f}, p {p:.4f}) gross {g:+.3f}")
    hm, hse, hn, hp = stats(win(net, HOLD))
    s20 = stats(win(stress, HOLD))[0]
    dl = stats(win(delayed, HOLD))[0]
    h1, h2, fr = stats(win(net, H1))[0], stats(win(net, H2))[0], stats(win(net, FRESH))[0]
    print(f"  holdout +20% spread {s20:+.3f} | delayed entry {dl:+.3f} | long {stats([r for r in win(net, HOLD) if r['dir'] > 0])[0]:+.3f} short {stats([r for r in win(net, HOLD) if r['dir'] < 0])[0]:+.3f}")
    for inst in sorted({r["inst"] for r in net}):
        print(f"    {inst:11s} net {stats([r for r in net if r['inst'] == inst])[0]:+.3f} gross {stats([r for r in gross if r['inst'] == inst])[0]:+.3f} hold-net {stats([r for r in win(net, HOLD) if r['inst'] == inst])[0]:+.3f}")
    yrs = sorted({r["date"].year for r in net})
    print("    by year net: " + " ".join(f"{y}:{stats([r for r in net if r['date'].year == y])[0]:+.2f}" for y in yrs))
    base = hn >= 300 and hm > 0 and h1 > 0 and h2 > 0 and fr > 0 and s20 > 0 and dl > 0 and len(net) / wk >= 5
    strict = base and hp < ALPHA
    v = "STRICT PASS" if strict else ("PRACTICE-TRIAL BAR MET" if base else "RULED OUT")
    print(f"  -> VERDICT: {v}")
    return v


def main(d):
    print("SELF-TESTS")
    for g, insts in GROUPS.items():
        for mode in "FG":
            rw = run_group(d, g, insts, mode, use_mid=True, _rw=True)
            m, se, n, _ = stats(rw)
            print(f"  random walk {g}-{mode}: gross {m:+.3f} (se {se:.3f}, n {n}) {'OK' if abs(m) < 3 * se else 'FAIL'}")
        pk = run_group(d, g, insts, "G", peek=True)
        print(f"  peeking rule {g}: net {stats(pk)[0]:+.3f} (must be strongly positive)")
    for g, insts in GROUPS.items():
        for mode, nm in (("F", "FADE"), ("G", "FOLLOW")):
            net = run_group(d, g, insts, mode)
            gross = run_group(d, g, insts, mode, use_mid=True)
            stress = run_group(d, g, insts, mode, cost_f=1.2)
            delayed = run_group(d, g, insts, mode, delay=1)
            report(f"{g}-{mode[0]} {nm}", net, gross, stress, delayed)


if __name__ == "__main__":
    main(sys.argv[1])
