"""
Global test-suite safety net: no test should be able to send a real
Telegram message, even if it forgets to mock send_message itself.

Real incident: a test in test_scheduled_jobs.py was missing that mock,
and every local `pytest tests/` run silently sent a genuine "Potential
trades tonight" message via whichever bot credentials the local
config/telegram_config.properties fallback happened to hold at the
time -- the actual cause of a full day of "phantom" duplicate-
notification reports that had nothing to do with the deployed app,
Render, or the scheduler at all.

Patches send_message at each module's own import site (not
telegram_notifier.send_message itself, which test_notifications.py
deliberately exercises for real -- with urllib.request.urlopen mocked
underneath instead -- to test its own behavior), so any other test that
reaches a Telegram-sending code path is protected automatically even
if that specific test forgets to mock it locally. Redundant with an
individual test's own @patch on the same target -- harmless, just an
extra layer.
"""
import os
import sys
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest


@pytest.fixture(autouse=True)
def _block_real_telegram_sends():
    # Real incident (2026-09-15): a module that imports send_message
    # (the since-removed live trial) wasn't on this list, so a local test
    # run sent a genuine Telegram message. Every module that imports
    # send_message must be patched here by default, so a test that
    # forgets its own local @patch can never send anything real. This
    # list must be kept in sync BY HAND with every
    # module that imports send_message (see this fixture's own module
    # docstring for why it patches by import site rather than the
    # shared source) -- add any new one here the moment it's created,
    # not after it's already sent something real.
    with patch("scheduled_jobs.send_message"), \
         patch("trade_execution.send_message"), \
         patch("trade_monitor.send_message"), \
         patch("dashboard_state.send_message"), \
         patch("vwap_scalp_addon.send_message"), \
         patch("crypto_flow_addon.send_message"), \
         patch("rsi_breakout_addon.send_message"), \
         patch("rsi_open_addon.send_message"), \
         patch("nas100_momentum_addon.send_message"), \
         patch("usdjpy_breakout_addon.send_message"):
        yield


@pytest.fixture(autouse=True)
def _block_real_github_pushes(monkeypatch):
    """Same class of incident as _block_real_telegram_sends above, for
    GitHub instead of Telegram: real incident (2026-09-11) -- this
    machine's shell environment has GITHUB_TOKEN/GITHUB_REPO set to a
    DIFFERENT project's repo (the sibling options-agent app), and
    github_state_sync.get_github_config() reads those raw env vars with
    no test-isolation awareness at all. trade_journal.save_journal (via
    push_journal_xlsx_to_github) isn't mocked by any individual test's
    own @patch the way send_message is -- so a plain local `pytest
    tests/` run was silently pushing fake seeded test data (trade IDs
    like "seed-1") straight into that OTHER project's real
    trade_journal.xlsx, dozens of times per run, discovered only
    because it also made the affected tests dramatically slower (real
    network round-trips instead of instant local test I/O).

    Fixed at the actual root -- the environment variables themselves --
    rather than patching every individual push function at every call
    site (state_paths.py, dashboard_state.py, trade_journal.py,
    github_state_sync.py all have one), since get_github_config()
    already treats missing credentials as a documented, safe no-op
    (returns None, every caller already degrades gracefully -- this is
    exactly the same "local dev without GITHUB_TOKEN" path every one of
    those modules' own docstrings already describes)."""
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_REPO", raising=False)
    monkeypatch.delenv("GITHUB_BRANCH", raising=False)


@pytest.fixture(autouse=True)
def _block_real_broker_credentials(monkeypatch):
    """app.py loads .env at import, so without this a test that reached an unpatched strategy check could talk to (and trade on) the real practice
    account. With no credentials OandaClient() raises; tests that need a client pass their own values or a fake."""
    monkeypatch.delenv("OANDA_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("OANDA_ACCOUNT_ID", raising=False)


@pytest.fixture(autouse=True)
def _reset_oanda_circuit_breaker():
    # Test isolation (2026-11-06): oanda_client keeps its circuit breaker in a
    # module-global. A test that simulates a genuine failure trips it for 20 s,
    # and any later test that reaches OandaClient._request inside that window
    # failed with "circuit breaker open until ..." (seen as 2 order-dependent
    # failures in tests/test_oanda_client.py). Start every test with it closed.
    import oanda_client
    oanda_client._circuit_open_until = None
    yield
    oanda_client._circuit_open_until = None
