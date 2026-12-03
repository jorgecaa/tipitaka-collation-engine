let D=null,active=0;const G=new URLSearchParams(location.search).get('grupo')||'DN';
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
// the letters where two forms differ, coloured (Jorge, 2026-11-15: in long
// words a lone macron is hard to see). Letters only are compared (NFC, case
// folded); hyphens and spaces are left uncoloured.
function diffMarks(a,b){a=a.normalize('NFC');b=b.normalize('NFC');
 const L=s=>[...s].map((ch,i)=>[ch.toLowerCase(),i]).filter(([ch])=>/\p{L}/u.test(ch)&&ch!='º');
 const x=L(a),y=L(b),n=x.length,m=y.length,T=Array.from({length:n+1},()=>new Array(m+1).fill(0));
 for(let i=n-1;i>=0;i--)for(let j=m-1;j>=0;j--)T[i][j]=x[i][0]==y[j][0]?T[i+1][j+1]+1:Math.max(T[i+1][j],T[i][j+1]);
 const da=new Set(),db=new Set();let i=0,j=0;
 while(i<n&&j<m){if(x[i][0]==y[j][0]){i++;j++;}else if(T[i+1][j]>=T[i][j+1])da.add(x[i++][1]);else db.add(y[j++][1]);}
 while(i<n)da.add(x[i++][1]);while(j<m)db.add(y[j++][1]);
 const paint=(s,d)=>[...s].map((ch,k)=>d.has(k)?`<b class="dif">${esc(ch)}</b>`:esc(ch)).join('');
 return [paint(a,da),paint(b,db)];}
function pair(c){const a=c.tramo||c.copia||'',b=c.indice_mostrado??c.indice??'';
 const long=[...a.normalize('NFC')].length>8||[...b.normalize('NFC')].length>8;
 return long?diffMarks(a,b):[esc(a),esc(b)];}

function choice(c){const r=c.respuesta;if(!r.estado)return '';
 if(r.estado=='coincide')return 'copia';if(r.estado=='dudoso')return 'dudoso';
 return r.libro==(c.indice_mostrado??c.indice)?'indice':'otra';}
async function load(){D=await (await fetch('/api/indice-revision/lista?grupo='+encodeURIComponent(G))).json();
 document.getElementById('titulo').textContent=D.titulo+' · ¿qué imprime el libro?';document.title=D.titulo+' · índice de palabras';document.getElementById('apartados').textContent='· no se muestran, ya vistos: '+Object.entries(D.apartados).map(([k,n])=>k+' '+n).join(', ');const i=D.casos.findIndex(c=>!c.respuesta.estado);active=i<0?0:i;render();}
function render(){
 const n=D.casos.filter(c=>c.respuesta.estado).length;
 document.getElementById('cuenta').textContent=`${n} de ${D.casos.length}`;
 document.getElementById('lista').innerHTML=D.casos.map((c,i)=>`<div class="caso${i==active?' act':''}" onclick="go(${i})">${esc(c.volumen)} ${c.pagina}, l. ${c.linea_marca??c.linea_copia??'?'}<span class="r">${{copia:'copia',indice:'índice',otra:'otra',dudoso:'?'}[choice(c)]||''}</span></div>`).join('');
 const c=D.casos[active],ch=choice(c),r=c.respuesta;
 const ln=c.linea_marca??c.linea_copia??(c.lineas_indice[0]??'?');
 const pag=c.partida?`${c.pagina}–${c.partida.pagina}`:c.pagina;
 document.getElementById('panel').innerHTML=`
 <p class="pregunta">${esc(c.volumen)}, p. ${pag}, línea ${ln}: ¿qué imprime el libro?</p><p class="gris">${c.tipo=="copia"?"la copia trae una palabra que el índice no da en esta página":"el índice da una forma que la copia no tiene en esta página"}${r.por_forma?" · respondida por la misma pareja en "+esc(r.por_forma.split("|").slice(0,2).join(" p. "))+" (no mirada aquí)":""}</p>
 ${c.llaves?`<p class="gris" style="color:#a40;font-weight:bold">errata de GRETIL: la copia trae esta palabra entre llaves { }. La errata no se toca.</p>`:''}
 <div class="opciones">
  <button class="${ch=='copia'?'sel':''}" onclick="answer('copia')"><kbd>1</kbd>${pair(c)[0]} <span class="gris">— como la copia</span></button>
  ${(c.indice_mostrado??c.indice)?`<button class="${ch=='indice'?'sel':''}" onclick="answer('indice')"><kbd>2</kbd>${pair(c)[1]} <span class="gris">— como el índice</span></button>`:`<button disabled><kbd>2</kbd><span class="gris">el índice no da nada en esta línea</span></button>`}
  <div class="otra"><input id="otra" placeholder="3 · otra forma" value="${ch=='otra'?esc(r.libro):''}"><button style="width:auto;margin:0" class="${ch=='otra'?'sel':''}" onclick="answer('otra')">guardar</button></div>
  <button class="${ch=='dudoso'?'sel':''}" onclick="answer('dudoso')"><kbd>4</kbd>no se puede decir</button>
  ${ch?`<button style="border:none;color:#888;padding:2px 12px" onclick="answer('')">quitar respuesta</button>`:''}
 </div>
 <div class="texto" id="texto">cargando…</div>`;
 const img=(p)=>`<img src="/indice-revision/escaneo?libro=${encodeURIComponent(c.libro)}&pagina=${p}" onerror="this.replaceWith('sin escaneo de la p. ${p}')">`;
 document.getElementById('escaneo').innerHTML=img(c.pagina)+(c.partida?img(c.partida.pagina):'');
 document.querySelector('.caso.act')?.scrollIntoView({block:'nearest'});
 fetch(`/api/indice-revision/pagina?volumen=${encodeURIComponent(c.volumen)}&pagina=${c.pagina}&copia=${encodeURIComponent(c.tramo||c.copia)}&linea=${c.linea_marca??c.linea_copia??0}&desfase=${c.desfase||0}`
  +(c.partida?`&antes=${encodeURIComponent(c.partida.antes)}&despues=${encodeURIComponent(c.partida.despues)}&siguiente=${c.partida.pagina}`:''))
  .then(r=>r.json()).then(r=>{const e=document.getElementById('texto');if(!e)return;
   e.innerHTML=r.texto+(r.siguiente?`\n\n<span class="gris">p. ${c.partida.pagina}:</span>\n`+r.siguiente:'');
   const m=e.querySelector('mark');if(m)e.scrollTop=m.offsetTop-e.offsetTop-e.clientHeight/2;});}
function go(i){active=i;render();}
async function answer(k){const c=D.casos[active];
 let estado='',libro='';
 if(k=='copia')estado='coincide';
 else if(k=='indice'){estado='difiere';libro=c.indice_mostrado??c.indice;if(!libro)return;}
 else if(k=='otra'){libro=document.getElementById('otra').value.trim();if(!libro){document.getElementById('otra').focus();return;}estado='difiere';}
 else if(k=='dudoso')estado='dudoso';
 const res=await fetch('/api/indice-revision/responde',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({grupo:G,clave:c.clave,estado,libro,nota:''})});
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
