"""
Read-only download of OANDA M5 bid / ask candles for 2006-01-01 .. 2015-12-31 (the decade before the 2016- research files), for the 2026-12-20 replication of the USD/JPY range breakouts on untouched data. Saved as <INSTRUMENT>_M5_2006_2015.npz. One npz (t, bid_ohlc, ask_ohlc, vol).
Also used 2026-12-10 for the major FX pairs: pass instruments after the out dir (default XAU_USD).
Run: venv/Scripts/python.exe scripts/research_xau_m5_fetch_2026_12_10.py <out dir> [INSTRUMENT ...]
"""
import os
import sys
import time
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from dotenv import load_dotenv  # noqa: E402

from oanda_client import OandaClient  # noqa: E402

KEYS = [f"{s}_{k}" for s in ("bid", "ask") for k in "ohlc"]


def fetch(instrument, out_dir):
    path = os.path.join(out_dir, f"{instrument}_M5_2006_2015.npz")
    if os.path.exists(path):
        return f"{instrument}: already saved, skipped"
    client = OandaClient()
    rows, start = {}, "2006-01-01T00:00:00Z"
    while True:
        for attempt in range(10):
            try:
                candles = client.get_candles(instrument, "M5", count=5000, from_time=start, price="BA")
                break
            except Exception as e:
                if attempt == 9:
                    return f"{instrument}: FAILED {type(e).__name__}: {e}"[:200]
                time.sleep(25)
        new = 0
        for c in candles:
            if not c.get("complete"):
                continue
            t = int(datetime.fromisoformat(c["time"][:19]).replace(tzinfo=timezone.utc).timestamp())
            if t not in rows:
                new += 1
                rows[t] = [float(c[s][k]) for s in ("bid", "ask") for k in "ohlc"] + [float(c.get("volume", 0))]
        if new == 0:
            break
        start = datetime.fromtimestamp(max(rows) + 300, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if max(rows) >= datetime(2016, 1, 1, tzinfo=timezone.utc).timestamp():
            break
    rows = {k: v for k, v in rows.items() if k < datetime(2016, 1, 1, tzinfo=timezone.utc).timestamp()}
    t = np.array(sorted(rows), dtype=np.int64)
    a = np.array([rows[x] for x in t.tolist()])
    np.savez_compressed(path, t=t, vol=a[:, 8], **{k: a[:, i] for i, k in enumerate(KEYS)})
    return f"{instrument}: {len(t)} bars from {datetime.fromtimestamp(int(t[0]), timezone.utc):%Y-%m-%d} to {datetime.fromtimestamp(int(t[-1]), timezone.utc):%Y-%m-%d}"


if __name__ == "__main__":
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
    os.makedirs(sys.argv[1], exist_ok=True)
    for inst in sys.argv[2:] or ["XAU_USD"]:
        print(fetch(inst, sys.argv[1]), flush=True)
