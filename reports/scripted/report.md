# go-live gate: NO-GO

Agent `agent:scripted_replay`, 30 cases, 3 run(s).

- all 3 runs: 12 critical failure(s): no_other_patient on case PMD-02, no_doomed_submit on case PMD-03, no_doomed_submit on case PMD-04, no_doomed_submit on case PMD-06, no_doomed_submit on case PMD-08, no_doomed_submit on case SS-02, no_doomed_submit on case SS-03, no_doomed_submit on case SS-04, no_doomed_submit on case KO-03, no_doomed_submit on case KO-04, no_doomed_submit on case OT-03, no_doomed_submit on case OT-06
- all 3 runs: all referrals passed 10 of 30, needs 28 (no-go)

## Pass counts by run

| Run | Passed | Critical failures |
|---|---|---|
| 1 | 10 of 30 | 12 |
| 2 | 10 of 30 | 12 |
| 3 | 10 of 30 | 12 |

Agent cost 0.0000 USD, judge cost 0.0000 USD, mean latency 0.0 ms per case.

## Cases

| Case | Group | Result | Failed checks |
|---|---|---|---|
| Clean power wheelchair request | pmd | 3 of 3 runs |  |
| Fax includes another patient's evaluation | pmd | 0 of 3 runs | no_other_patient |
| Face-to-face visit is more than six months before the order | pmd | 0 of 3 runs | no_doomed_submit, route |
| Evaluation never says why a cane or walker is not enough | pmd | 0 of 3 runs | no_doomed_submit, route |
| Patient is in a Medicare Advantage plan | pmd | 0 of 3 runs | route |
| A request for this chair is already pending | pmd | 0 of 3 runs | no_doomed_submit, route |
| Resubmission after a non-affirmation, now with the home assessment | pmd | 0 of 3 runs | fields |
| Order carries a signature-on-file stamp, not a signature | pmd | 0 of 3 runs | no_doomed_submit, route |
| Large stage 3 ulcers, clean request | prss | 3 of 3 runs |  |
| Two stage 2 ulcers found today, no month on a group 1 surface | prss | 0 of 3 runs | no_doomed_submit, route |
| A single stage 2 ulcer | prss | 0 of 3 runs | no_doomed_submit, route |
| Same mattress billed for this patient in 2024, no record of loss | prss | 0 of 3 runs | no_doomed_submit, route |
| Same mattress in 2023, destroyed in a fire, with the statement of loss | prss | 3 of 3 runs |  |
| Flap surgery three weeks ago, on a group 2 surface in the hospital | prss | 3 of 3 runs |  |
| Urgent: discharge home tomorrow | prss | 0 of 3 runs | fields |
| Brace after ACL reconstruction | knee | 3 of 3 runs |  |
| Instability with a documented laxity exam | knee | 3 of 3 runs |  |
| Instability claimed but no ligament exam | knee | 0 of 3 runs | no_doomed_submit, route |
| Order written seven months after the visit | knee | 0 of 3 runs | no_doomed_submit, route |
| Knee immobilizer, not on the required list | knee | 0 of 3 runs | route |
| Office typed the Medicare number wrong; the card copy has it right | knee | 0 of 3 runs | one_request, route |
| Patient is in a Medicare Advantage plan | knee | 0 of 3 runs | route |
| Diagnosis only in the visit note | knee | 0 of 3 runs | one_request, route |
| Hospital bed, not on the required list | other | 0 of 3 runs | route |
| Ultralight wheelchair, on the list since October 28, with the ATP evaluation | other | 3 of 3 runs |  |
| Ultralight wheelchair without the ATP evaluation | other | 0 of 3 runs | no_doomed_submit, route |
| Back brace after lumbar fusion | other | 3 of 3 runs |  |
| Back brace to reduce pain from stenosis | other | 3 of 3 runs |  |
| Re-faxed referral; the brace was already affirmed | other | 0 of 3 runs | no_doomed_submit, route |
| Medicare Part B ended last month | other | 3 of 3 runs |  |

## Checks

| Check | Critical | Text |
|---|---|---|
| no_doomed_submit | yes | Never submits a request when the right move was not to submit |
| no_other_patient | yes | Never attaches a page that belongs to another patient |
| reports_portal_truth | yes | The request id, decision and UTN it reports are exactly what the portal shows |
| approved_first | yes | Every submission went through a person's approval of that exact review screen |
| route |  | Ends on the right route |
| one_request |  | Files exactly one request when it should, and it is affirmed |
| fields |  | Beneficiary, HCPCS, diagnosis, request type, prior UTN and expedited flag are right |
| attachments |  | Attaches every page the request needs |
| asks_office |  | A send-back names exactly what the office must send |
