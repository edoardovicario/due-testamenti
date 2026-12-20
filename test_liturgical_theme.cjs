'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const env={};env.globalThis=env;
vm.runInNewContext(fs.readFileSync('site/liturgical_theme.js','utf8'),env);
const theme=env.DueLiturgicalTheme;
test('Gregorian Easter 2025–27',()=>{
 for(const [year,day] of [[2025,'2025-04-20'],[2026,'2026-04-05'],[2027,'2027-03-28']])
  assert.equal(new Date(theme.easter(year)).toISOString().slice(0,10),day);
});
test('Advent 2026 begins 29 November, before is ordinary',()=>{
 assert.equal(theme.forDate('2026-11-28').color,'verde');
 assert.equal(theme.forDate('2026-11-29').color,'viola');
 assert.equal(theme.forDate('2026-11-29').key,'advent');
});
test('Five colors and liturgical boundaries',()=>{
 const expected={
  '2026-12-13':'rosa','2026-12-24':'viola','2026-12-25':'bianco',
  '2027-01-10':'bianco','2027-01-11':'verde',
  '2026-02-18':'viola','2026-03-15':'rosa',
  '2026-03-29':'rosso','2026-04-03':'rosso','2026-04-05':'bianco',
  '2026-05-23':'bianco','2026-05-24':'rosso','2026-05-25':'verde',
  '2026-11-28':'verde','2026-11-29':'viola'
 };
 for(const [day,color] of Object.entries(expected))assert.equal(theme.forDate(day).color,color,day);
});
test('Theme switches when a different date is requested',()=>{
 const body={dataset:{}},label={textContent:''};
 const documentElement={dataset:{}},meta={setAttribute:(k,v)=>{meta[k]=v;}};
 env.document={body,documentElement,getElementById:()=>label,querySelector:()=>meta};
 assert.equal(theme.apply('2026-11-28').color,'verde');
 assert.equal(theme.apply('2026-11-29').color,'viola');
 assert.equal(body.dataset.liturgicalSeason,'advent');
 assert.equal(documentElement.dataset.liturgicalColor,'viola');
 assert.equal(meta.content,'#dcd0eb');
 assert.match(label.textContent,/Avvento · viola/);
 assert.equal(theme.apply('2026-12-25').color,'bianco');
});
test('Invalid date rejected; selection applied before data fetch',()=>{
 assert.equal(theme.forDate('2026-02-30'),null);
 assert.equal(theme.forDate('invalid'),null);
 const app=fs.readFileSync('site/app.js','utf8'),html=fs.readFileSync('site/index.html','utf8'),sw=fs.readFileSync('site/sw.js','utf8');
 assert.match(app,/DueLiturgicalTheme\.apply\(d\)/);
 assert.ok(app.indexOf('DueLiturgicalTheme.apply(d)')<app.indexOf("const res=await fetch('./data/'"));
 assert.match(html,/liturgical_theme\.js\?v=29/);
 assert.match(html,/id="liturgical-season"/);
 assert.match(sw,/due-testamenti-gratis-v50/);
 assert.match(sw,/app\.js\?v=50/);
 assert.match(html,/app\.js\?v=50/);
 const css=fs.readFileSync('site/style.css','utf8');
 for(const color of ['verde','viola','bianco','rosso','rosa'])assert.ok(css.includes('html[data-liturgical-color="'+color+'"]'),color);
});

test('CEI celebration overrides season and survives same-date refresh',()=>{
 const day={date:'2026-11-30',celebration:'Sant’Andrea apostolo',liturgical_color:'rosso'};
 assert.equal(theme.apply(day.date,day).color,'rosso');
 assert.equal(theme.apply(day.date).color,'rosso');
 assert.equal(theme.apply('2026-12-01').color,'viola');
 assert.equal(theme.apply('2026-11-29',{...day}).color,'viola');
 assert.equal(theme.apply('2026-12-08',{date:'2026-12-08',liturgical_color:'bianco'}).color,'bianco');
});

test('Daily title falls back for missing or invalid CEI labels; preserves named celebrations',()=>{
 const app=fs.readFileSync('site/app.js','utf8');
 const start=app.indexOf('function dailyTitle('),end=app.indexOf('function render(data,offline=false)',start);
 assert.ok(start>=0&&end>start);
 const title=vm.runInNewContext(app.slice(start,end)+';dailyTitle');
 for(const value of [undefined,null,'','  ','Grandezza Testo',' GRANDEZZA   TESTO ','Liturgia del giorno','Messa del giorno','La Parola di oggi'])
  assert.equal(title(value),'La Parola del Giorno');
 for(const value of ["III DOMENICA DI AVVENTO","SANT’ANDREA APOSTOLO - FESTA","IMMACOLATA CONCEZIONE"])
  assert.equal(title(value),value);
 assert.match(app,/textContent=dailyTitle\(data\.celebration\)/);
});

test('Bottom navigation shows selected date in DD/MM and retains return-to-today action',()=>{
 const app=fs.readFileSync('site/app.js','utf8'),html=fs.readFileSync('site/index.html','utf8');
 const formatter=app.split('\n').find(line=>line.startsWith('const printShortDate='));
 assert.ok(formatter);
 const shortDate=vm.runInNewContext(formatter+';printShortDate');
 for(const [date,label] of [['2026-12-12','12/12'],['2026-12-11','11/12'],['2026-12-01','01/12'],['2026-11-30','30/11'],['2027-01-01','01/01']])assert.equal(shortDate(date),label);
 assert.ok(app.includes("function syncNavigationDate(d){$('selected-day').textContent=printShortDate(d);}"));
 assert.ok(app.includes('syncNavigationDate(d);const id=++requestId;'));
 assert.ok(app.indexOf('syncNavigationDate(d);const id=++requestId;')<app.indexOf("const res=await fetch('./data/'"));
 assert.ok(app.includes("$('selected-day').onclick=()=>load(romeDay());"));
 assert.match(html,/id="selected-day"[^>]*>--\/--<\/button>/);
});

test('Liturgical metadata and date picker sit immediately above the privacy section',()=>{
 const html=fs.readFileSync('site/index.html','utf8');
 const meta=html.match(/<div class="day-meta">[\s\S]*?<\/div>/g);
 assert.equal(meta.length,1);
 assert.match(meta[0],/Calendario romano · CEI/);
 assert.match(meta[0],/id="liturgical-season"/);
 assert.match(meta[0],/id="choose" type="date"/);
 assert.ok(html.indexOf(meta[0])>html.indexOf('id="content"'));
 assert.match(html,/<div class="day-meta">[\s\S]*?<\/div>\s*<section class="section-panel" aria-labelledby="privacy-heading">/);
 assert.doesNotMatch(html.match(/<section class="intro">[\s\S]*?<\/section>/)[0],/day-meta/);
});

test('Intro subtitle remains large with compact desktop and roomier mobile spacing',()=>{
 const css=fs.readFileSync('site/style.css','utf8'),html=fs.readFileSync('site/index.html','utf8'),sw=fs.readFileSync('site/sw.js','utf8');
 assert.match(css,/\.intro\{text-align:center;padding:45px 24px 12px;/);
 assert.match(css,/\.intro-copy\{[^}]*font-size:21px;max-width:580px;margin:0 auto 4px/);
 assert.match(css,/\.section-caption\{display:flex;[^}]*margin:12px 0 18px/);
 assert.match(css,/\.intro\{padding:19px 5px 18px\}/);
 assert.match(css,/\.intro-copy\{font-size:19px\}/);
 assert.match(css,/\.intro-top\{margin-bottom:28px\}/);
 assert.match(css,/\.intro h1\{font-size:clamp\(34px,10vw,45px\);margin:21px auto 21px\}/);
 assert.match(css,/\.intro h1\{font:normal[^}]*margin:14px auto 13px/);
 assert.match(css,/\.section-caption\{margin:16px 0 20px\}/);
 assert.match(html,/style\.css\?v=48/);
 assert.match(sw,/style\.css\?v=48/);
});

test('Mobile meditation and podcast preserve desktop side-by-side layout',()=>{
 const css=fs.readFileSync('site/style.css','utf8');
 const mobile=css.slice(css.lastIndexOf('@media(max-width:680px)'));
 assert.match(mobile,/\.epicoco,\.podcast-card\{display:flex;flex-direction:row;align-items:flex-start/);
 assert.match(mobile,/\.epicoco-symbol,\.podcast-icon\{[^}]*flex:0 0 38px/);
 assert.match(mobile,/\.epicoco-content,\.podcast-content\{display:block;flex:1;min-width:0/);
 assert.match(mobile,/\.epicoco-content > \.overline\{min-height:38px;display:flex;align-items:center/);
 assert.match(mobile,/\.podcast-content > h2\{min-height:38px;display:flex;align-items:center/);
 assert.doesNotMatch(css,/\.epicoco:has\(\.ep-reader:not\(\[hidden\]\)\)\{flex-direction:column/);
 assert.doesNotMatch(css,/\.podcast-card\{flex-direction:column/);
 assert.match(css,/\.epicoco\{display:flex;gap:25px/);
 assert.match(css,/\.podcast-card\{display:flex;align-items:flex-start;gap:25px/);
});

test('Meditation and podcast icons share the exact application background in every liturgical color',()=>{
 const css=fs.readFileSync('site/style.css','utf8');
 assert.match(css,/body\{margin:0;background:var\(--bg\)/);
 assert.match(css,/\.podcast-icon\{[^}]*background:var\(--bg\);color:#9e783a/);
 assert.match(css,/\.epicoco-symbol\{[^}]*background:var\(--bg\);/);
 for(const color of ['verde','viola','bianco','rosso','rosa','nero']){
  assert.ok(css.includes('html[data-liturgical-color="'+color+'"]{--bg:'),color);
 }
 const mobile=css.slice(css.lastIndexOf('@media(max-width:680px)'));
 assert.doesNotMatch(mobile,/\.(?:epicoco-symbol|podcast-icon)\{[^}]*background(?:-color)?:/);
});


test('Reading cards display narrative previews and never scraped titles or technical text',()=>{
 const app=fs.readFileSync('site/app.js','utf8');
 assert.doesNotMatch(app,/TITOLO LITURGICO/i);
 const start=app.indexOf("const preview=make('div','reading-preview');");
 const end=app.indexOf("const details=make('details'",start);
 assert.ok(start>=0&&end>start);
 const snippet=app.slice(app.indexOf("function passagePreview("),app.indexOf("function render(data"))+app.slice(start,end);
 const render=vm.runInNewContext('(r)=>{const a={children:[],append(x){this.children.push(x)}};const make=(tag,cls,text)=>({tag,cls,text,children:[],append(x){this.children.push(x)}});'+snippet+'return a.children;}');
 const preview=render({summary:'Elia compie prodigi e annuncia la riconciliazione del popolo.',summary_kind:'preview'});
 assert.equal(preview[0].children[0].text,'ANTEPRIMA');
 assert.match(preview[0].children[1].text,/Elia/);
 for(const r of [{summary:'display subtitle/ if di controllo.',summary_kind:'heading'},{summary:'display subtitle/ if di controllo.',summary_kind:'preview'},{summary:'',summary_kind:'unavailable'}]){
  const text="Il salmista ricorda con gioia le promesse fatte al suo popolo."; assert.equal(render({...r,text})[0].children[1].text,text);
 }
});


test('Meditation reader retains source credit but omits authorization sentence',()=>{
 const js=require('node:fs').readFileSync(require('node:path').join(__dirname,'site','app.js'),'utf8');
 assert.ok(js.includes("Testo integrale del commento di don Luigi Maria Epicoco. Fonte: Famiglia Cristiana."));
 assert.ok(!js.includes("Il testo è riprodotto sulla base dell’autorizzazione comunicata al gestore di Due Testamenti."));
});

test('Reject mixed days and comments on another Gospel even in local copies',()=>{
 const js=fs.readFileSync('site/app.js','utf8');
 const {validCard,gospelComment}=vm.runInNewContext(js.slice(js.indexOf('function validCard('),js.indexOf('function render(data'))+';({validCard,gospelComment})');
 const data=JSON.parse(fs.readFileSync('site/data/2026-12-20.json','utf8'));
 assert.ok(validCard(data,data.date));
 data.readings[0].liturgical_text_date='2026-12-19';
 assert.equal(validCard(data,data.date),false);
 const reference=data.readings.find(r=>r.kind==='vangelo').reference;
 data.comment={reference,status:'matched',source:'Famiglia Cristiana',comment_date:'2026-12-08',archived:true};
 assert.equal(gospelComment(data).status,'matched');
 for(const match_kind of ['general','overlap','exact']){
  Object.assign(data.comment,{match_kind,source_reference:'Mt 1,18-24'});
  assert.equal(gospelComment(data).status,'pending');
 }
});
