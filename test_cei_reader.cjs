const test=require('node:test');
const assert=require('node:assert/strict');
const r=require('./site/cei_reader.js');
test('the selected date is the only allowed source',()=>{
 assert.equal(r.urlFor('2026-12-12'),'https://www.chiesacattolica.it/liturgia-del-giorno/?data-liturgia=20261212');
 assert.throws(()=>r.urlFor('2026-02-31'));
 assert.equal(r.dateMatches('Liturgia del giorno 12 Dicembre 2026','2026-12-12'),true);
 assert.equal(r.dateMatches('Liturgia del giorno 13 Dicembre 2026','2026-12-12'),false);
});
test('discontinuous and partial verse references: preserve original text, no neighboring verses',()=>{
 const rows=['Titolo di esempio','Dal libro di prova','Sir 48,1-4.','9-11 (NV) [gr. 48,1-4.9-11b]','Introduzione esatta, e primo periodo.','Ultimo periodo senza aggiunte.','Parola di Dio.','Testo estraneo.'];
 assert.deepEqual(r.parseRows(rows,'prima lettura','Sir 48,1-4.9-11'),{introduction:'Dal libro di prova',text:'Introduzione esatta, e primo periodo.\nUltimo periodo senza aggiunte.',closing:'Parola di Dio.'});
 assert.throws(()=>r.parseRows(rows,'prima lettura','Sir 48,1-11'));
});
test('liturgical incipit and final formula are from the source, not a reconstruction',()=>{
 const rows=['Titolo','Dal Vangelo secondo Matteo','Mt 17,10-13','Inizio liturgico originale: «Esempio».','Fine originale. Parola del Signore.'];
 assert.deepEqual(r.parseRows(rows,'vangelo','Mt 17,10-13'),{introduction:'Dal Vangelo secondo Matteo',text:'Inizio liturgico originale: «Esempio».\nFine originale.',closing:'Parola del Signore.'});
 assert.throws(()=>r.parseRows(rows.slice(0,-1),'vangelo','Mt 17,10-13'));
 assert.throws(()=>r.parseRows(rows,'vangelo','Mt 17,10-12'));
});
test('psalm retains the refrain and the source order',()=>{
 const rows=['Dal Sal 79 (80)','R. Ritornello di prova.','Prima strofa. R.','Ultima strofa. R.'];
 assert.deepEqual(r.parseRows(rows,'salmo responsoriale','Sal 79(80)'),{introduction:'Dal Sal 79 (80)',text:'R. Ritornello di prova.\nPrima strofa. R.\nUltima strofa. R.',closing:''});
});
