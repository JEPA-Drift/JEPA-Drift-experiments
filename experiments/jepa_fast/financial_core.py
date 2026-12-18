"""Portable financial simulation primitives; source-only adaptation of F/src/fsim.py.

No raw-data loader, private parameters, legacy runner, or network access.
"""
from __future__ import annotations
import math
import numpy as np


def synthetic_model(p: int, seed: int = 2026121801) -> dict:
    """New synthetic parameter fixture, NOT the historical financial fit."""
    if p < 6:
        raise ValueError('p >= 6 required')
    rng = np.random.default_rng(seed)
    U, R = np.linalg.qr(np.column_stack((np.ones(p)/math.sqrt(p), rng.standard_normal((p,p-1)))))
    U *= np.sign(np.diag(R))
    lam = np.r_[16., .05 + 6.*np.exp(-np.arange(p-1)/8.)]
    k = 5
    a, g, b, nu = .05, .06, .88, 7.
    persistence = a + g/2 + b
    fac = [dict(omega=float(v*(1-persistence)), alpha=a, gamma=g, beta=b,
                nu=nu, persistence=persistence, converged=True) for v in lam[:k]]
    return dict(U=U, lam=lam, factors=fac, resid=dict(alpha=.05,beta=.92,nu=7.,converged=True),
                nu_common=nu, factor_innov_corr=.85*np.eye(k)+.15*np.ones((k,k)),
                provenance='F1_SYNTH_PARAM_NOT_HISTORICAL_FIT')


def _mvt(rng, B, d, nu, corr_chol=None):
    z = rng.standard_normal((B, d))
    if corr_chol is not None:
        z = z @ corr_chol.T
    return z / np.sqrt(rng.chisquare(nu, size=(B, 1)) / (nu - 2))


def sim_f1(m, B, T, rng, burn=2000):
    """Original GJR-Student factor recursion, generalized from fixed P/KF."""
    fac, cv = m['factors'], m['resid']
    U, lam = np.asarray(m['U'], dtype=float), np.asarray(m['lam'], dtype=float)
    P, KF = len(lam), len(fac)
    if not (B >= 1 and T >= 1 and burn >= 0 and 1 <= KF < P and U.shape == (P,P)):
        raise ValueError('invalid shape')
    if (not np.isfinite(U).all() or not np.isfinite(lam).all() or np.any(lam <= 0)
        or not np.allclose(U.T@U, np.eye(P), atol=1e-7, rtol=0)):
        raise ValueError('invalid frame')
    om = np.array([f['omega'] for f in fac]); al = np.array([f['alpha'] for f in fac])
    ga = np.array([f['gamma'] for f in fac]); be = np.array([f['beta'] for f in fac])
    pers = al+ga/2+be
    if (not np.isfinite(np.r_[om,al,ga,be,pers]).all() or np.any(om<=0) or np.any(al<0)
        or np.any(al+ga<0) or np.any(be<0) or np.any(pers>=1)
        or not np.allclose(pers,[f['persistence'] for f in fac])
        or not (cv['alpha']>=0 and cv['beta']>=0 and cv['alpha']+cv['beta']<1)
        or not (np.isfinite(cv['nu']) and cv['nu']>2 and np.isfinite(m['nu_common']) and m['nu_common']>2)):
        raise ValueError('unstable or invalid volatility parameters')
    C = np.asarray(m['factor_innov_corr'], dtype=float)
    if C.shape!=(KF,KF) or not np.isfinite(C).all() or not np.allclose(C,C.T) or not np.allclose(np.diag(C),1):
        raise ValueError('invalid factor correlation')
    L = np.linalg.cholesky(C + 1e-10*np.eye(KF))
    hf = np.array([f['omega']/(1-f['persistence']) for f in fac])*np.ones((B,1))
    he, prev_e = np.ones(B), np.ones(B)
    xf = np.zeros((B,KF)); out = np.empty((B,T,P)); sl=np.sqrt(lam[KF:])
    for t in range(burn+T):
        hf = om + (al+ga*(xf<0))*xf**2 + be*hf
        xf = np.sqrt(hf)*_mvt(rng,B,KF,m['nu_common'],L)
        he = (1-cv['alpha']-cv['beta'])+cv['alpha']*prev_e+cv['beta']*he
        ze = np.sqrt(he)[:,None]*_mvt(rng,B,P-KF,cv['nu'])
        prev_e = (ze**2).mean(axis=1)
        if t>=burn:
            out[:,t-burn] = xf@U[:,:KF].T + (ze*sl)@U[:,KF:].T
    if not np.isfinite(out).all():
        raise FloatingPointError('nonfinite simulated path')
    return out


def sim_f2(donor, B, T, rng, mean_block=21):
    """Original stationary vector bootstrap; donor must be authorized/synthetic."""
    donor=np.asarray(donor,dtype=float)
    if donor.ndim!=2 or len(donor)<2 or not np.isfinite(donor).all() or B<1 or T<1 or mean_block<1:
        raise ValueError('invalid donor or geometry')
    n=len(donor); idx=np.empty((B,T),dtype=np.int64)
    idx[:,0]=rng.integers(0,n,B)
    for t in range(1,T):
        new=rng.random(B)<1./mean_block
        idx[:,t]=np.where(new,rng.integers(0,n,B),(idx[:,t-1]+1)%n)
    return donor[idx]


def synthetic_donor(m, n, rng, ar=.15, warmup=256):
    """New synthetic donor: factor GJR-t innovations, AR(1) overlay, centered."""
    if n<2 or abs(ar)>=1 or warmup<0:
        raise ValueError('invalid donor request')
    r=sim_f1(m,1,n+warmup,rng)[0]
    for t in range(1,len(r)):
        r[t]+=ar*r[t-1]
    r=r[warmup:]
    return r-r.mean(axis=0)


def reference(rows):
    """Evaluator-only covariance axes, fitted on independent H0 reference rows."""
    rows=np.asarray(rows,dtype=float)
    if rows.ndim!=2 or len(rows)<=rows.shape[1] or not np.isfinite(rows).all():
        raise ValueError('reference needs finite rows and n>p')
    S=np.cov(rows,rowvar=False)
    lam,U=np.linalg.eigh(S); lam=lam[::-1].copy(); U=U[:,::-1].copy()
    U*=np.where(U.sum(axis=0)<0,-1.,1.)
    if not np.isfinite(lam).all() or lam[-1]<=0:
        raise ValueError('reference covariance not SPD')
    return U,lam


def shift(U,lam,J,support):
    """Raw shift for historical F supports and Gaussian proxy J, not true KL."""
    lam=np.asarray(lam,dtype=float); U=np.asarray(U,dtype=float); p=len(lam)
    if p<6 or U.shape!=(p,p) or np.any(lam<=0) or not np.isfinite(J) or J<0:
        raise ValueError('bad shift geometry')
    sel={'FACTOR':[0],'HEAD':[1,2,3,4],'TAIL':list(range(p-4,p)),
         'DIFFUSE':list(range(p))}[support]
    v=np.zeros(p); v[sel]=1/math.sqrt(len(sel))
    return math.sqrt(2*J)*((U*np.sqrt(lam))@v)


def inject(paths,onset,delta=None,variance_ratio=None):
    """Raw post-onset intervention. onset 1-based; do not perturb GARCH recursion."""
    x=np.array(paths,dtype=float,copy=True)
    if x.ndim!=3 or not 1<=onset<=x.shape[1] or (delta is not None and variance_ratio is not None):
        raise ValueError('bad intervention')
    if delta is not None:
        delta=np.asarray(delta,dtype=float)
        if delta.shape!=(x.shape[-1],): raise ValueError('bad translation')
        x[:,onset-1:]+=delta
    if variance_ratio is not None:
        if not np.isfinite(variance_ratio) or variance_ratio<=0: raise ValueError('bad variance ratio')
        x[:,onset-1:]*=math.sqrt(variance_ratio)
    return x


def event_metrics(first,onset=126,horizon=125):
    """Legacy F loss convention: day of onset lag zero; absent/prealarm costs H."""
    a=np.asarray(first)
    pre=(a>0)&(a<onset)
    hit=(a>=onset)&(a<onset+horizon)
    lag=np.where(hit,a-onset,np.nan)
    loss=np.where(hit,a-onset,horizon).astype(float)
    return dict(pre=pre,hit=hit,lag=lag,loss=loss)


def baseline_maps(train, residual, d, seed=0):
    """Equal-d TRAIN-only linear maps, general p and q=min(20,p-1)."""
    train=np.asarray(train,dtype=float); residual=np.asarray(residual,dtype=float)
    if train.ndim!=2 or len(train)<=train.shape[1]: raise ValueError('bad TRAIN rows')
    p=train.shape[1]; q=min(20,p-1)
    if residual.shape!=(p,p) or not 1<=d<=p-1 or not np.isfinite(train).all() or not np.isfinite(residual).all():
        raise ValueError('bad dimensions/values')
    z=train@residual.T; z=z-z.mean(0)
    _,sing,vh=np.linalg.svd(z,full_matrices=False)
    if sing[d-1]<=1e-12*sing[0]: raise ValueError('rank insufficient')
    gen=np.random.default_rng(seed)
    R,_=np.linalg.qr(gen.standard_normal((p,d)))
    out={'PCA_TOP':vh[:d]@residual,'RANDOM_FULL':R.T@residual}
    if d<=q:
        if sing[q-1]<=1e-12*sing[0]: raise ValueError('rank insufficient for q whitened axes')
        idx=np.rint(np.linspace(0,q-1,d)).astype(int) if d>1 else np.array([0])
        A=vh[:q]/(sing[:q,None]/np.sqrt(len(z)-1))
        Q,_=np.linalg.qr(gen.standard_normal((q,d)))
        out.update(PCA_SPREAD=vh[idx]@residual,RANDOM_WHITE=Q.T@A@residual)
    return out
