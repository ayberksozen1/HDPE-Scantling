"""Fixed PE100 research grid. Pure Python. See RULES.md for scope and sources.

generate(root) reads inputs/{hulls,matrix}.csv. It never writes to those files.
Inputs in m, knots and mm as named. Pressures in kPa, stresses in MPa.
"""
import csv
from itertools import product
from math import isclose, isfinite, radians, sin, sqrt
from pathlib import Path

if __package__:
    from . import bv, rina
else:
    import bv
    import rina

LENGTHS = (6, 9, 12, 15, 18)
SPEEDS = (15, 20, 30, 40)
SPACINGS = (400, 500, 600)
ZONES = {"bottom": "Bottom", "side": "Side"}
# Retain the original case IDs from the 720-row matrix.
ZONE_ID = {"bottom": "D", "side": "B"}
SOURCES = {"R": "RINA", "B": "BV", "I": "IRS"}
PAIRS = ("RR", "BB", "RB", "BR", "RI", "BI")
SPAN = 600
E, REH = 950.0, 22.0
HULL_HEADER = ("L_m", "T_m", "z_bottom_m", "z0_m", "BWL_m", "z_side_m")
MATRIX_HEADER = ("Case ID", "Length (m)", "Zone", "Spacing (mm)", "Speed (kn)",
                 "Pressure source", "Thickness source", "Comparison", "p (kPa)", "t (mm)", "NL (mm)",
                 "QLV (mm)", "NL |σb,y| (MPa)", "Status", "BV screening")
# Only the selected columns in LENGTHS order. Each tuple contains PFb or PFs.
# IRS 2024 Tables 3.3.2.1(a,b). No interpolation.
PF = {
    15: {"bottom": (38, 50, 65, 80, 95),      "side": (26, 38, 55, 72, 90)},
    20: {"bottom": (51, 66, 82, 97, 112),     "side": (28, 40, 57, 74, 92)},
    30: {"bottom": (91, 112, 131, 150, 165),  "side": (36, 48, 66, 83, 102)},
    40: {"bottom": (150, 179, 205, 227, 248), "side": (51, 63, 80, 98, 118)},
}


def _rows(path, header):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if tuple(next(reader, [])) != header:
            raise ValueError(f"{path.name} — unexpected CSV headers or delimiter")
        rows = list(reader)
    for n, row in enumerate(rows, 2):
        if len(row) != len(header):
            raise ValueError(f"{path.name} line {n} — wrong number of columns")
    return rows


def _number(text, label):
    try:
        x = float(text)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"{label} — expected a number with a decimal point") from exc
    if not isfinite(x):
        raise ValueError(f"{label} — non-finite value")
    return x


def _hulls(rows):
    if len(rows) != len(LENGTHS):
        raise ValueError("hulls.csv — exactly five hulls required")
    hulls = {}
    for L, row in zip(LENGTHS, rows):
        if row[0] != str(L):
            raise ValueError(f"hulls.csv — missing, duplicate or out of order. Expected {L} m")
        h = {name: _number(value, f"hulls.csv {L} m {name}")
             for name, value in zip(HULL_HEADER[1:], row[1:])}
        if not (0 < h["T_m"] and 0 < h["BWL_m"] and
                h["z0_m"] <= h["z_bottom_m"] < h["T_m"] and
                h["z_side_m"] >= h["z_bottom_m"]):
            raise ValueError(f"hulls.csv {L} m — check draught, waterline breadth and elevations")
        hulls[L] = h
    return hulls


def _checks(L, V):
    """Scenario-level warnings. The two thresholds have different purposes."""
    a = 0.30 * V / sqrt(L)
    flags = []
    if isclose(a, 2., rel_tol=1e-12):
        flags.append("RINA_ACG_EQ_2G")
    elif a > 2.:
        flags.append("RINA_ACG_GT_2G")
    if V >= 10 * sqrt(L):
        flags.append("BV_PLANING_REVIEW")
    if L > 15:
        flags.append("BV_GLOBAL_IF_PLANING")
    return a, "|".join(flags) or "OK"


def _loads(L, V, zone, h):
    # RINA RES27 Pt B Ch 2 Sec 2 [2.1,4.5] and Ch 5 Sec 3 [1.1].
    # x/L=0.50. Pilot coefficient for non-rescue moderate environment.
    T, z0 = h["T_m"], h["z0_m"]
    z = h["z_bottom_m"] if zone == "bottom" else h["z_side_m"]
    acg, flags = _checks(L, V)
    S_raw = 0.60 * acg * sqrt(L)   # do not clip design aCG at 2g
    S = min(2.5 * T, max(T, S_raw))
    floor = min(25., max(10., (L - 5) / 2))
    pr0 = (10 * (T + .75 * S - (1 - .25 * S / T) * z)
           if z <= T else 10 * (T + S - z))
    pr = max(floor, pr0)

    # BV NR600 Ch 1 Sec 1 Table 2, Ch 3 Sec 3 Table 1 and [2.2.1–2].
    # LHULL = LWL = L. General coastal, monohull, non cargo. h2 = 0.
    n, rho_g = .80, 1.025 * 9.81
    cw = .625 * (118 - .36 * L) * L * .001
    h1 = min(T, (.38 * cw + .3) * n)
    bottom = rho_g * (T + h1 - z0)
    z_side = h["z_side_m"]
    # For the side-shell lower bound, phi1 = phi3 = 1. No deck shielding.
    phi2 = max(L / 120, .42)
    candidates = {
        "wave": rho_g * (T + h1 - z_side),
        "roll": rho_g * (T + .4 * h["BWL_m"] * sin(radians(25)) - z_side),
        "deck_min": max(5., 17.5 * n * phi2),
    }
    source = max(candidates, key=candidates.get)
    side = min(bottom, candidates[source])
    if bottom < candidates[source]:
        source = "bottom_cap"
    pb = bottom if zone == "bottom" else side
    return dict(**h, flags=flags, RINA_aCG_g=acg, RINA_S_raw_m=S_raw,
                RINA_S_m=S, RINA_floor_kPa=floor, RINA_raw_kPa=pr0, RINA_p_kPa=pr,
                BV_review_kn=10 * sqrt(L), BV_Cw=cw, BV_h1_m=h1, BV_bottom_kPa=bottom,
                BV_side_wave_kPa=candidates["wave"], BV_side_roll_kPa=candidates["roll"],
                BV_Pdmin_kPa=candidates["deck_min"], BV_side_governing=source, BV_p_kPa=pb)


def _scantlings(L, V, zone, s, h):
    values = _loads(L, V, zone, h)
    r = rina.calculate(zone, SPAN, s, values["RINA_p_kPa"], E=E, Reh=REH)
    b = bv.calculate(zone, SPAN, s, values["BV_p_kPa"], yield_mpa=REH)
    factor = PF[V][zone][LENGTHS.index(L)]
    ti = .72 * (s / 1000.) * sqrt(factor / (6.7 * L)) * (14 + 3.6 * L)
    values.update(span_mm=SPAN, E_MPa=E, Reh_MPa=REH, RINA_allow_MPa=r["sigma_allow_mpa"],
                  RINA_limit_mm=r["deflection_limit_mm"], RINA_t_strength_mm=r["strength_mm"],
                  RINA_t_deflection_mm=r["deflection_mm"], RINA_governing=r["governing"],
                  RINA_t_mm=r["thickness_mm"], BV_allow_MPa=b["allowable_mpa"],
                  BV_t_strength_mm=b["strength_mm"], BV_t_min_mm=b["minimum_mm"],
                  BV_governing=b["governing"], BV_t_mm=b["thickness_mm"],
                  IRS_BKI_PF=factor, IRS_BKI_t_mm=ti)
    if any(isinstance(v, float) and not isfinite(v) for v in values.values()):
        raise ValueError(f"Non-finite result at {L} m, {V} kn, {zone}, {s} mm")
    return values


def _match(text, target, label):
    if not isclose(_number(text, label), target, rel_tol=1e-12, abs_tol=1e-12):
        raise ValueError(f"{label} — inconsistent with reference calculation")


def _make(rows, hulls):
    count = len(SPEEDS) * len(LENGTHS) * len(ZONES) * len(SPACINGS) * len(PAIRS)
    if len(rows) != count:
        raise ValueError(f"matrix.csv — expected {count} data rows, found {len(rows)}")
    output = []
    for V, L, zone, s in product(SPEEDS, LENGTHS, ZONES, SPACINGS):
        d = _scantlings(L, V, zone, s, hulls[L])
        pilot = (L, V, zone) == (9, 20, "bottom")
        # Validate historical p,t against the original hull even after hull edits.
        if pilot:
            original = _scantlings(9, 20, "bottom", s, dict(
                T_m=.5, z_bottom_m=.1, z0_m=.1, BWL_m=2.5, z_side_m=.5))
        for pair in PAIRS:
            row = rows[len(output)]
            name = ZONES[zone]
            code = f"{V}-{L:02d}{ZONE_ID[zone]}{s}-{pair}"
            load, plate = pair
            kind = "Secondary" if plate == "I" else ("Direct" if load == plate else "Cross")
            expected = [code, str(L), name, str(s), str(V), SOURCES[load], SOURCES[plate], kind]
            screen = "Review" if V >= 10 * sqrt(L) else "Below threshold"
            if row[:8] != expected or row[-1] != screen or row[-2] != ("Solved" if pilot else "Planned"):
                raise ValueError(f"matrix.csv line {len(output)+2} — check order, labels or duplicates. Expected {code}")
            pkey = SOURCES[load] + "_p_kPa"
            tkey = ("IRS_BKI" if plate == "I" else SOURCES[plate]) + "_t_mm"
            if pilot:
                _match(row[8], original[pkey], code + " pilot pressure")
                _match(row[9], original[tkey], code + " pilot thickness")
                if any(_number(v, code + " reference FEM") <= 0 for v in row[10:13]):
                    raise ValueError(code + " — invalid reference FEM data")
            elif any(row[i] for i in (8, 10, 11, 12)) or (plate != "I" and row[9]):
                raise ValueError(code + " — unexpected data in the planned matrix")
            if plate == "I":
                _match(row[9], d["IRS_BKI_t_mm"], code + " IRS thickness")
            output.append(dict(case_id=code, L_m=L, speed_kn=V, zone=zone, s_mm=s, pair=pair,
                               p_kPa=d[pkey], t_mm=d[tkey], basis="illustrative_midship_quasistatic",
                               **d))
    return output


def generate(root):
    """Return all 720 cases in original order. Raises ValueError for invalid input."""
    folder = Path(root) / "inputs"
    return _make(_rows(folder / "matrix.csv", MATRIX_HEADER),
                 _hulls(_rows(folder / "hulls.csv", HULL_HEADER)))


def self_test(root=None):
    """Check equations, historical 18-case pilot, labels, PF data and input guards."""
    root = Path(root) if root is not None else Path(__file__).resolve().parent
    bv.self_test()
    rina.test_rina()
    rows = _rows(root / "inputs/matrix.csv", MATRIX_HEADER)
    hrows = _rows(root / "inputs/hulls.csv", HULL_HEADER)
    h = _hulls(hrows)
    result = _make(rows, h)
    if len({r["case_id"] for r in result}) != 720:
        raise AssertionError("case count")
    default = {L: dict(T_m=.5*L/9, z_bottom_m=.1*L/9, z0_m=.1*L/9,
                       BWL_m=2.5*L/9, z_side_m=.5*L/9) for L in LENGTHS}
    trial = _make(rows, default)
    pilot = {r["case_id"]: r for r in trial if r["speed_kn"] == 20
             and r["L_m"] == 9 and r["zone"] == "bottom"}
    with (root / "reference/comparison.csv").open(encoding="utf-8-sig", newline="") as f:
        saved = list(csv.DictReader(f, strict=True))
    if len(saved) != 18:
        raise AssertionError("expected 18 reference points")
    for row in saved:
        key = "20-09D" + row["spacing_mm"] + "-" + row["case"]
        point = pilot.pop(key)
        for k in ("p_kPa", "t_mm"):
            _match(row[k], point[k], f"{key} {k}")
    for L, p in ((6, 5.88), (9, 5.88), (12, 5.88), (15, 7.082553793946948), (18, 8.499064552736337)):
        _match(_loads(L, 20, "side", default[L])["BV_p_kPa"], p, f"BV side {L}")
    _match(_loads(9, 20, "side", default[9])["RINA_p_kPa"], 12.5, "RINA side")
    cap = _loads(9, 40, "side", dict(default[9], BWL_m=6.0))
    if cap["BV_side_governing"] != "bottom_cap" or cap["RINA_aCG_g"] != 4.0:
        raise AssertionError("side cap or acceleration")
    if sum("BV_PLANING_REVIEW" in r["flags"] for r in trial) != 216:
        raise AssertionError("BV speed screen")
    for bad in (rows[:-1], [rows[1],rows[0]] + rows[2:], [rows[1]] + rows[1:],
                [rows[0][:9] + ["nan"] + rows[0][10:]] + rows[1:]):
        try:
            _make(bad, h)
        except ValueError:
            continue
        raise AssertionError("invalid input accepted")
    return True


if __name__ == "__main__":
    self_test()
    print("OK: 720 matrix rows, 240 IRS entries, 18 pilot p/t pairs and calculation tests.")
