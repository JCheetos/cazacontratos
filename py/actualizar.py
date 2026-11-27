"""Una corrida completa de descarga y construcción (antes actualizar/actualizar.ps1) y el resumen con
controles (antes actualizar/resumen.ps1).

Deja datos.json y contratos_dashboard.html, actualizar/resumen.txt con lo que cambió y
actualizar/estado.json con el resultado. Si una fase falla, se detiene; las descargas trabajan en
carpetas temporales, así que los datos vigentes quedan intactos.

Uso: python py/actualizar.py [--fin AAAA-MM-DD] [--sin-descargas]
  --fin: corte de firma distinto al mes en curso (la corrida con corte al 30 de septiembre usa 2026-10-01).
"""
import argparse
import datetime as dt
import json
import os
import shutil
import traceback

from comun import a_json, escribir_texto, fmt_es, forzado, leer_csv, leer_json, primera_publicacion, ruta
import cce as m_cce
import construir as m_construir
import depuracion as m_dep
import descargas as m_desc
import orden as m_orden
import secop1 as m_s1


class Bitacora:
    def __init__(self, archivo):
        self.archivo = archivo
        archivo.parent.mkdir(parents=True, exist_ok=True)

    def __call__(self, t):
        l = f"[{dt.datetime.now():%H:%M:%S}] {t}"
        with open(self.archivo, 'a', encoding='utf-8', newline='') as h:
            h.write(l + '\n')
        print(l, flush=True)


def estado(a, fecha, fase, ok, msg):
    msg = str(msg).replace('"', "'").replace('\\', "'")
    escribir_texto(a / 'estado.json', '{"fecha":"%s","fase":"%s","ok":%s,"mensaje":"%s","hora":"%s"}' % (
        fecha, fase, 'true' if ok else 'false', msg, f'{dt.datetime.now():%H:%M}'))


def actualizar(fin=None, sin_descargas=False, base=None):
    """base: descarga aceptada con la que se compara (la última del mismo corte que pasó los controles).
    Sin base, usa actualizar/datos_anterior.json como antes. Devuelve el veredicto de los controles
    ({'publicar': bool, 'alertas': [...]}); quien llama decide qué hacer, pero «publicar: False» debe detener todo."""
    d, a = ruta(), ruta('actualizar')
    hoy = dt.date.today()
    fin = fin or (hoy.replace(day=1) + dt.timedelta(days=32)).replace(day=1).isoformat()
    os.environ['SECOP_HOY'], os.environ['SECOP_FIN'] = hoy.isoformat(), fin
    log = Bitacora(a / 'logs' / f'{hoy.isoformat()}.log')

    # los print de cada paso van también a la bitácora, con sangría
    import comun
    comun_log_original = comun.log

    def log_paso(t):
        log(f'  {t}')
    for mod in (comun, m_cce, m_construir, m_dep, m_desc, m_orden, m_s1):
        mod.log = log_paso

    def fase(nombre, fn):
        log(f'=== {nombre} ===')
        estado(a, hoy, nombre, False, 'en curso')
        try:
            fn()
        except Exception as e:
            log(f'  ERROR: {e}')
            for l in traceback.format_exc().splitlines():
                log(f'    {l}')
            estado(a, hoy, nombre, False, str(e))
            raise RuntimeError(f"Falló la fase '{nombre}': {e}") from e

    try:
        log(f'Actualización {hoy} · corte de firma < {fin}')
        # la versión de referencia es la última que quedó lista para publicar
        previo = None
        if (a / 'estado.json').exists():
            try:
                previo = json.loads((a / 'estado.json').read_text(encoding='utf-8-sig'))
            except ValueError:
                previo = None
        if base is not None:
            log(f'Se compara contra la última descarga aceptada del mismo corte: {base.name}')
        elif previo and previo.get('ok') and previo.get('fase') == 'listo':
            if (d / 'datos.json').exists():
                shutil.copyfile(d / 'datos.json', a / 'datos_anterior.json')
            if (d / 'contratos_dashboard.html').exists():
                shutil.copyfile(d / 'contratos_dashboard.html', a / 'contratos_dashboard_anterior.html')
        else:
            log(f"La corrida anterior no quedó lista ({(previo or {}).get('fase')}): se compara contra la última versión aprobada.")

        if not sin_descargas:
            fase('SECOP II: agregados', m_desc.secop2)
            fase('SECOP I desde 2024', m_desc.secop1)
            fase('Primeros días de agosto', m_desc.agosto)

            def cotejo():
                antes = len(leer_csv(d / 'barrido_contratos.csv')) if (d / 'barrido_contratos.csv').exists() else 0
                m_dep.barrido()
                ahora = len(leer_csv(d / 'barrido_contratos.csv'))
                log_paso(f'contratos de más de 10.000 millones: {ahora} (antes {antes})')
                if antes > 0 and ahora < 0.98 * antes:
                    raise RuntimeError(f'el barrido trajo menos contratos que antes ({antes} -> {ahora}): posible descarga incompleta')
                if antes == 0 and not primera_publicacion():
                    raise RuntimeError('no hay barrido anterior con qué comparar (barrido_contratos.csv): sin ese contraste '
                                       'no se sigue; si es la primera corrida, autorizarla con SECOP_PRIMERA=true')
                m_dep.clasificar()
                m_dep.depurar()
                m_dep.excluidos_orden()
                m_dep.entregable()
            fase('Cotejo de contratos grandes', cotejo)
        fase('SECOP I: agregados y orden', lambda: (m_s1.s1_reemplazar(), m_s1.consolidar_ent()))
        fase('Construcción de datos', m_construir.construir)

        def ensamblado():
            shutil.copyfile(d / 'datos.json', d / 'datos_base.json')
            m_orden.orden()
            m_cce.cce()
            m_cce.ensamblar()
        fase('Orden, NIT cruzados y ensamblado', ensamblado)
        fase('Resumen y controles', lambda: resumen(log_paso, base))
        r = json.loads((a / 'resumen.json').read_text(encoding='utf-8'))
        if r['publicar']:
            estado(a, hoy, 'listo', True, 'listo para publicar')
            log('LISTO PARA PUBLICAR')
        else:
            estado(a, hoy, 'retenido', False, 'no se publica: ' + ' | '.join(r['alertas']))
            log('RETENIDO: revisar alertas')
        return r
    finally:
        for mod in (comun, m_cce, m_construir, m_dep, m_desc, m_orden, m_s1):
            mod.log = comun_log_original


# ---------------------------------------------------------------- resumen y controles
def cifras(D):
    o = {'s2': 0, 's1': 0, 'v': 0.0, 'meses': len(D['meses']), 'ult': str(D['meses'][-1]), 'ult_n': 0, 'asof': str(D['asof']),
         'err': [0, 0, 0], 'claves': {}, 'ys': {}}
    iu = len(D['meses']) - 1
    for r in D['hm']:
        if int(r[1]) == 1:
            o['s2'] += int(r[4])
        else:
            o['s1'] += int(r[4])
        if int(r[0]) == iu:
            o['ult_n'] += int(r[4])
        k = f"{int(r[1])}|{str(D['meses'][int(r[0])])[:4]}"
        o['ys'][k] = o['ys'].get(k, 0) + int(r[4])
    for r in D['hg']:
        o['v'] += float(r[4])
    for r in D['err']:
        o['err'][int(r[0])] += 1
        o['claves'][f'{r[8]}|{r[4]}'] = r
    return o


def resumen(log=print, base=None):
    d, a = ruta(), ruta('actualizar')
    base = base or a / 'datos_anterior.json'
    NUE = cifras(leer_json(d / 'datos.json'))
    ANT = cifras(leer_json(base)) if base.exists() else None
    F = lambda x: fmt_es(float(x))
    B = lambda x: fmt_es(float(x) / 1e12, 1)
    L, alertas = [f"Datos al {NUE['asof']} · {NUE['meses']} meses, el último {NUE['ult']}"], []
    tn = NUE['s2'] + NUE['s1']
    if ANT:
        ta = ANT['s2'] + ANT['s1']
        L.append(f"Contratos: {F(tn)} (antes {F(ta)}, {'+' if tn - ta >= 0 else ''}{F(tn - ta)})  · SECOP II {F(NUE['s2'])} · SECOP I {F(NUE['s1'])}")
        L.append(f"Valor cotejado (SECOP II): {B(NUE['v'])} billones (antes {B(ANT['v'])})")
        L.append(f"Mes en curso ({NUE['ult']}): {F(NUE['ult_n'])} contratos")
        L.append(f"Cifras descartadas: {NUE['err'][0] + NUE['err'][1]} (antes {ANT['err'][0] + ANT['err'][1]}) · por revisar: {NUE['err'][2]} (antes {ANT['err'][2]})")
        if tn < 0.98 * ta:
            alertas.append(f'El total de contratos bajó más de 2% ({F(ta)} -> {F(tn)}).')
        if tn > 1.10 * ta:
            alertas.append(f'El total de contratos subió más de 10% ({F(ta)} -> {F(tn)}).')
        if NUE['v'] < 0.95 * ANT['v'] or NUE['v'] > 1.10 * ANT['v']:
            alertas.append(f"El valor total se movió fuera de -5%/+10% ({B(ANT['v'])} -> {B(NUE['v'])} billones).")
        if NUE['meses'] < ANT['meses']:
            alertas.append(f"Hay menos meses que antes ({ANT['meses']} -> {NUE['meses']}).")
        # una caída de más del 1 % en un año no es normal: suele ser una recarga a medias de datos.gov.co
        SIS = {'1': 'SECOP II', '2': 'SECOP I'}
        for k in sorted(ANT['ys']):
            va, vn = ANT['ys'][k], NUE['ys'].get(k, 0)
            if va >= 1000 and vn < 0.99 * va:
                p = k.split('|')
                alertas.append(f'{SIS[p[0]]} {p[1]} bajó {fmt_es((1 - vn / va) * 100, 1)} % ({F(va)} -> {F(vn)}).')
        nuevos = [k for k in NUE['claves'] if k not in ANT['claves']]
        if nuevos:
            L += ['', f'Cifras nuevas que no cuadran con su proceso ({len(nuevos)}):']
            CL = ['error confirmado, excluida', 'inverosímil, excluida', 'por revisar, sigue contando']
            for k in nuevos:
                r = NUE['claves'][k]
                L.append(f'  - {CL[int(r[0])]}: {r[2]} · {F(float(r[4]))} pesos publicados, {F(r[5])} según el proceso · {r[8]}')
        salen = [k for k in ANT['claves'] if k not in NUE['claves']]
        if salen:
            L += ['', f'Dejaron de marcarse ({len(salen)}): la entidad corrigió o borró el registro, o cambió el cotejo.']
    else:
        L.append(f"Contratos: {F(tn)} · valor cotejado {B(NUE['v'])} billones · descartadas {NUE['err'][0] + NUE['err'][1]} · por revisar {NUE['err'][2]}")
        # falla cerrado: sin descarga anterior no hay contraste, y una descarga a medias pasaría sin aviso
        if primera_publicacion():
            L.append('(Primera corrida autorizada con SECOP_PRIMERA: no hay descarga anterior con qué comparar.)')
        else:
            alertas.append(f'No hay descarga anterior con qué comparar ({base.name}). Sin ese contraste no se publica; '
                           'si es la primera corrida, autorizarla con SECOP_PRIMERA=true.')
    # para aceptar a propósito una caída ya revisada: crear actualizar/aceptar_cambios.txt (o SECOP_FORZAR=true)
    if alertas and ((a / 'aceptar_cambios.txt').exists() or forzado()):
        L += ['', 'Cambios aceptados a mano (aceptar_cambios.txt o SECOP_FORZAR):'] + [f'  - {x}' for x in alertas]
        alertas = []
        if (a / 'aceptar_cambios.txt').exists():
            (a / 'aceptar_cambios.txt').unlink()
    if alertas:
        L += ['', 'NO SE PUBLICA — revisar primero:'] + [f'  - {x}' for x in alertas]
    escribir_texto(a / 'resumen.txt', ''.join(l + '\n' for l in L))
    escribir_texto(a / 'resumen.json', a_json({'publicar': not alertas, 'alertas': alertas, 'asof': NUE['asof']}))
    for l in L:
        log(l)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--fin')
    p.add_argument('--sin-descargas', action='store_true')
    x = p.parse_args()
    actualizar(x.fin, x.sin_descargas)
