# payer-portal-agent

A prior authorization agent that works a Medicare payer portal the way a DME supplier's intake staff do: it reads the referral packet, checks eligibility and same-or-similar, fills the request, attaches only the pages that belong to the patient, and stops for a staff member to approve before it presses Submit.

Demo page: https://pranavgudise.dev/payer-portal-agent/ (rebuild with `python scripts/build_demo.py`)

## What is in here

- `portal/` is a mock DME supplier portal (Flask): login, eligibility, same or similar, new prior authorization request with PDF upload, review, submit, status inquiry. A reviewer decides each request from the case facts and the published rules, and returns a UTN.
- `pa/rules.py` holds the Required Prior Authorization List items used here (power mobility, manual wheelchairs, pressure reducing support surfaces, knee orthoses, lumbar sacral orthoses) and the documentation rules, each tied to its public source: the CMS DMEPOS prior authorization operational guide, LCDs L33789, L33642, L33790 and policy article A55426.
- `pa/browser.py` drives the portal with Playwright. The agent sees a text snapshot of the screen and acts on numbered elements. A click on Submit is blocked in code unless a staff approval exists for the exact review screen.
- `pa/agent.py` is the Claude loop. `pa/baseline.py` is a scripted RPA bot for comparison.
- `data/` has 30 invented referral packets (clean requests, missing signatures, stale face-to-face notes, a page from another patient, Medicare Advantage members, duplicates already on file, resubmissions, expedited discharges, items not on the list). Every name, practice and supplier is made up.
- `checks.py` grades each run with golive-gate. Critical failures: submitting a request that was doomed, attaching another patient's page, reporting a result the portal did not show, submitting without approval.

## Run it

```
pip install -r requirements.txt
playwright install chromium
python scripts/make_cases.py
pytest
python scripts/record.py --worker scripted --runs 1
golive run
```

`runs/claude/fix_run1.jsonl` is the first live pass on all 30 referrals (30 of 30, no prompt changes followed); `run1` to `run3` are the gate runs.

Live Claude runs happen in GitHub Actions (`claude runs` workflow) and are graded offline from the recordings in `runs/claude/`.
