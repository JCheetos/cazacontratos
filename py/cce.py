"""Bloque "cce" de datos.json: cifras de Colombia Compra Eficiente y la reproducción de su ficha
(antes cce_datos.ps1), y ensamblado del tablero (antes ensamblar.ps1)."""
import shutil

from comun import a_json, entero, escribir_texto, leer_csv, leer_texto, log, ruta

AN = list(range(2016, 2027))
ET2 = ['0 tipo PS', '1 estado valido', '2 persona natural', '3 rango 1M-500M', '4 justificacion', '5 palabras clave']
ET1 = ['0 tipo PS', '2 persona natural', '3 rango 1M-500M', '5 palabras clave']


def cce():
    d = ruta()
    datos, base_p = d / 'datos.json', d / 'datos_base.json'
    # datos.json solo pasa a ser la base si viene recién salido de construir.py (sin bloques agregados)
    if not base_p.exists() or (datos.stat().st_mtime > base_p.stat().st_mtime and '"cce":' not in leer_texto(datos)):
        shutil.copyfile(datos, base_p)
    fuente = d / 'datos_base_orden.json' if (d / 'datos_base_orden.json').exists() else base_p
    base = leer_texto(fuente).rstrip()
    if '"cce":' in base:
        raise RuntimeError(f'{fuente} ya trae un bloque cce')
    if not base.endswith('}'):
        raise RuntimeError('datos_base.json no termina en }')

    p = leer_csv(d / 'cce_publicado.csv')
    pub = []
    for a in AN:
        r = next(x for x in p if int(x['anio']) == a)
        pub.append([a, entero(r['s2_contratos']), entero(float(r['s2_valor'])), entero(r['s1_contratos']), entero(float(r['s1_valor']))])
    e = leer_csv(d / 'cce_etapas.csv')

    def serie(fuente_, etapa, campo):
        out = []
        for a in AN:
            r = [x for x in e if x['fuente'] == fuente_ and x['etapa'] == etapa and int(x['anio']) == a]
            if r:
                # [double]::Parse con InvariantCulture toma la coma como separador de miles
                v = float(r[0][campo].replace(',', ''))
                out.append(-1 if v > 1e16 else entero(v))
            else:
                out.append(0)
        return out
    s2 = [[k, serie('SECOPII', k, 'n'), serie('SECOPII', k, 'v')] for k in ET2]
    s1 = [[k, serie('SECOPI', k, 'n'), serie('SECOPI', k, 'v')] for k in ET1]
    pl = sorted(leer_csv(d / 'cce_palabras.csv'), key=lambda r: -entero(r['n']))[:14]
    pal = [[r['campo'], r['patron'].strip('%').strip(), entero(r['n']), entero(float(r['v'].replace(',', '')))] for r in pl]
    js = a_json({'an': AN, 'pub': pub, 's2': s2, 's1': s1, 'pal': pal})
    out = base[:-1] + ',"cce":' + js + '}'
    escribir_texto(datos, out)
    log(f'cce anadido: {round(len(js) / 1024, 1)} KB  -> datos.json {round(len(out) / 1024)} KB')


def ensamblar():
    d = ruta()
    html = leer_texto(d / 'dashboard.html')
    js = leer_texto(d / 'datos.json')
    if '/*__DATOS__*/' not in html:
        raise RuntimeError('falta la marca __DATOS__')
    out = html.replace('/*__DATOS__*/', js)
    escribir_texto(d / 'contratos_dashboard.html', out)
    log(f'datos.json : {round(len(js) / 1024)} KB')
    log(f'salida     : {round(len(out) / 1024)} KB -> contratos_dashboard.html')


if __name__ == '__main__':
    cce()
    ensamblar()
