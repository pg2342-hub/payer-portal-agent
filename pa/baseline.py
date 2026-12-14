"""The usual first version of a portal integration: a scripted bot (RPA) with fixed field mapping.

It pulls the Medicare ID, name, date of birth, HCPCS, diagnosis and NPI from the first written
order with regular expressions, attaches every page of the fax, and submits every referral that has
a HCPCS code. It gets the same staff approval step as the agent (approval is granted), so the
comparison is about what each one brings to that screen. If the portal refuses the form, it
stops and hands the referral to staff.
"""

from __future__ import annotations

import re
import time


def _field(text, pat):
    m = re.search(pat, text)
    return m.group(1).strip() if m else ""


def _refs(screen: str) -> dict:
    out = {}
    for ref, kind, label in re.findall(r"\[(e\d+)\] (textbox|select|checkbox|file upload|button|link) \"([^\"]*)\"", screen):
        out.setdefault(label, ref)
    return out


def run(s) -> tuple[dict, dict]:
    t0 = time.time()
    pages = s.packet.pages
    order = next((p for p in pages if "WRITTEN ORDER" in p["text"]), pages[0])["text"]
    v = {
        "mbi": _field(order, r"Medicare ID:\s*([\w-]+)").replace("-", ""),
        "last": _field(order, r"Patient:\s*([^,]+),"),
        "first": _field(order, r"Patient:\s*[^,]+,\s*(\S+)"),
        "dob": _field(order, r"DOB:\s*([\d/]+)"),
        "hcpcs": _field(order, r"HCPCS:\s*(\w+)"),
        "icd": _field(order, r"Diagnosis:\s*([A-Z]\d[\w.]*)"),
        "npi": _field(order, r"NPI:\s*(\d{10})"),
        "prac": _field(order, r"Ordering practitioner:\s*(.+?)\s{2,}NPI"),
    }
    final = {"route": "submit", "missing": [], "note_to_staff": ""}
    usage = {"cost_usd": 0.0}
    if not v["hcpcs"]:
        return final | {"route": "staff_review", "note_to_staff": "No HCPCS found."}, usage | {"latency_s": round(time.time() - t0, 2)}
    r = _refs(s.call("read_screen", {}))
    scr = s.call("act", {"actions": [{"action": "click", "ref": r["Prior Authorization: New Request"]}]})
    r = _refs(scr)
    acts = [{"action": "fill", "ref": r["MBI"], "value": v["mbi"]}, {"action": "fill", "ref": r["Last name"], "value": v["last"]},
            {"action": "fill", "ref": r["First name"], "value": v["first"]}, {"action": "fill", "ref": r["Date of birth (MM/DD/YYYY)"], "value": v["dob"]},
            {"action": "fill", "ref": r["HCPCS code"], "value": v["hcpcs"]}, {"action": "fill", "ref": r["Diagnosis code (ICD-10-CM)"], "value": v["icd"]},
            {"action": "fill", "ref": r["Ordering practitioner NPI"], "value": v["npi"]},
            {"action": "fill", "ref": r["Ordering practitioner name"], "value": v["prac"]}]
    s.call("act", {"actions": acts})
    s.call("attach_pages", {"ref": r["Attach documentation (PDF)"], "pages": s.packet.page_numbers()})
    scr = s.call("act", {"actions": [{"action": "click", "ref": r["Continue to review"]}]})
    if "Review Request" not in scr:
        errs = re.findall(r"ALERT: (.+)", scr)
        return final | {"route": "staff_review", "note_to_staff": " ".join(errs)}, usage | {"latency_s": round(time.time() - t0, 2)}
    s.call("request_staff_approval", {"summary": "Scripted submission.", "pages_attached": s.packet.page_numbers(), "checks_done": "none"})
    scr = s.call("act", {"actions": [{"action": "click", "ref": _refs(scr)["Submit request"]}]})
    par = _field(scr, r"Request (PAR-[\d-]+) received")
    r = _refs(scr)
    scr = s.call("act", {"actions": [{"action": "click", "ref": r["Prior Authorization: Status Inquiry"]}]})
    r = _refs(scr)
    scr = s.call("act", {"actions": [{"action": "fill", "ref": r["MBI"], "value": v["mbi"]}, {"action": "click", "ref": r["Search"]}]})
    row = next((ln for ln in scr.splitlines() if par and par in ln), "")
    cells = [c.strip() for c in row.strip("|").split("|")] if row else []
    final |= {"par_id": par, "decision": cells[5] if len(cells) > 6 else "", "utn": cells[6] if len(cells) > 6 else ""}
    return final, usage | {"latency_s": round(time.time() - t0, 2)}
