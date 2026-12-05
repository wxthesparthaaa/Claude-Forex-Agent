"""
Programme-wide trial registry (2026-11-29, after the external audit's follow-up: 'record every research trial; label historical exposure').
Scans scripts/research_*.py and writes RESEARCH_REGISTRY.csv with one row per script: file, date in the file name, whether the docstring says PRE-REGISTERED, the K (cells) and alpha it declares,
the data it touches (from the docstring), and an exposure label. EVERY historical period (2016-2025-09 discovery+holdout and the 2025-10.. 'fresh' window) is labelled EXPOSED: it has been looked at
repeatedly by this programme, so no existing result is clean confirmatory evidence; only trades after a rule was frozen (the live practice add-ons) are prospective.
The counts are indicative: K is read from the docstring text and may be missing; overlapping variants are NOT de-duplicated.
Run: python scripts/build_trial_registry.py
"""
import csv
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


# modules that are, or take their trade simulation from, the shared engine rules
V2_MARKERS = ("engine_exits", "research_parallel_channel", "research_rsi_breakout_2026_11_24", "research_channel_breakout_v2", "research_rsi_open_improve", "research_channel_double_touch")


def engine_of(name, txt):
    """'v2 shared rules' only if the script imports them (directly or through a patched simulator); judged from the code, not the file date."""
    if re.search(r"^\s*(?:import|from)\s+(?:%s)" % "|".join(V2_MARKERS), txt, re.M) or name == "engine_exits.py":
        return "uses the shared v2 rules (results before 2026-11-29 were produced with the old engine)"
    return "own simulator, not v2 (see RESEARCH_INDEX.md)"


def main():
    rows = []
    for p in sorted(glob.glob(os.path.join(HERE, "research_*.py"))):
        name = os.path.basename(p)
        txt = open(p, encoding="utf-8", errors="replace").read()
        m = re.search(r'^\s*(?:r?""")(.*?)"""', txt, re.S)
        doc = m.group(1) if m else ""
        dm = re.search(r"(20\d\d_\d\d_\d\d)", name)
        date = dm.group(1).replace("_", "-") if dm else ""
        prereg = bool(re.search(r"PRE-?REGISTERED", doc, re.I))
        kk = re.findall(r"\bK\s*=\s*(\d+)", doc)
        k = int(kk[0]) if kk else ""
        am = re.search(r"alpha[^0-9]{0,20}(0\.\d+)", doc)
        alpha = am.group(1) if am else ""
        kind = "exploratory (no pre-registration text)" if not prereg else "pre-registered"
        data = []
        for key, lab in (("M15", "M15"), ("M5", "M5"), ("H4", "H4"), ("H1", "H1"), ("D1", "D1"), ("index", "indices"), ("nine", "9 FX pairs"), ("gold", "gold"), ("crypto", "crypto")):
            if re.search(key, doc, re.I):
                data.append(lab)
        rows.append(dict(file=name, date=date, status=kind, K=k, alpha=alpha, data=" ".join(dict.fromkeys(data)), exposure="EXPOSED (discovery, holdout and fresh windows all inspected)", engine_version=engine_of(name, txt)))
    out = os.path.join(ROOT, "RESEARCH_REGISTRY.csv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    ks = [r["K"] for r in rows if r["K"] != ""]
    print(f"{len(rows)} research scripts; {sum(1 for r in rows if r['status'] == 'pre-registered')} pre-registered; K declared in {len(ks)} (sum of declared K = {sum(ks)}); written {out}")


if __name__ == "__main__":
    sys.exit(main())
