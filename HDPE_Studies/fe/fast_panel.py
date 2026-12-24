"""Banded Cholesky on this structured panel only. Fall back to SuperLU on any failed check."""


import numpy as np
from scipy.linalg import solveh_banded
from scipy.sparse.linalg import spsolve as sparse_solve

stats=[]
def banded(M,b,permc_spec='MMD_AT_PLUS_A',*,record=None):
    log=stats if record is None else record
    X=M.tocoo()
    dw=int(abs(X.row-X.col).max())
    delta=float(np.max(abs(M-M.T)))
    ok=delta<=2e-13*abs(X.data).max() and dw<1800
    if ok:
        A=np.zeros((dw+1,len(b)),order='F')
        mask=X.row>=X.col
        A[X.row[mask]-X.col[mask],X.col[mask]]=X.data[mask]
        try:
            u=solveh_banded(A,b,lower=True,overwrite_ab=True)
            residue=np.max(abs(M@u-b))
            if residue<=max(4e-8,1.e-9*abs(b).max()):
                log.append(('band',delta,residue))
                return u
        except np.linalg.LinAlgError:
            pass
    u=sparse_solve(M,b,permc_spec=permc_spec)
    log.append(('sparse',delta,np.max(abs(M@u-b))))
    return u
