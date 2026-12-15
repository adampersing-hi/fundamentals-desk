import os
PORT=os.environ.get('QA_PORT','8765')
import json,glob,re,collections
from playwright.sync_api import sync_playwright
s=open('index.html').read()
CARDS={m[0]:m[1] for m in re.findall(r'\{id:"([a-z0-9-]+)",c:"([a-z]+)"',s)}
SEC={'Bank measures':'bank','Insurance measures':'ins','REIT measures':'reit','Health insurer measures':'hmo','Aerospace and defense measures':'aero','Software measures':'soft','Utility measures':'util','Oil and gas measures':'oilgas','Freight measures':'freight','Semiconductor measures':'semi','Pharma and biotech measures':'pharma','Telecom and cable measures':'telecom','Airline measures':'airline','Growth & profit':'growth','Balance sheet':'balance','Cash flow':'cash','Returns':'returns','Efficiency':'eff','Risk scores':'risk','Valuation':'value'}
ROWS=[("bank",["nim","efficiency","cet1","provision-rate","nco-rate","reserve-ratio","loan-deposit","deposit-growth","sec-loss"]),("ins",["combined-ratio","premium-growth"]),("reit",["ffo","ffo-ps","ffo-payout","debt-assets","ffo-coverage"]),("hmo",["mcr","dcp"]),("aero",["backlog-cov","book-to-bill"]),("soft",["rule40","rpo-growth","defrev-growth"]),("util",["ocf-debt","afudc-pct"]),("oilgas",["reinvest"]),("freight",["op-ratio"]),("semi",["dio"]),("pharma",["rd-pct"]),("telecom",["capex-intensity"]),("airline",["fuel-pct","labor-pct"]),
 ("growth",["rev-growth","cagr","gross-margin","op-margin","net-margin","eps","tax-rate","sbc-pct"]),("balance",["current-ratio","quick-ratio","working-capital","debt-equity","net-debt-ebitda","lease-leverage","goodwill","bvps","share-count"]),
 ("cash",["ocf","fcf","fcf-margin","fcf-sbc","cash-conversion","capex-da","runway"]),("returns",["roe","roa","roic","dupont"]),("eff",["dso","dio","dpo","ccc","asset-turnover"]),("risk",["coverage","altman-z2","mscore"]),("value",["payout"])]
NA_FIN={"gross-margin","op-margin","current-ratio","quick-ratio","working-capital","debt-equity","net-debt-ebitda","fcf","fcf-margin","cash-conversion","runway","roic","dso","dio","dpo","ccc","asset-turnover","coverage","ocf","lease-leverage","fcf-sbc","capex-da","mscore"}
def load_all(base='data'):
    idx=json.load(open(base+'/index.json'));out={}
    for sh in sorted({r['s'] for r in idx}): out.update(json.load(open(f'{base}/{sh}.json')))
    return out
ALL=load_all()
tick=sorted(ALL)
IND={'hmo','aero','soft','util','oilgas','freight','semi','pharma','telecom','airline'}
def expected(d):
    P=[p['end'] for p in d['periods']];mt=d['metrics'];out=[]
    allnull=lambda k:all(mt.get(k,{}).get(e) is None for e in P)
    for cat,ids in ROWS:
        if (cat=='bank' and not d['bank']) or (cat=='ins' and not d['pc']) or (cat=='reit' and not d['reit']): continue
        if cat in IND and (d.get('ind')!=cat or d['financial'] or d['reit']): continue
        for i in ids:
            if i in('capex-da','mscore') and d['reit']: continue
            if i=='altman-z2' and not d['z2']: continue
            if cat=='eff' and i=='dio' and d.get('ind')=='semi' and not d['financial'] and not d['reit']: continue
            if i=='dupont':
                if all(allnull(k) for k in('dupont-margin','dupont-turnover','dupont-multiplier')): continue
                out.append((cat,i));continue
            if i=='cagr': out.append((cat,i));continue
            if d['financial'] and cat not in('bank','ins') and allnull(i): continue
            out.append((cat,i))
    return out
probs=[];types=collections.Counter();rowcount=collections.defaultdict(set);valsets=collections.defaultdict(set);reasons=collections.Counter();links=0;tiles=collections.defaultdict(set)
with sync_playwright() as p:
    b=p.chromium.launch();pg=b.new_page(viewport={'width':1200,'height':900});errs=[];pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.goto('http://localhost:'+PORT+'/index.html#analyzer');pg.wait_for_timeout(1500)
    pg.evaluate("()=>{for(const t of %s)localStorage.setItem('stk-price-'+t,'100')}"%json.dumps(tick))
    pg.reload();pg.wait_for_timeout(1500)
    for t in tick:
        d=ALL[t]
        pg.select_option('#tickers',t);pg.wait_for_function(f"document.querySelector('#az h2')&&document.querySelector('#az h2').textContent.includes('({t})')",timeout=10000)
        info=pg.evaluate("""()=>{const out=[];let sec=null;
          for(const tr of document.querySelectorAll('#az table.mt tbody tr, #az table tbody tr')){ if(tr.closest('#valp'))continue;
            if(tr.classList.contains('cat')){sec=tr.textContent.trim();continue}
            const b=tr.querySelector('td.nm button[data-card]');if(!b)continue;
            const na=tr.querySelector('td.na');out.push([sec,b.dataset.card,na?na.textContent:null,[...tr.querySelectorAll('td.num')].map(x=>x.textContent)])}
          const val=[...document.querySelectorAll('#valp [data-card]')].map(x=>x.dataset.card);
          const kpi=[...document.querySelectorAll('#az .kpis [data-card]')].map(x=>x.dataset.card);
          const all=[...document.querySelectorAll('#az [data-card]')].map(x=>x.dataset.card);
          return {rows:out,val,kpi,all}}""")
        seen=[(SEC.get(r[0],r[0]),r[1]) for r in info['rows']]
        # dedupe (tables may be matched twice by selector)
        seen=list(dict.fromkeys(seen))
        exp=expected(d)
        if seen!=exp: probs.append((t,'rows',[x for x in exp if x not in seen],[x for x in seen if x not in exp]))
        P=[p['end'] for p in d['periods']]
        for sec,mid,na,cells in {(r[0],r[1],r[2],tuple(r[3])) for r in info['rows']}:
            if mid in('cagr','dupont'):continue
            has=any(d['metrics'].get(mid,{}).get(e) is not None for e in P)
            if na and has: probs.append((t,'reason shown but data exists',mid,na))
            if not na and not has and not d['financial']: probs.append((t,'dashes but no reason',mid))
            if na: reasons[na]+=1
            if SEC.get(sec)!=CARDS.get(mid) and not (mid=='dio' and sec=='Semiconductor measures'): probs.append((t,'section/card category mismatch',mid,sec,CARDS.get(mid)))
        for c in info['all']:
            links+=1
            if c not in CARDS: probs.append((t,'link to missing card',c))
        # valuation expectations at price 100
        fin=d['financial'];sh=(d.get('sharesOut') or {}).get('val') or d['raw']['dilShares'].get(P[-1])
        if sh:
            ev=['pe','peg','pb','ps']+([] if fin else ['ev-ebitda','ev-ebit','ev-fcf'])+['earn-yield']+([] if fin else ['fcf-yield'])+['div-yield','shareholder-yield']+(['altman'] if (not fin and d['mfr']) else [])+(['p-ffo'] if d['reit'] else [])
            if info['val']!=ev: probs.append((t,'valuation',info['val'],ev))
        typ=('ind:'+d['ind']+' ') if d.get('ind') in IND and not fin and not d['reit'] else ''
        typ+='bank' if d['bank'] else 'pc' if d['pc'] else 'fin-other' if fin else 'reit' if d['reit'] else 'nonmfr(z2)' if d['z2'] else 'mfr' if d['mfr'] else 'utility/other'
        types[typ]+=1;rowcount[typ].add(len(seen));valsets[typ].add(len(info['val']));tiles[typ].add(tuple(info['kpi']))
    # click test: every distinct card id from a sample opens that card at top
    clicks=[]
    for t,cid in [('JPM','nim'),('PGR','combined-ratio'),('O','ffo-coverage'),('MGM','altman-z2'),('AAPL','lease-leverage'),('SBUX','debt-equity'),('JPM','roe')]:
        pg.goto('http://localhost:'+PORT+'/index.html#analyzer');pg.wait_for_timeout(500);pg.select_option('#tickers',t);pg.wait_for_timeout(700)
        bt=pg.locator(f'#az td.nm [data-card="{cid}"]').first;bt.scroll_into_view_if_needed();bt.click();pg.wait_for_timeout(500)
        clicks.append((t,cid,pg.evaluate('location.hash'),pg.evaluate('scrollY'),pg.inner_text('#facts .top')))
    for t,cid in [('AAPL','altman'),('O','p-ffo')]:
        pg.goto('http://localhost:'+PORT+'/index.html#analyzer');pg.wait_for_timeout(500);pg.select_option('#tickers',t);pg.wait_for_timeout(700)
        pg.locator(f'#valp [data-card="{cid}"]').first.click();pg.wait_for_timeout(500);clicks.append((t,cid,pg.evaluate('location.hash'),pg.evaluate('scrollY'),pg.inner_text('#facts .top')))
    b.close()
print('companies',len(tick),'problems',len(probs));[print(x) for x in probs[:30]]
print('types',dict(types));print('rows per type',{k:sorted(v) for k,v in rowcount.items()});print('valuation lines per type',{k:sorted(v) for k,v in valsets.items()})
print('tiles',{k:list(v) for k,v in tiles.items()});print('links checked',links);print('blank reasons',dict(reasons))
print('clicks');[print(' ',c) for c in clicks];print('errors',errs[:3])
