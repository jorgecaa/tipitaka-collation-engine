
const $=x=>document.getElementById(x);
let reviewCases=[], active=null;
const esc=s=>String(s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const mark=(c)=>c.estado?`<span class="est ${c.estado}">${c.estado}</span>`:'';
const highlight=(t,w)=>{if(!w)return esc(t);const p=esc(w);return esc(t).split(p).join('<mark>'+p+'</mark>')};
function render(){
  $('lista').innerHTML=reviewCases.map(c=>`<div class="caso${c.id===active?' act':''}" data-id="${esc(c.id)}">
    <span class="cos">${c.coseno.toFixed(3)}</span><b>${esc(c.lema)}</b> <span class="palo">→</span> ${esc(c.lectura)}${mark(c)}
    <div class="cuenta">${esc(c.unidad)} · ${esc(c.testigo)}</div></div>`).join('');
  document.querySelectorAll('.caso').forEach(d=>d.onclick=()=>openCase(d.dataset.id));
  const decidedCount=reviewCases.filter(c=>c.estado).length;
  $('prog').style.width=(100*decidedCount/Math.max(1,reviewCases.length))+'%';
  $('cuenta').textContent=`${decidedCount}/${reviewCases.length} decididos · ${reviewCases.filter(c=>c.divergente).length} divergentes`;
}
async function load(){const d=await(await fetch('/api/cb/lista')).json();reviewCases=d.casos;
  active=(reviewCases.find(c=>!c.estado)||reviewCases[0]||{}).id; render(); if(active) openCase(active);}
async function openCase(id){
  active=id; render();
  const d=await(await fetch('/api/cb/caso?id='+encodeURIComponent(id))).json();
  const r=d.respuesta||{};
  const ctx=esc(d.contexto).replace(esc(d.lema),`<mark>${esc(d.lema)}</mark>`);
  $('panel').innerHTML=`<div class="caso-grid">
   <div class="texto">
    <p class="tit">${esc(d.lema)} <span class="palo">frente a</span> ${esc(d.lectura)}</p>
    <p class="donde">${esc(d.unidad)} · nota ${esc(d.ref)} · ${esc((d.testigos||[d.testigo]).join(', '))}${d.veces>1?' · aparece '+d.veces+' veces en la tabla (una sola respuesta vale para todas)':''} · coseno ${d.coseno.toFixed(3)}
      ${d.divergente?'· <b>divergente</b>':''}</p>
    <div class="par">
      <div class="lado"><h3>${esc(d.lema)} (lema)</h3><p>${esc(d.definicion_lema)}</p></div>
      <div class="flecha">↔</div>
      <div class="lado"><h3>${esc(d.lectura)} (lectura impar)</h3><p>${esc(d.definicion_lectura)}</p></div>
    </div>
    <div class="ctx"><b>Referencia BJT:</b> ${esc(d.referencia_bjt||'—')}<br>
      <b>Referencia VRI:</b> ${esc(d.referencia_vri||'—')}</div>
    <div class="pasaje"><h3>VRI · <span>${esc(d.cita_vri)}</span></h3><p>${highlight(d.pasaje_vri,d.lema)}</p></div>
    <div class="pasaje"><h3>${esc(d.testigo)} · <span>${esc(d.cita_testigo)}</span></h3><p>${highlight(d.pasaje_testigo,d.lectura)}</p></div>
    <div>
      <button class="existe" data-e="existe">La diferencia existe</button>
      <button class="typo" data-e="typo">Es un typo</button>
      <button class="dudoso" data-e="dudoso">Dudoso</button>
      <span id="msg">${r.estado?'guardado: '+esc(r.estado):''}</span>
    </div>
    <textarea id="nota" placeholder="nota (opcional)">${esc(r.nota||'')}</textarea>
   </div>
   <div class="escaneos">
    ${(d.escaneos||[]).map((e,i)=>`<div class="escaneo">
      <div class="et"><b>${e.que}</b> · ${esc(e.cita)} · zoom <span class="zpct">100 %</span>
        <button data-z="-1" title="alejar">−</button><button data-z="1" title="acercar">+</button>
        <button data-ajusta title="ajustar a lo ancho">ajustar</button>
        <span class="pista">Ctrl+rueda o doble clic para acercar · arrastra para moverte</span></div>
      <div class="marco" id="marco-${i}"><img src="${e.url}" alt="${e.que}, página ${e.pagina}"></div></div>`).join('')}
   </div>
  </div>`;
  document.querySelectorAll('[data-e]').forEach(b=>b.onclick=()=>save(b.dataset.e));
  prepareZoom();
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
async function save(setStatus){
  const note=$('nota')?$('nota').value:'';
  const r=await(await fetch('/api/cb/decide',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({id:active,estado:setStatus,nota:note})})).json();
  if(r.error){$('msg').textContent='error: '+r.error;return;}
  const i=reviewCases.findIndex(c=>c.id===active); if(i>=0)reviewCases[i].estado=setStatus;
  render(); openCase(active);
}
load();
