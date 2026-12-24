"""Interactive pressure selection and local thickness comparisons.

Each selected pressure is a separate load case. Manual and single-source
modes use one pressure in both sizing expressions. In multiple-source modes,
the native RINA and BV comparisons use their respective sea pressures.
ISO, TL and LR are pressure-only references. No scantling is calculated for them.
The preset batch design in rules.py is separate.
"""
import json
from math import isfinite, sqrt

if __package__:
    from . import rules, rina, bv, class_pressure, tl_pressure, lr_pressure
else:
    import rules, rina, bv, class_pressure, tl_pressure, lr_pressure

# Canonical values in data files, API responses and FEM calculations are kPa.
# UI/report conversions use the number of kPa in one displayed unit.
KPA_PER_UNIT = {'kPa': 1., 'Pa': .001, 'MPa': 1000., 'bar': 100., 'mbar': .1,
                'psi': 6.894757293168361, 'kgf/cm2': 98.0665, 'N/mm2': 1000.}
_REFERENCE_DEFAULTS = dict(tl_depth_m=None, tl_navigation='un', tl_service='workboat',
                           lr_service='workboat', lr_navigation='g4', lr_hull='hsc')

# IRS-G-DES-12 (2024), Tables 3.3.2.1 (a,b).
# Exact length nodes, limited to the common study scope. Do not extrapolate.
_LENGTHS = (6, 9, 12, 15, 18, 21, 24)
_FACTORS = {
    # speed (kn)   bottom                              side
    10: ((28, 40, 54, 70, 85, 98, 110),      (25, 37, 54, 71, 89, 109, 129)),
    15: ((38, 50, 65, 80, 95, 109, 120),     (26, 38, 55, 72, 90, 110, 130)),
    20: ((51, 66, 82, 97, 112, 125, 138),    (28, 40, 57, 74, 92, 113, 133)),
    25: ((69, 87, 104, 120, 134, 150, 163),  (30, 43, 60, 77, 97, 118, 138)),
    30: ((91, 112, 131, 150, 165, 182, 197), (36, 48, 66, 83, 102, 124, 144)),
    35: ((119, 142, 166, 185, 202, 220, 238),(42, 56, 72, 90, 109, 131, 151)),
    40: ((150, 179, 205, 227, 248, 268, 287),(51, 63, 80, 98, 118, 140, 160)),
    45: ((185, 219, 251, 275, 298, 320, 342),(61, 73, 90, 108, 128, 150, 171)),
}
_LABELS = {
    'length_mm': 'Panel length', 'width_mm': 'Panel width', 'thickness_mm': 'Thickness',
    'pressure_kpa': 'Manual pressure', 'vessel_m': 'Vessel length',
    'speed_kn': 'Vessel speed', 'draft_m': 'Draft', 'bwl_m': 'Waterline breadth',
    'z_bottom_m': 'Bottom panel elevation', 'z0_m': 'Section bottom elevation',
    'z_side_m': 'Side panel elevation', 'tl_depth_m': 'TL deck height', 'lwl_m': 'Waterline length',
}
_HULL_KEYS = ('vessel_m', 'speed_kn', 'draft_m', 'bwl_m', 'z_bottom_m', 'z0_m', 'z_side_m')


def _number(key, raw):
    if not isinstance(raw, bool):
        try:
            val = float(raw)
            if isfinite(val):
                return val
        except (ValueError, TypeError, OverflowError):
            pass
    raise ValueError(f'{_LABELS.get(key, key)} must be a finite number.')


def _positive(key, raw):
    val = _number(key, raw)
    if val <= 0:
        raise ValueError(f'{_LABELS[key]} must be positive.')
    return val


def _normalize_settings(x):
    # Active fields have already passed the selected calculators' validation.
    # Convert saved numeric strings to numbers as for the main hull fields.
    # Never carry malformed, unused settings into the result or its JSON export.
    for key in ('lwl_m', 'station_ratio', 'block_coefficient', 'rina_acg_g',
                'iso_mass_kg', 'iso_chine_m', 'iso_beta_deg', 'iso_tc_m',
                'iso_zq_m', 'iso_zc_m', 'tl_depth_m'):
        if key in x:
            try:
                x[key] = _number(key, x[key])
            except ValueError:
                x[key] = None
    for key, default in {**class_pressure.DEFAULTS, **_REFERENCE_DEFAULTS}.items():
        if isinstance(default, str) and not isinstance(x[key], str):
            x[key] = None


def _reference_load(x, warnings):
    """Midship comparators share the published batch pressure implementations."""
    mode, zone = x['pressure_mode'], x['zone']
    length = _positive('lwl_m', x['lwl_m'])
    if length > _positive('vessel_m', x['vessel_m']):
        raise ValueError('Waterline length must not exceed hull length.')
    hull = dict(T_m=x['draft_m'], z0_m=x['z0_m'], z_bottom_m=x['z_bottom_m'],
                z_side_m=x['z_side_m'], block_coefficient=x['block_coefficient'],
                station_ratio=x['station_ratio'])
    # The batch API requires an area label. Neither midship formula applies
    # an inshore/offshore multiplier. LR service factors use the selected inputs.
    if mode == 'tl':
        hull.update(tl_navigation=x['tl_navigation'], tl_service=x['tl_service'])
        explicit = x['tl_depth_m'] not in (None, '')
        if explicit:
            hull['H_m'] = _positive('tl_depth_m', x['tl_depth_m'])
        result = tl_pressure.calculate(length, x['speed_kn'], zone, hull, 'inshore', x['width_mm'])
        if explicit:
            result['TL_H_source'] = 'entered'
        else:
            warnings.append(f"TL deck height H assumed {result['TL_H_m']:.3f} m from draft and synthetic freeboard. Verify the hull geometry.")
        warnings.append('Türk Loydu 2019 uses midship p1 only. Navigation and service are recorded without a pressure reduction. No planing p2, impact or TL thickness checks.')
        if 'TL_HIGH_SPEED_REVIEW' in result['TL_flags']:
            warnings.append('TL high-speed craft require a separate review.')
    else:
        hull.update({k: x[k] for k in ('lr_service', 'lr_navigation', 'lr_hull')})
        result = lr_pressure.calculate(length, x['speed_kn'], zone, hull, 'inshore', x['width_mm'])
        warnings.append('LR-RU-005 July 2026, midship shell only. Plating assumes δf = 1. No impact, LR thickness or approval check.')
        if zone == 'side':
            warnings.append('Table 3.3.1 interpreted as PSP = paired PBP. Side elevation is diagnostic only.')
        if 'LR_MOTION_SPECIAL_REVIEW' in result['LR_flags']:
            warnings.append('LR requires separate motion review at this speed-to-length ratio.')
    if not (isfinite(result[mode.upper() + '_p_kPa']) and result[mode.upper() + '_p_kPa'] > 0):
        raise ValueError('The reference pressure must be finite and positive.')
    return result


def _factor(x):
    L, V = x['vessel_m'], x['speed_kn']
    if L not in _LENGTHS or V not in _FACTORS:
        return None
    if L in rules.LENGTHS and V in rules.PF:
        return rules.PF[V][x['zone']][rules.LENGTHS.index(L)]
    return _FACTORS[V][int(x['zone'] == 'side')][_LENGTHS.index(L)]


def _preview(payload):
    if not isinstance(payload, dict):
        raise ValueError('Enter panel and pressure inputs.')
    mode = payload.get('pressure_mode', 'manual')
    zone = payload.get('zone', 'bottom')
    unit = payload.get('pressure_unit', 'kPa')
    if not isinstance(unit, str) or unit not in KPA_PER_UNIT:
        raise ValueError('Select a supported pressure unit.')
    if mode not in ('manual', 'rina', 'bv', 'both', 'iso', 'all', 'tl', 'lr'):
        raise ValueError('Select a supported pressure source.')
    if zone not in ('bottom', 'side'):
        raise ValueError('Select bottom or side.')
    a, s, t = [_positive(k, payload.get(k)) for k in ('length_mm', 'width_mm', 'thickness_mm')]
    if s > a:
        raise ValueError('Use the longer span as length and the shorter span as width.')
    if mode == 'manual':
        p_manual = _positive('pressure_kpa', payload.get('pressure_kpa'))
    else:
        p_manual = None
    x = dict(length_mm=a, width_mm=s, thickness_mm=t, pressure_mode=mode, zone=zone,
             pressure_kpa=p_manual, pressure_unit=unit)
    warnings = []
    use_class = mode in ('rina', 'bv', 'both', 'all')
    use_iso = mode in ('iso', 'all')
    for field in _HULL_KEYS:
        try:
            x[field] = _number(field, payload.get(field))
        except ValueError:
            if mode in ('both','all') or (use_iso and field == 'vessel_m'):
                raise
            x[field] = None
    for field, default in {**class_pressure.DEFAULTS, **_REFERENCE_DEFAULTS}.items():
        x[field] = payload.get(field, default)
    if use_iso:
        try:
            from . import iso_pressure
        except ImportError:
            import iso_pressure
        for field, default in iso_pressure.DEFAULTS.items():
            x[field] = payload.get(field,default)
        x['iso_speed_kn'] = payload.get('iso_speed_kn')
        iso = iso_pressure.calculate(x)
        x['iso_speed_kn'] = iso['details']['ISO_speed_kn']
        if not (isfinite(iso['pressure_kpa']) and iso['pressure_kpa']>0):
            raise ValueError('The ISO reference pressure must be positive.')
        warnings.extend(iso['warnings'])
        if x['iso_speed_kn'] != x['speed_kn'] and x['speed_kn'] is not None:
            warnings.append('The ISO declared maximum speed differs from the service speed. Interpret the two load conditions separately.')
    else:
        iso = None
    # Keep a blank LWL visible to ISO so its assumption is reported.
    if x['lwl_m'] in ('', None):
        x['lwl_m'] = x['vessel_m']
    use_reference = mode in ('tl', 'lr')
    try:
        hydro = _reference_load(x, warnings) if use_reference else class_pressure.calculate(x)
    except (ValueError, ArithmeticError) as err:
        if mode in ('rina','bv'):
            # Preserve optional estimates for complete historical inputs. Missing
            # data for an unselected method cannot block the active load.
            hydro = class_pressure.calculate(x, only=mode)
        elif use_class or use_reference:
            raise
        else:
            hydro = {}
            if any(x[k] is not None for k in _HULL_KEYS):
                warnings.append('RINA and BV sea pressure estimates omitted. ' + str(err))
    empirical = {'rina': hydro.get('RINA_p_kPa'), 'bv': hydro.get('BV_p_kPa')}
    if use_reference:
        empirical[mode] = hydro[mode.upper() + '_p_kPa']
    if iso:
        empirical['iso']=iso['pressure_kpa']
    order={'manual':['manual'],'rina':['rina'],'bv':['bv'],'iso':['iso'],
           'both':['rina','bv'],'all':['rina','bv','iso'],'tl':['tl'],'lr':['lr']}[mode]
    names={'manual':'Manual','rina':'RINA','bv':'Bureau Veritas','iso':'ISO 12215-5',
           'tl':'Türk Loydu 2019 · p1','lr':'Lloyd’s Register 2026 · shell'}
    loads=[dict(id=k,label=names[k],pressure_kpa=p_manual if k=='manual' else empirical[k]) for k in order]
    if mode=='all' and zone=='side':
        z_class=hydro['z_side_m']-hydro['T_m']
        z_iso=iso['details']['ISO_ZQ_m']
        if z_iso is not None and abs(z_class-z_iso)>1e-6:
            warnings.append(f'Side heights above waterline differ. Class lower edge {z_class:.3f} m, ISO ZQ {z_iso:.3f} m. Verify the reference points for the same panel.')
    if use_class:
        flags = hydro['flags'].split('|')
        if 'rina' in order:
            if 'RINA_ACG_GT_2G' in flags or 'RINA_ACG_EQ_2G' in flags:
                warnings.append(f"RINA reference acceleration is {hydro['RINA_aCG_g']:.2f} g. Review the 2 g operating limit and the speed–sea state envelope.")
            if 'RINA_ACG_RAISED' in flags:
                warnings.append('RINA design acceleration was raised to the applicable service minimum.')
            if 'RINA_HDPE_PILOT_BASIS' in flags:
                warnings.append('RINA uses the HDPE pilot-service basis for this comparison.')
            if 'RINA_ACG_USER_ONLY' in flags:
                warnings.append('RINA uses the entered design acceleration. No automatic minimum is available for this combination.')
            if 'RINA_SMALL_TUG_REVIEW' in flags:
                warnings.append('Review small-tug applicability and verify the 49.05 kN maximum bollard pull.')
            if 'RINA_RESEARCH_ONLY' in flags:
                warnings.append('This RINA case is a research comparison. Verify service, navigation and design acceleration before interpreting the pressure.')
            if hydro.get('RINA_S_capped'):
                warnings.append('The RINA sea parameter reaches its draft cap. Higher speed alone will not raise this pressure.')
            if float(x['block_coefficient'])>.5 and float(x['station_ratio'])>.5:
                warnings.append('RINA uses a maximum block coefficient of 0.50 in the forward term.')
        if 'bv' in order:
            if 'BV_SERVICE_REVIEW' in flags:
                service_notes = {
                    'tug': 'BV tug loads require a moulded draft of at least 0.85 times moulded depth. This check is external.',
                    'dredger': 'BV navigation loads only. Check the dredging draft and dredging coefficient separately.',
                }
                warnings.append(service_notes.get(hydro.get('BV_service'),
                                'The selected BV service requires additional checks outside the local pressure formula.'))
            if 'BV_SERVICE_OVERRIDES_NAVIGATION' in flags:
                warnings.append('The selected BV service overrides the navigation factor.')
            if 'BV_PLANING_REVIEW' in flags:
                warnings.append('A planing hull at this speed requires individual BV consideration.')
            if 'BV_GLOBAL_IF_PLANING' in flags:
                warnings.append('For planing above 15 m LWL, check global hull-girder buckling separately.')
    # Never substitute the last selected load for BV in a three-source run.
    p_r=loads[0]['pressure_kpa']
    p_b=empirical['bv'] if mode in ('both','all') else p_r
    r = rina.calculate(zone,a,s,p_r,E=rules.E,Reh=rules.REH)
    b = bv.calculate(zone,a,s,p_b,yield_mpa=rules.REH)
    # RINA RES27 (2025), Part B, Ch 5, Sec 3, 2.1.6. Use the actual input thickness.
    w_rina = r['mu2'] * (p_r / 1000.) * s**4 / (32.*rules.E*t**3)
    pf = _factor(x)
    ti = None
    if pf is not None:
        L = x['vessel_m']
        ti = .72 * (s / 1000.) * sqrt(pf/(6.7*L)) * (14. + 3.6 * L)
        pf_note = f'PF = {pf}. Thickness depends on vessel length, speed and spacing. Applied pressure is independent.'
    else:
        pf_note = ('Available at lengths 6 to 24 m in 3 m increments and speeds 10 to 45 kn '
                   'in 5 kn increments. No interpolation.')
    note = {'manual': 'Common manual pressure.', 'both': 'Own sea pressure.', 'all':'Own sea pressure.',
            'iso':'Common ISO reference applied to this formula for comparison only.',
            'tl':'Common TL 2019 midship p1 pressure for comparison only.',
            'lr':'Common LR SSC 2026 midship shell pressure for comparison only.',
            'rina': 'Common RINA pressure.', 'bv': 'Common BV pressure.'}[mode]
    records=[
        dict(name='RINA', pressure_kpa=p_r, thickness_mm=r['thickness_mm'],
             governing=r['governing'], margin_mm=t-r['thickness_mm'], deflection_mm=w_rina,
             limit_mm=r['deflection_limit_mm'], allowable_mpa=r['sigma_allow_mpa'],
             note=note+' Deflection uses the entered thickness and fixed edges.'),
        dict(name='Bureau Veritas', pressure_kpa=p_b, thickness_mm=b['thickness_mm'],
             governing=b['governing'], margin_mm=t-b['thickness_mm'], deflection_mm=None,
             limit_mm=None, allowable_mpa=b['allowable_mpa'],
             note=note+' Local check includes the 10 mm minimum.'),
        dict(name='IRS', pressure_kpa=None, thickness_mm=ti,
             governing='empirical' if ti is not None else 'unavailable',
             margin_mm=t-ti if ti is not None else None, deflection_mm=None,
             limit_mm=None, allowable_mpa=None, note=pf_note),
    ]
    if t >= 0.2*s:
        warnings.append('The section is thick relative to its width. Review plate-formula applicability.')
    details = dict(hydro, E_MPa=rules.E, Reh_MPa=rules.REH, IRS_BKI_PF=pf,
                   RINA_t_strength_mm=r['strength_mm'], RINA_t_deflection_mm=r['deflection_mm'],
                   RINA_mu=r['mu'], RINA_mu2=r['mu2'], BV_t_strength_mm=b['strength_mm'],
                   BV_t_min_mm=b['minimum_mm'], BV_mu=b['mu'], BV_ageing=b['ageing'],
                   scope='Local plate screening for sheet-built HDPE monohulls only. No transient impact response, weld, global or class approval check.')
    if any(v['thickness_mm'] is not None and v['thickness_mm']<=0 for v in records):
        raise ValueError('Check the panel dimensions and pressure units.')
    cross=[]
    if mode=='all':
        # Reuse the common-pressure case so that those two calculations agree exactly.
        peer=_preview(dict(payload,pressure_mode='iso'))
        cross=peer['rules'][:2]
    _normalize_settings(x)
    result = dict(inputs=x, loads=loads, rules=records, warnings=warnings,iso=iso,iso_cross=cross,
                  empirical=empirical, details=details)
    try:
        json.dumps(result,allow_nan=False)
    except (OverflowError, ValueError, TypeError) as exc:
        raise ValueError('Check dimensions and units. A result is outside the numerical range.') from exc
    return result


def preview(payload: dict) -> dict:
    """Return a normalized, serializable load and rule comparison, without running FEM."""
    try:
        return _preview(payload)
    except ArithmeticError as exc:
        raise ValueError('Check dimensions and units. A result is outside the numerical range.') from exc
