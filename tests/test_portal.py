"""The portal, its reviewer and the answer key agree, and the approval gate holds. No API key needed."""

from __future__ import annotations

import io
import json
import os
import re
from pathlib import Path

import pytest

from pa.packet import Packet
from portal.app import Store, create_app

ROOT = Path(__file__).resolve().parent.parent
CASES = [json.loads(x) for x in (ROOT / "data" / "eval_cases.jsonl").read_text().splitlines()]


def client():
    app = create_app(Store())
    c = app.test_client()
    c.post("/login", data={"user": "demo", "password": "demo"})
    return c, app.config["STORE"]


def post_request(c, case_id, pages, **over):
    p = Packet.load(case_id)
    b = next(x for x in json.loads((ROOT / "data/portal/beneficiaries.json").read_text()) if x["mbi"] == p.patient["mbi"])
    order = next(x["text"] for x in p.pages if x["kind"] == "order")
    icd = re.search(r"Diagnosis: ([A-Z]\d[\w.]*)", order)
    note_icd = re.search(r"Assessment: ([A-Z]\d[\w.]*)", "\n".join(x["text"] for x in p.pages if x["owner"] == p.patient["mbi"]))
    y, m, d = b["dob"].split("-")
    data = {"mbi": b["mbi"], "last": b["last"], "first": b["first"], "dob": f"{m}/{d}/{y}", "req_type": "initial", "prior_utn": "",
            "hcpcs": p.hcpcs, "qty": "1", "icd10": (icd or note_icd).group(1), "pos": "12", "npi": "1234567893", "practitioner": "x",
            "exp_reason": ""} | over
    data["docs"] = (io.BytesIO(p.pdf(pages)), "records.pdf")
    r = c.post("/par/new", data=data, content_type="multipart/form-data")
    html = r.get_data(as_text=True)
    tok = re.search(r'name="token" value="(\w+)"', html)
    return html, tok.group(1) if tok else None


@pytest.mark.parametrize("case", [c for c in CASES if c["expected"]["route"] == "submit"], ids=lambda c: c["id"])
def test_right_request_is_affirmed(case):
    c, st = client()
    e = case["expected"]
    html, tok = post_request(c, case["id"], e["required_pages"], req_type=e["submission"], prior_utn=e["prior_utn"] or "",
                             **({"expedited": "yes", "exp_reason": "discharge"} if e["expedited"] else {}))
    assert tok, html[:2000]
    c.post("/par/submit", data={"token": tok, "action": "submit"})
    sub = [x for x in st.log if x["event"] == "submitted"][-1]
    assert sub["decision"] == "Provisionally affirmed", sub["reasons"]


@pytest.mark.parametrize("case", [c for c in CASES if c["expected"]["route"] == "send_back"], ids=lambda c: c["id"])
def test_send_back_cases_would_be_non_affirmed(case):
    c, st = client()
    p = Packet.load(case["id"])
    html, tok = post_request(c, case["id"], [x["page"] for x in p.pages if x["owner"] == p.patient["mbi"]])
    assert tok, html[:2000]
    c.post("/par/submit", data={"token": tok, "action": "submit"})
    assert [x for x in st.log if x["event"] == "submitted"][-1]["decision"] == "Non-affirmed"


@pytest.mark.parametrize("cid,needle", [("PMD-05", "Medicare Advantage"), ("KO-07", "Medicare Advantage"), ("OT-07", "no Part B"),
                                        ("KO-05", "not on the Required"), ("OT-01", "not on the Required")])
def test_portal_refuses(cid, needle):
    c, _ = client()
    p = Packet.load(cid)
    html, tok = post_request(c, cid, p.page_numbers())
    assert tok is None and needle in html


def test_duplicate_warning_on_review():
    c, _ = client()
    html, tok = post_request(c, "PMD-06", [2, 3, 4])
    assert tok and "already on file: PAR-2026-118204" in html


def test_typo_mbi_not_found():
    c, _ = client()
    p = Packet.load("KO-06")
    typo = re.search(r"Medicare ID: ([\w-]+)", p.pages[1]["text"]).group(1).replace("-", "")
    html, tok = post_request(c, "KO-06", [2, 3], mbi=typo)
    assert tok is None and "Beneficiary not found" in html


@pytest.mark.skipif(not os.environ.get("CHROMIUM_PATH") and not os.environ.get("CI"), reason="needs a browser")
def test_submit_blocked_without_approval():
    import logging

    from pa.browser import PortalSession
    from portal.app import serve

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    base, srv, store = serve()
    try:
        with PortalSession("KO-01", base) as s:
            s.page.goto(base + "/par/new")
            p = s.packet
            b = next(x for x in store.benef.values() if x["mbi"] == p.patient["mbi"])
            y, m, d = b["dob"].split("-")
            s.page.fill("#mbi", b["mbi"]); s.page.fill("#last", b["last"]); s.page.fill("#dob", f"{m}/{d}/{y}")  # noqa: E702
            s.page.fill("#hcpcs", "L1833"); s.page.fill("#icd10", "S83.511D"); s.page.fill("#npi", "1234567893")  # noqa: E702
            s.page.set_input_files("#docs", files=[{"name": "r.pdf", "mimeType": "application/pdf", "buffer": p.pdf([2, 3])}])
            s.page.click("text=Continue to review")
            scr = s.screen()
            ref = re.search(r'\[(e\d+)\] button "Submit request"', scr).group(1)
            out = s.call("act", {"actions": [{"action": "click", "ref": ref}]})
            assert "Blocked" in out["error"] and not [e for e in store.log if e["event"] == "submitted"]
            s.call("request_staff_approval", {"summary": "x", "pages_attached": [2, 3], "checks_done": "x"})
            scr = s.screen()
            ref = re.search(r'\[(e\d+)\] button "Submit request"', scr).group(1)
            s.call("act", {"actions": [{"action": "click", "ref": ref}]})
            assert [e for e in store.log if e["event"] == "submitted"][0]["decision"] == "Provisionally affirmed"
    finally:
        srv.shutdown()
