
let reviewCases=[],current=null;
const e=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const plainText=w=>w.toLowerCase().replace(/ṁ/g,'ṃ').normalize('NFD').replace(/[̀-ͯ]/g,'').replace(/[^a-z]/g,'');
function highlight(text,keys){return text.split(/(\s+)/).map(w=>{const p=plainText(w);return p.length>3&&keys.has(p)?`<mark>${e(w)}</mark>`:e(w)}).join('')}
async function load(){reviewCases=(await (await fetch('/api/snpp/lista')).json()).casos;
 if(!reviewCases.length){document.getElementById('avance').textContent='Revisadas: 0 de 0';document.getElementById('caso').innerHTML='<p style="font-size:1.1em;color:#555;margin:24px 0">Nada por revisar: no hay párrafos propuestos por revisar.</p>';return}
 renderNavigation();openCase(current||(reviewCases.find(c=>!c.decision)||reviewCases[0]).id)}
function renderNavigation(){
 const answeredCount=reviewCases.filter(c=>c.decision).length;
 document.getElementById('avance').textContent=`Revisadas: ${answeredCount} de ${reviewCases.length}`;
 document.getElementById('nav').innerHTML=reviewCases.map(c=>`<button title="${c.decision?({coincide:'Sí, es este',difiere:'Es otro',dudoso:'No estoy seguro'})[c.decision.estado]:'sin revisar'}" class="${c.decision?c.decision.estado:''} ${c.id===current?'actual':''}" onclick="openCase('${c.id}')">${c.id}${c.decision?' ✓':''}</button>`).join('')}
async function openCase(id){current=id;renderNavigation();
 const c=await (await fetch('/api/snpp/caso?id='+encodeURIComponent(id))).json();const d=c.decision||{};
 const ref=(c.se||c.bjt||'').split(/\s+/).filter(Boolean);
 const beginning=ref.slice(0,25), remainder=ref.slice(25);
 const keys=new Set(beginning.map(plainText).filter(p=>p.length>3));
 const bodyReference=t=>{const w=t.split(/\s+/).filter(Boolean);return `<span class="principio">${e(w.slice(0,25).join(' '))}</span> ${e(w.slice(25).join(' '))}`};
 document.getElementById('caso').innerHTML=`
 <div class="pregunta"><b>${e(c.id)} · ${e(c.titulo)}</b><br>
  ¿Empieza este sutta en el párrafo <b>${c.propuesta}</b> de la VRI (el recuadro azul)?
  <ol class="pasos">
   <li>Lee el <b>principio</b> del sutta en la tailandesa${c.se?'':' (no la hay: usa el BJT)'} — está en <span class="principio">amarillo</span>.</li>
   <li>En la VRI, las palabras de ese principio también están en <mark>amarillo</mark>: mira si aparecen al comienzo del recuadro azul.</li>
   <li>Responde abajo. Si el principio está en el párrafo gris de arriba o más abajo, pulsa «Es otro» y escribe su número.</li>
  </ol></div>
 <div class="cols">
  <div class="col"><h2>VRI <span class="sub">${e(c.archivo)}</span></h2><div class="cuerpo" id="vri">
   <span class="etiqueta et-antes">párrafo anterior · ${c.propuesta-1}</span>
   <div class="antes">${highlight(c.anterior,keys)}</div>
   <span class="etiqueta et-prop" id="ini">propuesto · empieza aquí</span>
   <div class="propuesto">${c.parrafos.map(p=>`<div class="par"><span class="n">§${p.n}</span>${highlight(p.texto,keys)}</div>`).join('')}</div>
  </div></div>
  <div class="col"><h2>Tailandesa <span class="sub">${e(c.se_loc)}</span></h2><div class="cuerpo">${c.se?bodyReference(c.se):'<i>Esta unidad no está en la tailandesa.</i>'}</div></div>
  <div class="col"><h2>Cingalesa (BJT) <span class="sub">${e(c.bjt_loc)}</span></h2><div class="cuerpo">${c.bjt?(c.se?e(c.bjt):bodyReference(c.bjt)):'<i>sin texto</i>'}</div></div>
 </div>
 <div class="respuesta">
  <button class="boton si" onclick="save('coincide')">✓ Sí, es este<small>el sutta empieza en el párrafo ${c.propuesta}</small></button>
  <div class="boton otro"><b>Es otro párrafo</b><small>escribe su número y guarda</small>
   <input id="f_par" value="${e(d.estado==='difiere'?d.parrafo:'')}" placeholder="nº"> <button onclick="save('difiere')">Guardar</button></div>
  <button class="boton duda" onclick="save('dudoso')">? No estoy seguro<small>queda pendiente, no entra</small></button>
  <label>Nota (opcional)<br><textarea id="f_nota" rows="3">${e(d.nota||'')}</textarea></label>
  <span id="msg">${d.estado?'Respuesta guardada: '+({coincide:'sí, es este',difiere:'es el '+e(d.parrafo),dudoso:'no estoy seguro'})[d.estado]:''}</span>
 </div>`;
 const v=document.getElementById('vri'),i=document.getElementById('ini');if(i)v.scrollTop=i.offsetTop-v.offsetTop-90;}
async function save(setStatus){
 const r=await fetch('/api/snpp/guarda',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:current,estado: setStatus,parrafo:f_par.value,nota:f_nota.value})});
 const j=await r.json();
 if(j.error){document.getElementById('msg').textContent='No se guardó: '+j.error;return}
 reviewCases=(await (await fetch('/api/snpp/lista')).json()).casos;
 const nextIndex=reviewCases.find(c=>!c.decision);
 if(nextIndex)openCase(nextIndex.id);else{renderNavigation();document.getElementById('msg').textContent='Guardado. Ya están revisadas las '+reviewCases.length+'.'}}
load();
