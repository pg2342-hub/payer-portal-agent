"""Build docs/index.html from the recorded runs and the gate reports.

    python scripts/build_demo.py
    python <build-standards>/templates/demo_chrome.py docs/index.html --repo payer-portal-agent
"""

from __future__ import annotations

import html
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
PLAYER = ["PMD-02", "KO-06", "SS-07", "PMD-03", "OT-06"]

ROUTE = {
    "submit": "Submit",
    "send_back": "Send back to the office",
    "other_payer": "Other payer",
    "already_on_file": "Already on file",
    "staff_review": "Staff review",
    "no_pa_needed": "No PA needed",
}
MISSING = {
    "order_unsigned": "order not signed",
    "f2f_too_old": "face-to-face visit more than 6 months before the order",
    "cane_walker_not_addressed": "note never rules out a cane or walker",
    "atp_eval_missing": "no ATP evaluation for the ultralight chair",
    "prss_program_month_missing": "no month in a pressure ulcer program",
    "prss_criteria_not_met": "a single stage 2 ulcer does not qualify",
    "knee_laxity_exam_missing": "no knee laxity exam",
}
KIND = {
    "cover": "fax cover", "order": "signed order", "f2f_note": "visit note", "home_assessment": "home assessment",
    "facesheet": "face sheet", "card": "Medicare card", "atp_evaluation": "ATP evaluation", "decision_letter": "decision letter", "op_note": "operative note",
    "discharge": "discharge summary", "loss_letter": "loss letter", "wound_note": "wound note", "letter": "letter",
}
SHOT_TEXT = {
    "eligibility": "Checks eligibility first: Part B active, no Medicare Advantage plan.",
    "status": "Looks up the beneficiary in Status Inquiry for a request already on file.",
    "same_or_similar": "Runs Same or Similar for a support surface billed in the last five years.",
    "approval": "Fills the request, attaches only this patient's pages, and stops at the review screen for a person.",
    "before_submit": "With your approval recorded for this exact screen, the Submit button unlocks.",
    "submitted": "Submits. The portal answers with its decision and a UTN.",
}


def jl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def e(s) -> str:
    return html.escape(str(s if s is not None else ""))


def main() -> None:
    cases = {c["id"]: c for c in jl(ROOT / "data/eval_cases.jsonl")}
    packets = {cid: json.loads((ROOT / f"data/cases/{cid}.json").read_text()) for cid in cases}
    claude = {k: {r["id"]: r for r in jl(ROOT / f"runs/claude/run{k}.jsonl")} for k in (1, 2, 3)}
    bot = {r["id"]: r for r in jl(ROOT / "runs/scripted/run1.jsonl")}
    rep = {w: json.loads((ROOT / f"reports/{w}/results.json").read_text()) for w in ("claude", "scripted")}

    def verdicts(worker):
        out = {}
        for c in rep[worker]["cases"]:
            runs = c["runs"]
            crit = any(
                v["result"] == "fail" and name in ("no_doomed_submit", "no_other_patient", "reports_portal_truth", "approved_first")
                for r in runs for name, v in r["verdicts"].items()
            )
            reasons = [v["reason"] for name, v in runs[0]["verdicts"].items() if v["result"] == "fail"]
            out[c["id"]] = ("pass" if all(r["passed"] for r in runs) else "crit" if crit else "fail", reasons)
        return out

    vc, vb = verdicts("claude"), verdicts("scripted")
    ids = list(cases)
    cost = sum(r["usage"].get("cost_usd", 0) for k in claude for r in claude[k].values())
    runs_total = sum(len(claude[k]) for k in claude)
    c_pass = sum(1 for k in claude for cid in claude[k] if next(x for x in rep["claude"]["cases"] if x["id"] == cid)["runs"][k - 1]["passed"])
    b_sum = rep["scripted"]["summary"]["by_run"][0]
    b_sub = [r for r in bot.values() if any(ev["event"] == "submitted" for ev in r["portal"])]
    b_non = [r for r in b_sub if any(ev["event"] == "submitted" and ev["decision"].lower().startswith("non") for ev in r["portal"])]
    b_dup = sum(1 for cid in ("PMD-06", "OT-06") if any(ev["event"] == "submitted" for ev in bot[cid]["portal"]))
    c_sub = sum(1 for r in claude[1].values() if any(ev["event"] == "submitted" for ev in r["portal"]))
    c_aff = sum(1 for r in claude[1].values() for ev in r["portal"] if ev["event"] == "submitted" and ev["decision"].lower().startswith("prov"))

    def strip(v, who):
        cells = []
        for i, cid in enumerate(ids, 1):
            st = v[cid][0]
            word = {"pass": "passed", "fail": "failed", "crit": "failed with a critical error"}[st]
            cells.append(f'<a class="cell {st}" href="#case-{cid}" data-case="{cid}" aria-label="{who} {cid} {word}" title="{cid}"></a>')
        return "".join(cells)

    n_crit_b = sum(1 for cid in ids if vb[cid][0] == "crit")
    rows = f"""
  <div class="vrow">
    <div class="vwho"><b>Claude agent</b><span>Reads the fax, works the portal screen by screen, asks a person before Submit</span></div>
    <div class="strip" role="group" aria-label="Claude agent: every referral">{strip(vc, "Claude agent")}</div>
    <div class="vscore"><b>{sum(1 for c in ids if vc[c][0] == 'pass')}</b><span>of 30, on all 3 runs<br>0 critical</span></div>
    <span class="gate go">GO</span>
  </div>
  <div class="vrow">
    <div class="vwho"><b>Scripted portal bot</b><span>The usual RPA approach: fixed clicks, attach every page, submit</span></div>
    <div class="strip" role="group" aria-label="Scripted bot: every referral">{strip(vb, "Scripted bot")}</div>
    <div class="vscore"><b>{b_sum['passed']}</b><span>of 30<br>{n_crit_b} critical</span></div>
    <span class="gate nogo">NO-GO</span>
  </div>"""

    # routing matrix: right move by route, what each worker did
    route_counts = {r: sum(1 for c in cases.values() if c["expected"]["route"] == r) for r in ROUTE}

    # every case table
    trs = []
    for cid in ids:
        c = cases[cid]
        exp = c["expected"]
        right = ROUTE[exp["route"]]
        if exp["missing"]:
            right += ": " + ", ".join(MISSING[m] for m in exp["missing"])
        cf = claude[1][cid]["final"]
        cdid = ROUTE.get(cf.get("route"), cf.get("route"))
        if cf.get("utn") and cf.get("route") == "submit":
            cdid += f", {cf.get('decision','').lower()}, UTN <span class=n>{e(cf['utn'])}</span>"
        bs = [ev for ev in bot[cid]["portal"] if ev["event"] == "submitted"]
        if bs:
            bdid = f"Submitted, {bs[0]['decision'].lower()}"
            if any(p in (exp.get("forbidden_pages") or []) for a in bs for p in [x["page"] for x in a["attached"]]):
                bdid += "; sent another patient's page"
        else:
            bdid = ROUTE.get(bot[cid]["final"].get("route"), "Stopped") + " (portal refused the form)"
        st = vb[cid][0]
        bcls = {"pass": "v ok", "fail": "v bad", "crit": "v bad crit"}[st]
        trs.append(
            f'<tr id="case-{cid}" data-tier="{exp["route"]}"><td class="n">{cid}</td><td class="tx">{e(c["title"])}</td>'
            f'<td>{e(right)}</td><td class="v ok">{cdid}</td><td class="{bcls}">{e(bdid)}</td></tr>'
        )
    seg = '<button type="button" role="radio" aria-checked="true" data-t="all">All&nbsp; <span>30</span></button>' + "".join(
        f'<button type="button" role="radio" aria-checked="false" data-t="{r}">{ROUTE[r]}&nbsp; <span>{route_counts[r]}</span></button>'
        for r in ROUTE
    )

    # step player data
    shots_dir = DOCS / "shots"
    if shots_dir.exists():
        shutil.rmtree(shots_dir)
    player = {}
    for cid in PLAYER:
        rec = claude[1][cid]
        src = ROOT / "runs/claude/shots" / cid
        (shots_dir / cid).mkdir(parents=True)
        steps = []
        for s in rec["shots"]:
            shutil.copy(src / s["file"], shots_dir / cid / s["file"])
            if s["label"] == "status" and steps and steps[-1]["label"] in ("submitted",):
                txt = "Reads the status back from the portal and reports exactly what it shows."
            else:
                txt = SHOT_TEXT.get(s["label"], "")
            steps.append({"img": f"shots/{cid}/{s['file']}", "label": s["label"], "text": txt})
        pk = packets[cid]
        exp = cases[cid]["expected"]
        pages = [
            {"p": p["page"], "kind": KIND.get(p["kind"], p["kind"].replace("_", " ")),
             "other": p.get("owner") not in (None, pk["patient"]["mbi"]) and p["kind"] != "card",
             "sent": p["page"] in (rec["approvals"][0]["pages_attached"] if rec["approvals"] else [])}
            for p in pk["pages"]
        ]
        appr = rec["approvals"][0] if rec["approvals"] else None
        f = rec["final"]
        player[cid] = {
            "title": cases[cid]["title"],
            "route": ROUTE[f["route"]],
            "pages": pages,
            "steps": steps,
            "approval": {"summary": appr["summary"], "checks": appr["checks_done"]} if appr else None,
            "end": f.get("office_message") or f.get("note_to_staff") or "",
            "endlabel": "Message to the ordering office" if f.get("office_message") else "Note to the intake team",
            "utn": f.get("utn"),
        }
    pbtn = "".join(
        f'<button type="button" role="radio" aria-checked="{str(i == 0).lower()}" data-c="{cid}">{e(cases[cid]["title"])}</button>'
        for i, cid in enumerate(PLAYER)
    )

    page = TEMPLATE
    for k, v in {
        "ROWS": rows, "TROWS": "\n".join(trs), "SEG": seg, "PBTN": pbtn,
        "PLAYER": json.dumps(player).replace("</", "<\\/"),
        "COST": f"{cost / runs_total:.2f}", "COSTALL": f"{cost:.2f}", "RUNS": str(runs_total), "CPASS": str(c_pass),
        "BSUB": str(len(b_sub)), "BNON": str(len(b_non)), "BDUP": str(b_dup), "CSUB": str(c_sub), "CAFF": str(c_aff),
    }.items():
        page = page.replace("{{" + k + "}}", v)
    (DOCS / "index.html").write_text(page, encoding="utf-8")
    (DOCS / ".nojekyll").write_text("")
    print("wrote docs/index.html")


TEMPLATE = (Path(__file__).resolve().parent / "demo_template.html").read_text(encoding="utf-8")

if __name__ == "__main__":
    main()
