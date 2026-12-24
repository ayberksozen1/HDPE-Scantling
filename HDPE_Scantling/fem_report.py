"""Portable A4 printout of one *saved* HDPE Scantling panel solution and its sibling cases.

All quantities come from the completed job. Viewing a different mesh or changing
the display scale in the browser cannot change the exported physical values.
"""
from io import BytesIO
import json
from math import isclose
from pathlib import Path
import re

import numpy as np

import engine

if __package__:
    from .rule_export import (_Page, _PDF_LOCK, _wrap, _num, _HEIGHT, _entered, _compared, _iso_tie, _warnings,
                              _WIDTH, _INK, _SOFT, _LIGHT, _LINE, _metadata,
                              _project_name, _project_date, _BRAND, _check_pressures, _Pressure, _source_notes)
else:
    from rule_export import (_Page, _PDF_LOCK, _wrap, _num, _HEIGHT, _entered, _compared, _iso_tie, _warnings,
                             _WIDTH, _INK, _SOFT, _LIGHT, _LINE, _metadata,
                             _project_name, _project_date, _BRAND, _check_pressures, _Pressure, _source_notes)


_DATASET = re.compile(r'(?:manual|rina|bv|iso|tl|lr)_(?:LIN|NL|QLV)_M[1-47]')
_MODELS = {
    'LIN': 'Small-displacement linear elasticity. Pressure acts in the fixed loading direction.',
    'NL': 'Geometrically nonlinear St. Venant–Kirchhoff elasticity. Pressure follows the face normal.',
    'QLV': 'Quasi-linear viscoelasticity. Follower pressure increases over 5 s with no hold.'
}
# Legacy archives lack explicit material keys. These fixed properties apply only
# when the archived row and its calculation both predate custom FEM materials.
_DEFAULTS = dict(fem_E_mpa=950., fem_nu=.45, fem_qlv_scale=1., fem_yield_mpa=22.)
_QLV_E0 = 940.7557007812945
_MEASURES = {'LIN': 'infinitesimal', 'NL': 'Green–Lagrange', 'QLV': 'Biot'}
_COLOURS = ('#172d85','#175cbb','#0a95d5','#04bfd2','#25d2ac','#83dc63',
            '#e2e844','#ffbd32','#ff7928','#ef4029','#c71e36')


def _properties(calc,row):
    """Resolve the actual solved material without consulting the current UI."""
    saved=calc.get('material',{})
    properties={}
    for key,default in _DEFAULTS.items():
        value=float(row.get(key,saved.get(key,default)))
        if key in saved and not isclose(value,float(saved[key]),rel_tol=1.e-10):
            raise ValueError('The solved FEM material differs from its stored settings.')
        if not (0 <= value <= .49 if key=='fem_nu' else 0 < value < float('inf')):
            raise ValueError('The saved FEM material properties are invalid.')
        properties[key]=value
    # Rows without a panel temperature or an edge support were solved at 23 C
    # with clamped edges.
    temp=float(row.get('fem_temp_c',saved.get('fem_temp_c',23.)))
    support=row.get('fem_support',saved.get('fem_support','clamped'))
    if ('fem_temp_c' in saved and not isclose(temp,float(saved['fem_temp_c']),abs_tol=1e-9)
            or 'fem_support' in saved and support!=saved['fem_support']):
        raise ValueError('The solved FEM material differs from its stored settings.')
    if not 0<=temp<=80 or support not in ('clamped','simple'):
        raise ValueError('The saved panel temperature or edge support is invalid.')
    properties.update(fem_temp_c=temp,fem_support=support,
                      temperature_factor=engine.temperature_factor(temp),
                      yield_at_T=properties['fem_yield_mpa']*engine.yield_factor(temp))
    effective=(_QLV_E0*properties['fem_qlv_scale'] if row['model']=='QLV' else properties['fem_E_mpa'])
    effective*=properties['temperature_factor']
    tangent=float(row.get('fem_effective_E_mpa',effective))
    if not (0 < tangent < float('inf')) or not isclose(tangent,effective,rel_tol=1.e-8):
        raise ValueError('The initial stiffness differs from the saved FEM material.')
    properties['E_used']=tangent
    return properties


def _axis(span, count, grid):
    """Uniform corner nodes or the two Gauss abscissae inside each element."""
    nodes=np.linspace(-span/2,span/2,2*count+1)
    if grid=='nodes':
        return nodes
    half=span/(4*count)
    return (nodes[:-1,None]+half*(1+np.array([-1.,1.])/np.sqrt(3.))).ravel()


def _read(folder, selection):
    """Match the selected dataset to both its summary and its saved field arrays."""
    if not isinstance(selection,str) or not _DATASET.fullmatch(selection):
        raise ValueError('Select a solved FEM result for the A4 report.')
    directory = Path(folder)
    try:
        job = json.loads((directory/'result.json').read_text(encoding='utf-8-sig'))
        matches = [r for r in job['sets'] if r['id']==selection]
        if len(matches)!=1:
            raise ValueError('This result is missing or ambiguous. Select an available case.')
        case = matches[0]
        calc = job['calculation']
        a = calc['inputs']
        _check_pressures(calc)
        loads = {d['id']:d for d in calc['loads']}
        seen=set()
        for row in job['sets']:
            load=loads[row['load_id']]
            if (row['id'] in seen or not _DATASET.fullmatch(row['id'])
                    or row['id'] != f"{row['load_id']}_{row['model']}_M{row['mesh']}"
                    or row['load_label']!=load['label']):
                raise ValueError('A saved FEM case has an invalid or duplicate load or model label.')
            seen.add(row['id'])
            _properties(calc,row)
            nx,ny,nz=row['nx'],row['ny'],row['nz']
            if (not all(type(n) is int and n>0 for n in (nx,ny,nz))
                    or row['quarter_elements']!=nx*ny*nz or
                    any(row.get(k,n)!=n for k,n in [('nx_full',2*nx),('ny_full',2*ny),
                        ('nz_full',nz),('full_elements',4*nx*ny*nz)])):
                raise ValueError('The stored FEM mesh counts are inconsistent.')
            for field, target in [('length_mm',a['length_mm']),('spacing_mm',a['width_mm']),
                                  ('t_mm',a['thickness_mm']),('p_kPa',load['pressure_kpa']),
                                  ('force_N',a['length_mm']*a['width_mm']*load['pressure_kpa']*.001)]:
                if not isclose(row[field],target,rel_tol=1.e-8) or not (0 < target < float('inf')):
                    raise ValueError('The saved panel and load cases do not agree.')
        data = json.loads((directory/selection/'field_maps.json').read_text(encoding='utf-8-sig'))
        for key, grid, unit, size, peak in (
            ('w','nodes','mm',2,case['w_mid_mm']),
            ('vm','gauss','MPa',4,case['max_von_mises_MPa']),
            ('r','gauss','%',4,case['final_max_r_pct'])):
            coords=data['grids'][grid]
            field=data['fields'][key]
            if field['unit']!=unit:
                raise ValueError('The saved FEM field units disagree with the summary.')
            x,y,z = [np.asarray(v,dtype=float) for v in (coords['x'],coords['y'],field['values'])]
            extra = int(key=='w')
            if (field['grid']!=grid or x.shape!=(size*case['nx']+extra,) or
                    y.shape!=(size*case['ny']+extra,) or z.shape!=(len(y),len(x)) or
                    not all(np.isfinite(v).all() for v in (x,y,z)) or
                    not ((np.diff(x)>0).all() and (np.diff(y)>0).all())):
                raise ValueError('A saved FEM map has an invalid or mismatched grid.')
            value = z[len(y)//2,len(x)//2] if key=='w' else z.max()
            if not isclose(value,peak,rel_tol=1e-7,abs_tol=1e-10):
                raise ValueError('Saved FEM fields disagree with the selected summary.')
            for samples,span,n in [(x,a['length_mm'],case['nx']),(y,a['width_mm'],case['ny'])]:
                if not np.allclose(samples,_axis(span,n,grid),atol=span*1.e-9,rtol=0.):
                    raise ValueError('The field coordinates differ from the saved geometry.')
        if __package__:
            from .custom_run import review_mesh
        else:
            from custom_run import review_mesh
        return review_mesh(job), case, data
    except (OSError, KeyError, TypeError, IndexError, OverflowError, AttributeError, json.JSONDecodeError) as exc:
        raise ValueError('The selected solution is incomplete. Reopen or solve the panel again.') from exc


def _case_name(c, inputs=None):
    mesh='Custom M7' if c['mesh']==7 else f"M{c['mesh']}"
    return f"{c['load_label']}    /    {_Pressure(inputs).label(c['p_kPa'])}    /    {c['model']}    /    {mesh}"


def _field_value(value):
    """Keep distinct scale ticks for small strains and deflections."""
    return f'{value:.4g}' if 0 < abs(value) < .01 else _num(value,3)


def _table(p, top, specs, rows, step=20, active=None):
    """Place a table with left-aligned keys, right-aligned values and strict widths."""
    def cells(y, values, heading=False, emphasis=False):
        x=36
        if heading or emphasis:
            p.rect(x,y-step/2,523,step,_LIGHT if heading else '#e6e6e6')
        if emphasis:
            p.rect(x,y-step/2,2.4,step,_INK)
        for j,((_,width),text) in enumerate(zip(specs,values)):
            p.label(x+6 if j==0 else x+width-6, y, text, 8.2 if heading else 8.8,
                    heading or j==0 or emphasis, _SOFT if heading else _INK,
                    'left' if j==0 else 'right', limit=width-11)
            x+=width
    cells(top+step/2,[s[0] for s in specs],heading=True)
    for i, row in enumerate(rows):
        cells(top+(i+1.5)*step,row,emphasis=i==active)
        p.line(36,top+(i+2)*step,559,top+(i+2)*step)
    return top+(len(rows)+1)*step


def _line(p,y,text):
    p.label(36,y,text,9,False,_SOFT,limit=522)


def _paragraph(p,y,text):
    for line in _wrap(text,size=9,maximum=520):
        _line(p,y,line)
        y+=13
    return y+5


def _summary(job, c, project, project_date=''):
    calc=job['calculation']
    a=calc['inputs']
    unit=_Pressure(a)
    p=_Page('Panel response',_case_name(c,a), project=project,project_date=project_date,module='Panel FEM')
    p.items(124,[('Centre w, mm',_field_value(c['w_mid_mm'])),
                 ('Peak von Mises, MPa',_field_value(c['max_von_mises_MPa'])),
                 ('Peak strain r, %',_field_value(c['final_max_r_pct'])),
                 ('Nominal load, kN',_num(c['force_N']/1000,3))])
    p.heading(202,'Panel and final response','Entered thickness throughout the FEM study')
    p.pairs(225,[
        ('Panel location',a['zone'].capitalize()),
        ('Long span X, mm',c['length_mm']),
        ('Short span Y, mm',c['spacing_mm']),
        ('Thickness, mm',_entered(c['t_mm'])),
    ],[
        ('Centre w / short span, %',c['w_over_s_pct']),
        ('Maximum displacement, mm',c['max_displacement_mm']),
        ('Peak absolute bending X, MPa',c['max_abs_bx_MPa']),
        ('Peak absolute bending Y, MPa',c['max_abs_by_MPa']),
    ])
    p.heading(315,'Mesh and equilibrium','C3D20R   /   20 nodes   /   8 Gauss points per solid')
    nx,ny,nz=2*c['nx'],2*c['ny'],c['nz']
    nodes=(nx+1)*(ny+1)*(nz+1)+nx*(ny+1)*(nz+1)+(nx+1)*ny*(nz+1)+(nx+1)*(ny+1)*nz
    p.pairs(338,[
        ('Full grid, X × Y × Z',f'{nx} × {ny} × {nz}'),
        ('Full panel elements',f'{nx*ny*nz:,}'),
        ('Distinct full panel nodes',f'{nodes:,}'),
        ('Quarter model elements',f"{c['quarter_elements']:,}"),
    ],[
        ('Free DOF in solved quarter',f"{c['free_dof']:,}"),
        ('Accepted increments',c['steps_accepted']),
        ('Peak residual, N',f"{c['max_residual_N']:.3e}"),
        ('Peak load imbalance, N',f"{c['max_imbalance_N']:.3e}"),
    ])
    p.heading(432,'Local sizing estimates','Margin = entered thickness − estimated thickness')
    records=[(r['name'],r) for r in calc['rules']]
    records.extend((r['name']+' at ISO load',r) for r in calc.get('iso_cross',[]))
    y=_table(p,449,[('Method',151),(f'p ({unit.unit})',70),('Required (mm)',94),
                    ('Margin (mm)',88),('Governing',120)],
             [[name,unit(r['pressure_kpa']),_compared(r['thickness_mm'],c['t_mm']),
               _num(r['margin_mm'],3,True),r['governing'].capitalize()] for name,r in records],22)
    y=_paragraph(p,y+16,'A negative margin indicates a shortfall against that estimate. IRS uses a tabulated factor independent of pressure. A dash indicates a quantity outside the table or unused by that method.')
    if calc.get('iso'):
        y=_paragraph(p,y,'ISO 12215-5 supplies a comparison pressure only. Unreinforced PE100 hulls of 6 m or longer are outside its material scope. No ISO scantling or approval is given.')
    r=calc['rules'][0]
    if c['load_id']=='iso' and calc.get('iso_cross'):
        r=calc['iso_cross'][0]
    if isclose(c['p_kPa'],r['pressure_kpa']) and r.get('deflection_mm') is not None:
        estimate=_compared(r['deflection_mm'],r['limit_mm'])
        limit=_compared(r['limit_mm'],r['deflection_mm'])
        y=_paragraph(p,y,f"At {unit.label(c['p_kPa'])} and the entered thickness, the RINA estimate is {estimate} mm against a {limit} mm limit. The FEM centre deflection is {_field_value(c['w_mid_mm'])} mm.")
    m=_properties(calc,c)
    p.heading(y+10,'FEM material and model',c['model']+f"   /   {m['fem_temp_c']:g} °C panel")
    _line(p,y+29,_MODELS[c['model']])
    factor=(f"QLV amplitude scale ×{m['fem_qlv_scale']:.6g}    /    Initial tangent"
            if c['model']=='QLV' else 'Elastic modulus E')
    if m['fem_temp_c']!=23.:
        factor+=f" at {m['fem_temp_c']:g} °C (×{m['temperature_factor']:.4f})"
    _line(p,y+43,f"{factor} = {m['E_used']:.7g} MPa    /    ν = {m['fem_nu']:.6g}")
    reference=(f"Yield reference = {m['fem_yield_mpa']:.6g} MPa at 23 °C, {m['yield_at_T']:.4g} MPa at {m['fem_temp_c']:g} °C"
               if m['fem_temp_c']!=23. else f"Yield reference = {m['fem_yield_mpa']:.6g} MPa")
    _line(p,y+57,reference+' for comparison only. The model excludes yielding and plastic flow.')
    if m['fem_support']=='clamped':
        _line(p,y+71,'Uniform pressure on a panel with four clamped edges. Two symmetry planes define the solved quarter.')
    else:
        _line(p,y+71,'Uniform pressure. Four simply supported edges, hinged on the mid-thickness line. Quarter model.')
    return p


def _axes(p,x,y,w,h):
    return p.fig.add_axes([x/_WIDTH,1-(y+h)/_HEIGHT,w/_WIDTH,h/_HEIGHT])


def _map(p, data, key, left, top, c):
    from matplotlib.colors import LinearSegmentedColormap, Normalize
    from matplotlib.collections import LineCollection
    length,span=c['length_mm'],c['spacing_mm']
    width=min(238,143*length/span)
    height=max(45,width*span/length)
    x0=left+(251-width)*.5
    y0=top+20+(143-height)*.5
    ax=_axes(p,x0,y0,width,height)
    ax.set_facecolor('#dedede')
    ax.set(xlim=(-length/2,length/2),ylim=(-span/2,span/2),xticks=[],yticks=[])
    for spine in ax.spines.values():
        spine.set_linewidth(.45)
    if key=='mesh':
        p.label(left,top,'Element grid',11.3,True)
        p.label(left+251,top,f"M{c['mesh']}   /   {2*c['nx']} × {2*c['ny']} × {c['nz']}",9,True,_SOFT,'right')
        x=np.asarray(data['grids']['nodes']['x'])
        y=np.asarray(data['grids']['nodes']['y'])
        ax.set_facecolor('white')
        ax.add_collection(LineCollection([[(u,y[0]),(u,y[-1])] for u in x]+
                                         [[(x[0],v),(x[-1],v)] for v in y],
                                         colors='#777777',linewidths=.37))
        ax.axhline(0,color=_INK,linewidth=.9)
        ax.axvline(0,color=_INK,linewidth=.9)
        dx,dy,dz=length/(2*c['nx']),span/(2*c['ny']),c['t_mm']/c['nz']
        p.label(left+125.5,top+179,'Nominal element edges, X × Y × Z',8.4,False,_SOFT,'center')
        p.label(left+125.5,top+193,' × '.join(_num(u,2) for u in (dx,dy,dz))+' mm',9.5,True,_INK,'center',limit=242)
        return
    f=data['fields'][key]
    grid=data['grids'][f['grid']]
    pos=np.asarray(f['values'])
    lo, hi=min(0.,float(pos.min())),max(0.,float(pos.max()))
    p.label(left,top,{'w':'Downward deflection','vm':'Von Mises stress','r':'Effective strain'}[key],
            11.3,True,limit=148)
    p.label(left+251,top,'Peak  '+_field_value(float(pos.max()))+' '+f['unit'],8.9,True,_SOFT,'right',limit=98)
    if hi==lo:
        ax.set_facecolor(_COLOURS[0])
        p.label(left+125.5,top+183,'Zero field',8.5,False,_SOFT,'center')
        return
    cmap=LinearSegmentedColormap.from_list('panel',_COLOURS)
    norm=Normalize(lo,hi)
    # Interpolate for display only within the sample hull. The Gauss rim stays grey.
    ax.pcolormesh(grid['x'],grid['y'],pos,cmap=cmap,norm=norm,shading='gouraud',rasterized=True)
    bar=_axes(p,left+13,top+174,225,7)
    bar.imshow(np.linspace(lo,hi,256)[None,:],cmap=cmap,norm=norm,aspect='auto')
    bar.set_axis_off()
    for k,tick in enumerate(np.linspace(lo,hi,5)):
        p.label(left+13+225*k/4,top+191,_field_value(float(tick)),8.1,False,_SOFT,'center',limit=43)


def _maps(c, data, project, project_date='', inputs=None):
    p=_Page('Panel fields',_case_name(c,inputs),project=project,project_date=project_date,module='Panel FEM')
    _line(p,130,'Plan view on the original coordinates. X runs left to right and Y runs upwards. Each field uses its own scale.')
    for j,key in enumerate(('mesh','w','vm','r')):
        _map(p,data,key,36+272*(j%2),156+220*(j//2),c)
    _line(p,594,'Deflection comes from midplane corner nodes. Grey rims mark the region outside the sampled Gauss points.')
    _line(p,608,'Stress and strain show maxima through the thickness. The strain measure is the energy norm of '+_MEASURES[c['model']]+' strain.')
    if c['length_mm']/c['spacing_mm']>238/45:
        _line(p,622,'The transverse axis in the plan views is enlarged for legibility. Dimensions and field values remain unchanged.')
    p.heading(648,'Centreline deflection','Y = 0 mm    /    w = −Uz in mm, positive downwards')
    x=np.asarray(data['grids']['nodes']['x'])
    y=np.asarray(data['grids']['nodes']['y'])
    w=np.asarray(data['fields']['w']['values'])[len(y)//2,:]
    ax=_axes(p,97,668,433,78)
    ax.spines[['top','right','bottom','left']].set_visible(False)
    ax.grid(color=_LINE,linewidth=.52)
    ax.set_axisbelow(True)
    ax.plot(x,w,color=_INK,lw=1.5)
    ax.fill_between(x,0,w,color='#e7e7e7',alpha=.8)
    ax.scatter([0],[w[len(w)//2]],s=15,color=_INK,zorder=3)
    wticks=np.linspace(min(float(w.min()),0.),max(float(w.max()),1e-12),3)
    xticks=np.linspace(x[0],x[-1],5)
    ax.set_xticks(xticks,labels=[f'{v:.5g}' for v in xticks])
    ax.set_yticks(wticks,labels=[_field_value(v) for v in wticks])
    dy=wticks[-1]-wticks[0]
    ax.set(xlim=(x[0],x[-1]),ylim=(wticks[-1]+.05*dy,wticks[0]-.05*dy))
    ax.tick_params(axis='both',labelsize=8.5,length=0,pad=5,colors=_SOFT)
    p.label(313.5,776,'Distance from centre along X (mm)',8.5,False,_SOFT,'center')
    return p


def _basis(calc):
    """Report only the source parameters associated with the selected load set."""
    a,d=calc['inputs'],calc['details']
    ids={q['id'] for q in calc['loads']}
    lines=[]
    if 'manual' in ids:
        lines.append('Manual pressure is the user-entered uniform load. Hull length and speed affect the optional IRS plate factor only.')
    if a.get('vessel_m') is not None:
        if 'manual' in ids:
            lines.append(f"Hull length {_entered(a['vessel_m'],2)} m    /    Service speed {_entered(a.get('speed_kn'),2)} kn")
        else:
            lines.append(f"Hull length {_entered(a['vessel_m'],2)} m    /    Waterline {_entered(a['lwl_m'],2)} m    /    Service speed {_entered(a.get('speed_kn'),2)} kn    /    Station x/LWL {_entered(a['station_ratio'])}")
    if ids & {'rina','bv'}:
        lines.append(f"Draft {_num(a['draft_m'],3)} m    /    Block coefficient {_num(a['block_coefficient'],3)}    /    Panel elevations use the same baseline.")
    if 'rina' in ids:
        z=a['z_bottom_m'] if a['zone']=='bottom' else a['z_side_m']
        lines.append(f"RINA RES27 (2025)    /    Lower edge {_num(z,3)} m    /    aCG {_num(d['RINA_aCG_g'],3)} g    /    S {_num(d['RINA_S_m'],3)} m")
    if 'bv' in ids:
        lines.append(f"Bureau Veritas NR600 (2026)    /    {a['bv_navigation'].capitalize()} navigation    /    Section bottom {_num(a['z0_m'],3)} m    /    h1 {_num(d['BV_h1_m'],3)} m")
        if a['zone']=='side':
            lines.append(f"BV side lower edge {_num(a['z_side_m'],3)} m    /    Local breadth {_num(a['bwl_m'],3)} m    /    Governing term {d['BV_side_governing'].replace('_',' ')}")
    if calc.get('iso'):
        i=calc['iso']['details']
        branch='Equal pressures' if _iso_tie(i,a['zone']) else i['ISO_governing'].capitalize()+' branch'
        lines.append(f"ISO 12215-5:2019 (corrected 2024)    /    Category {i['ISO_category']}    /    {i['ISO_duty'].capitalize()} duty    /    {_num(i['ISO_mass_kg'],1)} kg    /    {_entered(i['ISO_speed_kn'],2)} kn")
        lines.append(f"Chine beam {_num(i['ISO_chine_m'])} m    /    Deadrise {_num(i['ISO_beta_deg'],1)}°    /    Canoe depth {_num(i['ISO_TC_m'],3)} m")
        lines.append(f"ISO craft mode at declared speed    /    {i['ISO_craft'].capitalize()} craft    /    {branch}")
        if a['zone']=='side':
            lines.append(f"ISO side centre ZQ {_num(i['ISO_ZQ_m'],3)} m and chine ZC {_num(i['ISO_ZC_m'],3)} m relative to the waterline. Positive is upwards.")
    if ids & {'tl','lr'}:
        lines.append(f"Draft {_num(a['draft_m'],3)} m. RINA and BV thickness estimates use the same selected reference pressure.")
    lines.extend(_source_notes(calc))
    lines.append(f"Class sizing uses E = {d['E_MPa']:g} MPa and yield strength = {d['Reh_MPa']:g} MPa independently of FEM settings.")
    return lines


def _remarks(job):
    calc=job['calculation']
    notes=_warnings(calc)
    if any(c['mesh']==7 for c in job['sets']):
        notes.append('M7 uses user-defined full-panel element counts. This grid is independent of the M2–M4 refinement study.')
    for model in dict.fromkeys(c['model'] for c in job['sets']):
        row=next(c for c in job['sets'] if c['model']==model)
        props=_properties(calc,row)
        if model=='QLV':
            if props['fem_qlv_scale']!=1. or props['fem_nu']!=.45:
                notes.append(f"QLV sensitivity case. Amplitudes are scaled by {props['fem_qlv_scale']:.6g} with fixed relaxation times, ν = {props['fem_nu']:.6g}. Changed parameters have no independent coupon validation.")
        elif props['fem_E_mpa']!=950. or props['fem_nu']!=.45:
            notes.append(f"{model} sensitivity case. The elastic material uses E = {props['E_used']:.7g} MPa and ν = {props['fem_nu']:.6g}.")
    for c in job['sets']:
        if c.get('mesh_warning'):
            notes.append(c['mesh_warning'])
    first=_properties(calc,job['sets'][0]) if job['sets'] else None
    if first and first['fem_temp_c']!=23.:
        notes.append(f"Panel temperature {first['fem_temp_c']:g} °C. Short-term stiffness is scaled by {first['temperature_factor']:.4f} "
                     'with the PE100 law of Yan et al. (2025), Eq. 7. Uniform temperature, no thermal strain and no long-term creep.')
    if first and first['fem_support']=='simple':
        notes.append('Simply supported edges bound the response from above. Stiffened hull panels lie between clamped and simply supported edges.')
    if any(c['model']=='QLV' for c in job['sets']):
        notes.append('QLV coefficients use PE100 pipe coupon tests by Yan et al. (2025), DOI 10.1016/j.conbuildmat.2025.141736. The fitting histories reached 1–4% strain. Transfer to extruded sheets needs independent validation.')
    if any(c.get('peak_gp_r_band')=='above_4pct' for c in job['sets']):
        notes.append('At least one QLV solution exceeds the 4% coupon calibration range. Review extrapolation before interpretation.')
    notes.append('The limits for numerical equilibrium are 1.01 × 10⁻⁴ N for the residual and 0.01 N for the load imbalance. Passing these checks does not demonstrate physical accuracy.')
    notes.append('The model omits transient slamming, weld and stiffener flexibility, global response and long-term creep. An independent pressure test of a rectangular PE100 sheet panel is still needed.')
    notes.append('See the Class Rules report for sizing inputs and assumptions. See VERIFICATION.md for numerical checks, coupon comparisons and their limitations.')
    return list(dict.fromkeys(notes))


_LIMIT_SPAN = 1.5      # bar length in units of the limit, as on screen


def reference_limits(calc, c):
    """Rows of the on-screen comparison: (quantity, limit, value, bound, unit). Comparison only."""
    rules={r['name']:r for r in calc.get('rules',[])}
    rina,bv=rules.get('RINA',{}),rules.get('Bureau Veritas',{})
    bend=max(c['max_abs_by_MPa'],c['max_abs_bx_MPa'])
    rows=[]
    if rina.get('limit_mm') is not None:
        rows.append(('Deflection','RINA guide, 2.5% of width',c['w_mid_mm'],rina['limit_mm'],'mm'))
    if rina.get('allowable_mpa') is not None:
        rows.append(('Bending stress','RINA allowable',bend,rina['allowable_mpa'],'MPa'))
    if bv.get('allowable_mpa') is not None:
        rows.append(('Bending stress','Bureau Veritas allowable',bend,bv['allowable_mpa'],'MPa'))
    return [row for row in rows if row[3]>0]


def _limit_notes(calc, c):
    m=_properties(calc,c)
    notes=['Limits use the class reference properties at 23 °C (E 950 MPa, yield 22 MPa). Bending stress is the larger of the two through-thickness bending components.']
    if m['fem_temp_c']!=23.:
        notes.append(f"The panel is solved at {m['fem_temp_c']:g} °C. The limits are not adjusted for temperature.")
    if m['fem_support']=='simple':
        notes.append('The RINA deflection formula assumes fixed edges. This panel is simply supported.')
    return _wrap(' '.join(notes),size=9,maximum=520)


def _limits(page, y, rows, notes):
    """Draw the comparison bars for the selected result and return the next free position."""
    page.heading(y,'Reference limits','Selected result    /    Comparison only, no acceptance decision')
    y+=24
    left,width=258,170
    for name,limit,value,bound,unit in rows:
        ratio=value/bound
        over=ratio>1
        page.label(36,y,name,9.1,True)
        page.label(118,y,limit,9,False,_SOFT,limit=132)
        page.rect(left,y-3,width,6,'#e6e9ed')
        page.rect(left,y-3,width*min(ratio/_LIMIT_SPAN,1.),6,'#a5540b' if over else '#2b5797')
        page.line(left+width/_LIMIT_SPAN,y-7,left+width/_LIMIT_SPAN,y+7,_INK,1.2)
        page.label(left+width+12,y,_compared(ratio,1.),9.6,True)
        page.label(559,y,f"{_field_value(value)} / {_num(bound,2)} {unit}"+('   above' if over else ''),8.8,False,
                   '#8a4508' if over else _SOFT,'right',limit=96)
        page.line(36,y+10,559,y+10)
        y+=20
    y+=6
    for line in notes:
        _line(page,y,line)
        y+=13
    return y+16


def _study(job,c,project,project_date=''):
    """Paginate method notes, preserving all warnings and the complete case list."""
    calc=job['calculation']
    unit=_Pressure(calc['inputs'])
    pages=[]
    def new(title,caption):
        page=_Page(title,caption,project=project,project_date=project_date,module='Panel FEM')
        pages.append(page)
        return page
    page=new('Solved cases','All cases use the entered thickness. The shaded row is the result shown on pages 1 and 2.')
    active=next(i for i,row in enumerate(job['sets']) if row['id']==c['id'])
    if len(job['sets'])>18 or len(job.get('mesh',[]))>6:
        raise ValueError('This study exceeds the supported number of FEM cases.')
    cases=[[row['load_label'],row['model'],'M'+str(row['mesh']),unit(row['p_kPa']),
            _field_value(row['w_mid_mm']),_field_value(row['max_von_mises_MPa']),
            _field_value(row['final_max_r_pct'])]
           for row in job['sets']]
    y=_table(page,125,[('Load',110),('Model',48),('Grid',40),(f'p ({unit.unit})',68),
                       ('w (mm)',70),('von Mises (MPa)',103),('r (%)',84)],cases,
             18 if len(cases)>10 else 22,active)
    _line(page,y+15,'w is the centre deflection. The von Mises stress and effective strain r are peak values at the final load.')
    y+=45
    if job.get('mesh'):
        page.heading(y,'Mesh sensitivity','M3 against M4    /    Absolute relative change')
        studies=[[r['load_id'].upper(),r['model'],_compared(r['w_delta_pct'],2.),
                  _compared(r['bx_delta_pct'],5.),_compared(r['by_delta_pct'],5.),
                  'Within target' if r['screen']=='WITHIN_TARGET' else 'Check',
                  _num(r.get('vm_delta_pct'),3),_num(r.get('r_delta_pct'),3)]
                 for r in job['mesh']]
        y=_table(page,y+15,[('Load',61),('Model',48),('w (%)',62),('Bx (%)',62),
                            ('By (%)',62),('w, Bx, By',89),('VM (%)',72),('r (%)',67)],studies,18)
        _line(page,y+16,'Targets cover w (2%) and bending Bx, By (5%) only. A dash indicates missing or near-zero reference data.')
        _line(page,y+30,'Review changes in peak von Mises stress (VM) and effective strain (r) separately. Neither has a target.')
        y+=62
    else:
        page.heading(y,'Mesh sensitivity')
        y=_paragraph(page,y+20,'No three-density comparison is available. Solve the same load and material model on M2, M3 and M4 to assess mesh sensitivity.')+11
    limits=reference_limits(calc,c)
    if limits:
        limit_notes=_limit_notes(calc,c)
        if y+40+20*len(limits)+13*len(limit_notes)>775:
            page=new('Reference limits','Rule limits beside the selected result.')
            y=137
        y=_limits(page,y,limits,limit_notes)
    basis=_basis(calc)
    notes=_remarks(job)
    if y+len(basis)*18+151>775:
        page=new('Study basis','Loading assumptions and limitations of the saved analysis.')
        y=137
    page.heading(y,'Loading assumptions',calc['inputs']['zone'].capitalize()+' panel')
    y+=23
    for line in basis:
        _line(page,y,line)
        y+=18
    y+=13
    blocks=[_wrap(note,size=9,maximum=506) for note in notes if note]
    if y+22+sum(13*len(b)+7 for b in blocks)>778 and y>535:
        page=new('Study notes','Scope and numerical checks for the saved analysis.')
        y=137
    page.heading(y,'Interpretation and scope')
    y+=23
    for block in blocks:
        if not block:
            continue
        if y+13*(min(len(block),45)-1)>778:
            page=new('Study notes','Scope and numerical checks for the saved analysis.')
            y=137
        page.rect(36,y-2,4,4,_INK)
        for line in block:
            if y>778:
                page=new('Study notes','Continued from the preceding page.')
                y=137
            page.label(49,y,line,9,False,_SOFT)
            y+=13
        y+=7
    return pages


def render_report(folder, selection, *, project='', project_date='', pressure_unit=None):
    """Return a self-contained A4 PDF of one selected result and its study.

    The caller passes a known local job directory, not a path from the browser.
    The selection must match one completed case in that directory. The optional
    display unit changes the PDF only. Archived data retain the original unit.
    """
    project=_project_name(project)
    project_date=_project_date(project_date)
    job, case, data = _read(folder,selection)
    if pressure_unit is not None:
        calc=job['calculation']
        inputs=dict(calc['inputs'],pressure_unit=pressure_unit)
        job=dict(job,calculation=dict(calc,inputs=inputs))
    with _PDF_LOCK:
        import matplotlib
        from matplotlib.backends.backend_pdf import PdfPages
        stream=BytesIO()
        meta=_metadata(_BRAND+' · Panel FEM · '+selection+(' · '+project if project else ''), project_date)
        with matplotlib.rc_context({'pdf.fonttype':42,'text.usetex':False,'savefig.bbox':None,
                                    'savefig.dpi':200,'font.family':'DejaVu Sans'}):
            try:
                pages=[_summary(job,case,project,project_date),_maps(case,data,project,project_date,job['calculation']['inputs']),
                       *_study(job,case,project,project_date)]
                with PdfPages(stream,metadata=meta) as pdf:
                    for number,page in enumerate(pages,1):
                        page.save(pdf,number,len(pages))
            except (TypeError, KeyError, IndexError, ArithmeticError) as exc:
                raise ValueError('This saved result is incomplete. Solve the panel again before exporting.') from exc
        return stream.getvalue()
