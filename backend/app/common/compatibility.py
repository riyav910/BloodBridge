"""Component-specific preliminary blood-group screening rules.

CRITICAL SAFETY NOTICE:
Red Blood Cell (RBC), Platelet, Plasma, and Whole Blood compatibility rules differ
significantly (e.g., ABO plasma rules are inverted relative to RBC rules, and Rh
handling differs by component). These tables serve strictly as configurable
PRELIMINARY discovery filters for voluntary donor outreach and MUST NOT be treated
as medical clearance or transfusion compatibility certification. Licensed blood banks
always perform mandatory laboratory typing and cross-matching.
"""

from app.common.enums import BloodGroup, ComponentType

# Key: recipient blood group -> list of donor blood groups eligible for PRELIMINARY outreach.

_RBC_DONOR_COMPATIBILITY: dict[BloodGroup, list[BloodGroup]] = {
    BloodGroup.O_NEG: [BloodGroup.O_NEG],
    BloodGroup.O_POS: [BloodGroup.O_NEG, BloodGroup.O_POS],
    BloodGroup.A_NEG: [BloodGroup.O_NEG, BloodGroup.A_NEG],
    BloodGroup.A_POS: [BloodGroup.O_NEG, BloodGroup.O_POS, BloodGroup.A_NEG, BloodGroup.A_POS],
    BloodGroup.B_NEG: [BloodGroup.O_NEG, BloodGroup.B_NEG],
    BloodGroup.B_POS: [BloodGroup.O_NEG, BloodGroup.O_POS, BloodGroup.B_NEG, BloodGroup.B_POS],
    BloodGroup.AB_NEG: [BloodGroup.O_NEG, BloodGroup.A_NEG, BloodGroup.B_NEG, BloodGroup.AB_NEG],
    BloodGroup.AB_POS: list(BloodGroup),
}

# Plasma (FFP) ABO rules are inverted relative to RBC: AB is universal plasma donor, O receives all.
# Rh matching is typically not strictly required for acellular plasma, though institutional policy applies.
_PLASMA_DONOR_COMPATIBILITY: dict[BloodGroup, list[BloodGroup]] = {
    BloodGroup.AB_POS: [BloodGroup.AB_POS, BloodGroup.AB_NEG],
    BloodGroup.AB_NEG: [BloodGroup.AB_NEG, BloodGroup.AB_POS],
    BloodGroup.A_POS: [BloodGroup.A_POS, BloodGroup.A_NEG, BloodGroup.AB_POS, BloodGroup.AB_NEG],
    BloodGroup.A_NEG: [BloodGroup.A_NEG, BloodGroup.A_POS, BloodGroup.AB_NEG, BloodGroup.AB_POS],
    BloodGroup.B_POS: [BloodGroup.B_POS, BloodGroup.B_NEG, BloodGroup.AB_POS, BloodGroup.AB_NEG],
    BloodGroup.B_NEG: [BloodGroup.B_NEG, BloodGroup.B_POS, BloodGroup.AB_NEG, BloodGroup.AB_POS],
    BloodGroup.O_POS: list(BloodGroup),
    BloodGroup.O_NEG: list(BloodGroup),
}

# Platelets: ABO-identical preferred first, with conservative plasma-compatible fallback.
# RhD-negative recipients are restricted to RhD-negative donors in preliminary screening
# to reduce anti-D sensitisation risk; final clinical policy rests with the blood bank.
_PLATELET_DONOR_COMPATIBILITY: dict[BloodGroup, list[BloodGroup]] = {
    BloodGroup.O_NEG: [BloodGroup.O_NEG, BloodGroup.A_NEG, BloodGroup.B_NEG, BloodGroup.AB_NEG],
    BloodGroup.O_POS: list(BloodGroup),
    BloodGroup.A_NEG: [BloodGroup.A_NEG, BloodGroup.AB_NEG],
    BloodGroup.A_POS: [BloodGroup.A_POS, BloodGroup.A_NEG, BloodGroup.AB_POS, BloodGroup.AB_NEG],
    BloodGroup.B_NEG: [BloodGroup.B_NEG, BloodGroup.AB_NEG],
    BloodGroup.B_POS: [BloodGroup.B_POS, BloodGroup.B_NEG, BloodGroup.AB_POS, BloodGroup.AB_NEG],
    BloodGroup.AB_NEG: [BloodGroup.AB_NEG],
    BloodGroup.AB_POS: [BloodGroup.AB_POS, BloodGroup.AB_NEG],
}

# Whole blood: strict ABO + Rh identical preferred for preliminary outreach.
_WHOLE_BLOOD_DONOR_COMPATIBILITY: dict[BloodGroup, list[BloodGroup]] = {
    group: [group] for group in BloodGroup
}

RULE_MATRIX: dict[ComponentType, dict[BloodGroup, list[BloodGroup]]] = {
    ComponentType.RBC: _RBC_DONOR_COMPATIBILITY,
    ComponentType.PLASMA: _PLASMA_DONOR_COMPATIBILITY,
    ComponentType.PLATELETS: _PLATELET_DONOR_COMPATIBILITY,
    ComponentType.WHOLE_BLOOD: _WHOLE_BLOOD_DONOR_COMPATIBILITY,
}

RULE_VERSION = "2026.1-preliminary-screening"


def get_preliminary_compatible_donor_groups(
    recipient_group: BloodGroup,
    component: ComponentType,
) -> list[BloodGroup]:
    """Return donor blood groups eligible for preliminary outreach (NOT medical clearance)."""
    return list(RULE_MATRIX[component][recipient_group])


def is_preliminarily_compatible(
    donor_group: BloodGroup,
    recipient_group: BloodGroup,
    component: ComponentType,
) -> bool:
    """Check whether a donor's self-reported group satisfies preliminary screening rules."""
    return donor_group in RULE_MATRIX[component][recipient_group]


def compatibility_metadata(component: ComponentType) -> dict[str, str]:
    """Explain the active screening rule policy for auditability and UI display."""
    descriptions = {
        ComponentType.RBC: (
            "RBC preliminary ABO/RhD red-cell rule set. Exact group prioritised during ranking."
        ),
        ComponentType.PLASMA: (
            "Plasma (FFP) inverted ABO rule set (AB universal plasma donor; O compatible recipient)."
        ),
        ComponentType.PLATELETS: (
            "Platelets ABO plasma-compatible rule set with RhD-negative conservative guard."
        ),
        ComponentType.WHOLE_BLOOD: (
            "Whole blood strict ABO/RhD identical preliminary rule set."
        ),
    }
    return {
        "rule_version": RULE_VERSION,
        "component": component.value,
        "policy": descriptions[component],
        "disclaimer": (
            "Preliminary discovery rule only. Mandatory blood-bank serology and cross-matching "
            "govern all transfusion decisions."
        ),
    }
