"""
Read-only download of OANDA M1 bid / ask candles from 2019-01 for the 2026-12-10 'first candle rule' test (09:30 New York 5-minute candle + 1-minute fair value gap).
Only bars from 09:00 to 16:00 New York time are kept (the test uses nothing else), stored as numpy chunks to keep memory low. One npz per instrument (t, bid_ohlc, ask_ohlc, vol).
Run: venv/Scripts/python.exe scripts/research_m1_fetch_2026_12_10.py <out dir> INSTRUMENT [INSTRUMENT ...]
"""
import os
import sys
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from dotenv import load_dotenv  # noqa: E402

from oanda_client import OandaClient  # noqa: E402

KEYS = [f"{s}_{k}" for s in ("bid", "ask") for k in "ohlc"]
NY = ZoneInfo("America/New_York")
START = "2019-01-01T00:00:00Z"


def keep_mask(t):
    out = np.zeros(len(t), bool)
    for i, x in enumerate(t.tolist()):
        d = datetime.fromtimestamp(x, NY)
        out[i] = 540 <= d.hour * 60 + d.minute < 960
    return out


def fetch(instrument, out_dir):
    path = os.path.join(out_dir, f"{instrument}_M1.npz")
    if os.path.exists(path):
        return f"{instrument}: already saved, skipped"
    client = OandaClient()
    chunks, start, last_t = [], START, -1
    now = datetime.now(timezone.utc).timestamp()
    while True:
        for attempt in range(10):
            try:
                candles = client.get_candles(instrument, "M1", count=5000, from_time=start, price="BA")
                break
            except Exception as e:
                if attempt == 9:
                    return f"{instrument}: FAILED {type(e).__name__}: {e}"[:200]
                time.sleep(25)
        rows = []
        for c in candles:
            if not c.get("complete"):
                continue
            t = int(datetime.fromisoformat(c["time"][:19]).replace(tzinfo=timezone.utc).timestamp())
            if t > last_t:
                rows.append([t] + [float(c[s][k]) for s in ("bid", "ask") for k in "ohlc"] + [float(c.get("volume", 0))])
        if not rows:
            break
        a = np.array(rows)
        last_t = int(a[-1, 0])
        chunks.append(a[keep_mask(a[:, 0].astype(np.int64))])
        start = datetime.fromtimestamp(last_t + 60, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if last_t > now - 900:
            break
    a = np.concatenate(chunks)
    t = a[:, 0].astype(np.int64)
    np.savez_compressed(path, t=t, vol=a[:, 9], **{k: a[:, i + 1] for i, k in enumerate(KEYS)})
    return f"{instrument}: {len(t)} M1 bars (09:00-16:00 NY) from {datetime.fromtimestamp(int(t[0]), timezone.utc):%Y-%m-%d} to {datetime.fromtimestamp(int(t[-1]), timezone.utc):%Y-%m-%d}"


if __name__ == "__main__":
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
    os.makedirs(sys.argv[1], exist_ok=True)
    for inst in sys.argv[2:]:
        print(fetch(inst, sys.argv[1]), flush=True)
