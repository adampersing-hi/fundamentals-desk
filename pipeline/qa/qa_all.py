import os
PORT=os.environ.get('QA_PORT','8765')
from playwright.sync_api import sync_playwright
import json
T=[r['ticker'] for r in json.load(open('data/index.json'))]
bad=[];missing_cards=set()
with sync_playwright() as p:
    b=p.chromium.launch();pg=b.new_page(viewport={'width':900,'height':1200});errs=[]
    pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.goto('http://localhost:'+PORT+'/index.html#analyzer');pg.wait_for_timeout(1500)
    import re;cards=set(re.findall(r'^\{id:"([^"]+)"',open("index.html").read(),re.M))
    for t in T:
        n=len(errs)
        pg.select_option('#tickers',t);pg.wait_for_timeout(150)
        pg.fill('#px','100');pg.press('#px','Tab');pg.wait_for_timeout(150)
        txt=pg.inner_text('#v-analyzer')
        found=[x for x in ['NaN','undefined','Infinity','null'] if x in txt]
        links=set(pg.evaluate("[...document.querySelectorAll('#v-analyzer [data-card]')].map(b=>b.dataset.card)"))
        missing_cards|=links-cards
        if found or len(errs)>n: bad.append((t,found,errs[n:][:1]))
    print('companies',len(T),'bad',bad,'missing card ids',missing_cards,'cards',len(cards))
    b.close()
