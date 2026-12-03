let D=null,active=0,R=null;
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const RES={'lee la errónea':'r-err','lee la buena':'r-bue','lee otra cosa':'r-otra','ambigua':'r-amb','no ubicada':'r-no','nota no leída':'r-no'};
const visibleCases=()=>D.casos.map((c,i)=>i).filter(i=>(!document.getElementById('solo').checked||!D.casos[i].respuesta.estado||i===active)&&(!filter()||(filter()=='__muestra'?!!D.casos[i].propuesta:D.casos[i].resultado===filter())));
const filter=()=>document.getElementById('filtro').value;
async function load(){D=await (await fetch('/api/dop/lista')).json();
 const f=document.getElementById('filtro');const count={};for(const c of D.casos)count[c.resultado]=(count[c.resultado]||0)+1;
 const nm=D.casos.filter(c=>c.propuesta).length;
 f.innerHTML='<option value="">todos los resultados</option>'+(nm?`<option value="__muestra">muestra para medir la propuesta automática (${nm})</option>`:'')+Object.keys(RES).filter(k=>count[k]).map(k=>`<option value="${esc(k)}">${esc(k)} (${count[k]})</option>`).join('');
 const q=new URLSearchParams(location.search).get('id');const j=q?D.casos.findIndex(c=>c.id===q):-1;
 const i=D.casos.findIndex(c=>!c.respuesta.estado);active=j>=0?j:(i<0?0:i);render();}
// Mark supplied forms with their classes, without overlap.
function highlight(text,forms){const t=String(text??'');const ranges=[];
 for(const [w,cl] of forms){if(!w)continue;let i=t.indexOf(w);while(i>=0){if(!ranges.some(r=>i<r[1]&&r[0]<i+w.length))ranges.push([i,i+w.length,cl]);i=t.indexOf(w,i+w.length);}}
 ranges.sort((a,b)=>a[0]-b[0]);let o='',k=0;for(const [a,b,cl] of ranges){o+=esc(t.slice(k,a))+`<span class="${cl}">${esc(t.slice(a,b))}</span>`;k=b;}return o+esc(t.slice(k));}
function formsFor(n){return [...(n.erroneas||[n.erronea]).map(x=>[x,'f-err']),...(n.buenas||(n.buena?[n.buena]:[])).map(x=>[x,'f-bue'])];}
function pageNumber(r){const t=r.texto,u=r.ubicacion,B=u.bandas||[];const S=u.estado=='ubicada'&&u.fin>u.ini?[[u.ini,u.fin]]:(u.sitios||[]);
 const cuts=new Set([0,t.length]);for(const x of [...B,...S]){cuts.add(x[0]);cuts.add(x[1]);}if(r.fin_de_pagina)cuts.add(r.fin_de_pagina);
 const c=[...cuts].sort((a,b)=>a-b);let o='';
 for(let i=0;i<c.length-1;i++){const a=c[i],z=c[i+1];let x=esc(t.slice(a,z));
  if(S.some(m=>m[0]<=a&&z<=m[1]))x='<mark>'+x+'</mark>';else if(B.some(b=>b[0]<=a&&z<=b[1]))x='<span class="banda">'+x+'</span>';
  if(r.fin_de_pagina&&a>=r.fin_de_pagina)x='<span class="sig">'+x+'</span>';o+=x;}
 return o;}
// Cone's statement, in Spanish.
const VIEW={'wr':'lectura errónea','prob. wr':'probablemente errónea','perhaps wr':'quizá errónea','possibly wr':'posiblemente errónea'};
// How the program located the passage in the copy.
const MET={'contexto a los dos lados':'por las palabras que Cone cita antes y después de la forma',
 'contexto de un lado':'por las palabras que Cone cita a un solo lado de la forma',
 'contexto de un lado, la copia trae otra cosa':'por las palabras que Cone cita a un lado; en ese hueco la copia trae otra palabra',
 'forma en la línea':'buscando la forma en la línea que cita Cone (sin palabras de contexto)',
 'tema de la forma en la línea':'buscando en la línea que cita Cone la misma palabra con otra terminación',
 'parecida en la línea citada':'buscando en la línea que cita Cone la palabra más parecida, que no es idéntica: compruébalo'};
function done(c,n,u){
 if(!n.leida)return `<p class="hecho r-no">El programa no supo leer esta nota de Cone (${esc(n.motivo||'')}). Léela arriba y, si hay errata, escribe la marca con «editar la página».</p>`;
 if(u.estado=='no ubicada')return `<p class="hecho r-no"><b>No se halló el sitio</b> en la copia: ${esc(u.motivo)}. Búscalo en la página y usa «editar la página».</p>`;
 if(u.estado=='ambigua')return `<p class="hecho r-amb"><b>Hay más de un sitio posible</b> (${esc(u.motivo)}; en amarillo en la página). El programa no elige: usa «editar la página».</p>`;
 const what={erronea:'es la forma que Cone da por <b>errónea</b>: la copia tiene la errata',buena:'es la forma que Cone da por <b>buena</b>: la copia ya está bien ahí',otra:u.lee_de&&u.lee_de.length?'es lo que, según Cone, leen '+esc(u.lee_de.join(', ')):'no es ni la errónea ni la buena de Cone'}[u.lee];
 const copy=(u.copia||'').replace(/\s+/g,' ');
 return `<p class="hecho ${RES[c.resultado]}">En la línea ${u.linea} la copia lee <b>«${esc(copy)}»</b>, que ${what}.${u.linea!=u.linea_cone?` (Ojo: Cone cita la línea ${u.linea_cone}.)`:''}</p><p class="ayuda">Sitio hallado ${esc(MET[u.metodo]||u.metodo)}.</p>`;}
function section(t){return `<p class="sec">${t}</p>`;}
async function render(){
 const n=D.casos.filter(c=>c.respuesta.estado).length,automatic=D.casos.filter(c=>c.respuesta.origen=='automática').length;
 document.getElementById('cuenta').textContent=`${n} de ${D.casos.length} respondidas (${n-automatic} por ti, ${automatic} solas)`;
 const visibleItems=visibleCases();if(!visibleItems.includes(active)&&visibleItems.length)active=visibleItems[0];
 document.getElementById('lista').innerHTML=`<p class="ayuda">Cada caso: la cita de Cone, la forma que da por errónea y, debajo, qué lee nuestra copia en ese sitio.</p>`+visibleItems.map(i=>{const c=D.casos[i];return `<div class="caso${i==active?' act':''}" onclick="visibleEntry(${i})">${esc(c.cita)} <b>${esc(c.erronea)}</b>${c.respuesta.estado?(c.respuesta.estado=='correccion'&&c.respuesta.origen=='automática'?`<span class="est auto">corregida (sola)</span>`:`<span class="est ${{correccion:'ok',manual:'man',ya_bien:'auto',ok:'ok'}[c.respuesta.estado]||'er'}">${{correccion:'corregida',error:'error',manual:'a mano',ya_bien:'ya bien (sola)',ok:'lectura ok'}[c.respuesta.estado]}</span>`):''}<br><span class="res ${RES[c.resultado]}">${esc(c.resultado)}</span></div>`}).join('');
 const c=D.casos[active];if(!c){document.getElementById('panel').innerHTML='ningún caso';return;}
 document.getElementById('panel').innerHTML='cargando…';
 document.querySelector('.caso.act')?.scrollIntoView({block:'nearest'});
 const r=await (await fetch('/api/dop/caso?id='+c.id)).json();
 if(D.casos[active].id!==c.id)return;
 R=r;
 const f=r.nota,u=r.ubicacion,sub=f.lema&&f.lema!==f.articulo?` › subentrada <b>${esc(f.lema)}</b>`:'';
 const eds=x=>(x||[]).join(', ');
 const er=(f.erroneas||[f.erronea]).filter(Boolean).join(' / '),goodReading=(f.buenas||(f.buena?[f.buena]:[])).join(' / ');
 const copy=u.estado=='ubicada'&&u.copia?u.copia.replace(/\s+/g,' ').replace(/-\s+/g,''):'';
 const answer=c.respuesta;
 const goodView=answer.estado=='correccion'?answer.texto:(f.buena||'');
 const errorView=answer.estado=='error'?answer.texto:(copy||f.erronea||'');
 document.getElementById('panel').innerHTML=`<p class="tit">${esc(f.cita.texto)} <span class="ayuda">(${esc(r.libro)}, página ${r.pagina}, línea ${f.cita.linea}${f.cita.verso?', en verso':''})</span></p>
 ${section('1 · Lo que escribe Cone (copiado tal cual del DOP)')}
 <p class="donde">Artículo del diccionario: <b>${esc(f.articulo||'')}</b>${sub}. Su juicio: <b>${esc(f.veredicto||'')}</b>${VIEW[f.veredicto]?` = ${VIEW[f.veredicto]}`:''}.</p>
 <div class="nota">${highlight(f.nota,formsFor(f))}</div>
 ${f.leida?`${section('2 · Lo que el programa entiende de esa nota (lectura automática: compruébala con el texto de arriba)')}
 <p class="cone">Forma que Cone da por <b>errónea</b>: <span class="f-err">${esc(er)}</span> — la leen: ${esc(eds(f.ediciones_erroneas))||'—'}<br>
 ${f.buena?`Forma que Cone da por <b>buena</b>: <span class="f-bue">${esc(goodReading)}</span>${f.ediciones_buenas&&f.ediciones_buenas.length?' — la leen: '+esc(eds(f.ediciones_buenas)):''}`:'Cone <b>no dice</b> cuál es la forma buena.'}${f.parcial?`<br>Cone escribe solo un trozo de la palabra.`:''}</p>
 ${!f.buena&&f.otras&&f.otras.length?`<p class="donde">Lo que leen las otras ediciones, según Cone: ${f.otras.map(o=>`${esc(o.eds.join(', '))} <b>${esc(o.lectura)}</b>`).join('; ')}</p>`:''}
 ${f.cita_expandida?`<p class="donde">Cone abrevia con «~» la palabra del artículo. El texto que cita, con la palabra repuesta: ${highlight(f.cita_expandida,formsFor(f))}</p>`:''}`:''}
 ${section('3 · Lo que trae nuestra copia de la PTS (GRETIL) en ese sitio')}
 ${done(c,f,u)}
 ${otherHtml(r.otras)}
 ${c.propuesta?`<p class="hecho r-amb"><b>Caso de la muestra.</b> Responde como siempre. Tu respuesta se comparará después con la que daría el programa solo, que no se muestra aquí para no influirte.</p>`:''}
 ${section('4 · Tu respuesta (solo se guarda; no cambia la copia ni nada más)')}
 <div class="resp"><label>Si la copia tiene una errata y sabes la lectura correcta, escríbela aquí (viene rellena con la buena de Cone):</label>
 <div class="botones"><input type="text" id="texto" value="${esc(goodView)}" oninput="previous()"> <button class="ok" onclick="answerCase('correccion')">guardar corrección</button> <span class="fmt" id="p-ok"></span></div>
 <label>Si es errata pero no hay lectura correcta que dar, la forma errónea (viene rellena con lo que lee la copia en el sitio${copy?'':'; sin sitio, con la errónea de Cone'}):</label>
 <div class="botones"><input type="text" id="texto-er" value="${esc(errorView)}" oninput="previous()"> <button class="er" onclick="answerCase('error')">guardar error sin corrección</button> <span class="fmt" id="p-er"></span></div>
 <label>Si la lectura de la copia está bien (no se enmienda ni se rechaza; no se guarda marca):</label>
 <div class="botones"><button class="ok" onclick="answerCase('ok')">la lectura está ok</button></div>
 <label>Si el sitio está mal hallado o hay que marcar otra cosa, escribe tú las marcas en la página:</label>
 <div class="botones"><button onclick="edit()">editar la página</button>
 ${answer.estado?`<button onclick="answerCase('')">quitar ${answer.origen=='automática'?'la respuesta automática':'mi respuesta'}</button>${answer.formato?` <span class="ayuda">guardado: </span><span class="fmt">${esc(answer.formato)}</span>`:''}`:''}</div>
 ${answer.estado=='ya_bien'?`<p class="donde">Respondida sola, no por ti: la copia ya lee en el sitio la forma que Cone da por buena. No se guarda ninguna marca. Si no estás de acuerdo, quítala o responde con otro botón.</p>`:''}
 ${answer.estado=='correccion'&&answer.origen=='automática'?`<p class="donde">Corregida sola, no por ti (riesgo nulo: Cone dice «wr» a secas con una sola forma buena entera, la copia lee su errónea letra por letra en su línea, una sola vez en la página, y con el mismo número de palabras). Si no estás de acuerdo, quítala o responde con otro botón.</p>`:''}
 ${answer.estado=='manual'?`<p class="donde">Marcas escritas a mano: ${(answer.marcas||[]).map(m=>`<b>${esc(m.marca)}</b> (p. ${m.pagina}, línea ${m.linea})`).join('; ')}</p>`:''}</div>
 ${section(`5 · Nuestra copia, ${esc(r.libro)} p. ${r.pagina}`)}
 <p class="ayuda">Sombreado azul: la línea ${u.linea_cone} que cita Cone · amarillo: la palabra hallada${r.texto&&r.fin_de_pagina<r.texto.length?` · en gris, tras la raya: el comienzo de la p. ${r.pagina+1}`:''}</p>
 ${r.texto?`<div class="pag" id="pag">${pageNumber(r)}</div>`:'<p class="ayuda">la copia no tiene esta página</p>'}
 ${section('6 · El escaneo de la edición impresa de la PTS, la misma página')}
 <img src="/dop/escaneo?facs=${encodeURIComponent(r.facs)}" onerror="this.replaceWith(document.createTextNode('sin escaneo'))">`;
 previous();
 document.querySelector('.pag mark, .pag .banda')?.scrollIntoView({block:'center'});
 window.scrollTo(0,0);}
function previous(){const a=document.getElementById('texto'),b=document.getElementById('texto-er');if(!a)return;
 document.getElementById('p-ok').textContent=a.value.trim()?'se guardará: {'+a.value.trim()+':dop}':'';
 document.getElementById('p-er').textContent=b.value.trim()?'se guardará: {{'+b.value.trim()+':dop}}':'';}
function visibleEntry(i){active=i;render();}
// Manual editing: the page in a text area, with marks entered by the user.
function edit(){const c=D.casos[active];const p=document.getElementById('pag');if(!p||!R)return;
 const t=c.respuesta.estado=='manual'&&c.respuesta.hoja?c.respuesta.hoja:R.texto;
 p.outerHTML=`<div id="edicion"><div class="botones"><button onclick="wrap('{',':dop}')" title="envuelve lo seleccionado">{ … :dop}</button>
 <button onclick="wrap('{{','}}')" title="envuelve lo seleccionado">{{ … }}</button>
 <button class="ok" onclick="saveSheet()">guardar la página</button> <button onclick="render()">cancelar</button>
 <span class="ayuda">Ctrl+Enter guarda · Esc cancela · se guarda solo lo que escribes; la copia no cambia</span></div>
 <textarea id="hoja" spellcheck="false"></textarea></div>`;
 const h=document.getElementById('hoja');h.value=t;
 const u=R.ubicacion;const i=u&&u.estado=='ubicada'?u.ini:-1;
 h.focus();if(i>=0){h.setSelectionRange(i,u.fin);const l=t.slice(0,i).split('\n').length;h.scrollTop=Math.max(0,(l-6)*h.scrollHeight/t.split('\n').length);}
 h.addEventListener('keydown',ev=>{if(ev.key=='Enter'&&ev.ctrlKey){ev.preventDefault();saveSheet();}if(ev.key=='Escape')render();});}
function wrap(a,z){const h=document.getElementById('hoja');if(!h)return;const i=h.selectionStart,j=h.selectionEnd;
 h.setRangeText(a+h.value.slice(i,j)+z,i,j,'end');h.focus();if(i==j)h.setSelectionRange(i+a.length,i+a.length);}
async function saveSheet(){const c=D.casos[active];const sheet=document.getElementById('hoja').value;
 const r=await (await fetch('/api/dop/responde',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:c.id,estado:'manual',hoja: sheet})})).json();
 if(r.error){alert(r.error);return;}
 c.respuesta={estado:'manual',texto:r.formato,formato:r.formato,hoja: sheet,marcas:r.marcas};render();}
const ED={'Bᵉ':'Birmana (VRI)','Cᵉ':'Cingalesa (BJT)','Sᵉ':'Tailandesa'};
function otherHtml(O){if(!O||!O.length)return '';
 const row=o=>{const n=ED[o.sigla]||o.sigla;
  if(o.estado=='hallada'||o.estado=='varios')return `<tr><td><b>${esc(o.sigla)}</b> <span class="ayuda">${esc(n)}</span></td><td>${esc(o.antes||'')} <b class="f-otra">${esc(o.lee)||'<i>(nada)</i>'}</b> ${esc(o.despues||'')}</td><td class="ayuda">${esc(o.cita||'')}${o.estado=='varios'?`<br><span class="r-amb">hay otro sitio que encaja igual de bien y lee otra cosa${o.otras_citas?': '+esc(o.otras_citas.join(', ')):''}; compruébalo</span>`:''}</td></tr>`;
  return `<tr><td><b>${esc(o.sigla)}</b> <span class="ayuda">${esc(n)}</span></td><td colspan="2" class="ayuda">no encontrado${o.motivo?': '+esc(o.motivo):''}${o.cita?' ('+esc(o.cita)+')':''}</td></tr>`;};
 return `<p class="donde"><b>Lo que leen las otras ediciones en ese sitio.</b> En negrita, la palabra del sitio; a los lados, sus vecinas. El sitio lo halla el programa por el contexto de nuestra copia, sin mirar los escaneos: puede caer en otra repetición de una fórmula. Las tres vienen en notación común (la tailandesa y la cingalesa, en minúsculas).</p>
 <table class="otras"><tr><th>Edición</th><th>Texto en el sitio</th><th>Dónde</th></tr>${O.map(row).join('')}</table>`;}
async function answerCase(e){const c=D.casos[active];const text=(document.getElementById(e=='error'?'texto-er':'texto')?.value||'').trim();
 const r=await (await fetch('/api/dop/responde',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:c.id,estado:e,texto: text})})).json();
 if(r.error){alert(r.error);return;}
 c.respuesta=e?{estado:e,texto:e=='ok'?'':(text||c.erronea),formato:r.formato}:{};
 if(e){const visibleItems=visibleCases();const nextIndex=visibleItems.find(i=>i>active&&!D.casos[i].respuesta.estado);if(nextIndex!==undefined)active=nextIndex;}render();}
document.getElementById('solo').addEventListener('change',render);
document.getElementById('filtro').addEventListener('change',render);
document.addEventListener('keydown',ev=>{if(['INPUT','SELECT','TEXTAREA'].includes(ev.target.tagName))return;
 const visibleItems=visibleCases(),k=visibleItems.indexOf(active);
 if(ev.key=='j'&&k<visibleItems.length-1){active=visibleItems[k+1];render();}if(ev.key=='k'&&k>0){active=visibleItems[k-1];render();}});
load();
