import os
PORT=os.environ.get('QA_PORT','8765')
import json,glob
from playwright.sync_api import sync_playwright
def load_all(base='data'):
    idx=json.load(open(base+'/index.json'));out={}
    for sh in sorted({r['s'] for r in idx}): out.update(json.load(open(f'{base}/{sh}.json')))
    return out
ALL=load_all()
tick=sorted(ALL)
data=ALL
bad=[];errs=[]
# filing-text checks per group, and the automatic check each industry gets (the spec, written independently of the page)
MAN={'retail':1,'restaurant':1,'homebuild':2,'oilgas':2,'hmo':1,'pc':2,'aero':1,'machinery':1,'util':1,'telecom':1,'airline':1,'hotel':1,'pharma':1,'hw':1,'semi':1,'bank':4,'reit':4,'life':2,'assetmgr':1,'inbroker':1}
AUTO={'hmo':'hmo-mcr','aero':'aero-backlog','soft':'soft-contract','util':'util-cfo-debt','oilgas':'oil-reinvest','freight':'freight-or','semi':'semi-dio','pharma':'pharma-rd'}
def grp(d): return 'bank' if d['bank'] else 'pc' if d['pc'] else 'reit' if d['reit'] else d.get('ind')
def man_n(d): return 14+MAN.get(grp(d),0)
with sync_playwright() as p:
    b=p.chromium.launch();pg=b.new_page(viewport={'width':1200,'height':900});pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.goto('http://localhost:'+PORT+'/index.html#analyzer');pg.wait_for_timeout(1500)
    rowids=set(pg.evaluate("[...document.querySelectorAll('#fl tbody tr')].map(r=>r.id)"))
    assert len(rowids)==76,len(rowids)
    for t in tick:
        pg.select_option('#tickers',t);pg.wait_for_function(f"document.querySelector('#az h2')&&document.querySelector('#az h2').textContent.includes('({t})')",timeout=10000)
        info=pg.evaluate("""()=>{const az=document.querySelector('#az');
          const flags=[...az.querySelectorAll('.flag')].map(f=>({sev:f.querySelector('.sev').textContent,slug:f.querySelector('[data-flag]')?.dataset.flag}));
          const na=[...az.querySelectorAll('details p.note [data-flag]')].map(x=>x.dataset.flag);
          const h=az.querySelector('.panel h3').textContent;return {flags,na,h}}""")
        d=data[t];hits=sum(c['status']=='hit' for c in d['checks']);oks=sum(c['status']=='ok' for c in d['checks']);nas=sum(c['status']=='na' for c in d['checks'])
        shown=len(info['flags']);serious_watch=sum(f['sev']!='Clear' for f in info['flags'])
        manual=[s for s in info['na'] if s in rowids]  # na list + manual list links
        allslugs=[f['slug'] for f in info['flags']]+info['na']
        missing=[s for s in allslugs if s not in rowids]
        exp_h=f"Red flags: {hits} found" if hits else "Red flags: none found"
        ids={c['id'] for c in d['checks']};want=AUTO.get(d.get('ind')) if not d['financial'] and not d['reit'] else None
        wrong_auto=[x for x in AUTO.values() if (x in ids)!=(x==want)]
        if shown!=hits+oks or serious_watch!=hits or len(info['na'])!=nas+man_n(d) or missing or info['h']!=exp_h or wrong_auto:
            bad.append((t,shown,hits,oks,len(info['na']),nas,missing,info['h'],wrong_auto))
    # click test
    for t,nm in [('SCHW','flag-large-unrealized-bond-losses'),('MGM','flag-distress-score-non-manufacturers'),('AAPL','flag-going-concern-warning'),('CSX','flag-operating-ratio-rising'),('WMT','flag-comparable-sales-falling'),('PFE','flag-r-d-cut-while-revenue-falls')]:
        pg.goto('http://localhost:'+PORT+'/index.html#analyzer');pg.wait_for_timeout(800);pg.select_option('#tickers',t);pg.wait_for_timeout(800)
        pg.evaluate("document.querySelectorAll('#az details').forEach(d=>d.open=true)")
        pg.locator(f'#az [data-flag="{nm}"]').first.click();pg.wait_for_timeout(1200)
        vis=pg.evaluate(f"(()=>{{const r=document.getElementById('{nm}').getBoundingClientRect();return [location.hash,r.top>0&&r.bottom<innerHeight,document.getElementById('{nm}').classList.contains('flash')]}})()")
        print('click',t,nm,vis)
    pg.screenshot(path='/tmp/flagclick.png');b.close()
print('companies',len(tick),'problems',len(bad),bad[:10]);print('errors',errs[:3])
