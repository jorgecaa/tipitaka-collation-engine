
let reviewCases=[],current=null,selected=null,data=null;
const e=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const plainText=w=>w.toLowerCase().replace(/ṁ/g,'ṃ').normalize('NFD').replace(/[̀-ͯ]/g,'').replace(/[^a-z]/g,'');
function highlight(text,keys){return text.split(/(\s+)/).map(w=>{const p=plainText(w);return p.length>2&&keys.has(p)?`<mark>${e(w)}</mark>`:e(w)}).join('')}
try{if(localStorage.ayudaCerrada==='1')document.getElementById('ayuda').open=false}catch(x){}
document.getElementById('ayuda').addEventListener('toggle',function(){try{localStorage.ayudaCerrada=this.open?'0':'1'}catch(x){}});
const REASONS={
 'no pasa la barra':c=>`El programa propuso la hoja <b>${e(c.asignada_titulo||c.asignada||'—')}</b>, pero solo comparte el <b>${Math.round((c.propio||0)*100)} %</b> de las palabras de la VRI (hace falta un 50 %). O la propuesta es otra hoja, o esa hoja no contiene toda la unidad.`,
 'un vecino empata o gana':c=>`El programa propuso la hoja <b>${e(c.asignada_titulo||c.asignada||'—')}</b> (${Math.round((c.propio||0)*100)} % de palabras en común), pero una hoja vecina comparte tanto o más (${Math.round((c.vecino||0)*100)} %): las dos tienen casi el mismo texto, y el porcentaje no las distingue. Abre «En qué difiere de la VRI» en cada tarjeta para ver en qué palabras se distingue cada una del texto de la VRI.`,
 'sin hoja en el índice':c=>`El programa no encontró ninguna entrada del índice de la cingalesa con un título parecido al de esta unidad.`};
async function load(){reviewCases=(await (await fetch('/api/cehojas/lista')).json()).casos;
 if(!reviewCases.length){document.getElementById('avance').textContent='';document.getElementById('caso').innerHTML='<p style="font-size:1.1em;color:#555;margin:24px 0">Nada por revisar: la cola está vacía (se construye con <code>python3 revisa_ce_hojas.py --construir</code>).</p>';return}
 openCase(current||(reviewCases.find(c=>!c.decision)||reviewCases[0]).id)}
function renderNavigation(){
 const answeredCount=reviewCases.filter(c=>c.decision).length;
 document.getElementById('avance').textContent=`Respondidas: ${answeredCount} de ${reviewCases.length}. Verde = hoja elegida, naranja = la cingalesa no la trae, amarillo = dudoso.`;
 document.getElementById('nav').innerHTML=reviewCases.map(c=>`<button title="${c.decision?({hoja:'Hoja elegida',ausente:'La cingalesa no la trae',dudoso:'No estoy seguro'})[c.decision.estado]:'sin responder'}" class="${c.decision?c.decision.estado:''} ${c.id===current?'actual':''}" onclick="openCase('${e(c.id)}')">${e(c.id)}</button>`).join('')}
function neighbor(v,role){if(!v)return '';return `<div><b>${role}:</b> ${e(v.id)} ${e(v.titulo)}${v.hoja?` → ya situada en <b>${e(v.titulo_hoja)}</b> (${e(v.hoja)})`:' → sin hoja'}</div>`}
function card(h,keys,c){
 const pc=Math.round((h.solape||0)*100),cls=pc>=50?'alto':pc>=25?'medio':'bajo';
 const ratio=h.palabras&&c.palabras?h.palabras/c.palabras:1;
 const notice=(ratio>2||ratio<0.5)?` · <span style="color:var(--rojo)">el tamaño no cuadra (la VRI tiene ${c.palabras} palabras, esta hoja ${h.palabras})</span>`:` · tamaño parecido (VRI ${c.palabras}, hoja ${h.palabras} palabras)`;
 return `<div class="cand ${h.clave===c.asignada?'asig':''} ${selected&&h.clave===selected.clave?'elegida':''}" data-k="${e(h.clave)}">
  <h3>${e(h.titulo)}</h3>
  <div><span class="ins ${cls}">${pc} % de palabras en común</span>${h.clave===c.asignada?'<span class="ins prop">propuesta del programa</span>':''}</div>
  <div class="dato">Empieza en la página ${h.pagina} del archivo ${e(h.archivo)}${notice}</div>
  <div class="dato">Título en la cingalesa: <b>${e(h.titulo)}</b> · en su índice: ${e(numberLines(h.clave))}</div>
  <div class="txt">${highlight(h.texto||'',keys)}</div>
  ${differences(h)}
  <button class="elige" onclick='choose(${JSON.stringify(h).replace(/'/g,"&#39;")})'>✓ Es esta hoja</button>
  <button onclick="more(this)">Ver más texto</button>
  <button onclick="viewer('${e(h.archivo)}',${h.pagina})">Abrir en el visor (moverme por las páginas)</button>
  <button onclick="viewImage(this,'/ce-hojas/escaneo?f=${encodeURIComponent(h.archivo)}&p=${h.pagina}')">Ver escaneo</button>
  <img alt="escaneo de la página ${h.pagina}">
 </div>`}
function numberLines(k){const p=k.split('-').slice(2);return p.length?p.map((x,i)=>i===p.length-1?`nº ${x}`:`grupo ${x}`).join(', '):k}
function differences(h){const d=h.diferencias||[];if(!d.length)return '<div class="dif"><b>Mismo texto que la VRI</b>, palabra a palabra.</div>';
 const row=x=>x.mas?`<li class="s">… y ${x.mas} diferencias más</li>`:
  !x.n_vri?`<li>solo en la cingalesa (${x.n_ce} palabra${x.n_ce>1?'s':''}): «${e(x.ce)}${x.n_ce>20?' …':''}»</li>`:
  !x.n_ce?`<li>solo en la VRI (${x.n_vri} palabra${x.n_vri>1?'s':''}): «${e(x.vri)}${x.n_vri>20?' …':''}»</li>`:
  `<li>VRI «${e(x.vri)}» — cingalesa «${e(x.ce)}»</li>`;
 return `<details class="dif"><summary>En qué difiere de la VRI (${d.filter(x=>!x.mas).length}${d.some(x=>x.mas)?'+':''} sitios)</summary><ul>${d.map(row).join('')}</ul></details>`}
function more(b){const t=b.parentNode.querySelector('.txt');t.classList.toggle('largo');b.textContent=t.classList.contains('largo')?'Ver menos texto':'Ver más texto'}
function viewImage(b,src){const im=b.parentNode.querySelector('img');if(im.style.display==='block'){im.style.display='none';b.textContent='Ver escaneo';return}
 im.onerror=()=>{im.style.display='none';b.textContent='Sin escaneo de esta página'};im.onclick=()=>im.classList.toggle('grande');im.src=src;im.style.display='block';b.textContent='Ocultar escaneo'}
function choose(h){selected=h;
 document.querySelectorAll('.cand').forEach(x=>x.classList.toggle('elegida',x.dataset.k===h.clave));renderProgressBar()}
function renderProgressBar(){const d=(data&&data.decision)||{};
 document.getElementById('barra').innerHTML=`
  <div class="eleg">${selected?`Hoja elegida: <b>${e(selected.titulo)}</b> <span class="s">(${e(selected.clave)})</span>`:`<span class="s">Ninguna hoja elegida todavía.</span>`}
   <span id="msg">${d.estado?` · Guardado: ${({hoja:'hoja '+e(d.hoja),ausente:'la cingalesa no la trae',dudoso:'no estoy seguro'})[d.estado]}`:''}</span></div>
  <button class="b-si" ${selected?'':'disabled'} onclick="save('hoja')">Guardar hoja</button>
  <button class="b-no" onclick="save('ausente')" title="La unidad no está en la edición cingalesa">La cingalesa no la trae</button>
  <button class="b-duda" onclick="save('dudoso')" title="Queda pendiente; no se aplica nada">No estoy seguro</button>
  <textarea id="f_nota" placeholder="Nota (opcional)">${e(d.nota||'')}</textarea>`}
async function find(){const q=document.getElementById('f_q').value;
 const r=await (await fetch('/api/cehojas/busca?q='+encodeURIComponent(q))).json();
 document.getElementById('res').innerHTML=r.length?r.map(x=>`<div class="cand" data-k="${e(x.clave)}"><h3>${e(x.titulo)}</h3><div class="dato">${e(x.clave)} · página ${x.pagina} del archivo ${e(x.archivo)}</div><div class="txt"></div>
  <button class="elige" onclick='choose(${JSON.stringify(x).replace(/'/g,"&#39;")})'>✓ Es esta hoja</button> <button onclick="viewSheet('${e(x.clave)}',this)">Ver su texto</button> <a class="s" href="/ce-hojas/escaneo?f=${encodeURIComponent(x.archivo)}&p=${x.pagina}" target="_blank">escaneo</a></div>`).join(''):'<i class="s">Nada con ese título.</i>'}
async function viewSheet(k,b){const h=await (await fetch('/api/cehojas/hoja?clave='+encodeURIComponent(k))).json();
 b.parentNode.querySelector('.txt').textContent=h.texto}
async function openCase(id){current=id;renderNavigation();
 const c=data=await (await fetch('/api/cehojas/caso?id='+encodeURIComponent(id))).json();const d=c.decision||{};
 const assignment=c.candidatas.find(h=>h.clave===c.asignada);c.asignada_titulo=assignment?assignment.titulo:'';
 selected=d.estado==='hoja'?(c.candidatas.find(h=>h.clave===d.hoja)||{clave:d.hoja,titulo:d.hoja}):null;
 const keys=new Set(c.principio.split(/\s+/).map(plainText).filter(p=>p.length>2));
 const order=[...c.candidatas].sort((a,b)=>(b.solape||0)-(a.solape||0));
 document.getElementById('caso').innerHTML=`
 <div class="cab"><h2>${e(c.id)} · ${e(c.titulo)}</h2>
  <div class="s">Archivo de la VRI ${e(c.archivo)} · la unidad tiene ${c.palabras} palabras</div>
  ${c.por_pagina?`<div class="porque" style="background:#fde8e6;border-color:var(--rojo)"><b>Cuidado: el texto de la VRI de esta unidad no está bien cortado.</b> La tabla no le da párrafo, así que se corta por la página impresa birmana donde empieza la unidad, no por donde empieza su texto. El principio que ves puede ser el final de la unidad anterior, y el final puede quedarse corto. Compara las hojas con el texto propio de la unidad, no con todo el cuadro azul. Esta unidad es de las que se corregirán al situar su palabra de inicio exacta (paso B3); conviene responderla después de eso.</div>`:''}
  <div class="porque"><b>Por qué te lo pregunto:</b> ${(REASONS[c.estado]||(()=>e(c.estado)))(c)}</div>
  <div class="sec">${neighbor(c.anterior,'Unidad anterior en la VRI')}${neighbor(c.siguiente,'Unidad siguiente en la VRI')}</div>
  <div class="s" style="margin-top:4px">Las unidades siguen el orden del libro: esta debería estar entre la hoja de la anterior y la de la siguiente.</div></div>
 <div class="dos">
  <div class="vri"><h3>Unidad en la VRI</h3><div class="s">Título en la VRI: <b>${e(c.titulo)}</b></div><button onclick="initialViewer()" style="font:inherit;font-size:.9em;margin:4px 0">Abrir el visor de la cingalesa</button>${c.entero?`<div class="e">texto entero (${c.palabras} palabras)</div>${e(c.entero)}`:`<div class="e">principio</div>${e(c.principio)}<div class="e">final</div>${e(c.final)}`}</div>
  <div><div class="cands">${order.length?order.map(h=>card(h,keys,c)).join(''):'<i>No hay hojas candidatas: búscala por su título abajo.</i>'}</div>
   <div class="busca"><b>¿Ninguna es la correcta?</b> Busca otra hoja por su título: <input id="f_q" size="22" placeholder="p. ej. Temiya"> <button onclick="find()">Buscar</button><div id="res"></div></div></div>
 </div>`;
 renderProgressBar()}
async function save(setStatus){
 const r=await fetch('/api/cehojas/guarda',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:current,estado: setStatus,hoja:selected?selected.clave:'',nota:document.getElementById('f_nota').value})});
 const j=await r.json();
 if(j.error){document.getElementById('msg').textContent=' · No se guardó: '+j.error;return}
 reviewCases=(await (await fetch('/api/cehojas/lista')).json()).casos;
 const nextIndex=reviewCases.find(c=>!c.decision);
 if(nextIndex)openCase(nextIndex.id);else{renderNavigation();data.decision=j;renderProgressBar();document.getElementById('msg').textContent=' · Guardado. Ya están respondidos los '+reviewCases.length+' casos.'}}
let V={archivo:null,pagina:null,claves:new Set(),archivos:null};
async function initialViewer(){
 const c=data,h=c.candidatas.find(x=>x.clave===c.asignada)||[...c.candidatas].sort((a,b)=>(b.solape||0)-(a.solape||0))[0];
 if(h)viewer(h.archivo,h.pagina);else viewer(V.archivo||'kn-khp',V.pagina||2)}
async function viewer(file,pageNumber){
 if(!V.archivos)V.archivos=await (await fetch('/api/cehojas/archivos')).json();
 V.claves=new Set(((data&&data.principio)||'').split(/\s+/).map(plainText).filter(p=>p.length>2));
 const r=await fetch(`/api/cehojas/pagina?f=${encodeURIComponent(file)}&p=${pageNumber}`);
 const d=await r.json();if(d.error){alert(d.error);return}
 V.archivo=d.archivo;V.pagina=d.pagina;
 const el=document.getElementById('visor');el.classList.add('abierto');
 const nav=(p,t)=>p==null?`<button disabled>${t}</button>`:`<button onclick="viewer('${e(d.archivo)}',${p})">${t}</button>`;
 el.innerHTML=`
  <div class="cab2">
   <b>Cingalesa</b>
   <select onchange="viewer(this.value,0)">${V.archivos.map(a=>`<option value="${e(a.archivo)}" ${a.archivo===d.archivo?'selected':''}>${e(a.archivo)}</option>`).join('')}</select>
   ${nav(d.anterior,'◀ página anterior')} <b>página ${d.pagina}</b> <span class="s">(de ${d.primera} a ${d.ultima}; avanza de dos en dos)</span> ${nav(d.siguiente,'página siguiente ▶')}
   <label>ir a <input id="v_ir" type="number" value="${d.pagina}" onkeydown="if(event.key==='Enter')viewer('${e(d.archivo)}',+this.value)"></label>
   <button onclick="viewer('${e(d.archivo)}',+document.getElementById('v_ir').value)">Ir</button>
   <button onclick="document.getElementById('visor').classList.remove('abierto')" style="margin-left:auto">✕ Cerrar</button>
  </div>
  <div class="cuerpo2">
   <div><img alt="escaneo" onclick="this.classList.toggle('grande')" onerror="this.outerHTML='<i>Sin escaneo de esta página.</i>'" src="/ce-hojas/escaneo?f=${encodeURIComponent(d.archivo)}&p=${d.pagina}"></div>
   <div>
    ${d.inicios.map(i=>`<div class="ini">Aquí empieza la hoja <b>${e(i.titulo)}</b> <span class="s">(${e(i.clave)})</span> <button onclick='choose(${JSON.stringify({clave:i.clave,titulo:i.titulo}).replace(/'/g,"&#39;")})'>✓ Es esta hoja</button></div>`).join('')}
    ${d.entradas.map(x=>`<div class="ent ${x.cuerpo?'':(/heading|centered|title/.test(x.tipo)?'titulo':'pie')}">${highlight(x.texto,V.claves)}</div>`).join('')}
   </div>
  </div>`}
document.addEventListener('keydown',ev=>{const el=document.getElementById('visor');
 if(!el.classList.contains('abierto')||/INPUT|TEXTAREA|SELECT/.test((ev.target||{}).tagName||''))return;
 if(ev.key==='Escape')el.classList.remove('abierto');
 const b=[...el.querySelectorAll('.cab2 button')];
 if(ev.key==='ArrowLeft'&&b[0]&&!b[0].disabled)b[0].click();
 if(ev.key==='ArrowRight'&&b[1]&&!b[1].disabled)b[1].click()});
load();
