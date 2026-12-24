"""Standalone numerical verification and PE100 coupon comparison.

Run python validation.py [--out DIRECTORY]. The default output is
VALIDATION_RESULTS.zip next to this file. No case matrix or mesh sweep is run.
"""
import argparse
import csv
import hashlib
import json
import os
import sys
import tempfile
import zipfile
from pathlib import Path

for var in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[var] = '1'

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.ticker import FixedLocator, FuncFormatter
import verify
from viz import NOTICE, warning_text

ROOT = Path(__file__).resolve().parent
NAME = 'VALIDATION_RESULTS.zip'
INK, DARK, TEAL, MUTED = '#102f45', '#253f52', '#007367', '#486476'
PALE, RULE, WARN = '#e9f5f2', '#c8d6dd', '#9d3e2e'
OCEAN = LinearSegmentedColormap.from_list('ocean', [
    '#163657', '#15688b', '#229993', '#9cce70', '#f1da60', '#e68430', '#bf412b'])
STYLE = {'font.family':'DejaVu Sans', 'pdf.fonttype':42, 'axes.linewidth':.65,
         'text.color':INK, 'axes.labelcolor':MUTED, 'xtick.color':MUTED,
         'ytick.color':MUTED, 'axes.edgecolor':RULE, 'figure.facecolor':'white'}


def _label(fig,x,y,s,size=9,b=False,c=DARK,ha='left'):
    fig.text(x,1-y,s,fontsize=size,weight='bold' if b else 'normal',
             color=c,ha=ha,va='top',linespacing=1.42)


def _fill(fig,x,y,w,h,colour):
    fig.patches.append(Rectangle((x,1-y-h),w,h,facecolor=colour,
                                edgecolor='none',transform=fig.transFigure))


def _page(n,title,subheading):
    fig=plt.figure(figsize=(8.27,11.69))
    _fill(fig,.065,.037,.041,.0045,TEAL)
    _label(fig,.065,.051,'HDPE STUDIES     /     VERIFICATION',8.4,True,TEAL)
    _label(fig,.857,.051,'2026',8,False,MUTED,'right')
    _label(fig,.935,.051,f'{n}  /  3',8.4,True,MUTED,'right')
    _label(fig,.065,.082,title,19.5,True,INK)
    _label(fig,.065,.125,subheading,9.3,False,MUTED)
    _fill(fig,.065,.952,.87,.029,'#fff1f2')
    warning_text(fig,1-.9665,8.6)
    return fig


def _heading(fig,y,num,text):
    _label(fig,.065,y,num,11.1,True,TEAL)
    _label(fig,.115,y,text,11.1,True,INK)


def _table(fig,top,x,columns,lines,h=.029):
    for i,values in enumerate([columns]+lines):
        y=top+i*h
        _fill(fig,.065,y,.87,h,INK if i==0 else '#edf3f6' if i%2 else '#fafcfd')
        for j,(xx,s) in enumerate(zip(x,values)):
            col='white' if i==0 else (WARN if s=='REVIEW' else TEAL if s=='PASS' else INK)
            _label(fig,xx,y+.008,s,8.35,i==0 or j==0 or s in ('PASS','REVIEW'),
                   col,'left' if j==0 else 'right')


def _axis_style(ax):
    ax.set_axisbelow(True)
    ax.grid(which='major',axis='y',color=RULE,lw=.6)
    ax.tick_params(labelsize=8.1,length=2.5,pad=3)
    ax.spines[['top','right']].set_visible(False)


def _panel_data(path):
    with np.load(path,allow_pickle=False) as a:
        idx=a['mid']
        x=a['X'][idx][:,0,0]
        y=a['X'][idx][0,:,1]
        w=-a['U'][idx,2]
    half=np.r_[w[:0:-1],w].T
    return np.r_[-x[:0:-1],x],np.r_[-y[:0:-1],y],np.r_[half[:0:-1],half]


def _solver_page(folder,report,readings):
    fig=_page(1,'Numerical verification',
              'The pass status covers the numerical checks on pages 1 and 3. Page 2 reports coupon errors.')
    success=report['passed']
    _fill(fig,.065,.157,.87,.045,PALE if success else '#f8edea')
    _label(fig,.081,.171,'PASS' if success else 'REVIEW',9.6,True,TEAL if success else WARN)
    _label(fig,.192,.171,'All seven numerical checks met their targets.' if success else
           'One or more numerical checks exceeded tolerance.',9.4,True,INK)
    _heading(fig,.226,'01','Centre deflection compared with CalculiX 2.20')
    _label(fig,.065,.254,'600 × 400 × 10.0801 mm clamped panel   /   14 kPa   /   E = 950 MPa   /   ν = 0.45',9)
    fields=[_panel_data(folder/c/'field.npz') for c in ('LIN','NL')]
    norm=Normalize(0,max(1.,np.ceil(max(w.max() for x,y,w in fields))))
    for i,((x,y,w),title) in enumerate(zip(fields,('Linear elastic','Geometrically nonlinear elastic'))):
        x0=.082+.448*i
        ax=fig.add_axes([x0,.544,.371,.149])
        _label(fig,x0+.185,.284,title,9,True,TEAL,'center')
        ax.set_aspect('equal')
        dx,dy=.5*(x[1]-x[0]),.5*(y[1]-y[0])
        ax.imshow(w,extent=[x.min()-dx,x.max()+dx,y.min()-dy,y.max()+dy],
                  origin='lower',interpolation='bilinear',interpolation_stage='data',
                  norm=norm,cmap=OCEAN)
        ax.set(xlim=(x.min(),x.max()),ylim=(y.min(),y.max()))
        ax.contour(x,y,w,levels=np.arange(1,np.max(w)),colors='white',linewidths=.5,alpha=.72)
        ax.scatter(0,0,s=16,facecolor='white',edgecolor=INK,linewidth=.7,zorder=3)
        ax.axis('off')
    bar=fig.colorbar(plt.cm.ScalarMappable(norm=norm,cmap=OCEAN),
                     cax=fig.add_axes([.281,.522,.438,.010]),orientation='horizontal')
    bar.ax.tick_params(labelsize=7.6,length=2,pad=2)
    bar.set_label('Downward midsurface displacement (mm)',fontsize=8.3,labelpad=2)
    table=[]
    for k,title in (('LIN','Linear'),('NL','Nonlinear')):
        r=report[k]
        table.append([title,f"{r['w_python_mm']:.6f}",f"{r['w_ccx_reference_mm']:.6f}",
                      f"{r['abs_error_mm']:.2e}",'PASS' if r['passed'] else 'REVIEW'])
    _table(fig,.539,[.081,.416,.613,.793,.919],
           ['Model','Python (mm)','CalculiX (mm)','|Δ| (mm)','Check'],table)
    _label(fig,.065,.638,'Target  |Δ| ≤ 0.0001 mm. CalculiX values come from the supplied files at full load.\n'
           'Full-load midsurface values are shown here. Page 3 covers all nine comparisons.',8.65)
    _heading(fig,.700,'02','Analytical tests')
    r=report['patch']
    v=report['qlv_integration']
    _table(fig,.734,[.081,.553,.763,.919],['Quantity','Absolute error','Target','Check'],[
        [q,f'{val:.2e} {unit}',tol,('PASS' if val < 1e-10 else 'REVIEW') if unit!='MPa'
         else ('PASS' if v['passed'] else 'REVIEW')]
        for q,val,unit,tol in (
            ('Prism displacement',r['max_abs_u_error_mm'],'mm','< 1e−10 mm'),
            ('Prism load resultant',r['force_error_N'],'N','< 1e−10 N'),
            ('Prism residual',r['residual_N'],'N','< 1e−10 N'),
            ('Relaxation integral',v['max_abs_error_vs_quadrature_MPa'],'MPa','≤ 1e−4 MPa'))])
    _label(fig,.065,.897,'These checks assess implementation. A pressure test on a matching welded PE100 panel\n'
           'would be needed to establish experimental agreement for that structure.',8.9,False,MUTED)
    return fig


def _coupon_panel(fig,position,rows,keys,colours):
    ax=fig.add_axes(position)
    _axis_style(ax)
    ax.set_xscale('log')
    ax.set_xlim(4.,9000.)
    ax.xaxis.set_major_locator(FixedLocator([5,10,100,1000,7200]))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x,pos:f'{int(x):,}'))
    ax.minorticks_off()
    ax.set_xlabel('Elapsed time (s, log scale)',fontsize=8.3,labelpad=4)
    ax.set_ylabel('Nominal stress (MPa)',fontsize=8.3,labelpad=3)
    par=json.loads((ROOT/'fe'/'fit23.json').read_text(encoding='utf-8'))
    for (pct,ramp),color in zip(keys,colours):
        group=[r for r in rows if float(r['target_pct'])==pct and float(r['ramp_s'])==ramp]
        group.sort(key=lambda r:float(r['t_s']))
        t=[float(r['t_s']) for r in group]
        obs=[float(r['obs_MPa']) for r in group]
        # Include the ramp endpoint, even when it falls between digitized points.
        time=np.unique(np.r_[np.geomspace(min(t),max(t),200),t,ramp])
        fit=[verify._integral(par['k'],par['c_MPa'],par['tau_s'],pct/100.,ramp,x) for x in time]
        ax.plot(time,fit,color=color,lw=1.55)
        ax.plot(t,obs,ls='none',mec=color,mew=1.0,ms=4.4,marker='o',mfc='white')
    return ax


def _data_page(folder,report,readings):
    fig=_page(2,'PE100 pipe coupon comparison',
              'Nominal stress during tensile loading and relaxation at 23 °C. All series use the same coefficients.')
    _heading(fig,.174,'03','Calibration data')
    _label(fig,.065,.202,'Five-second ramps to the indicated strains. The strain then remains constant.',8.9)
    palette=['#396da5','#008f83','#bf7523','#944771']
    _coupon_panel(fig,[.137,.568,.775,.168],readings,[(v,5) for v in range(1,5)],palette)
    keys=[Line2D([0],[0],lw=1.8,color=c,label=f'{i+1}%') for i,c in enumerate(palette)]
    keys+=[Line2D([0],[0],ls='none',mec=INK,marker='o',mfc='white',ms=4.5,label='Digitized reading'),
           Line2D([0],[0],lw=1.6,color=INK,label='QLV model')]
    fig.legend(handles=keys,loc='center',bbox_to_anchor=(.505,.764),ncol=6,
               fontsize=8.5,frameon=False,columnspacing=1.65,handlelength=1.55,handletextpad=.45)
    _heading(fig,.494,'04','Data excluded from calibration')
    for i,((pct,ramp),col) in enumerate(zip(((1.5,5),(4,120)),(TEAL,'#a25620'))):
        start=.133+.445*i
        _label(fig,start+.166,.528,f'{pct:g}% strain  /  {ramp} s ramp',9.1,True,col,'center')
        ax=_coupon_panel(fig,[start,.304,.334,.14],readings,[(pct,ramp)],[col])
        if i:
            ax.set_xlim(15.,10000.)
            ax.xaxis.set_major_locator(FixedLocator([20,100,1000,7200]))
    data=[]
    for key,label in (('fit_5s','Calibration  /  5 s'),('holdout_5s','Excluded  /  5 s'),('holdout_120s','Excluded  /  120 s')):
        vals=report['yan23_data'][key]
        data.append([label,str(vals['n_points']),f"{vals['MAE_MPa']:.3f}",f"{vals['MAPE_pct']:.2f}%"])
    _table(fig,.761,[.081,.535,.731,.917],['Group','Readings','MAE (MPa)','MAPE'],data)
    _label(fig,.065,.889,'Lines show the model integral. Points come from one study and include repeated\n'
           'readings of the same history. These errors are descriptive and do not determine the pass status.',8.4)
    _label(fig,.065,.925,'Yan et al. (2025)   /   Figs. 4b, 11, 17b   /   doi.org/10.1016/j.conbuildmat.2025.141736',8.1,True,TEAL)
    return fig


def _extended_page(folder,report,readings):
    fig=_page(3,'Load path and stress recovery',
              'Direct checks at matching load levels. Pressure on the nonlinear panel follows the surface normal.')
    _heading(fig,.168,'05','CalculiX displacements and analytical field checks')
    lines=[]
    for key,label in [('LIN','Linear centre  /  3 readings'),('NL','NL centre  /  6 readings'),
                      ('bending','Bending stress recovery'),('rotation','Rigid rotation and stress'),
                      ('qlv_creep','QLV prism  /  16 times')]:
        item=report[key]
        if key in ('NL','LIN'):
            val,unit,limit=item['max_abs_error_mm'],'mm','≤ 1e−4 mm'
        elif key=='qlv_creep':
            val,unit,limit=item['max_abs_u_error_mm'],'mm','< 1e−7 mm'
        else:
            val,unit,limit=item['max_abs_error_MPa'],'MPa','< 1e−9 MPa'
        lines.append([label,f'{val:.2e} {unit}',limit,'PASS' if item['passed'] else 'REVIEW'])
    _table(fig,.202,[.081,.553,.763,.919],['Quantity','Peak error','Target','Check'],lines)
    _label(fig,.065,.388,'At full load, both models use bottom, middle and top nodes at the panel centre. The NL run\n'
           'also checks the middle node at 25%, 50% and 75% load. The stress checks use prescribed fields.',8.55)
    _heading(fig,.450,'06','Pressure-controlled creep in a synthetic prism')
    history=report['qlv_creep']['history']
    ax=fig.add_axes([.139,.367,.76,.131])
    _axis_style(ax)
    ax.set_xscale('log')
    t=[row['t_s'] for row in history]
    ax.plot(t,[row['w_scalar_mm']*1000 for row in history],color=TEAL,lw=1.6,label='Scalar history sum')
    ax.plot(t,[row['w_fe_mm']*1000 for row in history],ls='none',mec=INK,ms=4,marker='o',
            mfc='white',label='3D FEM')
    ax.axvline(5,color=MUTED,lw=.8,ls='--')
    ax.xaxis.set_major_locator(FixedLocator([.5,1,5,10,100,1000]))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x,pos:f'{x:g}'))
    ax.minorticks_off()
    ax.set_xlabel('Elapsed time (s, log scale)',fontsize=8.3,labelpad=3)
    ax.set_ylabel('Shortening (µm)',fontsize=8.3,labelpad=3)
    ax.legend(loc='lower right',fontsize=8.0,frameon=False)
    _label(fig,.065,.684,'The prism reaches 4 MPa in 5 s and stays under constant pressure until 1,000 s. The scalar\n'
           'solution uses the same time intervals. These are simulated values for a material check.',8.55)
    _heading(fig,.745,'07','Prediction errors in the excluded 120 s coupon test')
    data=[]
    for key,title in [('loading','Loading'),('hold','Hold')]:
        row=report['yan23_data']['holdout_120s']['by_phase'][key]
        data.append([title,str(row['n_points']),f"{row['bias_MPa']:+.3f}",
                     f"{row['RMSE_MPa']:.3f}",f"{row['MAPE_pct']:.2f}%"])
    _table(fig,.779,[.081,.356,.560,.761,.917],['Phase','Readings','Bias (MPa)','RMSE (MPa)','MAPE'],data)
    _label(fig,.065,.884,'Bias is the mean predicted stress minus measured stress. A negative value indicates\n'
           'underprediction. These observations describe one pipe coupon history at 4% strain.',8.55)
    return fig


def render(directory,report):
    with (directory/'relaxation.csv').open(encoding='utf-8-sig',newline='') as stream:
        readings=list(csv.DictReader(stream))
    with plt.rc_context(STYLE), PdfPages(directory/'verification_report.pdf',
          metadata={'Title':'HDPE Studies | Verification and coupon comparison | 2026'}) as pdf:
        for builder,name in ((_solver_page,'solver_checks'),(_data_page,'coupon_comparison'),
                             (_extended_page,'extended_checks')):
            fig=builder(directory,report,readings)
            try:
                fig.savefig(directory/(name+'.png'),dpi=190)
                pdf.savefig(fig)
            finally:
                plt.close(fig)


def run(out):
    """Run only the standalone checks, with a private temporary directory."""
    out=Path(out).resolve()
    out.mkdir(parents=True,exist_ok=True)
    target=out/NAME
    with tempfile.TemporaryDirectory(dir=out,prefix='pe100_check_') as stage:
        folder=Path(stage)/'results'
        print('Running seven numerical checks and the PE100 coupon comparison...',flush=True)
        report=verify.run(ROOT,folder)
        print('Preparing the comparison figures...',flush=True)
        render(folder,report)
        # Keep result provenance independent of any previous batch jobs.
        inputs=[ROOT/'fe'/'fit23.json',ROOT/'reference'/'validation'/'yan23.csv',
                ROOT/'reference'/'ccx'/'linear.dat',ROOT/'reference'/'ccx'/'nonlinear_p2.dat']
        hashes={f.relative_to(ROOT).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in inputs}
        (folder/'input_sha256.json').write_text(json.dumps(hashes,indent=2),encoding='utf-8')
        (folder/'NOTICE.txt').write_text(NOTICE+'\n',encoding='utf-8')
        summary=[NOTICE,'','Solver verification and PE100 pipe coupon comparison',
                 'Numerical checks  '+('PASS' if report['passed'] else 'REVIEW'),
                 'See verification_report.pdf for targets, data sources and limitations.',
                 'The coupon comparison does not validate a pressure-loaded rectangular panel.']
        (folder/'SUMMARY.txt').write_text('\n'.join(summary)+'\n',encoding='utf-8')
        archive=Path(stage)/NAME
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
            for path in sorted(folder.rglob('*')):
                if path.is_file():
                    z.write(path,path.relative_to(folder).as_posix())
            z.write(ROOT/'VERIFICATION.md','VERIFICATION.md')
        with zipfile.ZipFile(archive) as z:
            if z.testzip() is not None:
                raise OSError('Could not verify the new validation archive.')
        archive.replace(target)
    print('Numerical checks:', 'PASS' if report['passed'] else 'REVIEW',flush=True)
    print('Archive:',target,flush=True)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=ROOT,help='Output directory for VALIDATION_RESULTS.zip')
    sys.exit(0 if run(parser.parse_args().out)['passed'] else 2)
