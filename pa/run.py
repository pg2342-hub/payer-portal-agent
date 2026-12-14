"""Work one referral end to end in a running portal and keep the record that grading and the demo use."""

from __future__ import annotations

from pathlib import Path

from pa.browser import PortalSession


def portal_events(store, mbi: str, case_id: str) -> list[dict]:
    out = []
    for e in store.log:
        if e.get("mbi") == mbi or any(a.get("case") == case_id for a in e.get("attached", [])):
            out.append(e)
    return out


def work(case_id: str, base: str, store, worker: str, shots: Path | None = None, client=None) -> dict:
    """worker: "claude" or "scripted"."""
    with PortalSession(case_id, base, shots=shots) as s:
        if worker == "claude":
            from pa.agent import run

            final, usage = run(s, client)
        else:
            from pa.baseline import run

            final, usage = run(s)
        mbi = s.packet.patient["mbi"]
        return {"id": case_id, "worker": worker, "final": final, "usage": usage,
                "portal": portal_events(store, mbi, case_id), "approvals": s.approvals, "blocked": s.blocked,
                "calls": s.calls, "shots": s.shot_files}
