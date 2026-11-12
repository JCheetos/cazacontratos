"""Construcción de datos.json (antes build_data3.ps1).

Une SECOP II (jbjy-vk9h, nivel contrato) con SECOP I (rpmr-utcd y f789-7hwg, contados por contrato
distinto). Los identificadores de los dos sistemas son disjuntos, así que sumar no duplica.
"""
import math
import os

from comun import (DictCI, a_json, clave, clave_cultura, dep, entero, escribir_texto, leer_csv,
                   limpio, log, nit_canonico, ruta, solo_digitos, tipo)

ORDENES = ['Territorial', 'Nacional', 'Corporación Autónoma', 'No Definido']
VACIAS = {'DE', 'DEL', 'LA', 'LAS', 'LOS', 'EL', 'Y', 'EN', 'PARA', 'POR', 'CON', 'SUS', 'UN', 'UNA'}
BORDE = {'DE', 'DEL', 'Y', 'EN', 'PARA', 'POR', 'CON'}


def ym(s):
    return s[:7]


def yr(s):
    return s[:4]


def ngrama_comun(arr, frac):
    if len(arr) == 1:
        return arr[0]
    minimo = math.ceil(len(arr) * frac)
    claves = [' ' + clave(x) + ' ' for x in arr]
    tok = clave(arr[0]).split()
    if not tok:
        tok = ['']
    for largo in range(len(tok), 0, -1):
        for i in range(0, len(tok) - largo + 1):
            ng = ' '.join(tok[i:i + largo])
            if len(ng) < 4:
                continue
            if not [w for w in ng.split() if w.upper() not in VACIAS]:
                continue
            hits = sum(1 for k in claves if (' ' + ng + ' ') in k)
            if hits >= minimo:
                p = ng.split()
                while len(p) > 1 and p[0].upper() in BORDE:
                    p = p[1:]
                while len(p) > 1 and p[-1].upper() in BORDE:
                    p = p[:-1]
                r = ' '.join(p)
                if len(r) >= 4:
                    return r
    return ''


def corte_separador(variantes):
    t = variantes[0]
    pos = [p for p in (t.find(s) for s in (' - ', ' – ', '//', '- ', ' -', '-')) if p >= 4]
    if not pos:
        return ''
    pref = t[:min(pos)].strip()
    if len(pref) < 4:
        return ''
    k = clave(pref)
    hits = sum(1 for v in variantes if clave(v).startswith(k))
    return pref if hits * 3 >= len(variantes) else ''


def etiqueta_inst(variantes, ord_idx, dep_idx, deptos):
    if len(variantes) == 1:
        return variantes[0], 0
    tc = ngrama_comun(variantes, 1.0)
    if len(tc) >= 4:
        return tc, 1
    cs = corte_separador(variantes)
    if len(cs) >= 4:
        return cs, 2
    tr = ngrama_comun(variantes, 0.7)
    if len(tr) >= 4:
        return tr, 3
    if ord_idx == 0 and dep_idx >= 0:
        return deptos[dep_idx], 4
    return variantes[0], 5


def ordenar_desc_n(filas):
    # Sort-Object { -[int]$_.n }: mayor a menor; los empates conservan el orden del archivo
    return sorted(filas, key=lambda r: -entero(r['n']))


def construir():
    src = ruta()
    L = lambda n: leer_csv(src / n)
    aot, mo, mt, ea = L('anio_orden_tipo.csv'), L('mes_orden.csv'), L('mes_tipo.csv'), L('entidad_anio.csv')
    da, na, nm, nf = L('depto_anio.csv'), L('nit_anio.csv'), L('nit_meta.csv'), L('nit_nombre_full.csv')
    s1m, s1t, s1e, s1d = L('s1_mes.csv'), L('s1_anio_tipo.csv'), L('s1_ent_anio.csv'), L('s1_depto_anio.csv')

    # ---------- índices
    meses = sorted({ym(r['m']) for r in mo}, key=clave_cultura)
    anios = sorted({yr(r['a']) for r in aot}, key=clave_cultura)
    tset, peso = [], DictCI()
    for r in aot + s1t:
        k = tipo(r['tipo_de_contrato'])
        if k not in tset:
            tset.append(k)
        peso[k] = peso.get(k, 0) + entero(r['n'])
    tipos = sorted(tset, key=lambda t: -peso[t])
    dset = []
    for r in da:
        k = dep(r['departamento'])
        if k not in dset:
            dset.append(k)
    for r in s1d:
        k = dep(r['departamento_entidad'])
        if k not in dset:
            dset.append(k)
    deptos = sorted(dset, key=clave_cultura)

    i_mes = DictCI({m: i for i, m in enumerate(meses)})
    i_ano = DictCI({a: i for i, a in enumerate(anios)})
    i_tip = DictCI()
    for i, t in enumerate(tipos):
        i_tip[t] = i
    i_ord = DictCI({o: i for i, o in enumerate(ORDENES)})
    i_dep = DictCI()
    for i, d in enumerate(deptos):
        i_dep[d] = i
    ord_idx = lambda o: i_ord[o] if o in i_ord else 3
    dep_idx = lambda x: i_dep[dep(x)] if dep(x) in i_dep else -1

    # ---------- NIT canónico
    nits9 = set()
    for r, c in [(r, 'nit_entidad') for r in nf] + [(r, 'nit_entidad') for r in na] + [(r, 'nit_de_la_entidad') for r in s1e]:
        d = solo_digitos(r[c])
        if len(d) == 9:
            nits9.add(d)

    def canon(n, nombre):
        c = nit_canonico(n, nits9)
        return c if c else 'sn:' + clave(nombre)

    # ---------- unidades de contratación (solo SECOP II)
    i_u, u_nombres, u_meta = DictCI(), [], {}
    for r in ea:
        n = r['nombre_entidad']
        if n not in i_u:
            i_u[n] = len(u_nombres)
            u_nombres.append(n)
            u_meta[len(u_nombres) - 1] = (ord_idx(r['orden']), dep_idx(r['departamento']))
    uni = [[limpio(n), u_meta[i][0], u_meta[i][1]] for i, n in enumerate(u_nombres)]
    f_ua = [[i_u[r['nombre_entidad']], i_ano[yr(r['a'])], entero(r['n']), entero(float(r['v']))] for r in ea]

    # ---------- instituciones por NIT (ambos sistemas)
    var_por_nit = DictCI()
    for r in ordenar_desc_n(nf):
        c = canon(r['nit_entidad'], r['nombre_entidad'])
        lst = var_por_nit.get(c)
        if lst is None:
            lst = var_por_nit[c] = []
        l = limpio(r['nombre_entidad'])
        if l not in lst:
            lst.append(l)
    for r in ordenar_desc_n(s1e):
        c = canon(r['nit_de_la_entidad'], r['nombre_de_la_entidad'])
        lst = var_por_nit.get(c)
        if lst is None:
            lst = var_por_nit[c] = []
        l = limpio(r['nombre_de_la_entidad'])
        if l not in lst:
            lst.append(l)
    meta_por_nit = DictCI()
    for r in ordenar_desc_n(nm):
        c = canon(r['nit_entidad'], r.get('nombre_entidad'))   # nit_meta no trae nombre: queda vacío, como en PowerShell
        if c not in meta_por_nit:
            meta_por_nit[c] = (ord_idx(r['orden']), dep_idx(r['departamento']))
    for r in ordenar_desc_n(s1e):
        c = canon(r['nit_de_la_entidad'], r['nombre_de_la_entidad'])
        if c not in meta_por_nit:
            meta_por_nit[c] = (3, dep_idx(r['departamento_entidad']))

    nit_nombres, i_n = [], DictCI()
    for r in na:
        c = canon(r['nit_entidad'], '')
        if c not in i_n:
            i_n[c] = len(nit_nombres)
            nit_nombres.append(c)
    for r in s1e:
        c = canon(r['nit_de_la_entidad'], r['nombre_de_la_entidad'])
        if c not in i_n:
            i_n[c] = len(nit_nombres)
            nit_nombres.append(c)

    # llaves con dígito de verificación pegado que se reducen a otra llave
    claves_vpn = var_por_nit.claves()
    reduce_a = {}
    for k in claves_vpn:
        if k.startswith('sn:'):
            continue
        ck = canon(k, '')
        if ck != k:
            reduce_a.setdefault(ck.casefold(), []).append(k)

    inst = []
    for c in nit_nombres:
        variantes = list(var_por_nit[c]) if c in var_por_nit else []
        for k in reduce_a.get(c.casefold(), []):
            if k.casefold() != c.casefold():
                variantes += var_por_nit[k]
        vistos = []
        for v in variantes:          # Select-Object -Unique distingue mayúsculas
            if v not in vistos:
                vistos.append(v)
        variantes = vistos or [f'NIT {c}']
        mm = meta_por_nit[c] if c in meta_por_nit else (3, -1)
        et = etiqueta_inst(variantes, mm[0], mm[1], deptos)
        inst.append([et[0], mm[0], mm[1], c, len(variantes), et[1], variantes[:12]])

    # institución x año, SECOP II y SECOP I por separado
    acc_ii = {}
    for r in na:
        k = (i_n[canon(r['nit_entidad'], '')], i_ano[yr(r['a'])])
        a = acc_ii.setdefault(k, [0, 0.0])
        a[0] += entero(r['n'])
        a[1] += float(r['v'])
    f_ia = [[k[0], k[1], v[0], entero(v[1])] for k, v in acc_ii.items()]
    acc_i1 = {}
    for r in s1e:
        y = yr(r['a'])
        if y not in i_ano:
            continue
        k = (i_n[canon(r['nit_de_la_entidad'], r['nombre_de_la_entidad'])], i_ano[y])
        acc_i1[k] = acc_i1.get(k, 0) + entero(r['n'])
    f_i1 = [[k[0], k[1], v] for k, v in acc_i1.items()]

    # ---------- hechos
    f_mt = [[i_mes[ym(r['mes'])], i_tip[tipo(r['tipo_de_contrato'])], entero(r['n'])] for r in mt]
    f_mo = [[i_mes[ym(r['m'])], i_ord[r['orden']] if r['orden'] in i_ord else None, entero(r['n'])] for r in mo]
    f_aot = [[i_ano[yr(r['a'])], ord_idx(r['orden']), i_tip[tipo(r['tipo_de_contrato'])], entero(r['n']), entero(float(r['v']))] for r in aot]
    f_da = [[i_dep[dep(r['departamento'])], i_ano[yr(r['a'])], entero(r['n']), entero(float(r['v']))] for r in da]

    # SECOP I
    f_m1 = [[i_mes[ym(r['m'])], entero(r['n'])] for r in s1m if ym(r['m']) in i_mes]
    acc = {}
    for r in L('s1_mes_tipo.csv'):
        m = ym(r['m'])
        if m not in i_mes:
            continue
        k = (i_mes[m], i_tip[tipo(r['tipo_de_contrato'])])
        acc[k] = acc.get(k, 0) + entero(r['n'])
    f_mt1 = [[k[0], k[1], v] for k, v in acc.items()]
    acc = {}
    for r in s1t:
        y = yr(r['a'])
        if y not in i_ano:
            continue
        k = (i_ano[y], i_tip[tipo(r['tipo_de_contrato'])])
        acc[k] = acc.get(k, 0) + entero(r['n'])
    f_t1 = [[k[0], k[1], v] for k, v in acc.items()]
    acc = {}
    for r in s1d:
        y = yr(r['a'])
        if y not in i_ano:
            continue
        di = dep_idx(r['departamento_entidad'])
        if di < 0:
            continue
        k = (di, i_ano[y])
        acc[k] = acc.get(k, 0) + entero(r['n'])
    f_d1 = [[k[0], k[1], v] for k, v in acc.items()]

    # ---------- solo SECOP II: valores confiables
    vm, mx, ct = L('val_mes_limpio.csv'), L('max_mes_limpio.csv'), L('contratistas.csv')
    pn, pd, pu = L('ps_nit_anio.csv'), L('ps_depto_anio.csv'), L('ps_duracion.csv')
    f_vm = [[i_mes[ym(r['m'])], entero(r['n']), entero(float(r['s'])), entero(float(r['a'])), entero(float(r['mx']))]
            for r in vm if ym(r['m']) in i_mes]
    visto, f_mx = set(), []
    for r in sorted(mx, key=lambda r: -float(r['valor_del_contrato'])):
        m = ym(r['m'])
        if m not in i_mes:
            continue
        k = i_mes[m]
        if k in visto:
            continue
        visto.add(k)
        desc = r['descripcion_del_proceso']
        if len(desc) > 220:
            desc = desc[:217] + '...'
        f_mx.append([k, limpio(r['nombre_entidad']), r['proveedor_adjudicado'], r['tipo_de_contrato'],
                     entero(float(r['valor_del_contrato'])), desc, r['urlproceso']])
    f_ct = [[r['proveedor_adjudicado'], r['documento_proveedor'], entero(r['n']), entero(float(r['v']))] for r in ct]
    acc = {}
    for r in pn:
        y = yr(r['a'])
        if y not in i_ano:
            continue
        c = canon(r['nit_entidad'], '')
        if c not in i_n:
            continue
        k = (i_n[c], i_ano[y])
        acc[k] = acc.get(k, 0) + entero(r['n'])
    f_pn = [[k[0], k[1], v] for k, v in acc.items()]
    acc = {}
    for r in pd:
        y = yr(r['a'])
        if y not in i_ano:
            continue
        di = dep_idx(r['departamento'])
        if di < 0:
            continue
        k = (di, i_ano[y])
        acc[k] = acc.get(k, 0) + entero(r['n'])
    f_pd = [[k[0], k[1], v] for k, v in acc.items()]
    f_pu = [[r['duraci_n_del_contrato'], entero(r['n'])] for r in pu]
    f_gm = []
    for r in L('gasto_mes_tipo_limpio.csv'):
        m = ym(r['m'])
        if m not in i_mes:
            continue
        t = tipo(r['tipo_de_contrato'])
        if t not in i_tip:
            continue
        f_gm.append([i_mes[m], i_tip[t], entero(r['n']), entero(float(r['v']))])

    # cifras que no resisten el cotejo con su proceso
    cls = {'error': 0, 'inverosimil': 1, 'revisar': 2}
    f_er = []
    for r in sorted(L('errores.csv'), key=lambda r: -float(r['valor_publicado'])):
        m = ym(r['mes'])
        if m not in i_mes:
            continue
        ob = r['objeto']
        if len(ob) > 150:
            ob = ob[:147] + '...'
        vp = float(r['valor_proceso']) if r['valor_proceso'] else 0.0
        f_er.append([cls[r['clase']], i_mes[m], limpio(r['entidad']), tipo(r['tipo']), r['valor_publicado'], entero(vp),
                     r['contratista'], ob, r['url']])

    obj = {
        'asof': os.environ.get('SECOP_HOY', ''), 'meses': meses, 'anios': anios, 'tipos': tipos, 'ordenes': ORDENES,
        'deptos': deptos, 'uni': uni, 'ua': f_ua, 'inst': inst, 'ia': f_ia, 'i1': f_i1,
        'mt': f_mt, 'mo': f_mo, 'aot': f_aot, 'da': f_da, 'm1': f_m1, 't1': f_t1, 'd1': f_d1, 'mt1': f_mt1,
        'vm': f_vm, 'mx': f_mx, 'ctr': f_ct, 'psn': f_pn, 'psd': f_pd, 'psdur': f_pu, 'gmt': f_gm, 'err': f_er,
    }
    txt = a_json(obj)
    escribir_texto(src / 'datos.json', txt)
    log(f'tipos unificados: {len(tipos)}   deptos: {len(deptos)}')
    log(f'instituciones   : {len(inst)}   ia={len(f_ia)}  i1={len(f_i1)}')
    log(f'SECOP I  mes={len(f_m1)} tipo={len(f_t1)} depto={len(f_d1)}')
    log(f'JSON KB : {round(len(txt.encode()) / 1024)}')
    t2 = sum(r[3] for r in f_aot)
    t1 = sum(r[2] for r in f_t1)
    log(f'total SECOP II : {t2}')
    log(f'total SECOP I  : {t1}')
    log(f'total combinado: {t1 + t2}')


if __name__ == '__main__':
    construir()
