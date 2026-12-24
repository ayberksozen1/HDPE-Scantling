"""Reproducible FE views from current solved rows and raw integration-point data.

The reference fields show the nonlinear elastic inshore 9 m midship bottom
pair. M4 is the main study grid in this release, M3 in legacy archives.
VTK keeps the quarter mesh as solved. 2-D and 3-D views reflect the symmetric
quarter across the two centre planes. Stress is never extrapolated to the rim.
"""
from pathlib import Path
import itertools
import math
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, Normalize, TwoSlopeNorm
from matplotlib.lines import Line2D
from matplotlib.cm import ScalarMappable
from matplotlib.patches import Rectangle
from matplotlib.transforms import Bbox

NOTICE = 'Research use only. Results may contain errors. Do not use for production or construction.'

NAVY = '#103146'
SLATE = '#415e70'
TEAL = '#006b63'
RULE = '#c9d8df'
SEA = LinearSegmentedColormap.from_list('sea', [
    '#152f51','#155f8b','#158998','#2eb594','#a6d16e','#f2dc59','#f59b36','#d94c2e'])
SIGNED = LinearSegmentedColormap.from_list('signed', [
    '#154e87','#549cc7','#d6e8ed','#fffbec','#f5d399','#ed9454','#ae293e'])
STYLE = {'font.family':'DejaVu Sans','text.color':NAVY,'xtick.color':SLATE,
         'ytick.color':SLATE,'axes.labelcolor':SLATE,'axes.edgecolor':'#8ca0aa',
         'axes.linewidth':.7,'pdf.fonttype':42,'axes.unicode_minus':True,
         'mathtext.fontset':'dejavusans','figure.facecolor':'white'}
LABELS = {'RR': 'RINA', 'BB': 'Bureau Veritas'}
PRESSURES = {'R': 'RINA', 'B': 'BV', 'T': 'TL', 'L': 'LR'}


def warning_text(fig, y, size):
    """Keep the three warning phrases together in both vector and raster output."""
    from matplotlib.offsetbox import AnchoredOffsetbox, HPacker, TextArea
    phrases = (('Research use only.', 'bold'),
               (' Results may contain errors. ', 'normal'),
               ('Do not use for production or construction.', 'bold'))
    parts = [TextArea(text, textprops=dict(fontsize=size, weight=weight, color='#b71920'))
             for text, weight in phrases]
    strip = HPacker(children=parts, align='baseline', pad=0, sep=0)
    fig.add_artist(AnchoredOffsetbox(loc='center', child=strip, pad=0, borderpad=0,
                                     bbox_to_anchor=(.5, y), bbox_transform=fig.transFigure,
                                     frameon=False))


def _mesh_label(rows):
    """Refuse to place results from different meshes under a single title."""
    levels = {int(r['mesh']) for r in rows}
    if len(levels) != 1:
        raise ValueError('Expected a single mesh level in each figure.')
    return 'M' + str(levels.pop())


def _text(fig, x, y, text, size, weight='normal', color=NAVY, align='left'):
    fig.text(x, y, text, ha=align, va='top', fontsize=size, color=color, weight=weight)


def _line(fig, y):
    fig.lines.append(Line2D([.058,.946], [y,y], transform=fig.transFigure, lw=.85, color=RULE))


def _save(fig, path):
    # Matplotlib otherwise rasterises continuous colour bars in vector PDFs.
    for axes in fig.axes:
        for obj in axes.collections:
            obj.set_rasterized(False)
    try:
        # Keep all plot positions intact and append a separate warning strip.
        width, height = fig.get_size_inches()
        foot = Bbox.from_extents(0, -.52, width, height)
        warning_text(fig, -.224/height, 10.4)
        for ext in ('.png','.pdf'):
            fig.savefig(path.with_suffix(ext), dpi=190, facecolor='white', bbox_inches=foot)
    finally:
        plt.close(fig)


def _valid(row, *keys):
    try:
        return all(math.isfinite(float(row[k])) for k in keys)
    except (ValueError, KeyError, TypeError):
        return False


def _full(z, skip):
    # Skip one centreline only for nodal fields. No Gauss point lies on that line.
    t = np.concatenate((z[::-1], z[skip:]), axis=0).T
    return np.concatenate((t[::-1], t[skip:]), axis=0)


def _load(row, path, folder):
    s = int(row['s_mm'])
    with np.load(path, allow_pickle=False) as data:
        mid = data['mid']
        node = data['X']
        u = data['U']
        x = node[mid][:,0,0]
        y = node[mid][0,:,1]
        w = -u[mid,2]
        gx, gy, by = data['x_gp'], data['y_gp'], data['by']
        if not (np.allclose([x[-1],y[-1],node[:,2].max()], [300,s/2,float(row['t_mm'])])
                and np.isclose(w[0,0],float(row['w_mid_mm']))
                and np.isclose(abs(by).max(),float(row['max_abs_by_MPa']))
                and np.isfinite(w).all() and np.isfinite(by).all()):
            raise ValueError(f"Field / case mismatch for {row['case_id']}")
        _vtk(folder, row, data)
    return (row, (np.r_[-x[:0:-1],x], np.r_[-y[:0:-1],y], _full(w,1)),
            (np.r_[-gx[::-1],gx], np.r_[-gy[::-1],gy], _full(by,0)))


def _vtk(folder, row, data):
    # Convert fem.offsets(3) lexicographic serendipity order to VTK type 25.
    native = [p for p in itertools.product((-1,0,1), repeat=3) if p.count(0)<=1]
    corners = np.array([[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],
                        [-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]])
    edges = np.array([(0,1),(1,2),(2,3),(3,0),(4,5),(5,6),(6,7),(7,4),(0,4),(1,5),(2,6),(3,7)])
    loc = np.vstack([corners,corners[edges].mean(axis=1)])
    order = [native.index(tuple(pt)) for pt in loc]
    node, u, con = data['X'], data['U'], data['conn'][:,order]
    stress = data['sigma'].reshape(len(con),-1,3,3)
    if not (np.allclose(node[con[:,:8]][:,edges].mean(axis=2),node[con[:,8:]])
            and np.all(np.linalg.det(node[con[:,[1,3,4]]]-node[con[:,0]][:,None])>0)
            and np.isfinite(stress).all() and np.isfinite(u).all()):
        raise ValueError('Invalid quadratic hexahedron or non-finite field')
    dst = folder/'vtk'
    dst.mkdir(exist_ok=True)
    level = _mesh_label([row])
    file = dst/(str(row['case_id'])+'_'+level+'_NL.vtk')
    with file.open('w', encoding='ascii', newline='\n') as f:
        f.write('# vtk DataFile Version 3.0\n'+str(row['case_id'])+' | NL '+level+' quarter, mm, MPa. '+NOTICE+'\nASCII\nDATASET UNSTRUCTURED_GRID\n')
        f.write(f'POINTS {len(node)} double\n')
        np.savetxt(f,node,fmt='%.12g')
        f.write(f'CELLS {len(con)} {21*len(con)}\n')
        np.savetxt(f,np.c_[np.full(len(con),20),con],fmt='%d')
        f.write(f'CELL_TYPES {len(con)}\n'+'25\n'*len(con))
        f.write(f'POINT_DATA {len(node)}\nVECTORS U_mm double\n')
        np.savetxt(f,u,fmt='%.12g')
        f.write('SCALARS downward_mm double 1\nLOOKUP_TABLE default\n')
        np.savetxt(f,-u[:,2],fmt='%.12g')
        # Mean Cauchy stress in 3-D solids differs from the thickness moment in the 2-D maps.
        f.write(f'CELL_DATA {len(con)}\nSCALARS mean_sigma_yy_MPa double 1\nLOOKUP_TABLE default\n')
        np.savetxt(f,stress[:,:,1,1].mean(axis=1),fmt='%.12g')


def _maps(folder, s, pair):
    level = _mesh_label(row for row, *_ in pair)
    area = 'INSHORE    /    ' if pair[0][0].get('area') == 'inshore' else ''
    fig = plt.figure(figsize=(11.8, 10.45+(s-400)*.0062))
    _text(fig,.058,.974,'PE100    /    LOCAL PLATE RESPONSE',10,'bold',TEAL)
    _text(fig,.946,.974,area+'9 m    •    20 kn    /    MIDSHIP BOTTOM',10,'bold',TEAL,'right')
    _text(fig,.058,.938,'Panel response under two pressure and thickness pairs',19.8,'bold')
    _text(fig,.058,.896,f'600 × {s} mm    /    Four clamped edges    /    Geometrically nonlinear elastic model    /    {level} mesh',10.7,color=SLATE)
    _line(fig,.867)
    wlim = max(.01, math.ceil(max(arr[1][2].max() for arr in pair)*2)/2)
    smin = min(-.5, math.floor(min(arr[2][2].min() for arr in pair)*2)/2)
    smax = max(.5, math.ceil(max(arr[2][2].max() for arr in pair)*2)/2)
    dlo = min(0., min(arr[1][2].min() for arr in pair))
    scales = [(Normalize(dlo,wlim), SEA, 'Downward displacement (mm)'),
              (TwoSlopeNorm(0,smin,smax), SIGNED, 'Bending stress (MPa)')]
    for i, (row, w, stress) in enumerate(pair):
        x0 = .086+.417*i
        _text(fig,x0,.848,LABELS[row['pair']]+'    /    '+row['pair']+('    /    User override' if row.get('override_id') else ''),12.5,'bold')
        _text(fig,x0,.820,f"p = {float(row['p_kPa']):.3f} kPa     ·     t = {float(row['t_mm']):.3f} mm",10.8,color=SLATE)
        for j,(xx,yy,zz) in enumerate([w,stress]):
            pos = [.513,.153][j]
            height = .254
            ax = fig.add_axes([x0,pos,.342,height])
            xx, yy = xx+300, yy+s/2
            norm, cmap, legend = scales[j]
            if j == 0:
                label = f"Centre deflection    {float(row['w_mid_mm']):.3f} mm"
                ax.plot(300,s/2,'o',ms=4.8,mec=NAVY,mew=.7,mfc='white',zorder=10)
            else:
                label = r'Peak  $|\sigma_{b,y}|$    '+f"{float(row['max_abs_by_MPa']):.3f} MPa"
            levels = np.linspace(norm.vmin,norm.vmax,101)
            ax.contourf(xx,yy,zz,levels=levels,norm=norm,cmap=cmap)
            isolines = [q for q in levels[10:-1:10] if zz.min()<q<zz.max()]
            if isolines:
                ax.contour(xx,yy,zz,levels=isolines,colors='white' if not j else NAVY,linewidths=.5,alpha=.60,linestyles='solid')
            ax.set_aspect('equal')
            ax.set(xlim=(0,600), ylim=(0,s), xticks=np.arange(0,601,100), yticks=np.arange(0,s+1,100))
            ax.tick_params(labelsize=8.5,length=3,pad=4)
            ax.set_ylabel('y (mm)',fontsize=9.4)
            if j:
                ax.set_xlabel('x (mm)',labelpad=3,fontsize=9.4)
            _text(fig,x0,pos+height+.021,label,10.4,'bold',TEAL)
            if i==1:
                cax = fig.add_axes([.88,pos+.006,.016,height-.012])
                cb = fig.colorbar(ScalarMappable(norm,cmap),cax=cax)
                cb.ax.tick_params(labelsize=9,length=3)
                cb.set_label(legend,fontsize=10,labelpad=9)
    _line(fig,.092)
    _text(fig,.058,.077,'Top row shows downward midsurface displacement. Bottom row shows the y-direction bending component on the loaded face.',9.35,color=SLATE)
    _text(fig,.058,.054,'Tension is positive. Stresses are integrated through the thickness on Gauss lines. Each row uses a common colour scale.',9.35,color=SLATE)
    _text(fig,.058,.031,'Illustrative case    •    Quasi-static pressure    •    Symmetric quarter mesh    •    No bottom slamming',9.25,'bold',TEAL)
    _save(fig,folder/f'fields_{s}')


def _surface(folder, pair):
    level = _mesh_label(row for row, *_ in pair)
    area = 'INSHORE    /    ' if pair[0][0].get('area') == 'inshore' else ''
    fig = plt.figure(figsize=(12,5.75))
    _text(fig,.05,.956,f'PE100    /    {area}9 m    /    20 kn    /    NL {level}    /    ILLUSTRATIVE QUASI-STATIC LOADS',10,'bold',TEAL)
    _text(fig,.05,.886,'Deflected midsurface of the bottom panel',20,'bold')
    maximum = max(f[1][2].max() for f in pair)
    scale = max(1,math.floor(100/max(maximum,1e-6)))
    _text(fig,.05,.805,'600 × 400 mm    /    All edges clamped    /    Vertical displacement magnified '+str(scale)+'×',10.6,color=SLATE)
    norm = Normalize(0, max(.5,math.ceil(maximum*2)/2))
    for i,(row,(x,y,z),_) in enumerate(pair):
        X,Y=np.meshgrid(x,y)
        ax=fig.add_axes([-.035+.487*i,.05,.58,.64],projection='3d',computed_zorder=False)
        ax.view_init(elev=31,azim=-65)
        ax.set_proj_type('ortho')
        ax.set_box_aspect((600,400,125),zoom=1.27)
        colors=SEA(norm((z[1:,1:]+z[1:,:-1]+z[:-1,1:]+z[:-1,:-1])/4))
        obj=ax.plot_surface(X,Y,-scale*z,facecolors=colors,linewidth=.4,shade=False,antialiased=True,rstride=1,cstride=1)
        obj.set_clip_on(False)
        obj.set_edgecolor((.02,.16,.23,.55))
        obj.set_linewidth(.45)
        ax.set(xlim=(-300,300),ylim=(-200,200),zlim=(-110,15))
        ax.set_axis_off()
        xp=.258+.487*i
        _text(fig,xp,.737,LABELS[row['pair']]+(' (override)' if row.get('override_id') else '')+f"     {float(row['w_mid_mm']):.3f} mm",14,'bold',NAVY,'center')
        _text(fig,xp,.662,f"{float(row['p_kPa']):.3f} kPa    /    {float(row['t_mm']):.3f} mm",10.25,'normal',SLATE,'center')
    ax=fig.add_axes([.25,.109,.5,.026])
    cb=fig.colorbar(ScalarMappable(norm,SEA),cax=ax,orientation='horizontal')
    cb.set_label('Downward displacement (mm)     •     Actual values',fontsize=10)
    cb.ax.tick_params(labelsize=8)
    _save(fig,folder/'deflected_400')


def _convergence(folder, meshes):
    # A numerical series may be linked to different vessel speeds and rules.
    # Give that series a single vote in each median. Interactive summaries
    # have no M3 job IDs and remain grouped by their named load and model.
    batch=bool(meshes) and all(r.get('m3_job_id') for r in meshes)
    if batch:
        meshes=list({r['m3_job_id']:r for r in meshes}.values())
    valid = [r for r in meshes if _valid(r, *(f'{name}_M{i}' for name in ('w','by') for i in (2,3,4)))
             and abs(float(r['w_M4']))>1e-12 and abs(float(r['by_M4']))>1e-12]
    if not valid:
        return
    fig=plt.figure(figsize=(12.2,6.65))
    _text(fig,.058,.955,'PE100    /    NUMERICAL CHECKS',10,'bold',TEAL)
    heading='DISTINCT COMPLETE SERIES' if batch else 'COMPLETE MESH SERIES'
    _text(fig,.946,.955,f'{len(valid)} {heading}',10,'bold',TEAL,'right')
    _text(fig,.058,.89,'Sensitivity to mesh refinement',20,'bold')
    _text(fig,.058,.811,'Absolute change relative to the finest mesh for the same load, thickness and material model.',10.7,color=SLATE)
    _line(fig,.757)
    for i,(field,title) in enumerate([('w','Centre deflection'),('by','Peak bending stress in y')]):
        x0=.086+.474*i
        ax=fig.add_axes([x0,.265,.368,.366])
        _text(fig,x0,.706,title,12.6,'bold')
        q=np.array([[float(r[f'{field}_M{k}']) for k in (2,3,4)] for r in valid])
        vals=100*np.abs(q-q[:,2:])/np.abs(q[:,2:])
        x=np.arange(3)
        vmax=max(.01,vals.max())
        for series in vals:
            ax.plot(x,series,c='#8bb6ce',alpha=.47,lw=1)
        for fn,clr,lab in [(np.max,TEAL,'Maximum'),(np.median,'#bf6128','Median')]:
            agg=fn(vals,axis=0)
            ax.plot(x,agg,lw=2.1,marker='o',ms=5,color=clr,label=lab)
        peak=vals[:,1].max()
        _text(fig,x0,.665,f'M3 to M4    /    maximum {peak:.3f}%',10.4,'bold',TEAL)
        ax.set_xticks(x,['M2','M3','M4'])
        ax.set_ylim(-.04*vmax,vmax*1.10)
        ax.set_xlim(-.09,2.1)
        ax.set_axisbelow(True)
        ax.grid(axis='y',color=RULE,lw=.6)
        ax.set_ylabel('Absolute change (%)',fontsize=9.6)
        ax.spines[['top','right']].set_visible(False)
        ax.tick_params(labelsize=9)
        if i==1:
            ax.legend(loc='upper right',frameon=False,fontsize=9)
    _line(fig,.17)
    units='distinct FEM series' if batch else 'load and model pairs'
    _text(fig,.058,.139,f'Thin lines show {units}. The maximum and median count each series once per mesh and response.',9.6,color=SLATE)
    _text(fig,.058,.091,'M4 is the numerical reference. Its zero relative change does not establish an exact solution or experimental agreement.',9.6,color=SLATE)
    if any('vm_delta_pct' in r for r in valid):
        _text(fig,.058,.043,'See mesh.csv for x bending and the separate von Mises and final r diagnostics. The screen sets no limits for those diagnostics.',9.4,color=SLATE)
    _save(fig,folder/'mesh')


def _speed(folder,rows):
    # Separate speed cases can share the same FEM physics. No interpolation or infill.
    speeds, lengths = (15,20,30,40), (6,9,12,15,18)
    valid = [r for r in rows if r.get('area','inshore')=='inshore' and r['pair'] in LABELS and int(r['s_mm'])==500
             and int(r['speed_kn']) in speeds and int(r['L_m']) in lengths and r['zone'] in ('bottom','side')]
    if len(set(r['speed_kn'] for r in valid))<2:
        return
    tabs = np.full((2,2,4,5),np.nan)
    review = np.zeros_like(tabs, dtype=bool)
    for r in valid:
        ind=(int(r['zone']=='side'),int(r['pair']=='BB'),speeds.index(int(r['speed_kn'])),lengths.index(int(r['L_m'])))
        tabs[ind]=float(r['w_mid_mm'])
        flags=str(r.get('flags',''))
        review[ind]=('RINA_ACG_' in flags if r['pair']=='RR' else 'BV_PLANING_REVIEW' in flags)
    if not np.isfinite(tabs).any():
        return
    fig=plt.figure(figsize=(11.9,8.5))
    area = 'INSHORE    /    ' if valid[0].get('area') == 'inshore' else ''
    _text(fig,.058,.965,f'PE100    /    {area}DESIGN SPEEDS    /    NL {_mesh_label(valid)}',10,'bold',TEAL)
    _text(fig,.058,.915,'Centre deflection by vessel length and design speed',19,'bold')
    basis='Includes user overrides. Inspect inputs_resolved.csv' if any(r.get('override_id') for r in valid) else 'Each pressure paired with its own rule thickness'
    _text(fig,.058,.857,f'600 × 500 mm    /    {basis}    /    Illustrative quasi-static analysis',10.6,color=SLATE)
    _line(fig,.811)
    scale=Normalize(0,max(.01,np.nanmax(tabs)))
    cmap=plt.get_cmap('Blues')
    for i,form in enumerate(('Bottom','Side')):
        for j,key in enumerate(('RR','BB')):
            lo=.566-.346*i
            left=.104+.418*j
            _text(fig,left,lo+.216,form+'    /    '+LABELS[key],11.5,'bold')
            ax=fig.add_axes([left,lo,.352,.176])
            arr=tabs[i,j]
            ax.set(ylim=(3.5,-.5),xlim=(-.5,4.5))
            for (k,l),value in np.ndenumerate(arr):
                present=np.isfinite(value)
                clr=cmap(scale(value)) if present else '#eef2f5'
                ax.add_patch(Rectangle((l-.5,k-.5),1,1,fc=clr,ec='white',lw=1))
                txt = f'{value:.2f}' + (' *' if review[i,j,k,l] else '') if present else '—'
                ax.text(l,k,txt,va='center',ha='center',fontsize=9.0,
                        color='white' if present and scale(value)>.61 else NAVY)
            ax.set_xticks(range(len(lengths)),[str(l) for l in lengths])
            ax.set_yticks(range(len(speeds)),[str(v) for v in speeds])
            ax.set_ylabel('Speed (kn)',labelpad=6,fontsize=9)
            ax.set_xlabel('Nominal length (m)',labelpad=4,fontsize=9)
            ax.tick_params(labelsize=9,length=0,pad=4)
            for sp in ax.spines.values():sp.set_visible(False)
    cb=fig.colorbar(ScalarMappable(norm=scale,cmap=cmap),cax=fig.add_axes([.896,.22,.014,.52]))
    cb.ax.tick_params(labelsize=8.6)
    cb.set_label('Deflection (mm)',fontsize=9.6,labelpad=7)
    _line(fig,.131)
    _text(fig,.058,.108,'Dashes indicate missing or excluded cases. Several design speeds can share one load and one FEM solution.',9.5,color=SLATE)
    if review.any():
        _text(fig,.058,.077,'* Review the RINA operating envelope (acceleration ≥ 2 g) or the BV planing speed threshold, as applicable.',9.5,color=SLATE)
    _text(fig,.058,.046,'Review rule limits and impact loads separately. These comparisons do not constitute class approval.',9.5,'bold',TEAL)
    _save(fig,folder/'design_speeds')


def _area_table(rows, response):
    """One cell per physical input or result, irrespective of the number of aliases."""
    columns = ('R', 'B', 'I') if response else (6, 9, 12, 15, 18)
    panels = ('NL', 'QLV') if response else ('bottom', 'side')
    values = np.full((2, 2, len(PRESSURES), len(columns)), np.nan)
    for r in rows:
        area = r.get('area')
        if area not in ('inshore','offshore') or int(r['speed_kn']) != 20 or int(r['s_mm']) != 500:
            continue
        load, plate = r['pair']
        if load not in PRESSURES or (response and (int(r['L_m']) != 9 or r['zone'] != 'bottom')):
            continue
        panel = r['model'] if response else r['zone']
        col = plate if response else int(r['L_m'])
        if panel not in panels or col not in columns:
            continue
        ix = (int(area == 'offshore'), panels.index(panel), tuple(PRESSURES).index(load), columns.index(col))
        value = float(r['w_mid_mm'] if response else r['p_kPa'])
        if np.isfinite(values[ix]) and not math.isclose(value, values[ix], abs_tol=1.e-10):
            raise ValueError(f"Conflicting values in the {area} comparison for {r['case_id']}")
        values[ix] = value
    return values


def _areas(folder, rows, response):
    """Compare the two study areas on one scale. Gaps are never filled from another rule."""
    values = _area_table(rows, response)
    if not all(np.isfinite(area).any() for area in values):
        return
    if response:
        title = 'Centre deflection under each pressure and thickness combination'
        caption = '9 m workboat    /    Midship bottom    /    The thickness from each method is held fixed as pressure changes.'
        labels, axis = ('RINA','BV','IRS'), 'Thickness source'
        panels = ('Nonlinear elastic','Viscoelastic QLV')
        unit, stem = 'Deflection (mm)', 'cross_response'
    else:
        title = 'Quasi-static pressure by vessel length and operating area'
        caption = 'Midship panels    /    One value per pressure source, independent of the thickness and material model.'
        labels, axis = ('6','9','12','15','18'), 'Nominal length (m)'
        panels = ('Bottom','Side')
        unit, stem = 'Pressure (kPa)', 'pressure_sources'
    fig = plt.figure(figsize=(12.5, 8.7))
    _text(fig,.058,.966,'PE100    /    GENERAL PURPOSE WORKBOAT',10,'bold',TEAL)
    _text(fig,.946,.966,f'20 kn    /    600 × 500 mm    /    {_mesh_label(rows)}',10,'bold',TEAL,'right')
    _text(fig,.058,.915,title,17.2,'bold')
    _text(fig,.058,.861,caption,10.4,color=SLATE)
    _line(fig,.82)
    norm = Normalize(0,max(.01,np.nanmax(values)))
    cmap = plt.get_cmap('BuGn' if response else 'Blues')
    for area,name in enumerate(('Inshore','Offshore')):
        for j,panel in enumerate(panels):
            bottom,left = .572-.339*area,.118+.409*j
            _text(fig,left,bottom+.216,name+'    /    '+panel,11.7,'bold')
            ax = fig.add_axes([left,bottom,.322,.174])
            for (y,x),value in np.ndenumerate(values[area,j]):
                present = np.isfinite(value)
                color = cmap(norm(value)) if present else '#eff2f3'
                ax.add_patch(Rectangle((x-.5,y-.5),1,1,fc=color,ec='white',lw=1))
                ax.text(x,y,f'{value:.2f}' if present else '—',ha='center',va='center',fontsize=9.6,
                        color='white' if present and norm(value)>.61 else NAVY)
            ax.set(xlim=(-.5,len(labels)-.5),ylim=(len(PRESSURES)-.5,-.5))
            ax.set_xticks(range(len(labels)),labels)
            ax.set_yticks(range(len(PRESSURES)),list(PRESSURES.values()))
            ax.set_xlabel(axis,labelpad=5,fontsize=9.3)
            ax.set_ylabel('Pressure source',labelpad=7,fontsize=9.3)
            ax.tick_params(labelsize=9.2,length=0,pad=4)
            for spine in ax.spines.values():
                spine.set_visible(False)
    cb = fig.colorbar(ScalarMappable(norm=norm,cmap=cmap),cax=fig.add_axes([.89,.235,.014,.51]))
    cb.ax.tick_params(labelsize=8.8)
    cb.set_label(unit,fontsize=10,labelpad=8)
    _line(fig,.143)
    _text(fig,.058,.118,'BV = Bureau Veritas     •     TL = Türk Loydu 2019 (p1)     •     LR = Lloyd’s Register 2026 (shell, PSP = PBP)',9.5,color=SLATE)
    _text(fig,.058,.084,'Dashes mark excluded or unavailable results. Offshore cases exclude RINA. Only completed cases are shown.',9.5,color=SLATE)
    _text(fig,.058,.05,'Quasi-static comparison only. Slamming and class approval are outside the scope of this study.',9.5,'bold',TEAL)
    _save(fig,folder/stem)


def generate(out,rows,meshes,fields):
    """Render available figures. Return paths relative to out for the result archive."""
    out=Path(out)
    folder=out/'plots'
    folder.mkdir(exist_ok=True,parents=True)
    # Clean only our own reproducible outputs, so a subset run cannot inherit older plots.
    for stem in ('fields_400','fields_500','fields_600','deflected_400','mesh','design_speeds',
                 'pressure_sources','cross_response'):
        for suffix in ('.png','.pdf'):
            (folder/(stem+suffix)).unlink(missing_ok=True)
    names=[f'20-09D{s}-{code}' for s in (400,500,600) for code in LABELS]
    for name in names:
        for level in ('M3','M4'):
            (folder/'vtk'/(name+'_'+level+'_NL.vtk')).unlink(missing_ok=True)
    valid = [r for r in rows if r.get('model') in ('NL','QLV') and
             _valid(r,'mesh','s_mm','p_kPa','t_mm','speed_kn','L_m','w_mid_mm','max_abs_by_MPa')]
    level = 4 if any(r.get('area') or int(r['mesh'])==4 for r in valid) else 3
    main = [r for r in valid if int(r['mesh'])==level]
    base = [r for r in main if r['model']=='NL' and r.get('area','inshore')=='inshore']
    records = {r['case_id']:r for r in base}
    with plt.rc_context(STYLE):
        for s in (400,500,600):
            pair=[]
            for key in LABELS:
                name=f'20-09D{s}-{key}'
                if name in records and fields.get(name) and Path(fields[name]).is_file():
                    pair.append(_load(records[name],fields[name],folder))
            if len(pair)==2:
                _maps(folder,s,pair)
                if s==400:
                    _surface(folder,pair)
        _convergence(folder,meshes)
        _speed(folder,base)
        _areas(folder,main,False)
        _areas(folder,main,True)
    return sorted(p.relative_to(out).as_posix() for p in folder.rglob('*') if p.is_file())
