"""IRC:6-2017 cl. 211.5.1 horizontal forces at the bearings, Annex B Table B.2 factors, and the deck movement elastomeric
bearings take (cl. 211.5.1.3, 215; IRC:112-2020 6.4.2.6)."""

from types import SimpleNamespace

import pytest

from setu.irc6.bearings import (ELASTOMERIC, Bearings, deck_movement_m, elastomeric_end_force_kn, end_shear_rating_kn_per_m, fck_of,
                                fixed_and_free_forces_kn, longitudinal_forces_kn, shrinkage_strain, transverse_forces_kn)
from setu.irc6.irc_constants import THERMAL_EXPANSION_PER_C
from setu.irc6.seismic import horizontal_seismic_coefficient
from setu.irc6.temperature import effective_temperature_range
from setu.models.site import SeismicSite, TemperatureSite
from setu.postprocess.bearing_forces import bearing_seismic_coefficient

PTFE = (0.03, 0.05)


def test_ptfe_takes_whichever_coefficient_governs_each_end():
    """Fh = 111, Rg = 1500, no live load. mu 0.03: fixed max(111 - 45, 55.5 + 45) = 100.5; mu 0.05: max(111 - 75, 55.5 + 75) = 130.5.
    The free end takes the larger friction, 0.05 x 1500 = 75."""
    assert fixed_and_free_forces_kn(111.0, 1500.0, 0.0, PTFE) == pytest.approx((130.5, 75.0))


def test_a_large_applied_force_governs_through_case_i():
    """Steel rollers, Fh = 1000, Rg = 500, Rq = 100: (i) 1000 - 0.03 x 500 = 985 (live load off the span) beats (ii) 500 + 18."""
    assert fixed_and_free_forces_kn(1000.0, 500.0, 100.0, (0.03,)) == pytest.approx((985.0, 18.0))


def test_high_friction_puts_more_than_the_applied_force_on_the_fixed_end():
    """Steel on steel, Fh = 100, Rg = 1000: (ii) 50 + 400 = 450 at the fixed end, 400 at the free end."""
    assert fixed_and_free_forces_kn(-100.0, 1000.0, 0.0, (0.4,)) == pytest.approx((450.0, 400.0))


def test_uls_factors_the_applied_forces_and_takes_friction_as_thermal():
    """Braking 100, wind 40, PTFE, Rg 1000, Rq 200. Live load leading: Fh = 1.5 x 100 + 0.9 x 40 = 186, friction x 0.9:
    mu 0.03 max(186 - 27, 93 + 32.4) = 159, mu 0.05 max(186 - 45, 93 + 54) = 147, so 159; free 0.9 x 0.05 x 1200 = 54.
    Thermal leading: Fh = 115 + 36 = 151, friction x 1.5: mu 0.05 gives 75.5 + 90 = 165.5; free 1.5 x 0.05 x 1200 = 90."""
    forces = longitudinal_forces_kn(Bearings(), {"braking": 100.0, "wind": 40.0}, 1000.0, 200.0)

    assert forces["characteristic"]["braking"]["fixed"] == pytest.approx(max(100 - 30, 50 + 60))
    live = forces["ultimate"]["basic, live load leading"]
    assert (live["applied"], live["fixed"], live["free"]) == pytest.approx((186.0, 159.0, 54.0))
    thermal = forces["ultimate"]["basic, thermal leading"]
    assert (thermal["applied"], thermal["fixed"], thermal["free"]) == pytest.approx((151.0, 165.5, 90.0))
    assert "seismic" not in forces["ultimate"]


def test_seismic_combination_takes_a_fifth_of_braking_and_half_the_friction():
    """Seismic 800, braking 100: Fh = 1.5 x 800 + 0.2 x 100 = 1220; PTFE friction x 0.5 on Rg 1000: (i) 1220 - 15 = 1205."""
    seismic = longitudinal_forces_kn(Bearings(), {"braking": 100.0, "seismic": 800.0}, 1000.0, 0.0)["ultimate"]["seismic"]

    assert (seismic["applied"], seismic["fixed"], seismic["free"]) == pytest.approx((1220.0, 1205.0, 25.0))


def test_elastomeric_ends_share_the_force_and_add_the_factored_restraint():
    """cl. 211.5.1.3: 200 / 2 + 1000 kN/m x 0.01 m = 110 at each end; ULS live load leading 300 / 2 + 0.9 x 10 = 159."""
    assert elastomeric_end_force_kn(200.0, 1000.0, 0.01) == pytest.approx(110.0)
    forces = longitudinal_forces_kn(Bearings(ELASTOMERIC), {"braking": 200.0}, 900.0, 300.0, restraint_kn=10.0)
    assert forces["characteristic"]["braking"] == {"applied": 200.0, "fixed": pytest.approx(110.0), "free": pytest.approx(110.0)}
    assert forces["ultimate"]["basic, live load leading"]["fixed"] == pytest.approx(159.0)


def test_transverse_forces_go_half_to_each_end():
    forces = transverse_forces_kn({"wind": 100.0, "seismic": 300.0})

    assert forces["characteristic"]["wind"]["each_end"] == 50.0 and forces["characteristic"]["seismic"]["each_end"] == 150.0
    assert forces["ultimate"]["basic, wind leading"]["each_end"] == pytest.approx(75.0)
    assert forces["ultimate"]["seismic"]["each_end"] == pytest.approx(225.0)


def test_irc112_shrinkage_of_an_m40_slab():
    """M40, RH 50 %, h0 250 mm: autogenous 55 (Table 6.6 between M35 and M45), drying 535 - 15/25 x 115 = 466 (Table 6.8),
    k_h 0.8 (Table 6.7): 55 + 0.8 x 466 = 427.8 x 1e-6."""
    assert shrinkage_strain(40.0, 50.0, 250.0) == pytest.approx(427.8e-6)
    assert fck_of("M40") == 40.0 and fck_of(None) is None and fck_of("C40/50") is None


def test_each_elastomeric_end_moves_half_the_span_strain():
    bridge = SimpleNamespace(span_m=30.0, concrete=SimpleNamespace(grade="M40"), deck=SimpleNamespace(thickness_m=0.25))
    temperature = TemperatureSite(shade_max_c=45.0, shade_min_c=2.0)
    low, high = effective_temperature_range(45.0, 2.0)

    movement, thermal, shrinkage = deck_movement_m(bridge, temperature, 50.0)
    assert thermal == pytest.approx(15.0 * THERMAL_EXPANSION_PER_C * (high - low) / 2)
    assert shrinkage == pytest.approx(15.0 * 427.8e-6)
    assert movement == pytest.approx(thermal + shrinkage)


def test_shear_rating_of_given_and_sized_pads():
    """Given: 4 girders x 1000 kPa x 0.4 x 0.6 / 0.08 = 12000 kN/m. Sized: 1000 kN on 10 MPa is 0.1 m2, 0.035 m at 0.7 strain is
    0.05 m of rubber, 1000 x 0.1 / 0.05 = 2000 per girder; Vr l_tc = 2 x 1000 x 0.1 x 0.7 = 140."""
    given = Bearings(ELASTOMERIC, pad_length_m=0.4, pad_width_m=0.6, rubber_thickness_m=0.08)
    assert end_shear_rating_kn_per_m(given, [900.0] * 4, 0.02) == pytest.approx(12000.0)
    sized = end_shear_rating_kn_per_m(Bearings(ELASTOMERIC), [1000.0, 1000.0], 0.035)
    assert sized == pytest.approx(4000.0) and sized * 0.035 == pytest.approx(140.0)
    assert end_shear_rating_kn_per_m(Bearings(ELASTOMERIC), [1000.0], 0.0) == 0.0


def test_bearings_take_seismic_with_r_of_one():
    """Table 20: R = 1 for bearings. A computed Ah is worked out again with R = 1; an override, which includes R, is scaled back."""
    site = SeismicSite(zone="IV", soil="II", importance_factor=1.2, period_s=0.8, response_reduction=3.0)
    elastic = SeismicSite(zone="IV", soil="II", importance_factor=1.2, period_s=0.8, response_reduction=1.0)
    assert bearing_seismic_coefficient(site) == pytest.approx(horizontal_seismic_coefficient(elastic))
    overridden = SeismicSite(zone="IV", soil="II", importance_factor=1.2, period_s=0.8, response_reduction=2.0, horizontal_coefficient=0.1)
    assert bearing_seismic_coefficient(overridden) == pytest.approx(0.2)


def test_defaults_and_refusals():
    assert Bearings().kind == "PTFE on stainless steel" and Bearings().relative_humidity_pct == 50.0
    assert Bearings(ELASTOMERIC).shear_modulus_mpa == 1.0 and not Bearings(ELASTOMERIC).pad_given
    with pytest.raises(ValueError):
        Bearings("rubber on ice")
    with pytest.raises(ValueError):
        Bearings(ELASTOMERIC, pad_length_m=0.4)
