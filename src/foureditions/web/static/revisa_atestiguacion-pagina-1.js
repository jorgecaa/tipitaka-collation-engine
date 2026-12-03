
let D=null,active=0;
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function load(){D=await (await fetch('/api/atestiguacion/lista')).json();
 const i=D.casos.findIndex(c=>!c.respuesta.estado);active=i<0?0:i;render();}
function render(){
 const n=D.casos.filter(c=>c.respuesta.estado).length;
 document.getElementById('cuenta').textContent=`${n} de ${D.casos.length} respondidas`;
 document.getElementById('lista').innerHTML=D.casos.map((c,i)=>`<div class="caso${i==active?' act':''}" onclick="visibleEntry(${i})">${c.id} · ${esc(c.edicion)} <b>${esc(c.lectura)}</b>${c.respuesta.estado?`<span class="est ${c.respuesta.estado}">${c.respuesta.estado}</span>`:''}<br><span class="cuenta">${esc(c.unidad)}</span></div>`).join('');
 const c=D.casos[active];
 const rows=Object.entries(c.cuentas).map(([s,[p,v]])=>`<tr><td>${esc(D.nombre[s])}</td><td>${p}</td><td>${v}</td></tr>`).join('');
 document.getElementById('panel').innerHTML=`
 <p class="tit">${esc(c.edicion)} <b>${esc(c.lectura)}</b></p>
 <p class="donde">${esc(c.unidad)}, nota ${esc(c.n)} del XML: «${esc(c.nota)}» · lema de la VRI: <b>${esc(c.lema)}</b></p>
 <div class="ctx">VRI: …${esc(c.antes.slice(0,-c.lema.length))}<b>${esc(c.lema)}</b> ${esc(c.despues)}…</div>
 <p>Dónde sale <b>${esc(c.palabra)}</b> (la palabra menos atestiguada de la lectura; incluye este sitio):</p>
 <table><tr><th>corpus</th><th>páginas</th><th>veces</th></tr>${rows}</table>
 <div class="botones">${['errata','real','dudosa'].map(e=>`<button class="${e}${c.respuesta.estado==e?' sel':''}" onclick="answerCase('${e}')">${e=='real'?'lectura real':e}</button>`).join('')}
 ${c.respuesta.estado?`<button onclick="answerCase('')">quitar respuesta</button>`:''}</div>
 <textarea id="nota" placeholder="nota (opcional)">${esc(c.respuesta.nota||'')}</textarea>
 ${c.facs?`<img src="/atestiguacion/escaneo?facs=${encodeURIComponent(c.facs)}" onerror="this.replaceWith('sin escaneo')">`:'<p class="ayuda">sin escaneo para esta edición</p>'}`;
 document.querySelector('.caso.act')?.scrollIntoView({block:'nearest'});}
function visibleEntry(i){active=i;render();}
async function answerCase(e){const c=D.casos[active];
 const r=await (await fetch('/api/atestiguacion/responde',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({id:c.id,estado:e,nota:document.getElementById('nota').value})})).json();
 if(r.error){alert(r.error);return;}
 c.respuesta=e?{estado:e,nota:document.getElementById('nota').value}:{};
 if(e&&active<D.casos.length-1)active++;render();}
document.addEventListener('keydown',ev=>{if(ev.target.tagName=='TEXTAREA')return;
 const k={e:'errata',r:'real',d:'dudosa'}[ev.key];if(k){answerCase(k);return;}
 if(ev.key=='j'&&active<D.casos.length-1){active++;render();}if(ev.key=='k'&&active>0){active--;render();}});
load();
