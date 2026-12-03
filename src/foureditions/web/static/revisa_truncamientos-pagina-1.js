
let D=null,active=0;
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function load(){D=await (await fetch('/api/truncamientos/lista')).json();
 const i=D.casos.findIndex(c=>!c.respuesta.estado);active=i<0?0:i;render();}
function render(){
 const n=D.casos.filter(c=>c.respuesta.estado).length;
 document.getElementById('cuenta').textContent=`${n} de ${D.casos.length} respondidas`;
 document.getElementById('lista').innerHTML=D.casos.map((c,i)=>`<div class="caso${i==active?' act':''}" onclick="visibleEntry(${i})">${esc(c.unidad)} · <b>${esc(c.copia)}</b>${c.respuesta.estado?`<span class="est ${c.respuesta.estado}">${c.respuesta.estado}</span>`:''}<br><span class="cuenta">${esc(c.direccion)}</span></div>`).join('');
 const c=D.casos[active];
 document.getElementById('panel').innerHTML=`
 <p class="tit">La copia: <b>${esc(c.copia)}</b></p>
 <p class="donde">${esc(c.unidad)}, nota ${esc(c.nota)} del XML publicado antes («Eᵉ ${esc(c.lectura_Ee)}») · lema de la VRI: <b>${esc(c.lema)}</b> · ${esc(c.direccion)}${c.estado&&c.estado!='pendiente'?` · <i>${esc(c.estado)}</i>`:''}</p>
 <p class="ayuda">Página ${esc(c.volumen)} ${c.pagina} de la copia (GRETIL con las correcciones aprobadas); marcado, lo que la copia trae:</p>
 <div class="copia">${c.texto}</div>
 <div class="botones" style="margin-top:10px">
  <button class="coincide${c.respuesta.estado=='coincide'?' sel':''}" onclick="answerCase('coincide')">coincide</button>
  <button class="dudoso${c.respuesta.estado=='dudoso'?' sel':''}" onclick="answerCase('dudoso')">dudoso</button>
  ${c.respuesta.estado?`<button onclick="answerCase('')">quitar respuesta</button>`:''}</div>
 <p>El libro imprime: <input type="text" id="libro" value="${esc(c.respuesta.libro||c.copia)}">
  <button class="difiere${c.respuesta.estado=='difiere'?' sel':''}" onclick="answerCase('difiere')">difiere</button></p>
 <textarea id="nota" placeholder="nota (opcional)">${esc(c.respuesta.nota||'')}</textarea>
 ${c.escaneo?`<img src="/truncamientos/escaneo?facs=${encodeURIComponent(c.escaneo)}" onerror="this.replaceWith('sin escaneo')">`:'<p class="ayuda">sin escaneo</p>'}`;
 document.querySelector('.caso.act')?.scrollIntoView({block:'nearest'});
 document.querySelector('.copia mark')?.scrollIntoView({block:'center'});window.scrollTo(0,0);}
function visibleEntry(i){active=i;render();}
async function answerCase(e){const c=D.casos[active];
 const libro=document.getElementById('libro').value,nota=document.getElementById('nota').value;
 const res=await fetch('/api/truncamientos/responde',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({clave:c.clave,estado:e,libro,nota})});
 const r=await res.json();
 if(r.error||!r.bien){alert(r.error||'no se guardó');return;}
 c.respuesta=e?{estado:e,nota,...(e=='difiere'?{libro}:{})}:{};
 if(e&&active<D.casos.length-1)active++;render();}
document.addEventListener('keydown',ev=>{if(['TEXTAREA','INPUT'].includes(ev.target.tagName))return;
 const k={c:'coincide',x:'dudoso'}[ev.key];if(k){answerCase(k);return;}
 if(ev.key=='j'&&active<D.casos.length-1){active++;render();}if(ev.key=='k'&&active>0){active--;render();}});
load();
