"""Structured 20-node hexahedra or 8-node axisymmetric quadrilaterals; total Lagrangian."""
import numpy as np
import itertools as it
from scipy.sparse import coo_matrix,csr_matrix
from scipy.sparse.linalg import spsolve
from law import Material,eye
def offsets(dim):
    return np.array([a for a in it.product([-1,0,1],repeat=dim) if a.count(0)<=1])
def shape(loc):
    loc=np.array(loc,float);d=len(loc);off=offsets(d)
    f=[];df=[]
    for o in off:
        h=np.where(o==0,1-loc*loc,(1+o*loc)*.5)
        dh=np.where(o==0,-2*loc,o*.5)
        mask=(o==0).any()
        fac=1 if mask else o@loc-d+1
        f.append(h.prod()*fac)
        df.append(h.prod()*(0*o if mask else o)+dh*fac*np.array([np.delete(h,j).prod() for j in range(d)]))
    return np.array(f),np.array(df)
def grid(start,*segments):
    return np.r_[start,*(np.linspace(l,r,n+1)[1:] for l,(r,n) in zip([start]+[s[0] for s in segments],segments))]
def doubled(v):
    return np.interp(np.arange(2*len(v)-1)/2,np.arange(len(v)),v)
class Body:
 def __init__(self,axes,mat,order=2,bow=0.):
    self.mat=mat;d=self.d=len(axes);self.n=np.array([len(x)-1 for x in axes])
    self.axes=axes;full=[doubled(q) for q in axes]
    tags=self.tags=np.array([a for a in it.product(*[range(len(v)) for v in full]) if sum(i%2 for i in a)<=1])
    self.X=X=np.stack([q[t] for q,t in zip(full,tags.T)],axis=1)
    ids=np.full(tuple(self.n*2+1),-1,int);ids[tuple(tags.T)]=np.arange(len(X));self.ids=ids
    els=self.els=np.array(list(it.product(*[range(m) for m in self.n])))
    con=self.con=ids[tuple((els[:,None,:]*2+1+offsets(d)[None,:,:]).transpose(2,0,1))]
    self.ed=ed=(con[:,:,None]*d+np.arange(d)).reshape(len(els),-1)
    self.ndof=X.size
    self.wts=W=np.ones(len(els))
    h=np.stack([np.diff(v)[e] for v,e in zip(axes,els.T)],axis=1)
    if order not in (2,3):raise ValueError("use order 2 or 3")
    gp,gw=np.polynomial.legendre.leggauss(order)
    self.bow=float(bow)
    if bow:
        if d!=2:raise ValueError("initial bow here is only for the axisymmetric punch case")
        # Positive bow: centre shifted along punch travel. Stress-free isoparametric reference mesh.
        X[:,1]-=bow*(1-(X[:,0]/axes[0][-1])**2)**2
    ng=self.ng=order**d
    G=np.zeros((len(els),ng,9,con.shape[1],d))
    V=self.V=np.zeros((len(els),ng));coord=self.coord=np.zeros((len(els),ng,d))
    for j,idx in enumerate(it.product(range(order),repeat=d)):
        c=gp[list(idx)]
        N,dN=shape(c);P=coord[:,j,:]=np.einsum('emi,m->ei',X[con],N)
        dv=np.prod(h/2,axis=1)*gw[list(idx)].prod()
        if bow:
            jac=np.einsum('eia,ib->eab',X[con],dN)
            dv=np.linalg.det(jac)*gw[list(idx)].prod()
            if np.min(dv)<=0:raise ValueError('inverted reference element')
            grad=dN@np.linalg.inv(jac)
        for k in range(d):
            for m in range(d):
                G[:,j,3*k+m,:,k]=grad[:,:,m] if bow else 2*dN[:,m]/h[:,m,None]
        if d==2:
            G[:,j,8,:,0]=N/P[:,0,None];dv=dv*2*np.pi*P[:,0]
        V[:,j]=dv
    self.G=G.reshape(len(els)*ng,9,-1)
    self.mass=(V/np.sum(V)).ravel()
    self.fixed=np.zeros((len(X),d),bool)
 def prepare(self):
    self.fid=np.where(~self.fixed.ravel())[0]
    v=np.full(self.ndof,-1,dtype=int);v[self.fid]=np.arange(self.fid.size);self.order=v
    ed=v[self.ed];m=ed.shape[1];nz=len(self.fid)
    ij=(ed[:,:,None]*nz+ed[:,None,:]).ravel()
    self.idx=np.flatnonzero(((ed[:,:,None]>=0)&(ed[:,None,:]>=0)).ravel())
    keys,self.scatter=np.unique(ij[self.idx],return_inverse=True)
    self.ix=keys%nz;self.ptr=np.r_[0,np.cumsum(np.bincount(keys//nz,minlength=nz))]
    self.state=(np.zeros((self.G.shape[0],9)),np.zeros((self.G.shape[0],3,9)))
 def solvefe(self,U,props,tan=True):
    ng=self.ng;G=self.G;V=self.V;ed=self.ed
    F=(G.reshape(len(ed),ng*9,-1)@U[ed,None]).reshape(-1,3,3)+eye
    p,dd,y,r,l=self.mat.response(F,*props,tan)
    f=np.bincount(ed.ravel(),weights=np.einsum('gif,gi->gf',G,p*V.reshape(-1,1)).reshape(len(ed),ng,-1).sum(axis=1).ravel(),minlength=U.size)
    K=None
    if tan:
        a=(G.reshape(len(ed),ng*9,-1).swapaxes(1,2)@((dd@G)*V.reshape(-1,1,1)).reshape(len(ed),ng*9,-1))
        data=np.bincount(self.scatter,weights=a.ravel()[self.idx],minlength=len(self.ix))
        K=csr_matrix((data,self.ix,self.ptr),shape=(len(self.fid),)*2)
    return f,K,y,r,l
