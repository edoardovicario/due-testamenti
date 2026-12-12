/* Read the actual CEI lectionary, never reconstruct a passage from Bible verses. */
(function(root){
'use strict';
const base='https://www.chiesacattolica.it/liturgia-del-giorno/';
const months='gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre'.split(' ');
const kinds=['prima lettura','seconda lettura','salmo responsoriale','vangelo'];
const bounds=[...kinds,'acclamazione al vangelo','sulle offerte','antifona alla comunione','dopo la comunione','colletta','antifona'];
const normalize=s=>String(s).trim().replace(/\s+/g,' ').toLowerCase();
const refKey=s=>normalize(s).replace(/[–—]/g,'-').replace(/:/g,',').replace(/\s/g,'');
const tidy=s=>s.replace(/[ \t\u00a0]+/g,' ').trim();
const unavailable=()=>new Error('Testo liturgico non verificabile');
function urlFor(day){
 if(!/^\d{4}-\d{2}-\d{2}$/.test(day))throw unavailable();
 const [y,m,d]=day.split('-').map(Number);
 const date=new Date(Date.UTC(y,m-1,d));
 if(date.getUTCFullYear()!==y||date.getUTCMonth()!==m-1||date.getUTCDate()!==d)throw unavailable();
 return base+'?data-liturgia='+day.replace(/-/g,'');
}
function dateMatches(title,day){
 urlFor(day);
 const [y,m,d]=day.split('-').map(Number);
 return new RegExp('\\b0?'+d+' '+months[m-1]+' '+y+'\\b','i').test(normalize(title));
}
function referenceMatches(source,reference,kind){
 let actual=source.trim().replace(/\s*\(NV\)\s*/gi,' ').replace(/\s*\[gr\.[^\]]+\]\s*/gi,' ').trim();
 if(kind==='salmo responsoriale')actual=actual.replace(/^Dal\s+/i,'');
 return refKey(actual)===refKey(reference);
}
function parseRows(rows,kind,reference){
 if(!kinds.includes(kind)||!reference)throw unavailable();
 rows=rows.map(tidy).filter(Boolean);
 const isPsalm=kind==='salmo responsoriale';
 const introAt=isPsalm?-1:rows.findIndex((s,i)=>i<8&&/^(Dal|Dalla|Dagli|Dalle|Da)\s/i.test(s));
 if(!isPsalm&&introAt<0)throw unavailable();
 let refAt=-1, refEnd=-1;
 const start=isPsalm?0:introAt+1;
 // Accept only the complete reference, including disjoint verses and letter suffixes.
 for(let i=start;i<Math.min(rows.length,start+(isPsalm?5:1));i++){
  for(let j=i;j<Math.min(rows.length,i+9);j++){
   if(referenceMatches(rows.slice(i,j+1).join(' '),reference,kind)){refAt=i;refEnd=j;}
  }
  if(refAt>=0)break;
 }
 if(refEnd<0)throw unavailable();
 const next=rows[refEnd+1]||'';
 if(/^(?:[.,;:–-]|\d|\(NV\)|\[gr\.)/i.test(next))throw unavailable();
 const introduction=isPsalm?rows.slice(refAt,refEnd+1).join(' '):rows[introAt];
 const bodyRows=rows.slice(refEnd+1);
 if(!bodyRows.length)throw unavailable();
 let text=bodyRows.join('\n'), closing='';
 if(!isPsalm){
  const pattern=kind==='vangelo'?/(?:^|\s)(Parola del Signore\.?)(?=\s|$)/i:/(?:^|\s)(Parola di Dio\.?)(?=\s|$)/i;
  const match=pattern.exec(text);
  if(!match)throw unavailable();
  closing=match[1]; text=text.slice(0,match.index).trim();
 }
 if(text.length<10||/\b(?:display subtitle|if di controllo|grandezza testo)\b/i.test(text))throw unavailable();
 return {introduction,text,closing};
}
function lines(fragment){
 let output='';
 const block=/^(?:P|DIV|SECTION|ARTICLE|H[1-6]|LI|UL|OL|BLOCKQUOTE|TABLE|TR|TD)$/;
 function walk(node){
  if(node.nodeType===3){output+=node.nodeValue.replace(/\s+/g,' ');return;}
  if(node.nodeType!==1&&node.nodeType!==11)return;
  const tag=node.tagName||'';
  if(/^(?:SCRIPT|STYLE|NOSCRIPT|TEMPLATE|BUTTON|INPUT|SVG|IFRAME|NAV|ASIDE)$/.test(tag)||node.hasAttribute?.('hidden')||node.getAttribute?.('aria-hidden')==='true')return;
  if(tag==='BR'){output+='\n';return;}
  if(block.test(tag))output+='\n';
  for(const child of node.childNodes)walk(child);
  if(block.test(tag))output+='\n';
 }
 walk(fragment);
 return output.split('\n').map(tidy).filter(Boolean);
}
function extract(doc,day,kind,reference){
 if(!dateMatches(doc.title,day))throw unavailable();
 const heads=[...doc.querySelectorAll('h1,h2,h3,h4,h5,h6')];
 const main=heads.findIndex(h=>normalize(h.textContent)==='messa del giorno');
 if(main<0)throw unavailable();
 const idx=heads.findIndex((h,i)=>i>main&&normalize(h.textContent)===kind);
 if(idx<0)throw unavailable();
 const end=heads.slice(idx+1).find(h=>bounds.includes(normalize(h.textContent)));
 if(!end)throw unavailable();
 const range=doc.createRange();range.setStartAfter(heads[idx]);range.setEndBefore(end);
 return parseRows(lines(range.cloneContents()),kind,reference);
}
const pending=new Map();
async function get(day,kind,reference){
 const url=urlFor(day);
 if(!pending.has(day)){
  const request=(async()=>{
   const response=await fetch(url,{mode:'cors',credentials:'omit',referrerPolicy:'no-referrer',cache:'no-store',redirect:'error',signal:typeof AbortSignal.timeout==='function'?AbortSignal.timeout(12000):undefined});
   if(!response.ok)throw unavailable();
   const html=await response.text();
   if(html.length>8_000_000)throw unavailable();
   return new DOMParser().parseFromString(html,'text/html');
  })();
  pending.set(day,request);
  request.catch(()=>{if(pending.get(day)===request)pending.delete(day);});
  if(pending.size>3)pending.delete(pending.keys().next().value);
 }
 return extract(await pending.get(day),day,kind,reference);
}
const api={urlFor,dateMatches,parseRows,extract,get};
if(typeof module!=='undefined'&&module.exports)module.exports=api;
else root.DueCeiReader=api;
})(typeof globalThis!=='undefined'?globalThis:this);
