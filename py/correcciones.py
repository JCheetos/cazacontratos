"""Correcciones de la clasificación de entidades (orden, departamento y nombre) en lo que se publica.

El SECOP trae el orden y el departamento tal como cada entidad los registró, y hay errores: corporaciones
autónomas regionales registradas como «Nacional», alcaldías y hospitales territoriales como «Nacional»,
entidades sin departamento, la misma unidad escrita con coma y con punto y coma, nombres cortados.
Se corrigen al final (py/sumar.py llama a aplicar), sobre las listas que se publican, para que valga
igual con la base aprobada del 30 de septiembre y con lo nuevo de cada día.

Dos tipos de corrección:
  1. Reglas por nombre, para los casos que se repiten (ver CAR y TERRITORIAL abajo).
  2. correcciones_entidades.csv, para los casos puntuales: cada fila dice qué se cambia y por qué.
     tipo   inst (institución, por NIT) o uni (unidad de contratación, por nombre)
     clave  el NIT o el nombre de la unidad
     campo  orden, departamento o nombre
     valor  el valor correcto (orden: Territorial, Nacional, Corporación Autónoma; departamento: como en el tablero)
     motivo de dónde sale la corrección

Solo cambian las listas de entidades (inst, inst_extra, uni) y, al fusionar unidades repetidas, sus filas
por año (ua). Las series por orden y por departamento de los gráficos vienen agregadas del SECOP y no se tocan.
Cada corrida deja la lista de cambios en salida/correcciones.txt, para que la revise quien aprueba la publicación.
"""
import re
import unicodedata

from comun import escribir_texto, leer_csv, log, ruta

TERRITORIAL, NACIONAL, CAR_IDX, NO_DEFINIDO = 0, 1, 2, 3


def sin_tilde(s):
    return unicodedata.normalize('NFD', str(s or '')).encode('ascii', 'ignore').decode().upper()


# Corporaciones autónomas regionales y de desarrollo sostenible (Ley 99 de 1993). Solo siglas que no se
# confunden con otras entidades: CRC, CRA, CAM, CAS o CVS también son comisiones o empresas nacionales.
CAR = re.compile(r'CORPORACION AUTONOMA REGIONAL|CORPORACION PARA EL DESARROLLO SOSTENIBLE|'
                 r'\b(CVC|CORTOLIMA|CORPOBOYACA|CORNARE|CORANTIOQUIA|CORPOCALDAS|CORPONARINO|CORPOAMAZONIA|CORPOGUAVIO|'
                 r'CORPORINOQUIA|CORPAMAG|CORPOCESAR|CORPOGUAJIRA|CORPOURABA|CARDER|CARDIQUE|CARSUCRE|CORPOCHIVOR|'
                 r'CORMACARENA|CORPONOR|CODECHOCO|CORALINA|CORPOMOJANA|CDMB)\b')
# Nombres que solo pueden ser de una entidad territorial (municipio, departamento, distrito o sus E.S.E.)
TERRITORIAL_RX = re.compile(r'^(MUNICIPIO|ALCALDIA|GOBERNACION)\b|SECRETARIA DISTRITAL|DISTRITO (ESPECIAL|CAPITAL|TURISTICO)|'
                            r'PERSONERIA (DE|DEL|MUNICIPAL|DISTRITAL)\b|\bE\.? ?S\.? ?E\b|EMPRESA SOCIAL DEL ESTADO|'
                            r'INSTITUTO (MUNICIPAL|DEPARTAMENTAL|DISTRITAL)|CONCEJO (MUNICIPAL|DISTRITAL)|'
                            r'CONTRALORIA (MUNICIPAL|DISTRITAL|DEPARTAMENTAL)')
# ...salvo las nacionales que comparten esas palabras
NO_TERRITORIAL = re.compile(r'HOSPITAL MILITAR|POLICIA|EJERCITO|ARMADA|FUERZA AEREA|SANIDAD MILITAR|MINISTERIO|\bICBF\b|\bSENA\b')
ORDENES = {'TERRITORIAL': TERRITORIAL, 'NACIONAL': NACIONAL, 'CORPORACION AUTONOMA': CAR_IDX}


def limpia_nombre(n):
    """Punto y coma por coma (el SECOP a veces cambia unas por otras en el mismo nombre) y paréntesis sin cerrar al final
    («ESAP SEDE CENTRAL (Cuenta» queda «ESAP SEDE CENTRAL»)."""
    n = re.sub(r'\s+', ' ', str(n).replace(';', ',')).strip()
    while n.count('(') > n.count(')'):
        n = n[:n.rfind('(')].rstrip(' -,')
    return n


def orden_por_regla(nombres, actual):
    """Solo corrige un orden equivocado. «No Definido» se deja: las entidades que solo están en SECOP I
    no traen orden, y el tablero lo dice así."""
    t = ' | '.join(sin_tilde(x) for x in nombres if x)
    if actual in (TERRITORIAL, NACIONAL) and CAR.search(t):
        return CAR_IDX, 'corporación autónoma regional por su nombre'
    if actual == NACIONAL and TERRITORIAL_RX.search(t) and not NO_TERRITORIAL.search(t):
        return TERRITORIAL, 'entidad territorial por su nombre'
    return None, ''


def aplicar(out):
    d = ruta()
    deptos = out['deptos']
    i_dep = {sin_tilde(x): i for i, x in enumerate(deptos)}
    cambios = []
    tabla = {'inst': {}, 'uni': {}}
    f = d / 'correcciones_entidades.csv'
    for r in (leer_csv(f) if f.exists() else []):
        k = str(r['clave']).strip() if r['tipo'] == 'inst' else sin_tilde(limpia_nombre(r['clave']))
        tabla.setdefault(r['tipo'], {}).setdefault(k, []).append(r)

    def corrige(e, tipo, clave, nombres, etiqueta):
        # 1) nombre
        if tipo == 'uni':
            nuevo = limpia_nombre(e[0])
            if nuevo != e[0]:
                cambios.append(f'{etiqueta}: nombre «{e[0]}» -> «{nuevo}»')
                e[0] = nuevo
        else:
            for j, v in enumerate(e[6] if len(e) > 6 else []):
                e[6][j] = limpia_nombre(v)
            nuevo = limpia_nombre(e[0])
            if nuevo != e[0]:
                cambios.append(f'{etiqueta}: nombre «{e[0]}» -> «{nuevo}»')
                e[0] = nuevo
        # 2) reglas por nombre
        o, motivo = orden_por_regla(nombres, e[1])
        if o is not None:
            cambios.append(f'{etiqueta}: orden {out["ordenes"][e[1]]} -> {out["ordenes"][o]} ({motivo})')
            e[1] = o
        # 3) tabla de correcciones puntuales (manda sobre las reglas)
        for r in tabla.get(tipo, {}).get(clave, []):
            campo, valor = r['campo'], r['valor']
            if campo == 'orden':
                o = ORDENES.get(sin_tilde(valor))
                if o is None:
                    raise RuntimeError(f'correcciones_entidades.csv: orden desconocido «{valor}»')
                if o != e[1]:
                    cambios.append(f'{etiqueta}: orden {out["ordenes"][e[1]]} -> {out["ordenes"][o]} ({r["motivo"]})')
                    e[1] = o
            elif campo == 'departamento':
                if sin_tilde(valor) not in i_dep:
                    raise RuntimeError(f'correcciones_entidades.csv: departamento desconocido «{valor}»')
                v = i_dep[sin_tilde(valor)]
                if v != e[2]:
                    antes = deptos[e[2]] if isinstance(e[2], int) and 0 <= e[2] < len(deptos) else 'sin departamento'
                    cambios.append(f'{etiqueta}: departamento {antes} -> {deptos[v]} ({r["motivo"]})')
                    e[2] = v
            elif campo == 'nombre':
                if tipo == 'uni':
                    cambios.append(f'{etiqueta}: nombre «{e[0]}» -> «{valor}» ({r["motivo"]})')
                    e[0] = valor
                else:
                    e[6] = [valor] + [x for x in e[6] if x != valor]
                    cambios.append(f'{etiqueta}: nombre visible -> «{valor}» ({r["motivo"]})')

    for lista in ('inst', 'inst_extra'):
        for e in out.get(lista, []):
            corrige(e, 'inst', str(e[3]), [e[0]] + list(e[6][:1] if len(e) > 6 else []), f'Institución {e[3]} ({e[0][:50]})')
    uni = out['uni']
    for e in uni:
        corrige(e, 'uni', sin_tilde(limpia_nombre(e[0])), [e[0]], f'Unidad «{e[0][:60]}»')

    # unidades repetidas: mismo nombre salvo puntuación, tildes o mayúsculas, en el mismo departamento -> una sola,
    # con la suma por año (dos hospitales San Juan de Dios en departamentos distintos siguen siendo dos)
    n = {}
    for r in out.get('ua', []):
        n[r[0]] = n.get(r[0], 0) + r[2]
    llave = lambda e: (re.sub(r'[^A-Z0-9]', '', sin_tilde(e[0])), e[2])
    grupos = {}
    for i, e in enumerate(uni):
        grupos.setdefault(llave(e), []).append(i)
    mapa, nuevas = {}, []
    for i, e in enumerate(uni):
        g = grupos[llave(e)]
        canon = max(g, key=lambda j: (n.get(j, 0), -j))
        if canon not in mapa:
            mapa[canon] = len(nuevas)
            nuevas.append(uni[canon])
            if len(g) > 1:
                otras = ', '.join(f'«{uni[j][0][:50]}» ({n.get(j, 0)} contratos)' for j in g if j != canon)
                cambios.append(f'Unidad «{uni[canon][0][:60]}» ({n.get(canon, 0)} contratos): se le suman {otras}')
        mapa[i] = mapa[canon]
    if len(nuevas) != len(uni):
        acc = {}
        for r in out['ua']:
            k = (mapa[r[0]], r[1])
            a = acc.setdefault(k, [0, 0])
            a[0] += r[2]
            a[1] += r[3]
        out['uni'] = nuevas
        out['ua'] = [[k[0], k[1], v[0], v[1]] for k, v in acc.items()]

    texto = (f'Correcciones de entidades ({len(cambios)}). Revisar antes de aprobar la publicación.\n'
             'Reglas en py/correcciones.py; casos puntuales en correcciones_entidades.csv.\n\n' +
             ''.join(f'- {c}\n' for c in cambios))
    escribir_texto(d / 'salida' / 'correcciones.txt', texto)
    log(f'correcciones de entidades: {len(cambios)} (ver salida/correcciones.txt)')
    return cambios
