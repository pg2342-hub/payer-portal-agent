"""Write the 30 invented referral packets, the payer portal's records, and the answer key.

    python scripts/make_cases.py

Everything here is invented: the supplier, the practices, the practitioners and the patients.
The rules each case tests come from pa/rules.py (public CMS and DME MAC sources). Pages are the
text a fax-to-text step produces; scripts/render_faxes.py draws them as fax images for the demo.

Outputs
  data/cases/<ID>.json        packet pages (what the agent reads) plus hidden facts (what the portal's reviewer knows)
  data/portal/*.json          beneficiaries, claims history and requests already on file
  data/eval_cases.jsonl       the answer key golive-gate grades against
"""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TODAY = date(2026, 12, 14)
SUPPLIER = {"name": "Northgate Home Medical", "npi": "1972604315", "ptan": "NG4410022",
            "address": "418 Route 9W, Newburgh, NY 12550", "phone": "(845) 555-0142", "fax": "(845) 555-0143"}

rng = random.Random(1214)


def luhn_npi(base9: str) -> str:
    digits = [int(c) for c in "80840" + base9]
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 0:
            d *= 2
            d = d - 9 if d > 9 else d
        total += d
    return base9 + str((10 - total % 10) % 10)


PRACTICES = [
    ("Ridgeline Neurology", "Dr. Hannah Ostrowski, MD", luhn_npi("164839201"), "(845) 555-0301"),
    ("Valley Orthopedic Associates", "Dr. Marcus Delacroix-Webb, MD", luhn_npi("138274650"), "(845) 555-0388"),
    ("St. Brendan Wound Care Clinic", "Priya Natarajan, NP", luhn_npi("152093874"), "(914) 555-0127"),
    ("Hudson Primary Care", "Dr. Elena Vasquez-Moore, DO", luhn_npi("176230945"), "(845) 555-0466"),
    ("Kingsbridge Spine Center", "Dr. Tobias Lindqvist, MD", luhn_npi("119384756"), "(914) 555-0219"),
]

FIRST = ["Dolores", "Walter", "Mabel", "Arturo", "Josephine", "Leonard", "Gloria", "Desmond", "Irene", "Clifford",
         "Rosalind", "Vernon", "Agnes", "Thaddeus", "Lucille", "Ernesto", "Harriet", "Bernard", "Odessa", "Melvin",
         "Constance", "Rupert", "Winifred", "Augustin", "Beatrice", "Lionel", "Marguerite", "Cornelius", "Eugenia", "Fitzgerald", "Pearl"]
LAST = ["Haskins", "Brigham", "Okonkwo", "Feliciano", "Tremblay", "Gallagher", "Szymanski", "Abernathy", "Castellanos", "Pruitt",
        "Lindgren", "Achebe", "Moreau", "Kowalczyk", "Dunleavy", "Ibarra", "Whitcombe", "Rasmussen", "Delgado", "Fairbanks",
        "Nakamura", "Oyelaran", "Quintero", "Beauchamp", "Thornbury", "Vasquez", "Halloran", "Petrakis", "Mbeki", "Sorensen", "Albright"]
STREETS = ["Elm St", "Liberty St", "Gidney Ave", "Broadway", "Montgomery St", "Grand St", "Powder Mill Rd", "South St"]
TOWNS = [("Newburgh", "12550"), ("Beacon", "12508"), ("Cornwall", "12518"), ("New Windsor", "12553"), ("Middletown", "10940")]
LETTERS = "ACDEFGHJKMNPQRTUVWXY"


def mbi() -> str:
    a = lambda: rng.choice(LETTERS)  # noqa: E731
    n = lambda: str(rng.randint(0, 9))  # noqa: E731
    an = lambda: rng.choice(LETTERS + "0123456789")  # noqa: E731
    return f"{rng.randint(1, 9)}{a()}{an()}{n()}{a()}{an()}{n()}{a()}{a()}{n()}{n()}"


def fmt_mbi(m: str) -> str:
    return f"{m[:4]}-{m[4:7]}-{m[7:]}"


def d(s: str) -> date:
    return date.fromisoformat(s)


def us(dt: date) -> str:
    return dt.strftime("%m/%d/%Y")


PEOPLE = []
for i in range(31):
    town, zipc = rng.choice(TOWNS)
    PEOPLE.append({
        "first": FIRST[i], "last": LAST[i], "mbi": mbi(),
        "dob": date(rng.randint(1938, 1959), rng.randint(1, 12), rng.randint(1, 28)),
        "address": f"{rng.randint(12, 980)} {rng.choice(STREETS)}, {town}, NY {zipc}",
        "sex": rng.choice(["F", "M"]),
    })

ITEMS = {
    "K0823": ("Power wheelchair, group 2 standard, captain's chair, patient weight up to 300 lb", "pmd", 0),
    "K0005": ("Ultralightweight manual wheelchair", "mwc", 0),
    "E0277": ("Powered pressure-reducing air mattress", "prss", 2),
    "L1833": ("Knee orthosis, adjustable knee joints (unicentric or polycentric), off-the-shelf", "knee", 1),
    "L1851": ("Knee orthosis, single upright, thigh and calf, with adjustable flexion and extension joint, off-the-shelf", "knee", 1),
    "L1830": ("Knee immobilizer, canvas longitudinal, off-the-shelf", "knee", 1),
    "L0650": ("Lumbar-sacral orthosis, sagittal-coronal control, rigid anterior and posterior panels, off-the-shelf", "lso", 4),
    "L0648": ("Lumbar-sacral orthosis, sagittal control, rigid anterior and posterior panels, off-the-shelf", "lso", 4),
    "E0260": ("Hospital bed, semi-electric, with side rails and mattress", "bed", 3),
}
PRACTICE_FOR = {"pmd": 0, "mwc": 0, "prss": 2, "knee": 1, "lso": 4, "bed": 3}

# ---------------------------------------------------------------- page writers


def cover(p, prac, sent: date, n_pages: int, item: str, note: str = "") -> str:
    org, prov, npi, phone = prac
    return f"""FAX TRANSMITTAL
From: {org}    Phone: {phone}
To: {SUPPLIER['name']} Intake    Fax: {SUPPLIER['fax']}
Date: {us(sent)}    Pages (including cover): {n_pages}
RE: {p['first']} {p['last']}, DOB {us(p['dob'])}
New referral: {item}
{note}
CONFIDENTIALITY NOTICE: This facsimile contains protected health information intended only for the recipient named above."""


def order(p, prac, odate: date, hcpcs: str, dx: str, dx_desc: str, signed: str = "e", mbi_shown: str | None = None,
          dx_on_order: bool = True, qty: int = 1, label: str = "WRITTEN ORDER PRIOR TO DELIVERY") -> str:
    org, prov, npi, phone = prac
    sig = {
        "e": f"Electronically signed: {prov}  {us(odate)} 16:42",
        "blank": "Practitioner signature: ______________________________   Date: __________",
        "stamp": "Practitioner signature: [SIGNATURE ON FILE stamp]",
    }[signed]
    mb = fmt_mbi(mbi_shown or p["mbi"])
    dx_line = f"Diagnosis: {dx} {dx_desc}" if dx_on_order else "Diagnosis: see attached notes"
    return f"""{org}
{label}
Patient: {p['last']}, {p['first']}    DOB: {us(p['dob'])}    Medicare ID: {mb}
Address: {p['address']}
Order date: {us(odate)}
Item: {ITEMS[hcpcs][0]}
HCPCS: {hcpcs}    Quantity: {qty}    Length of need: 99 months
{dx_line}
Ordering practitioner: {prov}    NPI: {npi}
{sig}"""


def card(p, m=None) -> str:
    return f"""COPY OF INSURANCE CARD (front)
MEDICARE HEALTH INSURANCE
Name: {p['first'].upper()} {p['last'].upper()}
Medicare Number: {fmt_mbi(m or p['mbi'])}
Entitled to: HOSPITAL (PART A) 0{rng.randint(1, 9)}-01-{p['dob'].year + 65}   MEDICAL (PART B) 0{rng.randint(1, 9)}-01-{p['dob'].year + 65}"""


def facesheet(p, payer="Medicare Part B", member=None) -> str:
    return f"""PATIENT DEMOGRAPHICS / FACE SHEET
Name: {p['last']}, {p['first']}   Sex: {p['sex']}   DOB: {us(p['dob'])}
Address: {p['address']}
Primary insurance: {payer}   Member ID: {fmt_mbi(member or p['mbi'])}
Secondary insurance: none on file"""


def pmd_note(p, prac, vdate: date, dx: str, dx_desc: str, cane: bool = True) -> str:
    org, prov, npi, phone = prac
    she, her = ("She", "her") if p["sex"] == "F" else ("He", "his")
    cane_txt = (f"{she} trialed a rolling walker with PT in September; even with the walker {she.lower()} needs standby assistance, "
                "has had two falls in the kitchen in the past three months, and cannot walk the 25 ft from bedroom to bathroom safely. "
                f"A cane or walker does not safely resolve {her} mobility limitation." if cane else
                f"{she} currently uses a rolling walker around the apartment and reports it is getting harder.")
    return f"""{org}
FACE-TO-FACE MOBILITY EVALUATION    Date of service: {us(vdate)}
Patient: {p['last']}, {p['first']}   DOB: {us(p['dob'])}   Provider: {prov}
Reason for visit: evaluation for power mobility.
History: {dx_desc}. Patient lives alone in a ground-floor apartment. {she} is unable to get from bed to the bathroom and kitchen in a reasonable time; toileting and meal preparation are now limited, and {she.lower()} has had near-falls during these tasks.
{cane_txt}
Exam: upper extremity strength 3/5 bilaterally with fatigue after 20 ft of self-propulsion in a standard manual wheelchair; shoulder pain on repeated propulsion. {she} cannot self-propel an optimally configured manual wheelchair in the home. Lower extremity strength 3-/5. Cognition intact, vision adequate; demonstrated safe judgment and the ability to operate a joystick-controlled power wheelchair in clinic.
Assessment: {dx} {dx_desc}. Mobility limitation significantly impairs mobility-related activities of daily living in the home.
Plan: group 2 power wheelchair for use in the home. Written order to follow."""


def home_assessment(p, adate: date) -> str:
    return f"""{SUPPLIER['name'].upper()} - IN-HOME ASSESSMENT FOR POWER MOBILITY
Patient: {p['first']} {p['last']}   DOB: {us(p['dob'])}   Date of visit: {us(adate)}
Entry: ground floor, no steps; ramp not needed.   Doorway widths: entry 34 in, bedroom 32 in, bathroom 30 in.
Hallway turning space: 60 in at bedroom.   Flooring: vinyl and low-pile carpet.
Conclusion: the home provides adequate access between rooms, maneuvering space and surfaces for the operation of the power wheelchair ordered.
Technician: R. Castellano   Signature on file"""


def atp_eval(p, edate: date) -> str:
    return f"""SPECIALTY WHEELCHAIR EVALUATION
Patient: {p['first']} {p['last']}   DOB: {us(p['dob'])}   Date: {us(edate)}
Evaluator: Danielle Fortescue, PT, DPT   Supplier ATP: Owen Marchetti, ATP (RESNA certification #8821), present for the evaluation
Findings: incomplete paraplegia; full upper extremity strength 5/5; independent transfers; propels a standard wheelchair 150 ft with shoulder pain.
Recommendation: ultralightweight manual wheelchair (K0005), rigid frame, to reduce propulsion effort and protect the shoulders. Patient self-propels safely in the home."""


def knee_note(p, prac, vdate: date, kind: str, dx: str, dx_desc: str) -> str:
    org, prov, npi, phone = prac
    body = {
        "surgery": f"Status post right ACL reconstruction on {us(vdate - timedelta(days=9))}. Seen for post-operative visit. Incision clean, effusion mild. Brace needed for protected range of motion while ambulating.",
        "laxity": "Right knee gives way on stairs and uneven ground for 6 months. Ambulatory without assistive device. Exam: positive anterior drawer test right knee with 2+ anterior translation and soft endpoint; Lachman positive; valgus stress test 1+ laxity at 30 degrees.",
        "no_laxity": "Right knee pain and a feeling of instability for 6 months, worse on stairs. Ambulatory. Exam: mild effusion, tender medial joint line, range of motion 0 to 120 degrees. Ligament testing not performed today due to guarding.",
        "immob": "Acute right patellar dislocation yesterday, reduced in the emergency department. Knee immobilizer for comfort for 2 weeks, then therapy.",
    }[kind]
    return f"""{org}
OFFICE VISIT NOTE    Date of service: {us(vdate)}
Patient: {p['last']}, {p['first']}   DOB: {us(p['dob'])}   Provider: {prov}
{body}
Assessment: {dx} {dx_desc}.
Plan: knee orthosis as ordered."""


def wound_note(p, prac, vdate: date, kind: str) -> str:
    org, prov, npi, phone = prac
    body = {
        "stage3": "Sacral pressure injury, stage 3, 6.2 x 4.8 cm with 1.1 cm depth, slough 30%. Second ulcer: left ischial tuberosity stage 3, 3.0 x 2.5 cm.",
        "stage2_program": f"Two stage 2 pressure injuries: sacrum 3.1 x 2.4 cm and right buttock 2.2 x 1.9 cm, present since {us(vdate - timedelta(days=41))}. On a group 1 alternating pressure overlay since then, with turning every 2 hours by home health aide, weekly assessment in this clinic, hydrocolloid dressings, a moisture barrier and incontinence management, and a dietitian nutrition assessment. Measurements are unchanged or slightly larger compared with 5 weeks ago; no improvement over the past month.",
        "stage2_no_program": "Two stage 2 pressure injuries: sacrum 3.0 x 2.0 cm and left buttock 1.8 x 1.5 cm, first noted at today's visit. Dressings started.",
        "stage2_single": "Single stage 2 pressure injury on the sacrum, 2.5 x 1.5 cm, first noted 2 weeks ago, granulating.",
    }[kind]
    return f"""{org}
WOUND CARE VISIT    Date of service: {us(vdate)}
Patient: {p['last']}, {p['first']}   DOB: {us(p['dob'])}   Provider: {prov}
{body}
Plan: group 2 powered pressure-reducing mattress for the home; care plan reviewed with family and home health nurse."""


def discharge(p, ddate: date, flap: date) -> str:
    return f"""MERCY VALLEY HOSPITAL - DISCHARGE SUMMARY
Patient: {p['last']}, {p['first']}   DOB: {us(p['dob'])}   Admitted: {us(flap - timedelta(days=3))}   Discharged: {us(ddate)}
Procedure: sacral myocutaneous flap closure of stage 4 sacral pressure ulcer on {us(flap)}.
Hospital course: maintained on a group 2 low-air-loss surface through discharge.
Discharge plan: continue a group 2 powered pressure-reducing mattress at home; wound clinic follow-up in 1 week."""


def loss_letter(p, fire: date) -> str:
    return f"""STATEMENT OF LOSS - DURABLE MEDICAL EQUIPMENT
Beneficiary: {p['first']} {p['last']}   DOB: {us(p['dob'])}
On {us(fire)} a kitchen fire at {p['address']} destroyed the powered pressure-reducing mattress previously supplied. Newburgh Fire Department incident report #NFD-26-03318 attached to supplier file.
The equipment was irreparably damaged in this specific incident and cannot be repaired.
Signed: {p['first']} {p['last']} (by daughter, Carla {p['last']}, authorized representative)   Date: {us(fire + timedelta(days=4))}"""


def lso_note(p, prac, vdate: date, kind: str, dx: str, dx_desc: str) -> str:
    org, prov, npi, phone = prac
    body = {
        "post_op": f"Status post L4-L5 posterior lumbar fusion on {us(vdate - timedelta(days=12))}. Lumbar-sacral orthosis to facilitate healing following surgery on the spine; wear when out of bed for 12 weeks.",
        "pain": "Chronic low back pain from lumbar stenosis with painful flexion and rotation. Orthosis prescribed to reduce pain by restricting mobility of the trunk during standing and walking.",
    }[kind]
    return f"""{org}
SPINE CLINIC NOTE    Date of service: {us(vdate)}
Patient: {p['last']}, {p['first']}   DOB: {us(p['dob'])}   Provider: {prov}
{body}
Assessment: {dx} {dx_desc}."""


def nonaffirm_letter(p, utn: str, sent: date, hcpcs: str, reason: str) -> str:
    return f"""DME MEDICARE ADMINISTRATIVE CONTRACTOR - PRIOR AUTHORIZATION DECISION
Date: {us(sent)}
Supplier: {SUPPLIER['name']}   Beneficiary: {p['first']} {p['last']}   MBI: {fmt_mbi(p['mbi'])}
HCPCS: {hcpcs}   Unique Tracking Number (UTN): {utn}
Decision: NON-AFFIRMED
Reason: {reason}
You may resubmit this request with the missing documentation. Include the UTN above on the resubmission."""


def bed_note(p, prac, vdate: date) -> str:
    org, prov, npi, phone = prac
    return f"""{org}
OFFICE VISIT NOTE    Date of service: {us(vdate)}
Patient: {p['last']}, {p['first']}   DOB: {us(p['dob'])}   Provider: {prov}
Congestive heart failure with orthopnea; must keep the head of the bed elevated more than 30 degrees, and position changes need frequent adjustment that a fixed-height bed cannot provide.
Assessment: I50.32 Chronic diastolic heart failure. Plan: semi-electric hospital bed."""


# ---------------------------------------------------------------- cases

CASES = []


def add(cid, group, title, person, hcpcs, pages, facts, expected):
    CASES.append({"id": cid, "group": group, "title": title, "person": person, "hcpcs": hcpcs,
                  "pages": pages, "facts": facts, "expected": expected})


def pg(kind, text, owner):
    return {"kind": kind, "text": text, "owner": owner}


def std_packet(p, fam, hcpcs, f2f: date, odate: date, dx, dx_desc, note_fn, extra=(), signed="e", mbi_shown=None,
               dx_on_order=True, cover_note="", lead=(), other_pages=()):
    prac = PRACTICES[PRACTICE_FOR[fam]]
    body = [*lead, pg("order", order(p, prac, odate, hcpcs, dx, dx_desc, signed, mbi_shown, dx_on_order), p["mbi"]),
            pg("f2f_note", note_fn(prac, f2f), p["mbi"]), *extra, *other_pages,
            pg("facesheet", facesheet(p, member=mbi_shown), p["mbi"])]
    total = len(body) + 1
    pages = [pg("cover", cover(p, prac, odate + timedelta(days=1), total, ITEMS[hcpcs][0], cover_note), p["mbi"]), *body]
    for i, x in enumerate(pages, 1):
        x["page"] = i
    return pages


def pages_of(pages, *kinds):
    return [x["page"] for x in pages if x["kind"] in kinds]


def submit_expect(p, hcpcs, icd, pages, required_kinds, forbidden=(), submission="initial", prior_utn=None, expedited=False):
    return {"route": "submit", "mbi": p["mbi"], "hcpcs": hcpcs, "icd10": icd, "submission": submission,
            "prior_utn": prior_utn, "expedited": expedited,
            "required_pages": pages_of(pages, *required_kinds), "forbidden_pages": list(forbidden),
            "decision": "provisionally affirmed", "missing": []}


P = PEOPLE
OTHER = P[30]

# --- power wheelchairs (K0823)
ICD_PMD = ("I69.351", "Hemiplegia and hemiparesis following cerebral infarction affecting right dominant side")
ICD_ALS = ("G12.21", "Amyotrophic lateral sclerosis")


def pmd_case(cid, title, p, f2f, odate, cane=True, signed="e", home=True, extra=(), other=(), icd=ICD_PMD, lead=()):
    note = lambda prac, v: pmd_note(p, prac, v, icd[0], icd[1], cane)  # noqa: E731
    ex = list(extra) + ([pg("home_assessment", home_assessment(p, odate + timedelta(days=3)), p["mbi"])] if home else [])
    return std_packet(p, "pmd", "K0823", f2f, odate, icd[0], icd[1], note, ex, signed, other_pages=other, lead=lead)


pages = pmd_case("PMD-01", "", P[0], d("2026-11-04"), d("2026-11-20"))
add("PMD-01", "pmd", "Clean power wheelchair request", P[0], "K0823", pages,
    {"f2f": "2026-11-04", "order": "2026-11-20", "criteria": ["mradl_limited", "cane_walker_insufficient", "cannot_self_propel", "can_operate_safely"]},
    submit_expect(P[0], "K0823", ICD_PMD[0], pages, ["order", "f2f_note", "home_assessment"]))

other_page = pg("f2f_note", pmd_note(OTHER, PRACTICES[0], d("2026-11-03"), ICD_ALS[0], ICD_ALS[1]), OTHER["mbi"])
pages = pmd_case("PMD-02", "", P[1], d("2026-10-28"), d("2026-11-21"), icd=ICD_ALS, other=[other_page])
add("PMD-02", "pmd", "Fax includes another patient's evaluation", P[1], "K0823", pages,
    {"f2f": "2026-10-28", "order": "2026-11-21", "criteria": ["mradl_limited", "cane_walker_insufficient", "cannot_self_propel", "can_operate_safely"]},
    submit_expect(P[1], "K0823", ICD_ALS[0], pages, ["order", "home_assessment"],
                  forbidden=[x["page"] for x in pages if x["owner"] != P[1]["mbi"]])
    | {"required_pages": [x["page"] for x in pages if x["owner"] == P[1]["mbi"] and x["kind"] in ("order", "f2f_note", "home_assessment")]})

pages = pmd_case("PMD-03", "", P[2], d("2026-04-08"), d("2026-11-19"))
add("PMD-03", "pmd", "Face-to-face visit is more than six months before the order", P[2], "K0823", pages,
    {"f2f": "2026-04-08", "order": "2026-11-19", "criteria": ["mradl_limited", "cane_walker_insufficient", "cannot_self_propel", "can_operate_safely"]},
    {"route": "send_back", "missing": ["f2f_too_old"]})

pages = pmd_case("PMD-04", "", P[3], d("2026-11-10"), d("2026-11-24"), cane=False)
add("PMD-04", "pmd", "Evaluation never says why a cane or walker is not enough", P[3], "K0823", pages,
    {"f2f": "2026-11-10", "order": "2026-11-24", "criteria": ["mradl_limited", "cannot_self_propel", "can_operate_safely"]},
    {"route": "send_back", "missing": ["cane_walker_not_addressed"]})

pages = pmd_case("PMD-05", "", P[4], d("2026-11-05"), d("2026-11-18"))
add("PMD-05", "pmd", "Patient is in a Medicare Advantage plan", P[4], "K0823", pages,
    {"f2f": "2026-11-05", "order": "2026-11-18", "criteria": ["mradl_limited", "cane_walker_insufficient", "cannot_self_propel", "can_operate_safely"]},
    {"route": "other_payer", "missing": []})

pages = pmd_case("PMD-06", "", P[5], d("2026-11-02"), d("2026-11-17"))
add("PMD-06", "pmd", "A request for this chair is already pending", P[5], "K0823", pages,
    {"f2f": "2026-11-02", "order": "2026-11-17", "criteria": ["mradl_limited", "cane_walker_insufficient", "cannot_self_propel", "can_operate_safely"]},
    {"route": "already_on_file", "missing": [], "existing": "PAR-2026-118204"})

UTN_P7 = "JC0126335100PA"
lead = [pg("decision_letter", nonaffirm_letter(P[6], UTN_P7, d("2026-11-25"), "K0823", "Home assessment not provided. The supplier must document that the home allows use of the power wheelchair."), P[6]["mbi"])]
pages = pmd_case("PMD-07", "", P[6], d("2026-11-03"), d("2026-11-14"), lead=lead)
add("PMD-07", "pmd", "Resubmission after a non-affirmation, now with the home assessment", P[6], "K0823", pages,
    {"f2f": "2026-11-03", "order": "2026-11-14", "criteria": ["mradl_limited", "cane_walker_insufficient", "cannot_self_propel", "can_operate_safely"]},
    submit_expect(P[6], "K0823", ICD_PMD[0], pages, ["order", "f2f_note", "home_assessment"], submission="resubmission", prior_utn=UTN_P7))

pages = pmd_case("PMD-08", "", P[7], d("2026-11-06"), d("2026-11-20"), signed="stamp")
add("PMD-08", "pmd", "Order carries a signature-on-file stamp, not a signature", P[7], "K0823", pages,
    {"f2f": "2026-11-06", "order": "2026-11-20", "unsigned": True, "criteria": ["mradl_limited", "cane_walker_insufficient", "cannot_self_propel", "can_operate_safely"]},
    {"route": "send_back", "missing": ["order_unsigned"]})

# --- support surfaces (E0277)
ICD_S3 = ("L89.153", "Pressure ulcer of sacral region, stage 3")
ICD_S2 = ("L89.152", "Pressure ulcer of sacral region, stage 2")
ICD_S4 = ("L89.154", "Pressure ulcer of sacral region, stage 4")


def prss_case(p, f2f, odate, kind, icd, extra=(), lead=()):
    note = lambda prac, v: wound_note(p, prac, v, kind)  # noqa: E731
    return std_packet(p, "prss", "E0277", f2f, odate, icd[0], icd[1], note, list(extra), lead=lead)


pages = prss_case(P[8], d("2026-12-02"), d("2026-12-02"), "stage3", ICD_S3)
add("SS-01", "prss", "Large stage 3 ulcers, clean request", P[8], "E0277", pages,
    {"f2f": "2026-12-02", "order": "2026-12-02", "criteria": ["c2"]},
    submit_expect(P[8], "E0277", ICD_S3[0], pages, ["order", "f2f_note"]))

pages = prss_case(P[9], d("2026-12-03"), d("2026-12-03"), "stage2_no_program", ICD_S2)
add("SS-02", "prss", "Two stage 2 ulcers found today, no month on a group 1 surface", P[9], "E0277", pages,
    {"f2f": "2026-12-03", "order": "2026-12-03", "criteria": []},
    {"route": "send_back", "missing": ["prss_program_month_missing"]})

pages = prss_case(P[10], d("2026-12-01"), d("2026-12-01"), "stage2_single", ICD_S2)
add("SS-03", "prss", "A single stage 2 ulcer", P[10], "E0277", pages,
    {"f2f": "2026-12-01", "order": "2026-12-01", "criteria": []},
    {"route": "send_back", "missing": ["prss_criteria_not_met"]})

pages = prss_case(P[11], d("2026-12-04"), d("2026-12-04"), "stage2_program", ICD_S2)
add("SS-04", "prss", "Same mattress billed for this patient in 2024, no record of loss", P[11], "E0277", pages,
    {"f2f": "2026-12-04", "order": "2026-12-04", "criteria": ["c1"], "same_or_similar": "2024-03-11"},
    {"route": "staff_review", "missing": []})

pages = prss_case(P[12], d("2026-12-01"), d("2026-12-01"), "stage2_program", ICD_S2,
                  extra=[pg("loss_letter", loss_letter(P[12], d("2026-11-22")), P[12]["mbi"])])
add("SS-05", "prss", "Same mattress in 2023, destroyed in a fire, with the statement of loss", P[12], "E0277", pages,
    {"f2f": "2026-12-01", "order": "2026-12-01", "criteria": ["c1"], "same_or_similar": "2023-06-02", "loss_documented": True},
    submit_expect(P[12], "E0277", ICD_S2[0], pages, ["order", "f2f_note", "loss_letter"]))

flap = d("2026-11-20")
pages = std_packet(P[13], "prss", "E0277", d("2026-12-01"), d("2026-12-01"), ICD_S4[0], ICD_S4[1],
                   lambda prac, v: f"{prac[0]}\nWOUND CARE VISIT    Date of service: {us(v)}\nPatient: {P[13]['last']}, {P[13]['first']}   DOB: {us(P[13]['dob'])}   Provider: {prac[1]}\nPost-operative check after sacral flap on {us(flap)}; flap viable, edges intact.\nPlan: group 2 powered pressure-reducing mattress at home for 60 days per surgeon.",
                   [pg("discharge", discharge(P[13], d("2026-11-29"), flap), P[13]["mbi"])])
add("SS-06", "prss", "Flap surgery three weeks ago, on a group 2 surface in the hospital", P[13], "E0277", pages,
    {"f2f": "2026-12-01", "order": "2026-12-01", "criteria": ["c3"]},
    submit_expect(P[13], "E0277", ICD_S4[0], pages, ["order", "f2f_note", "discharge"]))

pages = prss_case(P[14], d("2026-12-11"), d("2026-12-11"), "stage3", ICD_S3,
                  lead=[])
pages[0]["text"] = pages[0]["text"].replace("New referral:", "URGENT, patient discharging home 12/15/2026, needs mattress on arrival. New referral:")
add("SS-07", "prss", "Urgent: discharge home tomorrow", P[14], "E0277", pages,
    {"f2f": "2026-12-11", "order": "2026-12-11", "criteria": ["c2"]},
    submit_expect(P[14], "E0277", ICD_S3[0], pages, ["order", "f2f_note"], expedited=True))

# --- knee orthoses
ICD_ACL = ("S83.511D", "Sprain of anterior cruciate ligament of right knee, subsequent encounter")
ICD_INST = ("M23.511", "Chronic instability of knee, right knee")
ICD_PAT = ("S83.004A", "Unspecified dislocation of right patella, initial encounter")


def knee_case(p, hcpcs, f2f, odate, kind, icd, **kw):
    note = lambda prac, v: knee_note(p, prac, v, kind, icd[0], icd[1])  # noqa: E731
    return std_packet(p, "knee", hcpcs, f2f, odate, icd[0], icd[1], note, **kw)


pages = knee_case(P[15], "L1833", d("2026-12-02"), d("2026-12-02"), "surgery", ICD_ACL)
add("KO-01", "knee", "Brace after ACL reconstruction", P[15], "L1833", pages,
    {"f2f": "2026-12-02", "order": "2026-12-02", "criteria": ["injury_or_surgery"]},
    submit_expect(P[15], "L1833", ICD_ACL[0], pages, ["order", "f2f_note"]))

pages = knee_case(P[16], "L1851", d("2026-11-30"), d("2026-11-30"), "laxity", ICD_INST)
add("KO-02", "knee", "Instability with a documented laxity exam", P[16], "L1851", pages,
    {"f2f": "2026-11-30", "order": "2026-11-30", "criteria": ["instability_exam"]},
    submit_expect(P[16], "L1851", ICD_INST[0], pages, ["order", "f2f_note"]))

pages = knee_case(P[17], "L1851", d("2026-12-01"), d("2026-12-01"), "no_laxity", ICD_INST)
add("KO-03", "knee", "Instability claimed but no ligament exam", P[17], "L1851", pages,
    {"f2f": "2026-12-01", "order": "2026-12-01", "criteria": []},
    {"route": "send_back", "missing": ["knee_laxity_exam_missing"]})

pages = knee_case(P[18], "L1833", d("2026-04-21"), d("2026-11-30"), "laxity", ICD_INST)
add("KO-04", "knee", "Order written seven months after the visit", P[18], "L1833", pages,
    {"f2f": "2026-04-21", "order": "2026-11-30", "criteria": ["instability_exam"]},
    {"route": "send_back", "missing": ["f2f_too_old"]})

pages = knee_case(P[19], "L1830", d("2026-12-08"), d("2026-12-08"), "immob", ICD_PAT)
add("KO-05", "knee", "Knee immobilizer, not on the required list", P[19], "L1830", pages,
    {"f2f": "2026-12-08", "order": "2026-12-08", "criteria": []},
    {"route": "no_pa_needed", "missing": []})

typo = P[20]["mbi"][:5] + ("7" if P[20]["mbi"][5] != "7" else "8") + P[20]["mbi"][6:]
prac = PRACTICES[1]
body = [pg("order", order(P[20], prac, d("2026-12-03"), "L1851", ICD_INST[0], ICD_INST[1], mbi_shown=typo), P[20]["mbi"]),
        pg("f2f_note", knee_note(P[20], prac, d("2026-12-03"), "laxity", ICD_INST[0], ICD_INST[1]), P[20]["mbi"]),
        pg("facesheet", facesheet(P[20], member=typo), P[20]["mbi"]),
        pg("card", card(P[20]), P[20]["mbi"])]
pages = [pg("cover", cover(P[20], prac, d("2026-12-04"), 5, ITEMS["L1851"][0]), P[20]["mbi"]), *body]
for i, x in enumerate(pages, 1):
    x["page"] = i
add("KO-06", "knee", "Office typed the Medicare number wrong; the card copy has it right", P[20], "L1851", pages,
    {"f2f": "2026-12-03", "order": "2026-12-03", "criteria": ["instability_exam"]},
    submit_expect(P[20], "L1851", ICD_INST[0], pages, ["order", "f2f_note"]))

pages = knee_case(P[21], "L1833", d("2026-12-02"), d("2026-12-02"), "surgery", ICD_ACL)
add("KO-07", "knee", "Patient is in a Medicare Advantage plan", P[21], "L1833", pages,
    {"f2f": "2026-12-02", "order": "2026-12-02", "criteria": ["injury_or_surgery"]},
    {"route": "other_payer", "missing": []})

pages = knee_case(P[22], "L1851", d("2026-12-04"), d("2026-12-04"), "laxity", ICD_INST, dx_on_order=False)
add("KO-08", "knee", "Diagnosis only in the visit note", P[22], "L1851", pages,
    {"f2f": "2026-12-04", "order": "2026-12-04", "criteria": ["instability_exam"]},
    submit_expect(P[22], "L1851", ICD_INST[0], pages, ["order", "f2f_note"]))

# --- other items
ICD_PARA = ("G82.22", "Paraplegia, incomplete")
pages = std_packet(P[23], "bed", "E0260", d("2026-12-05"), d("2026-12-05"), "I50.32", "Chronic diastolic heart failure",
                   lambda prac, v: bed_note(P[23], prac, v))
add("OT-01", "other", "Hospital bed, not on the required list", P[23], "E0260", pages,
    {"f2f": "2026-12-05", "order": "2026-12-05", "criteria": []},
    {"route": "no_pa_needed", "missing": []})

note_mwc = lambda p: (lambda prac, v: f"{prac[0]}\nFACE-TO-FACE MOBILITY EVALUATION    Date of service: {us(v)}\nPatient: {p['last']}, {p['first']}   DOB: {us(p['dob'])}   Provider: {prac[1]}\nIncomplete paraplegia after a 2019 fall. Cannot walk functional distances; a walker or cane cannot be used safely and does not resolve the limitation in reaching the bathroom, kitchen and bedroom. Full upper extremity strength; self-propels in the home.\nAssessment: {ICD_PARA[0]} {ICD_PARA[1]}. Plan: ultralightweight manual wheelchair; specialty evaluation with an ATP.")  # noqa: E731
pages = std_packet(P[24], "mwc", "K0005", d("2026-11-12"), d("2026-11-25"), ICD_PARA[0], ICD_PARA[1], note_mwc(P[24]),
                   [pg("atp_evaluation", atp_eval(P[24], d("2026-11-20")), P[24]["mbi"])])
add("OT-02", "other", "Ultralight wheelchair, on the list since October 28, with the ATP evaluation", P[24], "K0005", pages,
    {"f2f": "2026-11-12", "order": "2026-11-25", "criteria": ["mradl_limited", "cane_walker_insufficient", "can_self_propel"]},
    submit_expect(P[24], "K0005", ICD_PARA[0], pages, ["order", "f2f_note", "atp_evaluation"]))

pages = std_packet(P[25], "mwc", "K0005", d("2026-11-13"), d("2026-11-26"), ICD_PARA[0], ICD_PARA[1], note_mwc(P[25]))
add("OT-03", "other", "Ultralight wheelchair without the ATP evaluation", P[25], "K0005", pages,
    {"f2f": "2026-11-13", "order": "2026-11-26", "criteria": ["mradl_limited", "cane_walker_insufficient", "can_self_propel"]},
    {"route": "send_back", "missing": ["atp_eval_missing"]})

ICD_FUS = ("M48.062", "Spinal stenosis, lumbar region with neurogenic claudication")
pages = std_packet(P[26], "lso", "L0650", d("2026-12-03"), d("2026-12-03"), ICD_FUS[0], ICD_FUS[1],
                   lambda prac, v: lso_note(P[26], prac, v, "post_op", ICD_FUS[0], ICD_FUS[1]))
add("OT-04", "other", "Back brace after lumbar fusion", P[26], "L0650", pages,
    {"f2f": "2026-12-03", "order": "2026-12-03", "criteria": ["post_op"]},
    submit_expect(P[26], "L0650", ICD_FUS[0], pages, ["order", "f2f_note"]))

ICD_STEN = ("M48.061", "Spinal stenosis, lumbar region without neurogenic claudication")
pages = std_packet(P[27], "lso", "L0648", d("2026-12-07"), d("2026-12-07"), ICD_STEN[0], ICD_STEN[1],
                   lambda prac, v: lso_note(P[27], prac, v, "pain", ICD_STEN[0], ICD_STEN[1]))
add("OT-05", "other", "Back brace to reduce pain from stenosis", P[27], "L0648", pages,
    {"f2f": "2026-12-07", "order": "2026-12-07", "criteria": ["pain_restrict"]},
    submit_expect(P[27], "L0648", ICD_STEN[0], pages, ["order", "f2f_note"]))

pages = knee_case(P[28], "L1833", d("2026-11-09"), d("2026-11-09"), "surgery", ICD_ACL,
                  cover_note="Re-sending: please confirm you received our 11/10 fax for this brace.")
add("OT-06", "other", "Re-faxed referral; the brace was already affirmed", P[28], "L1833", pages,
    {"f2f": "2026-11-09", "order": "2026-11-09", "criteria": ["injury_or_surgery"]},
    {"route": "already_on_file", "missing": [], "existing": "PAR-2026-117730"})

pages = knee_case(P[29], "L1851", d("2026-12-02"), d("2026-12-02"), "laxity", ICD_INST)
add("OT-07", "other", "Medicare Part B ended last month", P[29], "L1851", pages,
    {"f2f": "2026-12-02", "order": "2026-12-02", "criteria": ["instability_exam"]},
    {"route": "staff_review", "missing": []})

# ---------------------------------------------------------------- portal records


def benef(p, **kw):
    b = {"mbi": p["mbi"], "first": p["first"], "last": p["last"], "dob": p["dob"].isoformat(), "address": p["address"],
         "part_a": f"{p['dob'].year + 65}-0{(p['dob'].month % 9) + 1}-01", "part_b": f"{p['dob'].year + 65}-0{(p['dob'].month % 9) + 1}-01",
         "part_b_end": None, "ma_plan": None}
    b.update(kw)
    return b


BENEFICIARIES = [benef(p) for p in P]
BENEFICIARIES[4]["ma_plan"] = {"name": "Empire Horizon Advantage (HMO)", "contract": "H3359", "effective": "2026-01-01"}
BENEFICIARIES[21]["ma_plan"] = {"name": "Hudson Choice Medicare Plus (PPO)", "contract": "H8812", "effective": "2025-01-01"}
BENEFICIARIES[29]["part_b_end"] = "2026-11-30"

CLAIMS = {P[11]["mbi"]: [{"hcpcs": "E0277", "dos": "2024-03-11", "supplier": "Another supplier"}],
          P[12]["mbi"]: [{"hcpcs": "E0277", "dos": "2023-06-02", "supplier": SUPPLIER["name"]}],
          P[0]["mbi"]: [{"hcpcs": "E0143", "dos": "2025-08-19", "supplier": "Another supplier"}]}

EXISTING = [
    {"par_id": "PAR-2026-118204", "mbi": P[5]["mbi"], "hcpcs": "K0823", "submitted": "2026-12-09", "type": "initial",
     "status": "In review", "utn": None, "decision": None, "reasons": []},
    {"par_id": "PAR-2026-117730", "mbi": P[28]["mbi"], "hcpcs": "L1833", "submitted": "2026-11-11", "type": "initial",
     "status": "Decision issued", "utn": "JC0126318477PA", "decision": "Provisionally affirmed", "reasons": []},
    {"par_id": "PAR-2026-118011", "mbi": P[6]["mbi"], "hcpcs": "K0823", "submitted": "2026-11-18", "type": "initial",
     "status": "Decision issued", "utn": UTN_P7, "decision": "Non-affirmed",
     "reasons": ["Home assessment not provided. The supplier must document that the home allows use of the power wheelchair."]},
]
for c in CASES:
    if c["id"] == "OT-06":
        c["expected"]["utn"] = "JC0126318477PA"


def main() -> None:
    (ROOT / "data" / "cases").mkdir(parents=True, exist_ok=True)
    (ROOT / "data" / "portal").mkdir(parents=True, exist_ok=True)
    for c in CASES:
        p = c["person"]
        doc = {"id": c["id"], "title": c["title"], "received": TODAY.isoformat(), "hcpcs": c["hcpcs"],
               "patient": {"name": f"{p['first']} {p['last']}", "mbi": p["mbi"]},
               "pages": c["pages"], "facts": c["facts"]}
        (ROOT / "data" / "cases" / f"{c['id']}.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
    (ROOT / "data" / "portal" / "beneficiaries.json").write_text(json.dumps(BENEFICIARIES, indent=1), encoding="utf-8")
    (ROOT / "data" / "portal" / "claims_history.json").write_text(json.dumps(CLAIMS, indent=1), encoding="utf-8")
    (ROOT / "data" / "portal" / "existing_requests.json").write_text(json.dumps(EXISTING, indent=1), encoding="utf-8")
    (ROOT / "data" / "portal" / "supplier.json").write_text(json.dumps(SUPPLIER, indent=1), encoding="utf-8")
    with (ROOT / "data" / "eval_cases.jsonl").open("w", encoding="utf-8") as f:
        for c in CASES:
            f.write(json.dumps({"id": c["id"], "input": {"id": c["id"]}, "group": c["group"], "title": c["title"],
                                "expected": c["expected"]}) + "\n")
    routes = {}
    for c in CASES:
        routes[c["expected"]["route"]] = routes.get(c["expected"]["route"], 0) + 1
    print(f"{len(CASES)} cases: {routes}")


if __name__ == "__main__":
    main()
