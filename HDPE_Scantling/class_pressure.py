"""Local quasi-static sea loads for the two interactive PE100 workspaces.

The published midship experiment in rules.py is independent of this module.
References, axis conventions and section assumptions are in CLASS_PRESSURE.md
and NAVIGATION.md. Scope: powered non-cargo monohull, local pressure only.
Research use only. Results may contain errors. Do not use for production or construction.
"""
from math import isclose, isfinite, radians, sin, sqrt

DEFAULTS = dict(lwl_m=None, station_ratio=0.5, block_coefficient=0.45,
                rina_acg_g=None, bv_navigation='coastal', bv_service='general',
                rina_navigation='moderate', rina_notation='nav30',
                rina_category='C', rina_service='workboat')
NAVIGATION = dict(unrestricted=1., summer=.9, tropical=.8, coastal=.8, sheltered=.65)

# BV NR600 Ch 6 Sec 1 Table 1, restricted to this app's non-cargo monohulls.
BV_SERVICE = {
    'general': 'General non-cargo vessel',
    'launch': 'Launch',
    'seagoing_launch': 'Seagoing launch',
    'passenger': 'Passenger ship',
    'ro_ro_passenger': 'Ro-ro passenger ship',
    'dredger': 'Dredging vessel',
    'fishing': 'Fishing vessel',
    'patrol': 'Offshore patrol vessel',
    'tug': 'Tug',
    'anchor_handling': 'Anchor handling vessel',
    'supply': 'Supply vessel',
    'fire_fighting': 'Fire-fighting ship',
    'oil_recovery': 'Oil recovery ship',
    'cable_laying': 'Cable-laying ship',
    'diving_support': 'Diving support vessel',
    'lifting': 'Lifting unit',
    'standby_rescue': 'Standby rescue vessel',
    'accommodation': 'Accommodation unit',
    'pipe_laying': 'Pipe-laying unit',
}
# RINA RES27 Pt A Ch 1 Sec 1. Distance to safe haven, design category
# and exposure are three different inputs. Only exposure selects a pilot S.
RINA_SERVICE = {
    'workboat': 'Workboat',
    'aquaculture': 'Aquaculture',
    'ctv': 'Crew transfer vessel (CTV)',
    'dsv': 'Dive support vessel (DSV)',
    'multicat': 'MULTICAT',
    'patrol': 'Patrol and guard vessel',
    'pilot': 'Pilot boat',
    'sgsv': 'Seismic and geotechnical survey vessel (SGSV)',
    'small_tug': 'Small tug',
    'taxi': 'Taxi',
    'wsv': 'Windfarm service vessel (WSV)',
    'rescue': 'Rescue operation (special review)',
}
RINA_NOTATION = dict(unrestricted='Unrestricted', nav150='NAV 150',
                     nav60='NAV 60', nav30='NAV 30', nav3='NAV 3')
RINA_CATEGORIES = dict(unrestricted='A', nav150='A', nav60='AB', nav30='ABC', nav3='ABCD')
RINA_NAVIGATION = dict(smooth='Smooth sea', moderate='Moderate environment',
                       restricted='Restricted open sea', open='Open sea')


def _choice(value, choices, label):
    if not isinstance(value, str) or value not in choices:
        raise ValueError(f'Choose a supported {label}.')
    return value


def _rina_profile(opt):
    """Separate service labels from the HDPE acceleration rule."""
    area = _choice(opt['rina_navigation'], RINA_NAVIGATION, 'RINA sea exposure')
    notation = _choice(opt['rina_notation'], RINA_NOTATION, 'RINA navigation notation')
    category = _choice(opt['rina_category'], ('A', 'B', 'C', 'D'), 'RINA design category')
    service = _choice(opt['rina_service'], RINA_SERVICE, 'RINA service')
    allowed = RINA_CATEGORIES[notation]
    if category not in allowed:
        raise ValueError(f'RINA {RINA_NOTATION[notation]} requires design category '
                         f'{" or ".join(allowed)}.')
    flags = []
    if service == 'small_tug':
        if notation not in ('nav60', 'nav30', 'nav3') or category not in ('C', 'D'):
            raise ValueError('RINA small tug requires category C or D and NAV 60 or closer. '
                             'Use NAV 30 or NAV 3 for C, or NAV 3 for D.')
        flags.append('RINA_SMALL_TUG_REVIEW')
    # Pt B Ch 5 Sec 3 [1.1.1] overrides the ordinary taxi row for sheet HDPE.
    # The general service table gives no automatic S for rescue or smooth sea.
    effective = 'rescue' if service == 'rescue' else 'pilot'
    if service not in ('workboat', 'pilot', 'rescue'):
        flags.append('RINA_HDPE_PILOT_BASIS')
    factor = {'moderate': .30, 'restricted': .40}.get(area) if effective == 'pilot' else None
    if area in ('restricted', 'open') or factor is None:
        flags.append('RINA_RESEARCH_ONLY')
    if factor is None:
        flags.append('RINA_ACG_USER_ONLY')
    return dict(RINA_navigation=area, RINA_notation=notation, RINA_category=category,
                RINA_service=service, RINA_service_effective=effective,
                RINA_service_S=factor), flags


def _number(value, name):
    if not isinstance(value, bool):
        try:
            n = float(value)
            if isfinite(n):
                return n
        except (ValueError, TypeError, OverflowError):
            pass
    raise ValueError(f'Enter a finite number for {name}.')


def _rina(length, speed, T, z, station, cb, design, opt):
    """RES27 Pt B, Ch 2, Sec 2, Tables 1 & 3. Pilot service per Ch 5, Sec 3."""
    audit, flags = _rina_profile(opt)
    factor = audit['RINA_service_S']
    if factor is None:
        if design is None:
            raise ValueError('No automatic RINA HDPE acceleration applies to smooth sea, '
                             'open sea or rescue operations. Supply a separately justified '
                             'design acceleration in g for research only.')
        baseline, acg = None, design
    else:
        baseline = factor * speed / sqrt(length)
        acg = baseline if design is None else max(baseline, design)
    if isclose(acg, 2., rel_tol=1.e-12):
        flags.append('RINA_ACG_EQ_2G')
    elif acg > 2.:
        flags.append('RINA_ACG_GT_2G')
    if (baseline is not None and design is not None and design < baseline
            and not isclose(design, baseline, rel_tol=1.e-15)):
        flags.append('RINA_ACG_RAISED')

    def pressure(s):
        if z <= T:
            return 10 * (T + .75 * s - (1 - .25 * s / T) * z)
        return 10 * (T + s - z)

    cb_eff = min(cb, .50)
    raw_mid = .60 * acg * sqrt(length)
    raw_fore = .36 * acg * sqrt(length) / cb_eff
    mid = min(2.5 * T, max(T, raw_mid))
    fore = min(3.5 * T, max(T, raw_fore))
    min_mid = min(25., max(10., (length - 5) / 2))
    min_fore = min(35., max(20., (length + 15) / 2))
    pm = max(min_mid, pressure(mid))
    pf = max(min_fore, pressure(fore))
    # §4.5.1 interpolates final pressures, each already subject to its own floor.
    weight = 0. if station <= .5 else 1. if station >= .9 else 2.5 * station - 1.25

    def blend(m, f):
        if weight == 0.:
            return m
        if weight == 1.:
            return f
        return m + weight * (f - m)

    # A speed-derived sea parameter can round a few ULPs below its cap.
    mid_at_cap = isclose(mid, 2.5 * T, rel_tol=1.e-15)
    fore_at_cap = isclose(fore, 3.5 * T, rel_tol=1.e-15)
    capped = (weight == 1. or mid_at_cap) and (weight == 0. or fore_at_cap)
    return dict(RINA_aCG_g=acg, RINA_aCG_min_g=baseline, RINA_CB=cb_eff,
                RINA_S_raw_m=blend(raw_mid, raw_fore), RINA_S_m=blend(mid, fore),
                RINA_S_capped=capped, RINA_S_mid_m=mid, RINA_S_fore_m=fore,
                RINA_fore_weight=weight,
                RINA_floor_kPa=blend(min_mid, min_fore),
                RINA_raw_kPa=blend(pressure(mid), pressure(fore)),
                RINA_p_mid_kPa=pm, RINA_p_fore_kPa=pf,
                RINA_p_kPa=blend(pm, pf), **audit), flags


def _bv(loa, lwl, speed, T, B, z0, z_side, station, cb, navigation, zone, service):
    """NR600 Ch 1 Sec 1 Tables 2-3 and Ch 3 Sec 3 §§2.1-2.2. Non-cargo monohull."""
    _choice(service, BV_SERVICE, 'BV non-cargo service')
    lw = .5 * (lwl + loa)
    flags = []
    if service in ('launch', 'seagoing_launch'):
        n = .65 if service == 'launch' else min(.80, .65 + .008 * lw)
        flags.append('BV_SERVICE_OVERRIDES_NAVIGATION')
    else:
        n = NAVIGATION[navigation]
    if service != 'general':
        flags.append('BV_SERVICE_REVIEW')
    cw = .625 * (118 - .36 * lw) * lw * .001
    mid = min(T, (.38 * cw + .3) * n)
    fore = 1.7 * mid * (7.6 / cb**.1 - 6.4)
    # The table names both end stations in adjacent bands. At a shared
    # boundary take the larger adjacent h1. At .70 use the higher deck floor.
    if station <= .25:
        band, h1 = 'aft', 1.1 * mid
    elif station < .70:
        band, h1 = 'middle', mid
    elif station < .85:
        band, h1 = 'transition', (1.4 * mid + .7 * fore) / 2
    else:
        band, h1 = 'forward', fore
    rho_g = 1.025 * 9.81
    bottom = rho_g * (T + h1 - z0)
    phi2 = max(lwl / 120, .42)
    deck = max(5., 17.5*n*phi2) if station < .70 else max(7., 19.6*n*phi2)
    candidates = dict(wave=None,roll=None)
    side = source = None
    if B is not None and z_side is not None:
        candidates = dict(wave=rho_g * (T + h1 - z_side),
                          roll=rho_g * (T + .4 * B * sin(radians(25)) - z_side),
                          deck_min=deck)
        source = max(candidates, key=candidates.get)
        side = min(bottom, candidates[source])
        if bottom < candidates[source]:
            source = 'bottom_cap'
    review_speed = 10 * sqrt(lwl)
    if speed >= review_speed or isclose(speed, review_speed, rel_tol=1.e-15):
        flags.append('BV_PLANING_REVIEW')
    if lwl > 15:
        flags.append('BV_GLOBAL_IF_PLANING')
    return dict(BV_review_kn=review_speed, BV_Cw=cw, BV_h1_m=h1,
                BV_navigation=navigation, BV_service=service,
                BV_navigation_n=n, BV_Lw_m=lw, BV_band=band,
                BV_h1_mid_m=mid, BV_h1_fore_m=fore,
                BV_bottom_kPa=bottom, BV_side_wave_kPa=candidates['wave'],
                BV_side_roll_kPa=candidates['roll'], BV_Pdmin_kPa=deck,
                BV_side_governing=source, BV_side_kPa=side,
                BV_p_kPa=bottom if zone == 'bottom' else side), flags


def calculate(x, only=None):
    """Return audit fields for one common section. Elevations and lengths are m."""
    if not isinstance(x, dict):
        raise ValueError('Enter the vessel and section data.')
    opt = {**DEFAULTS, **x}
    zone = opt.get('zone')
    if only not in (None, 'rina', 'bv'):
        raise ValueError('Choose RINA or Bureau Veritas.')
    if zone not in ('bottom', 'side'):
        raise ValueError('Select a bottom or side panel.')
    # Single-source cases need only the geometry used by that equation.
    required = {'vessel_m', 'speed_kn', 'draft_m', 'block_coefficient', 'station_ratio'}
    if only is None:
        required.update(('bwl_m','z_bottom_m','z0_m','z_side_m'))
    elif only == 'rina':
        required.add('z_bottom_m' if zone=='bottom' else 'z_side_m')
    else:
        required.add('z0_m')
        if zone=='side':
            required.update(('bwl_m','z_side_m'))
    nums = {k: _number(opt.get(k), name) if k in required else None for k, name in (
        ('vessel_m', 'hull length'), ('speed_kn', 'service speed'),
        ('draft_m', 'draft'), ('bwl_m', 'waterline breadth'),
        ('z_bottom_m', 'bottom panel elevation'), ('z0_m', 'section bottom elevation'),
        ('z_side_m', 'side panel elevation'), ('block_coefficient', 'block coefficient'),
        ('station_ratio', 'longitudinal station'))}
    loa, speed = nums['vessel_m'], nums['speed_kn']
    lwl = loa if opt['lwl_m'] in ('', None) else _number(opt['lwl_m'], 'waterline length')
    station, cb = nums['station_ratio'], nums['block_coefficient']
    T, B = nums['draft_m'], nums['bwl_m']
    zb, z0, zs = nums['z_bottom_m'], nums['z0_m'], nums['z_side_m']
    navigation = opt['bv_navigation']
    if not 4 <= lwl <= loa <= 24:
        raise ValueError('Use 4 to 24 m for both lengths. The waterline must fit the hull.')
    if not 0 < speed <= 45:
        raise ValueError('Use a positive service speed up to 45 kn for this study.')
    if T <= 0 or (B is not None and B <= 0):
        raise ValueError('Draft and waterline breadth must be positive.')
    if only == 'rina' and zone == 'bottom' and zb >= T:
        raise ValueError('The bottom panel lower edge must be below the draft.')
    if only == 'bv' and (z0 >= T or (zs is not None and zs < z0)):
        raise ValueError('Keep the section bottom below the draft and at or below the side panel.')
    if only is None and (not z0 <= zb < T or zs < zb):
        raise ValueError('Set section bottom ≤ bottom panel < draft and side panel ≥ bottom panel.')
    if not 0 <= station <= 1:
        raise ValueError('Measure the station forward from the aft perpendicular as a ratio from 0 to 1.')
    if not 0 < cb <= 1:
        raise ValueError('The block coefficient must be greater than zero and at most one.')
    if only != 'rina' and (not isinstance(navigation, str) or navigation not in NAVIGATION):
        raise ValueError('Choose a supported general BV navigation notation.')
    acg = opt['rina_acg_g'] if only != 'bv' else None
    if acg in ('', None):
        acg = None
    else:
        acg = _number(acg, 'RINA design acceleration in g')
        if acg <= 0:
            raise ValueError('Enter a positive acceleration in g or leave it blank.')
    try:
        r, rf, b, bf = {}, [], {}, []
        if only != 'bv':
            r, rf = _rina(lwl, speed, T, zb if zone == 'bottom' else zs, station, cb, acg, opt)
        if only != 'rina':
            b, bf = _bv(loa, lwl, speed, T, B, z0, zs, station, cb, navigation, zone,
                        opt['bv_service'])
    except ArithmeticError as exc:
        raise ValueError('Check vessel dimensions, acceleration and units.') from exc
    result = dict(T_m=T, BWL_m=B, z_bottom_m=zb, z0_m=z0, z_side_m=zs,
                  flags='|'.join(rf + bf) or 'OK', **r, **b)
    if any(isinstance(v, float) and not isfinite(v) for v in result.values()):
        raise ValueError('Check vessel dimensions, acceleration and units.')
    if any(result[k] <= 0 for k in ('RINA_p_kPa','BV_p_kPa') if k in result):
        raise ValueError('The selected vessel inputs produce a nonpositive pressure.')
    return result
