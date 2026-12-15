import gzip, json, math, tempfile, unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
from scan import analyze, render, nearest_before, pos, ROOT, iso
from evidence import evidence, permutation, summarize, classify
from publish import build, feed, selected, WEEK
S=json.loads((ROOT/'docs/sample.json').read_text())
POOL=next(x for x in S['pools'] if x['name']=='snowball / SOL')
def fixture():
    now=1797326950
    pool=dict(attributes={'name':'T / Q','address':'A'*44},relationships={'base_token':{'data':{'id':'solana_'+'B'*44}},'dex':{'data':{'id':'venue'}}})
    raw=[]
    for i in range(60):
        attrs=dict(tx_from_address='a'*31+'ABCDEFGHJKLMNPQRSTUV'[i%20],kind='buy',block_timestamp=iso(now-1200+i*20),volume_in_usd=10,price_to_in_usd=20 if i>=50 else 10,to_token_address='B'*44)
        raw.append(dict(id=str(i),attributes=attrs))
    return pool,raw,now
class Checks(unittest.TestCase):
    def test_single_timestamp_regression(self):
        p=POOL
        self.assertEqual(S['asof'],1797326950)
        self.assertEqual((p['first'],p['last']),(1797317359,1797326789))
        self.assertEqual([round(p['net']-sum(a-b for a,b,_ in p['leaders'][:i])) for i in (0,1,3)],[2281,1351,-1315])
        self.assertEqual(p['checks']['3']['blocks'],[30,30])
        self.assertEqual(p['shuffle'],[17,499])
        self.assertEqual(p['checks']['3']['support'],2)
        self.assertLess(p['checks']['3']['windows'][0]['net'],0)
    def test_alerts(self):
        self.assertEqual(sum(p['checks']['3']['state']!='steady' for p in S['pools']),8)
        self.assertEqual(sum(p['checks']['3']['state']=='material' for p in S['pools']),4)
        self.assertEqual([p['name'] for p in S['pools'] if selected(p)],[POOL['name']])
    def test_ledger_balances(self):
        for p in S['pools']:
            self.assertAlmostEqual(sum(sum(b[1:]) for b in p['bins']),p['gross'],delta=.005)
            self.assertAlmostEqual(sum(sum(b[1::2])-sum(b[2::2]) for b in p['bins']),p['net'],delta=.005)
            for n in [1,3,5,10]:
                gross=sum(a+b for a,b,_ in p['leaders'][:n])
                after=p['net']-sum(a-b for a,b,_ in p['leaders'][:n])
                self.assertLessEqual(gross,p['gross']+.001)
                self.assertEqual(classify({'gross':p['gross'],'net':p['net'],'after':after}),p['checks'][str(n)]['state'])
    def test_bad_trades_and_repeat_ids(self):
        p,r,t=fixture()
        bogus=[r[0],{},dict(id='q',attributes={**r[1]['attributes'],'volume_in_usd':'nan'}),dict(id='w',attributes={**r[1]['attributes'],'is_anomalous':True}),dict(id='e',attributes={**r[0]['attributes'],'to_token_address':'Z'*44})]
        a=analyze(p,{'data':r+bogus},[(t-1200,100),(t-200,125)],t)
        self.assertEqual((a['excluded'],a['n'],a['wallets'],a['gross']),(5,60,20,600))
        self.assertAlmostEqual(a['benchmark']['relative'],.6)
        self.assertNotIn('a'*31,json.dumps(a))
    def test_short_windows(self):
        p,r,t=fixture()
        self.assertIsNone(analyze(p,{'data':r},[],t)['benchmark'])
        with self.assertRaises(ValueError):analyze(p,{'data':r[:15]},[],t)
        with self.assertRaises(ValueError):analyze(p,{'data':r},[],t+4000)
    def test_no_lookahead(self):
        self.assertEqual(nearest_before([(10,1),(14,3)],12),(10,1))
        self.assertIsNone(nearest_before([(20,1)],19))
        self.assertIsNone(nearest_before([(1,9)],602))
    def test_no_dust(self):
        self.assertEqual(classify(dict(net=999,after=-1,gross=10000)),'thin')
        self.assertEqual(classify(dict(net=999,after=-200,gross=10000)),'material')
        self.assertEqual(classify(dict(net=999,after=0,gross=10000)),'steady')
        for x in [0,-1,float('inf'),float('nan')]:
            with self.assertRaises(ValueError):pos(x)
    def test_shuffle_and_rerank(self):
        t=[(i,str(i%18),300 if i%18==0 else -10,1) for i in range(300)]
        self.assertEqual(permutation(t,20),permutation(t,20))
        self.assertEqual(evidence(t)['3']['support'],3)
        self.assertLess(summarize(t)['after'],0)
    def test_chart_safe_html(self):
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/'index.html'
            render({'name':'</script><script>bad</script>'},f)
            self.assertNotIn('<script>bad',f.read_text())
    def test_feed_dedupe_archive(self):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)
            build([S,{**S,'asof':S['asof']+3600},{**S,'asof':S['asof']-WEEK}],out)
            reports=json.loads(gzip.decompress((out/'history.json.gz').read_bytes()))
            self.assertEqual(len(reports),2)
            self.assertEqual(len(ET.parse(out/'feed.xml').findall('./channel/item')),1)
            self.assertTrue((out/'history/1797326950.json').exists())
            self.assertIn('−$1,315',(out/'feed.xml').read_text())

class Followup(unittest.TestCase):
    def test_updated_tape_closes_one_alert(self):
        from publish import tracks
        import copy
        p=copy.deepcopy(POOL)
        p['last']+=100
        p['checks']['3'].update(state='steady',blocks=None,support=0)
        p['net']=9999
        r={**S,'pools':[p],'asof':S['asof']+300}
        events=tracks([S,r,{**r,'asof':S['asof']+800}])
        self.assertEqual([e['kind'] for e in events],['alert','follow'])
        self.assertTrue(events[1]['overlap'])
        self.assertEqual(events[1]['earlier']['asof'],S['asof'])
    def test_missing_pool_does_not_retract(self):
        from publish import tracks
        self.assertEqual(len(tracks([S,{**S,'pools':[],'asof':S['asof']+900}])),1)

if __name__=='__main__': unittest.main()
