let D=null,active=0,pag=0;
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function load(){D=await (await fetch('/api/pendientes-ee/lista')).json();
 const i=D.casos.findIndex(c=>!c.respuesta.estado);visibleEntry(i<0?0:i);}
function visibles(){const solo=document.getElementById('solo').checked;
 return D.casos.map((c,i)=>i).filter(i=>!solo||!D.casos[i].respuesta.estado||i==active);}
function render(){
 const n=D.casos.filter(c=>c.respuesta.estado).length;
 const f=Object.entries(D.fuera||{}).map(([k,v])=>`${k} ${v}`).join(', ');
 document.getElementById('cuenta').textContent=`${n} de ${D.casos.length} respondidas`+(f?` · fuera, por tener pendientes de Eᵉ: ${f}`:'');
 document.getElementById('lista').innerHTML=visibles().map(i=>{const c=D.casos[i];
  return `<div class="caso${i==active?' act':''}" onclick="visibleEntry(${i})">${esc(c.clave.split('|').slice(0,2).join(' · nota '))} · <b>${esc(c.lectura)}</b>${c.respuesta.estado?`<span class="est ${c.respuesta.estado}">${c.respuesta.estado}</span>`:''}<br><span class="cuenta">${esc(c.estrato)} · ${esc(c.motivo)}</span></div>`}).join('');
 const c=D.casos[active];
 document.getElementById('panel').innerHTML=`
 <p class="tit">${c.clase=='addition'?`Eᵉ añade <b>${esc(c.lectura)}</b> <span class="ayuda">tras</span> ${esc(c.lema)}`:c.clase=='omission'?`Eᵉ omite <b>${esc(c.lema)}</b>`:`Eᵉ <b>${esc(c.lectura)}</b> <span class="ayuda">por</span> ${esc(c.lema)} <span class="ayuda">(VRI)</span>`}</p>
 <p class="donde">${esc(c.clave.split('|')[0])}, nota ${esc(c.clave.split('|')[1])} · ${({reading:'lectura',addition:'adición',omission:'omisión'})[c.clase]||''}, concordancia ${esc(c.estrato)} · muestra ${esc(c.muestra)} · nota del XML: p. ${esc(c.volumen)} ${c.pagina} · máquina: <i>${esc(c.motivo)}</i></p>
 <div class="lectura">${c.clase=='addition'?`… ${esc(c.izq)} ${esc(c.lema)} <span class="ee">${esc(c.lectura)}</span> ${esc(c.der)} …`:c.clase=='omission'?`… ${esc(c.izq)} <s>${esc(c.lema)}</s> ${esc(c.der)} … <span class="ayuda">(la nota dice que Eᵉ no trae lo tachado)</span>`:`… ${esc(c.izq)} <span class="ee">${esc(c.lectura)}</span> ${esc(c.der)} …`}</div>
 <p class="ayuda">Lo que la nota afirma que imprime Eᵉ, entre las palabras de alrededor (las de la VRI; la PTS puede escribirlas de otro modo). ¿Lo imprime el libro en ese sitio?</p>
 <div class="botones">
  <button class="coincide${c.respuesta.estado=='coincide'?' sel':''}" onclick="answerCase('coincide')">coincide</button>
  <button class="dudoso${c.respuesta.estado=='dudoso'?' sel':''}" onclick="answerCase('dudoso')">dudoso</button>
  ${c.respuesta.estado?`<button onclick="answerCase('')">quitar respuesta</button>`:''}</div>
 <p>El libro imprime: <input type="text" id="libro" value="${esc(c.respuesta.libro||(c.clase=='omission'?'':c.lectura))}">
  <button class="difiere${c.respuesta.estado=='difiere'?' sel':''}" onclick="answerCase('difiere')">difiere</button></p>
 <textarea id="nota" placeholder="nota (opcional)">${esc(c.respuesta.nota||'')}</textarea>
 <p class="pags">Página: ${c.paginas.map(p=>`<button class="${p==pag?'sel':''}" onclick="goPage(${p})">${esc(c.volumen)} ${p}${p==c.pagina?' (citada)':''}</button>`).join('')}</p>
 <div class="dos"><div><p class="ayuda">La copia (GRETIL con las correcciones aprobadas); marcadas, las palabras de la nota y su contexto:</p><div class="copia" id="copia">cargando…</div></div>
 <div><img id="escaneo" src="/pendientes-ee/escaneo?volumen=${encodeURIComponent(c.volumen)}&pagina=${pag}" onerror="this.replaceWith('sin escaneo')"></div></div>`;
 document.querySelector('.caso.act')?.scrollIntoView({block:'nearest'});
 loadPage();}
async function loadPage(){const c=D.casos[active],k=active,p=pag;
 const r=await (await fetch(`/api/pendientes-ee/pagina?clave=${encodeURIComponent(c.clave)}&pagina=${p}`)).json();
 if(k!=active||p!=pag)return;const el=document.getElementById('copia');el.innerHTML=r.texto;
 el.querySelector('mark')?.scrollIntoView({block:'center'});window.scrollTo(0,0);}
function visibleEntry(i){active=i;pag=D.casos[i].pagina;render();}
function goPage(p){pag=p;render();}
function step(d){const v=visibles(),j=v.indexOf(active)+d;if(j>=0&&j<v.length)visibleEntry(v[j]);}
async function answerCase(e){const c=D.casos[active];
 const libro=document.getElementById('libro').value,nota=document.getElementById('nota').value;
 const res=await fetch('/api/pendientes-ee/responde',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({clave:c.clave,estado:e,libro,nota})});
 const r=await res.json();
 if(r.error||!r.bien){alert(r.error||'no se guardó');return;}
 c.respuesta=e?{estado:e,nota,...(e=='difiere'?{libro}:{})}:{};
 if(e){const v=visibles(),j=v.indexOf(active);if(j<v.length-1){visibleEntry(v[j+1]);return;}}render();}
document.addEventListener('keydown',ev=>{if(['TEXTAREA','INPUT'].includes(ev.target.tagName))return;
 const k={c:'coincide',x:'dudoso'}[ev.key];if(k){answerCase(k);return;}
 if(ev.key=='j')step(1);if(ev.key=='k')step(-1);
 const ps=D.casos[active].paginas,pi=ps.indexOf(pag);
 if(ev.key=='l'&&pi<ps.length-1)goPage(ps[pi+1]);if(ev.key=='h'&&pi>0)goPage(ps[pi-1]);});
load();
