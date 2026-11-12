(function(){
"use strict";
// Buscador de contratos: carga buscador/indice.json y, al buscar, los archivos de cada año (buscador/c_AAAA*.json).
// Contratista: [nombre, documento, integrantes si es consorcio o unión temporal]
// Fila: [entidad, contratista, firma AAAAMMDD, valor, tipo, orden, objeto, enlace, marca, id del contrato, número de la entidad]
//   enlace: número del aviso (CO1.NTC.<n>) o URL completa · marca: 0 normal, 1 recuperado del SECOP Integrado,
//   2 cifra descartada por error, 3 cifra por revisar, 4 consultado en línea en datos.gov.co.
// Los contratos de menos de COP 50 millones no caben en los archivos: se consultan en línea a datos.gov.co
// cuando la página lo permite (en el sitio propio sí; dentro de Claude no) y, si no, se ofrece el enlace de descarga.
var $ = function(id){ return document.getElementById(id); };
var INDICE = null, META = null, CARGA = {}, OBJ = {}, RES = [], PAGINA = 0, PAG = 10, ULTIMA = '';
var ENTN = [], PROVN = [], PDOC = [], ENIT = [];
var API = 'https://www.datos.gov.co/resource/jbjy-vk9h', TOPE_LINEA = 5e7, MAX_LINEA = 1000;

function norm(s){ return String(s||'').normalize('NFD').replace(/[̀-ͯ]/g,'').toUpperCase(); }
function fmtN(n){ var x=Math.round(n), s=String(Math.abs(x)).replace(/\B(?=(\d{3})+(?!\d))/g,'.'); return (x<0?'-':'')+s; }
function fmtV(v){ return 'COP ' + fmtV0(v); }
function fmtV0(v){
  function d1(x){ return x.toFixed(1).replace(/\.0$/,'').replace('.',','); }
  if (v >= 1e12) return d1(v/1e12) + ' billones';
  if (v >= 1e9)  return fmtN(Math.round(v/1e6)) + ' millones';
  return d1(v/1e6) + ' millones';
}
function fecha(f){ var s=String(f); return s.slice(6,8)+'/'+s.slice(4,6)+'/'+s.slice(0,4); }
function enlace(l){ return /^https?:/.test(l) ? l : 'https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.'+l+'&isFromPublicArea=True&isModal=False'; }
function el(tag, cls, txt){ var e=document.createElement(tag); if(cls) e.className=cls; if(txt!=null) e.textContent=txt; return e; }
function toks(s){ return norm(s).replace(/(\d)\.(?=\d)/g,'$1').split(/\s+/).filter(Boolean); }
function digitos(s){ return String(s||'').replace(/\D/g,''); }
function soloDig(s){ var d = digitos(s); return /^0*$/.test(d) ? '' : d; }
// botón con aspecto de enlace: un nombre que abre su búsqueda
function botonBusca(txt, q, nombre, cls){
  var b = el('button', 'abus' + (cls ? ' ' + cls : ''), txt); b.type = 'button';
  b.title = 'Ver sus contratos'; b.setAttribute('aria-label', 'Buscar los contratos de ' + nombre);
  b.addEventListener('click', function(){ window.cazaBuscar(q); });
  return b;
}

function json(u){ return fetch(u).then(function(r){ if(!r.ok) throw new Error(r.status); return r.json(); }); }
// Al abrir la página solo se baja el índice (unos 200 KB). La lista de contratistas (prov_1.json, prov_2.json…,
// unos 18 MB) se baja con la primera búsqueda: quien no busca no la descarga.
function indice(){
  if (!INDICE) INDICE = json('buscador/indice.json').then(function(m){
      ENTN = m.ent.map(norm); ENIT = m.ent_nit || [];
      return m; })['catch'](function(e){ INDICE = null; throw e; });
  return INDICE;
}
function meta(){
  if (!META) META = indice().then(function(m){
      if (m.prov || !m.prov_partes) return m;
      var ps = []; for (var i=1; i<=m.prov_partes; i++) ps.push(json('buscador/prov_'+i+'.json'));
      return Promise.all(ps).then(function(r){ m.prov = [].concat.apply([], r); return m; });
    }).then(function(m){
      // nombres sin tildes y documentos solo con dígitos, una vez, para no repetirlo en cada fila
      PROVN = m.prov.map(function(p){ return norm(p[0]+' '+(p[2]||'')); });
      PDOC = m.prov.map(function(p){ return digitos(p[1]); });
      return m; })['catch'](function(e){ META = null; throw e; });
  return META;
}
// Máscaras de archivos: cada contratista y cada entidad traen un número cuyos bits dicen en qué archivos aparecen
// (en el orden de m.archivos). Son más de 32 archivos, así que no se usan los operadores de bits de JavaScript.
var B32 = 4294967296;
function oM(a, b){ return (((Math.floor(a/B32) | Math.floor(b/B32)) >>> 0) * B32) + (((a % B32) | (b % B32)) >>> 0); }
function yM(a, b){ return (((Math.floor(a/B32) & Math.floor(b/B32)) >>> 0) * B32) + (((a % B32) & (b % B32)) >>> 0); }
function bit(x, i){ return Math.floor(x / Math.pow(2, i)) % 2 === 1; }
// Qué archivos hace falta bajar. Devuelve {mask: null (todos) o número, todos: true si se muestran contratos de cualquier valor}.
function alcance(m, f){
  if (!m.archivos || !m.prov || m.prov[0] === undefined || m.prov[0][3] === undefined) return {mask:null, todos:false};
  var doc = f.d || f.n, mask = null, todos = false, i, mk;
  if (doc){
    mk = 0; var hayP = false, hayE = false;
    for (i=0; i<PDOC.length; i++) if (mismoDoc(PDOC[i], doc)){ mk = oM(mk, m.prov[i][3]); hayP = true; }
    for (i=0; i<ENIT.length; i++) if (mismoDoc(ENIT[i], doc)){ mk = oM(mk, (m.ent_arch||[])[i] || 0); hayE = true; }
    // «cédula 123»: si nadie tiene ese documento no hay nada que bajar. Un número suelto puede ser un contrato: se busca en todo.
    // Contratista: salen todos sus contratos. NIT de una entidad (que firma miles): se respeta el «Valor mínimo».
    // Si el documento no aparece en ningún archivo, igual se consulta en línea lo de menos de COP 50 millones.
    if (hayP || hayE || f.d){ mask = mk; todos = !hayE; }
  }
  var tk = campos(f.k), te = campos(f.e), j;
  if (tk.length){
    mk = 0;
    for (i=0; i<PROVN.length; i++){
      for (j=0; j<tk.length; j++) if (!tiene(PROVN[i], tk[j]) && PDOC[i].indexOf(tk[j]) < 0) break;
      if (j === tk.length) mk = oM(mk, m.prov[i][3]);
    }
    mask = mask === null ? mk : yM(mask, mk); todos = true;
  }
  if (te.length && m.ent_arch){
    mk = 0;
    for (i=0; i<ENTN.length; i++){
      for (j=0; j<te.length; j++) if (!tiene(ENTN[i], te[j])) break;
      if (j === te.length) mk = oM(mk, m.ent_arch[i]);
    }
    mask = mask === null ? mk : yM(mask, mk);
  }
  return {mask:mask, todos:todos};
}
// Cada año tiene tres archivos: c_AAAA.json (500 millones o más), c_AAAA_m.json (100 a 500 millones)
// y c_AAAA_p.json (50 a 100 millones). Los dos últimos solo se descargan si el valor mínimo los incluye.
function archivo(k){
  if (!CARGA[k]) CARGA[k] = indice().then(function(m){
    if (!m.por_archivo || !m.por_archivo[k]) return [];
    return fetch('buscador/c_'+k+'.json').then(function(r){ if(!r.ok) throw new Error(r.status); return r.json(); })
      .then(function(rows){
        // texto libre de cada fila: objeto, número del contrato e identificador del SECOP, sin tildes
        OBJ[k] = rows.map(function(r){ return norm(r[6]+' '+(r[10]||'')+' '+(r[9]||'')); });
        return rows; });
  });
  return CARGA[k];
}

// ---------- palabras clave al comienzo: «cédula 1020304050», «contrato 399 de 2023», «entidad Invías» ----------
var CLAVES = {CONTRATO:'c', CEDULA:'d', CC:'d', NIT:'d', DOCUMENTO:'d', ENTIDAD:'e', CONTRATISTA:'k', PROVEEDOR:'k', OBJETO:'o'};
var NOMBRES = {d:'cédula o NIT', c:'contrato', e:'entidad', k:'contratista', o:'objeto', n:'número'};
// Una palabra clave cuenta si va al comienzo o si lleva dos puntos («entidad: Invías contratista: consorcio»).
function interpretar(q){
  var s = String(q||'').trim(), f = {libre:'', d:'', c:'', e:'', k:'', o:'', n:'', usados:[]};
  var rx = /(^|\s)(contrato|c[eé]dula|cc|nit|documento|entidad|contratista|proveedor|objeto)(?=[\s:]|$)\s*(:)?\s*/gi, m, cortes = [];
  while ((m = rx.exec(s))){ var ini = m.index + m[1].length; if (ini === 0 || m[3]) cortes.push({ini:ini, fin:rx.lastIndex, k:CLAVES[norm(m[2])], txt:m[0].trim()}); }
  f.libre = cortes.length ? s.slice(0, cortes[0].ini) : s;
  cortes.forEach(function(c, i){
    var v = s.slice(c.fin, i+1 < cortes.length ? cortes[i+1].ini : s.length).trim();
    // cédula y contrato necesitan un número; si no lo tienen, se buscan como texto («contrato de obra»)
    if (!v || ((c.k === 'd' || c.k === 'c') && !/\d/.test(v))){ f.libre += ' ' + c.txt + ' ' + v; return; }
    if (c.k === 'd') v = docNum(v);
    f[c.k] = f[c.k] ? f[c.k] + ' ' + v : v;
    if (f.usados.indexOf(c.k) < 0) f.usados.push(c.k);
  });
  f.libre = f.libre.trim();
  // sin palabra clave también se reconocen los números: «93379766» (cédula, NIT o id del contrato) y «399 de 2023»
  if (!f.usados.length){
    if (/^[\d.\s-]+$/.test(f.libre) && digitos(f.libre).length >= 5){ f.n = docNum(f.libre); f.libre = ''; f.usados.push('n'); }
    else if (/^(n[o°º]\.?\s*)?\d{1,6}\s*(de|-|\/)\s*(19|20)\d{2}$/i.test(f.libre)){ f.c = f.libre; f.libre = ''; f.usados.push('c'); }
    else if (/^co1\.pccntr\.\d+$/i.test(f.libre)){ f.c = f.libre; f.libre = ''; f.usados.push('c'); }
  }
  return f;
}
function docNum(v){ var x = String(v).replace(/[.\s]/g,''), dv = /^(\d{6,})-\d$/.exec(x); return dv ? dv[1] : digitos(x); }
function describir(f){
  var p = [];
  if (f.n) p.push('el número ' + f.n + ' como cédula, NIT o contrato');
  if (f.d) p.push('cédula o NIT ' + f.d);
  if (f.c) p.push('contrato ' + f.c);
  if (f.e) p.push('entidad «' + f.e + '»');
  if (f.k) p.push('contratista «' + f.k + '»');
  if (f.o) p.push('objeto «' + f.o + '»');
  if (f.libre && p.length) p.push('«' + f.libre + '» en cualquier campo');
  return p.join(' · ');
}
// documento igual, o igual salvo el dígito de verificación del NIT
function mismoDoc(a, b){ return !!a && !!b && (a === b || (a.length === b.length+1 && a.indexOf(b) === 0) || (b.length === a.length+1 && b.indexOf(a) === 0)); }
function contrato(r, v){
  var id = String(r[9]||''), ref = norm(r[10]||''), u = norm(v).replace(/^CO1\.PCCNTR\./,'').replace(/^(NO|N[°º])\.?\s*/,'').trim();
  if (id && id === u) return true;
  if (!ref) return false;
  var a = ref.replace(/[^A-Z0-9]/g,''), b = u.replace(/[^A-Z0-9]/g,'');
  // solo un número: tiene que ser una parte completa del número de la entidad («399» no encuentra «1399»)
  if (/^\d+$/.test(b)) return ref.split(/[^A-Z0-9]+/).indexOf(b) >= 0;
  return a.indexOf(b) >= 0;
}

// ---------- texto libre: palabras, «frases exactas» entre comillas y -palabras excluidas ----------
var VACIAS = {DE:1, DEL:1, LA:1, LAS:1, EL:1, LOS:1, Y:1, E:1, O:1, U:1, EN:1, PARA:1, POR:1, CON:1, A:1, AL:1, SU:1, SUS:1, QUE:1, UN:1, UNA:1};
// singular y plural: «puentes» se busca como «PUENT» y encuentra puente y puentes; «hospitales» como «HOSPITAL»
function raiz(t){ return /\d/.test(t) ? t : t.length > 5 && /ES$/.test(t) ? t.slice(0,-2) : t.length > 4 && /S$/.test(t) ? t.slice(0,-1) : t; }
function palabrasDe(s){
  var frases = [], exc = [];
  s = norm(s).replace(/"([^"]+)"|“([^”]+)”/g, function(_, a, b){ frases.push((a||b).replace(/\s+/g,' ').trim()); return ' '; })
             .replace(/(^|\s)-(\S+)/g, function(_, sp, w){ exc.push(raiz(w)); return ' '; });
  var todas = toks(s), inc = todas.filter(function(t){ return !VACIAS[t]; });
  if (!inc.length) inc = todas;   // «de la» a secas: se buscan tal cual
  return {inc: inc.map(raiz), frases: frases.filter(Boolean), exc: exc, frase: frases.length ? '' : inc.join(' ')};
}
// palabras de tres letras o menos («PAE», «ICA», «SAS») cuentan solo como palabra completa: «PAE» no encuentra «PAEZ»
function esLetra(c){ return (c >= 65 && c <= 90) || (c >= 48 && c <= 57); }
function tiene(h, t){
  var i = h.indexOf(t); if (t.length > 3 || i < 0) return i >= 0;
  while (i >= 0){ if (!esLetra(h.charCodeAt(i-1)) && !esLetra(h.charCodeAt(i+t.length))) return true; i = h.indexOf(t, i+1); }
  return false;
}
function campos(te){ return toks(te).filter(function(t){ return !VACIAS[t]; }).map(raiz); }
// Devuelve un puntaje (0 = no coincide). minimo: cuántas palabras deben aparecer (todas, salvo en la búsqueda amplia).
function filtro(f, minimo){
  var L = palabrasDe(f.libre), te = campos(f.e), tk = campos(f.k), to = campos(f.o);
  var nInc = L.inc.length, req = minimo == null ? nInc : minimo;
  return function(r, obj){
    var j, s = 1, en = ENTN[r[0]], pn = PROVN[r[1]], pd = PDOC[r[1]], ni = ENIT[r[0]] || '';
    if (f.n){
      if (mismoDoc(pd, f.n)) s += 20; else if (mismoDoc(ni, f.n)) s += 15; else if (contrato(r, f.n)) s += 20; else return 0;
    }
    if (f.d){ if (mismoDoc(pd, f.d)) s += 20; else if (mismoDoc(ni, f.d)) s += 15; else return 0; }
    if (f.c){ if (contrato(r, f.c)) s += 20; else return 0; }
    for (j=0;j<te.length;j++) if (!tiene(en, te[j])) return 0;
    for (j=0;j<tk.length;j++) if (!tiene(pn, tk[j]) && pd.indexOf(tk[j]) < 0) return 0;
    for (j=0;j<to.length;j++) if (!tiene(obj, to[j])) return 0;
    for (j=0;j<L.exc.length;j++){ var x=L.exc[j]; if (en.indexOf(x) >= 0 || pn.indexOf(x) >= 0 || obj.indexOf(x) >= 0) return 0; }
    for (j=0;j<L.frases.length;j++){ var fr=L.frases[j];
      if (pn.indexOf(fr) >= 0) s += 12; else if (en.indexOf(fr) >= 0) s += 10; else if (obj.indexOf(fr) >= 0) s += 6; else return 0; }
    if (nInc){
      var hits = 0;
      for (j=0;j<nInc;j++){ var t=L.inc[j], h=0;
        if (tiene(pn, t)) h = 3; else if (tiene(en, t)) h = 2; else if (tiene(obj, t)) h = 1;
        else if (pd.indexOf(t) >= 0 || ni.indexOf(t) >= 0) h = 3;
        if (h){ hits++; s += h; } }
      if (hits < req) return 0;
      s += hits * 4;
      // las palabras juntas y en orden pesan más: «consorcio vial» en el nombre del contratista
      if (L.frase && nInc > 1){ if (pn.indexOf(L.frase) >= 0) s += 10; else if (en.indexOf(L.frase) >= 0) s += 8; else if (obj.indexOf(L.frase) >= 0) s += 4; }
    }
    return s;
  };
}
// ---------- consulta en línea a datos.gov.co (contratos de menos de COP 50 millones) ----------
function sq(s){ return "'" + String(s).replace(/'/g,"''") + "'"; }
// Solo filtros exactos en $where (fecha, valor, orden, documento): los LIKE con comodines tardan más de un minuto.
// Las palabras van en $q (búsqueda de texto completo, rápida pero sensible a tildes) y el campo se revisa después aquí.
function condiciones(f, y0, m0, y1, m1, ord, vmin, conValor){
  var fin = new Date(y1, m1, 0).getDate(), w = [];
  w.push("fecha_de_firma between '" + y0 + '-' + ('0'+m0).slice(-2) + "-01T00:00:00' and '" + y1 + '-' + ('0'+m1).slice(-2) + '-' + fin + "T23:59:59'");
  if (conValor){ w.push('valor_del_contrato < ' + TOPE_LINEA); if (vmin > 0) w.push('valor_del_contrato >= ' + vmin); }
  if (ord !== '') w.push("orden like " + sq(['Territorial','Nacional','Corporaci','No Definido'][+ord] + '%'));
  if (f.d) w.push('(documento_proveedor = ' + sq(f.d) + ' or nit_entidad = ' + sq(f.d) + ')');
  if (f.n) w.push('(documento_proveedor = ' + sq(f.n) + ' or nit_entidad = ' + sq(f.n) + ' or id_contrato = ' + sq('CO1.PCCNTR.' + f.n) + ')');
  return w.join(' and ');
}
// para datos.gov.co: sin comillas ni palabras excluidas (esas se revisan aquí después)
function palabras(f){ var l = f.libre.replace(/(^|\s)-\S+/g,' ').replace(/["”]/g,' ').replace(/\s+/g,' ').trim(); return [l, f.c, f.e, f.k, f.o].filter(Boolean).join(' '); }function url(params){ return Object.keys(params).filter(function(k){ return params[k]; }).map(function(k){ return '$' + k + '=' + encodeURIComponent(params[k]); }).join('&'); }
function pedir(u){
  var c = typeof AbortController === 'function' ? new AbortController() : null, t = setTimeout(function(){ if (c) c.abort(); }, 30000);
  return fetch(u, c ? {signal:c.signal} : {}).then(function(r){ clearTimeout(t); if (!r.ok) throw new Error(r.status); return r.json(); });
}
function ordIdx(s){ var u = norm(s); return u.indexOf('TERRITORIAL') === 0 ? 0 : u.indexOf('NACIONAL') === 0 ? 1 : u.indexOf('CORPORACI') === 0 ? 2 : 3; }
function deApi(x){
  var fs = String(x.fecha_de_firma||''), u = (x.urlproceso && x.urlproceso.url) || '', n = /noticeUID=CO1\.NTC\.(\d+)/.exec(u);
  var obj = String(x.objeto_del_contrato||'').replace(/\s+/g,' ').trim(); if (obj.length > 170) obj = obj.slice(0,167).trim() + '…';
  var doc = String(x.documento_proveedor||''); if (/^(No Definido|No Aplica|Sin Descripcion)$/i.test(doc)) doc = '';
  var ref = String(x.referencia_del_contrato||''); if (/^(No Definido|Sin Descripcion)$/i.test(ref)) ref = '';
  return [String(x.nombre_entidad||''), [String(x.proveedor_adjudicado||''), doc], +fs.slice(0,10).replace(/-/g,''), +x.valor_del_contrato || 0,
          String(x.tipo_de_contrato||'No Definido'), ordIdx(x.orden), obj, n ? n[1] : u, 4, String(x.id_contrato||'').replace(/^CO1\.PCCNTR\./,''), ref];
}
function enLinea(f, y0, m0, y1, m1, ord, vmin, sort){
  var w = condiciones(f, y0, m0, y1, m1, ord, vmin, true), q = palabras(f), L = palabrasDe(f.libre), revisar = !!(f.c || f.e || f.k || f.o || L.exc.length || L.frases.length);
  var sel = 'nombre_entidad,nit_entidad,orden,proveedor_adjudicado,documento_proveedor,fecha_de_firma,valor_del_contrato,tipo_de_contrato,objeto_del_contrato,urlproceso,id_contrato,referencia_del_contrato';
  var te = toks(f.e), tk = toks(f.k), to = toks(f.o);
  function cumple(x, r){
    var en = norm(x.nombre_entidad), pn = norm(x.proveedor_adjudicado) + ' ' + digitos(x.documento_proveedor), ob = norm(x.objeto_del_contrato), j;
    if (f.c && !contrato(r, f.c)) return false;
    for (j=0;j<L.exc.length;j++) if (en.indexOf(L.exc[j]) >= 0 || pn.indexOf(L.exc[j]) >= 0 || ob.indexOf(L.exc[j]) >= 0) return false;
    for (j=0;j<L.frases.length;j++) if (en.indexOf(L.frases[j]) < 0 && pn.indexOf(L.frases[j]) < 0 && ob.indexOf(L.frases[j]) < 0) return false;
    for (j=0;j<te.length;j++) if (en.indexOf(te[j]) < 0) return false;
    for (j=0;j<tk.length;j++) if (pn.indexOf(tk[j]) < 0) return false;
    for (j=0;j<to.length;j++) if (ob.indexOf(to[j]) < 0) return false;
    return true;
  }
  return Promise.all([
    pedir(API + '.json?' + url({select:sel, where:w, q:q, order: sort === 'f' ? 'fecha_de_firma DESC' : 'valor_del_contrato DESC', limit:String(MAX_LINEA)})),
    revisar ? Promise.resolve(null) : pedir(API + '.json?' + url({select:'count(*) as n, sum(valor_del_contrato) as v', where:w, q:q}))
  ]).then(function(r){
    var filas = [];
    r[0].forEach(function(x){ var y = deApi(x); if (!revisar || cumple(x, y)) filas.push(y); });
    if (r[1]) return {filas:filas, n:+(r[1][0]||{}).n || 0, v:+(r[1][0]||{}).v || 0, parcial:false};
    // con palabra clave de campo el total sale de lo revisado; si llegó el tope, puede haber más
    return {filas:filas, n:filas.length, v:filas.reduce(function(s, y){ return s + y[3]; }, 0), parcial: r[0].length >= MAX_LINEA};
  });
}
var MESES = ['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre'];
function llenarAnios(m){
  var d=$('bDesde'), h=$('bHasta'), dm=$('bDesdeMes'), hm=$('bHastaMes');
  m.anios.forEach(function(y){ d.appendChild(new Option(y, y)); h.appendChild(new Option(y, y)); });
  MESES.forEach(function(n, i){ var t=n.charAt(0).toUpperCase()+n.slice(1); dm.appendChild(new Option(t, i+1)); hm.appendChild(new Option(t, i+1)); });
  d.value = m.anios[0]; h.value = m.anios[m.anios.length-1];
  dm.value = 1; hm.value = 12;
}
function periodo(y0, m0, y1, m1, m){
  var a = MESES[m0-1] + ' de ' + y0, b = MESES[m1-1] + ' de ' + y1;
  // si el periodo llega hasta el mes de la actualización o después, se dice la fecha real de corte
  var h = m && /(\S+) de (\d{4})$/.exec(m.hasta || '');
  if (h && MESES.indexOf(h[1]) >= 0 && y1*100+m1 >= (+h[2])*100 + MESES.indexOf(h[1])+1) b = 'el ' + m.hasta;
  return a === b ? 'en ' + a : 'entre ' + a + ' y ' + b;
}

function buscar(){
  var q = $('bQ').value.trim(), y0=+$('bDesde').value, y1=+$('bHasta').value, m0=+$('bDesdeMes').value, m1=+$('bHastaMes').value;
  if (y0*100+m0 > y1*100+m1){ var t=y0; y0=y1; y1=t; t=m0; m0=m1; m1=t; }
  var f0 = y0*10000 + m0*100 + 1, f1 = y1*10000 + m1*100 + 31;
  var ord=$('bOrden').value, vSel=+$('bMin').value, sort=$('bSort').value;
  var f = interpretar(q), hayCriterio = !!(f.libre || f.usados.length);
  var firma = [q,y0,m0,y1,m1,ord,vSel,sort].join('|'); ULTIMA = firma;
  $('bMeta').textContent = 'Buscando…' + (META ? '' : ' La primera búsqueda puede tardar unos segundos.');
  $('bT').tBodies[0].innerHTML=''; $('bTabla').hidden=true; $('bPag').innerHTML=''; $('bFuera').hidden=true;
  meta().then(function(m){
    if (firma !== ULTIMA) return;
    // por cédula, NIT o contratista se baja solo lo de esa persona o empresa, así que se muestran contratos de cualquier valor
    var al = alcance(m, f), vmin = al.todos ? 0 : vSel;
    var anios = [];
    for (var y=y1; y>=y0; y--){
      var ks = [];
      [String(y)].concat(vmin < 5e8 ? [y+'_m'] : [], vmin < 1e8 ? [y+'_p'] : []).forEach(function(k){
        var i = (m.archivos||[]).indexOf(k);
        if (al.mask !== null && i >= 0 && !bit(al.mask, i)) return;
        // los archivos grandes vienen en partes (c_2025_p.json, c_2025_p2.json…); solo se piden las que existen
        [k, k+'2', k+'3', k+'4'].forEach(function(kk){ if (!m.por_archivo || m.por_archivo[kk]) ks.push(kk); });
      });
      if (ks.length) anios.push({y:y, ks:ks});
    }
    // todas las descargas empiezan ya, del año más reciente al más viejo; los resultados se muestran a medida que llegan
    anios.forEach(function(a){ a.ks.forEach(archivo); });
    var linea = vmin < TOPE_LINEA && hayCriterio
      ? enLinea(f, y0, m0, y1, m1, ord, vmin, sort)['catch'](function(){ return null; }) : Promise.resolve(undefined);
    var lotes = [], res = [], PUNT = new Map(), ok = filtro(f);
    function recorre(rows, obj, fn){
      for (var k=0; k<rows.length; k++){
        var x=rows[k];
        if (x[3] < vmin || x[2] < f0 || x[2] > f1) continue;
        if (ord !== '' && x[5] !== +ord) continue;
        var s = fn(x, obj[k]); if (s){ res.push(x); PUNT.set(x, s); }
      }
    }
    function ordena(a){
      return a.sort(sort==='f' ? function(a,b){ return b[2]-a[2] || b[3]-a[3]; }
             : sort==='r' && hayCriterio ? function(a,b){ return (PUNT.get(b)||0)-(PUNT.get(a)||0) || b[3]-a[3]; }
             : function(a,b){ return b[3]-a[3]; });
    }
    function paso(i){
      if (firma !== ULTIMA) return;
      if (i >= anios.length) return fin();
      return Promise.all(anios[i].ks.map(archivo)).then(function(rs){
        if (firma !== ULTIMA) return;
        rs.forEach(function(rows, j){ var obj = OBJ[anios[i].ks[j]] || []; lotes.push([rows, obj]); recorre(rows, obj, ok); });
        if (i + 1 < anios.length){
          // avance: lo encontrado hasta ahora, con la primera página ya a la vista
          var mt=$('bMeta'); mt.innerHTML='';
          mt.appendChild(document.createTextNode('Buscando… van '));
          mt.appendChild(el('strong', null, fmtN(res.length)));
          mt.appendChild(document.createTextNode(' contrato' + (res.length===1?'':'s') + ' de ' + y1 + (anios[i].y < y1 ? ' a ' + anios[i].y : '') + '. Faltan ' + (anios[i+1].y === y0 ? y0 : anios[i+1].y + ' a ' + y0) + '.'));
          if (res.length){ RES = ordena(res.slice()); $('bTabla').hidden = false; pagina(m); }
        }
        // pausa breve entre años para que la página no se congele mientras revisa
        return new Promise(function(r){ setTimeout(r, 0); }).then(function(){ return paso(i+1); });
      });
    }
    function fin(){
      // si ningún contrato tiene todas las palabras, se muestran los que tienen casi todas, primero los que más tienen
      var nPal = palabrasDe(f.libre).inc.length, amplia = false;
      if (!res.length && nPal >= 2){
        amplia = true; var fa = filtro(f, nPal >= 4 ? nPal - 2 : nPal - 1);
        lotes.forEach(function(l){ recorre(l[0], l[1], fa); });
      }
      return linea.then(function(enl){
        if (firma !== ULTIMA) return;
        var nLoc = res.length, suma=0, err=0;
        res.forEach(function(x){ if (x[8]===2) err++; else suma+=x[3]; });
        if (enl) res = res.concat(enl.filas);
        RES = ordena(res); $('bTabla').hidden = !res.length;
        var total = nLoc + (enl ? enl.n : 0), sumaT = suma + (enl ? enl.v : 0);
        var mt=$('bMeta'); mt.innerHTML='';
        var d = describir(f); if (d) mt.appendChild(el('span', 'bint', 'Buscando: ' + d));
        if (!total && al.todos && (f.d || f.n) && !f.libre && !f.e && !f.k && !f.o && !f.c){
          mt.appendChild(document.createTextNode('Este documento no aparece en ningún contrato ' + (enl === null ? 'de COP 50 millones o más ' : '') + 'del SECOP II firmado ' + periodo(y0, m0, y1, m1, m) + (ord !== '' ? ' con entidades de nivel ' + m.ord[+ord].toLowerCase() : '') + '.'));
        } else if (!total){
          mt.appendChild(document.createTextNode('No hay contratos' + (vmin > 0 ? ' de ' + fmtV(vmin) + ' o más' : '') + ' que coincidan' + (q && !d ? ' con «'+q+'»' : '') + ' ' + periodo(y0, m0, y1, m1, m) + '.'));
        } else {
          if (amplia) mt.appendChild(el('span', 'bint', 'Ningún contrato tiene todas las palabras. Estos tienen la mayoría; primero los que más tienen.'));
          mt.appendChild(el('strong', null, fmtN(total)));
          mt.appendChild(document.createTextNode(' contrato' + (total===1?'':'s') + ' por '));
          mt.appendChild(el('strong', null, fmtV(sumaT)));
          mt.appendChild(document.createTextNode(' ' + periodo(y0, m0, y1, m1, m) + (err ? ' (sin contar '+err+' con cifras descartadas por error)' : '') + '.'));
          if (al.todos && vSel > 0) mt.appendChild(el('span', 'bint', 'Como buscas una persona, una empresa o un número de documento, salen sus contratos de cualquier valor, sin importar el «Valor mínimo».'));
        }
        if (vmin < TOPE_LINEA){
          var nota;
          if (!hayCriterio) nota = 'Para ver también los contratos de menos de COP 50 millones, escribe qué buscar.';
          else if (enl === null) nota = 'Aquí no se pueden consultar los contratos de menos de COP 50 millones. Descárgalos de datos.gov.co con el enlace de abajo.';
          else if (enl) nota = enl.n ? fmtN(enl.n) + (enl.n === 1 ? ' es de menos de COP 50 millones y viene' : ' son de menos de COP 50 millones y vienen') + ' de una consulta en línea a datos.gov.co' + (enl.parcial ? '; se revisaron los primeros ' + fmtN(MAX_LINEA) + ' resultados y puede haber más: precisa la búsqueda o usa el enlace de descarga.' : enl.n > enl.filas.length ? '; en la tabla están los ' + fmtN(enl.filas.length) + ' ' + (sort==='f' ? 'más recientes' : 'de mayor valor') + ' de ese grupo.' : '.') : 'Ninguno de menos de COP 50 millones coincide.';
          if (nota) mt.appendChild(el('span', 'bint', nota));
        }
        if (!total) salidas(m, f, vmin, al, y0, m0, y1, m1);
        pagina(m);
        // medición de uso: solo el tipo de búsqueda y los filtros, nunca el texto escrito
        if (window.medirBusqueda) window.medirBusqueda(q, {resultados:total, periodo:y0+'-'+y1, orden:ord===''?'Todos':m.ord[+ord], valor_minimo:vmin,
          atajos: f.usados.map(function(k){ return NOMBRES[k]; }).join(', '), en_linea: enl ? 'sí' : (enl === null ? 'bloqueada' : 'no')});
        var fuera=$('bFuera');
        if (hayCriterio){
          fuera.href = API + '.csv?' + url({where: condiciones(f, y0, m0, y1, m1, ord, 0, false), q: palabras(f), order:'fecha_de_firma DESC', limit:'50000'});
          fuera.textContent = 'Descargar de datos.gov.co los contratos de cualquier valor que tienen esas palabras (CSV)';
          fuera.hidden = false;
        }
      });
    }
    PAGINA = 0;
    return paso(0);
  })['catch'](function(){
    if (firma === ULTIMA) $('bMeta').textContent = 'No se pudieron cargar los contratos. Revisa la conexión y vuelve a buscar.';
  });
}

// Sin resultados: qué se puede cambiar para encontrar algo, en botones que lo hacen de una vez
function salidas(m, f, vmin, al, y0, m0, y1, m1){
  var caja = el('span', 'bacciones'), n = 0;
  function boton(txt, fn){ var b = el('button', 'bacc', txt); b.type = 'button'; b.addEventListener('click', function(){ fn(); buscar(); }); caja.appendChild(b); n++; }
  if (vmin > 5e7 && !al.todos) boton('Buscar también desde COP 50 millones', function(){ $('bMin').value = '5e7'; });
  else if (vmin > 0 && !al.todos) boton('Buscar contratos de cualquier valor', function(){ $('bMin').value = '0'; });
  var a0 = m.anios[0], a1 = m.anios[m.anios.length-1];
  if (y0 > a0 || y1 < a1 || m0 > 1 || m1 < 12) boton('Buscar en todo el periodo (' + a0 + ' a ' + a1 + ')', function(){
    $('bDesde').value = a0; $('bHasta').value = a1; $('bDesdeMes').value = 1; $('bHastaMes').value = 12; });
  if ($('bOrden').value !== '') boton('Incluir todos los niveles de entidad', function(){ $('bOrden').value = ''; });
  if (f.e || f.k || f.o) boton('Buscar esas palabras en todos los campos', function(){ $('bQ').value = palabras(f); });
  if (n){ var mt = $('bMeta'); mt.appendChild(el('span', 'bint', 'Prueba con:')); mt.appendChild(caja); }
}

// Tabla de resultados: diez por página, con la misma paginación de las demás tablas del tablero
function pagina(m){
  var tb=$('bT').tBodies[0], npag=Math.ceil(RES.length/PAG);
  if (PAGINA > npag-1) PAGINA = Math.max(0, npag-1);
  tb.innerHTML='';
  for (var i=PAGINA*PAG, fin=Math.min(RES.length, i+PAG); i<fin; i++){
    var r=RES[i], p = typeof r[1] === 'number' ? m.prov[r[1]] : r[1], tr=el('tr', r[8]===2 ? 'bx' : null);
    tr.appendChild(el('td','bf',fecha(r[2])));
    var en = typeof r[0] === 'number' ? m.ent[r[0]] : r[0], enit = typeof r[0] === 'number' ? soloDig(ENIT[r[0]]) : '';
    var te=el('td','be'); te.appendChild(botonBusca(en, enit || 'entidad ' + en, en)); tr.appendChild(te);
    var tp=el('td','bp'); tp.appendChild(botonBusca(p[0], soloDig(p[1]) || 'contratista ' + p[0], p[0], 'bpn')); if (p[1]) tp.appendChild(el('span','bdoc',String(p[1]).replace(/\d{4,}/g,function(d){ return d.replace(/\B(?=(\d{3})+(?!\d))/g,'.'); }))); if (p[2]){
      // cada integrante del consorcio abre su propia búsqueda
      var so=el('span','bsoc','Integrantes: ');
      String(p[2]).split(' · ').forEach(function(x, j){
        if (j) so.appendChild(document.createTextNode(' · '));
        var nom = x.replace(/\s*\([\d,.]+\s*%\)\s*$/, '');
        so.appendChild(botonBusca(x, 'contratista ' + nom, nom));
      });
      tp.appendChild(so);
    } tr.appendChild(tp);
    var to=el('td','bo'); to.appendChild(el('span','bobj',r[6])); var id = r[9] ? (/^\d+$/.test(r[9]) ? 'CO1.PCCNTR.' + r[9] : r[9]) : '';
    if (r[10] || id) to.appendChild(el('span','bnum','Contrato ' + [r[10], id].filter(function(x, i, a){ return x && a.indexOf(x) === i; }).join(' · ')));
    to.appendChild(el('span','btipo',(typeof r[4] === 'number' ? m.tipos[r[4]] : r[4]) + ' · ' + m.ord[r[5]]));
    if (r[8]===1) to.appendChild(el('span','bflag','Recuperado del SECOP Integrado'));
    if (r[8]===2) to.appendChild(el('span','bflag','Cifra descartada por error de registro'));
    if (r[8]===3) to.appendChild(el('span','bflag','Cifra por revisar'));
    tr.appendChild(to);
    tr.appendChild(el('td','num','COP '+fmtN(r[3])));
    var tl=el('td','bl'), a=el('a',null,'Ver en SECOP'); a.href=enlace(r[7]); a.target='_blank'; a.rel='noopener';
    a.setAttribute('aria-label', 'Ver en SECOP el contrato de ' + p[0]); tl.appendChild(a); tr.appendChild(tl);
    tb.appendChild(tr);
  }
  var pg=$('bPag'); pg.innerHTML='';
  if (npag > 1){
    var boton=function(t, destino, actual, etiqueta){
      var b=el('button'); b.type='button'; b.textContent=t;
      if (etiqueta) b.setAttribute('aria-label', etiqueta);
      if (actual) b.setAttribute('aria-current', 'page');
      if (destino===null) b.disabled=true;
      else b.addEventListener('click', function(){
        PAGINA=destino; pagina(m);
        // al cambiar de página se vuelve al comienzo de la tabla si quedó arriba de la pantalla
        var tab=$('bTabla'); if (tab.getBoundingClientRect().top < 0) tab.scrollIntoView({block:'start'});
      });
      pg.appendChild(b);
    };
    var hueco=function(){ pg.appendChild(el('span','pgap','…')); };
    boton('‹', PAGINA>0?PAGINA-1:null, false, 'Página anterior');
    var ini=Math.max(0, Math.min(PAGINA-3, npag-7)), fin2=Math.min(npag, ini+7);
    if (ini>0){ boton('1',0,false,'Página 1'); if (ini>1) hueco(); }
    for (var k=ini; k<fin2; k++) boton(String(k+1), k, k===PAGINA, 'Página '+(k+1));
    if (fin2<npag){ if (fin2<npag-1) hueco(); boton(fmtN(npag), npag-1, false, 'Página '+npag); }
    boton('›', PAGINA<npag-1?PAGINA+1:null, false, 'Página siguiente');
    pg.appendChild(el('span','pinfo', fmtN(RES.length)+' contratos · página '+fmtN(PAGINA+1)+' de '+fmtN(npag)));
  }
}

$('bForm').addEventListener('submit', function(e){ e.preventDefault(); buscar(); });
// «Ver un ejemplo»: llena la casilla con una búsqueda de muestra y la lanza; cada clic trae un ejemplo distinto
var EJEMPLOS = ['alimentación escolar', 'entidad Invías', 'contratista consorcio vial'], nEj = 0;
$('bEj').addEventListener('click', function(){
  $('bQ').value = EJEMPLOS[nEj % EJEMPLOS.length]; nEj++;
  this.textContent = 'Ver otro ejemplo';
  buscar();
});
// desde cualquier nombre del tablero o de los resultados: llena la casilla, busca y sube al buscador
window.cazaBuscar = function(q){
  $('bQ').value = q; buscar();
  $('buscar').scrollIntoView({block:'start'});
  try { $('bQ').focus({preventScroll:true}); } catch(e){}
};
// atajos: ponen la palabra clave al comienzo de la casilla y dejan el cursor listo para escribir
$('bAtajos').addEventListener('click', function(e){
  var b = e.target.closest('button[data-p]'); if (!b) return;
  var q = $('bQ'), resto = q.value.replace(/^\s*(contrato|c[eé]dula|cc|nit|documento|entidad|contratista|proveedor|objeto)(?=[\s:]|$)\s*:?\s*/i, '');
  q.value = b.getAttribute('data-p') + resto; q.focus();
  try { q.setSelectionRange(q.value.length, q.value.length); } catch(err){}
});
// deja el buscador como al abrir la página: casilla vacía, todo el periodo, filtros por defecto y sin resultados
$('bLimpiar').addEventListener('click', function(){
  indice().then(function(m){
    $('bQ').value=''; $('bDesde').value=m.anios[0]; $('bHasta').value=m.anios[m.anios.length-1];
    $('bDesdeMes').value=1; $('bHastaMes').value=12; $('bOrden').value=''; $('bMin').value='1e8'; $('bSort').value='r';
    ULTIMA=''; RES=[]; PAGINA=0;
    $('bT').tBodies[0].innerHTML=''; $('bTabla').hidden=true; $('bPag').innerHTML=''; $('bFuera').hidden=true; $('bMeta').textContent='';
    $('bQ').focus();
  });
});
['bDesde','bHasta','bDesdeMes','bHastaMes','bOrden','bMin','bSort'].forEach(function(id){ $(id).addEventListener('change', buscar); });

indice().then(function(m){
  llenarAnios(m);
  // texto corto, en frases simples, con la cifra resaltada
  var n=$('bNote'); n.textContent='';
  n.appendChild(el('p', 'b-lead', 'Escribe un nombre, una cédula o NIT, un número de contrato o un tema.'));
  var ul=el('ul','bayuda');
  [['Un nombre o un tema', ': «Hospital San Juan», «alimentación escolar». Primero salen los que más se parecen. Si buscas una persona o empresa, también ves los consorcios de los que hace parte.'],
   ['Un número', ': una cédula o un NIT («93379766», «899.999.055-4») o el número de un contrato («399 de 2023»).'],
   ['Una frase exacta', ', entre comillas: «"aseo y cafetería"».'],
   ['Sin una palabra', ', con un guion antes: «vigilancia -privada».'],
   ['En un solo campo', ': empieza con «entidad», «contratista» u «objeto», o usa los botones de abajo.'],
   ['Contratos de menor valor', ': en un tema, elige «COP 50 millones» o «Cualquier valor» en «Valor mínimo». Los de menos de COP 50 millones se consultan directamente en datos.gov.co; si la página no puede hacerlo, aparece un enlace para descargarlos. Al buscar la cédula, el NIT o el nombre de un contratista ya salen todos.']
  ].forEach(function(x){ var li=el('li'); li.appendChild(el('strong', null, x[0])); li.appendChild(document.createTextNode(x[1])); ul.appendChild(li); });
  $('bComo').appendChild(ul);  // estado inicial: solo el buscador; los contratos aparecen al buscar
}).catch(function(){ $('bMeta').textContent = 'No se pudo cargar el buscador. Recarga la página.'; });
})();
