let D=null,active=0;
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function choice(c){const r=c.respuesta;if(!r.estado)return '';
 if(r.estado=='coincide')return 'copia';if(r.estado=='dudoso')return 'dudoso';
 return r.libro==c.indice?'indice':'otra';}
async function load(){D=await (await fetch('/api/ps-indice/lista')).json();
 const i=D.casos.findIndex(c=>!c.respuesta.estado);active=i<0?0:i;render();}
function render(){
 const n=D.casos.filter(c=>c.respuesta.estado).length;
 document.getElementById('cuenta').textContent=`${n} de ${D.casos.length}`;
 document.getElementById('lista').innerHTML=D.casos.map((c,i)=>`<div class="caso${i==active?' act':''}" onclick="go(${i})">${esc(c.volumen)} ${c.pagina}, l. ${c.linea_copia??'?'}<span class="r">${{copia:'copia',indice:'índice',otra:'otra',dudoso:'?'}[choice(c)]||''}</span></div>`).join('');
 const c=D.casos[active],ch=choice(c),r=c.respuesta;
 const ln=c.linea_copia??(c.lineas_indice[0]??'?');
 const pag=c.partida?`${c.pagina}–${c.partida.pagina}`:c.pagina;
 document.getElementById('panel').innerHTML=`
 <p class="pregunta">Patis ${esc(c.volumen)}, p. ${pag}, línea ${ln}: ¿qué imprime el libro?</p>
 <div class="opciones">
  <button class="${ch=='copia'?'sel':''}" onclick="answer('copia')"><kbd>1</kbd>${esc(c.copia)} <span class="gris">— como la copia</span></button>
  <button class="${ch=='indice'?'sel':''}" onclick="answer('indice')"><kbd>2</kbd>${esc(c.indice)} <span class="gris">— como el índice</span></button>
  <div class="otra"><input id="otra" placeholder="3 · otra forma" value="${ch=='otra'?esc(r.libro):''}"><button style="width:auto;margin:0" class="${ch=='otra'?'sel':''}" onclick="answer('otra')">guardar</button></div>
  <button class="${ch=='dudoso'?'sel':''}" onclick="answer('dudoso')"><kbd>4</kbd>no se puede decir</button>
  ${ch?`<button style="border:none;color:#888;padding:2px 12px" onclick="answer('')">quitar respuesta</button>`:''}
 </div>
 <div class="texto" id="texto">cargando…</div>`;
 const img=(p)=>`<img src="/ps-indice/escaneo?libro=${encodeURIComponent(c.libro)}&pagina=${p}" onerror="this.replaceWith('sin escaneo de la p. ${p}')">`;
 document.getElementById('escaneo').innerHTML=img(c.pagina)+(c.partida?img(c.partida.pagina):'');
 document.querySelector('.caso.act')?.scrollIntoView({block:'nearest'});
 fetch(`/api/ps-indice/pagina?volumen=${encodeURIComponent(c.volumen)}&pagina=${c.pagina}&copia=${encodeURIComponent(c.copia)}&linea=${c.linea_copia??0}&desfase=${c.desfase||0}`
  +(c.partida?`&antes=${encodeURIComponent(c.partida.antes)}&despues=${encodeURIComponent(c.partida.despues)}&siguiente=${c.partida.pagina}`:''))
  .then(r=>r.json()).then(r=>{const e=document.getElementById('texto');if(!e)return;
   e.innerHTML=r.texto+(r.siguiente?`\n\n<span class="gris">p. ${c.partida.pagina}:</span>\n`+r.siguiente:'');
   const m=e.querySelector('mark');if(m)e.scrollTop=m.offsetTop-e.offsetTop-e.clientHeight/2;});}
function go(i){active=i;render();}
async function answer(k){const c=D.casos[active];
 let estado='',libro='';
 if(k=='copia')estado='coincide';
 else if(k=='indice'){estado='difiere';libro=c.indice;}
 else if(k=='otra'){libro=document.getElementById('otra').value.trim();if(!libro){document.getElementById('otra').focus();return;}estado='difiere';}
 else if(k=='dudoso')estado='dudoso';
 const res=await fetch('/api/ps-indice/responde',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({clave:c.clave,estado,libro,nota:''})});
 const r=await res.json();
 if(r.error||!r.bien){alert(r.error||'no se guardó');return;}
 c.respuesta=estado?{estado,...(libro?{libro}:{})}:{};
 if(estado&&active<D.casos.length-1)active++;render();}
document.addEventListener('keydown',ev=>{
 if(ev.target.tagName=='INPUT'){if(ev.key=='Enter')answer('otra');if(ev.key=='Escape')ev.target.blur();return;}
 if(ev.key=='1')answer('copia');if(ev.key=='2')answer('indice');if(ev.key=='4')answer('dudoso');
 if(ev.key=='3'){ev.preventDefault();document.getElementById('otra').focus();}
 if(ev.key=='j'&&active<D.casos.length-1){active++;render();}if(ev.key=='k'&&active>0){active--;render();}});
load();
