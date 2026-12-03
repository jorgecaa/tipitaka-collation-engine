
let L=[],current=null,C=null;
const e=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const mark=(t,m)=>m?e(t.slice(0,m[0]))+'<mark>'+e(t.slice(m[0],m[1]))+'</mark>'+e(t.slice(m[1])):e(t);
async function load(){L=(await (await fetch('/api/bjt/casos')).json()).casos;
 if(!L.length){document.getElementById('avance').textContent='Revisadas: 0 de 0';document.getElementById('caso').innerHTML='<p style="font-size:1.1em;color:#555;margin:24px 0">Nada por revisar: no hay palabras sospechosas en este libro.</p>';return}
 let last=null;try{last=localStorage.getItem('bjt-palabra')}catch(x){}
 // `?caso=kn-thig|10|deḍḍhubhaṃ` opens that word (used by /pendiente).
 const q=new URLSearchParams(location.search).get('caso');
 const c=L.find(c=>c.id===q)||L.find(c=>c.id===last);
 const pending=L.find(c=>!c.estado);openCase(c?c.id:(pending||L[0]).id)}
function progress(){const n=L.filter(c=>c.estado).length;document.getElementById('avance').textContent=`Revisadas: ${n} de ${L.length}`;document.getElementById('barra').style.width=(100*n/L.length)+'%'}
async function openCase(id){current=id;try{localStorage.setItem('bjt-palabra',id)}catch(x){}progress();
 C=await (await fetch('/api/bjt/palabra?id='+encodeURIComponent(id))).json();const d=C.decision||{};
 const book=d.estado==='difiere'?d.libro:(C.propuestas[0]?C.propuestas[0].forma:C.forma);
 const k=L.findIndex(c=>c.id===id);
 document.getElementById('caso').innerHTML=`
 <p class="pregunta">¿Está bien escrita <mark>${e(C.forma_cingales)}</mark> (<i>${e(C.forma)}</i>)?</p>
 <p class="donde"><b>Dónde:</b> ${e(C.nombre_del_libro)}, página <b>${C.impresa}</b> del libro, <b>${e(C.sitio)}</b> (escaneo a la derecha).</p>
 <div class="linea"><span class="et">la línea, como está en tipitaka.lk</span><div class="si">${mark(C.cingales,C.marca_cingales)||'<i>(no se encontró la línea)</i>'}</div></div>
 <div class="linea editable"><span class="et">la línea en romano — si el libro dice otra cosa, corrígela aquí mismo (la palabra va seleccionada: escribe para sustituirla; puedes unir o separar palabras)</span>
  <textarea id="linea" rows="${Math.max(2,(C.linea_actual||'').split('\n').length)}" oninput="previewLine()">${e(C.linea_actual)}</textarea>
  <span class="et" style="margin-top:8px">y así queda en cingalés, para compararla con el escaneo:</span><div class="si" id="prevLinea"></div>
  ${C.propuestas.length?'<div class="props">sugerencias (pulsa una para ponerla en lugar de lo seleccionado): '+C.propuestas.map((p,i)=>`<button type="button" class="sug" title="${e(p.explica)}" onclick="insertWord('${e(p.forma)}')">${e(C.propuestas_cingales[i]||'')} ${e(p.forma)}</button>`).join('')+'</div>':''}
 </div>
 <p class="porque">Por qué se pregunta: ${e(C.motivo)}.</p>
 <div class="botones"><div class="acciones">
   <button class="btn verde" onclick="decideCase('coincide')">✓ Confirmar <span class="tecla">S</span><small>está igual que en el libro</small></button>
   <button class="btn naranja" onclick="decideCase('difiere')">✎ Corregir <span class="tecla">Ctrl+Enter</span><small>guarda la línea como la dejaste arriba</small></button>
   <button class="btn gris" onclick="decideCase('dudoso')">? No estoy seguro <span class="tecla">D</span><small>queda pendiente; no se reporta</small></button>
 </div></div>
 <div class="msg" id="msg">${d.estado?'Respuesta guardada: '+({coincide:'igual que el libro',difiere:'corregida',dudoso:'no estoy seguro'})[d.estado]:''}</div>
 <div class="nav"><button onclick="go(-1)">← anterior</button><span>${k+1} de ${L.length}</span><button onclick="go(1)">siguiente →</button><button onclick="goToPending()">ir a la siguiente sin responder</button></div>`;
 prepareLine(C.marca_actual);
 document.getElementById('escaneo').innerHTML=C.escaneo?`<div class="et">Escaneo · página ${C.impresa} · zoom <span id="zpct"></span>
   <button onclick="zoom(1/1.25)" title="alejar">−</button><button onclick="zoom(1.25)" title="acercar">+</button><button onclick="adjust()">ajustar</button>
   <span style="color:#888;font-size:.85em">Ctrl+rueda o doble clic para acercar · arrastra para moverte</span></div>
   <div class="marco" id="marco"><img id="img" src="/bjt-th/escaneo?p=${C.impresa}" alt="página ${C.impresa}"></div>`:'<p>Sin escaneo para esta página.</p>';
 if(C.escaneo)prepareZoom()}
// ── Scan zoom: level is relative to frame width (1 = fit) and persisted.
let Z=1;try{Z=parseFloat(localStorage.getItem('bjt-zoom'))||1}catch(x){}
function render(){const m=document.getElementById('marco'),i=document.getElementById('img');if(!m||!i)return;
 i.style.width=(m.clientWidth*Z)+'px';document.getElementById('zpct').textContent=Math.round(Z*100)+' %';try{localStorage.setItem('bjt-zoom',Z)}catch(x){}}
function zoom(f,cx,cy){const m=document.getElementById('marco');if(!m)return;
 const r=m.getBoundingClientRect();cx=cx??r.width/2;cy=cy??r.height/2;
 const ax=(m.scrollLeft+cx)/(m.scrollWidth||1),ay=(m.scrollTop+cy)/(m.scrollHeight||1);
 Z=Math.min(6,Math.max(1,Z*f));render();
 m.scrollLeft=ax*m.scrollWidth-cx;m.scrollTop=ay*m.scrollHeight-cy}
function adjust(){Z=1;render()}
function prepareZoom(){const m=document.getElementById('marco'),i=document.getElementById('img');
 i.onload=render;render();
 m.addEventListener('wheel',ev=>{if(!ev.ctrlKey)return;ev.preventDefault();const r=m.getBoundingClientRect();zoom(ev.deltaY<0?1.15:1/1.15,ev.clientX-r.left,ev.clientY-r.top)},{passive:false});
 m.addEventListener('dblclick',ev=>{const r=m.getBoundingClientRect();zoom(1.6,ev.clientX-r.left,ev.clientY-r.top)});
 let p=null;m.addEventListener('mousedown',ev=>{p={x:ev.clientX,y:ev.clientY,l:m.scrollLeft,t:m.scrollTop};m.classList.add('arrastra');ev.preventDefault()});
 window.addEventListener('mousemove',ev=>{if(!p)return;m.scrollLeft=p.l-(ev.clientX-p.x);m.scrollTop=p.t-(ev.clientY-p.y)});
 window.addEventListener('mouseup',()=>{p=null;m.classList.remove('arrastra')})}
window.addEventListener('resize',render);
// The line is the editor (Jorge, 2026-10-18: "not intuitive"): select the word,
// edit by typing, and show Sinhala below.
let previewTimer=null;
function previewLine(){clearTimeout(previewTimer);previewTimer=setTimeout(async()=>{const t=document.getElementById('linea').value;
 const r=await (await fetch('/api/bjt/cingales?t='+encodeURIComponent(t))).json();document.getElementById('prevLinea').textContent=r.cingales},200)}
function prepareLine(m){const t=document.getElementById('linea');if(!t)return;previewLine();
 t.addEventListener('keydown',ev=>{if(ev.key==='Enter'&&(ev.ctrlKey||ev.metaKey)){ev.preventDefault();typeof verify==='function'?verify('cambia'):decideCase('difiere')}});
 if(m){t.focus();t.setSelectionRange(m[0],m[1])}}
function insertWord(w){const t=document.getElementById('linea');const a=t.selectionStart,z=t.selectionEnd;
 t.value=t.value.slice(0,a)+w+t.value.slice(z);t.focus();t.setSelectionRange(a,a+w.length);previewLine()}
function editedLine(){const t=document.getElementById('linea');return t?t.value:''}
function go(d){const k=L.findIndex(c=>c.id===current);if(L[k+d])openCase(L[k+d].id)}
function goToPending(){const k=L.findIndex(c=>c.id===current);const p=L.slice(k+1).find(c=>!c.estado)||L.find(c=>!c.estado);if(p)openCase(p.id)}
async function decideCase(setStatus){
 if(setStatus==='difiere'&&editedLine()===C.roman){document.getElementById('msg').textContent='No cambiaste nada en la línea: corrígela arriba y vuelve a pulsar «Corregir».';return}
 const r=await fetch('/api/bjt/decide',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:current,estado: setStatus,libro:'',linea:setStatus==='difiere'?editedLine():''})});
 const j=await r.json();if(j.error){document.getElementById('msg').textContent='No se guardó: '+j.error;return}
 L=(await (await fetch('/api/bjt/casos')).json()).casos;
 // Always advance (2026-10-18): next unanswered case, or next case in order.
 const k=L.findIndex(c=>c.id===current), p=L.slice(k+1).find(c=>!c.estado)||L.find(c=>!c.estado&&c.id!==current)||L[k+1];
 const notice={coincide:'igual que el libro',difiere:'corregida',dudoso:'no estoy seguro'}[setStatus];
 if(p){await openCase(p.id);document.getElementById('msg').textContent='✓ Guardado el anterior: '+notice}
 else{progress();document.getElementById('msg').textContent='✓ Guardado: '+notice+'. Era la última.'}}
document.addEventListener('keydown',ev=>{if(ev.target.tagName==='INPUT'||ev.target.tagName==='TEXTAREA')return;
 if(ev.key==='+'||ev.key==='=')zoom(1.25);else if(ev.key==='-')zoom(1/1.25);else if(ev.key==='0')adjust();
 else if(ev.key==='s'||ev.key==='S')decideCase('coincide');else if(ev.key==='d'||ev.key==='D')decideCase('dudoso');
 else if(ev.key==='ArrowRight')go(1);else if(ev.key==='ArrowLeft')go(-1)});
load();
