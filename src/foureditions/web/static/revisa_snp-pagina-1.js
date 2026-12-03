
let reviewCases=[],current=null;
const e=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function load(){reviewCases=(await (await fetch('/api/snp/lista')).json()).casos;renderNavigation();openCase(current||reviewCases[0].id)}
function renderNavigation(){document.getElementById('nav').innerHTML=reviewCases.map(c=>
 `<button class="${c.decision?'hecho':''} ${c.id===current?'actual':''}" onclick="openCase('${c.id}')">${c.id}${c.decision?' ✓':''}</button>`).join('')}
async function openCase(id){current=id;renderNavigation();
 const c=await (await fetch('/api/snp/caso?id='+encodeURIComponent(id))).json();
 const d=c.decision||{};
 document.getElementById('caso').innerHTML=`
 <p><b>${e(c.id)}</b> ${e(c.titulo)}</p>
 <div class="cols">
  <div class="col"><h2>VRI</h2><div class="nota">${e(c.vri_nota)}</div><div class="cuerpo" id="vri">${c.vri_antes?`<div class="antes"><div class="rot">antes (${e(c.vri_antes_id)}):</div>${e(c.vri_antes)}</div>`:''}<div class="empieza" id="vri_ini">${e(c.vri)}</div></div></div>
  <div class="col"><h2>Tailandesa · ${e(c.se_archivo)}</h2><div class="nota">${c.hueco?`La tabla no cita tramo (dada por ausente). En amarillo, las líneas entre la unidad anterior y la siguiente: ${e(c.hueco)}`:`En amarillo, lo que cita la tabla: ${e(c.se_lineas)}`}</div>
   <div class="cuerpo" id="se">${c.lineas.map(l=>`<div class="ln ${l.citada?'citada':''}"><span class="n">${l.n}</span><span>${e(l.texto)}</span></div>`).join('')}</div></div>
  <div class="col"><h2>BJT · ${e(c.bjt_archivo)}</h2><div class="nota">En azul, la página propuesta: ${c.bjt_propuesta}</div>
   <div class="cuerpo">${c.paginas.map(p=>`<div class="pag ${p.propuesta?'propuesta':''}"><span class="n">página ${p.n}</span><div>${e(p.texto)}</div></div>`).join('')}</div></div>
 </div>
 <form onsubmit="return save(event)">
  <label>Líneas tailandesas (desde-hasta)<input id="f_se" size="12" value="${e(d.se_lineas||c.se_lineas)}"></label>
  <label><span><input type="checkbox" id="f_aus" ${d.se_ausente?'checked':''}> no está en la tailandesa</span></label>
  <label>Página del BJT<input id="f_bjt" size="6" value="${e(d.bjt?d.bjt.split(':')[1]:(d.bjt_dentro_de?'':c.bjt_propuesta))}"></label>
  <label>El BJT la imprime dentro de (unidad)<input id="f_dentro" size="12" value="${e(d.bjt_dentro_de||'')}" placeholder="p. ej. Snp 5.17"></label>
  <label>Nota<textarea id="f_nota" rows="2" cols="40">${e(d.nota||'')}</textarea></label>
  <button>Guardar</button><span id="msg">${d.fecha?'guardado '+e(d.fecha):''}</span>
 </form>`;
 const se=document.getElementById('se'),m=se.querySelector('.citada');if(m)se.scrollTop=m.offsetTop-se.offsetTop-80;
 const vr=document.getElementById('vri'),vi=document.getElementById('vri_ini');if(vi)vr.scrollTop=vi.offsetTop-vr.offsetTop-120;
}
async function save(ev){ev.preventDefault();
 const r=await fetch('/api/snp/guarda',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
  id:current,se_lineas:f_se.value,se_ausente:f_aus.checked,bjt_pagina:f_bjt.value,dentro_de:f_dentro.value,nota:f_nota.value})});
 const j=await r.json();document.getElementById('msg').textContent=j.error?('error: '+j.error):('guardado '+j.fecha);
 if(!j.error){reviewCases=(await (await fetch('/api/snp/lista')).json()).casos;renderNavigation()}
 return false}
load();
