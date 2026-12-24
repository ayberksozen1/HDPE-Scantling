"""Static equilibrium with physical time and converged material-state updates."""
import os
for v in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[v]='1'
import numpy as np
from scipy.sparse.linalg import spsolve
class Sim:
 def __init__(self,b,verbose=False,*,linear_solver=None):
    self.b=b;self.t=self.u=self.dt=self.du=0.;self.maxq=self.maxp=0
    self.linear_solver=spsolve if linear_solver is None else linear_solver
    self.U=np.zeros(b.ndof);self.incr=self.U.copy()
    self.verbose=verbose;self.log=[];self.err=0;self.origin=0.
 def advance(self,t,u,kind,depth=0):
    b=self.b;fd=b.fid;dt=t-self.t;ds=u-self.u
    prop=b.mat.prior(b.state,dt)
    U=self.U.copy()
    if ds!=0 and self.du>0:U+=min(ds/self.du,1.5)*self.incr
    elif ds==0 and self.du==0 and self.dt>0:U+=min(dt/self.dt,1)*self.incr*.55
    conv=False
    for it in range(19):
        try:
            f,K,y,r,l=b.solvefe(U,prop)
            g,L,F,gap=b.load.apply(U,u,True)
            R=(f+g)[fd]
            err=np.max(abs(R))
            if self.verbose:print('step',round(t,4),round(u,5),it,'res',err,'w',U[b.center],'F',F,flush=True)
            # Below 1 N the absolute residual floor can exceed the applied
            # nodal forces. Never commit an uncorrected pressure increment
            # in that regime (including the QLV history update).
            small_step=b.case=='P' and ds!=0 and it==0 and abs(F)<1.
            if not small_step and err<1e-7*max(1.,abs(F)) and err<.0001:
                conv=True;break
            T=K+L
            # With hinged edges the loaded face's outline moves and the follower-load
            # tangent L is not symmetric. Its symmetric part keeps the banded Cholesky
            # path; the residual R is exact, so only the iteration count changes.
            if getattr(b,'support','clamped')!='clamped':T=.5*(T+T.T)
            dx=self.linear_solver(T.tocsc(),-R,permc_spec='MMD_AT_PLUS_A')
            if not np.all(np.isfinite(dx)) or np.max(abs(dx))>6.:break
            U[fd]+=dx
        except ArithmeticError:break
    if not conv:
        if depth>=11:raise RuntimeError(('bisection limit',b.case,t,u,it))
        self.advance((t+self.t)/2,(u+self.u)/2,'sub',depth+1)
        self.advance(t,u,kind,depth+1);return
    b.state=b.mat.commit(b.state,y,dt)
    self.incr=U-self.U;self.U=U;self.dt=dt;self.du=ds;self.u=u;self.t=t
    self.maxq=max(self.maxq,r.max());self.maxp=max(self.maxp,abs(l-1.).max())
    frc=F*(4 if b.d==3 else 1);w=(U[b.center]-self.origin)*(1 if b.case=='Z' else -1)
    edge=b.fixed[:,-1]
    projected_error=0.
    if b.case=='Z':
        bal=abs((f+g).reshape(-1,2)[edge,1].sum()+F)
        projected_error=abs(F-u*.001*np.pi*100**2)
    elif b.case=='P':
        fix=b.fixed[:,2]
        bal=4*abs((f+g).reshape(-1,3)[fix,2].sum()-F)
        # Clamped edges keep the loaded surface's outline, so this is the flat area.
        # A simply supported edge rotates and pulls the upper edge inward.
        projected_error=abs(frc-4*b.load.projected_area(U)*u*.001)
        if projected_error>=1.e-5:raise ArithmeticError('Vertical pressure resultant mismatch')
    elif b.d==2:bal=abs((f+g).reshape(-1,b.d)[edge,-1].sum()-F)
    else:bal=abs(g.reshape(-1,b.d)[:,-1].sum())*4
    self.log.append(dict(t_s=t,load=u,kind=kind,w_mm=w,F_N=frc,iter=it,residual_N=err,imbalance_N=bal,projected_error_N=projected_error,
        penetration_mm=gap,max_r=r.max(),max_r_to_date=self.maxq,max_abs_princ_to_date=self.maxp,
        vol_above_4pct=b.mass@(r>.04),vol_below_1pct=b.mass@(r<.01),
        peak_X=b.coord.reshape(-1,b.d)[np.argmax(r),0]))
    self.end=(r,l)
