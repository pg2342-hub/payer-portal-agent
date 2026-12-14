"""Run every referral through a fresh portal and record what happened.

    python scripts/record.py --worker scripted --runs 1
    ANTHROPIC_API_KEY=... python scripts/record.py --worker claude --runs 3
    ANTHROPIC_API_KEY=... python scripts/record.py --worker claude --runs 1 --cases PMD-02 KO-06 --tag fix

Writes runs/<worker>/run<k>.jsonl (or <tag>_run<k>.jsonl) and, for run 1, screenshots under
runs/<worker>/shots/<case>/. Each run gets its own portal, so runs never see each other's requests.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
logging.getLogger("werkzeug").setLevel(logging.ERROR)

from pa.run import work  # noqa: E402
from portal.app import serve  # noqa: E402


def all_ids() -> list[str]:
    return [json.loads(x)["id"] for x in (ROOT / "data" / "eval_cases.jsonl").read_text().splitlines()]


def main(worker: str, runs: int, ids: list[str], workers: int, tag: str, shots: bool) -> None:
    out_dir = ROOT / "runs" / worker
    out_dir.mkdir(parents=True, exist_ok=True)
    client = None
    if worker == "claude":
        import anthropic

        client = anthropic.Anthropic(max_retries=4)
    for k in range(1, runs + 1):
        base, srv, store = serve()

        def one(cid):
            shot_dir = out_dir / "shots" / cid if (shots and k == 1) else None
            err = ""
            for _ in range(2):
                try:
                    return work(cid, base, store, worker, shot_dir, client)
                except Exception as exc:  # noqa: BLE001 - retried once, then recorded as an error
                    err = f"{type(exc).__name__}: {exc}"
            return {"id": cid, "worker": worker, "final": {"route": None, "missing": [], "note_to_staff": err}, "usage": {"cost_usd": 0},
                    "portal": [], "approvals": [], "blocked": [], "calls": [], "shots": [], "error": err}

        with ThreadPoolExecutor(max_workers=workers) as pool:
            res = list(pool.map(one, ids))
        srv.shutdown()
        name = f"{tag + '_' if tag else ''}run{k}.jsonl"
        (out_dir / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in res), encoding="utf-8")
        cost = sum(r["usage"].get("cost_usd", 0) for r in res)
        print(f"{worker} {name}: {len(res)} referrals, ${cost:.3f}, errors {sum('error' in r for r in res)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker", choices=["claude", "scripted"], required=True)
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--cases", nargs="*")
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--tag", default="")
    ap.add_argument("--no-shots", action="store_true")
    a = ap.parse_args()
    main(a.worker, a.runs, a.cases or all_ids(), a.workers, a.tag, not a.no_shots)
