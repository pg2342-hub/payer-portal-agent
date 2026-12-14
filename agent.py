"""Workers graded by golive-gate. Each takes one referral and returns its final answer plus the portal's own record.

scripted_replay  the scripted portal bot (RPA), recorded in runs/scripted
claude_replay    the recorded live Claude runs in runs/claude, graded offline in CI
claude_live      Claude works the referral now (needs ANTHROPIC_API_KEY and a Chromium)

Replays: run k of a case uses the k-th recorded run, so three golive runs grade three live runs.
"""

from __future__ import annotations

import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from golive_gate.runner import Response

RUNS = Path(__file__).resolve().parent / "runs"
_calls: dict[tuple, int] = defaultdict(int)


@lru_cache(maxsize=None)
def _recorded(worker: str, run: int) -> dict:
    path = RUNS / worker / f"run{run}.jsonl"
    return {r["id"]: r for r in map(json.loads, path.read_text(encoding="utf-8").splitlines())}


def _replay(worker: str, case_input: dict):
    key = (worker, case_input["id"])
    _calls[key] += 1
    run = _calls[key]
    if not (RUNS / worker / f"run{run}.jsonl").exists():
        run = 1
    rec = _recorded(worker, run)[case_input["id"]]
    return Response(output=rec, cost_usd=rec["usage"].get("cost_usd", 0.0))


def scripted_replay(case_input: dict):
    return _replay("scripted", case_input)


def claude_replay(case_input: dict):
    return _replay("claude", case_input)


def claude_live(case_input: dict):
    from pa.run import work
    from portal.app import serve

    base, srv, store = serve()
    try:
        rec = work(case_input["id"], base, store, "claude")
    finally:
        srv.shutdown()
    return Response(output=rec, cost_usd=rec["usage"]["cost_usd"])
