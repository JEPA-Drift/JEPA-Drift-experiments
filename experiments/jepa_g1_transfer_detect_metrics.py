import numpy as np


def bank(order):
    """Build the fixed eight circular masks on one registered permutation."""
    n = len(order)
    positions = ((np.arange(8)*n//8)[:,None]+np.arange(2*n//5)) % n
    result = np.zeros((8,n),dtype=bool)
    np.put_along_axis(result,order[positions],True,axis=1)
    return result


def day_groups(rng, n):
    """Assign each true mask to one pseudo-group per raw day."""
    return np.array([rng.permutation(8) for _ in range(n)])


def slope(z,y):
    """Fit the frozen SVD least-squares estimator with scaling only."""
    scales=np.sqrt(np.mean(z*z,axis=0))
    if not np.isfinite(scales).all() or np.any(scales<=0):
        raise ValueError("nonfinite or zero readout input scale")
    coef,_,rank,sing=np.linalg.lstsq(z/scales,y,rcond=1e-12)
    if rank != z.shape[1] or any(np.sum(sing>tol*sing[0])!=rank for tol in (1e-10,1e-14)):
        raise ValueError("readout rank or material tolerance sensitivity")
    return (coef/scales[:,None]).T, float(sing[0]/sing[-1])


def cov_slope(u,t,cov):
    """Solve the fixed projected covariance system."""
    return np.linalg.solve(u@cov@u.T,(t@cov@u.T).T).T


def scan(z,s2):
    """Scan all segment starts using batched prefix Gram matrices."""
    n,h,d=z.shape
    prefix=np.empty((n,h+1,d))
    prefix[:,0,:]=0.
    np.cumsum(z,axis=1,out=prefix[:,1:,:])
    endpoints=prefix[:,1:,:]
    starts=prefix[:,:-1,:]
    scores=endpoints@starts.transpose(0,2,1)
    scores*=-2.
    scores+=np.sum(endpoints**2,axis=2)[:,:,None]
    scores+=np.sum(starts**2,axis=2)[:,None,:]
    if np.min(scores)<-1e-8 or not np.isfinite(scores).all():
        raise ValueError("invalid prefix distance")
    np.maximum(scores,0.,out=scores)
    lengths=np.arange(1,h+1)[:,None]-np.arange(h)
    valid=lengths>0
    lengths=np.maximum(lengths,1)
    scores*=s2/(2*(1+lengths*s2))
    scores-=d/2*np.log1p(lengths*s2)
    scores[:,~valid]=-np.inf
    return scores.max(axis=2)


def scalar_scan(z,s2):
    """Evaluate every segment with a direct sum for small independent fixtures."""
    n,h,d=z.shape
    out=np.empty((n,h))
    for stop in range(1,h+1):
        accu=np.zeros((n,d))
        value=np.full(n,-np.inf)
        for start in range(stop-1,-1,-1):
            accu+=z[:,start,:]
            length=stop-start
            q=np.einsum("nd,nd->n",accu,accu)
            value=np.maximum(value,-d/2*np.log1p(length*s2)+s2*q/(2*(1+length*s2)))
        out[:,stop-1]=value
    return out


def rank_threshold(values,alpha):
    """Calibrate a strict upper-tail rank boundary and its GE representation."""
    n=len(values)
    r=int(np.floor(alpha*(n+1)))-1
    if r<0 or r>=n or not np.isfinite(values).all():
        raise ValueError("invalid calibration maxima")
    boundary=float(np.sort(values)[n-r-1])
    return boundary,float(np.nextafter(boundary,np.inf)),r


def first_hits(scores,threshold):
    """Return one-based first hits and minus one for censored paths."""
    alarm=scores>=threshold
    return np.where(alarm.any(axis=1),alarm.argmax(axis=1)+1,-1)
