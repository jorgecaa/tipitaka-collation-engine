
let L=[],current=null,C=null,sel=new Set(),view='todos';
// "Pending" depends on the selected review scope (Jorge, 2026-10-18: "review uncertain
// cases again"): unanswered or uncertain cases.
const pending=c=>view==='dudosos'?c.estado==='dudoso':!c.estado;
const e=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function load(){L=(await (await fetch('/api/th/lista')).json()).casos;let u=null;try{u=localStorage.getItem('th-parejas');view=localStorage.getItem('th-vista')||'todos'}catch(x){}
 document.getElementById('vista').value=view;
 // `?caso=Thag|1029|tailandesa` opens a specific case directly.
 const q=new URLSearchParams(location.search).get('caso');if(q)view='todos';
 const c=L.find(c=>c.id===q)||L.find(c=>c.id===u);
 openCase(c&&(view==='todos'||pending(c))?c.id:(L.find(pending)||L[0]).id)}
function changeView(v){view=v;try{localStorage.setItem('th-vista',v)}catch(x){}
 const p=L.find(pending);if(p)openCase(p.id);else{progress();document.getElementById('msg').textContent=v==='dudosos'?'No queda ningún «no estoy seguro».':''}}
function progress(){const n=L.filter(c=>c.estado).length,d=L.filter(c=>c.estado==='dudoso').length;document.getElementById('avance').textContent=`Respondidos: ${n} de ${L.length} · «no estoy seguro»: ${d}`;document.getElementById('barra').style.width=(100*n/L.length)+'%'}
async function openCase(id){current=id;try{localStorage.setItem('th-parejas',id)}catch(x){}progress();
 C=await (await fetch('/api/th/caso?id='+encodeURIComponent(id))).json();const r=C.respuesta||{};sel=new Set(r.piezas||[]);
 const k=L.findIndex(c=>c.id===id), book=C.libro==='Thag'?'Theragāthā':'Therīgāthā';
 document.getElementById('caso').innerHTML=`
 <p class="pregunta">¿Dónde está este verso en la edición <b>${e(C.edicion)}</b>?</p>
 <p class="donde"><b>Dónde buscarlo:</b> ${e(C.sitio)} — entre la pareja del verso anterior y la del siguiente. Las piezas en gris son contexto.</p>
 <div class="vri"><span class="et">${book}, verso ${e(C.verso_vri)} de la VRI · ${e(C.poema)}</span>${e(C.vri)}</div>
 <div class="zona"><span class="et">${e(C.edicion)}: pulsa la pieza o piezas que son este verso</span>
  ${C.piezas.map(p=>`<div class="pieza ${p.contexto?'ctx':''} ${sel.has(p.clave)?'sel':''}" data-k="${e(p.clave)}"><span class="n">${e(p.etiqueta)}</span><span>${e(p.texto)}</span></div>`).join('')}</div>
 <p class="porque">Por qué no se emparejó: ${e(C.motivo)}</p>
 <div class="acciones">
  <button class="btn verde" onclick="answerCase('pareja')">✓ Es lo marcado<small>las piezas en verde son este verso</small></button>
  <button class="btn gris" onclick="answerCase('no_esta')">✕ No está en esta edición<small>el verso falta aquí</small></button>
  <button class="btn ambar" onclick="answerCase('dudoso')">? No estoy seguro<small>queda pendiente</small></button>
 </div>
 <div class="msg" id="msg">${r.estado?'Respuesta guardada: '+({pareja:'es '+e((r.piezas||[]).join(', ')),no_esta:'no está en esta edición',dudoso:'no estoy seguro'})[r.estado]:''}</div>
 <div class="nav"><button onclick="go(-1)">← anterior</button><span>${view==='dudosos'?`dudoso ${L.filter(pending).findIndex(c=>c.id===id)+1||'–'} de ${L.filter(pending).length}`:`${k+1} de ${L.length}`}</span><button onclick="go(1)">siguiente →</button><button onclick="goToPending()">${view==='dudosos'?'siguiente dudoso':'siguiente sin responder'}</button></div>`;
 document.querySelectorAll('.pieza').forEach(d=>d.onclick=()=>{const k=d.dataset.k;sel.has(k)?sel.delete(k):sel.add(k);d.classList.toggle('sel')});
 document.getElementById('escaneo').innerHTML=C.escaneo?`<div style="color:#555;margin-bottom:4px">Escaneo · ${e(C.edicion)} · página ${C.escaneo.pagina}</div><img src="${C.escaneo.url}" alt="escaneo">`:(C.edicion==='tailandesa'?'<p style="color:#777">De la edición tailandesa no hay escaneo en el proyecto.</p>':'')}
function go(d){const k=L.findIndex(c=>c.id===current);
 if(view==='todos'){if(L[k+d])openCase(L[k+d].id);return}
 const p=d>0?L.slice(k+1).find(pending):L.slice(0,k).reverse().find(pending);if(p)openCase(p.id)}
function goToPending(){const k=L.findIndex(c=>c.id===current);const p=L.slice(k+1).find(pending)||L.find(c=>pending(c)&&c.id!==current);if(p)openCase(p.id)}
// ALWAYS advance after saving (2026-10-18: "it stays on the same case" after all
// unanswered cases were exhausted): next unanswered, otherwise next in order.
function advance(notice){const k=L.findIndex(c=>c.id===current);
 const p=L.slice(k+1).find(pending)||L.find(c=>pending(c)&&c.id!==current)||(view==='todos'?L[k+1]:null);
 if(p){openCase(p.id).then(()=>{document.getElementById('msg').textContent='✓ Guardado el anterior: '+notice})}
 else{progress();document.getElementById('msg').textContent='✓ Guardado: '+notice+(view==='dudosos'?'. No quedan más «no estoy seguro».':'. Era el último.')}}
async function answerCase(setStatus){
 const r=await fetch('/api/th/responde',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:current,estado: setStatus,piezas:setStatus==='pareja'?[...sel]:[]})});
 const j=await r.json();if(j.error){document.getElementById('msg').textContent='No se guardó: '+j.error;return}
 L=(await (await fetch('/api/th/lista')).json()).casos;
 advance({pareja:'es lo marcado',no_esta:'no está en esta edición',dudoso:'no estoy seguro'}[setStatus])}
load();
