"""Research reference load for a single motor monohull shell panel.

ISO 12215-5:2019 (corrected 2024-03), Tables 3, 6-9, 12 and J.3.
See ISO_PRESSURE.md for applicability and interpretation. Results may contain
errors. Do not use for production, construction or approval.
"""
from math import isclose, isfinite, sqrt

DEFAULTS = dict(iso_category='B', iso_duty='standard', iso_mass_kg=3500.,
                iso_chine_m=2.2, iso_beta_deg=18., iso_tc_m=.5,
                iso_zq_m=.25, iso_zc_m=0.)
CATEGORY_FACTOR = dict(A=1., B=.8, C=.6, D=.4)


def _number(value, name):
    if not isinstance(value, bool):
        try:
            n = float(value)
            if isfinite(n):
                return n
        except (ValueError, TypeError, OverflowError):
            pass
    raise ValueError(f'Enter a finite number for {name}.')


def _longitudinal(station, dynamic):
    # Apply the explicit kDYN=8 endpoint in 8.4. The rounded linear
    # coefficients in Table 8 alone do not reach 1 at all forward stations.
    if dynamic >= 8.:
        return 1.
    k = max(3., dynamic)
    return min(1., (1.667 - .222 * k) * station + .133 * k)


def _side(base, deck, floor, fraction, weight, reduction, minimum):
    """Table 12 interpolates the base and the plating floor independently."""
    raw = ((1 - fraction) * weight * base + fraction * deck) * reduction
    lower = max((1 - fraction) * weight * floor + fraction * 5., minimum, 5.)
    return max(raw, lower), raw, lower


def _solve(x):
    zone, category, duty = x.get('zone'), x['iso_category'], x['iso_duty']
    if zone not in ('bottom', 'side'):
        raise ValueError('Select a bottom or side shell panel for the ISO reference.')
    if not isinstance(category, str) or category not in CATEGORY_FACTOR:
        raise ValueError('Choose ISO design category A, B, C or D.')
    if duty not in ('standard', 'charter', 'light', 'heavy'):
        raise ValueError('Choose a recreational, charter, light or heavy workboat duty.')
    if duty == 'light' and category not in ('C','D'):
        raise ValueError('Annex J light-duty workboats require category C (restricted) or D.')
    if duty == 'heavy' and category == 'D':
        raise ValueError('Annex J does not list category D for heavy-duty workboats.')

    lh = _number(x.get('vessel_m'), 'hull length')
    lwl = lh if x.get('lwl_m') in (None, '') else _number(x['lwl_m'], 'waterline length')
    station = _number(x.get('station_ratio', .5), 'panel station')
    speed = x.get('iso_speed_kn')
    if speed in (None, ''):
        speed = x.get('speed_kn')
    v = _number(speed, 'loaded calm-water maximum speed')
    b, length = sorted((_number(x.get('length_mm'), 'panel length'),
                        _number(x.get('width_mm'), 'panel width')))
    m = _number(x['iso_mass_kg'], 'maximum loaded mass')
    bc = _number(x['iso_chine_m'], 'chine beam')
    beta = _number(x['iso_beta_deg'], 'deadrise')
    tc = _number(x['iso_tc_m'], 'maximum canoe-body depth')
    if not 4 <= lwl <= lh <= 24:
        raise ValueError('Use 4 to 24 m for both lengths. The waterline must fit the hull.')
    if not 0 <= station <= 1:
        raise ValueError('ISO station must be 0 to 1 from the aft end of the waterline.')
    if v <= 0 or (duty != 'heavy' and v > 50):
        raise ValueError('Enter a positive speed. Recreational, charter and light duties are limited to 50 kn.')
    if min(m, bc, tc, b) <= 0:
        raise ValueError('ISO mass, chine beam, canoe-body depth and panel spans must be positive.')
    if not 0 <= beta < 90:
        raise ValueError('Enter a deadrise angle from 0 to less than 90 degrees.')

    warnings = ['ISO reference pressure only. No PE100 scantling, compliance or approval check.']
    if lh >= 6:
        warnings.append('Unreinforced PE100 at hull lengths of 6 m or more is outside '
                        'the material scope of ISO 12215-5:2019.')
    if x.get('lwl_m') in (None, ''):
        warnings.append('ISO uses hull length as waterline length because LWL was left blank.')
    warnings.append('ISO treats the selected speed as the declared calm-water maximum '
                    'at full load. Confirm this assumption before comparing loads.')
    if duty == 'light' and category == 'C':
        warnings.append('Light workboat category C is restricted to Force 5 and significant wave height 1 m.')
    if duty == 'heavy':
        warnings.append('Annex J heavy-duty comparison assumes no more than Force 9 and 5 m significant wave height.')
        warnings.append('Heavy duty applies only the dynamic load provision of Annex J, Table J.3. '
                        'Check the workboat category and operating limits separately.')

    # Tables 3 and 6-8. V in knots, beam and LWL in metres, mass in kg.
    zsdt = (.0286 * lwl + .115) * station + .0571 * lwl + .229
    kdc = CATEGORY_FACTOR[category]
    beta_eff = min(30., max(10., beta))
    if beta_eff != beta:
        warnings.append(f'ISO uses {beta_eff:g} degrees for deadrise at 0.4 LWL (Table 7).')
    dyn1 = .32 * (lwl / (10 * bc) + .084) * (50 - beta_eff) * v**2 * bc**2 / m
    # Decimal inputs can place the exact 3 or 8 endpoint one or two
    # floating-point steps to either side. The endpoint at 8 changes kL.
    if isclose(dyn1, 3., rel_tol=1.e-15):
        dyn1 = 3.
    elif isclose(dyn1, 8., rel_tol=1.e-15):
        dyn1 = 8.
    dyn2 = None
    if duty == 'heavy':
        dyn = min(8., dyn1)
    elif dyn1 > 3:
        dyn2 = min(6., max(3., .5 * v / m**.17))
        dyn = min(dyn1, dyn2)
    else:
        dyn = dyn1
    kl_d, kl_p = _longitudinal(station, 3.), _longitudinal(station, dyn)

    # Table 9 uses the short unsupported span b in mm for plating.
    area = b * length * 1e-6
    kr_d = 1.5 - .0003 * b
    areal = .1 * m**.15 / area**.3
    kar_d, kar_p = min(1., max(0., kr_d * areal)), min(1., areal)

    # Table 12. The planing bottom base already contains sqrt(kDC).
    mass_term = m**.33
    d_base = 2.4 * mass_term + 20.
    p_base = .1 * m / (lwl * bc) * (1 + sqrt(kdc) * dyn)
    deck = .31 * mass_term + 12.
    floor_base = .45 * mass_term + .9 * lwl * kdc
    d_floor = max(floor_base * kl_d, 10 * tc, 7.)
    p_floor = max(floor_base * kl_p, 10 * tc, 7.)
    d_raw = d_base * kar_d * kdc * kl_d
    p_raw = p_base * kar_p * kl_p
    pbmd, pbmp = max(d_raw, d_floor), max(p_raw, p_floor)
    threshold = 5 * sqrt(lwl)
    # The inclusive boundary can differ by one ULP for a decimal LWL.
    planing = v >= threshold or isclose(v, threshold, rel_tol=1.e-15)
    if not planing:
        warnings.append('Below 5 sqrt(LWL), Table 1 limits use of speed. The planing bottom '
                        'candidate is an extrapolation in the two-mode comparison of 9.1. '
                        + ('It governs the bottom pressure.' if pbmp > pbmd
                           else 'It does not increase the bottom pressure.'))

    # For a side panel, the bottom comparison uses the side panel's own area.
    psmd = psmp = sd_raw = sp_raw = sd_floor = sp_floor = None
    zq = zc = frac_d = frac_p = None
    if zone == 'side':
        zq = _number(x['iso_zq_m'], 'side panel centre above waterline')
        zc = _number(x['iso_zc_m'], 'signed local chine height')
        # E.g. 10 m at station zero gives 0.7999999999999999 m for 0.8 m.
        # Snap the inclusive centre and exclusive chine limits consistently.
        if isclose(zq, zsdt, rel_tol=1.e-15):
            zq = zsdt
        if isclose(zc, zsdt, rel_tol=1.e-15):
            zc = zsdt
        if not 0 <= zq <= zsdt:
            raise ValueError(f'ISO side centre ZQ must lie between the waterline and '
                             f'the theoretical deck at {zsdt:.4f} m.')
        if zc < -tc or zc > zq or zc >= zsdt:
            raise ValueError('ISO chine ZC must be at least −TC, at or below ZQ and below ZSDT.')
        frac_d = zq / zsdt
        frac_p = (zq - zc) / (zsdt - zc)
        side_min = .9 * lwl * kdc
        psmd, sd_raw, sd_floor = _side(d_base, deck, d_floor, frac_d, .8,
                                       kar_d * kdc * kl_d, side_min)
        psmp, sp_raw, sp_floor = _side(p_base, deck, p_floor, frac_p, .25,
                                       kar_p * kdc * kl_p, side_min)
        warnings.append('Check that the entire panel is in the side zone for each relevant '
                        'mode. Mixed bottom/side panels and transoms are excluded.')
    if zone == 'bottom':
        use_planing = pbmp > pbmd
        selection = 'Higher bottom pressure'
        pressure = max(pbmd, pbmp)
    else:
        if not planing:
            use_planing = False
            selection = 'Displacement craft, displacement side only'
        elif category in ('A', 'B') or pbmd == pbmp:
            use_planing = psmp > psmd
            selection = ('Higher side pressure' if category in ('A', 'B')
                         else 'Equal bottom pressures, higher side pressure')
        else:
            use_planing = pbmp > pbmd
            selection = 'Side pressure in governing bottom mode'
        pressure = psmp if use_planing else psmd

    # A tie matters only when both candidates take part in the comparison.
    # Retain the selected numeric branch for compatibility with saved results.
    equal = pbmd == pbmp if zone == 'bottom' else (
        planing and (category in ('A','B') or pbmd == pbmp) and psmd == psmp)
    if equal:
        selection = f'Equal {zone} pressures'
    details = dict(
        ISO_equal_candidates=equal,
        ISO_category=category, ISO_duty=duty, ISO_zone=zone,
        ISO_craft='planing' if planing else 'displacement',
        ISO_threshold_kn=threshold, ISO_speed_kn=v, ISO_mass_kg=m,
        ISO_LH_m=lh, ISO_LWL_m=lwl, ISO_station_ratio=station, ISO_chine_m=bc,
        ISO_beta_deg=beta, ISO_beta_used_deg=beta_eff, ISO_TC_m=tc,
        ISO_ZSDT_m=zsdt, ISO_ZQ_m=zq, ISO_ZC_m=zc,
        ISO_b_mm=b, ISO_l_mm=length, ISO_area_m2=area, ISO_kDC=kdc,
        ISO_kDYN1=dyn1, ISO_kDYN2=dyn2, ISO_kDYN=dyn,
        ISO_kL_D=kl_d, ISO_kL_P=kl_p, ISO_kR_D=kr_d, ISO_kR_P=1.,
        ISO_kAR_D=kar_d, ISO_kAR_P=kar_p,
        ISO_PBMD_base_kPa=d_base, ISO_PBMP_base_kPa=p_base, ISO_deck_base_kPa=deck,
        ISO_PBMD_raw_kPa=d_raw, ISO_PBMP_raw_kPa=p_raw,
        ISO_PBMD_min_kPa=d_floor, ISO_PBMP_min_kPa=p_floor,
        ISO_PBMD_kPa=pbmd, ISO_PBMP_kPa=pbmp,
        ISO_side_fraction_D=frac_d, ISO_side_fraction_P=frac_p,
        ISO_PSMD_raw_kPa=sd_raw, ISO_PSMP_raw_kPa=sp_raw,
        ISO_PSMD_min_kPa=sd_floor, ISO_PSMP_min_kPa=sp_floor,
        ISO_PSMD_kPa=psmd, ISO_PSMP_kPa=psmp,
        ISO_selection=selection, ISO_governing='planing' if use_planing else 'displacement',
        ISO_p_kPa=pressure)
    if any(isinstance(v, float) and not isfinite(v) for v in details.values()):
        raise ValueError('Check ISO input magnitudes and units.')
    return dict(pressure_kpa=pressure, details=details, warnings=warnings)


def calculate(x):
    """Return one reference pressure in kPa, intermediate values and scope notes."""
    if not isinstance(x, dict):
        raise ValueError('Enter ISO vessel and panel data.')
    try:
        return _solve({**DEFAULTS, **x})
    except ArithmeticError as exc:
        raise ValueError('Check ISO input magnitudes and units.') from exc
