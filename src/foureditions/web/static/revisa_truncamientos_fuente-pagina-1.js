let D=null,active=0,site=0;
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function load(){D=await (await fetch('/api/truncamientos-fuente/lista')).json();
 const i=D.casos.findIndex(c=>!c.respuesta.estado);active=i<0?0:i;site=0;render();}
function render(){
 const n=D.casos.filter(c=>c.respuesta.estado).length;
 document.getElementById('cuenta').textContent=`${n} de ${D.casos.length} respondidas`;
 document.getElementById('lista').innerHTML=D.casos.map((c,i)=>`<div class="caso${i==active?' act':''}" onclick="visibleEntry(${i})">${esc(c.volumen)} · <b>${esc(c.forma)}.</b>${c.respuesta.estado?`<span class="est ${c.respuesta.estado}">${c.respuesta.estado}</span>`:''}<br><span class="cuenta">${c.paginas.length} pág.</span></div>`).join('');
 const c=D.casos[active],[pg,k]=c.paginas[site];
 document.getElementById('panel').innerHTML=`
 <p class="tit">${esc(c.volumen)}: <b>${esc(c.forma)}.</b></p>
 <p class="donde">la copia la imprime con punto ${c.con_punto} veces y sin punto ${c.sin_punto} en el volumen · páginas con punto:</p>
 <div class="sitios">${c.paginas.map(([p,m],i)=>`<button class="${i==site?'sel':''}" onclick="goSite(${i})">p. ${p}${m>1?` ×${m}`:''}</button>`).join('')}</div>
 <p class="ayuda">${esc(c.volumen)} p. ${pg} de la copia, como la lee el cotejo (GRETIL con las correcciones aprobadas, sin las instrucciones del editor); marcada, la forma con su punto:</p>
 <div class="copia" id="copia">cargando…</div>
 <div class="botones" style="margin-top:10px">
  <button class="abreviatura${c.respuesta.estado=='abreviatura'?' sel':''}" onclick="answerCase('abreviatura')">abreviatura del libro</button>
  <button class="palabra${c.respuesta.estado=='palabra'?' sel':''}" onclick="answerCase('palabra')">no es abreviatura</button>
  <button class="dudoso${c.respuesta.estado=='dudoso'?' sel':''}" onclick="answerCase('dudoso')">dudoso</button>
  ${c.respuesta.estado?`<button onclick="answerCase('')">quitar respuesta</button>`:''}</div>
 <textarea id="nota" placeholder="nota (opcional)">${esc(c.respuesta.nota||'')}</textarea>
 <img src="/truncamientos-fuente/escaneo?volumen=${encodeURIComponent(c.volumen)}&pagina=${pg}" onerror="this.replaceWith('sin escaneo')">`;
 document.querySelector('.caso.act')?.scrollIntoView({block:'nearest'});window.scrollTo(0,0);
 fetch(`/api/truncamientos-fuente/pagina?volumen=${encodeURIComponent(c.volumen)}&pagina=${pg}&forma=${encodeURIComponent(c.forma)}`)
  .then(r=>r.json()).then(r=>{const e=document.getElementById('copia');if(!e)return;
   e.innerHTML=r.texto+(r.marcas?'':'<p class="ayuda"><i>la forma no se encontró marcada en esta página</i></p>');
   e.querySelector('mark')?.scrollIntoView({block:'center'});window.scrollTo(0,0);});}
function visibleEntry(i){active=i;site=0;render();}
function goSite(i){site=i;render();}
async function answerCase(e){const c=D.casos[active];
 const nota=document.getElementById('nota').value;
 const res=await fetch('/api/truncamientos-fuente/responde',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({clave:c.clave,estado:e,nota})});
 const r=await res.json();
 if(r.error||!r.bien){alert(r.error||'no se guardó');return;}
 c.respuesta=e?{estado:e,nota}:{};
 if(e&&active<D.casos.length-1){active++;site=0;}render();}
document.addEventListener('keydown',ev=>{if(['TEXTAREA','INPUT'].includes(ev.target.tagName))return;
 const k={a:'abreviatura',p:'palabra',x:'dudoso'}[ev.key];if(k){answerCase(k);return;}
 const c=D.casos[active];
 if(ev.key=='n'&&site<c.paginas.length-1){site++;render();}if(ev.key=='m'&&site>0){site--;render();}
 if(ev.key=='j'&&active<D.casos.length-1){active++;site=0;render();}if(ev.key=='k'&&active>0){active--;site=0;render();}});
load();
