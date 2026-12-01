"""
Shared execution rules for the research simulators (engine v2, 2026-11-29).

WHY THIS FILE EXISTS. An external audit (Forex_Backtesting_Audit.docx, 2026-11-29) listed execution inconsistencies between the ~12 near-identical copies of the two-phase
exit loop and the RSI simulators. I verified four of them in the code (same-candle breakeven check missing in some copies; stops booked at exactly -1R even through a gap;
the RSI exit filled at the close of the candle that produced the signal; verdict gates applied by the callers instead of one place). This module holds the corrected rules
in ONE place so every script uses the same ones.

LEGACY SWITCH. Set the environment variable ENGINE_LEGACY=1 to reproduce the OLD behaviour exactly (every earlier result in RESEARCH_INDEX.md was produced with it).
Set ENGINE_SAMECANDLE=opt to keep the new gap-aware stops but use the OPTIMISTIC same-candle order (after TP1 the entry-stop is not tested inside the TP1 candle), so a result can be
reported as a pair of bounds: pessimistic (default) and optimistic. OHLC bars cannot tell the true order inside one candle, so neither is 'the' answer.

THE RULES (default, v2):
  1. SAME-CANDLE ORDER (two-phase exits): when TP1 is reached in a candle whose range also touches the entry (the stop after TP1), the trade is closed at the entry (breakeven) in that
     candle: TP1 half credited, second half 0 R before the gap rule below. Applies to every copy.
  2. GAP-AWARE STOP FILLS: a stop (initial or moved to the entry) fills at the stop level or, if the candle OPENS beyond it, at that open. The R of the stopped part is
     (fill price - entry) * direction / risk, so a gap through a stop can lose more than -1 R, and a gap through the entry stop can lose a little instead of exactly 0.
  3. RSI EXIT AT THE NEXT EXECUTABLE QUOTE: an exit signalled by the close of bar m (RSI back through the exit line) is filled at the OPEN of bar m+1 (bid for longs, ask for shorts),
     not at the close of bar m; if bar m is the last bar of the data segment the close is used. The entry already used the next open.
  4. NULL MODEL (random walk): the log increments are corrected to a martingale for the PRICE (mean -0.5 sigma^2 per bar) and the open is included in the candle high / low.
"""
import math
import os

LEGACY = os.environ.get("ENGINE_LEGACY", "") == "1"
PESS_DEFAULT = (not LEGACY) and os.environ.get("ENGINE_SAMECANDLE", "pess") != "opt"


def same_candle_pess():
    """True: after TP1 the entry stop is tested inside the TP1 candle itself."""
    return PESS_DEFAULT


def stop_px(d, level, r, q):
    """Fill price of a stop at `level` that triggers in bar q (raw bid / ask arrays r): the level, or the bar's open if it gapped beyond the level."""
    if d == 1:
        return min(level, float(r["bid_o"][q]))
    return max(level, float(r["ask_o"][q]))


def stop_R(d, level, fill, risk, r, q):
    """R of a stopped (part of a) position. LEGACY: exactly -1 for the initial stop, 0 for the entry stop. v2: gap-aware."""
    if LEGACY:
        return 0.0 if abs(level - fill) < 1e-12 else -1.0
    return (stop_px(d, level, r, q) - fill) * d / risk


def rsi_exit_index_and_px(d, m, end, raw):
    """RSI-return exit signalled by the close of bar m. Returns (bar index at which the position is closed, price). LEGACY: the close of bar m."""
    if LEGACY or m + 1 > end:
        return m, (float(raw["bid_c"][m]) if d == 1 else float(raw["ask_c"][m]))
    return m + 1, (float(raw["bid_o"][m + 1]) if d == 1 else float(raw["ask_o"][m + 1]))


def null_log_mean(sig, K):
    """Mean of each of the K log sub-steps of a bar so that the PRICE (not its log) has no drift."""
    return 0.0 if LEGACY else -0.5 * sig * sig / K


def with_open_extrema(op, hi, lo):
    """Candle high / low must include the open. LEGACY: unchanged."""
    if LEGACY:
        return hi, lo
    import numpy as np
    return np.maximum(hi, op), np.minimum(lo, op)


BENCH_SEEDS = int(os.environ.get("ENGINE_BENCH_SEEDS", "20"))


def bench_seeds(base, n=None):
    """Seeds of the random-walk benchmark. LEGACY: the original 2-3 seeds. v2: the same first seeds extended to n (default ENGINE_BENCH_SEEDS = 20), because the standard error of a
    3-seed benchmark (about 0.04 R) was the largest single loss of power in the verdict pipeline (power_calibration_2026_11_29.py); 20 seeds bring it to about 0.015."""
    if LEGACY:
        return tuple(base)
    n = BENCH_SEEDS if n is None else n
    return tuple(base[0] + i for i in range(max(n, len(base))))


def ctl(label=""):
    return f"engine {'LEGACY' if LEGACY else 'v2'}; same-candle {'pessimistic' if PESS_DEFAULT else 'optimistic'}{(' ' + label) if label else ''}"
