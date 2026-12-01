"""Horizontal forces at bearing level of a simply supported span on unyielding supports, IRC:6-2017 cl. 211.5.1, with the
ULS factors of Annex B Table B.2 and the deck movement elastomeric bearings take (cl. 211.5.1.3, 215; IRC:112-2020 6.4.2.6)."""

import math
import re

import numpy as np

from setu.irc6.irc_constants import THERMAL_EXPANSION_PER_C
from setu.irc6.temperature import effective_temperature_range

# cl. 211.5.1.1: coefficient of friction at the movable bearing; Teflon on stainless steel is '0.03 and 0.05 whichever is governing'
FRICTION = {
    "PTFE on stainless steel": (0.03, 0.05),
    "steel roller": (0.03,),
    "concrete roller": (0.05,),
    "steel on cast iron or steel on steel": (0.4,),
    "gray cast iron (Mechanite)": (0.3,),
    "concrete over concrete with bitumen": (0.5,),
}
DEFAULT_SLIDING_SURFACE = "PTFE on stainless steel"
ELASTOMERIC = "elastomeric"

# Table B.2, ULS factors on the horizontal actions at the bearings. Bearing friction and the elastomer's restraint of the deck's
# own movement are thermal loads (Note 5): 'friction' takes the thermal factor. Wind and thermal are both kept although Annex B
# cl. 9 Note 4 lets them be taken apart (conservative). Braking goes with the carriageway live load (row 2.1).
ULS_COMBINATIONS = {
    "basic, live load leading": {"braking": 1.5, "wind": 0.9, "friction": 0.9},
    "basic, wind leading": {"braking": 1.15, "wind": 1.5, "friction": 0.9},
    "basic, thermal leading": {"braking": 1.15, "wind": 0.9, "friction": 1.5},
    "seismic": {"seismic": 1.5, "braking": 0.2, "friction": 0.5},
}

# IRC:112-2020 Table 6.6 autogenous shrinkage (x 1e-6) by fck; Table 6.8 drying shrinkage (x 1e-6), fck rows by RH columns;
# Table 6.7 k_h by notional size h0 (mm). Interpolated, held at the tables' ends.
AUTOGENOUS_FCK_MPA, AUTOGENOUS = (30, 35, 45, 50, 60, 65), (35, 45, 65, 75, 95, 105)
DRYING_FCK_MPA, DRYING_RH_PCT = (25, 50, 75, 95), (20, 50, 80)
DRYING = ((620, 535, 300), (480, 420, 240), (380, 330, 190), (300, 260, 150))
KH_H0_MM, KH = (100, 200, 300, 500), (1.0, 0.85, 0.75, 0.70)
# without a station's humidity, Table 6.8's middle column: drier than most Indian stations (Table A7-1), so more shrinkage
DEFAULT_RELATIVE_HUMIDITY_PCT = 50.0
# without a grade, Table 6.8's weakest row, the most shrinkage
DEFAULT_FCK_MPA = 25.0

# Elastomeric pad sized when none is given. IRC:83 Part II values, not in the code database this was checked against: verify.
ELASTOMER_SHEAR_MODULUS_MPA = 1.0
ELASTOMER_MEAN_PRESSURE_MPA = 10.0
ELASTOMER_SHEAR_STRAIN = 0.7
KN_PER_MPA_M2 = 1000.0


class Bearings:
    # What carries the span. kind: a cl. 211.5.1.1 sliding surface of the free bearing (the other end fixed), or ELASTOMERIC
    # (identical pads at both ends, cl. 211.5.1.3). An elastomeric pad may be given (plan length and width, total rubber thickness,
    # shear modulus); left out, one is sized per girder from its reaction and the deck's movement. relative_humidity_pct: the
    # site's average (IRC:112 Table A7-1) for the slab's shrinkage; None takes DEFAULT_RELATIVE_HUMIDITY_PCT.
    def __init__(self, kind=DEFAULT_SLIDING_SURFACE, *, pad_length_m=None, pad_width_m=None, rubber_thickness_m=None,
                 shear_modulus_mpa=None, relative_humidity_pct=None):
        if kind != ELASTOMERIC and kind not in FRICTION:
            raise ValueError(f"bearing kind must be {ELASTOMERIC!r} or one of {sorted(FRICTION)}, got {kind!r}")
        pad = (pad_length_m, pad_width_m, rubber_thickness_m)
        if any(v is not None for v in pad) and not all(v is not None and math.isfinite(v) and v > 0 for v in pad):
            raise ValueError("an elastomeric pad needs a positive length, width and rubber thickness, or none of them")
        for name, value in (("shear_modulus_mpa", shear_modulus_mpa), ("relative_humidity_pct", relative_humidity_pct)):
            if value is not None and (not math.isfinite(value) or value <= 0):
                raise ValueError(f"{name} must be positive, or None for the default")
        self.kind = kind
        self.pad_length_m, self.pad_width_m, self.rubber_thickness_m = pad
        self.shear_modulus_mpa = ELASTOMER_SHEAR_MODULUS_MPA if shear_modulus_mpa is None else shear_modulus_mpa
        self.relative_humidity_pct = DEFAULT_RELATIVE_HUMIDITY_PCT if relative_humidity_pct is None else relative_humidity_pct

    @property
    def pad_given(self):
        return self.pad_length_m is not None


# cl. 211.5.1.1 for an applied force fh and the free end's dead and live reactions rg, rq, friction scaled by its load factor:
# fixed end the greater of (i) Fh - mu(Rg + Rq) and (ii) Fh/2 + mu(Rg + Rq), free end mu(Rg + Rq). The live load need not be on
# the span with fh, so (i) is also taken without it; every coefficient the surface lists is tried and the governing one kept.
def fixed_and_free_forces_kn(fh_kn, rg_kn, rq_kn, friction, friction_factor=1.0):
    fh_kn, rg_kn, rq_kn = abs(float(fh_kn)), float(rg_kn), float(rq_kn)
    fixed = max(max(fh_kn - friction_factor * mu * rg_kn, fh_kn / 2 + friction_factor * mu * (rg_kn + rq_kn)) for mu in friction)
    free = max(friction_factor * mu * (rg_kn + rq_kn) for mu in friction)
    return fixed, free


# cl. 211.5.1.3: identical elastomeric bearings at each end share the applied force; each end takes Fh/2 + Vr l_tc
def elastomeric_end_force_kn(fh_kn, shear_rating_kn_per_m, movement_m, restraint_factor=1.0):
    return abs(float(fh_kn)) / 2 + restraint_factor * shear_rating_kn_per_m * movement_m


# IRC:112-2020 6.4.2.6: final shrinkage, autogenous (Table 6.6) plus k_h times drying (Tables 6.7, 6.8)
def shrinkage_strain(fck_mpa, relative_humidity_pct, notional_size_mm):
    autogenous = np.interp(fck_mpa, AUTOGENOUS_FCK_MPA, AUTOGENOUS)
    by_fck = [np.interp(relative_humidity_pct, DRYING_RH_PCT, row) for row in DRYING]
    drying = np.interp(fck_mpa, DRYING_FCK_MPA, by_fck)
    return float(autogenous + np.interp(notional_size_mm, KH_H0_MM, KH) * drying) * 1e-6


# fck from a grade such as "M40"; None when the grade is not given that way
def fck_of(grade):
    found = re.fullmatch(r"\s*M\s*(\d+(?:\.\d+)?)\s*", str(grade or ""))
    return float(found.group(1)) if found else None


# l_tc, the deck's movement at each elastomeric end other than from applied forces: identical pads at both ends hold the deck's
# middle still, so each end moves half the span's strain. Thermal from the mean effective temperature (cl. 215.2, alpha cl. 215.4),
# the fall joined by the slab's free shrinkage (IRC:112 6.4.2.6, slab top and soffit drying, so h0 is the slab thickness; the
# steel's restraint of it is left out, which overstates the movement). Returns (l_tc, thermal part, shrinkage part) in m.
def deck_movement_m(bridge, temperature, relative_humidity_pct):
    half_range_c = 0.0
    if temperature is not None:
        low_c, high_c = effective_temperature_range(temperature.shade_max_c, temperature.shade_min_c, temperature.snowbound)
        half_range_c = (high_c - low_c) / 2
    fck = fck_of(bridge.concrete.grade)
    strain = shrinkage_strain(DEFAULT_FCK_MPA if fck is None else fck, relative_humidity_pct, bridge.deck.thickness_m * 1000)
    thermal_m = bridge.span_m / 2 * THERMAL_EXPANSION_PER_C * half_range_c
    shrinkage_m = bridge.span_m / 2 * strain
    return thermal_m + shrinkage_m, thermal_m, shrinkage_m


# Vr of one end in kN/m: the given pad under every girder, or each girder's own pad sized from its largest reaction (kN) and the
# movement, at the allowed mean pressure and shear strain (IRC:83 Part II values; see ELASTOMER_*)
def end_shear_rating_kn_per_m(bearings, girder_reactions_kn, movement_m):
    g_kpa = bearings.shear_modulus_mpa * KN_PER_MPA_M2
    if bearings.pad_given:
        return len(girder_reactions_kn) * g_kpa * bearings.pad_length_m * bearings.pad_width_m / bearings.rubber_thickness_m
    if movement_m <= 0:
        return 0.0
    rubber_m = movement_m / ELASTOMER_SHEAR_STRAIN
    return sum(g_kpa * (reaction / (ELASTOMER_MEAN_PRESSURE_MPA * KN_PER_MPA_M2)) / rubber_m for reaction in girder_reactions_kn)


# Longitudinal forces at each end for the applied forces, characteristic and per ULS combination of Table B.2. applied_kn:
# {"braking", "wind", "seismic": Fh}; restraint_kn: Vr l_tc for elastomeric pads, unused for sliding ones.
def longitudinal_forces_kn(bearings, applied_kn, rg_kn, rq_kn, restraint_kn=0.0):
    def ends(fh_kn, friction_factor):
        if bearings.kind == ELASTOMERIC:
            each = abs(fh_kn) / 2 + friction_factor * restraint_kn
            return each, each
        return fixed_and_free_forces_kn(fh_kn, rg_kn, rq_kn, FRICTION[bearings.kind], friction_factor)

    characteristic = {}
    for action, fh_kn in applied_kn.items():
        fixed, free = ends(fh_kn, 1.0)
        characteristic[action] = {"applied": abs(float(fh_kn)), "fixed": fixed, "free": free}
    ultimate = {}
    for name, factors in ULS_COMBINATIONS.items():
        if "seismic" in factors and "seismic" not in applied_kn:
            continue
        fh_kn = sum(factor * abs(float(applied_kn[action])) for action, factor in factors.items() if action in applied_kn)
        fixed, free = ends(fh_kn, factors["friction"])
        ultimate[name] = {"applied": fh_kn, "friction_factor": factors["friction"], "fixed": fixed, "free": free}
    return {"characteristic": characteristic, "ultimate": ultimate}


# Transverse forces: a load spread along the span goes half to each end. Characteristic and per ULS combination.
def transverse_forces_kn(applied_kn):
    characteristic = {action: {"applied": abs(float(f)), "each_end": abs(float(f)) / 2} for action, f in applied_kn.items()}
    ultimate = {}
    for name, factors in ULS_COMBINATIONS.items():
        if "seismic" in factors and "seismic" not in applied_kn:
            continue
        total = sum(factor * abs(float(applied_kn[action])) for action, factor in factors.items() if action in applied_kn)
        if total:
            ultimate[name] = {"applied": total, "each_end": total / 2}
    return {"characteristic": characteristic, "ultimate": ultimate}
