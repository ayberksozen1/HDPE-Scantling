"""One interactive or command-line HDPE Scantling panel study, independent of the batch matrix."""
import os, json, csv, sys, time, traceback, zipfile, math, secrets, argparse
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
for name in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS','BLIS_NUM_THREADS'):
    os.environ[name]='1'
ROOT=Path(__file__).resolve().parent
WORK=ROOT/'panel_runs'
NOTICE='Research use only. Results may contain errors. Do not use for production or construction.'
SCOPE=('HDPE Scantling | 2026\n'
       'Local panel analysis for sheet-built HDPE monohulls of 6–24 m hull length. '
       'Rotationally moulded boats and whole-hull analyses are outside the scope.')
DEFAULTS=json.loads((ROOT/'inputs/panel.json').read_text(encoding='utf-8-sig'))

def writej(path,record):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(record,allow_nan=False,indent=2,ensure_ascii=False),encoding='utf-8')
    for n in range(10):
        try:
            tmp.replace(path)
            return
        except PermissionError:
            if n==9:raise
            time.sleep(.025)
def write_table(path,rows):
    cols=list(dict.fromkeys(k for row in rows for k in row if not isinstance(row[k],(dict,list))))
    with path.open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=cols,extrasaction='ignore')
        writer.writeheader();writer.writerows(rows)
def check_scope(payload):
    """Apply the interactive study's hull-length domain independently of rule equations."""
    try:
        lh=float(payload.get('vessel_m',DEFAULTS['vessel_m']))
    except (TypeError,ValueError,OverflowError):
        lh=math.nan
    if not 6 <= lh <= 24:
        raise ValueError('HDPE Scantling covers sheet-built monohulls with hull length LH from 6 to 24 m.')


def check(a):
    import panel_rules,engine
    if not isinstance(a,dict):raise ValueError('Expected a set of panel parameters.')
    extras=set(a)-set(DEFAULTS)
    if extras:raise ValueError('Unknown settings: '+', '.join(sorted(extras)))
    data={**DEFAULTS,**a}
    check_scope(data)
    model=data.pop('model');level=data.pop('level');mesh_study=data.pop('mesh_study')
    if model not in ('LIN','NL','QLV','both'):raise ValueError('Unknown material model.')
    if type(level)!=int or level not in (1,2,3,4,engine.CUSTOM_LEVEL):
        raise ValueError('Choose a preset mesh or a custom mesh.')
    if type(mesh_study)!=bool:raise ValueError('Invalid mesh setting.')
    for k,v in data.items():
        if isinstance(v,bool) or (v is not None and not isinstance(v,(str,float,int))):
            raise ValueError('Check the field '+k)
        if isinstance(v,(float,int)):
            try:
                finite=math.isfinite(v)
            except OverflowError:
                finite=False
            if not finite:raise ValueError('Enter a finite number for '+k)
        if isinstance(v,str) and len(v)>48:raise ValueError('Input too long.')
    material=engine.material_values({k:data.pop(k) for k in engine.MATERIAL_DEFAULTS})
    counts=tuple(data.pop(k) for k in ('mesh_nx','mesh_ny','mesh_nz'))
    q=panel_rules.preview(data)
    if not q['loads']:raise ValueError('No valid pressure cases.')
    q['settings']=dict(model=model,level=level,mesh_study=mesh_study)
    q['material']=material
    from mesh_info import describe
    a=q['inputs']
    levels=[1,2,3,4] if level==1 else [2,3,4]
    if level==engine.CUSTOM_LEVEL and not mesh_study:levels.append(level)
    q['meshes']=[describe(a['length_mm'],a['width_mm'],a['thickness_mm'],m,custom=counts,support=material['fem_support'])
                 for m in levels]
    q['notice']=NOTICE
    return q
def newdir():
    directory=WORK/(datetime.now().strftime('%Y%m%d_%H%M%S_')+secrets.token_hex(4))
    directory.mkdir(exist_ok=False,parents=True)
    return directory
def pct(x,y):
    if x is None or y is None or abs(y)<1e-10:return None
    return abs((x-y)/y)*100
def mesh_summary(rows):
    groups={}
    for q in rows:groups.setdefault((q['load_id'],q['model']),{})[q['mesh']]=q
    summaries=[]
    for (load,model),g in groups.items():
        if set(g)!={2,3,4}:continue
        row=dict(load_id=load,model=model)
        for key,label in (('w_mid_mm','w'),('max_abs_by_MPa','by'),('max_abs_bx_MPa','bx'),
                          ('max_von_mises_MPa','vm'),('final_max_r_pct','r')):
            for m in g:row[label+'_M'+str(m)]=g[m].get(key)
            row[label+'_delta_pct']=pct(g[3].get(key),g[4].get(key))
        row['screen']='WITHIN_TARGET' if all(row[k+'_delta_pct'] is not None and row[k+'_delta_pct']<=b+1.e-12 for k,b in [('w',2),('bx',5),('by',5)]) else 'CHECK'
        summaries.append(row)
    return summaries

def review_mesh(job):
    """Derive diagnostics from solved cases, including archives predating the extra columns."""
    if job.get('mesh') or job.get('calculation',{}).get('settings',{}).get('mesh_study'):
        job['mesh']=mesh_summary(job['sets'])
    return job

def solve(folder):
    folder=Path(folder)
    def progress(label,index=0,total=1,status='running'):
        writej(folder/'status.json',dict(status=status,message=label,completed=index,total=total))
        print(label,flush=True)
    t0=time.perf_counter()
    try:
        raw=json.loads((folder/'input.json').read_text(encoding='utf-8-sig'))
        calc=check(raw); a=calc['inputs'];opts=calc['settings']
        levels=[2,3,4] if opts['mesh_study'] else [opts['level']]
        models=['NL','QLV'] if opts['model']=='both' else [opts['model']]
        jobs=[(load,model,m) for load in calc['loads'] for model in models for m in levels]
        progress('Preparing the finite element model',0,len(jobs))
        import engine,fieldexport,deck_export
        rows=[]
        for i,(load,model,m) in enumerate(jobs):
            label=load['id']+'_'+model+'_M'+str(m)
            path=folder/label
            desc=f"{load['label']} / {model} / M{m}"
            progress('Solving '+desc,i,len(jobs))
            grid=next(v for v in calc['meshes'] if v['level']==m)
            counts=tuple(grid[k] for k in ('nx_full','ny_full','nz_full'))
            st=engine.compute(a['width_mm'],a['thickness_mm'],load['pressure_kpa'],m,model,
                              1 if model=='LIN' else 10,path,length=a['length_mm'],
                              material=calc['material'],custom=counts)
            if (st['nx_full'],st['ny_full'],st['nz_full'])!=counts or st['free_dof']!=grid['free_dof']:
                raise ArithmeticError('Solved mesh does not match the preview.')
            progress('Exporting maps for '+desc,i,len(jobs))
            fieldexport.export(path, pressure_unit=a.get('pressure_unit','kPa'))
            st['solver_decks']=list(deck_export.write(path,st))
            st.update(id=label,load_id=load['id'],load_label=load['label'],full_elements=4*st['quarter_elements'])
            rows.append(st)
            write_table(folder/'fem.csv',rows)
        studies=mesh_summary(rows)
        mesh_files=[]
        if studies:
            write_table(folder/'mesh.csv',studies)
            mesh_files.append('mesh.csv')
            from viz import _convergence
            # The plotter intentionally skips nearly-zero reference values.
            with TemporaryDirectory(dir=folder) as tmp:
                _convergence(Path(tmp),studies)
                for plot in Path(tmp).glob('mesh.*'):
                    plot.replace(folder/plot.name)
                    mesh_files.append(plot.name)
        write_table(folder/'rules.csv',calc['rules'])
        write_table(folder/'loads.csv',calc['loads'])
        write_table(folder/'vessel_and_panel.csv',[calc['inputs']])
        write_table(folder/'class_factors.csv',[calc['details']])
        if calc.get('iso'):
            write_table(folder/'iso_factors.csv',[calc['iso']['details']])
        if calc.get('iso_cross'):
            write_table(folder/'sizing_at_iso_pressure.csv',calc['iso_cross'])
        write_table(folder/'mesh_parameters.csv',
                    [dict(mesh,solved=mesh['level'] in levels) for mesh in calc['meshes']])
        write_table(folder/'material.csv',
                    [{k:row[k] for k in ('id','model',*calc['material'],'fem_effective_E_mpa',
                                         'max_von_mises_MPa','peak_vm_over_yield')} for row in rows])
        (folder/'NOTICE.txt').write_text(NOTICE+'\n'+SCOPE+'\n',encoding='utf-8')
        info={'calculation':calc,'sets':rows,'mesh':studies,'elapsed_seconds':round(time.perf_counter()-t0,2)}
        writej(folder/'result.json',info)
        (folder/'INTERPRETATION.txt').write_text(
            NOTICE+'\n'+SCOPE+'\n'
            'Panel dimensions in mm, hull dimensions in m, pressure data in kPa and stresses in MPa. Fixed edges, quarter symmetry.\n'
            'Material overrides affect FEM only. Rule calculations retain their own reference properties.\n'
            'fem_E_mpa applies to LIN and NL. fem_nu applies to all models. For QLV the positive scale '
            'multiplies every fitted stress amplitude at fixed relaxation times. fem_effective_E_mpa '
            'is the elastic modulus or QLV initial tangent. Modified properties require new validation.\n'
            'peak_vm_over_yield is the final peak von Mises stress divided by a reference stress. '
            'The solver includes no plastic flow, failure criterion or acceptance decision.\n'
            'Mesh counts nx and ny describe the solved quarter. The full-panel counts are nx_full, ny_full and nz_full. '
            'M7 denotes a custom grid, independent of the M2 to M4 refinement study.\n'
            'The pressure_unit setting affects display only. CSV and JSON pressure fields marked kPa are always in kPa.\n'
            'ISO, TL and LR are pressure references only. No ISO, TL or LR scantling or certification is given.\n'
            'The TL p1 and LR shell comparisons omit additional impact cases and the full design envelope.\n'
            'In RINA + BV + ISO mode, rules.csv uses separate society loads. See sizing_at_iso_pressure.csv for common ISO input.\n'
            'All FEM solutions use the thickness you entered. The rule columns give separate sizing estimates.\n'
            'Positive w is downward. Loaded face is at Z=t. The contour and VTK files carry distinct field definitions.\n'
            'For NL and QLV, pressure is ramped over five seconds and follows the deforming surface.\n'
            'QLV uses pipe coupon calibration at 23 C. No weld, impact or full-hull checks. No class approval.\n'
            'panel_abaqus.inp and panel_nastran.dat repeat each LIN and NL case for Abaqus/Standard and Simcenter Nastran. '
            'Expect small differences in NL (see deck_export.py). QLV has no equivalent standard material, so it has no such files.\n'
            'The mesh indicator compares M3 against M4. Study targets are 2% in w and 5% in both bending components only.\n'
            'Review vm_delta_pct (peak von Mises stress) and r_delta_pct (peak effective strain) separately. '
            'These relative changes have no acceptance threshold. Blank values indicate missing or near-zero reference data.\n'
            +'\n'.join(calc['warnings'])+'\n',encoding='utf-8')
        # A worker folder can be reused. Export only files produced by this
        # calculation, excluding inactive studies, earlier runs and local files.
        members={'input.json','result.json','fem.csv','rules.csv','loads.csv',
                 'vessel_and_panel.csv','class_factors.csv','mesh_parameters.csv',
                 'material.csv','NOTICE.txt','INTERPRETATION.txt'}
        members.update(mesh_files)
        if calc.get('iso'):members.add('iso_factors.csv')
        if calc.get('iso_cross'):members.add('sizing_at_iso_pressure.csv')
        per_case=('history.csv','field.npz','summary.json','field_maps.json',
                  'fields_gauss.csv','fields_nodes.csv','panel_fields.vtk',
                  'panel_maps.pdf','panel_maps.png','NOTICE.txt')
        members.update(row['id']+'/'+name for row in rows for name in per_case)
        members.update(row['id']+'/'+name for row in rows for name in row['solver_decks'])
        final=folder/'PANEL_RESULTS.zip'
        with zipfile.ZipFile(folder/'archive.tmp','w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            for name in sorted(members):
                z.write(folder/name,name)
        (folder/'archive.tmp').replace(final)
        progress('Analysis complete',len(jobs),len(jobs),'done')
        return info
    except Exception as exc:
        msg=str(exc) or type(exc).__name__
        progress('Analysis stopped. '+msg[:260],status='failed')
        traceback.print_exc()
        raise
if __name__=='__main__':
    print(NOTICE)
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('input',type=Path,nargs='?',default=ROOT/'inputs/panel.json')
    cli.add_argument('--worker',type=Path,help=argparse.SUPPRESS)
    args=cli.parse_args()
    if args.worker:folder=args.worker
    else:
        raw=json.loads(args.input.read_text(encoding='utf-8-sig'))
        check(raw);folder=newdir();writej(folder/'input.json',raw)
    solve(folder)
    print('Output:',folder/'PANEL_RESULTS.zip')
