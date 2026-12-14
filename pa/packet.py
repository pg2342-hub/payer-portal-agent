"""One faxed referral packet: the pages as text (what the agent reads), and PDFs of chosen pages."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Packet:
    id: str
    pages: list[dict]
    hcpcs: str
    patient: dict
    facts: dict

    @classmethod
    def load(cls, case_id: str) -> "Packet":
        d = json.loads((ROOT / "data" / "cases" / f"{case_id}.json").read_text(encoding="utf-8"))
        return cls(d["id"], d["pages"], d["hcpcs"], d["patient"], d["facts"])

    def page_numbers(self) -> list[int]:
        return [p["page"] for p in self.pages]

    def as_text(self) -> str:
        return "\n\n".join(f"=== Fax page {p['page']} of {len(self.pages)} ===\n{p['text']}" for p in self.pages)

    def pdf(self, numbers: list[int]) -> bytes:
        from pa.browser import pdf_bytes

        return pdf_bytes(self.id, [p for p in self.pages if p["page"] in numbers])
