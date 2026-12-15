"""Small, auditable sensitivity checks. Operates on (epoch, sender, signed USD, base price)."""
import collections
import hashlib
import random

CUTS = (1,3,5,10)
def summarize(trades, ranks=3):
    by=collections.defaultdict(lambda:[0.,0.])
    for _,a,v,_ in trades:
        by[a][0]+=abs(v)
        by[a][1]+=v
    order=sorted(by, key=lambda a:(-by[a][0],a))
    total=sum(g[0] for g in by.values())
    net=sum(g[1] for g in by.values())
    removed=sum(by[k][0] for k in order[:ranks])
    residual=net-sum(by[k][1] for k in order[:ranks])
    return {'n':len(trades),'net':round(net,6),'after':round(residual,6),'gross':round(total,6),
            'drop':round(removed,6),'count':len(by),'start':trades[0][0],'end':trades[-1][0]}
def classify(row):
    flip=row['net']*row['after']<0
    material=flip and min(abs(row['net']),abs(row['after']))>=max(25,.02*row['gross'])
    return 'material' if material else 'thin' if flip else 'steady'
def evidence(trades):
    # Re-rank inside each window. The last 100 and 200 are nested, not independent observations.
    checks={}
    for k in CUTS:
        rows=[summarize(trades[-n:],k) for n in (100,200) if n<len(trades)]+[summarize(trades,k)]
        base=rows[-1]
        state=classify(base)
        same=lambda row: classify(row)=='material' and row['net']*base['net']>0
        supported=sum(1 for row in rows if same(row))
        # Jackknife each ten-swap block. A deleted block can change which addresses rank first.
        stability=None
        if state=='material':
            samples=[summarize(trades[:i]+trades[i+10:],k) for i in range(0,len(trades),10)]
            stability=[sum(same(w) for w in samples),len(samples)]
        checks[str(k)]={'windows':rows[:-1],'state':state,'support':supported,'blocks':stability}
    return checks

def permutation(trades, repetitions=499):
    """Descriptive control. Shuffle senders, preserving sender counts and every signed swap."""
    values=[x[2] for x in trades]
    senders=[x[1] for x in trades]
    ids={s:i for i,s in enumerate(sorted(set(senders)))}
    labels=[ids[s] for s in senders]
    n=len(ids)
    net=sum(values)
    observed=summarize(trades)
    if observed['net']*observed['after']>=0: return None
    rng=random.Random(int(hashlib.sha256(repr(values).encode()).hexdigest()[:16],16))
    matches=0
    for _ in range(repetitions):
        rng.shuffle(labels)
        gross=[0.]*n
        signed=[0.]*n
        for v,i in zip(values,labels):
            gross[i]+=abs(v)
            signed[i]+=v
        top=sorted(range(n),key=lambda i:-gross[i])[:3]
        residual=net-sum(signed[i] for i in top)
        if residual*net<0 and abs(residual)+1e-6>=abs(observed['after']): matches+=1
    return [matches,repetitions]
