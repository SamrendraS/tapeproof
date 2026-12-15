"""Build a private-by-default, static Solana market brief. Python 3.9+, no dependencies."""
import argparse, datetime as dt, json, math, os, re, statistics, sys, time, urllib.request, urllib.error
from pathlib import Path
from collections import defaultdict
from bisect import bisect_right
from evidence import evidence, permutation

ROOT = Path(__file__).resolve().parent
CG = 'https://api.coingecko.com/api/v3'
GT = 'https://api.geckoterminal.com/api/v2/networks/solana'
BASE58 = re.compile(r'[1-9A-HJ-NP-Za-km-z]{32,44}')
def iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
def parse(t):
    return int(dt.datetime.fromisoformat(t.replace('Z','+00:00')).timestamp())
def pos(x):
    x = float(x)
    if not math.isfinite(x) or x <= 0: raise ValueError('not positive')
    return x
def number(x):
    return round(x, 8)
def get(url):
    for attempt in range(3):
        headers = {'User-Agent':'Tapeproof/1.0 (Solana public market research)', 'Accept':'application/json'}
        if url.startswith(CG+'/') and os.getenv('CG_DEMO_KEY'):
            headers['x-cg-demo-api-key'] = os.environ['CG_DEMO_KEY']
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=18) as r:
                if r.status != 200: raise ValueError('unavailable')
                return json.load(r)
        except (OSError,ValueError) as e:
            if attempt == 2 or getattr(e,'code',0) in (400,401,403,404): raise
            time.sleep((10 if getattr(e,'code',0)==429 else 2)*(attempt+1))

def nearest_before(series,t):
    idx=bisect_right(series,(t,math.inf))-1
    if idx<0 or t-series[idx][0]>600: return None
    return series[idx]

def analyze(pool,raw,series,now):
    attr=pool['attributes']
    address=attr['address']
    if not BASE58.fullmatch(address): raise ValueError('pool address')
    mint=pool['relationships']['base_token']['data']['id'].removeprefix('solana_')
    if not BASE58.fullmatch(mint): raise ValueError('mint')
    seen=set()
    swaps=[]
    for obj in raw['data'][:300]:
        try:
            key=obj['id']
            a=obj['attributes']
            if not key or key in seen or a.get('is_anomalous'): continue
            kind=a['kind']
            if kind not in ('buy','sell'): continue
            side='to' if kind=='buy' else 'from'
            if a[side+'_token_address']!=mint: continue
            owner=a['tx_from_address']
            if not BASE58.fullmatch(owner): continue
            when=parse(a['block_timestamp'])
            if not now-86400 <= when <= now+5: continue
            usd=pos(a['volume_in_usd'])
            price=pos(a['price_'+side+'_in_usd'])
            swaps.append((when,owner,usd if kind=='buy' else -usd,price))
            seen.add(key)
        except (KeyError,TypeError,ValueError,OverflowError): continue
    swaps.sort(key=lambda x:x[0])
    if len(swaps)<30: raise ValueError('fewer than 30 valid swaps')
    if now-swaps[-1][0]>3600: raise ValueError('latest swap older than one hour')
    groups=defaultdict(lambda:[0.,0.,0])
    for t,addr,signed,p in swaps:
        g=groups[addr]
        g[int(signed<0)]+=abs(signed)
        g[2]+=1
    ordered=sorted(groups, key=lambda k:(-sum(groups[k][:2]),k))
    if len(ordered)<11: raise ValueError('fewer than 11 distinct addresses')
    # Time-align two robust traded prices with the preceding SOL/USD index samples.
    start,end=swaps[0][0],swaps[-1][0]
    first,last=swaps[:10],swaps[-10:]
    t0,t1=[int(statistics.median(s[0] for s in chunk)) for chunk in (first,last)]
    p0,p1=[statistics.median(s[3] for s in chunk) for chunk in (first,last)]
    b0,b1=nearest_before(series,t0),nearest_before(series,t1)
    change=p1/p0-1
    bench=None
    if b0 and b1 and b1[0]>b0[0] and t1-t0>=600:
        bench={'sol':number(b1[1]/b0[1]-1),'relative':number((p1/p0)/(b1[1]/b0[1])-1),
               't0':b0[0],'t1':b1[0],'a':round(b0[1],5),'b':round(b1[1],5)}
    total=sum(abs(x[2]) for x in swaps)
    net=sum(x[2] for x in swaps)
    # Only aggregates leave this process. Retain ten ranks and an aggregated remainder.
    leaders=[[number(a),number(b),n] for a,b,n in (groups[k] for k in ordered[:10])]
    trails=[]
    # Ten-swap bins; each contains buy/sell USD for the 1st, 2nd–3rd, 4th–5th, 6th–10th and remaining ranks.
    ranks={k:i+1 for i,k in enumerate(ordered)}
    for i in range(0,len(swaps),10):
        block=swaps[i:i+10]
        volumes=[0.]*10
        for t,k,v,p in block:
            r=ranks[k]
            bucket=(r>1)+(r>3)+(r>5)+(r>10)
            volumes[2*bucket+int(v<0)]+=abs(v)
        trails.append([block[-1][0]]+[round(v,5) for v in volumes])
    label=' '.join(str(attr['name']).split())[:60]
    label=re.sub(r'[\x00-\x1f\u202a-\u202e\u2066-\u2069]','',label)
    return dict(name=label,address=address,mint=mint,exchange=pool['relationships']['dex']['data']['id'][:35],
             first=start,last=end,n=len(swaps),excluded=len(raw['data'][:300])-len(swaps),
             wallets=len(groups),gross=number(total),net=number(net),leaders=leaders,bins=trails,
             usd=number(change),t0=t0,t1=t1,benchmark=bench,checks=evidence(swaps),shuffle=permutation(swaps))
def fetch():
    pools=get(GT+'/trending_pools?page=1')['data'][:20]
    results=[]
    for i,p in enumerate(pools):
        addr=p['attributes']['address']
        if not BASE58.fullmatch(addr): continue
        try:
            data=get(GT+'/pools/'+addr+'/trades')
            results.append((p,data,int(time.time())))
            print('Retrieved pool',i+1,len(data['data']),'swaps',flush=True)
        except (ValueError,OSError,KeyError) as error:
            print('Skipped pool',i+1,type(error).__name__, file=sys.stderr)
        time.sleep(2.2)
    # One shared CoinGecko series, requested after all pools so the latest point is available.
    prices=get(CG+'/coins/solana/market_chart?vs_currency=usd&days=1')['prices']
    series=sorted((int(t/1000),pos(q)) for t,q in prices)
    now=int(time.time())
    if not series or not 0<=now-series[-1][0]<=1200: raise ValueError('SOL benchmark is stale')
    entries=[]
    for p,raw,ts in results:
        try: entries.append(analyze(p,raw,series,ts))
        except (ValueError,KeyError,TypeError) as e: print('Excluded pool:',e,file=sys.stderr)
    if len(entries)<5 or not any(x['benchmark'] for x in entries):
        raise ValueError('Insufficient fresh coverage. Existing report left intact.')
    return {'asof':now,'universe':len(pools),'pools':entries,'version':2}
def write_atomic(file,content):
    file.parent.mkdir(parents=True,exist_ok=True)
    tmp=file.with_suffix('.partial')
    tmp.write_text(content,encoding='utf-8')
    tmp.replace(file)
def render(snapshot,destination):
    raw=json.dumps(snapshot,ensure_ascii=True,separators=(',',':'),allow_nan=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    template=(ROOT/'template.html').read_text(encoding='utf-8')
    if template.count('___SNAPSHOT___')!=1: raise ValueError('template')
    write_atomic(destination,template.replace('___SNAPSHOT___',raw))
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--replay',type=Path,help='render a saved aggregate report without network access')
    ap.add_argument('--save',type=Path,help='optionally save aggregate data for local testing')
    ap.add_argument('--collect-only',action='store_true')
    ap.add_argument('--out',type=Path,default=ROOT/'site/index.html')
    args=ap.parse_args()
    report=json.loads(args.replay.read_text()) if args.replay else fetch()
    if args.save: write_atomic(args.save,json.dumps(report,allow_nan=False))
    if not args.collect_only: render(report,args.out)
    print(iso(report['asof']),len(report['pools']),'pools,',sum(p['n'] for p in report['pools']),'valid swaps')
