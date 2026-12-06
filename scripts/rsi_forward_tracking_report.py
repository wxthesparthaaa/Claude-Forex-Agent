"""
On-demand report of the RSI forward-test tracking (user request 2026-12-06). READ-ONLY: reads the journal and both add-on logs from the state-sync branch with git; changes nothing.
Shows, for RSI Breakout and RSI Open separately: NAS100 vs SPX500 + US30 (closed trades, mean R, win rate, 95% lower bound) and gap-aligned vs not aligned (all instruments and NAS100 alone), each against the pre-registered
readings in src/rsi_forward_tracking.py.
Run: venv/Scripts/python.exe scripts/rsi_forward_tracking_report.py
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))

import rsi_forward_tracking as T  # noqa: E402

TAGS = {"RSI_BREAKOUT": ("RSI Breakout", "config/rsi_breakout_log.json"), "RSI_OPEN": ("RSI Open", "config/rsi_open_log.json")}


def state_file(path):
    subprocess.run(["git", "fetch", "origin", "state-sync"], cwd=ROOT, capture_output=True)
    return json.loads(subprocess.run(["git", "show", "origin/state-sync:" + path], cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8"))


def fm(s):
    return "no closed trades" if not s["n"] else f"n {s['n']:3d}, mean {s['mean_r']:+.2f} R, win {100 * s['wins'] / s['n']:.0f}%, total {s['total_r']:+.1f} R" + (f", 95% lower bound {s['lcb95']:+.2f}" if s["lcb95"] is not None else "")


def main():
    journal = state_file("config/trade_journal.json")
    for tag, (name, logpath) in TAGS.items():
        try:
            log = state_file(logpath)
        except Exception:
            log = []
        print(f"\n=== {name} ===")
        sp = T.instrument_split(journal, tag)
        print(f"  NAS100          : {fm(sp['NAS100'])}  -> {T.nas_verdict(sp['NAS100'])}")
        print(f"  SPX500 + US30   : {fm(sp['OTHERS'])}")
        for ins, s in sp.items():
            if ins not in ("NAS100", "OTHERS"):
                print(f"     {ins:11s}: {fm(s)}")
        for lab, only in (("all instruments", None), ("NAS100 only", T.NAS)):
            g = T.gap_split(journal, log, tag, only)
            print(f"  gap, {lab}: aligned {fm(g['aligned'])}")
            print(f"  {' ' * (len(lab) + 6)}against {fm(g['not_aligned'])}" + (f" | difference {g['difference']:+.2f} R, z {g['z']:+.2f}" if g["z"] is not None else "") +
                  f" | {'READY' if g['ready'] else 'too few to judge'}" + (" and SUPPORTS the filter" if g["supports_filter"] else ""))
        tagged = sum(1 for l in log if l.get("result") == "opened" and l.get("gap_aligned") is not None)
        print(f"  opened signals carrying a gap tag in the log: {tagged} of {sum(1 for l in log if l.get('result') == 'opened')}")


if __name__ == "__main__":
    main()
