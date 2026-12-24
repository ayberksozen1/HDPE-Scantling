"""Finite rotations, reference-coordinate Biot strain, symmetric spring stress, MPa-mm-s."""
import json
from pathlib import Path
import numpy as np
from scipy.special import exprel
ROOT=Path(__file__).resolve().parent
par=json.loads((ROOT/'fit23.json').read_text())
k=par['k'];cs=np.array(par['c_MPa']);tau=np.array(par['tau_s'])
eye=np.eye(3);eye9=np.eye(9);basis=eye9.reshape((9,3,3))
class Material:
 def __init__(self,nu=.45,tail='tangent',*,scale=1.):
    self.nu=nu;self.tail=tail;self.instant=False
    # Keep coefficients local to each material point model. Scaling all
    # amplitudes multiplies the initial tangent but preserves the normalized
    # relaxation kernel, decay times and nonlinear strain dependence.
    if not np.isfinite(scale) or scale<=0:raise ValueError('Enter a positive finite QLV amplitude scale.')
    self.cs=cs*scale
    self.D=(eye9+nu/(1-2*nu)*np.outer(eye.ravel(),eye.ravel()))/(1+nu)
 def factors(self,dt):
    z=(0 if self.instant else dt)/tau;phi=exprel(-z);decay=np.exp(-z)
    return self.cs[0]+self.cs[1:]@phi,decay,phi
 def prior(self,state,dt):
    y,q=state; amp,decay,phi=self.factors(dt)
    return amp, ((self.cs[1:]*decay)@q)-(self.cs[1:]@phi)*y
 def commit(self,state,y,dt):
    old,q=state;_,decay,phi=self.factors(dt)
    return y,decay[None,:,None]*q+phi[None,:,None]*(y-old)[:,None,:]
 def response(self,F,amp,prior,tan=True):
    # F (G,3,3), M work-conjugate to U, P work-conjugate to F
    if np.min(np.linalg.det(F))<.25:raise ArithmeticError('Jacobian too small')
    C=F.transpose(0,2,1)@F
    z,R=np.linalg.eigh(C);l=np.sqrt(z);Rt=R.transpose(0,2,1)
    H=((R*(l-1.)[:,None,:])@Rt).reshape(-1,9)
    D=self.D;u=H@D
    r=np.sqrt(np.maximum(np.sum(H*u,axis=1),0))
    rt=np.minimum(r,.04) if self.tail=='tangent' else r
    df=k*np.exp(-k*rt)
    f=-np.expm1(-k*rt)+df*(r-rt)
    if self.tail=='linear':f=k*r;df=np.full_like(r,k)
    a=np.where(r>1.e-14,f/np.maximum(r,1e-14),k)
    y=u*a[:,None]
    M=(amp*y+prior).reshape(-1,3,3)
    den=1./(l[:,:,None]+l[:,None,:])
    X=R@((Rt@M@R)*den)@Rt
    P=(2*F@X).reshape(-1,9)
    if not tan:return P,None,y,r,l
    # dU solves U dU + dU U = F^T dF + dF^T F. Build all nine variations.
    FR=F@R
    # gradient of principal-basis dU_ij w.r.t. F_ab is (FR_ai R_bj + FR_aj R_bi)/(li+lj)
    v=np.einsum('nai,nbj->nabij',FR,R)
    dh=(v+v.swapaxes(-1,-2))*den[:,None,None,:,:]
    d=(R[:,None,:,:]@dh.reshape(-1,9,3,3))@Rt[:,None,:,:]
    dflat=d.reshape(-1,9,9)
    b=(df-a)/np.maximum(r*r,1e-28)
    # energy Hessian in H coordinates plus geometric stiffness of C=F^T F
    G=amp*(a[:,None,None]*D+b[:,None,None]*u[:,:,None]*u[:,None,:])
    J=dflat@G-(X[:,None,:,:]@d+d@X[:,None,:,:]).reshape(-1,9,9)
    K=J@dflat.swapaxes(-1,-2)
    for i in [0,3,6]:K[:,i:i+3,i:i+3]+=2*X
    return P,K,y,r,l

class StVK(Material):
 """Elastic solver check only. Green-Lagrange & second Piola stress (no viscoelastic history)."""
 def __init__(self,E=940.7557007812945,nu=.45):
    super().__init__(nu)
    self.E=float(E)
    self.instant=True
 def response(self,F,amp,prior,tan=True):
    if np.min(np.linalg.det(F))<.25:raise ArithmeticError('Jacobian too small')
    C=F.transpose(0,2,1)@F
    h=((C-eye)*.5).reshape(-1,9)
    S=(self.E*h@self.D).reshape(-1,3,3)
    P=(F@S).reshape(-1,9)
    r=np.sqrt(np.maximum(np.sum(h*(h@self.D),axis=1),0))
    stretches=np.sqrt(np.linalg.eigvalsh(C))
    K=None
    if tan:
        # dP = dF S + F [linear isotropic operator : sym(F^T dF)]
        t=F.transpose(0,2,1)[:,None]@basis
        dH=((t+t.swapaxes(-1,-2))*.5).reshape(-1,9,9)
        dS=(self.E*dH@self.D).reshape(-1,9,3,3)
        K=(basis@S[:,None]+F[:,None]@dS).reshape(-1,9,9).transpose(0,2,1)
    return P,K,np.zeros_like(h),r,stretches
