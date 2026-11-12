"""Buscador de contratos: descargas, índice, integrantes de consorcios y partición de archivos.
Reemplaza a buscador/bajar_indice*.ps1, bajar_integrado*.ps1, bajar_grupos.ps1, armar_indice2.ps1,
agregar_grupos.ps1 y partir.ps1.

Archivos que publica (buscador/pub/buscador):
  c_AAAA.json    contratos de COP 500 millones o más
  c_AAAA_m.json  de 100 a 500 millones
  c_AAAA_p.json  de 50 a 100 millones (objeto más corto, para que quepa)
  c_AAAA_x2.json … partes de los archivos de más de 12 MB (el artefacto de Claude no acepta más de 16 MB)
  indice.json    entidades, tipos, años, conteos y en qué archivos está cada entidad (ent_arch)
  prov_1.json, prov_2.json…  contratistas: [nombre, documento, integrantes, máscara de archivos]
Fila: [entidad, contratista, firma AAAAMMDD, valor, tipo, orden, objeto, enlace, marca, id del contrato, número de la entidad]
  marca: 0 normal, 1 recuperado del SECOP Integrado, 2 cifra descartada por error, 3 cifra por revisar.
"""
import datetime as dt
import json
import math
import os
import re
import sys
import unicodedata
from concurrent.futures import ThreadPoolExecutor

from comun import DictCI, leer_csv, log, ruta, soql_json

DIR = ruta('buscador')
# SECOP_BUSCADOR_PUB permite escribir en otra carpeta (para pruebas)
PUB = ruta(os.environ['SECOP_BUSCADOR_PUB']) if os.environ.get('SECOP_BUSCADOR_PUB') else DIR / 'pub' / 'buscador'
TOPE = 12 * 1024 * 1024
ORD = ['Territorial', 'Nacional', 'Corporación Autónoma', 'No Definido']
MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']

SEL_S2 = ('id_contrato,referencia_del_contrato,fecha_de_firma,nombre_entidad,nit_entidad,orden,departamento,proveedor_adjudicado,'
          'documento_proveedor,tipodocproveedor,es_grupo,tipo_de_contrato,modalidad_de_contratacion,valor_del_contrato,estado_contrato,'
          'objeto_del_contrato,urlproceso')
SEL_INT = ('numero_del_contrato, min(fecha_de_firma_del_contrato) as f, max(nombre_de_la_entidad) as ent, max(nit_de_la_entidad) as nit_ent, '
           'max(nivel_entidad) as orden, max(departamento_entidad) as dep, max(nom_raz_social_contratista) as prov, max(documento_proveedor) as doc, '
           'max(tipo_documento_proveedor) as tdoc, max(tipo_de_contrato) as tipo, max(modalidad_de_contrataci_n) as modal, '
           'max(valor_contrato::number) as v, max(objeto_a_contratar) as obj, max(url_contrato) as url')
# (archivo, desde, hasta): rangos de valor de cada descarga
TRAMOS = [('500m', 500_000_000, None), ('100m', 100_000_000, 500_000_000), ('50m', 50_000_000, 100_000_000)]


def _guarda(nombre, filas):
    with open(DIR / nombre, 'w', encoding='utf-8') as h:
        json.dump(filas, h, ensure_ascii=False, separators=(',', ':'))


def _rango(campo, desde, hasta):
    return f'{campo} >= {desde}' + (f' and {campo} < {hasta}' if hasta else '')


# ---------------------------------------------------------------- descargas
def bajar_secop2_anio(tramo, desde, hasta, y):
    hoy = dt.date.today()
    fin = f'{hoy.isoformat()}T23:59:59' if y == hoy.year else f'{y}-12-31T23:59:59'
    todo, off = [], 0
    while True:
        r = soql_json('jbjy-vk9h', {'select': SEL_S2, 'where': f"fecha_de_firma between '{y}-01-01T00:00:00' and '{fin}' and "
                                    + _rango('valor_del_contrato', desde, hasta), 'order': 'id_contrato', 'limit': '50000', 'offset': str(off)},
                      tiempo=1200, cache=False)
        todo += r
        off += 50000
        if len(r) != 50000:
            break
    return todo

def bajar_integrado(tramo, desde, hasta):
    """Contratos de SECOP II que siguen en el SECOP Integrado (dic. 2023 a hoy), para recuperar los que
    desaparecieron de la base de contratos de SECOP II en octubre de 2026."""
    hoy = dt.date.today()
    todo, m = [], dt.date(2023, 12, 1)
    while m <= hoy:
        sig = (m + dt.timedelta(days=32)).replace(day=1)
        # se pagina de a 50.000: la versión en PowerShell no lo hacía y en meses grandes perdía contratos
        off = 0
        while True:
            r = soql_json('rpmr-utcd', {'select': SEL_INT, 'where': f"origen='SECOPII' and fecha_de_firma_del_contrato >= '{m}' and "
                                        f"fecha_de_firma_del_contrato < '{sig}' and " + _rango('valor_contrato::number', desde, hasta),
                                        'group': 'numero_del_contrato', 'order': 'numero_del_contrato', 'limit': '50000', 'offset': str(off)},
                          tiempo=1200, cache=False)
            todo += r
            if len(r) < 50000:
                break
            off += 50000
            log(f'  integrado {tramo} {m}: más de {off:,} filas, sigue la página siguiente'.replace(',', '.'))
        m = sig
    _guarda(f'integrado_s2_{tramo}.json', todo)
    log(f'integrado_s2_{tramo}: TOTAL {len(todo)} · INTEGRADO_OK')


def bajar_grupos():
    """Integrantes de consorcios y uniones temporales de SECOP II (Grupos de Proveedores, ceth-n4bn)."""
    todo, off = [], 0
    while True:
        r = soql_json('ceth-n4bn', {'select': 'codigo_grupo,nombre_grupo,nit_grupo,nombre_participante,nit_participante,participacion',
                                    'order': 'codigo_grupo,nit_participante', 'limit': '50000', 'offset': str(off)}, tiempo=1200, cache=False)
        todo += r
        off += 50000
        if len(r) != 50000:
            break
    _guarda('grupos.json', todo)
    log(f'grupos: TOTAL {len(todo)} · GRUPOS_OK')


def bajar_todo(hilos=None):
    """Todas las descargas del buscador en paralelo. SECOP II va por tramo y año (unas 35 consultas
    independientes); al final cada tramo se guarda en orden de año, igual que antes."""
    DIR.mkdir(parents=True, exist_ok=True)
    hilos = hilos or int(os.environ.get('SECOP_HILOS', '4'))
    anios = list(range(2016, dt.date.today().year + 1))
    with ThreadPoolExecutor(hilos) as ex:
        s2 = {(t[0], y): ex.submit(bajar_secop2_anio, *t, y) for t in TRAMOS for y in anios}
        otras = [ex.submit(bajar_integrado, *t) for t in TRAMOS] + [ex.submit(bajar_grupos)]
        for tramo, _, _ in TRAMOS:
            todo = []
            for y in anios:
                todo += s2[(tramo, y)].result()      # si una descarga falla, se detiene todo
            _guarda(f'secop2_{tramo}.json', todo)
            log(f'secop2_{tramo}: TOTAL {len(todo)} · INDICE_OK')
        for f in otras:
            f.result()


# ---------------------------------------------------------------- índice
_ESP = re.compile(r'\s+')
_CTL = re.compile('[\u0080-\u009F]')
_NTC = re.compile(r'noticeUID=CO1\.NTC\.(\d+)')


def limpia(s):
    return _ESP.sub(' ', _CTL.sub(' ', '' if s is None else str(s))).strip()


def corto(s, n=170):
    t = limpia(s)
    return t[:n - 3].rstrip() + '…' if len(t) > n else t


def orden_de(s):
    u = ('' if s is None else str(s)).upper()
    return 0 if u.startswith('TERRITORIAL') else 1 if u.startswith('NACIONAL') else 2 if u.startswith('CORPORACI') else 3


def doc(d):
    x = limpia(d)
    # -eq de PowerShell no distingue mayúsculas: «NO APLICA» y «no aplica» también quedan vacíos
    return '' if x.casefold() in ('', 'no definido', 'no aplica', 'sin descripcion') else x


def id_c(s):
    return re.sub(r'^CO1\.PCCNTR\.', '', '' if s is None else str(s)).strip()


def ref(s):
    x = limpia(s)
    return '' if x.casefold() in ('no definido', 'sin descripcion') else x[:40]


def enlace(u):
    m = _NTC.search('' if u is None else str(u))
    return m.group(1) if m else ('' if u is None else str(u))


def clave_grupo(s):
    t = unicodedata.normalize('NFD', '' if s is None else str(s))
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^A-Z0-9]+', ' ', t.upper()).strip()


def num(v):
    return int(v) if float(v).is_integer() and abs(v) < 9e15 else v


def armar():
    errs = DictCI()
    for e in leer_csv(ruta('errores.csv')):
        errs[e['id_contrato']] = 2 if e['clase'] == 'error' else 3
    ent, ent_i, ent_nit = [], {}, []
    prov, prov_i = [], {}
    tip, tip_i = [], {}
    filas, vistos = {}, set()

    def i_ent(n, nit):
        k = n.upper()
        if k not in ent_i:
            ent_i[k] = len(ent)
            ent.append(n)
            ent_nit.append(re.sub(r'[^0-9]', '', '' if nit is None else str(nit)))
        return ent_i[k]

    def i_prov(n, d_):
        k = n.upper() + '|' + d_
        if k not in prov_i:
            prov_i[k] = len(prov)
            prov.append([n, d_])
        return prov_i[k]

    def i_tip(t):
        t = t or 'No Definido'
        if t not in tip_i:
            tip_i[t] = len(tip)
            tip.append(t)
        return tip_i[t]

    def agrega(y, v, fila):
        k = str(y) + ('' if v >= 5e8 else '_m' if v >= 1e8 else '_p')
        filas.setdefault(k, []).append(fila)

    for tramo, _, _ in TRAMOS:
        with open(DIR / f'secop2_{tramo}.json', encoding='utf-8-sig') as h:
            datos = json.load(h)
        for x in datos:
            idc = x.get('id_contrato')
            if idc in vistos:
                continue
            vistos.add(idc)
            v = float(x['valor_del_contrato'])
            marca = errs[idc] if idc in errs else 2 if v >= 1e13 else 0
            fs = str(x['fecha_de_firma'])
            u = x['urlproceso'].get('url', '') if isinstance(x.get('urlproceso'), dict) else ''
            agrega(int(fs[:4]), v, [i_ent(limpia(x.get('nombre_entidad')), x.get('nit_entidad')),
                                    i_prov(limpia(x.get('proveedor_adjudicado')), doc(x.get('documento_proveedor'))),
                                    int(fs[:10].replace('-', '')), num(v), i_tip(limpia(x.get('tipo_de_contrato'))), orden_de(x.get('orden')),
                                    corto(x.get('objeto_del_contrato'), 170 if v >= 1e8 else 110), enlace(u), marca, id_c(idc),
                                    ref(x.get('referencia_del_contrato'))])
        del datos
        log(f'secop2_{tramo}.json leído')
    rec = 0
    for tramo, _, _ in TRAMOS:
        with open(DIR / f'integrado_s2_{tramo}.json', encoding='utf-8-sig') as h:
            datos = json.load(h)
        for x in datos:
            idc = x.get('numero_del_contrato')
            if not idc or idc in vistos:
                continue
            vistos.add(idc)
            rec += 1
            v = float(x['v'])
            fs = str(x['f'])
            agrega(int(fs[:4]), v, [i_ent(limpia(x.get('ent')), x.get('nit_ent')), i_prov(limpia(x.get('prov')), doc(x.get('doc'))),
                                    int(fs[:10].replace('-', '')), num(v), i_tip(limpia(x.get('tipo'))), orden_de(x.get('orden')),
                                    corto(x.get('obj'), 170 if v >= 1e8 else 110), enlace(x.get('url')), 2 if v >= 1e13 else 1, id_c(idc), ''])
        del datos
        log(f'integrado_s2_{tramo}.json leído')

    con = agregar_grupos(prov)
    ent = [limpia(e) for e in ent]
    hoy = dt.date.today()
    meta = {'hasta': f'{hoy.day} de {MESES[hoy.month - 1]} de {hoy.year}', 'anios': sorted({int(k[:4]) for k in filas}),
            'total': sum(len(l) for l in filas.values()), 'minimo': 50_000_000, 'por_archivo': {}, 'recuperados': rec,
            'ent': ent, 'tipos': tip, 'ord': ORD, 'ent_nit': ent_nit, 'con_integrantes': con}
    escribir(filas, prov, meta)
    log(f"total {meta['total']} · recuperados del Integrado {rec} · contratistas {len(prov)} · entidades {len(ent)}")
    log(f'contratistas con integrantes: {con} de {len(prov)}')


def agregar_grupos(prov):
    """A cada consorcio o unión temporal le agrega sus integrantes y su participación (tercer campo del contratista)."""
    with open(DIR / 'grupos.json', encoding='utf-8-sig') as h:
        g = json.load(h)
    soc = {}
    for x in g:
        k = clave_grupo(x.get('nombre_grupo'))
        if not k:
            continue
        s = soc.setdefault(k, {})
        n = limpia(x.get('nombre_participante'))
        p = ''
        try:
            pv = float(str(x.get('participacion', '')).replace(',', '.'))
            if pv > 0:
                p = f'{round(pv, 2):.2f}'.rstrip('0').rstrip('.').replace('.', ',')
        except ValueError:
            pass
        nit = re.sub(r'[^0-9]', '', '' if x.get('nit_participante') is None else str(x.get('nit_participante')))[:9]
        kk = nit or clave_grupo(n)
        if kk not in s:
            s[kk] = n + (f' ({p} %)' if p else '')
    con = 0
    for i, pr in enumerate(prov):
        nombre = limpia(pr[0])
        k = clave_grupo(nombre)
        if k in soc:
            prov[i] = [nombre, pr[1], ' · '.join(soc[k].values())]
            con += 1
        else:
            prov[i] = [nombre, pr[1]]
    log(f'grupos en la base: {len(soc)}')
    return con


def _dump(o):
    t = json.dumps(o, ensure_ascii=False, separators=(',', ':'))
    return _CTL.sub(' ', t)


def escribir(filas, prov, meta):
    PUB.mkdir(parents=True, exist_ok=True)
    for f in list(PUB.glob('c_*.json')) + list(PUB.glob('prov_*.json')):
        f.unlink()
    pa = {}
    for k in sorted(filas):
        rows = filas[k]
        t = _dump(rows)
        n = max(1, math.ceil(len(t.encode()) / TOPE))
        if n > 4:
            raise RuntimeError(f'c_{k}.json necesita {n} partes y el buscador lee hasta 4: subir el tope en panel.js')
        tam = math.ceil(len(rows) / n)
        for i in range(n):
            parte = rows[i * tam:(i + 1) * tam]
            kk = k if i == 0 else f'{k}{i + 1}'
            (PUB / f'c_{kk}.json').write_text(_dump(parte) if n > 1 else t, encoding='utf-8')
            pa[kk] = len(parte)
        log(f'{k}: {len(rows)} contratos' + (f' en {n} partes' if n > 1 else '') + f', {len(t.encode()) / 2**20:.1f} MB')
    meta['por_archivo'] = pa
    # En qué archivos aparece cada contratista y cada entidad (un bit por archivo, en el orden de meta['archivos']).
    # Así una búsqueda por cédula, NIT o nombre del contratista descarga solo los archivos donde está,
    # no los cientos de megas de todos los años.
    claves = sorted(filas)
    meta['archivos'] = claves
    pm, em = [0] * len(prov), [0] * len(meta['ent'])
    for i, k in enumerate(claves):
        b = 1 << i
        for r in filas[k]:
            pm[r[1]] |= b
            em[r[0]] |= b
    if len(claves) > 52:
        raise RuntimeError(f'{len(claves)} archivos: la máscara de archivos no cabe en un número de JavaScript')
    meta['ent_arch'] = em
    # contratista: [nombre, documento, integrantes o '', máscara de archivos]
    prov = [[p[0], p[1], p[2] if len(p) > 2 else '', pm[i]] for i, p in enumerate(prov)]
    n = max(1, math.ceil(len(_dump(prov).encode()) / TOPE))
    tam = math.ceil(len(prov) / n)
    for i in range(n):
        (PUB / f'prov_{i + 1}.json').write_text(_dump(prov[i * tam:(i + 1) * tam]), encoding='utf-8')
    meta['prov_partes'] = n
    (PUB / 'indice.json').write_text(_dump(meta), encoding='utf-8')
    grande = [f.name for f in PUB.glob('*.json') if f.stat().st_size > 16 * 2**20]
    if grande:
        raise RuntimeError('siguen pasando de 16 MB: ' + ', '.join(grande))
    log(f"contratistas en {n} archivos · PARTIR_OK · archivo más grande: {max(f.stat().st_size for f in PUB.glob('*.json')) / 2**20:.1f} MB")


if __name__ == '__main__':
    if 'bajar' in sys.argv:
        bajar_todo()
    armar()
