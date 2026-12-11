"""
Read-only download of OANDA H1 bid / ask candles from 2005 for the veteran-trader research of 2026-12-08. One npz per instrument (t, bid_ohlc, ask_ohlc, vol).
Run: venv/Scripts/python.exe scripts/research_h1_fetch_long_2026_12_08.py <out dir>
"""
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from dotenv import load_dotenv  # noqa: E402

from oanda_client import OandaClient  # noqa: E402

G10 = ["EUR_USD", "GBP_USD", "AUD_USD", "NZD_USD", "USD_CAD", "USD_CHF", "USD_JPY", "EUR_GBP", "EUR_AUD", "EUR_NZD", "EUR_CAD", "EUR_CHF", "EUR_JPY", "GBP_AUD",
       "GBP_NZD", "GBP_CAD", "GBP_CHF", "GBP_JPY", "AUD_NZD", "AUD_CAD", "AUD_CHF", "AUD_JPY", "NZD_CAD", "NZD_CHF", "NZD_JPY", "CAD_CHF", "CAD_JPY", "CHF_JPY"]
EM = ["USD_ZAR", "USD_MXN", "USD_SGD", "USD_NOK", "USD_SEK"]
CFD = ["XAU_USD", "XAG_USD", "XCU_USD", "WTICO_USD", "BCO_USD", "NATGAS_USD", "CORN_USD", "WHEAT_USD", "SOYBN_USD", "SUGAR_USD",
       "SPX500_USD", "NAS100_USD", "US30_USD", "DE30_EUR", "UK100_GBP", "JP225_USD", "USB10Y_USD"]
KEYS = [f"{s}_{k}" for s in ("bid", "ask") for k in "ohlc"]


def fetch(instrument, out_dir):
    path = os.path.join(out_dir, f"{instrument}_H1.npz")
    if os.path.exists(path):
        return f"{instrument}: already there"
    client = OandaClient()
    rows, start = {}, "2005-01-01T00:00:00Z"
    while True:
        for attempt in range(10):
            try:
                candles = client.get_candles(instrument, "H1", count=5000, from_time=start, price="BA")
                break
            except Exception as e:
                if attempt == 9:
                    return f"{instrument}: FAILED {type(e).__name__}: {e}"[:200]
                time.sleep(25)                                    # past the client's 20-second pause after a broker error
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
        start = datetime.fromtimestamp(max(rows) + 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if max(rows) > datetime.now(timezone.utc).timestamp() - 7200:
            break
    t = np.array(sorted(rows), dtype=np.int64)
    a = np.array([rows[x] for x in t.tolist()])
    np.savez_compressed(path, t=t, vol=a[:, 8], **{k: a[:, i] for i, k in enumerate(KEYS)})
    return f"{instrument}: {len(t)} bars from {datetime.fromtimestamp(int(t[0]), timezone.utc):%Y-%m-%d}"


if __name__ == "__main__":
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        for line in pool.map(lambda i: fetch(i, out), G10 + EM + CFD):
            print(line, flush=True)
