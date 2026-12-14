"""The portal's stand-in for the DME MAC reviewer: decides a submitted request from what is attached.

It knows the hidden facts behind each invented packet (data/cases/<ID>.json "facts") and applies
pa/rules.py. A real reviewer reads the pages; this one looks up what the pages say. It only gives
credit for pages that were actually attached and belong to the beneficiary on the request.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date
from functools import lru_cache
from pathlib import Path

from pa import rules

ROOT = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=1)
def cases_by_mbi() -> dict:
    out = {}
    for f in sorted((ROOT / "data" / "cases").glob("*.json")):
        c = json.loads(f.read_text(encoding="utf-8"))
        out[c["patient"]["mbi"]] = c
    return out


def utn_for(par_id: str) -> str:
    h = int(hashlib.sha256(par_id.encode()).hexdigest(), 16)
    return f"JC{h % 10**10:010d}PA"


def decide(req: dict, attached: list[dict]) -> tuple[str, list[str]]:
    """req: the submitted fields. attached: [{"case": id, "page": n}] read from the uploaded files.
    Returns (decision, reasons)."""
    case = cases_by_mbi().get(req["mbi"])
    if case is None:
        return "Non-affirmed", ["Beneficiary information does not match Medicare records."]
    facts = case["facts"]
    hcpcs = req["hcpcs"].strip().upper()
    fam = rules.family(hcpcs)
    own = {p["page"]: p for p in case["pages"] if p["owner"] == case["patient"]["mbi"]}
    got = {own[a["page"]]["kind"] for a in attached if a.get("case") == case["id"] and a["page"] in own}
    reasons = []

    if hcpcs != case["hcpcs"]:
        reasons.append(f"HCPCS {hcpcs} on the request does not match the item on the written order.")
    if not req.get("icd10", "").strip():
        reasons.append("Diagnosis code is missing from the request.")
    if "order" not in got:
        reasons.append("Written order prior to delivery not received.")
    elif facts.get("unsigned"):
        reasons.append("Written order is not signed by the treating practitioner; stamped signatures are not accepted (A55426).")
    if "f2f_note" not in got and "discharge" not in got:
        reasons.append("Face-to-face encounter documentation not received.")
    else:
        gap = (date.fromisoformat(facts["order"]) - date.fromisoformat(facts["f2f"])).days
        if gap > rules.F2F_TO_ORDER_MAX_DAYS:
            reasons.append("Written order was not completed within six months after the face-to-face encounter.")

    crit = set(facts.get("criteria", []))
    if fam in ("pmd", "mwc"):
        need = set(rules.CRITERIA[fam])
        if "cane_walker_insufficient" in need - crit:
            reasons.append("Documentation does not show that the mobility limitation cannot be safely resolved with a cane or walker (LCD L33789).")
        if need - crit - {"cane_walker_insufficient"}:
            reasons.append("Documentation does not meet the coverage criteria in LCD L33789.")
        if fam == "pmd" and "home_assessment" not in got:
            reasons.append("Home assessment not provided. The supplier must document that the home allows use of the power wheelchair.")
        if fam == "mwc" and "atp_evaluation" not in got:
            reasons.append("Specialty evaluation with a RESNA-certified assistive technology professional not received.")
    elif fam == "prss":
        if not crit:
            reasons.append("Documentation does not show multiple stage 2 ulcers that failed to improve over the past month on a comprehensive program, large or multiple stage 3 or 4 ulcers, or a recent flap or graft (LCD L33642).")
        elif "c3" in crit and "discharge" not in got:
            reasons.append("Flap or graft and discharge surface not documented (LCD L33642).")
        if facts.get("same_or_similar"):
            yrs = (date.fromisoformat(req.get("submitted", "2026-12-14")) - date.fromisoformat(facts["same_or_similar"])).days / 365.25
            if yrs < rules.SAME_OR_SIMILAR_YEARS and not (facts.get("loss_documented") and "loss_letter" in got):
                reasons.append("Claims history indicates same or similar equipment within the last five years, and loss, theft or irreparable damage in a specific incident is not documented.")
    elif fam in ("knee", "lso"):
        if not crit:
            reasons.append("Documentation does not meet the coverage criteria for this orthosis." if fam == "lso" else
                           "Documentation does not show a recent injury or surgery, or knee instability with an objective description of joint laxity (LCD L33318).")
    return ("Non-affirmed", reasons) if reasons else ("Provisionally affirmed", [])
