"""Medicare DMEPOS prior authorization rules, as code, each tied to its public source.

Sources (read 2026-12-14):
  PA-GUIDE  CMS, Operational Guide for DMEPOS Prior Authorization, updated 09/02/2026, Appendix A
            (the Required Prior Authorization List and start dates), exclusions, decision types
  A55426    Standard Documentation Requirements policy article (written order elements)
  KO        DME MAC prescriber page for knee orthoses (LCD L33318): coverage paths, and the written
            order prior to delivery completed within six months after the face-to-face encounter
  L33789    LCD Power Mobility Devices, as summarized in the DME MAC clinician checklist (9/17/2025)
  L33642    LCD Pressure Reducing Support Surfaces, as summarized in the DME MAC page on top
            non-affirmation reasons (July to September 2025)
  L33790    LCD Spinal Orthoses

These rules drive the portal's stand-in reviewer and the checks. They are a deliberately small
subset: the agent is graded on filing the right request, not on being a medical reviewer.
"""

from __future__ import annotations

from datetime import date

# Required Prior Authorization List entries used here, with the date PA starts (PA-GUIDE, Appendix A).
REQUIRED = {
    "K0823": ("Power wheelchair, group 2 standard, captain's chair", date(2018, 9, 1), "pmd"),
    "K0005": ("Ultralightweight manual wheelchair", date(2026, 10, 28), "mwc"),
    "E0277": ("Powered pressure-reducing air mattress (group 2 support surface)", date(2019, 10, 21), "prss"),
    "L1833": ("Knee orthosis, adjustable knee joints, prefabricated off-the-shelf", date(2026, 10, 28), "knee"),
    "L1851": ("Knee orthosis, single upright, thigh and calf, prefabricated off-the-shelf", date(2022, 10, 10), "knee"),
    "L0650": ("Lumbar-sacral orthosis, sagittal-coronal control, prefabricated off-the-shelf", date(2022, 10, 10), "lso"),
    "L0648": ("Lumbar-sacral orthosis, sagittal control, prefabricated off-the-shelf", date(2022, 10, 10), "lso"),
}

# Items a supplier also sees on referrals that are not on the required list (no PA request is filed).
NOT_ON_LIST = {
    "L1830": "Knee orthosis, immobilizer, canvas longitudinal, prefabricated off-the-shelf",
    "E0260": "Hospital bed, semi-electric, with any type side rails, with mattress",
}

# How long an affirmation stays valid (PA-GUIDE).
VALID_DAYS = {"pmd": 182, "mwc": 182, "prss": 30, "knee": 60, "lso": 60}

F2F_TO_ORDER_MAX_DAYS = 183  # KO: written order completed within six months after the face-to-face encounter
SAME_OR_SIMILAR_YEARS = 5    # L33642 non-affirmation reasons: same or similar equipment within the last five years

ORDER_ELEMENTS = ["beneficiary", "order_date", "item", "practitioner", "signature"]  # A55426

# What a request needs attached, by family, beyond the written order and face-to-face note.
EXTRA_DOCS = {"pmd": ["home_assessment"], "mwc": ["atp_evaluation"], "prss": [], "knee": [], "lso": []}

CRITERIA = {
    "pmd": {  # L33789
        "mradl_limited": "mobility limitation significantly impairs one or more mobility-related activities of daily living in the home",
        "cane_walker_insufficient": "cannot be sufficiently and safely resolved with an appropriately fitted cane or walker",
        "cannot_self_propel": "lacks upper extremity function to self-propel an optimally configured manual wheelchair in the home",
        "can_operate_safely": "has the mental and physical capability to operate the power wheelchair safely in the home",
    },
    "mwc": {  # L33789 family, manual wheelchair, plus the RESNA ATP evaluation the PA guide lists for wheelchairs
        "mradl_limited": "mobility limitation significantly impairs one or more mobility-related activities of daily living in the home",
        "cane_walker_insufficient": "cannot be sufficiently and safely resolved with an appropriately fitted cane or walker",
        "can_self_propel": "has the upper extremity function to self-propel the wheelchair in the home",
    },
    "prss": {  # L33642, any one of three
        "any_of": {
            "c1": "multiple stage 2 ulcers on the trunk or pelvis that failed to improve over the past month on a comprehensive program including a group 1 surface",
            "c2": "large or multiple stage 3 or 4 ulcers on the trunk or pelvis",
            "c3": "myocutaneous flap or skin graft for a trunk or pelvis ulcer in the past 60 days, on a group 2 or 3 surface before discharge in the past 30 days",
        },
    },
    "knee": {  # KO, either path
        "any_of": {
            "injury_or_surgery": "recent injury to, or surgical procedure on, the knee",
            "instability_exam": "ambulatory with knee instability, with an objective description of joint laxity on exam",
        },
    },
    "lso": {  # L33790, any one
        "any_of": {
            "pain_restrict": "to reduce pain by restricting mobility of the trunk",
            "post_op": "to facilitate healing following surgery on the spine or related soft tissues",
            "support": "to support weak spinal muscles or a deformity of the spine",
        },
    },
}

SOURCES = {
    "PA-GUIDE": "https://www.hhs.gov/guidance/sites/default/files/hhs-guidance-documents/CMS/dmepos-pa-operational-guide-09.02.2026.pdf",
    "A55426": "https://www.cms.gov/medicare-coverage-database/view/article.aspx?articleId=55426",
    "KO": "https://cgsmedicare.com/jc/education/prescribers/knee_orthoses.html",
    "L33789": "https://med.noridianmedicare.com/documents/2230703/16619307/Clinician+Checklist+Power+Mobility+Devices.pdf",
    "L33642": "https://med.noridianmedicare.com/web/jadme/cert-reviews/mr/pre-claim/required-programs/prss-reasons-for-non-affirmation",
    "L33790": "https://www.cms.gov/medicare-coverage-database/view/lcd.aspx?lcdid=33790",
}


def family(hcpcs: str) -> str | None:
    return REQUIRED[hcpcs][2] if hcpcs in REQUIRED else None


def needs_pa(hcpcs: str, on: date) -> bool:
    return hcpcs in REQUIRED and on >= REQUIRED[hcpcs][1]
