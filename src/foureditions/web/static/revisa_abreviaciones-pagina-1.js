
const $=x=>document.getElementById(x);
let reviewCases=[], active=null, data=null;
const esc=s=>String(s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const mark=c=>c.decidido?'<span class="est">decidido</span>':'';
function visibleCases(){
 const q=$('busca').value.toLowerCase(), bookKey=$('libro').value, length=+$('largo').value, pending=$('pends').checked, ti=$('ti').checked;
 return reviewCases.filter(c=>(!bookKey||c.libro===bookKey)&&c.largo<=length&&(!pending||!c.decidido)&&(ti||c.tipo!=='ti')&&
   (!q||(c.lema+' '+c.unidad+' '+c.frag+' '+c.nota).toLowerCase().includes(q)));
}
function render(){
 const v=visibleCases(), limit=400;
 $('lista').innerHTML=v.slice(0,limit).map(c=>`<div class="caso${c.id===active?' act':''}" data-id="${esc(c.id)}">
   <b>${esc(c.lema||'—')}</b> <span class="palo">→</span> ${esc(c.frag)}${mark(c)}
   <div class="cuenta">${esc(c.unidad)} · nota ${c.n}${c.veces>1?' · ×'+c.veces:''}</div></div>`).join('')
   +(v.length>limit?`<div class="cuenta" style="padding:8px">… ${v.length-limit} más; afina el filtro.</div>`:'');
 document.querySelectorAll('.caso').forEach(d=>d.onclick=()=>openCase(d.dataset.id));
 const decidedCount=reviewCases.filter(c=>c.decidido).length;
 $('prog').style.width=(100*decidedCount/Math.max(1,reviewCases.length))+'%';
 $('cuenta').textContent=`${decidedCount}/${reviewCases.length} decididos · ${v.length} en el filtro`;
}
async function load(){
 const d=await(await fetch('/api/ab/lista')).json(); reviewCases=d.casos||[];
 $('libro').innerHTML='<option value="">todos los libros</option>'+d.libros.map(x=>`<option>${esc(x)}</option>`).join('');
 render(); const c=visibleCases()[0]; if(c) openCase(c.id);
}
function readingHtml(x,i){
 const d=x.decision||{}, decision=d.texto?`<div class="cuenta">guardado: <code>${esc(d.texto)}</code> (${esc(d.modo||'')})</div>`:'';
 return `<div class="lec"><h3>${esc(x.sigla)} · <span>${esc(x.lectura)}</span>${x.nota_n?` <small style="color:#888">nota ${x.nota_n}</small>`:''}</h3>
  <p>vieja: <code>${esc(x.viejo)}</code> · nueva: <code>${esc(x.nueva||'—')}</code> · actual: <code>${esc(x.actual)}</code></p>
  ${x.miembros_lema?`<p class="miembros">lema: ${esc(x.miembros_lema)}</p>`:''}
  ${x.miembros_lectura?`<p class="miembros">lectura: ${esc(x.miembros_lectura)}</p>`:''}
  ${decision}
  ${x.ti?'<p class="cuenta">Diferencia de <code>ti</code> de cita: no es una abreviatura; el XML imprime la lectura entera.</p>':
   `<div><button class="nueva" data-i="${i}" data-m="nueva">nueva</button>
   <button class="antigua" data-i="${i}" data-m="antigua">antigua</button>
   <button class="entera" data-i="${i}" data-m="entera">entera</button>
   <button class="dudoso" data-i="${i}" data-m="dudoso">dudoso</button>
   <input class="otra" id="otra-${i}" placeholder="otra…"><button data-i="${i}" data-m="otra">guardar otra</button>
   <span id="msg-${i}"></span></div>`}</div>`;
}
async function openCase(id){
 active=id; render();
 const d=await(await fetch('/api/ab/caso?id='+encodeURIComponent(id))).json();
 data=d;
 const ctx=esc(d.contexto||'').split(esc(d.lema)).join(`<mark>${esc(d.lema)}</mark>`);
 $('panel').innerHTML=`<p class="tit">${esc(d.lema)} <span class="palo">→</span> ${esc(d.frag)}</p>
  <p class="donde">${esc(d.unidad)} · nota ${d.n}${d.veces>1?' · '+d.veces+' apariciones':''} · ${esc(d.nota)}</p>
  ${d.contexto?`<div class="ctx">${ctx}</div>`:''}
  ${(d.lecturas||[]).length?(d.lecturas.map(readingHtml).join('')):'<p class="cuenta">No se encontraron las lecturas enteras de esta nota en el acta.</p>'}
  <p><button id="siguiente">siguiente sin decidir →</button><span id="msg"></span></p>`;
 document.querySelectorAll('[data-m]').forEach(b=>b.onclick=()=>save(+b.dataset.i,b.dataset.m));
 const nextIndex=$('siguiente'); if(nextIndex)nextIndex.onclick=()=>{const v=visibleCases();const k=v.findIndex(c=>c.id===active);const n=v.slice(k+1).find(c=>!c.decidido);if(n)openCase(n.id)};
}
async function save(i,mode){
 const x=data.lecturas[i]; const text=mode==='otra'?($('otra-'+i).value||''):'';
 $('msg-'+i).textContent='guardando…';
 const r=await(await fetch('/api/ab/decide',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({id:active,lectura:x.lectura,modo:mode,texto:text})})).json();
 if(r.error){$('msg-'+i).textContent='error: '+r.error;return;}
 const c=reviewCases.find(c=>c.id===active); if(c)c.decidido=true; render();
 const d=await(await fetch('/api/ab/caso?id='+encodeURIComponent(active))).json(); data=d;
 // Rerender the panel with the new decision.
 const ctx=esc(d.contexto||'').split(esc(d.lema)).join(`<mark>${esc(d.lema)}</mark>`);
 $('panel').innerHTML=`<p class="tit">${esc(d.lema)} <span class="palo">→</span> ${esc(d.frag)}</p>
  <p class="donde">${esc(d.unidad)} · nota ${d.n}${d.veces>1?' · '+d.veces+' apariciones':''} · ${esc(d.nota)}</p>${d.contexto?`<div class="ctx">${ctx}</div>`:''}
  ${(d.lecturas||[]).map(readingHtml).join('')}<p><button id="siguiente">siguiente sin decidir →</button></p>`;
 document.querySelectorAll('[data-m]').forEach(b=>b.onclick=()=>save(+b.dataset.i,b.dataset.m));
 const nextIndex=$('siguiente'); if(nextIndex)nextIndex.onclick=()=>{const v=visibleCases();const k=v.findIndex(c=>c.id===active);const n=v.slice(k+1).find(c=>!c.decidido);if(n)openCase(n.id)};
}
load();
