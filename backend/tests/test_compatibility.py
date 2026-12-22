"""Tests for component-specific preliminary compatibility rules."""

from app.common.compatibility import (
    get_preliminary_compatible_donor_groups,
    is_preliminarily_compatible,
)
from app.common.enums import BloodGroup, ComponentType


def test_rbc_o_negative_is_strict() -> None:
    assert get_preliminary_compatible_donor_groups(BloodGroup.O_NEG, ComponentType.RBC) == [
        BloodGroup.O_NEG
    ]
    assert not is_preliminarily_compatible(BloodGroup.O_POS, BloodGroup.O_NEG, ComponentType.RBC)
    assert is_preliminarily_compatible(BloodGroup.O_NEG, BloodGroup.AB_POS, ComponentType.RBC)


def test_plasma_abo_rules_are_inverted_relative_to_rbc() -> None:
    # AB donor is universal plasma donor, NOT O donor
    assert is_preliminarily_compatible(BloodGroup.AB_POS, BloodGroup.O_POS, ComponentType.PLASMA)
    assert is_preliminarily_compatible(BloodGroup.AB_NEG, BloodGroup.O_NEG, ComponentType.PLASMA)
    assert not is_preliminarily_compatible(BloodGroup.O_NEG, BloodGroup.AB_POS, ComponentType.PLASMA)


def test_platelets_rh_negative_guard() -> None:
    compat = get_preliminary_compatible_donor_groups(BloodGroup.A_NEG, ComponentType.PLATELETS)
    assert BloodGroup.A_NEG in compat
    assert BloodGroup.AB_NEG in compat
    assert BloodGroup.A_POS not in compat


def test_whole_blood_is_strict_identical() -> None:
    for group in BloodGroup:
        assert get_preliminary_compatible_donor_groups(group, ComponentType.WHOLE_BLOOD) == [group]
