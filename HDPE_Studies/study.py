"""One physical solve may serve many rows. Keep the requested experimental design intact."""
import csv, json, math, hashlib
from pathlib import Path
import rules, rina, bv

ROOT=Path(__file__).resolve().parent
MODELS=('NL','QLV')
MAIN=4
INPUTS=('matrix.csv','hulls.csv','overrides.csv')
S_FILES=[ROOT/'engine.py',*sorted((ROOT/'fe').glob('*.py')),ROOT/'fe/fit23.json']
def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def signature(files):
    return hashlib.sha256(''.join(f.name+digest(f) for f in files).encode()).hexdigest()
ENGINE=signature(S_FILES)
def fingerprint(mode='all'):
    # Mesh and smoke runs have no dependency on validation code or reference decks.
    files=[*S_FILES,ROOT/'rules.py',ROOT/'study.py',ROOT/'bv.py',ROOT/'rina.py',
           ROOT/'research.py',ROOT/'class_pressure.py',ROOT/'tl_pressure.py',ROOT/'lr_pressure.py',
           ROOT/'execution.py',ROOT/'reporting.py',ROOT/'run.py',ROOT/'viz.py',
           *(ROOT/'inputs'/n for n in INPUTS)]
    if mode=='validation':
        files=[*S_FILES,ROOT/'study.py',ROOT/'run.py',ROOT/'reporting.py',ROOT/'viz.py']
    if mode not in ('mesh','matrix','smoke'):
        files.extend([ROOT/'validation.py',ROOT/'verify.py',ROOT/'reference/validation/yan23.csv',
                      *(ROOT/'reference/ccx'/f for f in ('linear.dat','nonlinear_p2.dat'))])
    return signature(files)

def cases():
    rows=rules.generate(ROOT)
    # Optional reviewable overrides at the scenario level. Update all six pairs together.
    with (ROOT/'inputs/overrides.csv').open(encoding='utf-8-sig',newline='') as f:
        rd=csv.DictReader(f,strict=True)
        if rd.fieldnames!=['scenario','RINA_kPa','BV_kPa','RINA_mm','BV_mm','IRS_BKI_mm','source_id']:
            raise ValueError('Check overrides.csv header and comma delimiter')
        specs={}
        for q in rd:
            if None in q or None in q.values():raise ValueError('Malformed row in overrides.csv')
            sc=q.pop('scenario')
            if sc in specs or sc not in {a['case_id'][:-3] for a in rows}:raise ValueError('Duplicate/unknown scenario '+sc)
            source=q.pop('source_id')
            if not source or not source[0].isalnum():raise ValueError('Missing source_id: '+sc)
            vals={k:float(v) for k,v in q.items() if v}
            if not vals or not all(math.isfinite(v) and v>0 for v in vals.values()):
                raise ValueError('Positive input(s) required: '+sc)
            specs[sc]=(source,vals)
    for r in rows:
        sc=r['case_id'][:-3]
        r['override_id']=''
        if sc not in specs:continue
        origin,x=specs[sc]
        r.update(override_id=origin,basis='manual_scenario_quasistatic',flags=r['flags']+'|USER_INPUT')
        for source in ('RINA','BV'):
            p=source+'_p_kPa'
            if source+'_kPa' in x:
                r[p]=x[source+'_kPa']
                if source=='RINA':
                    b=rina.calculate(r['zone'],600,r['s_mm'],r[p],E=950.,Reh=22.)
                    r['RINA_t_deflection_mm']=b['deflection_mm']
                else:
                    b=bv.calculate(r['zone'],600,r['s_mm'],r[p],yield_mpa=22.)
                r[source+'_t_strength_mm']=b['strength_mm']
                r[source+'_t_mm']=b['thickness_mm']
                r[source+'_governing']=b['governing']
            if source+'_mm' in x:
                r[source+'_t_mm']=x[source+'_mm']
                r[source+'_governing']='manual'
        r['IRS_BKI_t_mm']=x.get('IRS_BKI_mm',r['IRS_BKI_t_mm'])
        names={'R':'RINA','B':'BV','I':'IRS_BKI'}
        r['p_kPa']=r[names[r['pair'][0]]+'_p_kPa']
        r['t_mm']=r[names[r['pair'][1]]+'_t_mm']
    return rows

SUPPORTS=('clamped','simple')
def spec(r,model,mesh=3,steps=10,support='clamped'):
    # Clamped jobs keep the six-field form, so their keys equal those of earlier
    # 6.x releases with the same solver. Simply supported jobs add a seventh field.
    job=(r['s_mm'],float(r['t_mm']),float(r['p_kPa']),mesh,model,steps)
    if support=='clamped':return job
    if support not in SUPPORTS:raise ValueError('Unknown edge support')
    return job+(support,)
def key(job):
    return hashlib.sha256((ENGINE+json.dumps(job,allow_nan=False)).encode()).hexdigest()[:20]

class Plan:
    """A main matrix has one M4 job per model, refinements belong to the mesh module."""
    def __init__(self,rows,mode,mesh='sample',support='clamped'):
        import research
        from collections import Counter
        if mesh!='sample':
            raise ValueError('The fixed study uses M4. Select mesh for refinement tests.')
        if mode not in ('matrix','mesh','all','validation','plan','smoke','mini'):
            raise ValueError('Unknown study mode')
        if support not in SUPPORTS:
            raise ValueError('Select clamped or simple edge support.')
        if support!='clamped' and mode=='validation':
            raise ValueError('Validation uses its own reference cases. Run it without --support.')
        self.mode=mode
        self.mesh=mesh
        self.support=support
        self.rows=[] if mode=='validation' else research.expand(rows)
        self.representatives=research.representatives(self.rows) if self.rows else {}
        self.focus='20-09D400-RR'
        self.series=self.representatives.copy() if mode in ('mesh','all','plan') else {}
        if mode=='mini':
            self.series={self.focus:'pilot'}
        # For each exposure and panel type, test the most flexible selected case.
        self.time_ids=[]
        for area in research.AREAS:
            for zone in rules.ZONES:
                options=[r for r in self.rows if r['case_id'] in self.series
                         and r['area']==area and r['zone']==zone]
                if options:
                    r=max(options,key=lambda r:r['p_kPa']*r['s_mm']**4/r['t_mm']**3)
                    self.time_ids.append(r['case_id'])
        if self.series and mode!='mini':
            self.time_ids=list(dict.fromkeys([self.focus,'20-09D400-BB',*self.time_ids]))
        self.z_ids=list(self.time_ids)
        self.jobs={}
        self.links=[]
        self.main=[]
        self.sources=sorted({r['pressure_source'] for r in self.rows})
        self.area_counts=dict(Counter(r['area'] for r in self.rows))
        def add(r,model,lev,n,reason):
            job=spec(r,model,lev,n,self.support)
            uid=key(job)
            self.jobs.setdefault(uid,job)
            if job!=self.jobs[uid]:raise ValueError('Key collision')
            self.links.append(dict(case_id=r['case_id'],model=model,mesh=lev,steps=n,role=reason,job_id=uid))
        for r in self.rows:
            case=r['case_id']
            if mode=='smoke':
                if case in (self.focus,'20-09D400-BB'):
                    for k in MODELS:add(r,k,1,4,'smoke_only')
                continue
            if mode in ('mesh','mini') and case not in self.series:continue
            self.main.append(r)
            for k in MODELS:
                add(r,k,MAIN,10,'M4')
                if case in self.series:
                    for m in (2,3):add(r,k,m,10,'in_plane')
                if case in self.z_ids:
                    # M6 and M5 use 2 and 6 layers on the same XY grid as M3.
                    for m in (6,5):add(r,k,m,10,'through_thickness')
                if case in self.time_ids and k=='QLV':
                    for steps in (20,40):add(r,k,4,steps,'ramp_steps')
    def describe(self):
        from collections import Counter
        return dict(mode=self.mode,mesh=self.mesh,main_level='M4' if self.main else None,
           matrix_rows=len(self.rows),main_rows=len(self.main),model_outputs=2*len(self.main),
           unique_m4=len({r['job_id'] for r in self.links if r['role']=='M4'}),
           jobs_by_mesh=dict(Counter('M'+str(j[3]) for j in self.jobs.values())),
           links=len(self.links),areas=self.area_counts,pressure_sources=self.sources,
           software_version='1.0',edge_support=self.support,lr_edition='2026-07' if 'LR' in self.sources else None,
           lr_covered_scenarios=len({r['scenario'] for r in self.rows if r['pressure_source']=='LR'}),
           series_rows=len(self.series),all_unique_jobs=len(self.jobs),solver_sha256=ENGINE,
           data_sha256=fingerprint(self.mode),representatives=self.representatives)

def preview(mode,support='clamped'):
    """Read-only display. Actual scheduling rechecks every cached file after Start."""
    import execution
    plan=Plan([] if mode=='validation' else cases(),mode,support=support)
    cached=sum(execution.load(ROOT/'work/cache',j,check=False) is not None for j in plan.jobs.values())
    pressures=', '.join(k+{'TL':' 2019','LR':' 2026'}.get(k,'') for k in ('RINA','BV','TL','LR') if k in plan.sources)
    if mode=='validation':
        note='Seven numerical checks and a separate pipe coupon comparison. No batch panel solves.'
    else:
        tag='LR pending. ' if 'LR' not in plan.sources else ''
        note=tag+('M4 only. ' if mode=='matrix' else
                  f'{len(plan.series)} mesh series per model. ')+ 'LR shell: PSP = PBP. No impact loads. RINA inshore only.'
        if support=='simple':
            note='Simply supported edges (hinged mid-thickness line). '+note
    return dict(outputs=len(plan.links),total=len(plan.jobs),cached=cached,
                pressures=pressures or 'Reference checks',note=note)
