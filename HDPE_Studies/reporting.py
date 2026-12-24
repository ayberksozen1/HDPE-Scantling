"""Numerical checks and compact, traceable return archive. No network operations."""
import csv, json, os, sys, shutil, platform, tempfile, time, zipfile, math
from pathlib import Path
from collections import Counter, defaultdict
from study import ROOT, MODELS, INPUTS, spec, key, digest, fingerprint
import execution as ex
import research

NOTICE = 'Research use only. Results may contain errors. Do not use for production or construction.'


def csvwrite(p,rows,names=None):
    if names is None:
        names=list(dict.fromkeys(k for r in rows for k in r))
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=names,lineterminator='\n')
        writer.writeheader();writer.writerows(rows)

def delta(a,b):
    if abs(b)<1e-10:return None
    return abs((a-b)/b)*100
def comparison(row,model,stats,mode,support='clamped'):
    if mode=='time' and 'area' in row:configs=[(4,10),(4,20),(4,40)];names=['n10','n20','n40']
    elif mode=='time':configs=[(3,10),(3,20)];names=['n10','n20']
    elif mode=='z':configs=[(6,10),(3,10),(5,10)];names=['Z2','Z4','Z6']
    else:configs=[(2,10),(3,10),(4,10)];names=['M2','M3','M4']
    ids=[key(spec(row,model,m,n,support)) for m,n in configs]
    q=[stats.get(i) for i in ids]
    report=dict(case_id=row['case_id'],model=model,s_mm=row['s_mm'],p_kPa=row['p_kPa'],t_mm=row['t_mm'],
                comparison=mode,m3_job_id=key(spec(row,model,support=support)),screen='INCOMPLETE')
    report.update(area=row.get('area'),pair=row.get('pair'),series_id=ids[0] if mode=='time' else ids[1],
                  mesh_basis='M4' if mode=='time' and 'area' in row else ('M3' if mode!='in_plane' else 'M2/M3/M4'))
    for param,name in [('w_mid_mm','w'),('max_abs_by_MPa','by'),('max_abs_bx_MPa','bx'),
                       ('max_von_mises_MPa','vm'),('final_max_r_pct','r')]:
        samples=[i.get(param) if i else None for i in q]
        for tag,value in zip(names,samples):
            report[name+'_'+tag]=value
        report[name+'_delta_pct']=delta(*samples[-2:]) if None not in samples[-2:] else None
        if len(samples)>2 and None not in samples[:2]:
            report[name+'_delta_coarse_pct']=delta(*samples[:2])
    values=[report[x+'_delta_pct'] for x in ('w','by','bx')]
    if all(q) and None not in values:
        bounds=[1.,2.,2.] if mode=='time' else [2.,5.,5.]
        check=any(a>b+1.e-12 for a,b in zip(values,bounds))
        if mode=='time' and len(names)==3:
            # The matrix uses 10 steps. Its own error relative to 40 matters too.
            for code,bound in zip(('w','by','bx'),bounds):
                change=delta(report[code+'_n10'],report[code+'_n40'])
                report[code+'_matrix_vs_n40_pct']=change
                check=check or change is None or change>bound+1.e-12
        report['screen']='CHECK' if check else 'WITHIN_TARGET'
    return report

CHECK_FILES=('verification.json','relaxation.csv')
CHECK_FIGURES=('verification_report.pdf','solver_checks.png','coupon_comparison.png','extended_checks.png')
CHECK_RAW=('patch.csv','input_sha256.json')+tuple(f'{law}/{file}' for law in ('LIN','NL')
                                                 for file in ('summary.json','history.csv','field.npz'))

def _copy_checks(source,out,record,messages):
    """The exported evidence must support the PASS status, including on collect."""
    if record.get('verification_status') not in ('PASS','FAIL'):
        # An interruption before the verifier starts can leave an older report on disk.
        return record
    try:
        for name in CHECK_FILES:
            if (source/name).is_file():
                shutil.copyfile(source/name,out/name)
        if 'figure_sha256' in record:
            for name in CHECK_FIGURES+CHECK_RAW:
                (out/name).parent.mkdir(parents=True,exist_ok=True)
                if digest(source/name)!=record['figure_sha256'][name]:
                    raise ValueError('A verification file has changed.')
                shutil.copyfile(source/name,out/name)
            shutil.copyfile(ROOT/'VERIFICATION.md',out/'VERIFICATION.md')
        if record.get('verification_status')!='PASS':
            return record
        hashes={name:digest(out/name) for name in CHECK_FILES}
        if hashes!=record.get('verification_sha256'):
            raise ValueError('Cannot match the verification files to this run.')
        checks=ex.read_json(out/'verification.json')
        required=('patch','qlv_integration','LIN','NL')
        if 'figure_sha256' in record:
            required+=('bending','rotation','qlv_creep')
        if checks['passed'] is not True or any(checks[k]['passed'] is not True for k in required):
            raise ValueError('One or more numerical checks did not pass.')
        with (out/'relaxation.csv').open(encoding='utf-8-sig',newline='') as f:
            counts=Counter(r['group'] for r in csv.DictReader(f,strict=True))
        if not counts or counts!={k:v['n_points'] for k,v in checks['yan23_data'].items()}:
            raise ValueError('Relaxation data do not match the verification summary.')
    except (OSError,ValueError,KeyError,TypeError,AttributeError,csv.Error) as exc:
        messages.append('Missing or invalid verification evidence. Re-run the study. '+str(exc))
        return dict(record,verification_status='MISSING_OR_INVALID')
    return record

def _comparisons(out, responses):
    """Hold the actual plate fixed when swapping pressure. Report area effects separately."""
    index={(q['scenario'],q['model'],q['pair']):q for q in responses}
    loads,areas=[],[]
    for q in responses:
        sc,model,pair=q['scenario'],q['model'],q['pair']
        def contrast(ref):
            line=dict(case_id=q['case_id'],reference_id=ref['case_id'],model=model,
                area=q['area'],pressure_source=q['pressure_source'],thickness_source=q['thickness_source'],
                job_id=q['job_id'],reference_job_id=ref['job_id'],same_solve=q['job_id']==ref['job_id'],
                same_plate=q['t_mm']==ref['t_mm'])
            for k in ('p_kPa','t_mm','w_mid_mm','max_abs_by_MPa','max_abs_bx_MPa','max_von_mises_MPa'):
                if k not in q or k not in ref:continue
                line[k]=q[k]
                line[k+'_ref']=ref[k]
                line[k+'_pct']=100*(q[k]/ref[k]-1) if ref[k] else None
            return line
        ref=index.get((sc,model,'B'+pair[1]))
        if ref and pair[0]!='B':
            row=contrast(ref)
            if not row['same_plate']:raise ValueError('Plate changed during pressure contrast')
            loads.append(row)
        if q['area']=='offshore':
            ref=index.get((sc.removeprefix('O-'),model,pair))
            if ref:areas.append(contrast(ref))
    if loads:csvwrite(out/'pressure_effect_vs_BV.csv',loads)
    if areas:csvwrite(out/'offshore_vs_inshore.csv',areas)


def support_summary(bounds):
    """Clamped and simply supported bounds by area, pair and model, one row per group."""
    groups=defaultdict(list)
    for q in bounds:groups[(q['area'],q['zone'],q['pair'],q['model'])].append(q)
    rows=[]
    for (area,zone,pair,model),v in sorted(groups.items()):
        ratio=sorted(q['simple_over_clamped'] for q in v)
        mid=len(ratio)//2
        rows.append(dict(area=area,zone=zone,pair=pair,model=model,panels=len(v),
                         ratio_min=ratio[0],ratio_median=ratio[mid] if len(ratio)%2 else (ratio[mid-1]+ratio[mid])/2,
                         ratio_max=ratio[-1],
                         clamped_above_limit=sum(q['clamped_over_2p5pct_s']>1 for q in v),
                         simple_above_limit=sum(q['simple_over_2p5pct_s']>1 for q in v)))
    return rows


def acceptance(responses):
    """Share of solved panels above the RINA deflection guide (w > 0.025 s), by area, pair and model."""
    groups=defaultdict(list)
    for q in responses:
        groups[(q['area'],q['pair'],q['pressure_source'],q['thickness_source'],q['model'])].append(q['w_over_2p5pct_s'])
    rows=[]
    for (area,pair,load,plate,model),v in sorted(groups.items()):
        v=sorted(v)
        rows.append(dict(area=area,pair=pair,pressure_source=load,thickness_source=plate,model=model,
                         panels=len(v),above_limit=sum(x>1 for x in v),share_above_pct=100*sum(x>1 for x in v)/len(v),
                         median_ratio=v[len(v)//2] if len(v)%2 else (v[len(v)//2-1]+v[len(v)//2])/2,max_ratio=v[-1]))
    return rows


def _publish(out,zipname):
    """Publish only a checked archive and retain the last complete run across retries."""
    with tempfile.TemporaryDirectory(dir=zipname.parent) as temp:
        tmp=Path(temp)/'new.zip'
        with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            for p in sorted(out.rglob('*')):
                if p.is_file():z.write(p,p.relative_to(out).as_posix())
        with zipfile.ZipFile(tmp) as z:
            if z.testzip():raise OSError('ZIP validation failed')
        if zipname.is_file():
            backup=zipname.parent/'work'/(zipname.stem+'_previous.zip')
            backup.parent.mkdir(exist_ok=True)
            try:
                with zipfile.ZipFile(zipname) as z:
                    was_complete=json.loads(z.read('run.json'))['complete'] is True and z.testzip() is None
            except (zipfile.BadZipFile,ValueError,KeyError,TypeError):
                was_complete=False
            if was_complete or not backup.exists():
                saved=Path(temp)/'previous.zip'
                shutil.copyfile(zipname,saved)
                saved.replace(backup)
        tmp.replace(zipname)

def make(out,plan,cache,record,verification,hardware,zipname,run_error=''):
    import numpy as np, scipy
    rows=plan.rows; out.mkdir(exist_ok=True,parents=True)
    stats={}; status={}; jobs=[]; fields={}; messages=[]
    if run_error:messages.append(run_error)
    for uid,j in plan.jobs.items():
        data=ex.load(cache,j)
        state='DONE' if data else 'PENDING'
        if data:stats[uid]=data
        elif (cache/uid/'error.json').is_file():
            state='ERROR'
            try:messages.append(uid+' '+json.loads((cache/uid/'error.json').read_text(encoding='utf-8'))['message'])
            except (OSError,ValueError,KeyError,TypeError):messages.append(uid+' unknown error')
        elif (cache/uid/'done.json').is_file():
            state='CORRUPT';messages.append(uid+' checksum or parameter mismatch')
        status[uid]=state
        jobs.append(dict(job_id=uid,status=state,s_mm=j[0],h_mm=j[1],pressure_kPa=j[2],level=j[3],law=j[4],steps=j[5],**(data or {})))
    if jobs:csvwrite(out/'jobs.csv',jobs)
    if plan.links:csvwrite(out/'case_map.csv',[dict(**r,status=status[r['job_id']]) for r in plan.links])
    if rows:
        csvwrite(out/'inputs_resolved.csv',rows)
        common={r['scenario']:r for r in rows if r['pair']=='BB'}
        omit=('case_id','pair','p_kPa','t_mm','pressure_source','thickness_source','comparison')
        csvwrite(out/'scantlings.csv',[{k:v for k,v in r.items() if k not in omit} for r in common.values()])
        csvwrite(out/'pressure_coverage.csv',research.coverage(rows))
        csvwrite(out/'lr_audit.csv',research.lr_audit(rows))
        hulls={r['L_m']:{k:r[k] for k in ('L_m','T_m','z_bottom_m','z0_m','BWL_m','z_side_m','H_m','H_basis')} for r in rows}
        csvwrite(out/'research_hulls.csv',list(hulls.values()))
    responses=[];wide=[];meshes=[];timechecks=[];zchecks=[];bounds=[]
    for r in plan.main:
        name=r['case_id']
        record0={z:r[z] for z in ('case_id','area','scenario','speed_kn','L_m','zone','s_mm','pair','pressure_source','thickness_source','comparison','t_mm','p_kPa','flags','basis','override_id')}
        if r['pressure_source']=='LR':
            record0.update({k:r[k] for k in ('LR_edition','LR_PBP_kPa','LR_PSP_kPa',
                                             'LR_local_factored_kPa','LR_delta_f','LR_omega')})
        record0['mesh']=4
        rw=record0.copy()
        for model in MODELS:
            uid=key(spec(r,model,4,support=plan.support));data=stats.get(uid)
            rw[model+'_id']=uid;rw[model+'_status']=status[uid]
            if data:
                desc={**record0,"job_id":uid,**data}
                desc['w_over_t']=data['w_mid_mm']/r['t_mm']
                desc['RINA_w_over_limit']=data['w_mid_mm']/r['RINA_limit_mm'] if r['pair']=='RR' else None
                # The RINA serviceability ratio (2.5% of spacing) for every pressure and plate pair.
                desc['w_over_2p5pct_s']=data['w_mid_mm']/(.025*r['s_mm'])
                desc['edge_support']=plan.support
                responses.append(desc)
                if plan.support!='clamped':
                    # Pair with the clamped solve of the same panel when it is already in the cache.
                    cid=key(spec(r,model,4))
                    base=ex.load(cache,spec(r,model,4),check=False)
                    if base:
                        wc,ws,limit=base['w_mid_mm'],data['w_mid_mm'],.025*r['s_mm']
                        bounds.append(dict({k:r[k] for k in ('case_id','area','scenario','speed_kn','L_m','zone','s_mm','pair',
                                                            'pressure_source','thickness_source','t_mm','p_kPa')},
                                           model=model,clamped_job_id=cid,simple_job_id=uid,
                                           w_clamped_mm=wc,w_simple_mm=ws,simple_over_clamped=ws/wc,
                                           clamped_over_2p5pct_s=wc/limit,simple_over_2p5pct_s=ws/limit,
                                           vm_clamped_MPa=base['max_von_mises_MPa'],vm_simple_MPa=data['max_von_mises_MPa']))
                for k in ('w_mid_mm','w_over_s_pct','max_abs_by_MPa','max_abs_bx_MPa','r_max_pct','peak_gp_r_band','max_imbalance_N'):
                    rw[model+'_'+k]=data[k]
                if model=='NL':fields[name]=cache/uid/'field.npz'
            if name in plan.series:
                v=comparison(r,model,stats,'in_plane',plan.support)
                v['selection']=plan.series[name];meshes.append(v)
            if name in plan.z_ids:zchecks.append(comparison(r,model,stats,'z',plan.support))
            if name in plan.time_ids and model=='QLV':timechecks.append(comparison(r,model,stats,'time',plan.support))
        if all(rw[k+'_status']=='DONE' for k in MODELS):
            rw['QLV_minus_NL_pct']=100*(rw['QLV_w_mid_mm']/rw['NL_w_mid_mm']-1)
        wide.append(rw)
    if wide:csvwrite(out/'comparison.csv',wide)
    if responses:
        paired=defaultdict(dict)
        for q in responses:paired[(q['case_id'][:-3],q['model'])][q['pair']]=q['w_mid_mm']
        contrasts=[]
        for (sc,mod),d in paired.items():
            if not all(x in d for x in ('RR','BB','RB','BR')):continue
            # Symmetric average over both orders. These two components add to RR - BB.
            pressure=((d['RR']-d['BR'])+(d['RB']-d['BB']))/2
            thickness=((d['RR']-d['RB'])+(d['BR']-d['BB']))/2
            gap=d['RR']-d['BB']
            if abs(pressure+thickness-gap)>1e-8:raise ArithmeticError('Decomposition')
            contrasts.append(dict(scenario=sc,model=mod,delta_RR_minus_BB_mm=gap,
                     load_contribution_mm=pressure,thickness_contribution_mm=thickness,
                     interaction_mm=d['RR']-d['BR']-d['RB']+d['BB'],
                     **{'w_'+k+'_mm':v for k,v in d.items()}))
        if contrasts:csvwrite(out/'contrasts.csv',contrasts)
    if responses:
        csvwrite(out/'responses.csv',responses)
        _comparisons(out,responses)
        csvwrite(out/'acceptance.csv',acceptance(responses))
    for table,rows0 in [('mesh',meshes),('through_thickness',zchecks),('time_step',timechecks)]:
        if rows0:csvwrite(out/(table+'.csv'),rows0)
    if bounds:
        csvwrite(out/'support_comparison.csv',bounds)
        csvwrite(out/'support_summary.csv',support_summary(bounds))
    if rows:
        # Keep one record per *actual* solve for history; case_map supplies its aliases.
        with (out/'history.csv').open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f);first=True
            for uid in stats:
                with (cache/uid/'history.csv').open(encoding='utf-8') as g:
                    a=csv.reader(g);head=next(a)
                    if first:w.writerow(['job_id',*head]);first=False
                    for r in a:w.writerow([uid,*r])
        selected=out/'inputs';selected.mkdir(exist_ok=True)
        for name in INPUTS:shutil.copyfile(ROOT/'inputs'/name,selected/name)
        for name in ('RULES.md','TL_PRESSURE.md','LR_PRESSURE.md'):
            if (ROOT/name).is_file():
                shutil.copyfile(ROOT/name,out/name)
    if plan.mode not in ('mesh','matrix','smoke'):
        record=_copy_checks(verification,out,record,messages)
    if hardware.exists():shutil.copyfile(hardware,out/'parallel.json')
    try:
        if responses:
            import viz
            viz.generate(out,responses,meshes,fields)
    except Exception as exc:
        import traceback
        traceback.print_exc()
        messages.append('Figure export: '+str(exc))
    def summary(q):
        return dict(total=len(q),within=sum(r['screen']=='WITHIN_TARGET' for r in q),
                    review=sum(r['screen']=='CHECK' for r in q),
                    incomplete=sum(r['screen']=='INCOMPLETE' for r in q),
                    max_changes_pct={k:max((r[k+'_delta_pct'] for r in q if r[k+'_delta_pct'] is not None),default=None) for k in ('w','bx','by','vm','r')})
    # Keep the original row-level totals for the design matrix. A single physical
    # M4 job can supply many scenarios, so report distinct solver series as well.
    series={'in_plane':meshes,'through_thickness':zchecks,'time_step':timechecks}
    distinct={mode:summary(list({r['series_id']:r for r in group}.values()))
              for mode,group in series.items()}
    distinct_models={r['job_id']:r for r in responses}
    plan_flags=Counter(x for r in plan.main for x in r['flags'].split('|'))
    complete=(len(stats)==len(plan.jobs) and not messages and (plan.mode in ('mesh','matrix','smoke') or record.get('verification_status')=='PASS'))
    summarydata=dict(**record,completed_unique_jobs=len(stats),job_states=dict(Counter(status.values())),
        complete=complete,completed_model_outputs=len(responses),
        completed_pairs=sum(all(x[k+'_status']=='DONE' for k in MODELS) for x in wide),
        in_plane=summary(meshes),through_thickness=summary(zchecks),time_step=summary(timechecks),
        unique_series=distinct,completed_unique_m4=len(distinct_models),
        peak_band_QLV_unique=dict(Counter(r['peak_gp_r_band'] for r in distinct_models.values() if r['model']=='QLV')),
        selected_operating_review_counts=dict(plan_flags),
        operating_review_counts=dict(Counter(x for r in rows for x in r['flags'].split('|'))),
        errors=messages,python=sys.version.split()[0],platform=platform.system(),numpy=np.__version__,scipy=scipy.__version__,
        peak_band_QLV=dict(Counter(x['peak_gp_r_band'] for x in responses if x['model']=='QLV')))
    ex.atomic(out/'run.json',summarydata)
    lines=['PE100 / FEM | '+plan.mode+' | fine M4 reference',
           'Both areas use a common utility workboat and prescribed midship geometry.',
           'Pressure sources  '+', '.join(plan.sources),
           'TL p1 (July 2019) and LR-RU-005 (July 2026) supply pressure only. No TL or LR thickness is inferred.',
           'LR Table 3.3.1, non-displacement shell only. PSP = paired PBP. Plating delta_f = 1 assumed.',
           'Local LR pressure at the side elevation is diagnostic only. See lr_audit.csv and LR_PRESSURE.md.',
           'The comparison uses prescribed points. It excludes impact combinations.',
           'The freeboard used for the TL pressure floors is assumed. See research_hulls.csv.',
           'RINA omitted offshore. See pressure_coverage.csv for every exclusion.',
           'Study completion and convergence acceptance are separate outcomes.',
           'Status  '+('Selected jobs complete' if complete else 'Partial output'),
           f"Unique solves  {len(stats)} / {len(plan.jobs)}",
           f"Pairs with both models  {summarydata['completed_pairs']} / {len(wide)}",
           f"Main model results  {len(responses)} / {2*len(wide)} linked rows from {len(distinct_models)} distinct M4 solves",
           'Solver checks  '+str(record.get('verification_status','NOT_RUN')),
           'Screening covers only centre deflection and two bending stress components.',
           'Mesh targets are 2% for deflection and 5% for each bending stress component.',
           'Peak von Mises stress (vm, MPa) and final maximum r (r, %) are diagnostic only. No acceptance limits apply to these columns.',
           'Their delta_pct columns give relative changes in percent. Inspect these even when the screen reads WITHIN_TARGET.',
           'Step refinement targets are 1% and 2%. Both 10 vs 40 and 20 vs 40 must pass on M4.',
           'Review every series marked CHECK.']
    if plan.support!='clamped':
        lines[0]+=' | simply supported edges'
        lines+=['Edges: simply supported. The mid-thickness line of each outer face is fixed; the edge rotates and cannot pull in.',
                f"Clamped pairs found in the cache  {len(bounds)} / {len(responses)}. See support_comparison.csv and support_summary.csv.",
                'Run the clamped study (Run all) in the same folder first to complete the pairing.']
    if plan.mode=='matrix':
        lines.append('M4 only. Mesh convergence and validation are separate studies.')
    if plan.mode=='mesh':
        lines.append('Standalone mesh study. The validation module was not executed.')
    for mode,label in [('in_plane','In-plane grids'),('through_thickness','Thickness layers'),('time_step','Time stepping')]:
        if series[mode]:
            su=distinct[mode]
            lines.append(f"{label} | {len(series[mode])} linked rows, {su['total']} distinct series, {su['within']} within target, {su['review']} to review, {su['incomplete']} incomplete.")
    if meshes:
        lines.append('Mesh plot statistics count each distinct solver series once. The CSV retains all linked cases.')
    if responses:
        lines.append('In run.json, peak_band_QLV counts linked rows and peak_band_QLV_unique counts distinct QLV solves.')
    lines+=['This illustrative midship study does not certify a vessel or validate a physical panel.',
           'Impacts and slamming are excluded. The default quasi-static RINA and BV loads do not change with speed.',
           'Rows sharing a solve are statistically dependent.',
           'Units are mm, MPa, kPa, N and s. See RULES.md for assumptions.']
    if plan.mode=='validation':
        lines=['HDPE Studies / Solver verification and PE100 pipe coupon comparison',
               'Verification status  '+str(record.get('verification_status')),
               'See verification_report.pdf for numerical checks, coupon errors and limits.',
               'No batch panel matrix was scheduled. Experimental PE100 panel validation remains open.']
    if plan.mode=='smoke':
        lines=['PE100 / Smoke test', 'Completed coarse jobs  '+str(len(stats))+' / '+str(len(plan.jobs)), 'See jobs.csv. This is a startup check only.']
    if messages:lines.extend(['Errors',*messages])
    (out/'NOTICE.txt').write_text(NOTICE+'\n',encoding='utf-8')
    lines=[NOTICE,'']+lines
    (out/'SUMMARY.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8-sig')
    if fingerprint(plan.mode)!=record['data_sha256']:raise RuntimeError('Inputs changed during execution. Re-run with unchanged inputs.')
    _publish(out,zipname)
    if plan.mode=='smoke':
        print(f"{zipname.name}: {len(stats)}/{len(plan.jobs)} smoke jobs | {len(messages)} errors",flush=True)
    elif plan.mode=='validation':
        print(f"{zipname.name}: numerical verification {record.get('verification_status')} | {len(messages)} errors",flush=True)
    else:
        print(f"{zipname.name}: {len(stats)}/{len(plan.jobs)} jobs | {len(responses)} model outputs | {len(messages)} errors",flush=True)
    return complete
