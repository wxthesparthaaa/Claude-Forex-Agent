"""Central map of state files: repo-relative path -> local path. Both
dashboard_state.py already defaults their local paths
to this same STATE_DIR, so this only needs to declare which of those
files are worth persisting through GitHub.

Also the shared atomic-write / resilient-load helpers all three state
modules (trade_journal, dashboard_state) use -- factored
out here since it's already a common, dependency-free import for all
three, rather than duplicated three times."""
import json
import os
import tempfile
import threading

STATE_DIR = os.environ.get("STATE_DIR", os.path.join(os.path.dirname(__file__), "..", "config"))

# Serializes every read-modify-write of the state files AND the GitHub pull's
# overwrite of them (see dashboard_state.save_state / github_state_sync.pull_
# state_from_github). Re-entrant so a writer that already holds it (e.g. the
# scan digest) can call save_state.
STATE_LOCK = threading.RLock()

STATE_FILES = {
    "config/dashboard_state.json": os.path.join(STATE_DIR, "dashboard_state.json"),
    "config/trade_journal.json": os.path.join(STATE_DIR, "trade_journal.json"),
    "config/vwap_scalp_tie_log.json": os.path.join(STATE_DIR, "vwap_scalp_tie_log.json"),
    # Missing until 2026-10-02: every push of this log raised "not a known
    # state file" (caught, so only a warning), so it never reached state-sync
    # and was lost on every Render restart.
    "config/vwap_scalp_filter_reject_log.json": os.path.join(STATE_DIR, "vwap_scalp_filter_reject_log.json"),
    "config/crypto_flow_log.json": os.path.join(STATE_DIR, "crypto_flow_log.json"),
    "config/rsi_breakout_log.json": os.path.join(STATE_DIR, "rsi_breakout_log.json"),
    "config/rsi_open_log.json": os.path.join(STATE_DIR, "rsi_open_log.json"),
    "config/nas100_momentum_log.json": os.path.join(STATE_DIR, "nas100_momentum_log.json"),
    "config/usdjpy_breakout_log.json": os.path.join(STATE_DIR, "usdjpy_breakout_log.json"),
    "config/headline_archive.json": os.path.join(STATE_DIR, "headline_archive.json"),
}


def atomic_write_json(path: str, data, indent: int | None = 2) -> None:
    """Writes `data` as JSON to `path` without ever leaving a
    truncated/corrupt file behind if the process is killed mid-write.
    Render has genuinely killed this process mid-run before (a real,
    documented crash/restart-loop, not just idle sleep) -- a plain
    open(path, "w") + json.dump can leave a half-written file exactly
    in that window, and every subsequent load_*() call then fails until
    the next successful GitHub pull restores a good copy. Writes to a
    temp file in the SAME directory first, then os.replace()s it into
    place -- os.replace is atomic on both POSIX and Windows as long as
    source and destination are on the same filesystem, which same-
    directory guarantees.

    `indent` defaults to 2 (human-inspectable, matching every existing
    caller -- dashboard_state.json/trade_journal.json
    are all meant to be readable). Pass `indent=None` for compact output
    -- candle_history.py's cache files are 100+MB of nested candle data;
    pretty-printing that would meaningfully bloat both file size and
    write/read time for zero benefit, since nobody reads them by eye."""
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=indent)
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def atomic_write_text(path: str, text: str) -> None:
    """Same temp-file-then-os.replace guarantee as atomic_write_json, for
    already-serialized text (used when a pull writes GitHub's copy locally)."""
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def load_json_resilient(path: str, default):
    """Loads JSON from `path`; returns `default` if the file doesn't
    exist OR fails to parse. A corrupted/truncated file (e.g. left over
    from a mid-write kill before atomic_write_json existed, or any
    other on-disk corruption) degrades to "as if nothing was ever
    saved" instead of raising and breaking every caller -- the
    dashboard, both scan routes, the monitor, both nightly jobs -- until
    the next successful save or GitHub pull happens to restore a good
    copy."""
    if not os.path.exists(path):
        return default
    try:
        with open(path) as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        print(f"WARNING: {path} is corrupt or unreadable ({e}) -- treating as empty until the next "
              f"successful save or GitHub pull restores it", flush=True)
        return default
