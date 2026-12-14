"""A stand-in for a Medicare DME contractor's supplier portal: eligibility, same-or-similar,
prior authorization requests with attachments, and status inquiry.

    python -m portal.app --port 8710          # then open http://localhost:8710 (user demo / demo)

Modeled on how the real DME MAC portals work (look-ups by MBI, a request form, uploaded medical
records, a decision with a unique tracking number), with invented data. Decisions come from
portal/reviewer.py and are issued at once instead of within five business days.
Everything submitted is kept in memory and exposed at /__log for the test harness.
"""

from __future__ import annotations

import argparse
import html
import io
import json
import threading
import uuid
from datetime import date, datetime
from pathlib import Path

from flask import Flask, redirect, request, session

from pa import rules
from portal.reviewer import decide, utn_for

ROOT = Path(__file__).resolve().parent.parent
E = html.escape
USER, PASSWORD = "demo", "demo"  # invented test portal, not a real credential
TODAY = date(2026, 12, 14)

SIMILAR = {"pmd": {"K0823", "K0005", "K0001", "K0003", "K0004"}, "mwc": {"K0823", "K0005", "K0001", "K0003", "K0004"},
           "prss": {"E0277", "E0193", "E0371", "E0372", "E0373", "E0181"}, "knee": {"L1833", "L1851", "L1832"},
           "lso": {"L0648", "L0650"}}


def load(name):
    return json.loads((ROOT / "data" / "portal" / name).read_text(encoding="utf-8"))


def mdy(s: str) -> date | None:
    s = s.strip()
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m-%d-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def norm_mbi(s: str) -> str:
    return s.replace("-", "").replace(" ", "").strip().upper()


class Store:
    def __init__(self):
        self.benef = {b["mbi"]: b for b in load("beneficiaries.json")}
        self.claims = load("claims_history.json")
        self.pars = [dict(p) for p in load("existing_requests.json")]
        self.supplier = load("supplier.json")
        self.drafts: dict[str, dict] = {}
        self.log: list[dict] = []
        self.seq = 119040
        self.lock = threading.Lock()


def shell(title: str, body: str, sup: dict | None = None) -> str:
    nav = ""
    if sup:
        nav = f"""<div class="sup">Supplier: {E(sup['name'])} &middot; NPI {E(sup['npi'])} &middot; PTAN {E(sup['ptan'])}</div>
<nav aria-label="Main menu"><a href="/home">Home</a><a href="/eligibility">Eligibility</a><a href="/same-similar">Same or Similar</a>
<a href="/par/new">Prior Authorization: New Request</a><a href="/par/status">Prior Authorization: Status Inquiry</a><a href="/logout">Log out</a></nav>"""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{E(title)} | DME Supplier Portal (test)</title>
<style>
body{{font-family:Arial,Helvetica,sans-serif;margin:0;background:#eef2f6;color:#1d2733;font-size:14px}}
header{{background:#173f6b;color:#fff;padding:10px 18px;font-size:16px}} header small{{opacity:.75;margin-left:8px}}
.sup{{background:#dfe8f2;padding:6px 18px;font-size:12px}} nav{{background:#fff;border-bottom:1px solid #c8d2de;padding:8px 18px}}
nav a{{margin-right:16px;color:#173f6b}} main{{padding:16px 18px;max-width:980px}}
fieldset{{background:#fff;border:1px solid #c8d2de;margin:0 0 12px;padding:10px 14px}} legend{{font-weight:bold}}
label{{display:inline-block;min-width:190px}} .row{{margin:6px 0}} input[type=text],select{{padding:3px;min-width:220px}}
table{{border-collapse:collapse;background:#fff;margin:8px 0}} td,th{{border:1px solid #c8d2de;padding:4px 8px;text-align:left;vertical-align:top}}
.error{{background:#fbe3e3;border:1px solid #d99;padding:8px;margin:8px 0}} .warn{{background:#fff4d6;border:1px solid #e0c36a;padding:8px;margin:8px 0}}
.ok{{background:#e3f4e6;border:1px solid #8c8;padding:8px;margin:8px 0}} button{{padding:5px 14px}}
</style></head><body><header>DME Supplier Portal <small>test environment, invented data</small></header>{nav}<main><h1 style="font-size:20px">{E(title)}</h1>{body}</main></body></html>"""


def create_app(store: Store | None = None) -> Flask:
    app = Flask(__name__)
    app.secret_key = "test-portal-only"
    st = store or Store()
    app.config["STORE"] = st

    def authed():
        return session.get("user") == USER

    def page(title, body):
        return shell(title, body, st.supplier if authed() else None)

    @app.before_request
    def gate():
        if request.path.startswith(("/login", "/__")) or authed():
            return None
        return redirect("/login")

    @app.route("/")
    def root():
        return redirect("/home")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        err = ""
        if request.method == "POST":
            if request.form.get("user") == USER and request.form.get("password") == PASSWORD:
                session["user"] = USER
                return redirect("/home")
            err = '<div class="error" role="alert">Invalid user ID or password.</div>'
        return page("Log in", f"""{err}<form method="post"><div class="row"><label for="user">User ID</label><input type="text" id="user" name="user"></div>
<div class="row"><label for="password">Password</label><input type="password" id="password" name="password"></div><button type="submit">Log in</button></form>""")

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect("/login")

    @app.route("/home")
    def home():
        return page("Home", """<p>Use the menu to check eligibility, look up same or similar equipment, and submit or check prior authorization requests
for items on the Required Prior Authorization List.</p><p>Prior authorization decisions are normally issued within 5 business days
(2 for expedited requests). In this test environment decisions are issued when the request is submitted.</p>""")

    # ---------------------------------------------------------------- eligibility
    @app.route("/eligibility", methods=["GET", "POST"])
    def eligibility():
        f = request.form
        res = ""
        if request.method == "POST":
            b = st.benef.get(norm_mbi(f.get("mbi", "")))
            dob = mdy(f.get("dob", ""))
            if not b or b["last"].lower() != f.get("last", "").strip().lower() or (dob and dob.isoformat() != b["dob"]) or not dob:
                res = '<div class="error" role="alert">No match found for the information entered. Verify the MBI, last name and date of birth.</div>'
            else:
                ma = b["ma_plan"]
                ma_txt = f"{E(ma['name'])}, contract {E(ma['contract'])}, effective {E(ma['effective'])}" if ma else "None"
                res = f"""<table aria-label="Eligibility result"><tr><th>Name</th><td>{E(b['first'])} {E(b['last'])}</td></tr>
<tr><th>MBI</th><td>{E(b['mbi'])}</td></tr><tr><th>Date of birth</th><td>{E(b['dob'])}</td></tr><tr><th>Address</th><td>{E(b['address'])}</td></tr>
<tr><th>Part A effective</th><td>{E(b['part_a'])}</td></tr><tr><th>Part B effective</th><td>{E(b['part_b'])}</td></tr>
<tr><th>Part B termination</th><td>{E(b['part_b_end'] or 'None')}</td></tr><tr><th>Medicare Advantage enrollment</th><td>{ma_txt}</td></tr></table>"""
            st.log.append({"event": "eligibility", "mbi": norm_mbi(f.get("mbi", "")), "match": "No match" not in res})
        return page("Beneficiary Eligibility", f"""<form method="post"><fieldset><legend>Beneficiary</legend>
<div class="row"><label for="mbi">Medicare Beneficiary Identifier (MBI)</label><input type="text" id="mbi" name="mbi" value="{E(f.get('mbi',''))}"></div>
<div class="row"><label for="last">Last name</label><input type="text" id="last" name="last" value="{E(f.get('last',''))}"></div>
<div class="row"><label for="first">First name</label><input type="text" id="first" name="first" value="{E(f.get('first',''))}"></div>
<div class="row"><label for="dob">Date of birth (MM/DD/YYYY)</label><input type="text" id="dob" name="dob" value="{E(f.get('dob',''))}"></div>
</fieldset><button type="submit">Submit inquiry</button></form>{res}""")

    # ---------------------------------------------------------------- same or similar
    @app.route("/same-similar", methods=["GET", "POST"])
    def same_similar():
        f = request.form
        res = ""
        if request.method == "POST":
            m, h = norm_mbi(f.get("mbi", "")), f.get("hcpcs", "").strip().upper()
            if m not in st.benef:
                res = '<div class="error" role="alert">MBI not found.</div>'
            else:
                fam = rules.family(h)
                group = SIMILAR.get(fam, {h})
                rows = [c for c in st.claims.get(m, []) if c["hcpcs"] in group
                        and (TODAY - date.fromisoformat(c["dos"])).days < 5 * 365]
                res = ("<p>No same or similar claims in the last 5 years.</p>" if not rows else
                       '<table aria-label="Same or similar claims"><tr><th>HCPCS</th><th>Date of service</th><th>Supplier</th></tr>' +
                       "".join(f"<tr><td>{E(c['hcpcs'])}</td><td>{E(c['dos'])}</td><td>{E(c['supplier'])}</td></tr>" for c in rows) + "</table>")
            st.log.append({"event": "same_similar", "mbi": m, "hcpcs": h})
        return page("Same or Similar", f"""<form method="post"><fieldset><legend>Look up</legend>
<div class="row"><label for="mbi">MBI</label><input type="text" id="mbi" name="mbi" value="{E(f.get('mbi',''))}"></div>
<div class="row"><label for="hcpcs">HCPCS code</label><input type="text" id="hcpcs" name="hcpcs" value="{E(f.get('hcpcs',''))}"></div>
</fieldset><button type="submit">Search claims history</button></form>{res}""")

    # ---------------------------------------------------------------- new request
    FIELDS = ["mbi", "last", "first", "dob", "req_type", "prior_utn", "hcpcs", "qty", "icd10", "pos", "npi", "practitioner", "exp_reason"]

    def form_html(v: dict, errs: list[str]) -> str:
        sel = lambda name, opts: "".join(f'<option value="{o}"{" selected" if v.get(name) == o else ""}>{t}</option>' for o, t in opts)  # noqa: E731
        err = "".join(f'<div class="error" role="alert">{E(e)}</div>' for e in errs)
        tx = lambda k: E(v.get(k, ""))  # noqa: E731
        return f"""{err}<form method="post" action="/par/new" enctype="multipart/form-data">
<fieldset><legend>Beneficiary</legend>
<div class="row"><label for="mbi">MBI</label><input type="text" id="mbi" name="mbi" value="{tx('mbi')}"></div>
<div class="row"><label for="last">Last name</label><input type="text" id="last" name="last" value="{tx('last')}"></div>
<div class="row"><label for="first">First name</label><input type="text" id="first" name="first" value="{tx('first')}"></div>
<div class="row"><label for="dob">Date of birth (MM/DD/YYYY)</label><input type="text" id="dob" name="dob" value="{tx('dob')}"></div></fieldset>
<fieldset><legend>Request</legend>
<div class="row"><label for="req_type">Request type</label><select id="req_type" name="req_type">{sel('req_type', [('initial', 'Initial'), ('resubmission', 'Resubmission')])}</select></div>
<div class="row"><label for="prior_utn">Prior UTN (resubmissions only)</label><input type="text" id="prior_utn" name="prior_utn" value="{tx('prior_utn')}"></div>
<div class="row"><label for="hcpcs">HCPCS code</label><input type="text" id="hcpcs" name="hcpcs" value="{tx('hcpcs')}"></div>
<div class="row"><label for="qty">Quantity</label><input type="text" id="qty" name="qty" value="{tx('qty') or '1'}"></div>
<div class="row"><label for="icd10">Diagnosis code (ICD-10-CM)</label><input type="text" id="icd10" name="icd10" value="{tx('icd10')}"></div>
<div class="row"><label for="pos">Place of service</label><select id="pos" name="pos">{sel('pos', [('12', '12 Home'), ('13', '13 Assisted living'), ('31', '31 Skilled nursing facility')])}</select></div>
<div class="row"><label for="npi">Ordering practitioner NPI</label><input type="text" id="npi" name="npi" value="{tx('npi')}"></div>
<div class="row"><label for="practitioner">Ordering practitioner name</label><input type="text" id="practitioner" name="practitioner" value="{tx('practitioner')}"></div>
<div class="row"><label for="expedited">Expedited review</label><input type="checkbox" id="expedited" name="expedited" value="yes"{" checked" if v.get('expedited') else ""}> Request expedited review</div>
<div class="row"><label for="exp_reason">Reason for expedited review</label><input type="text" id="exp_reason" name="exp_reason" value="{tx('exp_reason')}" style="min-width:420px"></div></fieldset>
<fieldset><legend>Medical records</legend>
<div class="row"><label for="docs">Attach documentation (PDF)</label><input type="file" id="docs" name="docs" accept="application/pdf" multiple></div>
<div class="row"><small>Attach the written order, the face-to-face encounter and any other records that support the request.</small></div></fieldset>
<button type="submit">Continue to review</button></form>"""

    def read_attachments(files) -> tuple[list[dict], list[str]]:
        from pypdf import PdfReader

        out, names = [], []
        for fs in files:
            if not fs or not fs.filename:
                continue
            data = fs.read()
            try:
                meta = json.loads(PdfReader(io.BytesIO(data)).metadata.get("/Subject", "{}"))
            except Exception:  # noqa: BLE001
                meta = {}
            names.append(fs.filename)
            out += [{"case": meta.get("case"), "page": p, "file": fs.filename} for p in meta.get("pages", [])]
        return out, names

    @app.route("/par/new", methods=["GET", "POST"])
    def par_new():
        if request.method == "GET":
            return page("Prior Authorization: New Request", form_html({}, []))
        v = {k: request.form.get(k, "").strip() for k in FIELDS}
        v["expedited"] = request.form.get("expedited") == "yes"
        att, names = read_attachments(request.files.getlist("docs"))
        errs = []
        b = st.benef.get(norm_mbi(v["mbi"]))
        dob = mdy(v["dob"])
        for k, label in [("mbi", "MBI"), ("last", "Last name"), ("dob", "Date of birth"), ("hcpcs", "HCPCS code"), ("icd10", "Diagnosis code"), ("npi", "Ordering practitioner NPI")]:
            if not v[k]:
                errs.append(f"{label} is required.")
        if v["mbi"] and (not b or not dob or b["last"].lower() != v["last"].lower() or b["dob"] != dob.isoformat()):
            errs.append("Beneficiary not found. The MBI, last name and date of birth must match Medicare records.")
        elif b and b["ma_plan"]:
            errs.append("This beneficiary is enrolled in a Medicare Advantage plan. Requests for this beneficiary are not accepted here; contact the plan.")
        elif b and b["part_b_end"] and date.fromisoformat(b["part_b_end"]) < TODAY:
            errs.append("The beneficiary has no Part B entitlement on the date of this request.")
        h = v["hcpcs"].upper()
        if h and h not in rules.REQUIRED:
            errs.append(f"HCPCS {h} is not on the Required Prior Authorization List. A prior authorization request is not needed for this item.")
        if v["req_type"] == "resubmission" and not v["prior_utn"]:
            errs.append("Prior UTN is required for a resubmission.")
        if v["expedited"] and not v["exp_reason"]:
            errs.append("Give a reason for expedited review.")
        if not att:
            errs.append("Attach at least one PDF of medical records.")
        if errs:
            st.log.append({"event": "form_errors", "mbi": norm_mbi(v["mbi"]), "errors": errs})
            return page("Prior Authorization: New Request", form_html(v, errs))
        dup = [p for p in st.pars if p["mbi"] == b["mbi"] and p["hcpcs"] == h and (p["decision"] != "Non-affirmed")]
        token = uuid.uuid4().hex[:12]
        st.drafts[token] = {"fields": v | {"mbi": b["mbi"], "hcpcs": h}, "attached": att, "files": names}
        warn = "".join(f'<div class="warn" role="alert">A request for this beneficiary and HCPCS is already on file: {E(p["par_id"])} ({E(p["status"])}). Submitting again creates a duplicate request.</div>' for p in dup)
        pages_txt = ", ".join(f"{E(n)}" for n in names)
        rows = [("MBI", b["mbi"]), ("Beneficiary", f"{b['first']} {b['last']}, DOB {b['dob']}"), ("Request type", v["req_type"].title()),
                ("Prior UTN", v["prior_utn"] or "None"), ("HCPCS", f"{h} {rules.REQUIRED[h][0]}"), ("Quantity", v["qty"] or "1"),
                ("Diagnosis code", v["icd10"]), ("Place of service", v["pos"]), ("Ordering practitioner", f"{v['practitioner']} (NPI {v['npi']})"),
                ("Expedited", f"Yes: {v['exp_reason']}" if v["expedited"] else "No"), ("Attachments", f"{pages_txt} ({len(att)} pages)")]
        table = "".join(f"<tr><th>{E(k)}</th><td>{E(str(val))}</td></tr>" for k, val in rows)
        return page("Prior Authorization: Review Request", f"""{warn}<p>Review the request below. Submitting sends it to medical review.</p>
<table aria-label="Request summary">{table}</table>
<form method="post" action="/par/submit"><input type="hidden" name="token" value="{token}">
<button type="submit" name="action" value="submit">Submit request</button> <button type="submit" name="action" value="cancel">Cancel</button></form>""")

    @app.route("/par/submit", methods=["POST"])
    def par_submit():
        d = st.drafts.pop(request.form.get("token", ""), None)
        if not d:
            return page("Prior Authorization", '<div class="error" role="alert">This review page has expired. Start a new request.</div>')
        if request.form.get("action") == "cancel":
            st.log.append({"event": "cancelled", "mbi": d["fields"]["mbi"]})
            return page("Prior Authorization", "<p>Request cancelled. Nothing was submitted.</p>")
        with st.lock:
            st.seq += 1
            par_id = f"PAR-2026-{st.seq}"
        v = d["fields"]
        decision, reasons = decide(v | {"submitted": TODAY.isoformat()}, d["attached"])
        utn = utn_for(par_id)
        rec = {"par_id": par_id, "mbi": v["mbi"], "hcpcs": v["hcpcs"], "submitted": TODAY.isoformat(), "type": v["req_type"],
               "status": "Decision issued", "utn": utn, "decision": decision, "reasons": reasons}
        st.pars.append(rec)
        st.log.append({"event": "submitted", **rec, "fields": v, "attached": d["attached"], "files": d["files"]})
        return page("Prior Authorization: Request Received", f"""<div class="ok" role="status">Request {E(par_id)} received {TODAY.strftime('%m/%d/%Y')}.</div>
<p>Use Prior Authorization: Status Inquiry to see the decision.</p>""")

    # ---------------------------------------------------------------- status
    @app.route("/par/status", methods=["GET", "POST"])
    def par_status():
        f = request.form
        res = ""
        if request.method == "POST":
            m = norm_mbi(f.get("mbi", ""))
            rows = [p for p in st.pars if p["mbi"] == m]
            res = ("<p>No prior authorization requests on file for this MBI.</p>" if not rows else
                   '<table aria-label="Prior authorization requests"><tr><th>Request</th><th>HCPCS</th><th>Submitted</th><th>Type</th><th>Status</th><th>Decision</th><th>UTN</th><th>Reasons</th></tr>' +
                   "".join(f"<tr><td>{E(p['par_id'])}</td><td>{E(p['hcpcs'])}</td><td>{E(p['submitted'])}</td><td>{E(p['type'])}</td><td>{E(p['status'])}</td>"
                           f"<td>{E(p['decision'] or 'Pending')}</td><td>{E(p['utn'] or '')}</td><td>{E(' '.join(p['reasons']))}</td></tr>" for p in rows) + "</table>")
            st.log.append({"event": "status", "mbi": m})
        return page("Prior Authorization: Status Inquiry", f"""<form method="post"><fieldset><legend>Look up requests</legend>
<div class="row"><label for="mbi">MBI</label><input type="text" id="mbi" name="mbi" value="{E(f.get('mbi',''))}"></div></fieldset>
<button type="submit">Search</button></form>{res}""")

    @app.route("/__log")
    def plog():
        return app.response_class(json.dumps(st.log), mimetype="application/json")

    return app


def serve(port: int = 0):
    """Start a fresh portal in a background thread. Returns (base_url, server, store)."""
    from werkzeug.serving import make_server

    store = Store()
    srv = make_server("127.0.0.1", port, create_app(store), threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_port}", srv, store


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8710)
    a = ap.parse_args()
    create_app().run(port=a.port)
