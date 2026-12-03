
const $=x=>document.getElementById(x);
const showNote=text=>text.replace(/\\/g,'\\\\').replace(/\r\n?|\n/g,'\\n');
const readNote=()=>$('nota').value.replace(/\\([\\n])/g,(_,c)=>c==='n'?'\n':'\\');
const FILTERS=['todos','pendientes','difieren','coinciden','dudosos','ya no en la copia','blacklist','otros'];
const filterRequest=new URLSearchParams(location.search).get('filtro')||'pendientes';
// `blacklist` and `otros` are no longer separate categories: their cases are pending.
const requestedFilter=(filterRequest==='blacklist'||filterRequest==='otros')?'pendientes':filterRequest;
let reviewCases=[], removedCases=[], active=null, filter=FILTERS.includes(requestedFilter)?requestedFilter:'pendientes';
const BOOK=new URLSearchParams(location.search).get('libro')||'';
// A note's book, as in `review_home.unit_book`: `Nidd I 16|850` → `Nidd I`
const bookFor=id=>{if(id.startsWith('retirada:'))id=id.split(':').slice(2).join(':');const u=id.split('|')[0].trim();if(/^Dhātuk I\.(?:1[6-9]|2[0-6])$/.test(u))return 'Pp';const l=u.includes(' ')?u.slice(0,u.lastIndexOf(' ')):u;return ({'Thī':'Thig','It':'Iti','Sn':'Snp'})[l]||l};
if(BOOK){document.title=BOOK+' · '+document.title;const h=document.querySelector('header h1');if(h)h.textContent+=' · solo '+BOOK}
const esc=s=>String(s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
// An "inserts" note: the lemma anchors the addition after a VRI word, rather than recording variation.
const addedText=(c)=>{const m=/^__SIGLA__ inserts (.+?)( throughout)?$/.exec(c.nota);return m?m[1]+(m[2]?' (en todo el pasaje)':''):''};
const mark=(c)=>c.estado?`<span class="est ${c.estado}">${c.estado}</span>`:'';
function highlight(t,ws){let s=esc(t);for(const w of ws.filter(Boolean)){
  const p=esc(w).replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
  s=s.replace(new RegExp('(^|[^\\p{L}])('+p+')(?![\\p{L}])','giu'),'$1<mark>$2</mark>');}return s}
// Mark `ws` in `t`, ignoring apostrophes, quotes, punctuation and spaces, with ṅ = ṃ:
// notes use normalized readings; BJT copies retain their own notation
// (`titthaṃkaro`, `vutto’haṃ`, `sahavyatāyā”?ti`). Leading or trailing hyphens
// (`-ippassaddhā-`) waive the corresponding word-boundary requirement.
const IGNORED_CHARACTERS=new Set([...'’‘“”"\'?!.,;:–—-()[]{}* \n\t…0123456789']);
const isLetter=ch=>/\p{L}|\p{M}/u.test(ch||'');
function key(t){let k='';const idx=[];for(let i=0;i<t.length;i++){const ch=t[i];
  if(IGNORED_CHARACTERS.has(ch))continue;k+=ch.toLowerCase().replace('ṅ','ṃ').replace(/[âîûêô]/g,c=>({'â':'ā','î':'ī','û':'ū','ê':'e','ô':'o'}[c]));idx.push(i)}return [k,idx]}
function lev(a,b,max){const m=a.length,n=b.length;if(Math.abs(m-n)>max)return max+1;let prev=Array.from({length:n+1},(_,i)=>i);
  for(let i=1;i<=m;i++){const cur=[i];let lo=i;for(let j=1;j<=n;j++){const v=Math.min(prev[j]+1,cur[j-1]+1,prev[j-1]+(a[i-1]===b[j-1]?0:1));cur.push(v);if(v<lo)lo=v}
    if(lo>max)return max+1;prev=cur}return prev[n]}
function closest(k,kw){const max=Math.max(2,Math.ceil(kw.length*0.15));let best=null,bd=max+1;
  for(let L=kw.length-2;L<=kw.length+2;L++){if(L<3)continue;
    for(let j=0;j+L<=k.length;j++){if(Math.abs(k.charCodeAt(j)-kw.charCodeAt(0))>40&&lev(k[j],kw[0],0)>0&&false)continue;
      if(k[j]!==kw[0]&&k[j+1]!==kw[0]&&k[j]!==kw[1])continue;
      const d=lev(k.slice(j,j+L),kw,max);if(d<bd){bd=d;best=[j,j+L]}}}
  return bd<=max?best:null}
function markLoose(t,ws){
  const [k,idx]=key(t), spans=[];
  for(const w0 of ws.filter(Boolean)){
    const start=!w0.startsWith('-'), end=!w0.endsWith('-');
    const [kw]=key(w0); if(!kw)continue;
    const before=spans.length;
    for(let j=k.indexOf(kw);j>=0;j=k.indexOf(kw,j+1)){
      const a=idx[j], b=idx[j+kw.length-1]+1;
      if((!start||a===0||!isLetter(t[a-1]))&&(!end||b===t.length||!isLetter(t[b])))spans.push([a,b]);
    }
    // The reading is not on the page as is (the copy keeps GRETIL's erratum, e.g. in braces,
    // where the note carries the corrected form): mark the closest stretch, at most a few letters away.
    if(spans.length===before&&kw.length>=5){const best=closest(k,kw);if(best){spans.push([idx[best[0]],idx[best[1]-1]+1]);}}
  }
  spans.sort((x,y)=>x[0]-y[0]);
  let out='',p=0;
  for(const [a,b] of spans){if(a<p)continue;out+=esc(t.slice(p,a))+'<mark>'+esc(t.slice(a,b))+'</mark>';p=b}
  // Render apparatus calls `{1}` and `{*}` as superscripts.
  return (out+esc(t.slice(p))).replace(/\{(\d+|\*)\}/g,'<sup class="llam">$1</sup>');
}
// Service indices count Unicode characters, including those occupying two JS code units.
function markSpans(t,spans){
  const letters=Array.from(t);let out='',p=0;
  for(const [a,b] of spans){if(a<p||b<=a||b>letters.length)continue;out+=esc(letters.slice(p,a).join(''))+'<mark>'+esc(letters.slice(a,b).join(''))+'</mark>';p=b}
  return (out+esc(letters.slice(p).join(''))).replace(/\{(\d+|\*)\}/g,'<sup class="llam">$1</sup>');
}
// Jorge, 2026-11-21: «subraye con rojo lo corregido. Así no cometo el error de tocarlo».
// `spans[i]` = [[start, end, origin]] in block i's text as shown (calls as their digit).
function underlineCorrected(spans){
  spans.forEach((list,i)=>{
    const p=document.querySelector(`#cuerpo-bjt p[data-i="${i}"]`);
    if(!p||!list.length)return;
    for(const [a,b,origin] of list.slice().sort((x,y)=>y[0]-x[0])){
      const walker=document.createTreeWalker(p,NodeFilter.SHOW_TEXT);let pos=0,node;const parts=[];
      while((node=walker.nextNode())){const len=node.nodeValue.length,s0=Math.max(a,pos),e0=Math.min(b,pos+len);
        if(s0<e0)parts.push([node,s0-pos,e0-pos]);pos+=len;if(pos>=b)break}
      for(const [n,x,y] of parts.reverse()){
        const r=document.createRange();r.setStart(n,x);r.setEnd(n,y);
        const u=document.createElement('span');u.className='corregido-pts';
        u.title='ya corregido en nuestra capa de GRETIL'+(origin?': '+origin:'')+' — no tocar';
        r.surroundContents(u)}
    }
  })
}
// "Otros" now also counts as pending.
// Jorge, 2026-11-03: blacklist cases, "otros", and Geiger explanations
// return to pending for inspection; saved decisions remain unchanged.
// Jorge, 2026-11-06: a blacklisted reading removed from XML and absent from the current copy
// does not return to pending: the edition copy changed and nothing remains to inspect.
const category=c=>c.ya_no_esta?'ya no en la copia':({'coincide':'coinciden','difiere':'difieren','dudoso':'dudosos'}[c.estado]||'pendientes');
const isPending=c=>category(c)==='pendientes';
const visibleCases=()=>reviewCases.concat(removedCases).filter(c=>filter==='todos'||category(c)===filter);
function where(d){
  // Express note data in words, without XML keys (Jorge, 2026-10-27: "how is a
  // human supposed to find this clear?").
  const pageReference=(ed,v)=>{const [t,p]=String(v||'').split('.');return p?`${ed}: tomo ${t}, página ${p}`:''};
  const names={Be:'la VRI',Ce:'la cingalesa',Ee:'la PTS',Se:'la tailandesa',Ms:'la Mahāsaṅgīti'};
  const who=v=>String(v||'').split(/\s+/).filter(Boolean).map(x=>x.endsWith('-vl')?'el aparato de '+(names[x.slice(0,-3)]||x):(names[x]||x));
  const tripleAgreement=who(d.agree3),doubleAgreement=who(d.agree2||d.proved);
  if(d.archivada)return [pageReference('__EDICION__',d.ce),'decisión de una nota retirada del XML'].filter(Boolean).join(' · ');
  const q=Number(d.q);
  return [pageReference('__EDICION__',d.ce),pageReference('VRI',d.be),
    isNaN(q)?'':`fiabilidad de la nota: ${String(q).replace('.',',')} sobre 1`,
    tripleAgreement.length?`concordancia triple para ${tripleAgreement.join(' y ')} (las tres rutas lo reconstruyen en su página)`:'',
    doubleAgreement.length?`concordancia doble para ${doubleAgreement.join(' y ')} (dos de las rutas)`:'',
    (tripleAgreement.length||doubleAgreement.length)?'':'sin concordancia doble ni triple'
  ].filter(Boolean).join(' · ');
}
function renderReadings(ls){
  if(!(ls||[]).length)return '';
  const text=x=>!x.disponible?'—':(x.lectura||(x.clase==='silencio'?'omite':(x.clase==='base'?'':'(sin lectura)')));
  const row=x=>`<tr><td class="sigla">${esc(x.sigla)}${x.aparato?' <span class="cuenta">aparato</span>':''}</td><td>${esc(text(x))}</td><td class="cuenta">${x.igual?'= VRI':esc(x.clase==='base'?'':x.clase)}</td></tr>`;
  return `<div class="ap lect"><b>Lecturas de la nota</b> <span class="cuenta">la nota solo registra las que difieren; las demás leen como la VRI</span>
   <table>${ls.map(row).join('')}</table></div>`;
}
function renderAttestation(a){
  if(!a||a.error||!(a.lema||[]).length)return '';
  const cell=x=>x[1]?`${x[0]} pág. · ${x[1]} veces`:'—';
  const row=(who,f)=>`<tr><td>${who}</td><td><b>${esc(f.palabra)}</b></td><td>${cell(f.cuentas.vri)}</td><td>${cell(f.cuentas.se)}</td><td>${cell(f.cuentas.bjt)}</td><td>${cell(f.cuentas.pts)}</td><td><b>${fmt(f.sin_pts)}</b></td><td>${fmt(f.total)}</td></tr>`;
  const fmt=n=>n<1000?String(n):new Intl.NumberFormat('es',{notation:'compact',maximumSignificantDigits:3}).format(n);
  return `<div class="ap atest"><b>Atestiguación de cada palabra</b> (1 = no aparece; más alto = más páginas)
   <table><tr><th></th><th>palabra</th><th>VRI</th><th>tailandesa</th><th>cingalesa</th><th>PTS</th><th>sin la PTS</th><th>con la PTS</th></tr>
   ${a.lema.map(f=>row('VRI',f)).join('')}${(a.lectura||[]).map(f=>row('__SIGLA__',f)).join('')}</table></div>`;
}
function render(){
  const v=visibleCases();
  $('lista').innerHTML=`<div class="filtro"><select id="fil" aria-label="Estado de revisión">
     ${FILTERS.map(f=>`<option value="${f}"${f===filter?' selected':''}>${f} (${reviewCases.concat(removedCases).filter(c=>f==='todos'||category(c)===f).length})</option>`).join('')}
    </select><span class="cuenta">${v.length} en la vista</span></div>`+
   v.map(c=>c.archivada?`<div class="caso${c.id===active?' act':''}" data-id="${esc(c.id)}"><b>${esc(c.nota||c.lectura||c.id)}</b>${mark(c)||'<span class="est">pendiente</span>'}${c.ya_no_esta?'<span class="est fuera" title="la copia actual de la edición ya no trae esta lectura en su página: no vuelve a pendientes">ya no en la copia</span>':''}<div class="cuenta">${esc(c.unidad)} · retirada del XML</div></div>`:`<div class="caso${c.id===active?' act':''}" data-id="${esc(c.id)}">
    <b>${esc(addedText(c)?'__SIGLA__ añade '+addedText(c):(c.ver||c.nota))}</b>${mark(c)}${c.por_igual?'<span class="est fuera" title="respondida por igual desde otro caso: no se miró en su página">por igual</span>':''}${(c.por_capa||[]).length?`<span class="est fuera" title="la lectura es tu corrección de la capa del BJT en esta página (${esc(c.por_capa.join(', '))}): ya se miró en el escaneo; la página muestra la copia sin la capa">por capa</span>`:''}${(c.por_llave||[]).length?`<span class="est fuera" title="la lectura trae una palabra que la PTS pone entre llaves (${esc(c.por_llave.join(', '))}): es corrección de la propia PTS y no se cuestiona">por llave</span>`:''}${c.por_forma?'<span class="est fuera" title="respondida como otra nota con el mismo lema y la misma lectura: no se miró en su página">por forma</span>':''}${c.por_throughout?'<span class="est fuera" title="respondida cuando era una nota throughout: no se miró en su página">por throughout</span>':''}${c.por_jackson?'<span class="est fuera" title="respondida por el cruce con Jackson: no se miró en el escaneo">por Jackson</span>':''}${c.por_ocr?`<span class="est fuera" title="respondida «coincide» por la corrección automática (${esc(c.por_ocr)}): el OCR leyó en el escaneo la misma lectura que la copia; no la miró una persona">por ${esc(c.por_ocr)}</span>`:''}${c.por_precedente?`<span class="est fuera" title="respondida por precedente: tus respuestas a mano al mismo cambio en el mismo libro fueron todas iguales (${esc(c.por_precedente)}); no se miró en el escaneo">por precedente</span>`:''}${c.por_criterio?'<span class="est fuera" title="respondida por el criterio (a) de Cone: las otras cuatro ediciones unánimes, forma imposible a una letra; no se miró en el escaneo">criterio (a)</span>':''}${c.fuera?'<span class="est fuera" title="respondida antes de que un filtro la apartara">fuera del filtro</span>':''}${c.geiger?'<span class="est fuera" title="la lectura se explica por las reglas fonéticas de Geiger; la respuesta de revisión determina su estado">por Geiger</span>':''}${c.snp?'<span class="est fuera" title="todas las palabras de la lectura están en el Sutta Nipāta ya revisado (BJT o PTS); la respuesta de revisión determina su estado">por Sutta Nipāta</span>':''}${c.optativo?'<span class="est fuera" title="la PTS lee un optativo en -ya o -yā donde la VRI tiene -yya">optativo</span>':''}
    <div class="cuenta">${esc(c.unidad)} · nota ${esc(c.n)}${c.de?` (aparición ${c.aparicion}/${c.de})`:''} · __EDICION__ ${esc(c.de?String(c.ce).split('.')[0]+'.'+c.bjt_pagina:c.ce)} · ${addedText(c)?'después de':'lema'} ${esc(c.lema)}</div></div>`).join('');
  $('fil').onchange=e=>{filter=(e.target.value==='blacklist'||e.target.value==='otros')?'pendientes':e.target.value;render()};
  $('lista').onclick=ev=>{const d=ev.target.closest('.caso'); if(d)openCase(d.dataset.id)};
  const allCases=reviewCases.concat(removedCases), decidedCount=allCases.filter(c=>!isPending(c)).length, pending=allCases.filter(isPending).length, total=decidedCount+pending;
  const geiger=allCases.filter(c=>isPending(c)&&c.geiger).length, snp=allCases.filter(c=>isPending(c)&&c.snp&&!c.geiger).length;
  $('prog').style.width=(100*decidedCount/Math.max(1,total))+'%';
  $('cuenta').textContent=`${decidedCount} de ${total} decididos · quedan ${pending}`+(geiger?` · de ellos, ${geiger} por Geiger`:'')+(snp?` · ${snp} por Sutta Nipāta`:'');
  $('cuenta').title=`${omitted} omitidas (con entrada en los diccionarios, «omits» o «inserts …pe…») · ${reviewCases.filter(c=>c.fuera).length} respondidas que el filtro apartó, se muestran igual`+(excluded?` · ${excluded} blacklist pasada${excluded===1?'':'s'} a pendientes`:'');
  markActive();
}
// Change only highlighting: rebuilding thousands of list entries at every step is noticeably slow.
function markActive(){
  document.querySelectorAll('.caso.act').forEach(x=>x.classList.remove('act'));
  const a=[...document.querySelectorAll('.caso')].find(x=>x.dataset.id===active);
  if(a){a.classList.add('act');a.scrollIntoView({block:'nearest'})}
}
let omitted=0, excluded=0, signature=null, answerHistory=[], historyLoaded=false, busyFlag=false, requestNumber=0, rounds=0;
// History is saved per page and book within this tab.
const historyKey='revision-atras:__RUTA__:'+BOOK;
function saveHistory(){try{sessionStorage.setItem(historyKey,JSON.stringify(answerHistory))}catch(e){}}
function rememberAnswer(id){if(answerHistory.at(-1)!==id)answerHistory.push(id);answerHistory=answerHistory.slice(-200);saveHistory()}
function initializeHistory(){
  if(historyLoaded)return;
  historyLoaded=true;
  let saved=null;
  try{saved=JSON.parse(sessionStorage.getItem(historyKey))}catch(e){}
  if(Array.isArray(saved))answerHistory=saved.filter(id=>typeof id==='string').slice(-200);
  else answerHistory=reviewCases.concat(removedCases).filter(c=>c.estado&&c.fecha&&!c.por_ocr&&!c.por_igual&&!c.por_forma&&!c.por_throughout&&!c.por_jackson&&!c.por_criterio&&!c.por_precedente)
    .sort((a,b)=>a.fecha.localeCompare(b.fecha)).map(c=>c.id).slice(-200);
}
// ── Notifications: top banner for essential notices, plus the status line.
function notice(t,info){if(!t){$('aviso').hidden=true;return}
  $('aviso-t').textContent=t;$('aviso').className=info?'info':'';$('aviso').hidden=false}
$('aviso-x').onclick=()=>notice('');
function setStatus(t,kind){$('msg').textContent=t||'';$('msg').className=kind||'';$('msg').title=t||''}
// Every service request reports failure (previously the page silently stopped advancing).
async function api(url,bodyText){
  let r,d=null;
  try{r=await fetch(url,bodyText?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(bodyText)}:{})}
  catch(e){throw new Error('no hay conexión con el servicio (¿está corriendo revisa-pts?)')}
  try{d=await r.json()}catch(e){}
  if(r.status===503)throw new Error('el servicio está arrancando: prueba otra vez en unos segundos');
  if(d&&d.error){const e=new Error(d.error);e.perdido=!!d.perdido;throw e}
  if(!r.ok||!d)throw new Error('el servicio respondió con un error (HTTP '+r.status+')');
  return d;
}
function setBusy(yes){if(yes)notice('');busyFlag=yes;document.querySelectorAll('#acciones button').forEach(b=>b.disabled=yes);document.querySelectorAll('#acciones [data-ocr]').forEach(b=>b.disabled=yes||!!current?.sin_respaldo_visual);const f=$('fuente');if(f)f.disabled=yes||!current}
async function reloadList(){
  const d=await api('/api/__RUTA__/lista');
  const changeItem=signature!==null&&d.firma!==signature;
  // `?libro=Vv`: notes from this book only (homepage links one book to one review).
  reviewCases=BOOK?d.casos.filter(c=>bookFor(c.id)===BOOK):d.casos;
  removedCases=(d.retiradas||[]).filter(c=>!BOOK||bookFor(c.id)===BOOK);
  initializeHistory();
  omitted=d.omitidas;excluded=removedCases.filter(c=>c.estado==='blacklist'&&!c.ya_no_esta).length;signature=d.firma;
  return changeItem;
}
// The item following `id` in the view, using list order before reloading.
function nextCase(oldItems,id){
  const i=oldItems.findIndex(c=>c.id===id), v=visibleCases();
  return oldItems.slice(i+1).map(c=>reviewCases.find(x=>x.id===c.id)).find(c=>c&&v.includes(c))
    ||v.find(isPending)||v.find(c=>!c.estado)||v[0];
}
// The open case changed after XML regeneration: refresh the list and advance.
// If the same note remains (same unit, text and occurrence, uniquely), return
// using its new id; otherwise advance. Never answer automatically here.
async function lost(oldItems,id){
  const before=oldItems.find(c=>c.id===id);
  try{await reloadList()}catch(e){notice('no se pudo recargar la lista: '+e.message);return}
  render();
  const equalForms=before?reviewCases.concat(removedCases).filter(c=>c.unidad===before.unidad&&c.nota===before.nota&&(c.aparicion||0)===(before.aparicion||0)):[];
  if(equalForms.length===1){
    notice(equalForms[0].id===id?'el XML cambió (se regeneró): la lista se ha recargado; la nota que tenías abierta sigue igual, ya puedes responderla.'
      :`el XML cambió (se regeneró): la lista se ha recargado; la nota que tenías abierta es ahora ${equalForms[0].unidad} nota ${equalForms[0].n}. No se respondió nada.`,true);
    return openCase(equalForms[0].id);
  }
  notice('el XML cambió (se regeneró) y la nota que tenías abierta ya no está igual: la lista se ha recargado y se abre la siguiente. No se respondió nada.',true);
  const s=nextCase(oldItems,id); if(s)await openCase(s.id); else $('panel').innerHTML='<p class="cuenta">no queda ningún caso en la vista</p>';
}
async function load(){$('lista').innerHTML='<p class="cuenta" style="padding:8px">cargando la lista… (la primera vez, tras reiniciar el servicio, puede tardar medio minuto)</p>';
  try{await reloadList()}catch(e){$('lista').innerHTML='<p class="cuenta" style="padding:8px;color:var(--rojo)">'+esc(e.message)+' — <a href="">volver a intentar</a></p>';return}
  active=(visibleCases().find(isPending)||visibleCases()[0]||{}).id; render(); if(active) openCase(active);}
function hasUnsavedChanges(){return editing&&[...document.querySelectorAll('#cuerpo-bjt textarea.ed')].some(t=>t.classList.contains('cambiada'))}
async function openCase(id){
  if(hasUnsavedChanges()&&!confirm('La hoja tiene cambios sin guardar. ¿Descartarlos?'))return;
  editing=false; active=id; markActive(); $('bl').hidden=true;
  const requestId=++requestNumber;
  current=null;
  const archived=id.startsWith('retirada:');
  document.querySelectorAll('#acciones [data-e], #bl-abre, #ed-abre').forEach(b=>b.hidden=false);
  document.querySelectorAll('#acciones [data-ocr]').forEach(b=>b.hidden=archived);
  $('nota').hidden=false;
  $('fuente').hidden=true;
  $('panel').classList.add('cargando');
  let d;
  try{d=await api('/api/__RUTA__/caso?id='+encodeURIComponent(id))}
  catch(e){if(requestId!==requestNumber)return; $('panel').classList.remove('cargando');
    if(e.perdido)return lost(reviewCases.concat(removedCases),id);
    setStatus('',''); notice('no se pudo abrir el caso: '+e.message); return}
  if(requestId!==requestNumber)return;           // another request superseded this one: do not render it
  $('panel').classList.remove('cargando');
  const inList=reviewCases.find(c=>c.id===id);
  if(signature!==null&&d.firma!==signature||inList&&inList.nota!==d.nota){
    if(++rounds>2){rounds=0;notice('el XML está cambiando ahora mismo (¿una regeneración en marcha?): espera a que termine y recarga la página.');return}
    return lost(reviewCases.concat(removedCases),id);}
  rounds=0; current=d;
  $('fuente').hidden=!d.sin_respaldo_visual;
  if(d.sin_respaldo_visual)notice('Sin escaneo compatible: puedes responder escribiendo la fuente autorizada de la corrección.');
  const r=d.respuesta||{};
  const lemmas=d.lema.split(' … ');
  const searchText=(d.lectura?[d.lectura]:[]).concat(d.lectura?[]:lemmas);
  const e=d.escaneo, context=d.contexto_paginas||[];
  const images=[...context.filter(x=>x.anterior).map(x=>x.escaneo),e,...context.filter(x=>!x.anterior).map(x=>x.escaneo)].filter(Boolean);
  const fragment=x=>x.marcas_correccion?markSpans(x.texto,x.marcas_correccion):x.marcas_lectura?markSpans(x.texto,x.marcas_lectura):markLoose(x.texto,markWords);
  const adjacentPage=x=>`<section class="bloque"><h3>${x.anterior?'Comienzo':'Continuación'} de la lectura · __EDICION__ p. ${esc(x.pagina)}</h3><p class="cuenta">La palabra está partida entre dos páginas; este fragmento es de consulta.</p>${x.entradas.map(e=>`<p class="b ${esc(e.tipo)}">${fragment(e)}</p>`).join('')}</section>`;
  // if the reading spans paragraphs, mark each word separately
  const wholePages=(d.entradas_bjt||[]).some(x=>markLoose(x.texto,searchText).includes('<mark>'));
  const markWords=wholePages?searchText:searchText.flatMap(w=>w.split(/\s+/));
  const change=(d.hoja||{}).pts?{}:Object.fromEntries(((d.hoja||{}).cambios||[]).map(x=>[x.seq,x.libro]));
  const bjt=(d.entradas_bjt||[]).map((x,i)=>`<p class="b ${esc(x.tipo)}${i in change?' corregida':''}" data-i="${i}">${fragment(x)}${i in change?'<span class="libro">corregida: '+markLoose(change[i],markWords)+'</span>':''}</p>`).join('')
    ||'<p><i>no está la página en la copia</i></p>';
  $('panel').innerHTML=`<div class="caso-grid">
   <div class="texto">
    <p class="tit">${esc(d.unidad)} · ${d.archivada?'nota histórica':'nota'} ${esc(d.n)}${d.de?` · <span class="apar">aparición ${d.aparicion} de ${d.de}</span>`:''}</p>
    ${d.archivada?`<p class="donde">Nota retirada del XML. Puedes revisar el escaneo, editar la página y enmendar la decisión. Al cambiar la decisión se retira su exclusión local de blacklist, salvo que otra respuesta la conserve. <button id="reabre-blacklist">Volver a pendientes</button></p>`:''}
    ${d.de?`<p class="donde">Nota «throughout»: cada aparición del lema en la VRI se responde por separado. ${d.propia?'Esta es la de la propia nota (página que cita el XML).':(d.apoyo==='marca'?'Página __DEL__ según la marca de página que la VRI pone antes de esta aparición; el XML no la cita.':`Página __DEL__ elegida por el contexto de la VRI (${d.apoyo} palabras en común); el XML no la cita.`)} Marcada en rojo la que corresponde a esta aparición${d.esta?'':' — no se encontró'}. La blacklist, si se usa, vale para la nota entera.</p>`:''}
    <p class="donde">${where(d)}</p>
    <div class="nota-xml">${addedText(d)
      ?'después de <i>'+esc(d.lema)+'</i>, __SIGLA__ añade <b>'+esc(addedText(d))+'</b> <span class="cuenta">(en el XML: «'+esc(d.nota)+'»)</span>'
      :(d.nota.includes('] ')?'':'<i>'+esc(d.lema)+'</i>] ')+esc(d.ver||d.nota)}</div>
    ${d.lectura_no_localizada?(d.archivada?`<p class="ap"><b>La copia actual ya no trae la lectura «${esc(d.lectura)}»</b> en esta página (tampoco en las vecinas, ni partida entre dos), y ninguna capa nuestra la explica: si estaba cuando la respondiste, la cambió la propia edición al actualizar nuestra copia. Por eso no se marca nada, la nota ya no está en el XML y el caso no cuenta como pendiente. El escaneo sigue a mano para comprobarlo.</p>`:`<p class="ap">La lectura «${esc(d.lectura)}» no se ha localizado en la copia mostrada. Comprueba la referencia en el escaneo.</p>`):''}
    ${d.lectura_corregida?`<p class="ap">La lectura histórica «${esc(d.lectura_corregida.original)}» ya fue corregida en la copia a «${esc(d.lectura_corregida.actual)}». Se marca esa corrección en su posición original.</p><details class="ap"><summary>Fuente de la corrección aplicada</summary><p>${esc(d.lectura_corregida.origen)}</p><p>${esc(d.lectura_corregida.aprobada_por)}</p></details>`:''}
    ${(r.historial||[]).length?`<details class="ap"><summary>Historial de decisiones (${r.historial.length})</summary><ul>${r.historial.map(x=>`<li>${esc(x.fecha||'sin fecha')} · ${esc(x.estado||'pendiente')}${x.fuente?' · fuente: '+esc(x.fuente):''}${x.nota?' · '+esc(x.nota):''}</li>`).join('')}</ul></details>`:''}
    ${d.jackson?renderJackson(d.jackson):''}
    ${d.geiger?renderGeiger(d.geiger):''}
    ${renderReadings(d.lecturas)}
    ${renderAttestation(d.atestiguacion)}
    ${context.filter(x=>x.anterior).map(adjacentPage).join('')}
    <section class="bloque"><h3>__SIGLA__ · __EDICION__ <span>${esc(d.bjt_archivo)}, p. ${esc(d.bjt_pagina)} — la página de nuestra copia${d.pagina_citada?` · <b style="color:#c66a00">la nota del XML cita la p. ${esc(d.pagina_citada)}, pero la lectura está en esta</b>`:''}; marcado: ${esc(d.lectura_corregida?d.lectura_corregida.actual+' (corrección aplicada)':searchText.join(', '))}${(d.hoja||{}).fecha?` · <b style="color:var(--verde)">hoja corregida (${d.hoja.cambios.length} ${d.hoja.pts?'cambio':'entrada'}${d.hoja.cambios.length===1?'':'s'}, ${esc(d.hoja.fecha)})</b>`:''}</span></h3>
      <div class="hoja-barra" id="ed-barra" hidden><span style="flex:1"><b>Editando la página</b> · <span id="ed-pista">cada recuadro es una entrada; las <code>{1}</code> son las llamadas del aparato</span></span>
        <button id="ed-guarda" class="coincide">guardar (Ctrl+Enter)</button><button id="ed-cancela">cancelar (Esc)</button></div>
      <div class="cuerpo" id="cuerpo-bjt">${bjt}</div>
      ${(d.hoja||{}).pts&&(d.hoja.cambios||[]).length?'<div class="ap hoja-pts"><b>La hoja corregida (revision-pts/hojas.json)</b><ul>'+d.hoja.cambios.map(x=>'<li><s>'+esc(x.copia)+'</s> → <b>'+esc(x.libro)+'</b></li>').join('')+'</ul></div>':''}
      ${(d.aparato_bjt||[]).length?'<div class="ap"><b>Aparato de la página</b><ul>'+d.aparato_bjt.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul></div>':''}</section>
    ${context.filter(x=>!x.anterior).map(adjacentPage).join('')}
   </div>
   <div class="escaneos">
    ${images.length?images.map((e,i)=>`<div class="escaneo">
      <div class="et"><b>__EDICION__</b> · ${esc(e.cita)} · zoom <span class="zpct">100 %</span>
        <button data-z="-1" title="alejar">−</button><button data-z="1" title="acercar">+</button>
        <button data-ajusta title="ajustar a lo ancho">ajustar</button>
        <span class="pista">Ctrl+rueda o doble clic para acercar · arrastra para moverte</span></div>
      <div class="marco" id="marco-${i}"><img src="${e.url}" alt="${esc(e.cita)}"></div></div>`).join(''):'<p class="cuenta">sin escaneo</p>'}
   </div>
  </div>`;
  $('nota').value=showNote(r.nota||'');
  $('fuente').value=r.fuente||'';
  if($('reabre-blacklist'))$('reabre-blacklist').onclick=()=>save('');
  setStatus(r.estado?'respondido antes: '+r.estado+(r.por_ocr?' por '+r.por_ocr+' (leyó «'+(r.ocr_leido||'')+'»)':'')+(r.fecha?' ('+r.fecha.replace('T',' ')+')':''):'');
  document.querySelectorAll('#acciones [data-e]').forEach(b=>b.classList.toggle('elegido',b.dataset.e===r.estado));
  underlineCorrected(d.corregido_pts||[]);
  if(d.esta){const p=document.querySelector(`#cuerpo-bjt p[data-i="${d.esta.entrada}"]`);
    const m=p&&p.querySelectorAll('mark')[d.esta.n]; if(m)m.classList.add('esta');}
  for(const id of ['cuerpo-bjt']){const textBox=$(id),m=textBox&&(textBox.querySelector('mark.esta')||textBox.querySelector('mark'));
    if(m)textBox.scrollTop=m.offsetTop-textBox.offsetTop-textBox.clientHeight/3;}
  prepareZoom();
  setBusy(false);
}
// ── Scan viewer: zoom relative to frame width; drag to pan.
function renderFrame(m){
  const i=m.querySelector('img'); if(!i) return;
  const z=m._z||1;
  i.style.width=(m.clientWidth*z)+'px';
  const p=m.closest('.escaneo').querySelector('.zpct');
  if(p)p.textContent=Math.round(z*100)+' %';
}
function adjustFrame(m){m._z=1;renderFrame(m);m.scrollLeft=0;m.scrollTop=0}
function zoomFrame(m,f,cx,cy){
  const r=m.getBoundingClientRect();cx=cx??r.width/2;cy=cy??r.height/2;
  const ax=(m.scrollLeft+cx)/(m.scrollWidth||1),ay=(m.scrollTop+cy)/(m.scrollHeight||1);
  m._z=Math.min(6,Math.max(1,(m._z||1)*f));renderFrame(m);
  m.scrollLeft=ax*m.scrollWidth-cx;m.scrollTop=ay*m.scrollHeight-cy;
}
function prepareZoom(){
  document.querySelectorAll('.escaneo').forEach(box=>{
    const m=box.querySelector('.marco'); if(!m) return;
    m._z=1; const i=m.querySelector('img');
    i.onload=()=>renderFrame(m); renderFrame(m);
    box.querySelectorAll('[data-z]').forEach(b=>b.onclick=()=>zoomFrame(m, +b.dataset.z>0?1.25:1/1.25));
    const adjustment=box.querySelector('[data-ajusta]'); if(adjustment)adjustment.onclick=()=>adjustFrame(m);
    m.addEventListener('wheel',ev=>{if(!ev.ctrlKey)return;ev.preventDefault();
      const r=m.getBoundingClientRect();
      zoomFrame(m, ev.deltaY<0?1.15:1/1.15, ev.clientX-r.left, ev.clientY-r.top)},{passive:false});
    m.addEventListener('dblclick',ev=>{const r=m.getBoundingClientRect();
      zoomFrame(m,1.6,ev.clientX-r.left,ev.clientY-r.top)});
    let p=null;
    m.addEventListener('mousedown',ev=>{p={x:ev.clientX,y:ev.clientY,l:m.scrollLeft,t:m.scrollTop};
      m.classList.add('arrastra');ev.preventDefault()});
    window.addEventListener('mousemove',ev=>{if(!p)return;
      m.scrollLeft=p.l-(ev.clientX-p.x);m.scrollTop=p.t-(ev.clientY-p.y)});
    window.addEventListener('mouseup',()=>{p=null;m.classList.remove('arrastra')});
  });
}
// Jackson cross-reference (Saṃyutta IV): GRETIL text, Jackson print and Eᵉ apparatus reports.
const JACKSON_CLASS={anota:'Jackson cambia el texto y anota que Eᵉ imprime la forma de GRETIL: la copia es fiel a Feer',
  igual:'Jackson imprime lo mismo que GRETIL',
  sin_nota:'Jackson cambia el texto <b>sin anotar Eᵉ</b>: o la copia está mal, o Feer tenía una errata que Jackson corrigió en silencio. Lo decide el escaneo.',
  aparte:'el cruce no se usó'};
// Geiger rules explaining the reading, with each section opening from Jorge's OCR.
function renderGeiger(g){
  return `<div class="ap geiger"><b>Geiger, <i>A Pāli Grammar</i></b> · la lectura se explica con ${g.cambios} cambio${g.cambios===1?'':'s'} de sus reglas fonéticas, cada una en su contexto (o variantes fonéticas del DPD): no cuenta como pendiente y la nota sigue en el XML. <span class="cuenta">Las reglas también explican muchas erratas: no dicen que el libro lo imprima.</span>
   <ul>${g.citas.map(c=>`<li><b>${esc(c.regla)}</b>${c.regla==='variante fonética del DPD'?' — el DPD da las dos formas como variantes fonéticas, en la misma flexión':''}${c.parrafos.map(p=>`<blockquote>${p.texto?esc(p.texto):`§ ${p.n}: no se encontró en el OCR`}</blockquote>`).join('')}</li>`).join('')}</ul></div>`;
}
function renderJackson(j){
  return `<div class="ap jackson"><b>Jackson (2014)</b> · ${JACKSON_CLASS[j.clase]||''}${j.motivo?' — '+esc(j.motivo):''}
   <ul><li>GRETIL, p. ${esc(j.pagina)}: <b>${esc(j.gretil)||'—'}</b></li>
   <li>Jackson: <b>${esc(j.jackson)||'—'}</b>${j.jackson?' <button id="usa-jackson" title="poner la forma de Jackson en la nota de la respuesta">usar en la nota</button>':''}</li>
   ${j.nota_jackson?'<li>su nota sobre Eᵉ: '+esc(j.nota_jackson)+'</li>':''}</ul></div>`;
}
document.addEventListener('click',ev=>{if(ev.target.id==='usa-jackson'&&current&&current.jackson){
  $('nota').value=showNote('el libro imprime: '+current.jackson.jackson+' (forma de Jackson)');$('nota').focus()}});
function confirmationText(state,d,note,source){
  const names={coincide:'Valida',difiere:'Difiere',dudoso:'Dudoso',blacklist:'Blacklist'};
  const meaning={coincide:'La nota coincide con lo que imprime la edición.',difiere:'La nota no coincide con lo que imprime la edición.',dudoso:'La revisión queda sin resolver.'};
  const parts=[`¿Guardar «${names[state]}»?`,meaning[state],
    `Caso: ${d.unidad||d.id}${d.n?' · nota '+d.n:''}`,
    `Edición: __EDICION__${d.bjt_archivo?' · '+d.bjt_archivo:''}${d.bjt_pagina?' · página '+d.bjt_pagina:''}`,
    `Nota del texto: ${d.ver||d.nota||'—'}`];
  if(d.contexto_paginas?.length)parts.push('Continuación visible en página(s): '+d.contexto_paginas.map(p=>p.pagina).join(', '));
  if(d.lectura_corregida)parts.push(`Corrección ya aplicada en la copia: ${d.lectura_corregida.original} → ${d.lectura_corregida.actual}`);
  if(d.lema)parts.push(`Lema: ${d.lema}`);
  if(d.pagina_citada)parts.push(`La nota cita la página ${d.pagina_citada}; se está mostrando la ${d.bjt_pagina}.`);
  if(d.respuesta?.estado)parts.push(`Respuesta anterior: ${names[d.respuesta.estado]||d.respuesta.estado}. Se sustituirá.`);
  parts.push(`Tu nota: ${note.trim()||'(sin nota)'}`);
  if(source)parts.push(`Fuente: ${source}`);
  if(d.archivada&&d.respuesta?.estado==='blacklist')parts.push('Se retirará la exclusión de blacklist si ninguna otra respuesta la conserva.');
  else if(state==='coincide'||state==='difiere')parts.push('La respuesta puede aplicarse también a otros casos con la misma lectura.');
  parts.push('Cancelar conserva el caso abierto y no guarda cambios.');
  return parts.join('\n\n');
}
async function save(state){
  if(busyFlag||!current||current.id!==active)return;
  const note=readNote(), source=$('fuente').value.trim(), oldItems=reviewCases.concat(removedCases), id=active;
  if(current.sin_respaldo_visual&&state&&state!=='dudoso'&&!source){notice('Sin escaneo: escribe la fuente autorizada de la corrección.');return}
  if(['coincide','difiere','dudoso'].includes(state)&&!confirm(confirmationText(state,current,note,source)))return;
  setBusy(true); setStatus('guardando…');
  try{
    let r;
    try{r=await api('/api/__RUTA__/decide',{id:id,estado:state,nota:note,fuente:source,nota_xml:current.archivada?{texto:current.nota,linea:current.blacklist.linea}:current.nota})}
    catch(e){if(e.perdido){setStatus('');setBusy(false);return lost(oldItems,id)}throw e}
    rememberAnswer(id);
    // Reload the list: a "coincide" answer accepts the form and removes other
    // pending notes containing it (`valid_forms`).
    await reloadList(); render();
    const remaining=new Set(reviewCases.map(c=>c.id)), previousCount=oldItems.filter(c=>!remaining.has(c.id)).length;
    const s=nextCase(oldItems,id), where=oldItems.find(c=>c.id===id);
    setBusy(false);
    if(s)await openCase(s.id); else $('panel').innerHTML='<p class="cuenta">no queda ningún caso en la vista</p>';
    let t=`«${state}» guardado en ${where?(where.clave_respuesta||where.unidad+' nota '+where.n):id}`;
    if(r.iguales)t+=` · ${r.iguales} caso${r.iguales>1?'s':''} con la misma lectura respondido${r.iguales>1?'s':''} igual («por igual»)`;
    if(previousCount)t+=` · ${previousCount} nota${previousCount>1?'s':''} con la misma forma ya no se presenta${previousCount>1?'n':''}`;
    if(r.blacklist_retirada)t+=' · exclusión retirada de blacklist; se verá en la próxima regeneración';
    setStatus(t,'ok');if(r.aviso)notice(r.aviso,true);
  }catch(e){setStatus('');notice('no se guardó la respuesta: '+e.message)}
  finally{setBusy(false)}
}
let current=null, editing=false;
function openEditor(){
  const d=current||{};
  if(!d.editable){notice('esta página no se puede editar aquí'+(!(d.entradas_bjt||[]).length?': no está en nuestra copia':''));return}
  if(editing)return; editing=true;
  const pts=!!(d.hoja||{}).pts;
  const change=pts?{}:Object.fromEntries(((d.hoja||{}).cambios||[]).map(x=>[x.seq,x.libro]));
  const reading=d.lectura||'';
  // PTS: the entire page in a text area, matching the PTS review sheet.
  const origin=pts?[{texto:d.hoja.texto}]:d.entradas_bjt;
  $('cuerpo-bjt').innerHTML=origin.map((x,i)=>`<textarea class="ed${i in change||(pts&&d.hoja.cambios.length)?' cambiada':''}" data-i="${i}" spellcheck="false">${esc(i in change?change[i]:x.texto)}</textarea>`).join('');
  $('ed-barra').hidden=false;
  if(pts)$('ed-pista').innerHTML='la página entera, tal como la tiene la hoja de la revisión de la PTS (<code>revision-pts/hojas.json</code>); los números pegados a una palabra son las llamadas de las notas al pie';
  const rates=[...document.querySelectorAll('#cuerpo-bjt textarea.ed')];
  rates.forEach(t=>t.oninput=()=>t.classList.toggle('cambiada',t.value.trim()!==origin[+t.dataset.i].texto.trim()));
  // Focus the entry containing the reading and select it.
  const i0=d.esta&&!pts?d.esta.entrada:rates.findIndex(t=>key(t.value)[0].includes(key(reading)[0])&&reading);
  const t=rates[Math.max(0,i0)]; if(t){t.focus();const [k,idx]=key(t.value),[kw]=key(reading),j=kw?k.indexOf(kw):-1;
    if(j>=0)t.setSelectionRange(idx[j],idx[j+kw.length-1]+1); t.scrollIntoView({block:'center'})}
  $('ed-guarda').onclick=saveEditor; $('ed-cancela').onclick=()=>{editing=false;openCase(active)};
}
async function saveEditor(){
  if(busyFlag)return;
  const d=current, corrected={}, source=$('fuente').value.trim();
  if(d.sin_respaldo_visual&&!source){notice('Sin escaneo: escribe la fuente autorizada de la corrección.');return}
  document.querySelectorAll('#cuerpo-bjt textarea.ed').forEach(t=>corrected[t.dataset.i]=t.value);
  setBusy(true); setStatus('guardando la hoja…');
  let r;
  try{r=await api('/api/__RUTA__/hoja',{libro:d.bjt_archivo,pagina:d.bjt_pagina,corregidas:corrected,nota:readNote(),fuente:source,id:active})}
  catch(e){setBusy(false);setStatus('');notice('no se guardó la hoja (sigue abierta, no se ha perdido nada): '+e.message);return}
  setBusy(false); editing=false;
  const oldItems=reviewCases.concat(removedCases), id=active;
  if(r.casos){await reloadList(); render()}
  const requestId=reviewCases.concat(removedCases).find(c=>c.id===active);
  // the sheet answered this case: go on to the next one, as after any answer
  const next=(requestId&&requestId.estado)?nextCase(oldItems,id):null;
  if(next)await openCase(next.id); else await openCase(active);
  const n=(r.cambios||[]).length, u=(d.hoja||{}).pts?'cambio':'entrada';
  setStatus(r.igual?'la hoja ya decía eso: nada que guardar'
    :`hoja guardada: ${n} ${u}${n===1?'':'s'}${(d.hoja||{}).pts?'':' corregida'+(n===1?'':'s')}`
     +(r.respondidas?` · ${r.respondidas} forma${r.respondidas===1?'':'s'} de la revisión de la PTS respondida${r.respondidas===1?'':'s'}`:'')
     +(r.casos?` · ${r.casos} caso${r.casos===1?'':'s'} de esta página respondido${r.casos===1?'':'s'} por la hoja`:'')
     +(requestId&&requestId.estado?` · este caso: «${requestId.estado}»`:' · el caso sigue sin responder (la hoja no cambia su lectura)'), 'ok');
  if(r.capa&&r.capa.error)notice('la hoja se guardó, pero la capa de GRETIL dio un error: '+r.capa.error);
}
document.addEventListener('keydown',ev=>{
  if(!editing)return;
  if(ev.key==='Escape'){ev.preventDefault();editing=false;openCase(active)}
  else if(ev.key==='Enter'&&(ev.ctrlKey||ev.metaKey)){ev.preventDefault();saveEditor()}
},true);
function openBlacklist(){
  if(!current||busyFlag)return;
  const b=current.blacklist||{};
  if(b.error){notice('esta nota no se puede mandar a la blacklist: '+b.error);return}
  $('bl-linea').textContent=b.linea; $('bl').hidden=false; $('bl-manda').focus();}
function closeBlacklist(){$('bl').hidden=true}
async function submitBlacklist(){
  if(busyFlag||!current||current.id!==active)return;
  const oldItems=reviewCases, id=active, source=$('fuente').value.trim();
  if(current.sin_respaldo_visual&&!source){notice('Sin escaneo: escribe la fuente autorizada de la corrección.');return}
  setBusy(true); setStatus('escribiendo en blacklist.txt…');
  try{
    let r;
    try{r=await api('/api/__RUTA__/blacklist',{id:id,nota:readNote(),fuente:source,nota_xml:current.archivada?{texto:current.nota,linea:current.blacklist.linea}:current.nota})}
    catch(e){if(e.perdido){closeBlacklist();setStatus('');setBusy(false);return lost(oldItems,id)}throw e}
    closeBlacklist(); rememberAnswer(id);
    await reloadList(); render();
    const s=nextCase(oldItems,id);
    setBusy(false);
    if(s)await openCase(s.id); else $('panel').innerHTML='<p class="cuenta">no queda ningún caso en la vista</p>';
    setStatus(`${r.linea} ${r.ya_estaba?'ya estaba en':'añadida a'} blacklist.txt (solo esta nota`
      +(r.apariciones>1?`; sus ${r.apariciones} apariciones quedan respondidas`:'')+'); vale desde la próxima generación del XML','ok');
  }catch(e){setStatus('');notice('no se mandó a la blacklist: '+e.message)}
  finally{setBusy(false)}
}
$('bl-abre').onclick=openBlacklist; $('ed-abre').onclick=openEditor; $('bl-manda').onclick=submitBlacklist; $('bl-cancela').onclick=closeBlacklist;
$('atras').onclick=()=>back();
async function back(){
  if(busyFlag)return;
  while(answerHistory.length&&answerHistory.at(-1)===active)answerHistory.pop();
  const id=answerHistory.at(-1);
  if(!id){saveHistory();setStatus('no hay una respuesta anterior para corregir');return}
  await openCase(id);
  if(current?.id===id){
    answerHistory.pop();saveHistory();
    notice('Respuesta anterior: puedes cambiarla con los botones de revisión, aunque el caso ya no figure en este filtro.',true);
  }
}
function move(k){const v=visibleCases();const i=v.findIndex(c=>c.id===active);const s=v[i+k];if(s)openCase(s.id)}
document.addEventListener('keydown',ev=>{
  if(ev.key==='Escape'&&!$('bl').hidden){closeBlacklist();ev.preventDefault();return}
  if(ev.target.tagName==='TEXTAREA'||ev.target.tagName==='INPUT'||ev.target.tagName==='SELECT'||ev.ctrlKey||ev.metaKey||ev.altKey)return;
  if(editing||busyFlag)return;
  // With confirmation open, b, 4 or Enter submits it.
  if(!$('bl').hidden&&(ev.key==='b'||ev.key==='4'||ev.key==='Enter')){submitBlacklist();ev.preventDefault();return}
  if(ev.key==='e'||ev.key==='5'){openEditor();ev.preventDefault();return}
  if(ev.key==='b'||ev.key==='4'){openBlacklist();ev.preventDefault();return}
  if(ev.key==='u'){back();ev.preventDefault();return}
  const m={'1':'coincide','2':'difiere','3':'dudoso'}[ev.key];
  if(m){save(m);ev.preventDefault()} else if(ev.key==='j')move(1); else if(ev.key==='k')move(-1);
});
// ── Automatic OCR: answer "coincide" consecutively while scan OCR agrees
// with the copy; stop at the first undecidable case, leaving it open
// for manual review. Never answer "difiere".
let automatic=null;
const ENGINE={T:'Tesseract',M:'Mistral OCR',D:'DeepSeek'};
function nextPending(id){
  const v=visibleCases(), i=v.findIndex(c=>c.id===id);
  return (i>=0?v.slice(i):[]).find(isPending)||v.find(isPending);
}
function automaticButtons(yes){
  setBusy(yes);
  const p=$('ocr-para'); if(p){p.hidden=!yes;p.disabled=false}
}
async function automaticOcr(engine){
  if(!$('ocr')||automatic||busyFlag||editing||current?.archivada)return;
  automatic={motor:engine,parar:false}; let decidedCount=0, reason='';
  automaticButtons(true);
  try{
    let c=reviewCases.find(x=>x.id===active&&isPending(x))||nextPending(active);
    while(c){
      if(automatic.parar){reason='parado a mano';break}
      if(c.id!==active||!current||current.id!==c.id)await openCase(c.id);
      if(!current||current.id!==c.id){reason='no se pudo abrir el caso';break}
      setStatus(`${ENGINE[engine]}: leyendo el escaneo de ${c.unidad} nota ${c.n}… (${decidedCount} respondidos)`);
      const oldItems=reviewCases, id=c.id;
      let r;
      try{r=await api('/api/__RUTA__/ocr',{id:id,motor:engine,nota_xml:current.archivada?{texto:current.nota,linea:current.blacklist.linea}:current.nota})}
      catch(e){if(e.perdido){automaticButtons(false);automatic=null;return lost(oldItems,id)}throw e}
      if(r.perdido){automaticButtons(false);automatic=null;return lost(oldItems,id)}
      if(!r.ok){
        notice(`${ENGINE[engine]} se detuvo en ${c.unidad} nota ${c.n}: ${r.motivo}`
          +(r.leido?` — en el escaneo leyó «${r.leido}»`:'')+'. Este caso queda para responder a mano.',true);
        reason='falla';break}
      decidedCount++; rememberAnswer(id);
      await reloadList(); render();
      c=nextPending(id);
      if(!c)reason='no quedan pendientes en la vista';
    }
  }catch(e){notice(`${ENGINE[engine]}: se detuvo por un error: ${e.message}`);reason='error'}
  finally{automatic=null;automaticButtons(false)}
  if(decidedCount&&current){
    // Rerender the open case: its state may have changed.
    const c=reviewCases.find(x=>x.id===active); if(c&&c.estado)await openCase(active);
  }
  setStatus(`${ENGINE[engine]}: ${decidedCount} caso${decidedCount===1?'':'s'} respondido${decidedCount===1?'':'s'} «coincide»`
    +(reason&&reason!=='falla'?` · ${reason}`:reason==='falla'?' · se detuvo: queda a mano':''),decidedCount?'ok':'');
}
document.querySelectorAll('#acciones [data-ocr]').forEach(b=>b.onclick=()=>automaticOcr(b.dataset.ocr));
if($('ocr-para'))$('ocr-para').onclick=()=>{if(automatic){automatic.parar=true;setStatus(ENGINE[automatic.motor]+': parando tras este caso…')}};
document.addEventListener('keydown',ev=>{
  if(automatic&&ev.key==='Escape'){automatic.parar=true;ev.preventDefault();return}
  if(ev.target.tagName==='TEXTAREA'||ev.target.tagName==='INPUT'||ev.target.tagName==='SELECT'||ev.ctrlKey||ev.metaKey||ev.altKey)return;
  if(ev.key==='t'||ev.key==='m'||ev.key==='d'){if($('ocr')&&!busyFlag&&!editing&&$('bl').hidden){automaticOcr(ev.key.toUpperCase());ev.preventDefault()}}
});
document.querySelectorAll('#acciones [data-e]').forEach(b=>b.onclick=()=>save(b.dataset.e));
$('nota-salto').onclick=()=>{
  const note=$('nota');
  note.setRangeText('\\n',note.selectionStart,note.selectionEnd,'end');
  note.focus();
};
document.querySelectorAll('#acciones [data-mueve]').forEach(b=>b.onclick=()=>move(+b.dataset.mueve));
load();
