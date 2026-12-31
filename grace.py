"""Indicator weights learned with Algorithm 1 of GRACE (Xu et al., ICDCS 2021, page 6).

The paper compresses gradients between machines training a neural network. Here the "model" x is one
weight per indicator (plus a bias) in a logistic model of "close is higher H bars later", and the n
"nodes" are n consecutive slices of history, simulated in this one process.
Compressor Q is Top-k, memory compensation is Eq. 4, exchange is Allgather, Agg is the mean.
Two additions that are not in the paper: indicator weights are kept >= 0, and a small L2 penalty.
"""
import numpy as np, pandas as pd

NODES,STEPS,BATCH,RATE,TOP,BETA,GAMMA,L2=4,1500,64,.05,.3,1.,1.,.002
STRONG,WEAK=.60,.53   # probability of the favoured side needed for each label

def sigmoid(z): return 1/(1+np.exp(-np.clip(z,-30,30)))

def topk(v,k):
    """Q: keep the k largest magnitudes, as (indices, values)."""
    i=np.argpartition(np.abs(v),-k)[-k:]; return i,v[i]
def untopk(c,size):
    """Q^-1: back to a dense vector."""
    out=np.zeros(size); out[c[0]]=c[1]; return out

def train(X,y,nodes=NODES,steps=STEPS,top=TOP,seed=0):
    """X: (bars, indicators) votes, y: 0/1. -> (x, memory); x[0] is the bias."""
    A=np.c_[np.ones(len(X)),X]; dim=A.shape[1]; k=max(1,int(round(top*dim)))
    shards=np.array_split(np.arange(len(A)),nodes); g=np.random.default_rng(seed)
    x=np.zeros(dim); m=np.zeros((nodes,dim))                        # line 2
    for step in range(steps):                                       # line 3
        sent=[]
        for i,shard in enumerate(shards):
            b=g.choice(shard,BATCH)
            grad=A[b].T@(sigmoid(A[b]@x)-y[b])/BATCH                # line 4
            grad[1:]+=L2*x[1:]
            phi=BETA*m[i]+GAMMA*grad
            q=topk(phi,k)                                           # line 5
            m[i]=phi-untopk(q,dim)                                  # line 6
            sent.append(q)                                          # line 11 (Allgather)
        agg=np.mean([untopk(q,dim) for q in sent],axis=0)           # lines 12-13
        x-=RATE/np.sqrt(1+step/300)*agg                             # line 15
        x[1:]=np.maximum(x[1:],0)
    return x,m

def label(p):
    """p = estimated probability that price is higher."""
    return ("Strong buy" if p>=STRONG else "Buy" if p>=WEAK else
            "Strong sell" if p<=1-STRONG else "Sell" if p<=1-WEAK else "Neutral")

def fit(votes,close,horizon=1):
    """votes: {name: Series of -1/0/1}, on CLOSED bars only.
    Tests on the last 30% with weights learned on the first 70%, then refits on everything."""
    X=pd.DataFrame(votes); warm=200
    y=(close.shift(-horizon)>close).astype(float)
    Xl,yl=X.iloc[warm:-horizon].to_numpy(float),y.iloc[warm:-horizon].to_numpy()
    if len(yl)<300: raise ValueError("GRACE needs at least 500 closed bars")
    cut=int(len(yl)*.7); tr=cut-horizon   # gap so training labels never see test prices
    xt,_=train(Xl[:tr],yl[:tr])
    p=sigmoid(xt[0]+Xl[cut:]@xt[1:]); yt=yl[cut:]
    base=yl[:tr].mean()
    brier=np.mean((p-yt)**2); brier0=np.mean((base-yt)**2)
    called=np.abs(p-.5)>=WEAK-.5
    hit=np.mean((p[called]>.5)==yt[called]) if called.any() else np.nan
    # Test-period positions: the signal at each bar comes from weights that never saw that bar.
    pos=np.where(p>=WEAK,1,np.where(p<=1-WEAK,-1,0))
    idx=X.index[warm+cut:warm+len(yl)]
    signal=pd.Series(pos,idx)
    x,m=train(Xl,yl)
    alone=[]   # each indicator's own test-period hit rate, only where it voted
    for j in range(X.shape[1]):
        v=Xl[cut:,j]; on=v!=0
        alone.append((np.mean((v[on]>0)==yt[on]) if on.any() else np.nan,int(on.sum())))
    return dict(names=list(X.columns),x=x,memory=m,horizon=horizon,signal=signal,alone=alone,
        test=dict(bars=len(yt),brier=brier,brier0=brier0,hit=hit,called=int(called.sum()),
                  up=yt.mean(),edge=bool(brier<brier0-2*np.std((p-yt)**2-(base-yt)**2)/np.sqrt(len(yt)/horizon))))

def predict(model,votes):
    """Probability that price is higher H bars after the latest bar."""
    v=np.array([votes[n].iloc[-1] for n in model["names"]],float)
    return float(sigmoid(model["x"][0]+v@model["x"][1:]))
