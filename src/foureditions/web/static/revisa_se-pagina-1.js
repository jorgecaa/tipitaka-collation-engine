
const $=id=>document.getElementById(id); let reviewCases=[],k=0,reviewCase=null,sa=0,sb=0,dragging=false,anchor=0,tch=null;
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const j=async(u,o)=>{const r=await fetch(u,o);const d=await r.json();if(d.error)throw new Error(d.error);return d};
const range=t=>t.split('-').map(Number);
function view(){return $('pend').checked?reviewCases.filter(c=>!c.decision||c.revisar):reviewCases}
async function load(){reviewCases=(await j('/api/se/lista')).casos;let i=0;$('pend').checked=true;
 try{const g=localStorage.getItem('se-pend2');if(g!==null)$('pend').checked=g==='1';i=+localStorage.getItem('se-k2')||0}catch(e){} go(Math.min(i,Math.max(0,view().length-1)))}
async function go(i){const v=view();if(!v.length){$('estado').innerHTML='<b>No queda nada pendiente. ¡Terminado!</b>';$('pos').textContent=`0 pendientes (${reviewCases.length} en total)`;return}
 k=Math.max(0,Math.min(i,v.length-1));try{localStorage.setItem('se-k2',k)}catch(e){}
 reviewCase=await j('/api/se/caso?id='+encodeURIComponent(v[k].id));render()}
function selection(){const d=reviewCase.decision;return d&&d.estado==='difiere'&&d.libro?d.libro:reviewCase.propuesta}
function render(){const c=reviewCase;[sa,sb]=range(selection());const [ia,ib]=range(c.lineas_indice);
 const pending=reviewCases.filter(c=>!c.decision||c.revisar).length;
 $('pos').textContent=$('pend').checked?`${k+1} de ${view().length} pendientes (${reviewCases.length} en total)`:`${k+1} de ${reviewCases.length} (todas; pendientes: ${pending})`;
 $('tvri').textContent=`${c.id} · texto de la VRI`;
 const d=c.decision;const answer=!d?'Todavía no la has respondido.':d.estado==='coincide'?'Respondiste: lo propuesto es el mismo texto.':d.estado==='difiere'?`Respondiste: el mismo texto está en las líneas ${d.libro}.`:d.estado==='no_esta'?'Respondiste: no está aquí.':'Respondiste: no estás seguro.';
 $('estado').innerHTML=(c.revisar?`<div class="mal">⚠ Vuelve a mirarla: ${esc(c.revisar)}.</div>`:'')+esc(answer)+(d&&d.nota?` <span class="gris">(nota: ${esc(d.nota)})</span>`:'');
 $('vri').innerHTML=c.vri_html;
 $('se').innerHTML=c.lineas.map(l=>`<div class="ln${l.n>=ia&&l.n<=ib?' ind':''}" data-n="${l.n}"><span class="n">${l.n}</span><span>${l.html}</span></div>`).join('');
 $('nota').value=d&&d.nota||''; mark(true)}
function mark(center){document.querySelectorAll('#se .ln').forEach(l=>{const n=+l.dataset.n;l.classList.toggle('sel',n>=sa&&n<=sb);l.classList.toggle('ini',n===sa);l.classList.toggle('fin',n===sb)});
 $('lineas').textContent=`(líneas ${sa} a ${sb})`;
 if(center){const p=document.querySelector('#se .ln.sel'),s=$('se');if(p)s.scrollTop=p.offsetTop-s.offsetTop-s.clientHeight/3}
 clearTimeout(tch);tch=setTimeout(check,200)}
async function check(){try{const q=await j('/api/se/mide?id='+encodeURIComponent(reviewCase.id)+'&lineas='+sa+'-'+sb);const it=[];
 it.push(q.pasa?`<li class="ok">✔ Comparte el ${Math.round(q.comparte*100)} % de las palabras de la VRI</li>`:`<li class="mal">⚠ Solo comparte el ${Math.round(q.comparte*100)} % de las palabras de la VRI (hace falta la mitad)</li>`);
 if(reviewCase.ordinal_vri)it.push(q.mismo_ordinal?`<li class="ok">✔ Termina con el mismo número de sutta que la VRI («${esc(reviewCase.ordinal_vri)}»)</li>`:`<li class="gris">· No termina con «${esc(reviewCase.ordinal_vri)}», el número de sutta de la VRI (en la tailandesa a veces no está)</li>`);
 if((q.misma_vri||[]).length)it.push(`<li class="mal">⚠ El texto de la VRI de esta fila es el mismo párrafo que el de ${esc(q.misma_vri.join(', '))}: el error está en la tabla de la VRI, no en la tailandesa. No se aceptará.</li>`);
 if((q.choca_con||[]).length)it.push(`<li class="mal">⚠ Choca con otra de tus respuestas: ${esc(q.choca_con.join('; '))}</li>`);
 if(q.solapa_con.length)it.push(`<li class="gris">· Según el índice (que a menudo falla), aquí dentro empieza: ${esc(q.solapa_con.join(', '))}</li>`);
 if(q.fuera_de_orden.length)it.push(`<li class="gris">· Según el índice (que a menudo falla), iría fuera de orden: ${esc(q.fuera_de_orden.join('; '))}</li>`);
 it.push(q.bloquea?'<li class="mal">Así no se aceptaría: no pasa la barra o choca con otra respuesta tuya.</li>':'<li class="ok">Así se aceptaría.</li>');
 $('chequeo').innerHTML=it.join('')}catch(e){$('chequeo').innerHTML=`<li class="mal">${esc(e.message)}</li>`}}
// Mouse: drag to mark; Shift-click moves the nearest boundary.
$('se').addEventListener('mousedown',e=>{const l=e.target.closest('.ln');if(!l)return;e.preventDefault();const n=+l.dataset.n;
 if(e.shiftKey){if(Math.abs(n-sa)<=Math.abs(n-sb)&&n<=sb)sa=n;else if(n<sa)sa=n;else sb=n;mark();return}
 dragging=true;anchor=n;sa=sb=n;mark()});
$('se').addEventListener('mouseover',e=>{if(!dragging)return;const l=e.target.closest('.ln');if(!l)return;const n=+l.dataset.n;sa=Math.min(anchor,n);sb=Math.max(anchor,n);mark()});
document.addEventListener('mouseup',()=>{dragging=false});
async function decideCase(setStatus){const body={id:reviewCase.id,estado: setStatus,nota:$('nota').value};
 if(setStatus==='si'){const [pa,pb]=range(reviewCase.propuesta);if(sa===pa&&sb===pb)body.estado='coincide';else{body.estado='difiere';body.lineas=sa+'-'+sb}}
 try{const d=await j('/api/se/decide',{method:'POST',body:JSON.stringify(body)});const c=reviewCases.find(x=>x.id===reviewCase.id);c.decision=d;
 c.revisar=(d.comprobacion&&d.comprobacion.bloquea)?'lo que elegiste no pasa la comprobación':'';
 if($('pend').checked&&!c.revisar)go(k);else go(k+1)}catch(e){$('estado').innerHTML=`<div class="mal">No se pudo guardar: ${esc(e.message)}</div>`}}
$('si').onclick=()=>decideCase('si');$('noesta').onclick=()=>decideCase('no_esta');$('duda').onclick=()=>decideCase('dudoso');
$('volver').onclick=()=>{[sa,sb]=range(reviewCase.propuesta);mark(true)};
$('ant').onclick=()=>go(k-1);$('sig').onclick=()=>go(k+1);
$('pend').onchange=()=>{try{localStorage.setItem('se-pend2',$('pend').checked?'1':'0')}catch(e){}go(0)};
document.addEventListener('keydown',e=>{if(e.target.tagName==='INPUT')return;if(e.key==='ArrowRight')go(k+1);else if(e.key==='ArrowLeft')go(k-1);else if(e.key==='a')decideCase('si');else if(e.key==='n')decideCase('no_esta');else if(e.key==='u')decideCase('dudoso')});
load();
