"""Carpeta del sitio (antes nube/armar_sitio.ps1) y controles antes de publicar (antes nube/verificar.ps1).

sitio/
  index.html        el tablero con los datos adentro
  buscador/*.json   índice y archivos del buscador
  datos.json        los datos del tablero, para que la corrida de mañana compare contra ellos
  estado.json       fecha, hora y alertas de la actualización
  .nojekyll         para que GitHub Pages no procese el sitio

Uso: python py/publicar.py sitio
     python py/publicar.py verificar [--sitio carpeta] [--anterior carpeta]
     python py/publicar.py instalar --destino /var/www/cazacontratos [--forzar]
"""
import argparse
import datetime as dt
import json
import os
import shutil
import sys
from pathlib import Path

from comun import a_json, escribir_texto, fmt_es, leer_json, log, ruta


def armar_sitio():
    d = ruta()
    s = d / 'sitio'
    shutil.rmtree(s, ignore_errors=True)
    (s / 'buscador').mkdir(parents=True)
    shutil.copyfile(d / 'contratos_dashboard.html', s / 'index.html')
    shutil.copyfile(d / 'datos_publicar.json', s / 'datos.json')
    for f in (d / 'buscador' / 'pub' / 'buscador').glob('*.json'):
        shutil.copyfile(f, s / 'buscador' / f.name)
    (s / '.nojekyll').write_text('')
    n = len(list((s / 'buscador').glob('*.json')))
    mb = sum(f.stat().st_size for f in s.rglob('*') if f.is_file()) / 2**20
    log(f'sitio: index.html + {n} archivos del buscador · {fmt_es(mb, 1)} MB')


def cifras(D):
    o = {'s2': 0, 's1': 0, 'v': 0.0, 'meses': len(D['meses']), 'asof': str(D['asof']), 'ys': {}}
    for r in D['hm']:
        if int(r[1]) == 1:
            o['s2'] += int(r[4])
        else:
            o['s1'] += int(r[4])
        k = f"{int(r[1])}|{str(D['meses'][int(r[0])])[:4]}"
        o['ys'][k] = o['ys'].get(k, 0) + int(r[4])
    for r in D['hg']:
        o['v'] += float(r[4])
    return o


def verificar(sitio=None, anterior=None):
    d = ruta()
    sitio = ruta(sitio) if sitio else d / 'sitio'
    anterior = ruta(anterior) if anterior else d / 'anterior'
    F = lambda x: fmt_es(float(x))
    B = lambda x: 'COP ' + fmt_es(float(x) / 1e12, 1) + ' billones'
    P = lambda x: fmt_es(float(x) * 100, 1) + ' %'
    alertas, notas = [], []

    # ---- 1. que lo nuevo esté completo
    html = sitio / 'index.html'
    if not html.exists():
        alertas.append('No se generó index.html.')
    else:
        h = html.read_text(encoding='utf-8-sig')
        if len(h) < 1_000_000:
            alertas.append(f'index.html pesa muy poco ({round(len(h) / 1024)} KB): faltan los datos.')
        if '/*__DATOS__*/' in h:
            alertas.append('index.html quedó sin datos (la marca __DATOS__ sigue ahí).')
        if 'Cazacontratos' not in h:
            alertas.append('index.html no parece ser el tablero (no dice Cazacontratos).')
    NUE = None
    try:
        DN = leer_json(sitio / 'datos.json')
        for k in ('meses', 'hm', 'hg', 'ia', 'inst', 'asof'):
            if k not in DN:
                alertas.append(f'A datos.json le falta «{k}».')
        NUE = cifras(DN)
    except Exception as e:   # noqa: BLE001
        alertas.append(f'datos.json no se puede leer: {e}')
    IN = None
    try:
        IN = leer_json(sitio / 'buscador' / 'indice.json')
        for k, esperado in IN['por_archivo'].items():
            f = sitio / 'buscador' / f'c_{k}.json'
            if not f.exists():
                alertas.append(f'Falta el archivo del buscador c_{k}.json.')
                continue
            n = len(leer_json(f))
            if n != int(esperado):
                alertas.append(f'c_{k}.json tiene {n} contratos y el índice dice {esperado}.')
        for i in range(1, int(IN.get('prov_partes', 0)) + 1):
            if not (sitio / 'buscador' / f'prov_{i}.json').exists():
                alertas.append(f'Falta el archivo de contratistas prov_{i}.json.')
    except Exception as e:   # noqa: BLE001
        alertas.append(f'El índice del buscador no se puede leer: {e}')
    hoy = dt.date.today().isoformat()
    if NUE and NUE['asof'] != hoy:
        alertas.append(f"La fecha de los datos es {NUE['asof']} y hoy es {hoy}.")

    # ---- 2. comparación con lo publicado
    if NUE and (anterior / 'datos.json').exists():
        ANT = cifras(leer_json(anterior / 'datos.json'))
        tn, ta = NUE['s2'] + NUE['s1'], ANT['s2'] + ANT['s1']
        notas.append(f"Contratos: {F(tn)} (publicado: {F(ta)}, {'+' if tn >= ta else ''}{F(tn - ta)}) · SECOP II {F(NUE['s2'])} · SECOP I {F(NUE['s1'])}")
        notas.append(f"Valor cotejado de SECOP II: {B(NUE['v'])} (publicado: {B(ANT['v'])})")
        notas.append(f"Meses: {NUE['meses']} (publicado: {ANT['meses']}) · datos al {NUE['asof']} (publicado: {ANT['asof']})")
        if tn < 0.995 * ta:
            alertas.append(f'El total de contratos bajó más de 0,5 % ({F(ta)} -> {F(tn)}).')
        if tn > 1.05 * ta:
            alertas.append(f'El total de contratos subió más de 5 % en una sola actualización ({F(ta)} -> {F(tn)}).')
        if NUE['v'] < 0.98 * ANT['v'] or NUE['v'] > 1.05 * ANT['v']:
            alertas.append(f"El valor total se movió fuera de -2 %/+5 % ({B(ANT['v'])} -> {B(NUE['v'])}).")
        if NUE['meses'] < ANT['meses']:
            alertas.append(f"Hay menos meses que en lo publicado ({ANT['meses']} -> {NUE['meses']}).")
        if NUE['asof'] < ANT['asof']:
            alertas.append(f"La fecha de los datos retrocedió ({ANT['asof']} -> {NUE['asof']}).")
        # hasta 2025 las cifras están congeladas: si bajan, algo se rompió. Desde 2026 se acepta hasta 1 % de baja.
        SIS = {'1': 'SECOP II', '2': 'SECOP I'}
        for k in sorted(ANT['ys']):
            va, vn = ANT['ys'][k], NUE['ys'].get(k, 0)
            p = k.split('|')
            tope = 0.999 if int(p[1]) <= 2025 else 0.99
            if va >= 1000 and vn < tope * va:
                alertas.append(f'{SIS[p[0]]} {p[1]} bajó {P(1 - vn / va)} ({F(va)} -> {F(vn)}).')
    elif NUE:
        notas.append('No hay versión publicada con qué comparar (primera publicación): solo se revisó que todo esté completo.')
    ind_ant = anterior / 'indice.json' if (anterior / 'indice.json').exists() else anterior / 'buscador' / 'indice.json'
    if IN and ind_ant.exists():
        IA = leer_json(ind_ant)
        notas.append(f"Buscador: {F(IN['total'])} contratos (publicado: {F(IA['total'])})")
        if float(IN['total']) < 0.97 * float(IA['total']):
            alertas.append(f"El buscador perdió más de 3 % de los contratos ({F(IA['total'])} -> {F(IN['total'])}).")

    # ---- 3. resultado
    forzar = os.environ.get('SECOP_FORZAR') == 'true'
    ok = not alertas or forzar
    L = [f'## Cazacontratos · verificación del {hoy}', ''] + [f'- {x}' for x in notas]
    if alertas:
        L += ['', '**Alertas aceptadas a mano (se publica con «forzar»):**' if forzar else '**No se publica. Revisar primero:**']
        L += [f'- {x}' for x in alertas]
    else:
        L += ['', 'Todos los controles pasaron. Se publica.']
    texto = '\n'.join(L) + '\n'
    escribir_texto(d / 'salida' / 'verificacion.md', texto)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as h:
            h.write(texto)
    if sitio.exists():
        escribir_texto(sitio / 'estado.json', a_json({'fecha': hoy, 'hora': f'{dt.datetime.now():%H:%M}', 'publicado': ok,
                                                      'alertas': alertas, 'forzado': forzar and bool(alertas)}))
    for l in L:
        log(l)
    return ok


def instalar(destino, forzar=False):
    """Para los servidores del periódico: revisa sitio/ contra lo publicado en destino y, si pasa,
    lo reemplaza de una vez. La versión anterior queda en <destino>.anterior por si hay que devolverse:
        mv /var/www/cazacontratos /var/www/cazacontratos.malo && mv /var/www/cazacontratos.anterior /var/www/cazacontratos
    """
    d, destino = ruta(), Path(destino).resolve()
    if forzar:
        os.environ['SECOP_FORZAR'] = 'true'
    if not verificar(d / 'sitio', destino):
        log(f'No se instaló en {destino}: los controles no pasaron (ver salida/verificacion.md).')
        return False
    nuevo = destino.with_name(destino.name + '.nuevo')
    viejo = destino.with_name(destino.name + '.anterior')
    shutil.rmtree(nuevo, ignore_errors=True)
    shutil.copytree(d / 'sitio', nuevo)
    if destino.exists():
        shutil.rmtree(viejo, ignore_errors=True)
        destino.rename(viejo)
    nuevo.rename(destino)
    log(f'Sitio instalado en {destino} (la versión anterior quedó en {viejo.name})')
    return True


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('accion', choices=['sitio', 'verificar', 'instalar'])
    p.add_argument('--destino', help='instalar: carpeta del servidor web')
    p.add_argument('--forzar', action='store_true', help='instalar aunque los controles avisen')
    p.add_argument('--sitio')
    p.add_argument('--anterior')
    x = p.parse_args()
    if x.accion == 'sitio':
        armar_sitio()
    elif x.accion == 'instalar':
        if not x.destino:
            p.error('instalar necesita --destino')
        sys.exit(0 if instalar(x.destino, x.forzar) else 2)
    elif not verificar(x.sitio, x.anterior):
        sys.exit(1)
