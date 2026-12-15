"""Build static Pages files and carry the last seven days of evidence forward."""
import argparse, gzip, io, json, os, time, urllib.request, urllib.error
import xml.etree.ElementTree as ET
from email.utils import formatdate
from scan import ROOT, render, write_atomic, iso, fetch

PUBLIC='https://samrendras.github.io/tapeproof/'
WEEK=7*86400
def previous():
    for attempt in range(3):
        try:
            with urllib.request.urlopen(PUBLIC+'history.json.gz',timeout=30) as r:
                blob=r.read(16000000)
            if blob[:2]==b'\x1f\x8b':
                with gzip.GzipFile(fileobj=io.BytesIO(blob)) as f: blob=f.read(40000000)
            old=json.loads(blob)
            if not isinstance(old,list): raise ValueError('Unexpected history')
            return old
        except urllib.error.HTTPError as e:
            if e.code==404 and os.getenv('FIRST_PUBLISH')=='1': return []
            if attempt==2: raise
        except (ValueError,OSError):
            if attempt==2: raise
        time.sleep(4)
def fmt(x):
    return ('+' if x>=0 else '−')+'$'+format(abs(x),',.0f')
def selected(p):
    c=p['checks']['3']
    return c['state']=='material' and c['support']>=2 and c['blocks'][0]/c['blocks'][1]>=.9
def tracks(reports):
    events=[]
    last={}
    pending={}
    for report in reports:
        for p in report['pools']:
            addr=p['address']
            key=(addr,p['net']>0)
            after=p['net']-sum(r[0]-r[1] for r in p['leaders'][:3])
            c=p['checks']['3']
            url=PUBLIC+'#'+str(report['asof'])+'/'+addr+'/3'
            base={'asof':report['asof'],'address':addr,'name':p['name'],'net':p['net'],'after':after,'until':p['last'],'url':url}
            earlier=pending.get(addr)
            if earlier and p['last']>earlier['until'] and (not selected(p) or (p['net']>0)!=(earlier['net']>0)):
                overlap=p['first']<=earlier['until']
                text='The windows overlap.' if overlap else 'The sample windows are separate.'
                if c['state']=='steady':reason='The reversal no longer holds'
                elif (earlier['net']>0)!=(p['net']>0):reason='The direction of the reversal changed'
                else:reason='The reversal no longer clears the alert checks'
                events.append({**base,'kind':'follow','earlier':earlier,'overlap':overlap,
                    'headline':p['name']+' | Follow-up · '+reason,
                    'desc':f"{fmt(p['net'])} across all senders and {fmt(after)} without the top three. {text} Earlier check at {iso(earlier['asof'])} {earlier['url']}"})
                del pending[addr]
                continue
            if not selected(p) or p['first']<=last.get(key,0):continue
            last[key]=p['last']
            pending[addr]=base
            headline=p['name']+' | '+fmt(p['net'])+' becomes '+fmt(after)+' without the top three senders'
            desc=(f"{p['n']} swaps from {p['wallets']} addresses, {iso(p['first'])} to {iso(p['last'])}. "
                  f"Same material reversal in {c['support']} of {len(c['windows'])+1} nested windows and {c['blocks'][0]} of {c['blocks'][1]} block removals.")
            events.append({**base,'kind':'alert','headline':headline,'desc':desc})
    return events
def feed(reports):
    root=ET.Element('rss',version='2.0')
    channel=ET.SubElement(root,'channel')
    def item(parent,key,value): ET.SubElement(parent,key).text=str(value)
    item(channel,'title','Tapeproof | Solana flow checks')
    item(channel,'link',PUBLIC)
    item(channel,'description','Top-three flow reversals and follow-ups when the evidence changes. Data provided by CoinGecko and GeckoTerminal.')
    item(channel,'lastBuildDate',formatdate(reports[-1]['asof'],usegmt=True))
    items=[(e['asof'],e['url'],e['headline'],e['desc']+' Addresses can be routers. No inference of ownership or intent. Data provided by CoinGecko https://www.coingecko.com/en/api and GeckoTerminal.') for e in tracks(reports)]
    for ts,url,title,desc in reversed(items[-50:]):
        entry=ET.SubElement(channel,'item')
        for key,val in [('title',title),('link',url),('guid',url),('pubDate',formatdate(ts,usegmt=True)),('description',desc)]:item(entry,key,val)
    return ET.tostring(root,encoding='utf-8',xml_declaration=True).decode()
def build(reports,out):
    merged={r['asof']:r for r in reports if type(r.get('asof')) is int and r.get('version')==2}
    newest=max(merged)
    recent=[merged[t] for t in sorted(merged) if t>=newest-WEEK][-200:]
    out.mkdir(exist_ok=True,parents=True)
    timeline=tracks(recent)
    render({**recent[-1],'timeline':timeline[-50:]},out/'index.html')
    h=out/'history'
    h.mkdir(exist_ok=True)
    for old in h.glob('*.json'):
        if old.stem.isdigit() and int(old.stem)<newest-WEEK:old.unlink()
    for report in recent:
        write_atomic(h/(str(report['asof'])+'.json'),json.dumps(report,separators=(',',':'),allow_nan=False))
    compressed=gzip.compress(json.dumps(recent,separators=(',',':'),allow_nan=False).encode(),compresslevel=5,mtime=0)
    (out/'history.json.gz').write_bytes(compressed)
    write_atomic(out/'feed.xml',feed(recent))
    write_atomic(out/'status.json',json.dumps({'scanned':iso(newest),'oldest':iso(recent[0]['asof']),'editions':len(recent),'pools':len(recent[-1]['pools']),'swaps':sum(p['n'] for p in recent[-1]['pools']),'alerts':sum(e['kind']=='alert' for e in timeline),'followups':sum(e['kind']=='follow' for e in timeline)}))
    print((out/'status.json').read_text())
if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--live',action='store_true')
    args.add_argument('--restore',action='store_true')
    opt=args.parse_args()
    editions=previous() if opt.restore else []
    sample=json.loads((ROOT/'docs/sample.json').read_text())
    editions.append(sample)
    if opt.live: editions.append(fetch())
    build(editions,ROOT/'site')
