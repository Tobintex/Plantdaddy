# Rauchtest: Laden alter Daten (v1 → v2), Pflege-Protokoll, Rückgängig, Löschen, neue Pflanze, Speicherfehler, leere Liste.
# Lokal: in www/ `python3 -m http.server 8765` starten, dann `python3 tests/smoke.py`.
import json, sys
import os
from playwright.sync_api import sync_playwright
os.makedirs('tests/out', exist_ok=True)
URL='http://localhost:8765/index.html'
now='2026-12-14T09:00:00.000Z'
v1={"v":1,"futureThing":{"a":1},"plants":[
 {"uid":"p1","plantId":"monstera","x":2.5,"y":2.0,"potDiameterCm":24,"plantHeightCm":90,"standCm":0,
  "lastWateredAt":"2026-12-10T08:00:00.000Z","waterLog":["2026-11-26T08:00:00.000Z","2026-12-03T08:00:00.000Z","2026-12-10T08:00:00.000Z"],"nick":"","photo":"x.jpg"},
 {"uid":"p2","plantId":"basilikum","x":3.5,"y":3.0,"potDiameterCm":14,"plantHeightCm":25,"standCm":0,"waterLog":[],"nick":"Basi"}]}
res={}
def ok(name,cond): res[name]=bool(cond); print(('PASS ' if cond else 'FAIL ')+name)
with sync_playwright() as pw:
    b=pw.chromium.launch(args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
    ctx=b.new_context(viewport={'width':412,'height':860})
    ctx.route('**/blank', lambda r: r.fulfill(body='<html></html>', content_type='text/html'))
    pg=ctx.new_page()
    errs=[]; pg.on('pageerror',lambda e: errs.append(str(e)))
    pg.goto('http://localhost:8765/blank'); pg.evaluate("d=>localStorage.setItem('plantflat.v1',d)",json.dumps(v1))
    pg.goto(URL); pg.wait_for_function("window.__plantflat && window.__plantflat.frames()>2",timeout=60000)
    ev=pg.evaluate("__plantflat.events()")
    ok('migrated 3 events', len(ev)==3 and all(e['src']=='v1' and e['type']=='water' for e in ev))
    st=pg.evaluate("__plantflat.state.plants.map(p=>({uid:p.uid,log:p.waterLog,last:p.lastWateredAt,photo:p.photo}))")
    ok('p2 no invented watering', st[1]['log']==[])
    ok('p1 unknown plant key kept', st[0]['photo']=='x.jpg')
    pg.evaluate("__plantflat.water('p1')")
    ev=pg.evaluate("__plantflat.events()")
    last=ev[-1]; print(last)
    ok('water event with ml', len(ev)==4 and last['type']=='water' and isinstance(last['ml'],int) and last['ml']>0 and last['room']=='wohnen' and last['name'])
    raw=json.loads(pg.evaluate("localStorage.getItem('plantflat.v1')"))
    ok('saved v2 + events + futureThing', raw['v']==2 and len(raw['events'])==4 and raw.get('futureThing')=={'a':1} and raw['plants'][0].get('photo')=='x.jpg')
    pg.click('#pf-undo'); pg.wait_for_timeout(200)
    ok('undo removes event', len(pg.evaluate("__plantflat.events()"))==3)
    pg.evaluate("__plantflat.water('p1')"); pg.wait_for_timeout(200)
    pg.evaluate("__plantflat.snooze('p2')")
    ev=pg.evaluate("__plantflat.events()")
    ok('snooze event', ev[-1]['type']=='snooze' and ev[-1]['uid']=='p2')
    # runoff feedback via sheet
    pg.evaluate("__plantflat.open('p1')"); pg.wait_for_timeout(700)
    vis=pg.evaluate("!document.getElementById('s-fb').hidden")
    print('fb visible',vis)
    if vis:
        pg.fill('#fb-ml','40'); pg.click('#fb-ok'); pg.wait_for_timeout(200)
        ev=pg.evaluate("__plantflat.events()")
        ok('runoff event', ev[-1]['type']=='runoff' and ev[-1]['ml']==40 and ev[-1]['poured']>0)
    # delete p1 -> events stay
    n=len(pg.evaluate("__plantflat.events()"))
    pg.evaluate("document.querySelector('[data-tabbtn=setup]').click()"); pg.wait_for_timeout(200)
    pg.click('#s-del'); pg.wait_for_timeout(150)
    if pg.evaluate("__plantflat.state.plants.length")==2: pg.click('#s-del'); pg.wait_for_timeout(300)
    ok('plant deleted, events kept', pg.evaluate("__plantflat.state.plants.length")==1 and len(pg.evaluate("__plantflat.events()"))==n)
    pg.reload(); pg.wait_for_function("window.__plantflat && window.__plantflat.frames()>2",timeout=60000)
    ok('events persist after reload (no re-migration)', len(pg.evaluate("__plantflat.events()"))==n)
    # new plant -> picker opens, choose basil -> sizes follow
    pg.evaluate("__plantflat.placeAt(2.0,1.5)")
    def waitfn(js, ms=15000):
        try: pg.wait_for_function(js, timeout=ms); return True
        except Exception: return False
    ok('picker opens for new plant', waitfn("document.getElementById('pf-pick').classList.contains('open')"))
    pg.screenshot(path='tests/out/shot_picker.png')
    pg.click('#pk-body button[data-id=basilikum]'); pg.wait_for_timeout(400)
    sel=pg.evaluate("(()=>{const s=__plantflat.mode().sel;return null})()")
    vals=pg.evaluate("[document.getElementById('s-pot').value,document.getElementById('s-h').value,document.getElementById('s-plant-n').textContent]")
    print(vals)
    ok('species sizes applied', vals[0]=='14' and vals[1]=='25' and 'Basilikum' in vals[2])
    pg.screenshot(path='tests/out/shot_newplant.png')
    # save fail toast
    pg.evaluate("(()=>{Storage.prototype.setItem=function(){throw new Error('QuotaExceeded')}; return 1})()")
    pg.click('#s-save')
    ok('save fail toast', waitfn("document.getElementById('pf-toast').textContent.includes('fehlgeschlagen')", 5000))
    pg.screenshot(path='tests/out/shot_fail.png')
    # empty state
    ctx2=b.new_context(viewport={'width':412,'height':860})
    ctx2.route('**/blank', lambda r: r.fulfill(body='<html></html>', content_type='text/html'))
    pg2=ctx2.new_page(); pg2.on('pageerror',lambda e: errs.append(str(e)))
    pg2.goto('http://localhost:8765/blank'); pg2.evaluate("localStorage.clear()")
    pg2.goto(URL); pg2.wait_for_function("window.__plantflat && window.__plantflat.frames()>2",timeout=60000)
    pg2.click('#pf-list-btn'); pg2.wait_for_timeout(500)
    ok('empty state button', pg2.query_selector('#l-add') is not None)
    pg2.screenshot(path='tests/out/shot_empty.png')
    pg2.click('#l-add'); pg2.wait_for_timeout(400)
    ok('empty button starts add', pg2.evaluate("document.getElementById('pf-nav-add').classList.contains('on')"))
    print('errors:',errs)
    b.close()
good = all(res.values()) and not errs
print('ALL PASS' if good else 'SOME FAIL')
sys.exit(0 if good else 1)
