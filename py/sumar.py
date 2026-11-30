"""Suma lo nuevo a la versión aprobada del 30 de septiembre de 2026 (antes actualizar/sumar_mes_nuevo2.ps1).

  Series mensuales: meses aprobados + meses nuevos de la corrida de hoy.
  Tablas por año (entidad, unidad, departamento, prestación de servicios) y acumuladas (contratistas, duración):
    2026 = aprobado + (hoy completo − hoy con corte al 30 de septiembre). La diferencia entre dos corridas
    del mismo día es exactamente lo firmado desde el 1 de octubre.
    Si una fila no existe en la corrida con corte (no pasaba el umbral), se usa la regla de respaldo:
    aprobado + max(0, hoy − aprobado), o el valor de hoy si tampoco estaba en la aprobada.
  Años posteriores a 2026: no los tocó la caída de octubre de 2026, así que van tal como llegan hoy.
"""
import math

from comun import DictCI, a_json, clave_cultura, escribir_texto, insertar_datos, leer_json, leer_texto, log, ruta
import correcciones


def sumar():
    d, a = ruta(), ruta('actualizar')
    OLD = leer_json(a / 'datos_30sep_RESPALDO.json')
    SEP = leer_json(a / 'datos_hoy_corte_sep.json')
    NEW = leer_json(a / 'datos_hoy_completo.json')

    j = lambda l: '|'.join(str(x) for x in l)
    for k in ('tipos', 'ordenes', 'deptos', 'anios'):
        o = j(OLD[k])
        if j(SEP[k]) != o:
            raise RuntimeError(f'cambió la lista de {k} en la corrida con corte')
        n = j(NEW[k])
        if k == 'anios':
            if not (n == o or n.startswith(o + '|')):
                raise RuntimeError(f'cambió la lista de anios (aprobada: {o} · hoy: {n})')
            for y in NEW[k][len(OLD[k]):]:
                if int(y) <= 2026:
                    raise RuntimeError(f'año nuevo inesperado: {y}')
        elif n != o:
            raise RuntimeError(f'cambió la lista de {k}')
    mv, mn = list(OLD['meses']), list(NEW['meses'])
    for i in range(len(mv)):
        if i >= len(mn) or mv[i] != mn[i]:
            raise RuntimeError(f'los meses no coinciden en {i}')
    if len(SEP['meses']) != len(mv):
        raise RuntimeError('la corrida con corte no termina en septiembre')
    corte = len(mv)
    if '2026' not in [str(x) for x in OLD['anios']]:
        raise RuntimeError('sin 2026')
    A26 = [str(x) for x in OLD['anios']].index('2026')

    out = dict(OLD)
    # ---- series mensuales (hm6: primeros seis días de agosto en años de cambio de gobierno)
    for k in ('hm', 'hg', 'mt', 'mo', 'm1', 'mt1', 'vm', 'mx', 'gmt', 'hm6'):
        out[k] = [r for r in OLD.get(k, []) if int(r[0]) < corte] + [r for r in NEW.get(k, []) if int(r[0]) >= corte]
    out['meses'] = mn
    out['anios'] = NEW['anios']

    # ---- listas de entidades: instituciones (inst + inst_extra) y unidades
    comb = lambda D: list(D['inst']) + list(D.get('inst_extra', []))
    k_inst = lambda e: str(e[3])
    k_uni = lambda e: f'{e[0]}|{e[1]}|{e[2]}'
    inst_o = comb(OLD)
    extra_o = list(OLD.get('inst_extra', []))
    idx_o = DictCI()
    for i, e in enumerate(inst_o):
        idx_o[k_inst(e)] = i
    uni_o = list(OLD['uni'])
    idx_u = DictCI()
    for i, e in enumerate(uni_o):
        idx_u[k_uni(e)] = i
    cuenta = {'inst': 0, 'uni': 0}

    def idx_inst(e):
        k = k_inst(e)
        if k not in idx_o:
            extra_o.append(e)
            inst_o.append(e)
            idx_o[k] = len(inst_o) - 1
            cuenta['inst'] += 1
        return idx_o[k]

    def idx_uni(e):
        k = k_uni(e)
        if k not in idx_u:
            uni_o.append(e)
            idx_u[k] = len(uni_o) - 1
            cuenta['uni'] += 1
        return idx_u[k]

    lista_de = lambda D, lista: comb(D) if lista == 'inst' else D['uni']

    def mapa(D, nombre, ent, lista, anio, clv, med):
        tk = {}
        if ent >= 0:
            for i, e in enumerate(lista_de(D, lista)):
                tk[i] = k_inst(e) if lista == 'inst' else k_uni(e)
        m = DictCI()
        for r in D.get(nombre, []):
            if anio >= 0 and int(r[anio]) != A26:
                continue
            k = '§'.join(tk[int(r[c])] if c == ent else str(r[c]) for c in clv)
            m[k] = {'fila': r, 'v': [float(r[c]) for c in med]}
        return m

    def une(nombre, ent, lista, anio, med):
        ancho = len(OLD[nombre][0]) if OLD.get(nombre) else 0
        clv = [c for c in range(ancho) if c not in med]
        mO, mS, mN = (mapa(D, nombre, ent, lista, anio, clv, med) for D in (OLD, SEP, NEW))
        lst_n = lista_de(NEW, lista) if ent >= 0 else None
        lst_s = lista_de(SEP, lista) if ent >= 0 else None
        res = [r for r in OLD[nombre] if anio >= 0 and int(r[anio]) != A26]
        # Sort-Object -Unique: sin distinguir mayúsculas, en orden alfabético
        vistas, claves = set(), []
        for k in sorted(mO.claves() + mN.claves() + mS.claves(), key=clave_cultura):
            if k.casefold() not in vistas:
                vistas.add(k.casefold())
                claves.append(k)
        sum_o = sum_r = 0.0
        for k in claves:
            o, s, n = mO.get(k), mS.get(k), mN.get(k)
            vals = []
            for jj in range(len(med)):
                vo = o['v'][jj] if o else 0.0
                vs = s['v'][jj] if s else 0.0
                vn = n['v'][jj] if n else 0.0
                if s:
                    x = vo + vn - vs
                elif n:
                    x = vo + max(0.0, vn - vo) if o else vn
                else:
                    x = vo
                vals.append(max(0.0, x))
            if vals[0] <= 0:
                continue
            base = (o or n or s)['fila']
            fila = list(base)
            if not o and ent >= 0:
                e = lst_n[int(n['fila'][ent])] if n else lst_s[int(s['fila'][ent])]
                fila[ent] = idx_inst(e) if lista == 'inst' else idx_uni(e)
            for jj, c in enumerate(med):
                v = vals[jj]
                fila[c] = int(v) if v == math.floor(v) and v < 9e15 else v
            res.append(fila)
            if o:
                sum_o += o['v'][0]
            sum_r += vals[0]
        post = 0
        if anio >= 0:
            for r in NEW.get(nombre, []):
                if int(r[anio]) <= A26:
                    continue
                fila = list(r)
                if ent >= 0:
                    e = lst_n[int(r[ent])]
                    fila[ent] = idx_inst(e) if lista == 'inst' else idx_uni(e)
                res.append(fila)
                post += 1
        if post:
            log(f'{nombre:<6} años desde 2027: {post:,} filas'.replace(',', '.'))
        out[nombre] = res
        etq = '2026' if anio >= 0 else 'acumulado'
        log(f'{nombre:<6} {etq}: {sum_o:,.0f} -> {sum_r:,.0f} (+{sum_r - sum_o:,.0f})'.replace(',', '.'))

    une('ia', 0, 'inst', 1, [2, 3])
    une('i1b', 0, 'inst', 1, [2])
    une('psn', 0, 'inst', 1, [2])
    une('ua', 0, 'uni', 1, [2, 3])
    une('hd', -1, '', 1, [4])
    une('hdt', -1, '', 1, [5])
    une('ctr', -1, '', -1, [2, 3])
    une('psdur', -1, '', -1, [1])
    out['inst_extra'] = extra_o
    out['uni'] = uni_o
    out['asof'] = NEW['asof']
    out.pop('ult_anual', None)
    out.pop('ult_anual_fecha', None)
    log(f"instituciones nuevas: {cuenta['inst']} · unidades nuevas: {cuenta['uni']}")

    # orden, departamento y nombres mal registrados en el SECOP (ver py/correcciones.py y correcciones_entidades.csv)
    correcciones.aplicar(out)
    txt = a_json(out)
    escribir_texto(d / 'datos_publicar.json', txt)
    html = leer_texto(d / 'dashboard.html')
    escribir_texto(d / 'contratos_dashboard.html', insertar_datos(html, txt))
    log(f"asof {out['asof']} · {len(txt) / 1024:,.0f} KB".replace(',', '.'))


if __name__ == '__main__':
    sumar()
