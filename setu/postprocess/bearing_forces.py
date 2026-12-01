from setu.irc6.braking import wheels_on_the_span
from setu.irc6.bearings import bearing_forces_kn
from setu.irc6.vehicles import find_vehicle_or_its_reverse

BRAKING, SEISMIC, WIND = "braking", "seismic", "wind"


# The longitudinal forces at the fixed and free bearing ends (IRC:6-2017 cl. 211.5.1), characteristic, in kN, for each applied
# longitudinal action the run had: braking (cl. 211.2, the largest of the governing placements), longitudinal seismic and
# longitudinal wind (site_forces' totals, with live load on the span or not, the larger). The free end is the far one (x = L): the
# span is held along it at x = 0. Rg is every girder's dead load reaction there. Rq is the free end's share of the vehicles that
# brake hardest, by statics and without impact (cl. 211.2 note); the fixed end is also taken with them off the span.
# Returns {"actions": {action: {"applied", "fixed", "free"}}, "free_end_dead_kn": Rg, "free_end_live_kn": Rq}.
def horizontal_bearing_forces(bridge, design_values, site_forces, bearings):
    rg_kn = sum(forces.end_reaction_kn for forces in design_values.dead.total.values())
    applied, rq_kn = {}, 0.0
    braked = {key: details["cases"].force_kn for key, details in design_values.braking.items() if details.get("cases")}
    if braked:
        hardest = max(braked, key=braked.get)
        applied[BRAKING] = braked[hardest]
        rq_kn = free_end_reaction_kn(bridge, design_values.place_criticals[hardest])
    if "seismic_kn" in site_forces:
        applied[SEISMIC] = site_forces["seismic_kn"]["longitudinal"]
    if "wind_kn" in site_forces:
        wind = site_forces["wind_kn"]
        along = wind["longitudinal"] / wind["transverse"] if wind["transverse"] else 0.0
        with_live = along * wind["transverse, with live load"] + wind["on live load, longitudinal"]
        applied[WIND] = max(wind["longitudinal"], with_live)
    return {"actions": bearing_forces_kn(bearings, applied, rg_kn, rq_kn), "free_end_dead_kn": rg_kn, "free_end_live_kn": rq_kn}


# the far (x = L) bearings' share of a placement's wheel loads, by statics: each wheel times its distance along the span over the span
def free_end_reaction_kn(bridge, critical):
    span_m, skew = bridge.span_m, bridge.skew
    total_kn = 0.0
    for placed in critical.vehicles:
        vehicle = find_vehicle_or_its_reverse(placed.vehicle_name)
        for x_front_m in placed.train_x_front_m:
            for x_m, z_m, load_kn in wheels_on_the_span(vehicle, x_front_m, placed.z_centre_m, span_m, skew, bridge.wearing_course_thickness_m):
                total_kn += load_kn * min(max(float(x_m - skew * z_m) / span_m, 0.0), 1.0)
    return total_kn
