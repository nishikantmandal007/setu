# Horizontal forces at the bearings

`horizontal_bearing_forces(bridge, design_values, site_forces, bearings, seismic=None, temperature=None)` reads a finished run
and returns the horizontal forces at each end of a simply supported span on stiff supports, totalled over the end's bearings.

## Applied forces

| Action | Longitudinal | Transverse |
|---|---|---|
| Braking (IRC:6 cl. 211.2) | the hardest-braking governing placement | none |
| Seismic | Ah with R = 1 (Table 20, bearings) times the dead weight | Ah (R = 1) times dead plus 20 % live weight |
| Wind | the larger of bare deck and deck with live load (plus wind on it) | likewise |

## Longitudinal split (cl. 211.5.1)

- **Fixed and free bearings** (cl. 211.5.1.1): fixed end the greater of $F_h - \mu(R_g + R_q)$ and $F_h/2 + \mu(R_g + R_q)$, free
  end $\mu(R_g + R_q)$. $\mu$ from the clause's table; PTFE on stainless steel tries 0.03 and 0.05 and keeps the governing one.
  $R_g$ is the girders' dead load reaction at the free end; $R_q$ the free end's static share of the hardest-braking vehicles,
  without impact (cl. 211.2 note). Case (i) is also taken with the live load off the span.
- **Identical elastomeric bearings** (cl. 211.5.1.3): $F_h/2 + V_r l_{tc}$ at each end.
  - $l_{tc}$: each end moves half the span's strain, from the mean effective temperature (cl. 215.2, $\alpha$ = 12e-6, cl. 215.4)
    with the slab's free shrinkage (IRC:112 6.4.2.6, Tables 6.6 to 6.8; RH from the site, Table A7-1, else 50 %). The steel's
    restraint of the shrinkage is left out, which overstates the movement.
  - $V_r$: the given pad under every girder, or a pad sized per girder from its rare SLS reaction at 10 MPa and the movement at
    0.7 shear strain, G = 1 MPa. **These three are IRC:83 Part II values not yet checked against the code text.**

Transverse forces go half to each end.

## ULS (Annex B Table B.2)

Each force is also given for the basic combinations with live load, wind or thermal leading, and the seismic one. Friction and the
elastomer's restraint are thermal loads (Note 5). Wind and thermal are kept together (cl. 9 Note 4 allows them apart): conservative.

## Not covered

How an end's total divides between its bearings (IRC:83), flexible supports (cl. 211.6), the construction stage, and SLS
combinations for bearing design.
