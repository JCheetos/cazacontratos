"""Rehace dashboard.html. Usa actualizar/pagina_publicada.html si existe; si no, lo arma a partir de la plantilla previa al buscador (antes buscador/insertar_buscador.ps1):
estilos, panel del buscador, sus scripts y la nota sobre los cortes de octubre de 2026."""
from comun import escribir_texto, leer_texto, log, ruta

NOTA_OCTUBRE = (
    '<li><strong>Octubre de 2026 se sumó aparte.</strong> A mediados de octubre de 2026, la base de contratos de SECOP II en datos '
    'abiertos dejó de mostrar unos 130.000 contratos firmados entre diciembre de 2023 y 2026, que siguen en la plataforma y en el '
    'SECOP Integrado. Para no perderlos, las cifras hasta el 30 de septiembre de 2026 son las que se descargaron ese día, y a ellas '
    'se sumaron los contratos firmados desde el 1 de octubre. En las series mes a mes se agregaron los meses nuevos tal como aparecen '
    'hoy. En las tablas por entidad, contratista y departamento, lo nuevo se calculó como la diferencia entre dos descargas hechas el '
    'mismo día, una con corte al 30 de septiembre y otra hasta la fecha de actualización, y esa diferencia se sumó a las cifras '
    'aprobadas. El buscador recupera del SECOP Integrado los contratos de COP 50 millones o más que faltan en la base de SECOP II y '
    'los marca.</li>\n    ')


def insertar_buscador():
    d, b = ruta(), ruta('buscador')
    # Desde noviembre de 2026 la página se edita en un solo archivo, actualizar/pagina_publicada.html: es la página
    # tal como está publicada (diseño, buscador y scripts ya unidos), con /*__DATOS__*/ donde van los datos.
    # Si ese archivo existe, manda; las piezas sueltas (plantilla y buscador/panel.*) quedan como respaldo del armado anterior.
    unica = d / 'actualizar' / 'pagina_publicada.html'
    if unica.exists():
        s = leer_texto(unica)
        if s.count('/*__DATOS__*/') != 1:
            raise RuntimeError('pagina_publicada.html debe tener una sola marca /*__DATOS__*/')
        escribir_texto(d / 'dashboard.html', s)
        log('dashboard.html tomado de actualizar/pagina_publicada.html')
        return
    s = leer_texto(d / 'actualizar' / 'dashboard_antes_buscador.html')
    lee = lambda n: leer_texto(b / n)

    def cambia(a, c):
        nonlocal s
        if a not in s:
            raise RuntimeError(f'no encontré: {a[:60]}')
        s = s.replace(a, c)

    i = s.index('</style>')
    s = s[:i] + lee('panel.css') + s[i:]
    # paleta «Tinta y rojo» y ajustes para celular, al final de los estilos para que manden
    i = s.index('</style>')
    s = s[:i] + lee('tinta_rojo.css') + lee('responsive.css') + s[i:]
    # el buscador va antes de la barra de filtros: tiene sus propios filtros y así la barra fija no se le monta encima
    cambia('<div class="filters">', lee('panel.html') + '\n<div class="filters">')
    s = s.rstrip() + '\n<script>\n' + lee('panel.js') + '</script>\n<script>\n' + lee('analitica.js') + '</script>\n'
    cambia("function ultMes(){ return D.meses[D.meses.length-1]; }",
           "function ultMes(){ return D.meses[D.meses.length-1]; }\n// las tablas por año (entidad, departamento, contratista) "
           "pueden llegar a un mes anterior al de las series mensuales\nfunction ultAnual(){ return D.ult_anual || ultMes(); }")
    viejo = "(hastaTxt() && D.anios[i]===ultMes().slice(0,4)?' (a '+MESES_L[+ultMes().slice(5)-1]+')':'')"
    nuevo = "(ultAnual().slice(5)!=='12' && D.anios[i]===ultAnual().slice(0,4)?' (a '+MESES_L[+ultAnual().slice(5)-1]+')':'')"
    if s.count(viejo) != 2:
        raise RuntimeError('esperaba 2 selectores de año')
    s = s.replace(viejo, nuevo)
    cambia("document.getElementById('asof').textContent = 'Actualizado el ' + fechaLarga(D.asof) + ' · Fuente: datos abiertos del SECOP';",
           "document.getElementById('asof').textContent = 'Actualizado el ' + fechaLarga(D.asof) + ' · Fuente: datos abiertos del SECOP' +\n"
           "  (D.ult_anual ? ' · Las tablas por entidad, contratista y departamento llegan hasta el ' + fechaLarga(D.ult_anual_fecha) : '');")
    ancla = '<li><strong>Las cifras cambian hacia atrás.</strong>'
    if ancla not in s:
        raise RuntimeError('sin ancla de metodología')
    i = s.index(ancla)
    s = s[:i] + NOTA_OCTUBRE + s[i:]
    escribir_texto(d / 'dashboard.html', s)
    log('dashboard.html con buscador')


if __name__ == '__main__':
    insertar_buscador()
