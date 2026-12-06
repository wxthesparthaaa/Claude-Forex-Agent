"""
Daily research 2026-12-07 (Singapore date; scheduled routine), second idea: FADE THE MOVE INTO THE COMEX GOLD / SILVER DAILY SETTLEMENT.

PRE-REGISTERED (written and committed before this rule was run on any data). K = 1, alpha = 0.05 (one-sided). Separate family from the LBMA auctions
(research_metal_fix_2026_12_07.py, same day, RULED OUT; its result WAS seen before this was written, so this is a follow-up, disclosed) and from the
energy settlement window (2026-11-26, ruled out; same design, different market).
MECHANISM (one sentence): COMEX gold (13:29-13:30 New York) and silver (13:24-13:25) settle on a volume-weighted window that trade-at-settlement,
ETF and fund benchmark orders are executed into, and that uninformed push should partly reverse once the window has passed.
RULE: exactly research_metal_fix_2026_12_07 with the auction clock replaced by New York time and one 'fix' per instrument at 13:30 New York
(XAU_USD and XAG_USD only; platinum / palladium settlement times not verified, so excluded before the run): pre-window = the four M15 bars
12:30-13:29 NY, z vs the previous 60 days, |z| >= 0.5 -> FADE, enter at the 13:30 bar open, exit at the 14:30 bar open, 1.5 ATR14 stop, engine v2,
same MODES, report() gates, 20-seed random-walk benchmark and self-tests (variant V1 of that script only).
EXPECTED TRADES PER WEEK: 2 instruments x 5 days x ~0.55 -> about 5.5 a week.
Usage: python3 scripts/research_comex_settle_2026_12_07.py /tmp/research/m15
"""
import sys
import os
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(__file__))
import research_metal_fix_2026_12_07 as MF  # noqa: E402

MF.LON = ZoneInfo("America/New_York")      # schedule() reads the clock from this name
MF.FIXES = {"XAU_USD": [(13, 30)], "XAG_USD": [(13, 30)]}
MF.VARIANTS = MF.VARIANTS[:1]
MF.K, MF.ALPHA = 1, 0.05

if __name__ == "__main__":
    MF.main(sys.argv[1])
