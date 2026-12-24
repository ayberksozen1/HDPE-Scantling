"""Uniform follower pressure on the upper surface of a clamped or simply supported panel.
Exploratory demonstration only. Unit system N, mm, MPa. Uniform follower surface traction.
"""
import os
for v in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[v]='1'
import numpy as np
from scipy.sparse import coo_matrix
from fem import grid,Body,Material,offsets,shape

from pathlib import Path
import itertools as it
class Top:
 def __init__(self,b):
    self.b=b
    i=b.els[:,-1]==b.n[-1]-1
    j=offsets(3)[:,2]==1
    con=b.con[i][:,j];self.con=con
    self.dofs=(con[:,:,None]*3+np.arange(3)).reshape(len(con),24)
    x,w=np.polynomial.legendre.leggauss(3)
    v=[];wt=[]
    for i,j in it.product(range(3),repeat=2):
        N,DN=shape([x[i],x[j]])
        v.append(np.array([N,DN[:,0],DN[:,1]]));wt.append(w[i]*w[j])
    self.N,self.D,self.E=np.array(v).transpose(1,0,2);self.w=np.array(wt)
    # Boundary of each face in (xi, eta), counter-clockwise, two Gauss points per side.
    # Green's theorem on these sides gives the exact projected face area, which the
    # vertical pressure resultant must equal (the 3x3 rule is exact for that Jacobian).
    g,gw=np.polynomial.legendre.leggauss(2)
    sides=[]
    for q in g:
        for loc,der,sign in (([q,-1.],0,1.),([1.,q],1,1.),([q,1.],0,-1.),([-1.,q],1,-1.)):
            N,DN=shape(loc);sides.append((N,DN[:,der]*sign))
    self.bN=np.array([v[0] for v in sides]);self.bD=np.array([v[1] for v in sides])
    self.bw=np.repeat(gw,4)
    ind=b.order[self.dofs]
    self.i=np.broadcast_to(ind[:,:,None],(len(ind),24,24));self.j=self.i.swapaxes(1,2)
    self.mask=(self.i>=0)&(self.j>=0)
 def apply(self,U,p,tan):
    b=self.b;z=(b.X+U.reshape(-1,3))[self.con]
    dx=self.D@z;dy=self.E@z
    wt=p*.001*self.w
    area=np.cross(dx,dy)
    ff=(self.N.T*wt)@area
    f=np.bincount(self.dofs.ravel(),weights=ff.ravel(),minlength=b.ndof)
    K=None
    if tan:
        M=np.empty((len(z),8,3,8,3))
        for a,v in enumerate(np.eye(3)):
            # derivative of area vector = (dN/dx e_a) cross dy + dx cross (dN/dy e_a)
            crossx=np.cross(v,dy);crossy=np.cross(dx,v)
            for k in range(3):
                M[:,:,k,:,a]=(self.N.T*wt)@(crossx[:,:,k,None]*self.D+crossy[:,:,k,None]*self.E)
        K=coo_matrix((M.reshape(len(z),24,24)[self.mask],(self.i[self.mask],self.j[self.mask])),shape=(b.fid.size,)*2).tocsr()
    return f,K,ff[:,:,2].sum(),0.
 def projected_area(self,U):
    """Area of the deformed loaded surface projected on the panel plane (quarter model)."""
    z=(self.b.X+U.reshape(-1,3))[self.con]
    x=self.bN@z;t=self.bD@z
    return float(.5*np.einsum('q,eq->',self.bw,x[:,:,0]*t[:,:,1]-x[:,:,1]*t[:,:,0]))
