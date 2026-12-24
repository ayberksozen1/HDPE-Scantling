"""Türk Loydu research load for the fixed midship matrix, in kPa.

Ch 9, July 2019, Sec 2 A.4.2 and E.1–2, 5.1–5.4. Only the p1 branch is
used. This is not a planing design envelope or a PE100 class approval.
See TL_PRESSURE.md for assumptions, limits, and source links.
"""
from math import isfinite, sqrt


def _number(x, label):
    if not isinstance(x, bool):
        try:
            v = float(x)
        except (TypeError, ValueError, OverflowError):
            pass
        else:
            if isfinite(v):
                return v
    raise ValueError(f"TL requires a finite {label}.")


def calculate(L, V, zone, h, area, s_mm=400):
    """Return p1 and its audit fields for an assumed single-deck workboat.

    L is the static full-load waterline length in m, V the service speed
    in knots. T_m, H_m, z_bottom_m and z_side_m share a vertical datum.
    The panel lower edge is the point of application for both zones.
    """
    L = _number(L, "length")
    V = _number(V, "speed")
    if not 6 <= L <= 24 or not 0 < V <= 45:
        raise ValueError("TL study domain is 6–24 m and 0 < speed ≤ 45 kn.")
    if not isinstance(h, dict) or zone not in ("bottom", "side"):
        raise ValueError("TL requires hull data and a bottom or side zone.")
    if not isinstance(area, str) or area.lower() not in ("inshore", "offshore"):
        raise ValueError("TL study context must be inshore or offshore.")
    if _number(s_mm, "spacing") <= 0:
        raise ValueError("TL panel spacing must be positive.")
    if _number(h.get("station_ratio", .5), "station") != .5:
        raise ValueError("TL p1 comparison is restricted to midships.")

    service, navigation = h.get('tl_service', 'workboat'), h.get('tl_navigation', 'un')
    if service not in ('workboat', 'motor_yacht') or navigation not in ('un', 'ln_b', 'ln_c'):
        raise ValueError("Choose a supported TL service and navigation notation.")
    if navigation != 'un' and L >= 24:
        raise ValueError("TL LN-B and LN-C in this comparison require length below 24 m.")
    T = _number(h.get("T_m"), "draft")
    # Synthetic hull series, not a rule or a measured freeboard.
    H = _number(h.get("H_m", T + (.60 + .025 * (L - 6))), "deck height")
    z = _number(h.get(f"z_{zone}_m"), "panel elevation")
    if not 0 < T < H:
        raise ValueError("TL requires 0 < draft < deck height.")
    if zone == "bottom" and not 0 <= z < T:
        raise ValueError("TL expects the bottom lower edge below the waterline.")
    if zone == "side" and not T <= z < H:
        raise ValueError("TL expects the side lower edge at or above the waterline and below deck.")

    # At x/L = 0.5 use the common endpoint of the aft and interpolated laws.
    a = .036
    h0 = abs(T - z)
    h1 = H - z
    if zone == "bottom":
        raw = .24 * sqrt(L) * (1 - h0 / (2 * T)) + 10 * (h0 + a * L)
        floor = 10 * H
    else:
        raw = 66.25 * (a + .024) * (.15 * L - h0)
        floor = 10 * h1
    if not (isfinite(raw) and isfinite(floor) and floor > 0):
        raise ValueError("Invalid TL pressure. Check hull dimensions.")

    # The speed screen is indicative only. It does not assign a hull type.
    flags = ["TL_RESEARCH_P1_ONLY", "TL_NO_AREA_REDUCTION", "TL_ASSUMED_DECK"]
    if "H_m" in h:
        flags.remove("TL_ASSUMED_DECK")
    if zone == "bottom" and V > 4 * sqrt(L):
        flags.append("TL_PLANING_P2_NOT_CHECKED")
    if V > 10 * sqrt(L):
        flags.append("TL_HIGH_SPEED_REVIEW")
    return dict(
        TL_p_kPa=max(raw, floor), TL_service=service, TL_navigation=navigation,
        TL_basis="TL Ch9 2019-07 Sec2 E5.3-5.4 midship p1 only",
        TL_flags="|".join(flags),
        TL_H_m=H, TL_freeboard_m=H - T,
        TL_H_source="research_hull" if "H_m" in h else "synthetic_freeboard",
        TL_z_m=z, TL_h0_m=h0, TL_h1_m=h1, TL_a=a,
        TL_raw_kPa=raw, TL_floor_kPa=floor,
        TL_governing="floor" if floor >= raw else "formula",
    )
