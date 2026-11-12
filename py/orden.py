"""Hechos con dimensión de orden para SECOP I y II (antes orden_datos.ps1).

  hm  = [mes, sistema (1 SECOP II, 2 SECOP I), orden, tipo, contratos]
  hd  = [depto, año, sistema, orden, contratos]
  hdt = [depto, año, sistema, orden, tipo, contratos]
  hg  = [mes, orden, tipo, contratos, valor]  SECOP II, sin las cifras descartadas
  hm6 = primeros seis días de agosto en años de cambio de gobierno
  io1 = [institución, orden] para instituciones que solo están en SECOP I
  inst_extra, i1b = instituciones separadas por NIT cruzado y su conteo de SECOP I
Lee datos_base.json y escribe datos_base_orden.json.
"""
import os
import re

from comun import (DictCI, a_json, clave, clave_cultura, dep, entero, escribir_texto, fmt_es, leer_csv,
                   leer_filas, leer_json, limpio, log, nit_canonico, ruta, tipo)

ORD2 = DictCI({'Territorial': 0, 'Nacional': 1, 'Corporación Autónoma': 2})
ORD1 = DictCI({'TERRITORIAL': 0, 'NACIONAL': 1, 'CAR': 2})
STOP = {'DE', 'DEL', 'LA', 'LAS', 'LOS', 'EL', 'Y', 'D', 'C', 'E', 'S', 'P', 'ESP', 'SAS', 'DISTRITAL', 'DISTRITO', 'MUNICIPAL',
        'MUNICIPIO', 'DEPARTAMENTAL', 'BOGOTA', 'CAPITAL', 'EN', 'PARA', 'OFICIAL', 'ENTIDAD', 'SITIO', 'WEB'}
ALIAS = DictCI({
    'BOGOTA D C INSTITUTO DISTRITAL DE RECREACION Y DEPORTE': '860061099',
    'BOGOTA D C INSTITUTO DISTRITAL DE LAS ARTES IDARTES': '900413030',
    # Pascual Bravo: SECOP I trae 890980153 y SECOP II 890980158-3 para la misma institución
    'ANTIOQUIA INSTITUTO TECNOLOGICO PASCUAL BRAVO INSTITUCION UNIVERSITARIA MEDELLIN': '890980158',
})
RX_HOSP = re.compile(r' (E S E|ESE|HOSPITAL|EMPRESA SOCIAL) ', re.I)


def o2(x):
    return ORD2[x] if x in ORD2 else 3


def o1(x):
    return ORD1[x] if x in ORD1 else 3


def leer(f):
    cab, filas = leer_filas(f, recorta=True)
    return {h: i for i, h in enumerate(cab)}, filas


def archivos(carpeta, patron):
    return sorted(carpeta.glob(patron), key=lambda p: clave_cultura(p.name))


def toks(s):
    return [t for t in clave(s).split() if t and t not in STOP]


def suma(h, k, n):
    h[k] = h.get(k, 0) + n


def orden():
    d = ruta()
    o = d / 'orden'
    txt = open(d / 'datos_base.json', encoding='utf-8-sig').read()
    DAT = leer_json(d / 'datos_base.json')
    i_mes = DictCI({str(m): i for i, m in enumerate(DAT['meses'])})
    i_ano = DictCI({str(a): i for i, a in enumerate(DAT['anios'])})
    i_tip = DictCI()
    for i, t in enumerate(DAT['tipos']):
        i_tip[str(t)] = i
    i_dep = DictCI()
    for i, x in enumerate(DAT['deptos']):
        i_dep[str(x)] = i
    sin_tipo, sin_dep = {}, {}

    def ti(t):
        u = tipo(t)
        if u in i_tip:
            return i_tip[u]
        sin_tipo[u] = 1
        return -1

    def di(x):
        u = dep(x)
        if u in i_dep:
            return i_dep[u]
        sin_dep[u] = 1
        return -1

    hm, hd, hg, hdt = {}, {}, {}, {}

    # ---- SECOP II
    for f in archivos(o, 's2_mot_*.csv'):
        x, filas = leer(f)
        for r in filas:
            m = r[x['m']][:7]
            if m not in i_mes:
                continue
            t = ti(r[x['tipo_de_contrato']])
            if t < 0:
                continue
            orr = o2(r[x['orden']])
            n = int(r[x['n']])
            v = float(r[x['v']] or '0')
            suma(hm, (i_mes[m], 1, orr, t), n)
            g = hg.setdefault((i_mes[m], orr, t), [0, 0.0])
            g[0] += n
            g[1] += v
    for f in archivos(o, 's2_dep_*.csv'):
        y = f.stem[7:]
        if y not in i_ano:
            continue
        x, filas = leer(f)
        for r in filas:
            dd = di(r[x['departamento']])
            if dd < 0:
                continue
            suma(hd, (dd, i_ano[y], 1, o2(r[x['orden']])), int(r[x['n']]))
    for f in archivos(o, 's2_dt_*.csv'):
        y = f.stem[6:]
        if y not in i_ano:
            continue
        x, filas = leer(f)
        for r in filas:
            dd = di(r[x['departamento']])
            if dd < 0:
                continue
            t = ti(r[x['tipo_de_contrato']])
            if t < 0:
                continue
            suma(hdt, (dd, i_ano[y], 1, o2(r[x['orden']]), t), int(r[x['n']]))
    # las cifras descartadas salen del gasto (conteo y valor), no de los conteos de contratos
    nx, vx = 0, 0.0
    for e in leer_csv(d / 'excluidos_orden.csv'):
        m = e['fecha_de_firma'][:7]
        if m not in i_mes:
            continue
        k = (i_mes[m], o2(e['orden']), ti(e['tipo_de_contrato']))
        if k not in hg:
            log(f"  AVISO: descartado sin celda de gasto {e['id_contrato']}")
            continue
        v = float(e['valor_del_contrato'])
        hg[k][0] -= 1
        nx += 1
        if v < 1e13:
            hg[k][1] -= v
            vx += v
    log(f'descartados restados del gasto: {nx} contratos, {round(vx / 1e12, 1)} billones')

    # ---- SECOP I
    def s1(filas, x, m, orr_col='ord'):
        for r in filas:
            mm = m if m else r[x['m']][:7]
            if mm not in i_mes:
                continue
            t = ti(r[x['tipo_de_contrato']])
            if t < 0:
                continue
            orr = o1(r[x[orr_col]])
            n = int(r[x['n']])
            suma(hm, (i_mes[mm], 2, orr, t), n)
            dd = di(r[x['departamento_entidad']])
            if dd >= 0:
                suma(hd, (dd, i_ano[mm[:4]], 2, orr), n)
                suma(hdt, (dd, i_ano[mm[:4]], 2, orr, t), n)
    for f in archivos(o, 's1i_2*.csv'):
        x, filas = leer(f)
        s1(filas, x, None)
    for f in archivos(o, 's1f_2*.csv'):
        m = f.stem[4:]
        if m not in i_mes:
            continue
        x, filas = leer(f)
        s1(filas, x, m)

    # ---- 1 al 6 de agosto de los años de cambio de gobierno
    hm6 = {}
    for f in archivos(o, 'ago6_s*_*.csv'):
        p = f.stem.split('_')
        sis = 1 if p[1] == 's2' else 2
        m = f'{p[2]}-08'
        if m not in i_mes:
            continue
        x, filas = leer(f)
        for r in filas:
            t = ti(r[x['tipo_de_contrato']])
            if t < 0:
                continue
            orr = o2(r[x['orden']]) if sis == 1 else o1(r[x['ord']])
            suma(hm6, (i_mes[m], sis, orr, t), int(r[x['n']]))
    f_m6 = [list(k) + [v] for k, v in hm6.items()]

    # ---- orden de las instituciones que solo están en SECOP I
    INST = DAT['inst']
    nits9, i_inst = set(), DictCI()
    for i, e in enumerate(INST):
        c = str(e[3])
        i_inst[c] = i
        if re.fullmatch(r'\d{9}', c):
            nits9.add(c)
    votos = {}
    for archivo, col in ((o / 's1i_ent.csv', 'nombre_de_la_entidad'), (o / 's1f_ent.csv', 'nombre_entidad')):
        if not archivo.exists():
            log(f'  AVISO: falta {archivo}; esas instituciones quedan sin orden')
            continue
        x, filas = leer(archivo)
        for r in filas:
            c = nit_canonico(r[x['nit_de_la_entidad']], nits9)
            if not c:
                c = 'sn:' + clave(r[x[col]])
            if c not in i_inst:
                continue
            orr = o1(r[x['ord']])
            if orr == 3:
                continue
            suma(votos, (i_inst[c], orr), int(r[x['n']]))
    mejor = {}
    for (ii, orr), n in votos.items():
        if ii not in mejor or n > mejor[ii][1]:
            mejor[ii] = (orr, n)
    io1 = [[ii, v[0]] for ii, v in mejor.items() if int(INST[ii][1]) == 3]
    ord_inst = {i: int(e[1]) for i, e in enumerate(INST)}
    for r in io1:
        ord_inst[r[0]] = r[1]

    # ---- NIT cruzados en SECOP I (ver orden_datos.ps1: una entidad territorial no puede estar en dos departamentos)
    DEPTOS = DAT['deptos']
    n_inst = len(INST)
    extra, i_extra, i1b, reunidos = [], {}, {}, {}
    n_sep = n_tot = n_reu = 0
    por_dep = {j: [] for j in range(len(DEPTOS))}
    for j, e2 in enumerate(INST):
        dj = int(e2[2])
        if ord_inst[j] != 0 or dj < 0:
            continue
        ok = [' ' + clave(str(v)) + ' ' for v in e2[6] if not re.match(r'^[^-]+ - ', str(v))]
        ok = [v for v in ok if re.search(r' (MUNICIPIO|ALCALDIA|MUNICIPAL) ', v, re.I)
              and not re.search(r' (E S E|ESE|HOSPITAL|SALUD|EMPRESA SOCIAL) ', v, re.I)]
        if ok:
            por_dep[dj].append((j, '|'.join(ok)))
    con_s2 = {int(r[0]) for r in DAT['ia']}
    gobs = []
    for j, e2 in enumerate(INST):
        if j not in con_s2 or ord_inst[j] != 0:
            continue
        vs = [' ' + clave(str(v)) + ' ' for v in e2[6]]
        vs = [v for v in vs if re.search(r' (GOBERNACION|DEPARTAMENTO|GOBIERNO DEPARTAMENTAL) ', v, re.I)
              and not re.search(r' (E S E|ESE|HOSPITAL|ASAMBLEA|CONTRALORIA|EMPRESA|INSTITUTO|LOTERIA|UNIVERSIDAD|SALUD) ', v, re.I)]
        if vs:
            gobs.append((j, int(e2[2]), '|'.join(vs)))
    n_sin_nit, sin_nit, por_nombre = 0, {}, {}
    dep_clave = {}
    for j, nm in enumerate(DEPTOS):
        nm = str(nm)
        if nm == 'No Definido':
            continue
        dep_clave[j] = ' ' + clave('BOGOTA' if nm == 'Distrito Capital de Bogotá' else nm) + ' '
    unid_por_dep = {}
    x, filas = leer(d / 'nit_nombre_full.csv')
    for r in filas:
        c = nit_canonico(r[x['nit_entidad']], nits9)
        if c not in i_inst:
            continue
        j = i_inst[c]
        if j not in con_s2:
            continue
        dj = di(r[x['departamento']])
        if dj < 0:
            continue
        nombre = r[x['nombre_entidad']]
        unid_por_dep.setdefault(dj, []).append((j, set(toks(nombre)), ' ' + clave(nombre) + ' ', nombre))
    ultima = {'u': ''}

    def busca_unidad(tk, d_row, es_hosp, es_alc):
        if len(tk) < (1 if es_alc else 2):
            return -1
        cands = {}
        for u in unid_por_dep[d_row]:
            if any(t not in u[1] for t in tk):
                continue
            if es_hosp != bool(RX_HOSP.search(u[2])):
                continue
            if es_alc:
                sobra = False
                for t in u[1]:
                    if re.fullmatch(r'(ALCALDIA|MUNICIPIO|MUNICIPAL|DESPACHO|ALCALDE)', t, re.I):
                        continue
                    if t.casefold() not in {q.casefold() for q in tk} and f' {t} ' not in dep_clave[d_row]:
                        sobra = True
                        break
                if sobra:
                    continue
            otro = False
            for k, dk in dep_clave.items():
                if k == d_row:
                    continue
                if dk in dep_clave[d_row]:
                    continue
                if dk in u[2]:
                    otro = True
                    break
            if not otro:
                cands[u[0]] = u[3]
        if len(cands) == 1:
            k = next(iter(cands))
            ultima['u'] = cands[k]
            return k
        return -1

    def destino_por_nombre(nombre, d_row):
        if d_row < 0 or d_row not in unid_por_dep:
            return -1
        m = re.match(r'^[^-]+ - (.+)$', nombre, re.I | re.S)
        if not m:
            return -1
        resto = m.group(1)
        cn_s1 = ' ' + clave(resto) + ' '
        es_hosp = bool(RX_HOSP.search(cn_s1))
        es_alc = bool(re.search(r' ALCALDIA MUNICIPIO DE ', cn_s1, re.I))
        tk0 = [t for t in toks(resto) if f' {t} ' not in dep_clave[d_row]]
        for intento in (1, 2):
            tk = tk0 if intento == 1 else [t for t in tk0 if not re.fullmatch(r'(ALCALDIA|ALCALDE|DESPACHO)', t, re.I)]
            if intento == 2 and len(tk) == len(tk0):
                break
            r = busca_unidad(tk, d_row, es_hosp, es_alc)
            if r >= 0:
                return r
        return -1

    def unicos(l):
        out = []
        for v in l:
            if v not in out:
                out.append(v)
        return out

    def destino_sin_nit(nombre, d_row):
        cn = clave(nombre)
        m = re.match(r'^(.+) GOBERNACION$', cn, re.I | re.S)
        if m:
            dk = ' ' + m.group(1).strip() + ' '
            c = unicos([g[0] for g in gobs if g[1] == d_row])
            if len(c) == 1:
                return c[0]
            c = unicos([g[0] for g in gobs if dk in g[2]])
            if len(c) == 1:
                return c[0]
        elif d_row >= 0 and re.search('ALCALDIA', cn, re.I) and re.search(r'MUNICIPIO DE (.+)$', cn, re.I | re.S):
            mun = ' ' + re.search(r'MUNICIPIO DE (.+)$', cn, re.I | re.S).group(1).strip() + ' '
            c = unicos([p[0] for p in por_dep[d_row] if int(p[0]) in con_s2 and mun in p[1]])
            if len(c) == 1:
                return c[0]
        return -1

    claves_inst = i_inst.claves()
    x, filas = leer(d / 's1_ent_anio.csv')
    for r in filas:
        y = r[3][:4]
        if y not in i_ano:
            continue
        c = nit_canonico(r[0], nits9)
        if not c:
            c = 'sn:' + clave(r[1])
        if c not in i_inst:
            continue
        ii = i_inst[c]
        n = int(r[4])
        n_tot += n
        d_row = di(r[2])
        d_inst = int(INST[ii][2])
        if ii not in con_s2:
            dest, via, ca = -1, 'regla', clave(r[1])
            if ca in ALIAS:
                ak = ALIAS[ca]
                for kk in [ak] + [k for k in claves_inst if len(k) == 10 and k.startswith(ak)]:
                    if kk in i_inst and i_inst[kk] in con_s2:
                        dest, via = i_inst[kk], 'alias'
                        break
            if dest < 0:
                dest = destino_sin_nit(r[1], d_row)
            if dest < 0:
                dest, via = destino_por_nombre(r[1], d_row), 'nombre'
            if dest >= 0 and dest != ii:
                n_sin_nit += n
                if via == 'nombre':
                    et = f"{INST[dest][0]} [NIT {INST[dest][3]}] por la unidad «{ultima['u']}»"
                else:
                    et = str(INST[dest][6][0])
                sin_nit[limpio(r[1])] = et
                if via == 'nombre':
                    por_nombre[limpio(r[1])] = 1
                suma(i1b, (dest, i_ano[y]), n)
                continue
        # si el nombre trae el departamento, manda el nombre
        cruza = False
        if ord_inst[ii] == 0 and d_row >= 0 and d_inst >= 0 and str(DEPTOS[d_inst]) != 'No Definido' and d_row != d_inst:
            cruza = True
            m = re.match(r'^(.+?) - ', r[1], re.I | re.S)
            if m:
                pre, dp = clave(m.group(1)), clave(str(DEPTOS[d_inst]))
                if pre == dp or dp.startswith(pre) or pre.startswith(dp):
                    cruza = False
        if cruza:
            cn = clave(r[1])
            dest = -1
            mm = re.search(r'MUNICIPIO DE (.+)$', cn, re.I | re.S)
            if re.search('ALCALDIA', cn, re.I) and mm:
                mun = ' ' + mm.group(1).strip() + ' '
                cands = unicos([p[0] for p in por_dep[d_row] if p[0] != ii and mun in p[1]])
                if len(cands) == 1:
                    dest = cands[0]
            if dest >= 0:
                ii = dest
                n_reu += n
                reunidos[cn] = str(INST[dest][6][0])
                suma(i1b, (ii, i_ano[y]), n)
                continue
            k = 'x:' + cn + '|' + str(d_row)
            if k not in i_extra:
                i_extra[k] = n_inst + len(extra)
                nom = limpio(r[1])
                extra.append([nom, 0, d_row, f'{INST[ii][3]} (en SECOP I lo usa otra entidad)', 1, 0, [nom]])
            ii = i_extra[k]
            n_sep += n
        suma(i1b, (ii, i_ano[y]), n)
    f_i1 = [[k[0], k[1], v] for k, v in i1b.items()]
    log(f'NIT cruzados: {len(reunidos)} alcaldias devueltas a su institucion ({fmt_es(n_reu).replace(".", ",")} contratos) '
        f'y {len(extra)} entidades separadas ({fmt_es(n_sep).replace(".", ",")} contratos), de {fmt_es(n_tot).replace(".", ",")} contratos de SECOP I')
    log(f'Sin NIT util en SECOP I: {len(sin_nit)} entidades unidas a su institucion ({len(por_nombre)} por nombre de unidad), '
        f'{fmt_es(n_sin_nit).replace(".", ",")} contratos')
    escribir_texto(d / 'sin_nit_unidos.txt', ''.join(f'{k}  ->  {sin_nit[k]}\n' for k in sorted(sin_nit, key=clave_cultura)))
    escribir_texto(d / 'reunidos.txt', ''.join(f'{k}  ->  {reunidos[k]}\n' for k in sorted(reunidos, key=clave_cultura)))

    # ---- salida
    f_m = [list(k) + [v] for k, v in hm.items()]
    f_dt = [list(k) + [v] for k, v in hdt.items()]
    f_d = [list(k) + [v] for k, v in hd.items()]
    f_g = [list(k) + [g[0], entero(g[1])] for k, g in hg.items() if not (g[0] <= 0 and g[1] <= 0)]
    nbar = len(leer_csv(d / 'barrido_contratos.csv')) if (d / 'barrido_contratos.csv').exists() else 0
    bloque = {'hm': f_m, 'hm6': f_m6, 'hd': f_d, 'hdt': f_dt, 'hg': f_g, 'io1': io1, 'inst_extra': extra, 'i1b': f_i1,
              'asof_orden': os.environ.get('SECOP_HOY', ''), 'nbar': nbar}
    je = a_json(bloque)
    b = txt.rstrip()
    out = b[:-1] + ',' + je[1:]
    escribir_texto(d / 'datos_base_orden.json', out)
    log(f'hm={len(f_m)} hd={len(f_d)} hg={len(f_g)} io1={len(io1)}  -> datos_base_orden.json {round(len(out) / 1024)} KB')
    if sin_tipo:
        log('tipos sin indice: ' + ' | '.join(sin_tipo))
    if sin_dep:
        log('deptos sin indice: ' + ' | '.join(sin_dep))
    t2 = sum(r[4] for r in f_m if r[1] == 1)
    t1 = sum(r[4] for r in f_m if r[1] != 1)
    g = sum(r[4] for r in f_g)
    log(f'contratos SECOP II: {fmt_es(t2).replace(".", ",")}   SECOP I: {fmt_es(t1).replace(".", ",")}   '
        f'gasto SECOP II cotejado: {round(g / 1e12, 1)} billones')


if __name__ == '__main__':
    orden()
