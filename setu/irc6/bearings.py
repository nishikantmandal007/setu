"""Horizontal forces at bearing level along the span, IRC:6-2017 cl. 211.5.1 (simply supported spans on unyielding supports)."""

import math

# cl. 211.5.1.1: coefficient of friction at the movable bearing; Teflon on stainless steel is '0.03 and 0.05 whichever is governing'
FRICTION = {
    "steel roller": (0.03,),
    "concrete roller": (0.05,),
    "steel on cast iron or steel on steel": (0.4,),
    "gray cast iron (Mechanite)": (0.3,),
    "concrete over concrete with bitumen": (0.5,),
    "PTFE on stainless steel": (0.03, 0.05),
}
DEFAULT_SLIDING_SURFACE = "PTFE on stainless steel"
ELASTOMERIC = "elastomeric"


class Bearings:
    # what carries the span: a fixed and a free bearing whose free one moves on a cl. 211.5.1.1 surface, or identical elastomeric
    # bearings at each end (cl. 211.5.1.3) with their shear rating Vr (kN/m) and the deck's movement above them other than from
    # the applied forces, l_tc (m)
    def __init__(self, kind=DEFAULT_SLIDING_SURFACE, *, shear_rating_kn_per_m=None, movement_m=None):
        if kind == ELASTOMERIC:
            for name, value in (("shear_rating_kn_per_m", shear_rating_kn_per_m), ("movement_m", movement_m)):
                if value is None or not math.isfinite(value) or value < 0:
                    raise ValueError(f"elastomeric bearings need a finite, nonnegative {name}")
        elif kind not in FRICTION:
            raise ValueError(f"bearing kind must be {ELASTOMERIC!r} or one of {sorted(FRICTION)}, got {kind!r}")
        self.kind = kind
        self.shear_rating_kn_per_m = shear_rating_kn_per_m
        self.movement_m = movement_m


# cl. 211.5.1.1: the fixed and free ends' longitudinal forces (kN) for an applied horizontal force fh and the free end's dead and
# live reactions rg, rq, the greater of (i) Fh - mu(Rg + Rq) and (ii) Fh/2 + mu(Rg + Rq) at the fixed end and mu(Rg + Rq) at the
# free one. The live load need not be on the span with fh, so the fixed end also takes (i) without it, where (i) is larger; every
# coefficient the surface lists is tried, the governing one kept.
def fixed_and_free_forces_kn(fh_kn, rg_kn, rq_kn, friction):
    fh_kn, rg_kn, rq_kn = abs(float(fh_kn)), float(rg_kn), float(rq_kn)
    fixed = max(max(fh_kn - mu * rg_kn, fh_kn / 2 + mu * (rg_kn + rq_kn)) for mu in friction)
    free = max(mu * (rg_kn + rq_kn) for mu in friction)
    return fixed, free


# cl. 211.5.1.3: identical elastomeric bearings at each end share the applied force; each end takes Fh/2 + Vr l_tc
def elastomeric_end_force_kn(fh_kn, shear_rating_kn_per_m, movement_m):
    return abs(float(fh_kn)) / 2 + shear_rating_kn_per_m * movement_m


# each applied longitudinal force's end forces: {action: {"applied", "fixed", "free"}} in kN, the two ends equal for elastomeric
def bearing_forces_kn(bearings, applied_kn, rg_kn, rq_kn):
    forces = {}
    for action, fh_kn in applied_kn.items():
        if bearings.kind == ELASTOMERIC:
            each = elastomeric_end_force_kn(fh_kn, bearings.shear_rating_kn_per_m, bearings.movement_m)
            forces[action] = {"applied": abs(float(fh_kn)), "fixed": each, "free": each}
        else:
            fixed, free = fixed_and_free_forces_kn(fh_kn, rg_kn, rq_kn, FRICTION[bearings.kind])
            forces[action] = {"applied": abs(float(fh_kn)), "fixed": fixed, "free": free}
    return forces
