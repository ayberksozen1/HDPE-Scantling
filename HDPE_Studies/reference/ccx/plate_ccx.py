"""Reproduce the 600 x 400 mm quarter-plate check with CalculiX 2.20.
Run python plate_ccx.py --write (inputs only) or python plate_ccx.py (ccx on PATH).
Positive z points up. P2 acts inward on the z-positive surface. Units: N, mm, MPa.
Nonlinear P2 follows surface motion. Nonlinear dead applies consistent
nodal forces of constant magnitude and direction on the reference surface.
The CLAMP output in .dat is raw internal nodal force. To recover total reaction
subtract any applied load on constrained nodes (e.g. -19.768519 N, linear).
"""
import csv, os, subprocess, sys
from pathlib import Path
from collections import defaultdict

nx,ny,nz=18,12,4
L,W,H=600.,400.,10.080059098
p,E,nu=.014,950.,.45
out=Path(__file__).resolve().parent
os.chdir(out)
nodes={}; coords=[]; fixed=[]; sx=[]; sy=[]
for k in range(2*nz+1):
    for j in range(2*ny+1):
        for i in range(2*nx+1):
            if i%2+j%2+k%2>1: continue
            n=len(nodes)+1
            nodes[i,j,k]=n
            coords.append((i*L/(4*nx),j*W/(4*ny),(k-nz)*H/(2*nz)))
            if i==2*nx or j==2*ny: fixed.append(n)
            else:
                if i==0: sx.append(n)
                if j==0: sy.append(n)
ctr=[nodes[0,0,k] for k in (0,nz,2*nz)]
# Eight corners then bottom, top and vertical edge midpoints.
corners=[(0,0,0),(2,0,0),(2,2,0),(0,2,0),(0,0,2),(2,0,2),(2,2,2),(0,2,2)]
edges=[(0,1),(1,2),(2,3),(3,0),(4,5),(5,6),(6,7),(7,4),(0,4),(1,5),(2,6),(3,7)]
local=corners+[tuple((a+b)//2 for a,b in zip(corners[u],corners[v])) for u,v in edges]
def ids(v): return ','.join(map(str,v))
def group(key,tab):
    return [f'*NSET,NSET={key}']+[ids(tab[i:i+12]) for i in range(0,len(tab),12)]
deck=['*HEADING','Clamped HDPE plate | 600x400 quarter solid C3D20R | N,mm,MPa','*NODE']
deck += [f'{n},{x:.12g},{y:.12g},{z:.12g}' for n,(x,y,z) in enumerate(coords,1)]
deck.append('*ELEMENT,TYPE=C3D20R,ELSET=SOLID')
m=0; dead=defaultdict(float)
for k in range(nz):
    for j in range(ny):
        for i in range(nx):
            m+=1
            e=[nodes[2*i+a,2*j+b,2*k+c] for a,b,c in local]
            deck += [ids([m]+e[:15])+',',ids(e[15:])]
            if k==nz-1:
                F=-p*L*W/(4*nx*ny)
                for n in e[4:8]: dead[n]-=F/12
                for n in e[12:16]: dead[n]+=F/3
assert abs(sum(dead.values())+840)<1e-8
deck+=group('CLAMP',fixed)+group('XSYM',sx)+group('YSYM',sy)+group('CTR',ctr)
deck+=['*ELSET,ELSET=TOP,GENERATE',ids([m-nx*ny+1,m,1]),
       '*MATERIAL,NAME=PE','*ELASTIC',f'{E},{nu}',
       '*SOLID SECTION,ELSET=SOLID,MATERIAL=PE','*BOUNDARY',
       'CLAMP,1,3','XSYM,1,1','YSYM,2,2']
cases=['linear','nonlinear_p2','nonlinear_dead']
def make(case):
    d=deck.copy()
    if case=='linear': d+=['*STEP','*STATIC']
    else: d+=['*STEP,NLGEOM,INC=100','*STATIC','0.25,1.0,1.e-6,0.25']
    if case=='nonlinear_dead':
        d+=['*CLOAD']+[f'{n},3,{f:.13g}' for n,f in sorted(dead.items())]
    else: d+=['*DLOAD',f'TOP,P2,{p}']
    d+=['*NODE PRINT,NSET=CTR','U','*NODE PRINT,NSET=CLAMP,TOTALS=ONLY','RF','*END STEP']
    Path(case+'.inp').write_text('\n'.join(d)+'\n',encoding='ascii')
def solve(case):
    with open(case+'.log','w') as f:
        subprocess.run([os.environ.get('CCX','ccx'),case],stdout=f,stderr=subprocess.STDOUT,check=True)
    assert 'Job finished' in Path(case+'.log').read_text()
    dat=Path(case+'.dat').read_text().strip().splitlines()
    z={}
    for line in dat:
        fields=line.split()
        if len(fields)==4 and fields[0].isdigit() and int(fields[0]) in ctr:
            z[int(fields[0])]=float(fields[3])
    return [case,len(nodes),m]+[z[n] for n in ctr]
if __name__=='__main__':
    print(len(nodes),m,ctr,flush=True)
    for name in cases: make(name)
    if '--write' not in sys.argv:
        with open('summary.csv','w',newline='') as f:
            w=csv.writer(f)
            w.writerow(['case','nodes_quarter','elements_quarter','bottom_Uz_mm','mid_Uz_mm','top_Uz_mm'])
            for name in cases:
                row=solve(name);print(row,flush=True);w.writerow(row);f.flush()
