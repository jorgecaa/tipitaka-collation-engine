
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const n=x=>x.toLocaleString('es');
const FILTERS=['todos','pendientes','difieren','coinciden','dudosos','blacklist','otros'];
let L=[],E=[],P={},EE=[],CE=[],SCANS={};
function edition(k,siglum){
  const scan=SCANS[k]?.[siglum==='Eᵉ'?'Ee':'Ce'];
  if(scan&&scan.estado==='sin_scan')return {estado:'sin escaneo compatible',bloqueada:true};
  // A book may have both note review and page transcription (Nett): if note review
  // has no cases yet but transcription has unreviewed pages, use the latter.
  const found=[];
  for(const e of E){
    if(e.sigla!==siglum)continue;
    const q=P[e.ruta],v=q&&q.libros&&q.libros[k];
    if(v){
      const states=q.estados_libros?.[k];
      found.push({ruta:e.ruta,h:states?states.todos-states.pendientes:v[0],p:states?states.pendientes:v[1],d:states?states.dudosos:v[2],bl:states?states.blacklist:(v[3]||0),unidad:q.unidad||'',estados:states||{}});
    }
  }
  if(found.length){
    const r=found[0];
    const t=found.find(x=>x.unidad&&x.p);
    if(t&&found.length>1&&!(r.estados.todos||0))return {...t,porRevisar:true};
    return r;
  }
  const available=(siglum==='Eᵉ'?EE:CE).includes(k);
  return {estado:!available?'sin texto':E.some(e=>e.sigla===siglum&&!P[e.ruta])?'contando…':E.some(e=>e.sigla===siglum&&P[e.ruta]?.error)?'error al contar':'sin revisión activa'};
}
function tableCell(k,siglum,v){
  const scan=SCANS[k]?.[siglum==='Eᵉ'?'Ee':'Ce'];
  const scanStatus=scan?({disponible:'Escaneo compatible disponible',parcial:'Escaneo parcial',sin_scan:'Sin escaneo compatible — revisión bloqueada'}[scan.estado]||'Escaneo sin verificar'):'Comprobando escaneo…';
  const backup=`<span class="respaldo ${scan?.estado||''}" title="${esc(scan?.motivo||'')}">${scan?.url?`<a href="${esc(scan.url)}" target="_blank" rel="noopener">${esc(scanStatus)}</a>`:esc(scanStatus)}</span>${scan?.editor?`<span class="motivo-scan">${esc(scan.editor)}</span>`:''}${scan?.motivo?`<span class="motivo-scan">${esc(scan.motivo)}</span>`:''}`;
  const title=v.ruta?`<a href="${esc(v.ruta)}?libro=${encodeURIComponent(k)}">${siglum}</a>`:scan?.url?`<a href="${esc(scan.url)}">${siglum}</a>`:`<b>${siglum}</b>`;
  const digits=FILTERS.map(f=>v.ruta?`<a href="${esc(v.ruta)}?libro=${encodeURIComponent(k)}&filtro=${f}"${f==='otros'?' title="Estos casos se incluyen en pendientes"':''}><b>${n(v.estados[f]||0)}</b> ${f}</a>`:`<span>— ${f}</span>`).join('');
  return `<div class="edicion">${title}${backup}<span class="detalle">${v.ruta?(v.porRevisar?'transcripción por revisar':v.unidad?esc(v.unidad):(v.p||v.d?'por revisar':'sin pendientes')):scan?.url?'Consultar escaneo · sin transcripción PTS para cotejo':esc(v.estado)}</span><span class="cifras">${digits}</span></div>`;
}

function render(){
  const bs=L.map(([k,name])=>{const ce=edition(k,'Cᵉ'),ee=edition(k,'Eᵉ');return {k,nom: name,ce,ee,p:(ce.p||0)+(ee.p||0),d:(ce.d||0)+(ee.d||0),bl:(ce.bl||0)+(ee.bl||0)}});
  bs.sort((a,b)=>((b.p+b.d)>0)-((a.p+a.d)>0));
  document.getElementById('filas').innerHTML=bs.map(b=>`<div class="fila"><div class="nom"><b>${esc(b.nom)}</b><span>${esc(b.k)}</span><div class="barra" style="margin-top:7px"><i style="width:${((b.ce.h||0)+(b.ee.h||0)+b.p)?100*Math.max(0,(b.ce.h||0)+(b.ee.h||0)-b.d)/((b.ce.h||0)+(b.ee.h||0)+b.p):0}%"></i></div></div>${tableCell(b.k,'Cᵉ',b.ce)}${tableCell(b.k,'Eᵉ',b.ee)}</div>`).join('');
  const views=E.filter(e=>P[e.ruta]).length;
  const totals=Object.fromEntries(FILTERS.map(f=>[f,bs.reduce((s,b)=>s+(b.ce.unidad?0:b.ce.estados?.[f]||0)+(b.ee.unidad?0:b.ee.estados?.[f]||0),0)]));
  const pages=Object.fromEntries(FILTERS.map(f=>[f,bs.reduce((s,b)=>s+(b.ee.unidad?b.ee.estados?.[f]||0:0),0)]));
  document.getElementById('resumen').innerHTML=`Notas con un solo testigo: `+FILTERS.map(f=>`<b>${n(totals[f])}</b> ${f}`).join(' · ')+(views<E.length?` · contando ${views} de ${E.length}…`:'')+`<br>Transcripción PTS por páginas: `+FILTERS.map(f=>`<b>${n(pages[f])}</b> ${f}`).join(' · ')+`<br>Recuentos por caso de revisión; una lectura puede abarcar varias palabras. Blacklist, Geiger, Sutta Nipāta y otros estados se incluyen en pendientes.`;

}

(async()=>{
  const d=await (await fetch('/api/inicio/lista')).json();L=d.libros;E=d.entradas;EE=d.ee_disponibles||[];CE=d.ce_disponibles||[];SCANS=d.escaneos||{};render();
  for(const e of E){
    try{P[e.ruta]=await (await fetch('/api/inicio/progreso?r='+encodeURIComponent(e.ruta))).json()}
    catch(x){P[e.ruta]={error:String(x)}}
    render();
  }
})();
