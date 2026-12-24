"""LR-RU-005 (July 2026), Pt 5. Midship non-displacement shell component.

Research comparison for basic monohull plating, not the impact case or a
complete pressure envelope. See LR_PRESSURE.md for the two modelling choices
(plating without a stiffener reduction, paired bottom / side pressures).
"""
from math import exp, isfinite, pi, sqrt

EDITION = "2026-07"
SOURCE = ("LR-RU-005 2026-07 Pt 5 Ch 2 §§2.1–2.3, 3.1, 3.2.2, 4.2–4.4; "
          "Ch 3 Tables 3.2.1–3.2.5, 3.3.1 (monohull plating, non-impact)")
HULL = dict(hsc=1., ldc=.95, both=1., neither=1.)
SERVICE = dict(cargo_a=1., cargo_b=1.1, crew_boat=1.1, passenger=1., passenger_a=1.,
               passenger_b=1.1, patrol=1.2, pilot=1.25, yacht=1.1, workboat=1.25)
AREA = dict(g1=.6, g2=.75, g2a=.8, g3=.85, g4=1., g5=1.2, g6=1.25,
            zone1=.8, zone2=.75, zone3=.6)
# Table 2.2.1, metres. Zone names share a Gf but do not imply an Hs group.
HS_LIMITS = dict(g1=(.6, 1.), g2=(1., 1.7), g2a=(1.5, 2.5), g3=(2., 3.3),
                 g4=(4., 4.), g5=(4.8, 4.8), g6=(5.5, 5.5))
PLATING_DELTA = 1.0  # No reduction. Table 3.2.5 lists stiffeners, not plates.


def _number(value, name):
    if not isinstance(value, bool):
        try:
            v = float(value)
            if isfinite(v):
                return v
        except (TypeError, ValueError, OverflowError):
            pass
    raise ValueError(f"LR requires a finite {name}.")


def _midship(L, T, zk, z, cb):
    """Table 2.4.1 at one prescribed elevation, up to the operating waterline."""
    if not (0 < L < 60 and 0 <= zk < T and zk <= z <= T and 0 < cb <= 1):
        raise ValueError("LR requires a valid keel, submerged reference point, draft and block coefficient.")
    tx = T - zk
    # Ch 2 §3.1.1: at xwl/Lwl = .5 the shape multiplier is exactly km.
    hrm = .0771 * L * (cb + .2)**.3 * exp(-.0044 * L)
    kz = exp(-2 * pi * tx / L)
    fz = kz + (1 - kz) * ((z - zk) / tx)
    ph = 10 * (T - z)
    pm = 10 * fz * hrm
    # At .5 the first term in §4.4.3 vanishes. fL=.6 below 60 m.
    pp = 10 * (.6 * sqrt(L))
    pw = max(pm, pp)
    ps = ph + pw
    if not isfinite(ps) or ps <= 0:
        raise ValueError("Invalid LR shell pressure. Check dimensions.")
    return dict(LR_Tx_m=tx, LR_zk_m=zk, LR_z_m=z, LR_Cb=cb,
                LR_Hrm_m=hrm, LR_kz=kz, LR_fz=fz, LR_Ph_kPa=ph, LR_Pm_kPa=pm,
                LR_Pp_kPa=pp, LR_Pw_kPa=pw, LR_Ps_kPa=ps,
                LR_wave_governing="Pp" if pp >= pm else "Pm")


def calculate(L, V, zone, h, area, s):
    """Compute one pressure in kPa for FEM. Geometry in m, speed in kn, spacing in mm.

    z_bottom_m is the prescribed bottom evaluation point for both plating cases.
    For a side case, retain the pointwise pressure at z_side_m for comparison.
    The two study areas are not automatic assignments of LR service groups.
    """
    L, V, s = _number(L, "waterline length"), _number(V, "speed"), _number(s, "spacing")
    if not 6 <= L <= 24 or not 0 < V <= 45 or s <= 0:
        raise ValueError("LR study requires 6–24 m, speed in (0, 45] kn and positive spacing.")
    if not isinstance(h, dict) or zone not in ("bottom", "side"):
        raise ValueError("LR requires hull data and a bottom or side zone.")
    if area not in ("inshore", "offshore"):
        raise ValueError("LR study context must be inshore or offshore.")
    if _number(h.get("station_ratio", .5), "station") != .5:
        raise ValueError("LR shell comparison is restricted to midship.")
    gamma = V / sqrt(L)
    if gamma < 3:
        raise ValueError("This non-displacement research grid requires V/sqrt(LWL) >= 3.")
    T = _number(h.get("T_m"), "draft")
    zk = _number(h.get("z0_m"), "local keel height")
    zb = _number(h.get("z_bottom_m"), "bottom pressure point for both zones")
    cb = _number(h.get("block_coefficient", .45), "block coefficient")
    if zb >= T:
        raise ValueError("LR requires a bottom point below the waterline.")
    base = _midship(L, T, zk, zb, cb)
    local = base
    if zone == "side":
        zs = _number(h.get("z_side_m"), "side reference height")
        if zs > T:
            raise ValueError("Above-water LR interpolation needs additional deck load data.")
        local = _midship(L, T, zk, zs, cb)

    hull = h.get("lr_hull", "hsc")
    service = h.get("lr_service", "workboat")
    navigation = h.get("lr_navigation")
    for key, choices in ((hull, HULL), (service, SERVICE), (navigation, AREA)):
        if choices is AREA and "lr_navigation" not in h:
            continue
        if not isinstance(key, str) or key not in choices:
            raise ValueError("Invalid LR hull, service or navigation group.")

    # Use the specific hydrodynamic column of Table 3.3.1, not the
    # generic factor list in Ch 3 §2.2.2. Gf and Cf are not multipliers here.
    hf, omega = HULL[hull], SERVICE[service]
    factor = PLATING_DELTA * hf * omega
    pbp = factor * base["LR_Ps_kPa"]
    psp = pbp  # Paired-panel reading of the monohull side row, Table 3.3.1.
    local_p = factor * local["LR_Ps_kPa"]
    if not all(isfinite(p) and p > 0 for p in (pbp, local_p)):
        raise ValueError("Invalid factored LR pressure.")
    hs_min, hs_limit = HS_LIMITS.get(navigation, (None, None))
    flags = ["LR_2026_07", "LR_NON_DISPLACEMENT_ASSUMED", "LR_RESEARCH_SHELL_ONLY",
             "LR_PRESCRIBED_Z", "LR_PLATING_DELTA_1_ASSUMED", "LR_NO_AREA_MULTIPLIER"]
    if "lr_hull" not in h:
        flags.append("LR_HF_ASSUMED")
    if zone == "side":
        flags.append("LR_PSP_EQUALS_PBP")
    if gamma > 10.8:
        flags.append("LR_MOTION_SPECIAL_REVIEW")
    return dict(**base, LR_edition=EDITION, LR_gamma=gamma, LR_Hf=hf,
                LR_omega=omega, LR_delta_f=PLATING_DELTA,
                LR_service=service, LR_hull=hull, LR_navigation=navigation or "unassigned",
                LR_Gf=AREA.get(navigation), LR_Hs_min_m=hs_min, LR_Hs_limit_m=hs_limit,
                LR_PBP_kPa=pbp, LR_PSP_kPa=psp, LR_local_z_m=local["LR_z_m"],
                LR_local_Ph_kPa=local["LR_Ph_kPa"], LR_local_Pm_kPa=local["LR_Pm_kPa"],
                LR_local_Ps_kPa=local["LR_Ps_kPa"], LR_local_factored_kPa=local_p,
                LR_p_kPa=pbp if zone == "bottom" else psp,
                LR_status="SSC 2026-07 shell only / " + ("PBP" if zone == "bottom" else "PSP=PBP"),
                LR_flags="|".join(flags), LR_source=SOURCE)
