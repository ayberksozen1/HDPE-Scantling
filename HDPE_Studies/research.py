"""Fixed midship comparison for a sheet-built PE100 utility workboat.

All pressures are equivalent quasi-static research components. No impact
peaks are passed into the common five-second ramp. No claim of class approval.
"""
from collections import Counter
import math

import bv
import class_pressure
import rules
import tl_pressure
import lr_pressure

SOURCES = {'R':'RINA', 'B':'BV', 'T':'TL', 'L':'LR', 'I':'IRS_BKI'}
AREAS = ('inshore','offshore')
PLATES = {'inshore':'RBI','offshore':'BI'}
LOADS = {'inshore':'RBTL','offshore':'BTL'}


def _offshore(base, hull):
    """Recalculate both sea pressure and its native BV plate. No RINA carryover."""
    r = {k:v for k,v in base.items() if not k.startswith(('RINA_', 'BV_'))}
    L, V, zone, s = (r[k] for k in ('L_m','speed_kn','zone','s_mm'))
    load = class_pressure.calculate(dict(
        vessel_m=L, lwl_m=L, speed_kn=V, zone=zone, draft_m=hull['T_m'],
        z0_m=hull['z0_m'], z_side_m=hull['z_side_m'], bwl_m=hull['BWL_m'],
        bv_navigation='unrestricted', station_ratio=.5), only='bv')
    r.update({k:v for k,v in load.items() if k.startswith('BV_')})
    b = bv.calculate(zone, rules.SPAN, s, r['BV_p_kPa'], yield_mpa=rules.REH)
    f = rules.PF[V][zone][rules.LENGTHS.index(L)]
    r.update(BV_allow_MPa=b['allowable_mpa'], BV_t_strength_mm=b['strength_mm'],
             BV_t_min_mm=b['minimum_mm'], BV_governing=b['governing'],
             BV_t_mm=b['thickness_mm'], flags=load['flags'],
             IRS_BKI_t_mm=.72*(s/1000.)*math.sqrt(f/(6.7*L))*(14+3.6*L),
             override_id='', basis='illustrative_midship_quasistatic')
    return r


def expand(baseline):
    """Expand the verified historical inshore seed once per scenario, not per pair."""
    seeds=[r for r in baseline if r['pair']=='RR']
    if len(seeds)!=120 or len({r['case_id'] for r in seeds})!=120:
        raise ValueError('Expected 120 distinct baseline scenarios.')
    result=[]
    for area in AREAS:
        for base in seeds:
            L,V,zone,s=(base[k] for k in ('L_m','speed_kn','zone','s_mm'))
            hull={k:base[k] for k in rules.HULL_HEADER[1:]}
            # Keep the synthetic height and its assumption flag together.
            tl = tl_pressure.calculate(L,V,zone,hull,area,s)
            r=dict(base, BV_navigation_n=.8) if area=='inshore' else _offshore(base,hull)
            sc=('' if area=='inshore' else 'O-')+base['case_id'][:-3]
            r.update(area=area, scenario=sc, station_ratio=.5,
                     mission='utility_workboat', H_m=tl['TL_H_m'],
                     H_basis='assumed freeboard 0.60 + 0.025*(L-6) m',
                     RINA_scope='moderate / pilot S' if area=='inshore' else 'out_of_scope',
                     BV_navigation='coastal' if area=='inshore' else 'unrestricted',
                     IRS_BKI_scope='empirical reference only / no area factor')
            r.update(tl)
            r.update(lr_pressure.calculate(L,V,zone,hull,area,s))
            for load in LOADS[area]:
                p=r[SOURCES[load]+'_p_kPa']
                if p is None and load in 'TL':
                    continue
                for plate in PLATES[area]:
                    t=r[SOURCES[plate]+'_t_mm']
                    if any(isinstance(v,bool) or not math.isfinite(v) or v<=0 for v in (p,t)):
                        raise ValueError('Invalid thickness or pressure at '+sc)
                    bits=[x for x in r['flags'].split('|') if x!='OK']
                    if load in 'TL':
                        bits.extend(r.get(SOURCES[load]+'_flags','').split('|'))
                        bits.append(SOURCES[load]+'_PRESSURE_ONLY')
                    if plate=='I':
                        bits.append('IRS_BKI_EMPIRICAL')
                    kind='native' if load==plate else ('empirical' if plate=='I' else 'cross')
                    result.append(dict(r,case_id=sc+'-'+load+plate,pair=load+plate,
                        pressure_source=SOURCES[load],thickness_source=SOURCES[plate],
                        comparison=kind, flags='|'.join(dict.fromkeys(filter(None,bits))) or 'OK',
                        t_mm=t,p_kPa=p))
    if len({r['case_id'] for r in result})!=len(result):
        raise ValueError('Non-unique pressure/plate combination ID.')
    return result


def panel_key(r):
    return r['s_mm'],float(r['t_mm']),float(r['p_kPa'])


def representatives(rows):
    """Fixed anchors plus distinct flexible and stiff cases over all 12 panel strata."""
    lookup={r['case_id']:r for r in rows}
    picks,used={},set()
    def choose(r,reason):
        key=panel_key(r)
        if key in used:
            return False
        used.add(key)
        picks[r['case_id']]=reason
        return True
    for s in rules.SPACINGS:
        for pair in ('RR','BB'):
            choose(lookup[f'20-09D{s}-{pair}'],'pilot')
    for area in AREAS:
        for zone in rules.ZONES:
            for s in rules.SPACINGS:
                sub=[r for r in rows if r['area']==area and r['zone']==zone and r['s_mm']==s]
                for reason,score in [('flexible',lambda r:r['p_kPa']*s**4/r['t_mm']**3),
                                     ('thick',lambda r:r['t_mm'])]:
                    for r in sorted(sub,key=score,reverse=True):
                        if choose(r,reason+' / '+area+' / '+zone):
                            break
    # Exercise each available pressure component even if BV governs both extrema.
    for letter in ('T','L'):
        for zone in rules.ZONES:
            sub=[r for r in rows if r['pair'][0]==letter and r['zone']==zone]
            for r in sorted(sub,key=lambda r:r['p_kPa']/r['t_mm'],reverse=True):
                if choose(r,'pressure / '+SOURCES[letter]+' / '+zone):
                    break
    return picks


def lr_audit(rows):
    """One pressure record per station and area, without plate or solver duplicates."""
    audit = {}
    for r in rows:
        if r['pressure_source'] != 'LR':
            continue
        row = {k:r[k] for k in ('scenario','area','L_m','speed_kn','zone','s_mm',
                                'station_ratio','T_m','z_bottom_m','z_side_m')}
        row.update({k:v for k,v in r.items() if k.startswith('LR_')})
        if audit.setdefault(r['scenario'],row) != row or r['p_kPa'] != r['LR_p_kPa']:
            raise ValueError('Inconsistent LR inputs at '+r['scenario'])
    return list(audit.values())


def coverage(rows):
    groups={r['scenario']:r for r in rows}
    out=[]
    for sc,r in groups.items():
        for code in 'RBTL':
            source=SOURCES[code]
            p=r.get(source+'_p_kPa')
            if p is None:
                state='outside HDPE scope' if code=='R' else r.get(source+'_status','unavailable')
            else:
                state={'R':'moderate sea component','B':'local sea component',
                       'T':'p1 only','L':r.get('LR_status','shell component')}[code]
            out.append(dict(scenario=sc,area=r['area'],L_m=r['L_m'],speed_kn=r['speed_kn'],
                zone=r['zone'],s_mm=r['s_mm'],source=source,pressure_kPa=p,status=state,
                enabled=p is not None,plate_count=len(PLATES[r['area']]) if p is not None else 0))
    return out
