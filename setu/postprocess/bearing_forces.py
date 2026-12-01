import copy

from setu.irc6.braking import wheels_on_the_span
from setu.irc6.bearings import ELASTOMERIC, deck_movement_m, end_shear_rating_kn_per_m, longitudinal_forces_kn, transverse_forces_kn
from setu.irc6.seismic import horizontal_seismic_coefficient
from setu.irc6.vehicles import find_vehicle_or_its_reverse
from setu.utils.constants import BEARING_REACTION, BIGGER_IS_WORSE, RARE

BRAKING, SEISMIC, WIND = "braking", "seismic", "wind"
BEARING_RESPONSE_REDUCTION = 1.0  # IRC:6-2017 Table 20, 'Bearings and Connections'


# The horizontal forces at the bearings of a simply supported span (IRC:6-2017 cl. 211.5.1), totals over each end in kN, from a
# finished run: design_values (girder_design_values) and site_forces (own_process.site_forces), with the run's seismic and
# temperature sites. Longitudinal: braking (cl. 211.2, the hardest-braking governing placement), seismic with R = 1 (Table 20)
# and wind (with live load on the span or not, the larger); the fixed end is x = 0, where the grillage holds the span.
# Transverse: wind and seismic, half to each end. Each characteristic and per ULS combination of Table B.2.
# Rg: the girders' dead load reactions at the free end. Rq: the free end's static share of the hardest-braking vehicles, without
# impact (cl. 211.2 note). Elastomeric: l_tc from temperature and shrinkage, Vr from the given or sized pads.
def horizontal_bearing_forces(bridge, design_values, site_forces, bearings, seismic=None, temperature=None):
    rg_kn = sum(forces.end_reaction_kn for forces in design_values.dead.total.values())
    longitudinal, transverse, rq_kn = {}, {}, 0.0
    braked = {key: details["cases"].force_kn for key, details in design_values.braking.items() if details.get("cases")}
    if braked:
        hardest = max(braked, key=braked.get)
        longitudinal[BRAKING] = braked[hardest]
        rq_kn = free_end_reaction_kn(bridge, design_values.place_criticals[hardest])
    coefficient = None
    if "seismic_kn" in site_forces:
        weights = site_forces["seismic_kn"]
        coefficient = bearing_seismic_coefficient(seismic) if seismic is not None else None
        if coefficient is None:  # no site to recompute from: the run's own forces
            longitudinal[SEISMIC], transverse[SEISMIC] = weights["longitudinal"], weights["transverse"]
        else:
            longitudinal[SEISMIC] = coefficient * weights["dead_weight"]
            transverse[SEISMIC] = coefficient * (weights["dead_weight"] + weights["live_weight"])
    if "wind_kn" in site_forces:
        wind = site_forces["wind_kn"]
        along = wind["longitudinal"] / wind["transverse"] if wind["transverse"] else 0.0
        with_live = wind["transverse, with live load"] + wind["on live load, transverse"]
        longitudinal[WIND] = max(wind["longitudinal"], along * wind["transverse, with live load"] + wind["on live load, longitudinal"])
        transverse[WIND] = max(wind["transverse"], with_live)
    result = {"kind": bearings.kind, "bearings_per_end": bridge.girders.count, "free_end_dead_kn": rg_kn, "free_end_live_kn": rq_kn,
              "seismic_coefficient": coefficient, "transverse": transverse_forces_kn(transverse)}
    restraint_kn = 0.0
    if bearings.kind == ELASTOMERIC:
        movement_m, thermal_m, shrinkage_m = deck_movement_m(bridge, temperature, bearings.relative_humidity_pct)
        reactions = [by_response[BEARING_REACTION][RARE][BIGGER_IS_WORSE].value for by_response in design_values.girders.values()]
        shear_rating = end_shear_rating_kn_per_m(bearings, reactions, movement_m)
        restraint_kn = shear_rating * movement_m
        result["elastomer"] = {"movement_m": movement_m, "thermal_m": thermal_m, "shrinkage_m": shrinkage_m,
                               "relative_humidity_pct": bearings.relative_humidity_pct, "shear_rating_kn_per_m": shear_rating,
                               "restraint_kn": restraint_kn, "pad_given": bearings.pad_given}
    result["longitudinal"] = longitudinal_forces_kn(bearings, longitudinal, rg_kn, rq_kn, restraint_kn)
    return result


# Ah for the bearings: Table 20 takes R = 1 for 'Bearings and Connections'. An override already includes the run's R, so it is
# scaled back by it.
def bearing_seismic_coefficient(site):
    if site.horizontal_coefficient is not None:
        return site.horizontal_coefficient * site.response_reduction / BEARING_RESPONSE_REDUCTION
    elastic = copy.copy(site)
    elastic.response_reduction = BEARING_RESPONSE_REDUCTION
    return horizontal_seismic_coefficient(elastic)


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
