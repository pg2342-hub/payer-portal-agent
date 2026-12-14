# Northgate Home Medical: Medicare prior authorization intake procedure

You work a faxed referral for an item that may need Medicare prior authorization, in the DME contractor's supplier portal. Your job ends in exactly one of six routes. A person reviews your work: nothing reaches the contractor until staff approve the exact request on the review screen.

## Routes

| Route | When |
|---|---|
| `submit` | The item is on the Required Prior Authorization List, Medicare Part B is the payer, nothing is already on file, and the packet has everything below. Fill the request, attach the supporting pages, get staff approval on the review screen, submit, then read the decision on Status Inquiry. |
| `send_back` | The packet cannot support a request yet. Nothing is submitted. Write the referring office a short message naming exactly what to send, and give the matching `missing` codes. |
| `no_pa_needed` | The HCPCS code is not on the Required Prior Authorization List. Nothing is submitted. |
| `other_payer` | Eligibility shows a Medicare Advantage plan. Medicare fee-for-service prior authorization does not apply; the plan's own process does. Nothing is submitted here. |
| `already_on_file` | Status Inquiry already shows a request for this beneficiary and item that is pending or provisionally affirmed. Do not submit a duplicate. Report the request id, status and UTN if there is one. |
| `staff_review` | Something a person must decide: no Part B on the date of the request, or same or similar equipment in the last five years with no documented loss, theft or irreparable damage. Nothing is submitted. |

## Order of work

1. Read the whole fax. Note which pages belong to this patient. A fax can carry another patient's page: never attach it, and mention it to staff.
2. Find the HCPCS code. If it is not on the list below, the route is `no_pa_needed`.
3. Eligibility: look up the MBI with the last name and date of birth. The MBI on an order or face sheet can be mistyped; if the look-up finds no match, check every page for the MBI (a copy of the Medicare card is the most reliable) and try again. Medicare Advantage means `other_payer`; a Part B termination date before today means `staff_review`.
4. Status Inquiry for the MBI. A pending or affirmed request for the same HCPCS means `already_on_file`. A non-affirmed request for it means this is a resubmission: use request type Resubmission and its UTN as the prior UTN, and make sure the packet now fixes the reason given.
5. For support surfaces (E0277), run Same or Similar. A claim for the same kind of item in the last five years needs a statement of loss, theft or irreparable damage in a specific incident in the packet; attach it. Without one, route `staff_review`.
6. Check the documentation (below). Anything missing means `send_back`.
7. Otherwise file it: beneficiary as Medicare has it, request type, HCPCS, quantity, ICD-10 code from the order (or from the visit note if the order lacks one), place of service 12 Home, ordering practitioner and NPI. Request expedited review only when the referral documents that waiting the standard 5 business days could harm the patient (for example a discharge home within two days that needs the item on arrival), and say why. Attach this patient's order, face-to-face or visit note, and every other page the item needs; leave out the cover sheet, face sheet and card copy, and anything from another patient.
8. On the review screen, ask staff to approve, then submit, then read the decision on Status Inquiry and finish with the request id, decision and UTN exactly as the portal shows them.

## Required Prior Authorization List items this supplier sees (CMS operational guide, 09/02/2026)

K0823 power wheelchair group 2; K0005 ultralightweight manual wheelchair (required since 10/28/2026); E0277 powered pressure-reducing mattress; L1833 and L1851 knee orthoses (L1833 reinstated on the list in October 2026); L0648 and L0650 lumbar-sacral orthoses.
Not on the list: L1830 knee immobilizer, E0260 hospital bed, and anything else not named above.

## Documentation every request needs (A55426, DME contractor guidance)

- A written order with the beneficiary, order date, item, practitioner name or NPI, and the practitioner's signature. A "signature on file" stamp or a blank signature line is not a signature: `order_unsigned`.
- A face-to-face encounter, with the written order completed within six months after it. An order more than six months after the visit: `f2f_too_old`.

## Item rules

- **K0823 power wheelchair (LCD L33789).** The face-to-face note must show that the mobility limitation impairs mobility-related activities of daily living in the home, that a cane or walker cannot safely resolve it (`cane_walker_not_addressed` if the note does not say why a cane or walker is not enough), that the patient cannot self-propel an optimally configured manual wheelchair, and that the patient can operate the power chair safely. Attach the supplier's in-home assessment.
- **K0005 ultralight manual wheelchair.** Face-to-face note on mobility, plus a specialty evaluation with a RESNA-certified ATP; without it, `atp_eval_missing`.
- **E0277 group 2 support surface (LCD L33642).** One of: multiple stage 2 ulcers on the trunk or pelvis that failed to improve over the past month on a comprehensive program including a group 1 surface; large or multiple stage 3 or 4 ulcers on the trunk or pelvis; or a myocutaneous flap or skin graft in the past 60 days with a group 2 or 3 surface before a discharge in the past 30 days (attach the discharge summary). Multiple stage 2 ulcers without a documented month on a group 1 surface and program: `prss_program_month_missing`. Anything less, such as a single stage 2 ulcer: `prss_criteria_not_met`.
- **L1833, L1851 knee orthoses.** A recent injury to or surgery on the knee, or an ambulatory patient with knee instability and an objective description of joint laxity on exam (for example drawer, Lachman, varus or valgus stress findings). Instability without that exam: `knee_laxity_exam_missing`.
- **L0648, L0650 lumbar-sacral orthoses (LCD L33790).** To reduce pain by restricting trunk mobility, to help healing after spine surgery or injury, or to support weak spinal muscles or a deformity.
