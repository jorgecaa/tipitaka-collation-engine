
const $=id=>document.getElementById(id), esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const showLines=text=>text.replace(/\r\n?|\n/g,'\\n');
const readBook=()=>$('libro').value.replace(/\\n/g,'\n');
let reasons=[],L=[],I={},view=[],k=0,reviewCase=null,dictionaries=[],dictionary='cpd',word='',dpdWeb='';
const isUnanswered=x=>x[3]===''||x[3]==='dudoso';        // pending: unanswered or "dudoso" (D3)
let recentAnswers=new Set(),busyFlag=false,armed=null;     // recent answers · response in flight · destructive command awaiting confirmation
const draftMarks={}; let sheetMarks=[], previousText='', sheetLocks=[]; const draftLocks={};   // instances on the edited sheet, and text before the last keystroke
const drafts={}, sheetKey=c=>c.volumen+'|'+c.pagina+'|'+(c.parte||'');   // unsaved edits per sheet
function whereFrom(id,c){const p=id.split('|'),r=p[2]==='ap'?'aparato':p[2]==='gretil'?'gretil':'';const here=c.parte||'';
 return p.slice(0,2).join(' ')+(r===here?'':r==='aparato'?' (en las notas al pie)':r==='gretil'?' (en «GRETIL frente a la base»)':' (en el cuerpo de la página)')}
async function j(u,o){try{const r=await fetch(u,o);return await r.json()}catch(e){return {error:'el servidor no respondió ('+e+')'}}}
const ROUTE_NAMES=['Palabras del texto','Notas al pie','GRETIL frente a la base','Páginas leídas por OCR','Correcciones a GRETIL por aprobar','Navegar libremente por las páginas','Lecturas de la PTS con forma imposible','Diferencias que se descartarían: ¿cambian el sentido?'];
// Answer labels for each route, and answers unavailable there.
const VIEWS={coincide:{4:'Aprobadas',5:'Revisadas',3:'Revisadas',6:'Mantenidas',7:'No cambia (se descarta)'},difiere:{4:'Aprobadas con otra lectura',5:'Corregidas'}};
const ONLY={no_lectura:[1],omitir:[6],cambia:[7],errata_testigo:[7],errata_vri:[7]}, EXCLUDED={difiere:[6,7],coincide:[]};
function filterCases(){
 const route=+$('recorrido').value;
 // Applicable "Mostrar" options for this route, with their labels.
 [...$('vista').options].forEach(o=>{const val=o.value;
  const ok=!(ONLY[val]&&!ONLY[val].includes(route))&&!(EXCLUDED[val]&&EXCLUDED[val].includes(route));
  o.hidden=!ok;o.disabled=!ok; if(!o.dataset.n)o.dataset.n=o.textContent;
  o.textContent=(VIEWS[val]&&VIEWS[val][route])||o.dataset.n});
 if($('vista').selectedOptions[0]&&$('vista').selectedOptions[0].hidden)$('vista').value='pend';
 const v=$('vista').value,vol=$('vol').value,scopeValue=$('alcance').value;
 // Short routes (GRETIL, OCR, corrections, readings) do not filter by volume:
 // few cases across scattered volumes; filters from other routes previously hid them.
 // In "GRETIL frente a la base", the checkbox shows excluded cases (resolved or nonreadings).
 const shortRoute=route>=2&&route!==5,withoutNoise=route>=3; $('irpag').style.display=route===5?'':'none';
 $('f_alc').style.display=route&&route!==5?'none':''; $('f_vol').style.display=shortRoute?'none':'';
 const hasItems=['f_alc','f_vol'].some(x=>$(x).style.display!=='none'); $('filtrosw').style.display=hasItems?'':'none';
 const active=(!shortRoute&&vol?1:0)+((!route||route===5)&&scopeValue!=='xml'?1:0);
 $('filtrosb').textContent='Filtros'+(active?` (${active})`:'')+' ▾'; $('filtrosb').classList.toggle('activos',active>0);
 const scope=x=>scopeValue==='todos'||(scopeValue==='abiertos'?x[6]:x[4]);
 const withinScope=x=>x[5]===route&&((route&&route!==5)||scope(x));
 const passes=x=>withinScope(x)&&(withoutNoise||x[2]==='')&&(shortRoute||!vol||x[0].startsWith(vol+'|'));
 view=L.filter(x=>passes(x)&&(v==='todas'||(v==='pend'?(isUnanswered(x)||recentAnswers.has(x[0])):x[3]===v)));
 // Cases opened on the 21st through port 8202, in opening order.
 if(scopeValue==='abiertos'&&(!route||route===5))view.sort((a,b)=>a[7]<b[7]?-1:a[7]>b[7]?1:0);
 const h=L.filter(passes),answeredCount=h.filter(x=>!isUnanswered(x)).length;
 $('cuenta').textContent=`${answeredCount} respondidas de ${h.length} · quedan ${h.length-answeredCount}`+(v!=='pend'&&v!=='todas'?` · mostrando ${view.length}`:'');
 // Unanswered cases per route (without the volume filter specific to this route).
 [...$('recorrido').options].forEach((o,r)=>{const n=L.filter(x=>x[5]===r&&isUnanswered(x)&&((r&&r!==5)||scope(x))&&(r>=3||x[2]==='')).length;
  o.textContent=ROUTE_NAMES[r]+(r===1&&!n?' (apagado con las subvariantes)':' · '+n+(r===5?' sin revisar':' pendientes'))});
 reasons=[!shortRoute&&vol?'volumen «'+vol+'»':'',v!=='todas'?'«'+$('vista').selectedOptions[0].textContent+'»':'',!route&&scopeValue!=='todos'?'solo los que tocan una nota del XML':''].filter(Boolean);
}
async function openCase(id){
 saveDraft();
 if(!id){$('forma').textContent='Nada en esta vista';$('dicho').textContent='No hay casos con los filtros puestos'+(reasons.length?': '+reasons.join(', ')+'. Cámbialos arriba a la derecha.':'.');['ref','etq','texto','aparato','parecidas','cotejo','sinmarca','sinimg','dpdweb','dpdlibro'].forEach(x=>$(x).innerHTML='');$('img').style.display='none';reviewCase=null;return}
 const c=await j('/api/caso?id='+encodeURIComponent(id));
 if(c.error){$('dicho').textContent='NO SE PUDO ABRIR EL CASO: '+c.error;return}
 c.marcas=browserSpans(c.texto,c.marcas);
 c.bloqueos=browserSpans(c.texto,c.bloqueos||[]);
 if(c.sigue)c.sigue_marcas=browserSpans(c.sigue,c.sigue_marcas);
 reviewCase=c; const ap=c.parte==='aparato',gr=c.parte==='gretil',oc=c.parte==='ocr',co=c.parte==='correccion',li=c.parte==='libre',le=c.parte==='lectura',sourceValue=c.parte==='descarte';
 fetch('/api/posicion',{method:'POST',body:JSON.stringify({id})});
 $('forma').textContent=c.forma; $('forma').textContent=li?'página '+c.pagina:oc?'página entera':shorten(c.forma)||'(nada)';$('ref').textContent=sourceValue?`${c.volumen} ${c.pagina} · ${c.unidad} · ${c.clase} · ${k+1} de ${view.length} en esta vista`:le?`${c.volumen} ${c.pagina} · nota ${c.nota_n} de ${c.unidad} · lectura de la PTS con una forma imposible · ${k+1} de ${view.length} en esta vista`:li?`${c.volumen} · navegación libre · ${k+1} de ${view.length} en esta vista`:(gr||oc||co)?`${c.volumen} ${c.pagina} · ${k+1} de ${view.length} en esta vista`:ap?`${c.volumen} ${c.pagina} · lectura que el XML toma del aparato de la PTS · ${k+1} de ${view.length} en esta vista`:`${c.volumen} ${c.pagina} · ${c.veces===1?'única vez en los cuatro nikāyas':c.veces+' veces en los cuatro nikāyas'}${c.aqui>1?' · '+c.aqui+' en esta página':''} · ${k+1} de ${view.length} en esta vista`;
 $('titizq').textContent=sourceValue?'La página en nuestra copia de la PTS (solo de contexto)':le?'La página en nuestra copia de la PTS':ap?'Notas al pie de la página, en nuestra copia':(gr||co)?'La página en GRETIL (sin corregir)':oc?'La página leída del escaneo por OCR (sin revisar)':'Nuestra copia de la PTS';
 $('titotra').textContent=ap?'El texto de la página (para situarse)':oc?'':'Notas al pie';
 $('pregunta').innerHTML=sourceValue?`<b>VRI:</b> <span class="gris">…${esc(c.antes.split(' ').slice(-10).join(' '))}</span> <mark style="background:#cfeec4">${esc(c.lema)}</mark> <span class="gris">${esc(c.despues.split(' ').slice(0,6).join(' '))}…</span> &nbsp;·&nbsp; <b>${esc(c.ediciones.join(', '))}:</b> <mark>${esc(c.forma)}</mark> &nbsp;·&nbsp; <span class="gris">${esc(c.clase)}, ${c.apariciones} vez${c.apariciones===1?'':'es'}</span>${c.dpd?` &nbsp;·&nbsp; <b>DPD:</b> <span class="${/OTRO LEMA/.test(c.dpd)?'aviso':'gris'}">${esc(c.dpd)}</span>`:''}${Object.keys(c.diccionarios||{}).length?`<br><b>Diccionarios</b> (qué grafía tienen como entrada): `+Object.entries(c.diccionarios).map(([k,v])=>`${esc(k)}: <span class="gris">${esc(v)}</span>`).join(' · '):''}${c.corpus?`<br><b>Corpus de cada edición:</b> <span class="gris">${esc(c.corpus)}</span>`:''}<br><b>¿Cambia el sentido?</b> Si NO (<kbd>c</kbd>), esta diferencia se descartaría; si SÍ (<kbd>s</kbd>), se conserva. Si una de las dos está mal: la del testigo <kbd>t</kbd>, la de la VRI <kbd>b</kbd>. Si dudas, <kbd>u</kbd>.`:le?'¿Es una errata que conviene omitir <kbd>o</kbd>, o la PTS lo imprime así y se mantiene <kbd>c</kbd>? Arriba a la izquierda está la nota del XML que la publica.':li?'Navegación libre: lee la página contra el libro. Para corregir, edita la hoja <kbd>e</kbd> (queda registrada como corregida). Luego márcala revisada <kbd>c</kbd> o para volver después <kbd>u</kbd>, con una nota si quieres. Ir a otra página: el recuadro de arriba.'
   :oc?'Esta página no está en GRETIL: lo de la izquierda es una lectura automática del escaneo. <b>1.</b> Edita la hoja <kbd>e</kbd> y corrígela entera contra el libro. &nbsp; <b>2.</b> Cuando diga lo que el libro, pulsa «La página está revisada».'
   :co?`GRETIL trae <span id="f2"></span> y, leyendo el escaneo, propongo corregirlo a <b style="font:bold 19px 'Gentium Plus',Georgia,serif;background:#cfeec4;padding:0 5px;border-radius:3px">${esc(c.propuesta)}</b>${c.nota?' — '+esc(c.nota):''}. <b>¿Es eso lo que imprime el libro?</b>`
   :gr?`GRETIL trae <span id="f2"></span> y la base de datos traía «${esc(shorten(c.base)||'(nada)')}». <b>¿Qué imprime el libro ahí?</b>`
   :'¿Qué imprime el libro donde nuestra copia dice <span id="f2"></span>?';
 $('pregunta').innerHTML+=site(c);
 $('si').innerHTML=sourceValue?'No cambia el sentido: se puede descartar <kbd>c</kbd>':le?'Mantenerla: no es errata <kbd>c</kbd>':(oc||li)?'La página está revisada <kbd>c</kbd>':co?'Sí: aprobar la corrección <kbd>c</kbd>':gr?'Lo de GRETIL <kbd>c</kbd>':'Lo mismo: la copia está bien <kbd>c</kbd>';
 $('caja').style.display=(oc||li||le||sourceValue)?'none':''; $('notabox').style.display=(li||le||sourceValue)?'':'none'; $('omitir').style.display=le?'':'none'; $('cambia').style.display=sourceValue?'':'none'; $('err_t').style.display=sourceValue?'':'none'; $('err_b').style.display=sourceValue?'':'none'; $('editar').style.display=(le||sourceValue)?'none':''; $('editar2').style.display=(le||sourceValue)?'none':''; $('nota').value=c.decision&&c.decision.nota||'';
 $('fuente-box').style.display=c.escaneo?'none':''; $('fuente').value=c.decision&&c.decision.fuente||'';
 $('nolectura').style.display=ap?'':'none';
 $('etq').innerHTML=(ap?`<span class="aviso">${esc(c.motivo)}</span> `:'')+(c.ruido?`<span class="aviso">${gr?'apartado':'ruido'}: ${esc(c.ruido)}</span> `:'')+(c.error_dpd?'<span class="aviso">el DPD la tiene como error de ortografía conocido</span>':'')+(c.conservado?'<span class="aviso">ya no sale en la lista nueva; se conserva porque la respondiste</span>':'');
 closeEditor();
 $('corregida').innerHTML=c.corregida?`<div class="par"><b>Hoja corregida por ti</b> · ${c.cambios.length} cambio${c.cambios.length===1?'':'s'}`+(c.copia_cambio?' · <span class="aviso">la copia ha cambiado desde entonces</span>':'')+
   c.cambios.map(x=>`<br><del>${esc(x.copia||'(nada)')}</del> → <ins>${esc(x.libro||'(nada)')}</ins>`).join('')+'</div>':'';
 if(sourceValue)$('corregida').innerHTML=`<div class="par"><b>${esc(c.unidad)}</b> · ${esc(c.clase)} · aparece ${c.apariciones} vez${c.apariciones===1?'':'es'} en el aparato (${esc(c.ediciones.join(', '))})<br><span class="gris">…${esc(c.antes.split(' ').slice(-9).join(' '))}</span> <b>${esc(c.lema)}</b> <span class="gris">${esc(c.despues.split(' ').slice(0,5).join(' '))}…</span><br>La VRI lee <b>${esc(c.lema)}</b>; ${esc(c.ediciones.join(', '))} lee <b>${esc(c.forma)}</b>.</div>`+$('corregida').innerHTML;
 if(le)$('corregida').innerHTML=`<div class="par"><b>${esc(c.unidad)}</b> · nota ${c.nota_n} del XML (${esc(c.archivo)})<br>${esc(c.nota)}<br><span class="gris">Palabra de forma imposible (ni la fonotáctica ni ningún corpus la admiten): <b>${esc(c.marcadas.join(', '))}</b> · ${esc(c.como_es)}</span></div>`+$('corregida').innerHTML;
 $('texto').innerHTML=paint(c.texto,c.marcas,c.bloqueos||[],true); $('aparato').textContent=c.aparato; viewRuler();
 // Word split across this and the next page: show its ending below, with its scan.
 if(c.sigue){let u=c.sigue,o2='',q=0;for(const [a,z] of c.sigue_marcas){o2+=esc(u.slice(q,a))+'<mark>'+esc(u.slice(a,z))+'</mark>';q=z}o2+=esc(u.slice(q));
  $('sigue').innerHTML=`<h3>Sigue en la página ${c.sigue_pagina} <span class="gris">— la palabra empieza al final de esta hoja y termina allí</span></h3><div class="sigue">${o2}</div>`;
  $('sigueimg').innerHTML=c.sigue_escaneo?`<h3>El libro, página ${c.sigue_pagina}</h3><img class="img2" alt="" src="/escaneo?v=${encodeURIComponent(c.volumen)}&p=${c.sigue_pagina}" onclick="this.classList.toggle('grande')">`:`<p class="aviso">Al escaneo le falta la página ${c.sigue_pagina}.</p>`}
 else{$('sigue').innerHTML='';$('sigueimg').innerHTML=''}
 $('sinmarca').innerHTML=(gr&&c.sin_palabra)?`<p class="aviso">GRETIL no trae ninguna palabra en este punto y la base de datos traía «${esc(c.base)}». ${c.marcas.length?'Lo marcado es la palabra anterior: mira en el libro qué viene después.':'Es al comienzo de la página: mira en el libro cómo empieza.'}</p>`:li?(c.de_la_pagina.length?'<p class="gris">Formas sospechosas de esta página en «Palabras del texto»: '+c.de_la_pagina.map(x=>esc(x.forma)+(x.estado?' ('+esc(x.estado)+')':' (sin responder)')).join(', ')+'</p>':''):(oc||(c.marcas.length&&!c.sigue))?'':c.sigue?`<p class="aviso">Palabra partida entre dos páginas: empieza al final de esta hoja y termina al principio de la ${c.sigue_pagina} (debajo, con su escaneo).</p>`:c.en_corregida?'<p class="aviso">Esta forma solo está en la página con las correcciones a GRETIL ya aprobadas puestas; aquí se muestra GRETIL sin ellas. Mira la capa de correcciones de esta página.</p>':c.corregida?'<p class="gris">La hoja corregida ya no trae esta forma.</p>':'<p class="aviso">No encontré la forma en esta página tal como la copia la trae (puede terminar en la página siguiente, o estar escrita con otra notación).</p>';
 if(sourceValue)$('sinmarca').innerHTML='';   // reading may come from another edition: absence from the PTS page proves nothing
 const m=$('texto').querySelector('mark'); if(m)m.scrollIntoView({block:'center'}); else $('izq').scrollTop=0;

 if(c.escaneo){$('img').style.display='';$('img').className='';$('img').src=`/escaneo?v=${encodeURIComponent(c.volumen)}&p=${c.pagina}`;$('sinimg').innerHTML=''}
 else{$('img').style.display='none';$('sinimg').innerHTML='<p class="aviso">Al escaneo de este volumen le falta esta página.</p>'}
 $('parecidas').innerHTML=(c.juez?`<div class="par"><b>El juez del DPD</b> (<span class="gris">dpd-db, pali_verdict</span>): ${c.juez.es_pali?'es pāli':'<b>no es pāli</b>'} — ${esc(c.juez.motivo)}</div>`:'')+(c.parecidas.length?c.parecidas.map(x=>`<div class="par"><span class="f" data-f="${esc(x.forma)}">${esc(x.forma)}</span> <span class="gris">${x.veces} veces en la PTS</span>`+
   (x.imprenta?`<br><span class="gris">error de imprenta verosímil: ${String(x.imprenta[0]).replace('.',',')} — ${esc(x.imprenta[1])}</span>`:'')+
   x.lemas.map(l=>`<br><a data-w="${esc(l[0].replace(/ [\d.]+$/,''))}">${esc(l[0])}</a> <span class="gris">${esc(l[1])} · ${esc(l[2])}</span>`).join('')+
   (x.partes?`<br><span class="gris">compuesto: ${esc(x.partes)}</span>`:'')+'</div>').join(''):'<p class="gris">Ninguna a una letra de distancia.</p>');
 $('cotejo').innerHTML=(c.cotejo.length?c.cotejo.map(f=>`<div class="par"><b>${esc(f.unidad)}</b> · la VRI lee <i>${esc(f.base)}</i><br>${esc(f.nota)}<br><span class="gris">${f.entro?'nota del XML, página '+esc(f.pagina):'apartada del XML: '+esc(f.motivo||'')}</span></div>`).join(''):'<p class="gris">El cotejo no tiene nota de la PTS con esta forma en esta página.</p>')+
   (c.cotejo_otras_paginas?`<p class="gris">Hay ${c.cotejo_otras_paginas} más en otras páginas.</p>`:'');
 const d=c.decision; if($('f2'))$('f2').textContent=shorten(c.forma)||'(nada)'; $('libro').value=showLines(d&&d.libro||(co?c.propuesta:c.forma));
 document.querySelectorAll('#decide button[data-e]').forEach(b=>b.classList.toggle('puesta',!!d&&b.dataset.e!==''&&b.dataset.e===d.estado));
 $('caja').classList.toggle('puesta',!!d&&d.estado==='difiere');
 const when=d?` (${d.fecha.replace('T',' ')})`:'';
 $('yadicho').innerHTML=(c.ya_dicho||[]).map(y=>`<button data-y="${esc(showLines(y.libro))}" title="Guardar esa misma corrección aquí">Como en ${esc(y.donde)}: «${esc(showLines(y.libro))}»</button>`).join(' ');
 $('dicho').textContent=sourceValue?(!d?'Aún sin respuesta.':d.estado==='coincide'?'Tu respuesta: no cambia el sentido (se puede descartar)'+when+(d.nota?' · nota: «'+d.nota+'»':''):d.estado==='cambia'?'Tu respuesta: sí cambia el sentido (se conserva)'+when+(d.nota?' · nota: «'+d.nota+'»':''):d.estado==='errata_testigo'?'Tu respuesta: la lectura del testigo es incorrecta'+when+(d.nota?' · nota: «'+d.nota+'»':''):d.estado==='errata_vri'?'Tu respuesta: la lectura de la VRI es incorrecta'+when+(d.nota?' · nota: «'+d.nota+'»':''):'Tu respuesta: no lo sé, queda para después'+when+(d.nota?' · nota: «'+d.nota+'»':'')):le?(!d?'Aún sin respuesta.':d.estado==='omitir'?'Tu respuesta: omitir esta lectura'+when+(d.nota?' · nota: «'+d.nota+'»':''):d.estado==='coincide'?'Tu respuesta: mantenerla, no es errata'+when+(d.nota?' · nota: «'+d.nota+'»':''):'Tu respuesta: no lo sé, queda para después'+when+(d.nota?' · nota: «'+d.nota+'»':'')):li?(!d?'Página sin revisar.':d.estado==='coincide'?'Página revisada'+when:d.estado==='dudoso'?'Para volver después'+(d.nota?': «'+d.nota+'»':'')+when:d.por_hoja?'Hoja corregida, sin marcar aún como revisada'+when:'Respondida'+when)+(d&&d.nota&&d.estado!=='dudoso'?' · nota: «'+d.nota+'»':''):!d?'Aún sin respuesta.':d.por_forma?(d.estado==='difiere'?`Corregida sin mirarla aquí: es la misma forma que corregiste en ${whereFrom(d.por_forma,c)}, donde el libro imprime «${d.libro}». Si aquí el libro imprime otra cosa, responde y se cambia.`:`Dada por buena sin mirarla aquí: es la misma forma que aceptaste en ${whereFrom(d.por_forma,c)}. Si aquí el libro imprime otra cosa, responde y se cambia.`):d.estado==='coincide'&&!co?'Tu respuesta: el libro imprime lo mismo que la copia'+when:
   co&&d&&d.estado==='coincide'?'Aprobada: se corrige a «'+c.propuesta+'»'+when:co&&d&&d.estado==='difiere'?'Aprobada con tu lectura: se corrige a «'+d.libro+'»'+when:d.estado==='no_lectura'?'Tu respuesta: la copia coincide con el libro, pero eso no es una lectura (es texto del editor)'+when:d.estado==='difiere'?(d.por_hoja?`Respondida al corregir la hoja: el libro imprime «${d.libro}» donde la copia dice «${c.forma}»`:`Tu respuesta: el libro imprime «${d.libro}» donde la copia dice «${c.forma}»`)+when:'Tu respuesta: no lo sé, queda para después'+when;
 if(oc||li)$('dpdweb').innerHTML='<p class="gris">Página entera: no se pregunta.</p>'; else queryDpd(c.id,c.forma);
 checkBook();
 if(oc||li){$('dic').src='about:blank';$('buscar').value=''} else {const w=c.parecidas[0]&&c.parecidas[0].lemas[0]?c.parecidas[0].lemas[0][0].replace(/ [\d.]+$/,''):c.forma; find(w);}
}
function find(w){word=w;$('buscar').value=w;$('dic').src=dictionary==='dpd'?dpdWeb+encodeURIComponent(w):`/dic/${dictionary}/${encodeURIComponent(w)}`}
// Online DPD: does it contain the case form or the typed correction?
const oneWord=w=>w&&w.length<=60&&!/\s/.test(w.trim());
function dpdSays(d,shortRoute){
 if(d.error)return `<span class="aviso">no se pudo preguntar al DPD: ${esc(d.error)}</span>`;
 const w=`<a href="${esc(d.url)}" target="_blank" rel="noopener">${esc(d.forma)}</a>`;
 const nearby=d.cercanas.length?' · más cercanas: '+d.cercanas.slice(0,8).map(x=>`<span class="f" data-f="${esc(x)}">${esc(x)}</span>`).join(', '):'';
 if(shortRoute)return d.conoce==='forma'?`el DPD la tiene como forma ✔`:d.conoce==='compuesto'?'el DPD la descompone como compuesto ✔':d.conoce==='otra'?'el DPD no la tiene como pali ('+esc(d.clases.join(', '))+')':'el DPD no la tiene ✘';
 const what=d.conoce==='forma'?`<b>✔ La tiene</b> como forma flexionada: ${w}`
  :d.conoce==='compuesto'?`<b>✔ La descompone</b> como compuesto (no la tiene como forma): ${w}`
  :d.conoce==='otra'?`<b>✘ No la tiene como pali</b>; solo trae: ${esc(d.clases.join(', '))} — ${w}`
  :`<b>✘ No la tiene</b>: ${w}${nearby}`;
 return `<div class="par">${what}`+d.lemas.slice(0,5).map(l=>`<br><span class="gris">${esc(l)}</span>`).join('')+'</div>';
}
async function queryDpd(id,form){
 if(!oneWord(form)){$('dpdweb').innerHTML='<p class="gris">No es una palabra suelta: no se pregunta.</p>';return}
 $('dpdweb').innerHTML='<p class="gris">Preguntando al DPD…</p>';
 const d=await j('/api/dpd?forma='+encodeURIComponent(form));
 if(reviewCase&&reviewCase.id===id)$('dpdweb').innerHTML=dpdSays(d,false);
}
let dpdT=null;
function checkBook(){
 clearTimeout(dpdT);const w=readBook().trim().toLowerCase();
 if(!reviewCase||!oneWord(w)||w===reviewCase.forma){$('dpdlibro').innerHTML='';return}
 $('dpdlibro').textContent=' DPD: …';
 dpdT=setTimeout(async()=>{const d=await j('/api/dpd?forma='+encodeURIComponent(w));if(readBook().trim().toLowerCase()===w)$('dpdlibro').innerHTML=' '+dpdSays(d,true)},500);
}
$('libro').addEventListener('input',checkBook);
async function go(n){if(!view.length)return openCase(null);const end=n>view.length-1&&k===view.length-1;k=Math.max(0,Math.min(view.length-1,n));await openCase(view[k][0]);if(end)$('dicho').textContent='Es el último caso de esta vista.'}
// Commands undoing applied work require repetition within 6 s before execution.
function confirmAction(type,msg){if(armed&&armed.tipo===type&&Date.now()-armed.t<6000){armed=null;return true}
 armed={tipo: type,t:Date.now()};$('dicho').textContent=msg;return false}
async function decideCase(e){
 if(!reviewCase||busyFlag)return; const book=readBook(), source=($('fuente').value||'').trim();
 if(!reviewCase.escaneo&&e&&e!=='dudoso'&&!source){$('dicho').textContent='Sin escaneo: escribe la fuente autorizada de la corrección.';return}
 if(e==='difiere'&&!book.trim()){$('libro').focus();$('dicho').textContent='Escribe lo que imprime el libro y pulsa Intro.';return}
 if(e==='difiere'&&book.trim().toLowerCase()===reviewCase.forma){$('libro').focus();$('dicho').textContent='Eso es lo mismo que dice la copia. Cambia las letras que el libro imprime distintas, o pulsa «Lo mismo».';return}
 const d0=reviewCase.decision;
 if((reviewCase.parte==='correccion'||reviewCase.parte==='ocr')&&d0&&(d0.estado==='coincide'||d0.estado==='difiere')&&e!=='coincide'&&e!=='difiere'
    &&!confirmAction('desaprueba|'+reviewCase.id+'|'+e,reviewCase.parte==='ocr'?'Esta página está dada por revisada y su texto ya se usa. Repite la orden (6 s) para retirarla de ahí.':'Esta corrección ya está aprobada y se aplica al texto. Repite la orden (6 s) para desaprobarla.'))return;
 busyFlag=true;
 try{
  const r=await j('/api/decide',{method:'POST',body:JSON.stringify({id:reviewCase.id,estado:e,libro: book,fuente: source,nota:(reviewCase.parte==='libre'||reviewCase.parte==='lectura'||reviewCase.parte==='descarte')?$('nota').value:''})});
  if(r.error){$('dicho').textContent='NO SE GUARDÓ: '+r.error;return}
  I[reviewCase.id][3]=e; const id=reviewCase.id,pending=$('vista').value==='pend'&&e!=='';
  if(pending)recentAnswers.add(id);          // retain in this view: ← returns to it
  if(r.otros){const d=await j('/api/lista');L=d.lista;I={};L.forEach(x=>I[x[0]]=x)}
  filterCases();
  if(pending){const i=view.findIndex(x=>x[0]===id);let n=view.findIndex((x,ix)=>ix>i&&isUnanswered(x));if(n<0)n=view.findIndex(x=>isUnanswered(x));await go(n<0?Math.max(i,0):n)}
  else {k=view.findIndex(x=>x[0]===id);await go(k<0?0:k+(e===''?0:1))}
 }finally{busyFlag=false}
}
document.querySelectorAll('#decide button[data-e]').forEach(b=>b.onclick=()=>decideCase(b.dataset.e));
$('guarda').onclick=()=>decideCase('difiere');
$('salto').onclick=()=>{
 const libro=$('libro');
 libro.setRangeText('\\n',libro.selectionStart,libro.selectionEnd,'end');
 libro.focus();
 checkBook();
};
$('letras').innerHTML=[...'āīūṃṅñṭḍṇḷ'].map(x=>`<button type="button" data-l="${x}" title="poner ${x}">${x}</button>`).join('');
let field=$('libro'); $('libro').onfocus=()=>field=$('libro'); $('hoja').onfocus=()=>field=$('hoja');
const shorten=t=>t&&t.length>60?t.slice(0,60)+'…':t;
function saveDraft(){if(reviewCase&&$('edicion').style.display!=='none'&&$('hoja').value!==reviewCase.texto){drafts[sheetKey(reviewCase)]=$('hoja').value;draftLocks[sheetKey(reviewCase)]=sheetLocks.map(x=>[...x]);draftMarks[sheetKey(reviewCase)]=sheetMarks.map(m=>[...m])}}
function browserSpans(text,spans){
 const offsets=[0];
 for(const char of text)offsets.push(offsets.at(-1)+char.length);
 return spans.map(([start,end,...extra])=>[offsets[start],offsets[end],...extra]);
}
// Text with its instances (`marks`) and the stretches the GRETIL layer corrected (`locks`, underlined).
function paint(t,marks,locks,view){const cut=new Set([0,t.length]);[...marks,...locks].forEach(([a,z])=>{cut.add(a);cut.add(z)});const q=[...cut].filter(x=>x>=0&&x<=t.length).sort((x,y)=>x-y);let out='';
 for(let i=0;i+1<q.length;i++){const a=q[i],z=q[i+1];let s=esc(t.slice(a,z));const l=locks.find(x=>x[0]<=a&&z<=x[1]),m=marks.some(x=>x[0]<=a&&z<=x[1]);
  if(l)s='<u class="l"'+(view?' title="'+esc('Corregido por la capa de GRETIL: '+(l[2]||''))+'"':'')+'>'+s+'</u>';if(m)s=view?'<mark>'+s+'</mark>':'<span class="o">'+s+'</span>';out+=s}return out}
function renderBackground(){const t=$('hoja').value;$('fondo').innerHTML=paint(t,sheetMarks,sheetLocks,false)+'\n';$('fondo').scrollTop=$('hoja').scrollTop;renderRuler(t)}
function renderRuler(t,f=$('fondo'),ri=$('reglai')){const start=[0];for(let i=0;i<t.length;i++)if(t[i]==='\n')start.push(i+1);
 const wanted=[];for(let n=1;n<=start.length;n++)if(n===1||n%5===0)wanted.push([n,start[n-1]]);
 const above=new Map,w=document.createTreeWalker(f,NodeFilter.SHOW_TEXT),r=document.createRange(),f0=f.getBoundingClientRect().top;let pos=0,k=0,nd;
 while(k<wanted.length&&(nd=w.nextNode())){const L=nd.nodeValue.length;while(k<wanted.length&&wanted[k][1]<pos+L){const o=wanted[k][1]-pos;r.setStart(nd,o);r.setEnd(nd,o+1);const q=r.getClientRects()[0];if(q)above.set(wanted[k][0],q.top-f0+f.scrollTop);k++}pos+=L}
 ri.innerHTML=wanted.map(([n])=>above.has(n)?`<div style="top:${above.get(n)}px">${n}</div>`:'').join('');if(ri===$('reglai'))synchronizeRuler()}
function viewRuler(){if($('ver').style.display!=='none'&&reviewCase)renderRuler(reviewCase.texto,$('texto'),$('regla2i'))}
function synchronizeRuler(){$('reglai').style.transform='translateY('+(-$('hoja').scrollTop)+'px)'}
// Track instances through edits: shift later ranges, resize internally edited ranges, remove fully deleted ones.
// What the GRETIL layer corrected is not edited here: an edit that touches it is undone.
function continuationMarks(){const h=$('hoja'),t=h.value,o=previousText,m=Math.min(o.length,t.length);let p=0;while(p<m&&o[p]===t[p])p++;let s=0;while(s<m-p&&o[o.length-1-s]===t[t.length-1-s])s++;const oe=o.length-s,d=t.length-o.length;
 const lineBreak=o.slice(p,oe).includes('\n')||t.slice(p,t.length-s).includes('\n');
 const locked=sheetLocks.some(([a,z])=>oe>p?(p<z&&oe>a):(a<p&&p<z));
 if(lineBreak||locked){
  h.value=o;h.setSelectionRange(p,oe);renderBackground();
  $('dicho').textContent=lineBreak?'Corrige el texto dentro de cada renglón. Los saltos se conservan.':'Lo subrayado corresponde a correcciones aprobadas de GRETIL.';
  return;
 }
 sheetLocks=sheetLocks.map(([a,z,i,g])=>z<=p?[a,z,i,g]:a>=oe?[a+d,z+d,i,g]:[a,z,i,g]);
 sheetMarks=sheetMarks.flatMap(([a,z])=>z<=p?[[a,z]]:a>=oe?[[a+d,z+d]]:(a<=p&&oe<=z)?[[a,z+d]]:[]).filter(([a,z])=>z>a);previousText=t;renderBackground()}
function openSheet(){if(!reviewCase)return;document.querySelector('main').classList.add('editando');$('ver').style.display='none';$('edicion').style.display='';const h=$('hoja'),b=drafts[sheetKey(reviewCase)];h.value=b??reviewCase.texto;sheetLocks=(b!==undefined?(draftLocks[sheetKey(reviewCase)]||[]):(reviewCase.bloqueos||[]).map(([a,z,g],i)=>[a,z,i,g])).map(x=>[...x]);sheetMarks=(b!==undefined?(draftMarks[sheetKey(reviewCase)]||[]):reviewCase.marcas).map(m=>[...m]).sort((x,y)=>x[0]-y[0]);previousText=h.value;renderBackground();field=h;h.focus();
 if(b!==undefined){$('dicho').textContent='Recuperado lo que tenías escrito en esta hoja y sin guardar.';h.setSelectionRange(0,0);h.scrollTop=0;return}
 const m=reviewCase.marcas[0];if(m){h.setSelectionRange(m[0],m[1]);const ln=h.value.slice(0,m[0]).split('\n').length;h.scrollTop=Math.max(0,(ln-5)*parseFloat(getComputedStyle(h).lineHeight))}else{h.setSelectionRange(0,0);h.scrollTop=0}}
function closeEditor(){document.querySelector('main').classList.remove('editando');$('edicion').style.display='none';$('ver').style.display='';viewRuler()}
let z=1.4; try{z=parseFloat(localStorage.getItem('rp-z'))||1.4}catch(e){}
function size(d){z=Math.min(2.6,Math.max(1,Math.round((z+d)*10)/10));document.documentElement.style.setProperty('--z',z);try{localStorage.setItem('rp-z',z)}catch(e){}
 if(typeof reviewCase!=='undefined'){viewRuler();if($('edicion').style.display!=='none')renderBackground()}}
window.addEventListener('resize',()=>{viewRuler();if($('edicion').style.display!=='none')renderBackground()});
size(0); $('menos').onclick=()=>size(-0.1); $('mas').onclick=()=>size(0.1);
async function saveSheet(text,noLocks){const id=reviewCase.id,kh=sheetKey(reviewCase),source=($('fuente').value||'').trim();if(!reviewCase.escaneo&&!source){$('dicho').textContent='Sin escaneo: escribe la fuente autorizada de la corrección.';return}
 const point=i=>[...text.slice(0,i)].length;
 const locks=noLocks?null:sheetLocks.map(([a,z,i])=>[point(a),point(z),i]);
 const r=await j('/api/hoja',{method:'POST',body:JSON.stringify({id,texto: text,fuente: source,bloqueos:locks})});
 if(r.error){$('dicho').textContent='NO SE GUARDÓ LA HOJA: '+r.error;return}
 delete drafts[kh];closeEditor();
 const d=await j('/api/lista');L=d.lista;I={};L.forEach(x=>I[x[0]]=x);filterCases();const n=view.findIndex(x=>x[0]===id);if(n>=0)k=n;await openCase(id);
 $('dicho').textContent=r.igual?'La hoja no ha cambiado: queda como estaba, con sus '+r.cambios+' cambio'+(r.cambios===1?'':'s')+'. Pulsa → para seguir.':(r.cambios?`Hoja guardada: ${r.cambios} cambio${r.cambios===1?'':'s'}.`:'La hoja quedó igual que la copia: no hay corrección guardada.')+(r.respondidas?` ${r.respondidas} forma${r.respondidas===1?'':'s'} de esta página quedó respondida con ello.`:'')+(r.llaves?` Se han vuelto a poner ${r.llaves} par${r.llaves===1?'':'es'} de llaves { }: se puede corregir lo de dentro, no quitarlas.`:'')+layerSays(r.capa)+' Pulsa → para seguir.'}
function layerSays(c){if(!c)return '';if(c.error)return ' LA CAPA DE GRETIL NO SE ACTUALIZÓ: '+c.error+' (la hoja sí está guardada).';
 const n=c.nuevas+c.corregidas;return n?` A la capa de GRETIL: ${n} corrección${n===1?'':'es'}.`:''}
$('editar').onclick=openSheet; $('editar2').onclick=openSheet; $('texto').ondblclick=openSheet; function cancel(){saveDraft();const b=drafts[sheetKey(reviewCase)]!==undefined;closeEditor();if(b)$('dicho').textContent='Lo escrito queda como borrador (no está guardado): pulsa e para recuperarlo.'}
$('cancela').onclick=cancel;
$('guardahoja').onclick=()=>saveSheet($('hoja').value); $('deshace').onclick=()=>{const n=reviewCase.corregida?reviewCase.cambios.length:0,withoutValue=$('hoja').value!==reviewCase.texto;
 if((reviewCase.corregida||withoutValue)&&!confirmAction('deshace|'+sheetKey(reviewCase),(reviewCase.corregida?'Se borrará tu hoja corregida ('+n+' cambio'+(n===1?'':'s')+')':'Se perderá lo que has escrito')+' y la hoja volverá a ser la copia. Repite «Volver a la copia» (6 s) para confirmarlo.'))return;
 saveSheet(reviewCase.copia,true)};
$('hoja').addEventListener('input',continuationMarks);$('hoja').addEventListener('scroll',()=>{$('fondo').scrollTop=$('hoja').scrollTop;synchronizeRuler()});
new ResizeObserver(()=>{if($('edicion').style.display!=='none'&&$('hoja').offsetWidth)renderBackground()}).observe($('hoja'));
$('hoja').onkeydown=e=>{e.stopPropagation();if(e.key==='Escape')cancel();if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();saveSheet($('hoja').value)}};
$('letras').onclick=e=>{const x=e.target.dataset.l;if(!x)return;const i=field,a=i.selectionStart??i.value.length,z=i.selectionEnd??a;i.value=i.value.slice(0,a)+x+i.value.slice(z);i.focus();i.setSelectionRange(a+1,a+1);i.dispatchEvent(new Event('input'))};
$('nota').onkeydown=e=>{if(e.key==='Enter'){$('nota').blur();decideCase('dudoso')}e.stopPropagation()};
$('irpag').onkeydown=e=>{e.stopPropagation();if(e.key!=='Enter')return;const n=+$('irpag').value,v=reviewCase?reviewCase.volumen:($('vol').value||'DN I');let i=view.findIndex(x=>x[0]===v+'|'+n+'|libre');
 if(i<0&&$('vista').value!=='todas'){$('vista').value='todas';filterCases();i=view.findIndex(x=>x[0]===v+'|'+n+'|libre')}
 if(i<0){$('dicho').textContent='No hay página '+n+' en '+v+'.';return}$('irpag').blur();go(i)};
$('libro').onkeydown=e=>{if(e.key==='Enter')decideCase('difiere');e.stopPropagation()};
$('buscar').onkeydown=e=>{if(e.key==='Enter')find($('buscar').value.trim());e.stopPropagation()};
$('ant').onclick=()=>go(k-1); $('sig').onclick=()=>go(k+1);
$('img').onclick=()=>$('img').classList.toggle('grande');
['recorrido','alcance','vista','vol'].forEach(x=>$(x).onchange=()=>{try{localStorage.setItem('rp-'+x,$(x).value)}catch(e){};const id0=reviewCase&&reviewCase.id;recentAnswers=new Set();filterCases();$(x).blur();const p=view.findIndex(y=>y[0]===id0);go(p<0?0:p)});
document.addEventListener('click',e=>{const t=e.target;if(t.dataset.y){$('libro').value=t.dataset.y;decideCase('difiere');return}if(t.dataset.w)find(t.dataset.w);if(t.dataset.f){$('libro').value=t.dataset.f;$('libro').focus();checkBook()}});
$('librosb').onclick=async e=>{e.stopPropagation();const p=$('libros');p.hidden=!p.hidden;if(p.hidden)return;
 p.innerHTML='Cargando…';const d=await j('/api/libros');const pv={};d.pts.forEach(x=>pv[x.volumen]=x);
 const esc=x=>x.con_escaneo===x.paginas?'':(x.con_escaneo?` · escaneo en ${x.con_escaneo} de ${x.paginas} págs.`:' · sin escaneo');
 const row=x=>`<a href="#" data-v="${x.volumen}" style="display:flex;justify-content:space-between;gap:8px;padding:2px 0"><span>${x.volumen}${x.con_xml?'':' <span class="gris">(sin XML)</span>'}</span><span class="gris" style="text-align:right">${x.palabras_resp} de ${x.palabras} palabras${x.palabras_xml?` (con nota del XML: ${x.palabras_xml_resp} de ${x.palabras_xml})`:''} · ${x.paginas} págs.${esc(x)}${x.nota?' · '+x.nota:''}</span></a>`;
 let h='<b>PTS · texto de GRETIL</b> <span class="gris">(elige el volumen en la lista de casos)</span>';
 d.grupos.forEach(([n,pref])=>{const vs=d.pts.filter(x=>pref.some(q=>x.volumen===q||x.volumen.startsWith(q+' ')));
  if(vs.length)h+=`<div style="margin:8px 0 2px;font-weight:600">${n}</div>`+vs.map(row).join('')});
 h+='<hr><b>BJT · edición cingalesa</b> <span class="gris">(páginas de revisión con escaneo)</span>';
 h+=d.bjt.map(x=>`<a href="${x.ruta}" target="_blank" style="display:flex;justify-content:space-between;gap:8px;padding:2px 0"><span>${x.nombre}${x.con_xml?'':' <span class="gris">(sin XML)</span>'}</span><span class="gris" style="text-align:right">${x.casos==null?'lista sin construir':x.respondidos+' de '+x.casos+' sospechosas'}${x.fuera?` (+${x.fuera} respuestas a palabras que la lista de hoy ya no trae)`:''}${x.paginas?' · '+x.paginas+' págs.':''}${x.escaneos===false?' · sin escaneo':''}</span></a>`).join('');
 p.innerHTML=h;p.querySelectorAll('a[data-v]').forEach(a=>a.onclick=ev=>{ev.preventDefault();$('vol').value=a.dataset.v;$('vol').onchange();p.hidden=true})};
$('filtrosb').onclick=e=>{e.stopPropagation();$('filtros').hidden=!$('filtros').hidden};
// Locate it in the book's words (Jorge, 2026-10-18: "no asking users to find it themselves").
function site(c){if(!c||c.parte==='libre'||c.parte==='ocr'||!(c.forma||'').trim())return '';
 let t=`<div class="sitio" style="margin-top:6px;font-size:15px"><b>Dónde:</b> ${esc(c.volumen)}, página <b>${c.pagina}</b>`+(c.renglon?`, renglón <b>${c.renglon}</b> del texto (sin contar el titulillo)`:'');
 if(c.sigue)t+=' — empieza al final de esta página y sigue en la siguiente (abajo, con su escaneo)';
 else if(c.en_la_copia)t+=' — ya la corregiste en tu hoja; ese es el renglón de la copia original';
 else if(c.aproximada)t+=' — coincidencia aproximada';
 else if(c.marcada_por)t+=' — marcada por '+esc(c.marcada_por);
 else if(c.marcas.length)t+=' — marcada en amarillo';
 else t+=' — ubicación sin confirmar';
 return t+'</div>'}
document.addEventListener('click',e=>{if(!$('libros').hidden&&!$('librosw').contains(e.target))$('libros').hidden=true});
document.addEventListener('click',e=>{if(!$('filtros').hidden&&!$('filtrosw').contains(e.target))$('filtros').hidden=true});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('filtros').hidden)$('filtros').hidden=true});
document.addEventListener('keydown',e=>{
 // When a select has focus, letters and arrows control it rather than answering cases.
 if(e.target.tagName==='INPUT'||e.target.tagName==='TEXTAREA'||e.target.tagName==='SELECT'||e.repeat||e.ctrlKey||e.metaKey||e.altKey)return;
 if(e.key==='ArrowRight')go(k+1);else if(e.key==='ArrowLeft')go(k-1);else if(e.key==='c')decideCase('coincide');else if(e.key==='u')decideCase('dudoso');else if(e.key==='o'&&reviewCase&&reviewCase.parte==='lectura')decideCase('omitir');else if(e.key==='s'&&reviewCase&&reviewCase.parte==='descarte')decideCase('cambia');else if(e.key==='t'&&reviewCase&&reviewCase.parte==='descarte')decideCase('errata_testigo');else if(e.key==='b'&&reviewCase&&reviewCase.parte==='descarte')decideCase('errata_vri');else if(e.key==='n'&&reviewCase&&reviewCase.parte==='aparato')decideCase('no_lectura');else if(e.key==='d'){e.preventDefault();$('libro').focus();$('libro').select()}else if(e.key==='e'){e.preventDefault();openSheet()}});
// Reload the list when returning to this tab: answers from other tabs or tools
// also count here. Do not reopen the case or discard current edits.
// Footer using server totals across all answers (on opening and tab return).
function footer(d){const r=d.recuento||{};
 $('pie').textContent=`Lista hecha el ${d.hecho.replace('T',' ')} con el DPD ${d.dpd}; lo de «El DPD en línea» es el DPD de hoy, preguntado al abrir cada caso. Sospechosa no es errónea: es una forma que ni el DPD ni las otras ediciones reconocen. Respuestas guardadas: ${r.respondidas} respondidas, ${r.dudosas} dudosas (cuentan como pendientes)`+(r.sin_caso?` y ${r.sin_caso} que ya no tienen caso en esta lista (siguen guardadas; ninguna vista las cuenta).`:'.')}
async function reload(){if(busyFlag||document.hidden)return;const d=await j('/api/lista');
 if(d.error||!d.lista)return;footer(d);const id0=reviewCase&&reviewCase.id;L=d.lista;I={};L.forEach(x=>I[x[0]]=x);filterCases();
 const p=view.findIndex(x=>x[0]===id0);if(p>=0)k=p}
document.addEventListener('visibilitychange',()=>{if(!document.hidden)reload()});
window.addEventListener('beforeunload',e=>{saveDraft();if(Object.keys(drafts).length){e.preventDefault();e.returnValue=''}});
(async()=>{const d=await j('/api/lista');L=d.lista;L.forEach(x=>I[x[0]]=x);dictionaries=d.diccionarios;dpdWeb=d.dpd_web;
 $('vol').innerHTML+=d.volumenes.map(v=>`<option>${v}</option>`).join('');
 $('tabs').innerHTML=dictionaries.map(x=>`<button data-d="${x[0]}">${x[1]}</button>`).join(' ');
 const render=()=>document.querySelectorAll('#tabs button').forEach(b=>b.classList.toggle('act',b.dataset.d===dictionary));
 document.querySelectorAll('#tabs button').forEach(b=>b.onclick=()=>{dictionary=b.dataset.d;render();find(word)});render();
 footer(d);
 try{['recorrido','alcance','vista','vol'].forEach(x=>{const v=localStorage.getItem('rp-'+x);if(v!==null&&[...$(x).options].some(o=>o.value===v))$(x).value=v})}catch(e){}
 [['aparato','1'],['gretil','2'],['ocr','3'],['corr','4'],['libre','5'],['lec','6'],['des','7']].forEach(([h,v])=>{if(location.hash.includes(h))$('recorrido').value=v}); if(location.hash.includes('filtros'))$('filtros').hidden=false;
 // Case link (`/?caso=…`, from Recovery): select its route without filters.
 const pc=new URLSearchParams(location.search).get('caso'), destination=pc&&I[pc]?pc:d.posicion;
 if(pc&&I[pc]){$('recorrido').value=String(I[pc][5]);$('alcance').value='todos';$('vista').value='todas';$('vol').value=''}
 filterCases(); const p=view.findIndex(x=>x[0]===destination); k=p<0?0:p;
 if(view.length){await openCase(view[k][0]); if(location.hash.includes('editar'))openSheet()} else openCase(null)})();
