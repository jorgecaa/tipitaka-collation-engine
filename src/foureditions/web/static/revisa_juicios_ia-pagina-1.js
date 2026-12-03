
let D=null,active=0;
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const WHAT={blacklist:'mandar la lectura a la blacklist (la nota sale del XML)',coincide:'«coincide»: dar la lectura por buena (la nota se queda en el XML)'};
async function load(){D=await (await fetch('/api/juicios-ia/lista')).json();
 const i=D.casos.findIndex(c=>!c.respuesta.estado);active=i<0?0:i;render();}
function mark(t,w){const p=[...String(w).split(/\s+/)[0].replace(/[^\p{L}]/gu,'')];if(!p.length)return esc(t);
 const re=new RegExp(p.map(ch=>ch.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('[\\s\\-’\'\\d]*'),'iu'),m=re.exec(t);
 return m?esc(t.slice(0,m.index))+'<mark>'+esc(m[0])+'</mark>'+esc(t.slice(m.index+m[0].length)):esc(t);}
function render(){
 const n=D.casos.filter(c=>c.respuesta.estado).length;
 document.getElementById('cuenta').textContent=`${n} de ${D.casos.length} respondidas`;
 document.getElementById('lista').innerHTML=D.casos.map((c,i)=>`<div class="caso${i==active?' act':''}" onclick="visibleEntry(${i})">${esc(c.id)} · <b>${esc(c.lectura)}</b>${c.respuesta.estado?`<span class="est ${c.respuesta.estado}">${c.respuesta.estado}</span>`:''}<br><span class="cuenta">propone: ${esc(c.propuesta)}</span></div>`).join('');
 const c=D.casos[active];
 document.getElementById('panel').innerHTML=`
 <p class="tit">Eᵉ <b>${esc(c.lectura)}</b></p>
 <p class="donde">${esc(c.id)} · nota del XML «${esc(c.nota_xml)}» · ${esc(c.pagina_pts)} (GRETIL) · lema de la VRI: <b>${esc(c.lema)}</b> · página /${esc(c.pagina)}</p>
 <div class="ia"><b class="aviso">Propuesta de la IA (no es un juicio): ${esc(WHAT[c.propuesta]||c.propuesta)}</b>${esc(c.razonamiento)}</div>
 <div class="botones"><button class="aprobada${c.respuesta.estado=='aprobada'?' sel':''}" onclick="answerCase('aprobada')">aprobar</button>
 <button class="rechazada${c.respuesta.estado=='rechazada'?' sel':''}" onclick="answerCase('rechazada')">rechazar (queda sin responder en su página)</button>
 ${c.respuesta.estado?`<button onclick="answerCase('')">quitar respuesta</button>`:''}</div>
 <textarea id="nota" placeholder="nota (opcional)">${esc(c.respuesta.nota||'')}</textarea>
 <p class="ayuda">Texto de la PTS en esa página (GRETIL; no hay escaneo de esta edición):</p>
 <pre>${c.texto_pts?mark(c.texto_pts,c.lectura):'(no se encontró la página)'}</pre>`;
 document.querySelector('pre mark')?.scrollIntoView({block:'center'});
 document.querySelector('.caso.act')?.scrollIntoView({block:'nearest'});}
function visibleEntry(i){active=i;render();}
async function answerCase(e){const c=D.casos[active];
 const r=await (await fetch('/api/juicios-ia/responde',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({id:c.id,estado:e,nota:document.getElementById('nota').value})})).json();
 if(r.error){alert(r.error);return;}
 c.respuesta=e?{estado:e,nota:document.getElementById('nota').value}:{};
 if(e&&active<D.casos.length-1)active++;render();}
document.addEventListener('keydown',ev=>{if(ev.target.tagName=='TEXTAREA')return;
 const k={a:'aprobada',r:'rechazada'}[ev.key];if(k){answerCase(k);return;}
 if(ev.key=='j'&&active<D.casos.length-1){active++;render();}if(ev.key=='k'&&active>0){active--;render();}});
load();
