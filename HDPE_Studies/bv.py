"""BV NR600 (03/2026) + NR546 (11/2022). One local HDPE plate load case.

See RULES.md for sources, scope and a worked example.
"""
from math import isclose, isfinite, sqrt


def _positive(name, value):
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a positive finite number")
    try:
        x = float(value)
    except (TypeError, ValueError, OverflowError) as err:
        raise ValueError(f"{name} must be numeric") from err
    if not isfinite(x) or x <= 0.0:
        raise ValueError(f"{name} must be a positive finite number")
    return x


def calculate(zone, length_mm, spacing_mm, p_kpa, *, yield_mpa=24.0, load_case="sea"):
    """Required thickness [mm]. length_mm is the long side, spacing_mm the short side.

    sea uses local sea pressure, slamming uses planing bottom p_sl (K2min=0.5),
    side_impact uses P_ssmin before applying Cp. R=24 MPa is illustrative.
    """
    if zone not in ("bottom", "side"):
        raise ValueError("Set zone to bottom or side")
    # NR600 Ch 2 Sec 3 Tab 5, HDPE shell plating.
    if load_case == "sea":
        factor = 0.45
    elif load_case == "slamming" and zone == "bottom":
        factor = 0.75
    elif load_case == "side_impact" and zone == "side":
        factor = 0.85
    else:
        raise ValueError(f"Invalid BV zone and load combination ({zone}, {load_case})")
    length = _positive("length_mm", length_mm) / 1000.0
    s = _positive("spacing_mm", spacing_mm) / 1000.0
    p = _positive("p_kpa", p_kpa)
    ry = _positive("yield_mpa", yield_mpa)
    if s > length:
        raise ValueError("spacing_mm is the shorter side and cannot exceed length_mm")
    try:
        result = _size(length, s, p, ry, factor, load_case)
    except ArithmeticError as exc:
        raise ValueError('Check the BV dimensions, pressure and material units.') from exc
    if any(isinstance(v, float) and (not isfinite(v) or v <= 0.) for v in result.values()):
        raise ValueError('Check the BV dimensions, pressure and material units.')
    return result


def _size(length, s, p, ry, factor, load_case):
    # NR546 Sec 10 Symbols. -0.69*r is outside the square root.
    r = s / length
    mu = min(1.0, 1.21 * sqrt(1.0 + 0.33 * r**2) - 0.69 * r)
    ageing = 1.05
    allowable = factor * ry
    cp, lssi = 1.0, None
    if load_case == "side_impact":
        # NR546 Sec 10 [3.1.2]
        cp = max(0.8, -0.98 * s**2 + 0.3 * s + 0.95)
        lssi = min(length, 0.6 * (1.0 + s))
        if s <= 0.6:
            geom = 17.3 * s * sqrt(1.0 / lssi)
        else:
            geom = 13.4 * sqrt((1.5 * s**2 - 0.18) / (lssi * s))
        strength = geom * ageing * 0.80 * mu * sqrt(cp * p / allowable)
    else:
        # NR546 Sec 10 [3.1.1]
        strength = 22.4 * ageing * mu * s * sqrt(p / allowable)
    minimum = 10.0  # NR546 Sec 10 [3.1.3]
    return dict(
        thickness_mm=max(minimum, strength), strength_mm=strength,
        minimum_mm=minimum, deflection_mm=None,
        governing="strength" if strength >= minimum else "minimum",
        load_case=load_case, yield_mpa=ry, allowable_mpa=allowable,
        allowable_factor=factor, mu=mu, ageing=ageing, cp=cp,
        lssi_m=lssi, effective_pressure_kpa=cp * p,
    )


def self_test():
    """Reference values computed separately with decimal arithmetic."""
    def check(actual, target):
        if not isclose(actual, target, rel_tol=1e-10, abs_tol=1e-11):
            raise AssertionError((actual, target))

    d = calculate("bottom", 1200, 600, 50)
    check(d["thickness_mm"], 27.75054472852287)
    check(d["mu"], 0.913923448824431)
    check(d["allowable_mpa"], 10.8)
    d = calculate("side", 600, 600, 10)
    check(d["thickness_mm"], 10)
    check(d["strength_mm"], 9.57936711031828)
    check(calculate("bottom", 1200, 600, 50, load_case="slamming")["strength_mm"],
          21.49547951635062)
    for length, spacing, pressure, target in (
        (1200, 600, 50, 11.38847978668583),
        (1200, 800, 120, 19.38852106226674),
        (1600, 400, 50, 9.48852284046983),
        (600, 600, 10, 4.97268616696220),
    ):
        d = calculate("side", length, spacing, pressure, load_case="side_impact")
        check(d["strength_mm"], target)
    check(calculate("bottom", 1600, 400, 50)["mu"], 1.0)
    for zone, length, spacing, pressure, case in (
        ("side", 1200, 600, 50, "slamming"), ("bottom", 600, 600, 10, "side_impact"),
        ("side", 600, 800, 10, "sea"), ("side", 600, 600, float("nan"), "sea"),
        ("bottom", 1200, 0, 10, "sea"), ("bottom", 1200, 600, -1, "sea"),
    ):
        try:
            calculate(zone, length, spacing, pressure, load_case=case)
        except ValueError:
            continue
        raise AssertionError("Invalid input was accepted")
    return True


if __name__ == "__main__":
    self_test()
    print("BV OK")
