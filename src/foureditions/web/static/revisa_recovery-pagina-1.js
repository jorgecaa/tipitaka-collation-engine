
const $=id=>document.getElementById(id), esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const progressBar=(a,b)=>`<span class="barra"><i style="width:${b?Math.round(100*a/b):0}%"></i></span>`;
let D, pendingOnly=true, what='paginas';
function list(){const xs=(what==='paginas'?D.perdido.paginas:D.perdido.casos).filter(x=>!pendingOnly||!(x.rehecha||x.rehecho));
 return `<div class="lista"><table><tr><th>Hora (21-oct)</th><th>${what==='paginas'?'Página':'Caso'}</th><th>Huella</th><th>Estado</th></tr>`+
 xs.map(x=>`<tr><td>${esc(x.hora)}</td><td><a href="/pts?caso=${encodeURIComponent(x.caso)}">${esc(x.clave)}</a></td><td class="gris">${esc(x.huella)}</td><td class="${(x.rehecha||x.rehecho)?'hecho':'falta'}">${(x.rehecha||x.rehecho)?'rehecho':'falta'}</td></tr>`).join('')+
 `</table></div><p class="gris">${xs.length} en la lista.</p>`}
function render(){const p=D.perdido,np=p.paginas.length,hp=p.paginas.filter(x=>x.rehecha).length,nc=p.casos.length,hc=p.casos.filter(x=>x.rehecho).length,c=D.capa,r=D.respaldo;
 $('todo').innerHTML=`<h2>1. Lo perdido el 21 de octubre</h2>
 <p>De 08:06 a 18:19 revisaste en una segunda instancia (puerto 8202); a las 18:20 el servidor del 8200 reescribió las respuestas y las hojas desde su memoria. No queda lo que respondiste ni lo que corregiste: solo lo que abriste. Una página cuenta como rehecha si tiene, después de las 18:20 del 21, su hoja guardada o una respuesta en la navegación por páginas; un caso, si tiene respuesta.</p>
 <p><b>Páginas:</b> ${hp} rehechas de ${np} ${progressBar(hp,np)} &nbsp; <b>Casos:</b> ${hc} rehechos de ${nc} ${progressBar(hc,nc)}</p>
 <table><tr><th>Volumen</th><th>Páginas rehechas</th><th>Casos rehechos</th></tr>${p.por_volumen.map(v=>`<tr><td>${esc(v.volumen)}</td><td>${v.paginas_rehechas} de ${v.paginas} ${progressBar(v.paginas_rehechas,v.paginas)}</td><td>${v.casos_rehechos} de ${v.casos} ${progressBar(v.casos_rehechos,v.casos)}</td></tr>`).join('')}</table>
 <p><label><input type="radio" name="q" value="paginas" ${what==='paginas'?'checked':''}> páginas</label><label><input type="radio" name="q" value="casos" ${what==='casos'?'checked':''}> casos de palabras</label><label><input type="checkbox" id="pend" ${pendingOnly?'checked':''}> solo lo que falta</label>
 <span class="gris">En la revisión: «Casos del recorrido» → «Abiertos el 21 en el 8202».</span></p>${list()}
 <h2>2. El respaldo</h2>
 <p>Cada respuesta, hoja o corrección que cambia queda en el diario (<code>${esc(r.diario)}/</code>, versionado), con lo que había y lo que queda, antes de guardarse. Y una copia entera de cada archivo por hora en que cambia (<code>${esc(r.copias)}/</code>: todas las de 48 horas y una por día de antes).</p>
 <table><tr><th>Archivo</th><th>Líneas del diario</th><th>La última</th><th>Copias</th><th>La última</th></tr>${r.archivos.map(a=>`<tr><td>${esc(a.archivo)}</td><td>${a.lineas}</td><td>${esc(a.ultima_linea||'—')}</td><td>${a.copias}</td><td>${esc(a.ultima_copia||'—')}</td></tr>`).join('')}</table>
 <p class="gris">Rehacer un archivo de un momento: <code>python3 respaldo.py --reconstruye revision-pts/decisiones.json --hasta AAAA-MM-DDTHH:MM -o /tmp/decisiones.json</code> (nunca escribe en revision-pts/).</p>
 <h2>3. La capa de GRETIL</h2>
 <p>Desde hoy cada hoja llega sola a la capa al guardarla. De lo guardado antes faltan: <b>${c.nuevas}</b> correcciones nuevas y <b>${c.corregidas}</b> de la capa que tu hoja dice de otra manera.${c.sin_tocar.length?` ${c.sin_tocar.length} no se tocan (la hoja cambia solo parte de una corrección que la capa ya tiene).`:''}${c.descuadres.length?` En ${c.descuadres.length} hojas el texto corregido aún no dice lo mismo que la hoja (correcciones retiradas, entre otras).`:''}</p>
 <p><button id="lleva" ${c.nuevas+c.corregidas?'':'disabled'}>Llevar todas las hojas a la capa</button> <span id="dicho" class="gris"></span></p>
 <p class="gris">El XML no se regenera solo: <code>python3 colacionada.py --todos</code> (unos 25 minutos).</p>`;
 document.querySelectorAll('input[name=q]').forEach(r=>r.onchange=()=>{what=r.value;render()});
 $('pend').onchange=()=>{pendingOnly=$('pend').checked;render()};
 $('lleva').onclick=async()=>{$('lleva').disabled=true;$('dicho').textContent='Llevando…';
  const r=await (await fetch('/api/recovery/capa',{method:'POST',body:'{}'})).json();
  if(r.error){$('dicho').textContent='NO SE ESCRIBIÓ: '+r.error;$('lleva').disabled=false;return}
  $('dicho').textContent=`Escrito: ${r.nuevas} nuevas, ${r.corregidas} corregidas.`;load()}}
async function load(){D=await (await fetch('/api/recovery')).json();if(D.error){$('todo').textContent='Error: '+D.error;return}render()}
load();
