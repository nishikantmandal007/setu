"""IRC:6-2017 cl. 211.5.1: longitudinal forces at the fixed and free bearings of a simply supported span on stiff supports."""

import pytest

from setu.irc6.bearings import ELASTOMERIC, Bearings, bearing_forces_kn, elastomeric_end_force_kn, fixed_and_free_forces_kn


def test_ptfe_takes_whichever_coefficient_governs_each_end():
    """Fh = 111, Rg = 1500, no live load. mu 0.03: fixed max(111 - 45, 55.5 + 45) = 100.5; mu 0.05: max(111 - 75, 55.5 + 75) = 130.5.
    The free end takes the larger friction, 0.05 x 1500 = 75."""
    fixed, free = fixed_and_free_forces_kn(111.0, 1500.0, 0.0, (0.03, 0.05))

    assert fixed == pytest.approx(130.5)
    assert free == pytest.approx(75.0)


def test_a_large_applied_force_governs_through_case_i():
    """Steel rollers, Fh = 1000, Rg = 500, Rq = 100: (i) 1000 - 0.03 x 500 = 985 (live load off the span) beats (ii) 500 + 18."""
    fixed, free = fixed_and_free_forces_kn(1000.0, 500.0, 100.0, (0.03,))

    assert fixed == pytest.approx(985.0)
    assert free == pytest.approx(0.03 * 600.0)


def test_high_friction_puts_more_than_the_applied_force_on_the_fixed_end():
    """Steel on steel, Fh = 100, Rg = 1000: (ii) 50 + 400 = 450 at the fixed end, 400 at the free end."""
    fixed, free = fixed_and_free_forces_kn(-100.0, 1000.0, 0.0, (0.4,))

    assert fixed == pytest.approx(450.0)
    assert free == pytest.approx(400.0)


def test_elastomeric_bearings_share_the_force_and_add_their_shear():
    """cl. 211.5.1.3: 200 / 2 + 1000 kN/m x 0.01 m = 110 at each end."""
    assert elastomeric_end_force_kn(200.0, 1000.0, 0.01) == pytest.approx(110.0)
    forces = bearing_forces_kn(Bearings(ELASTOMERIC, shear_rating_kn_per_m=1000.0, movement_m=0.01), {"braking": 200.0}, 900.0, 300.0)
    assert forces["braking"] == {"applied": 200.0, "fixed": pytest.approx(110.0), "free": pytest.approx(110.0)}


def test_the_default_is_ptfe_and_unknown_bearings_are_refused():
    assert Bearings().kind == "PTFE on stainless steel"
    with pytest.raises(ValueError):
        Bearings("rubber on ice")
    with pytest.raises(ValueError):
        Bearings(ELASTOMERIC, shear_rating_kn_per_m=1000.0)
