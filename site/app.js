'use strict';
const $=id=>document.getElementById(id);
const romeFormatter=new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/Rome',calendar:'gregory',numberingSystem:'latn',year:'numeric',month:'2-digit',day:'2-digit'});
const romeDay=(now=new Date())=>{const p=Object.fromEntries(romeFormatter.formatToParts(now).map(x=>[x.type,x.value]));return p.year+'-'+p.month+'-'+p.day;};
let selected=romeDay(), lastToday=selected, onToday=true, requestId=0, installPrompt=null;
let loadingDay=null;
const add=(d,n)=>{const t=new Date(d+'T12:00:00Z');t.setUTCDate(t.getUTCDate()+n);return t.toISOString().slice(0,10);};
const printShortDate=d=>d.slice(8,10)+'/'+d.slice(5,7);
function syncNavigationDate(d){$('selected-day').textContent=printShortDate(d);}
syncNavigationDate(selected);
const printDate=d=>new Intl.DateTimeFormat('it-IT',{dateStyle:'full',timeZone:'Europe/Rome'}).format(new Date(d+'T12:00:00Z'));
const make=(tag,cls,text)=>{const el=document.createElement(tag);if(cls)el.className=cls;if(text)el.textContent=text;return el;};
const store={get:k=>{try{return localStorage.getItem(k);}catch{return null;}},set:(k,v)=>{try{localStorage.setItem(k,v);}catch{}},del:k=>{try{localStorage.removeItem(k);}catch{}}};
const safeLink=(value,kind)=>{try{const u=new URL(value);const hosts=kind==='cei'?['www.chiesacattolica.it','chiesacattolica.it']:['www.cercoiltuovolto.it','cercoiltuovolto.it','www.famigliacristiana.it','famigliacristiana.it'];return u.protocol==='https:'&&!u.username&&!u.password&&!u.port&&hosts.includes(u.hostname)?u.href:null;}catch{return null;}};
let offlineOpt=store.get('due-testamenti:offline')==='yes';
function clearLocal(){try{for(let i=localStorage.length-1;i>=0;i--){const k=localStorage.key(i);if(k&&(k.startsWith('due-testamenti:')||/^day:\d{4}-\d{2}-\d{2}$/.test(k)||k==='font'))localStorage.removeItem(k);}}catch{}}
if(!offlineOpt)clearLocal();
$('offline-opt').checked=offlineOpt;
$('offline-opt').onchange=e=>{offlineOpt=e.target.checked;if(offlineOpt){store.set('due-testamenti:offline','yes');load(selected);}else clearLocal();$('privacy-status').textContent=offlineOpt?'Salvataggio offline attivato.':'Schede locali eliminate; salvataggio disattivato.';};
$('clear-local').onclick=()=>{offlineOpt=false;clearLocal();$('offline-opt').checked=false;$('privacy-status').textContent='Dati locali eliminati. L’eventuale cache tecnica del browser o del sito ospitante è gestita separatamente.';};
// Show the authorized, locally published commentary within the app itself.
let meditationUrl=null, meditationText=null;
function closeMeditation(){
 $('ep-text-host').replaceChildren();
 $('ep-reader').hidden=true;
 $('ep-open').setAttribute('aria-expanded','false');
 $('ep-open').textContent='Leggi la meditazione';
}
function setMeditation(url, fullText=null){
 if(url!==meditationUrl||fullText!==meditationText)closeMeditation();
 meditationUrl=url;
 meditationText=typeof fullText==='string'&&fullText.trim()?fullText:null;
 $('ep-open').hidden=!(url&&meditationText);
}
$('ep-open').onclick=()=>{
 if(!meditationUrl||!meditationText)return;
 if(!$('ep-reader').hidden){closeMeditation();return;}
 // Use textContent instead of HTML: no scripts or markup from third parties.
 const body=make('div','ep-meditation-text');
 for(const paragraph of meditationText.split(/\n\s*\n/)){
   if(paragraph.trim())body.append(make('p','',paragraph.trim()));
 }
 $('ep-text-host').replaceChildren(body);
 $('ep-reader').hidden=false;
 $('ep-open').setAttribute('aria-expanded','true');
 $('ep-open').textContent='Chiudi la meditazione';
};
// Load only the metadata catalog. Spotify itself is contacted after pressing Play.
let podcastCatalogPromise=null,youtubeCatalogPromise=null,podcastRenderId=0;
function podcastCatalog(){
 if(!podcastCatalogPromise)podcastCatalogPromise=fetch('./podcast_catalog.json',{cache:'no-store',credentials:'omit',referrerPolicy:'no-referrer'})
  .then(r=>{if(!r.ok)throw Error('catalogo non disponibile');return r.json();})
  .catch(error=>{podcastCatalogPromise=null;throw error;});
 return podcastCatalogPromise;
}
function youtubeCatalog(){
 if(!youtubeCatalogPromise)youtubeCatalogPromise=fetch('./youtube_catalog.json',{cache:'no-store',credentials:'omit',referrerPolicy:'no-referrer'})
  .then(r=>{if(!r.ok)throw Error('catalogo YouTube non disponibile');return r.json();})
  .catch(e=>{youtubeCatalogPromise=null;throw e;});
 return youtubeCatalogPromise;
}
function resetPodcast(){
 ++podcastRenderId;
 $('podcast-embed').replaceChildren();$('podcast-play').hidden=true;
 $('podcast-card').hidden=true;
 $('podcast-show').href='https://open.spotify.com/show/3zi4rUpHdKFicPVbJ4pvXM';
}
async function renderPodcast(data){
 const id=++podcastRenderId;
 $('podcast-card').hidden=false;
 $('podcast-embed').replaceChildren();
 $('podcast-play').hidden=true;
 $('podcast-title').textContent='Selezione della puntata in corso…';
 $('podcast-reason').textContent='';
 $('podcast-link').hidden=true;
 $('podcast-subtitle').textContent='Don Luigi Maria Epicoco · YouTube e Spotify';
 try{
  if(!globalThis.DueMedia)throw Error('recommendation module unavailable');
  const [spotifyResult,youtubeResult]=await Promise.allSettled([podcastCatalog(),youtubeCatalog()]);
  const recommendation=globalThis.DueMedia.recommend(data,
   spotifyResult.status==='fulfilled'?spotifyResult.value:null,
   youtubeResult.status==='fulfilled'?youtubeResult.value:null);
  if(id!==podcastRenderId)return;
  if(!recommendation){$('podcast-title').textContent='Nessuna puntata consigliata';$('podcast-reason').textContent=globalThis.DueMedia.commentText(data)?'Nessun approfondimento tematico individuato per questa meditazione.':'La meditazione verificata non è disponibile: nessuna puntata viene suggerita.';return;}
  $('podcast-title').textContent=recommendation.title;
  $('podcast-reason').textContent=recommendation.reason;
  const youtube=recommendation.platform==='youtube';
  $('podcast-subtitle').textContent='Don Luigi Maria Epicoco · '+(youtube?'YouTube':'Spotify');
  $('podcast-link').textContent=youtube?'Apri il video su YouTube ↗':'Apri la puntata su Spotify ↗';
  $('podcast-link').href=recommendation.url;
  $('podcast-link').hidden=false;
  $('podcast-show').textContent=youtube?'Altri video di Epicoco ↗':'Tutte le puntate del podcast ↗';
  $('podcast-show').href=recommendation.show_url;
  $('podcast-other').textContent=youtube?'Podcast Epicoco su Spotify ↗':'Canale Epicoco su YouTube ↗';
  $('podcast-other').href=youtube?'https://open.spotify.com/show/3zi4rUpHdKFicPVbJ4pvXM':'https://www.youtube.com/@luigimariaepicoco';
  $('podcast-play').hidden=false;
  $('podcast-play').textContent='Ascolta nell’app';
  $('podcast-play').onclick=()=>{
   if(id!==podcastRenderId)return;
   if($('podcast-embed').childElementCount){
    $('podcast-embed').replaceChildren();
    $('podcast-play').textContent='Ascolta nell’app';
    return;
   }
   const frame=document.createElement('iframe');
   if(youtube){
    frame.src='https://www.youtube-nocookie.com/embed/'+recommendation.id+'?playsinline=1';
    frame.title='YouTube · '+recommendation.title;
    frame.className='podcast-youtube-player';
   }else{
    frame.src='https://open.spotify.com/embed/episode/'+recommendation.id+'?utm_source=generator';
    frame.title='Spotify · '+recommendation.title;
    frame.className='podcast-spotify-player';
   }
   frame.setAttribute('allow','autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture');
   frame.setAttribute('allowfullscreen','');
   frame.setAttribute('loading','lazy');
   // YouTube requires the site origin in the HTTP Referer for embedded playback.
   frame.setAttribute('referrerpolicy',youtube?'strict-origin-when-cross-origin':'no-referrer');
   frame.setAttribute('frameborder','0');
   $('podcast-embed').replaceChildren(frame);
   $('podcast-play').textContent='Chiudi il lettore';
  };
 }catch(error){
  if(id!==podcastRenderId)return;
  $('podcast-title').textContent='Podcast di don Luigi Maria Epicoco';
  $('podcast-reason').textContent='La selezione non è disponibile. Puoi consultare Spotify e il canale YouTube di Epicoco.';
 }
}

function dailyTitle(value){
 const title=typeof value==='string'?value.trim().replace(/\s+/g,' '):'';
 const invalid=/^(?:grandezza\s+testo|liturgia\s+del\s+giorno|la\s+parola\s+(?:di\s+oggi|del\s+giorno)|messa\s+del\s+giorno)$/i;
 return title&&!invalid.test(title)?title:'La Parola del Giorno';
}
function validCard(data,d){
 if(data?.date!==d||!Array.isArray(data.readings))return false;
 const href='https://www.chiesacattolica.it/liturgia-del-giorno/?data-liturgia='+d.replaceAll('-','');
 return ['prima lettura','vangelo'].every(kind=>data.readings.some(r=>r.kind===kind))&&
  data.readings.every(r=>r.liturgical_text_version===1&&r.liturgical_text_date===data.date&&r.liturgical_text_reference===r.reference&&r.url===href&&typeof r.text==='string'&&r.text.trim()&&typeof r.introduction==='string'&&r.introduction.trim()&&(r.kind==='salmo responsoriale'?r.closing==='':typeof r.closing==='string'&&r.closing.replace(/\.$/,'')===(r.kind==='vangelo'?'Parola del Signore':'Parola di Dio')));
}
function gospelComment(data){
 const ref=data.readings.find(r=>r.kind==='vangelo').reference;
 const key=s=>String(s||'').toLowerCase().replace(/\s/g,'').replaceAll('–','-').replaceAll(':',',');
 const c=data.comment;
 if(c?.status==='matched'&&(!c.match_kind||c.match_kind==='exact')&&key(c.reference)===key(ref)
    &&key(c.source_reference??c.reference)===key(ref)
    &&(c.archived?/^\d{4}-\d{2}-\d{2}$/.test(c.comment_date)&&c.comment_date<data.date:
       c.comment_date===data.date||(!c.comment_date&&c.source!=='Famiglia Cristiana')))return c;
 return {reference:ref,status:'pending',message:'In attesa di una meditazione di don Luigi Maria Epicoco su '+ref+'.'};
}
function passagePreview(r){
 const body=r.text.replace(/^R\.\s*/gm,'').replace(/\s+/g,' ').trim();
 const sentence=body.split(/(?<=[.!?])\s+/).find(s=>s.length>=45&&s.length<=300);
 return sentence||(body.length<=300?body:body.slice(0,300).replace(/\s+\S*$/,'')+'…');
}
function render(data,offline=false){
 data={...data,comment:gospelComment(data)};
 globalThis.DueLiturgicalTheme.apply(data.date,data);
 $('title').textContent=dailyTitle(data.celebration);
 const openReadings=new Set([...$('readings').querySelectorAll('details[open]')].map(el=>el.dataset.key));
 $('readings').replaceChildren();
 for(const r of data.readings){
  const a=make('article','reading-card');
  a.append(make('div','card-label',r.label.toUpperCase()+' · '+r.testament.toUpperCase()),make('h2','',r.reference));
  // Show a narrative preview only; never expose a scraped heading or technical text.
  const preview=make('div','reading-preview');
  preview.append(make('p','overline','ANTEPRIMA'));
  const summary=typeof r.summary==='string'?r.summary.trim():'';
  const validPreview=r.summary_kind==='preview'&&summary.length>=35&&!/riassunto non disponibile|display\s+subtitle|if\s+di\s+controllo|grandezza\s+testo|nel brano emergono questi temi/i.test(summary);
  preview.append(make('p','reading-summary',validPreview?summary:passagePreview(r)));
  a.append(preview);
  const details=make('details','reading-details');details.dataset.key=data.date+'|'+r.kind+'|'+r.reference;details.open=openReadings.has(details.dataset.key);
  const toggle=make('summary','reader-toggle','Leggi il testo');details.append(toggle);
  const panel=make('div','reader-content');
  const status=make('p','reader-edition','Testo liturgico ufficiale CEI');
  status.setAttribute('role','status');panel.append(status);
  const passage=make('div','reader-verses');panel.append(passage);
  const href='https://www.chiesacattolica.it/liturgia-del-giorno/?data-liturgia='+data.date.replaceAll('-','');
  const credit=make('p','reader-credit','Fonte: Conferenza Episcopale Italiana · Bibbia CEI © Fondazione di Religione “Santi Francesco d’Assisi e Caterina da Siena”.');credit.hidden=true;panel.append(credit);
  const link=make('a','outlink reader-official','Fonte ufficiale CEI ↗');link.href=href;link.target='_blank';link.rel='noopener noreferrer';panel.append(link);
  let attempted=false;
  function openReader(){
   if(attempted)return;
   attempted=true;
   passage.replaceChildren(make('p','reading-introduction',r.introduction),make('div','body-reading liturgical-passage',r.text));
   if(r.closing)passage.append(make('p','reading-introduction',r.closing));
   credit.hidden=false;
   status.textContent='Testo liturgico ufficiale CEI · '+printDate(data.date);
  }
  details.append(panel);details.addEventListener('toggle',()=>{toggle.textContent=details.open?'Chiudi il testo':'Leggi il testo';if(details.open)void openReader();});
  if(details.open){toggle.textContent='Chiudi il testo';void openReader();}
  a.append(details);$('readings').append(a);
 }
 const c=data.comment; $('comment-ref').textContent='Vangelo: '+c.reference; $('comment-text').textContent=''; const epHref=safeLink(c.url,'ep'); const authorized=c.status==='matched'&&c.source==='Famiglia Cristiana'&&epHref&&typeof c.text==='string'&&c.text.trim();setMeditation(c.status==='matched'&&epHref?epHref:null,authorized?c.text:null);$('ep-link').hidden=c.status!=='matched'||!epHref;$('ep-link').removeAttribute('href');
 const archiveDate=typeof c.comment_date==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(c.comment_date)&&Number.isFinite(Date.parse(c.comment_date+'T12:00:00Z'))?c.comment_date:null;
 const archiveNotice=authorized&&c.archived&&archiveDate?'Meditazione d’archivio del '+printDate(archiveDate)+' sullo stesso passo. In attesa del commento della data selezionata.':'';
 $('comment-archive').textContent=archiveNotice;$('comment-archive').hidden=!archiveNotice;
 const editor=c.source==='Famiglia Cristiana'?'Famiglia Cristiana (Gruppo Editoriale San Paolo)':'Cerco il Tuo volto';
 $('ep-reader-note').textContent='Testo integrale del commento di don Luigi Maria Epicoco. Fonte: Famiglia Cristiana.'+(archiveNotice?' '+archiveNotice:'');
 $('ep-rights').textContent='© Don Luigi Maria Epicoco / '+editor+'. Diritti riservati ai rispettivi titolari. '+(authorized?'Commento integrale riprodotto in Due Testamenti su autorizzazione dichiarata dal gestore.':'Testo non disponibile nell’app per questa data: consulta la fonte originale.');
 $('ep-rights').hidden=c.status!=='matched'||!epHref;
 $('ep-link').textContent=c.source==='Famiglia Cristiana'?'Apri il commento su Famiglia Cristiana ↗':'Apri il commento sul sito originale ↗';
 if(c.status==='matched'&&epHref){$('ep-link').href=epHref;$('comment-status').textContent=authorized?'Meditazione integrale disponibile qui nell’app. Fonte: '+c.source+'.':'Il commento originale è disponibile dal collegamento alla fonte: '+c.source+'.';}
 else {$('comment-text').textContent='';$('comment-status').textContent=c.message||'Collegamento non verificabile: non mostrato.';}
 void renderPodcast(data);
 $('updated').textContent='Data delle letture: '+printDate(data.date)+(data.updated_at?' · Ultimo aggiornamento: '+new Date(data.updated_at).toLocaleString('it-IT',{timeZone:'Europe/Rome'}):'');
 $('content').hidden=false; $('status').hidden=!(offline||data.stale); $('status').textContent='Copia disponibile per questa stessa data. La verifica o la connessione online non è al momento disponibile.';
}
async function load(d){if(!/^\d{4}-\d{2}-\d{2}$/.test(d))return;syncNavigationDate(d);const id=++requestId;resetPodcast();loadingDay=d;if(d!==selected)setMeditation(null);selected=d;onToday=d===romeDay();globalThis.DueLiturgicalTheme.apply(d);$('date').textContent=printDate(d);$('choose').value=d;$('cei').href='https://www.chiesacattolica.it/liturgia-del-giorno/?data-liturgia='+d.replaceAll('-','');$('status').hidden=false;$('status').textContent='Caricamento delle letture e della meditazione…';$('content').hidden=true;$('title').textContent='La Parola del Giorno';
 try{const res=await fetch('./data/'+d+'.json',{cache:'no-store',credentials:'omit',referrerPolicy:'no-referrer',signal:typeof AbortSignal.timeout==='function'?AbortSignal.timeout(15000):undefined});if(!res.ok)throw Error('Fonti non disponibili');const data=await res.json();if(id!==requestId)return;if(!validCard(data,d))throw Error('Data diversa');if(offlineOpt)store.set('due-testamenti:day:'+d,JSON.stringify(data));if(id===requestId)render(data);}
 catch(e){if(id!==requestId)return;let cached=null;try{if(offlineOpt)cached=JSON.parse(store.get('due-testamenti:day:'+d));}catch{}if(validCard(cached,d))render(cached,true);else $('status').textContent='Scheda non ancora disponibile per questa data. Puoi leggere i testi ufficiali CEI dal collegamento qui sotto. Gli aggiornamenti automatici vengono eseguiti più volte al giorno. Non mostriamo letture di un giorno diverso.';}
 finally{if(id===requestId)loadingDay=null;}}
$('choose').onchange=e=>{if(e.target.value)load(e.target.value);};$('prev').onclick=()=>load(add(selected,-1));$('next').onclick=()=>load(add(selected,1));$('selected-day').onclick=()=>load(romeDay());$('retry').onclick=()=>load(selected);
if('serviceWorker' in navigator){
 const previousController=navigator.serviceWorker.controller;
 let reloading=false;
 navigator.serviceWorker.addEventListener('controllerchange',()=>{
  if(previousController&&!reloading&&navigator.onLine!==false){
   reloading=true;window.location.reload();
  }
 });
 navigator.serviceWorker.register('./sw.js',{updateViaCache:'none'}).then(reg=>reg.update()).catch(()=>{});
}
// Always start on today's Roman-calendar date, including restored PWA windows.
function openToday(){
 const now=romeDay();lastToday=now;
 if(loadingDay===now&&selected===now)return;
 return load(now);
}
function tick(){
 const now=romeDay();
 if(now!==lastToday&&!document.hidden)openToday();
}
function scheduleMidnight(){
 const now=new Date();
 const parts=new Intl.DateTimeFormat('it-IT',{timeZone:'Europe/Rome',hourCycle:'h23',hour:'2-digit',minute:'2-digit',second:'2-digit'}).formatToParts(now);
 const {hour,minute,second}=Object.fromEntries(parts.map(p=>[p.type,Number(p.value)]));
 const delay=(86400-hour*3600-minute*60-second)*1000-now.getMilliseconds();
 setTimeout(()=>{tick();scheduleMidnight();},Math.min(delay+50,3600000));
}
scheduleMidnight();
setInterval(tick,15000);
window.addEventListener('focus',tick);
document.addEventListener('visibilitychange',()=>{if(!document.hidden){if(onToday||romeDay()!==lastToday)openToday();else globalThis.DueLiturgicalTheme.apply(selected);}});
window.addEventListener('pageshow',e=>{if(e.persisted){if(onToday||romeDay()!==lastToday)openToday();else globalThis.DueLiturgicalTheme.apply(selected);}});
window.addEventListener('online',()=>{if(onToday&&!document.hidden)openToday();});
setInterval(()=>{if(onToday&&!document.hidden)openToday();},1800000);
openToday();


// Hide installation guidance in the installed app (iOS and other PWA browsers).
const installButton=$('install');
if(installButton){
const standaloneMode=window.matchMedia('(display-mode: standalone)');
let installedThisSession=false;
const isInstalled=()=>installedThisSession||standaloneMode.matches||navigator.standalone===true;
function syncInstallButton(){
 installButton.hidden=isInstalled();
 if(installButton.hidden)installPrompt=null;
}
syncInstallButton();
if(typeof standaloneMode.addEventListener==='function')standaloneMode.addEventListener('change',syncInstallButton);
else if(typeof standaloneMode.addListener==='function')standaloneMode.addListener(syncInstallButton);
window.addEventListener('pageshow',syncInstallButton);
document.addEventListener('visibilitychange',syncInstallButton);
window.addEventListener('appinstalled',()=>{installedThisSession=true;syncInstallButton();});
window.addEventListener('beforeinstallprompt',e=>{
 e.preventDefault();
 if(!isInstalled())installPrompt=e;
});
installButton.onclick=async()=>{
 if(isInstalled()){syncInstallButton();return;}
 if(installPrompt){
  const prompt=installPrompt;
  installPrompt=null;
  try{await prompt.prompt();}catch{if(!isInstalled())alert('Apri il menu del browser per installare l’app.');}
 }else alert('Su iPhone: Safari → Condividi → Aggiungi alla schermata Home. Su Android: Chrome → menu → Installa app.');
};
}
