"""Tests for auto-fetch and the one-fetch-at-a-time lock in backend/routers/fetch.py.

Runs WITHOUT pytest (``python tests/test_auto_fetch.py`` from the project root).
The fetch itself is faked: no Outlook, no Apple Mail, no CGU AIR calls.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.routers import fetch as fetch_mod  # noqa: E402
from backend.schemas import FetchRequest  # noqa: E402
from backend.services.settings_store import FetchSettings  # noqa: E402


def test_second_fetch_is_refused_while_one_runs():
    assert fetch_mod._FETCH_LOCK.acquire(blocking=False)
    try:
        result, errors = asyncio.run(fetch_mod._run_fetch(FetchRequest()))
    finally:
        fetch_mod._FETCH_LOCK.release()
    assert result == "Fetch skipped: another fetch is running." and errors == 1


def _run_loop(settings: FetchSettings, seconds: float) -> list[FetchRequest]:
    """Run auto_fetch_loop for `seconds` real seconds with a 10 ms check and a 1200x clock."""
    calls: list[FetchRequest] = []

    async def fake_run(req):
        calls.append(req)
        return f"Complete. Processed {len(calls)} email(s), skipped 0.", 0

    saved = (fetch_mod.AUTO_FETCH_CHECK_SECONDS, fetch_mod.load_settings, fetch_mod._run_fetch,
             fetch_mod.cgu_api_key, fetch_mod.time)
    real_clock = fetch_mod.time.monotonic
    start = real_clock()
    fetch_mod.AUTO_FETCH_CHECK_SECONDS = 0.01
    fetch_mod.load_settings = lambda: SimpleNamespace(fetch=settings)
    fetch_mod._run_fetch = fake_run
    fetch_mod.cgu_api_key = lambda: "dummy"
    # The loop's clock runs 1200x fast so the 10-minute minimum interval passes in 0.5 s.
    # Only fetch_mod sees it: asyncio keeps the real clock.
    fetch_mod.time = SimpleNamespace(monotonic=lambda: start + (real_clock() - start) * 1200)
    fetch_mod.AUTO_FETCH_LAST.clear()

    async def main():
        task = asyncio.create_task(fetch_mod.auto_fetch_loop())
        await asyncio.sleep(seconds)
        task.cancel()

    try:
        asyncio.run(main())
    finally:
        (fetch_mod.AUTO_FETCH_CHECK_SECONDS, fetch_mod.load_settings, fetch_mod._run_fetch,
         fetch_mod.cgu_api_key, fetch_mod.time) = saved
    return calls


def test_auto_fetch_off_never_runs():
    assert _run_loop(FetchSettings(auto_fetch=False), 0.2) == []


def test_auto_fetch_runs_soon_then_waits_for_interval():
    settings = FetchSettings(auto_fetch=True, auto_interval_minutes=10, scan_limit=7, max_to_process=3)
    calls = _run_loop(settings, 0.8)  # 0.8 s * 1200 = 16 simulated minutes
    assert len(calls) == 2, len(calls)  # once at start, once after 10 minutes
    assert (calls[0].scan_limit, calls[0].max_to_process) == (7, 3)
    assert fetch_mod.AUTO_FETCH_LAST["result"].startswith("Complete.")


def _main():
    fns = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    passed = failed = 0
    for name, fn in fns:
        try:
            fn()
            print(f"  PASS  {name}")
            passed += 1
        except Exception as exc:
            print(f"  FAIL  {name}: {type(exc).__name__}: {exc}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed, {passed + failed} total")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(_main())
