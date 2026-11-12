"""Actualización diaria de Cazacontratos. Hace lo mismo que se hacía a mano:

  1. Dos descargas completas del mismo día: una con corte al 30 de septiembre de 2026 y otra hasta hoy.
     La segunda reutiliza las consultas idénticas de la primera (meses y años cerrados, procesos).
  2. Mientras tanto, en paralelo, las descargas del buscador (no dependen de las anteriores).
  3. Suma lo nuevo a la base aprobada al 30 de septiembre, sin arrastrar la caída de datos abiertos.
  4. Arma el índice del buscador y la carpeta sitio/.
  5. Con --publicar-en, revisa los controles contra lo que ya está publicado en esa carpeta y, si pasan,
     la reemplaza de una sola vez (para los servidores del periódico).

Si cualquier paso falla, se detiene con error y no se publica nada: el sitio sigue con la versión anterior.

Uso:
  python py/correr.py                                  actualización completa (deja sitio/)
  python py/correr.py --publicar-en /var/www/cazacontratos
  python py/correr.py --sin-buscador                   sin rehacer el buscador (más rápido, para probar)
  python py/correr.py --solo-tablero                   para editar: rehace el tablero sin descargar nada
Salida: 0 si todo salió bien; 1 si falló un paso; 2 si los controles no dejaron publicar.
"""
import argparse
import datetime as dt
import shutil
import sys
import threading
import time
import traceback

import comun
from comun import log, ruta
import actualizar
import buscador
import publicar
import sumar
import tablero

CORTE_SEP = '2026-10-01'   # primer día después de la base aprobada al 30 de septiembre de 2026


def paso(nombre, fn):
    t = time.time()
    print(f'::group::{nombre}', flush=True)
    try:
        fn()
    finally:
        print('::endgroup::', flush=True)
    log(f'{nombre}: {(time.time() - t) / 60:.0f} min')


def dos_cortes():
    d, a = ruta(), ruta('actualizar')
    actualizar.actualizar(fin=CORTE_SEP)
    shutil.copyfile(d / 'datos.json', a / 'datos_hoy_corte_sep.json')
    log('CORTE_SEP_OK')
    actualizar.actualizar()
    shutil.copyfile(d / 'datos.json', a / 'datos_hoy_completo.json')
    log('COMPLETO_OK')


class EnParalelo(threading.Thread):
    """Corre una función en otro hilo y guarda su error para revisarlo después."""

    def __init__(self, fn):
        super().__init__(daemon=True)
        self.fn, self.error = fn, None

    def run(self):
        try:
            self.fn()
        except BaseException as e:   # noqa: BLE001
            self.error = e
            traceback.print_exc()

    def espera(self):
        self.join()
        if self.error:
            raise RuntimeError(f'falló la descarga del buscador: {self.error}') from self.error


def main(sin_buscador=False, publicar_en=None):
    t0 = time.time()
    d = ruta()
    log(f'Carpeta: {d} · Fecha: {dt.datetime.now():%Y-%m-%d %H:%M} · Python {sys.version.split()[0]}')
    (d / 'salida').mkdir(exist_ok=True)
    (d / 'buscador' / 'pub' / 'buscador').mkdir(parents=True, exist_ok=True)
    comun.activar_cache(d / 'actualizar' / 'cache')
    # dashboard.html va primero: cada corrida lo necesita para ensamblar el tablero (en una copia nueva no existe)
    paso('Plantilla del tablero con buscador', tablero.insertar_buscador)
    bajadas = None
    if not sin_buscador:
        bajadas = EnParalelo(lambda: buscador.bajar_todo(hilos=3))
        bajadas.start()
    paso('Descargas con dos cortes', dos_cortes)
    paso('Suma de lo nuevo a la base aprobada', sumar.sumar)
    if bajadas:
        paso('Índice del buscador', lambda: (bajadas.espera(), buscador.armar()))
    paso('Carpeta del sitio', publicar.armar_sitio)
    log(f'TODO_OK en {(time.time() - t0) / 60:.0f} min')
    if publicar_en:
        if not publicar.instalar(publicar_en):
            return 2
    return 0


def solo_tablero():
    """Para editar: rehace el tablero con los datos que ya están (sin descargar nada).
    Sirve después de cambiar la plantilla, el panel del buscador, los estilos o los textos."""
    tablero.insertar_buscador()
    sumar.sumar()
    log('Tablero rehecho: contratos_dashboard.html')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description='Actualización diaria de Cazacontratos')
    p.add_argument('--sin-buscador', action='store_true', help='no rehace el buscador (usa el que ya está en buscador/pub)')
    p.add_argument('--solo-tablero', action='store_true', help='rehace el tablero sin descargar (para editar)')
    p.add_argument('--publicar-en', metavar='CARPETA', help='carpeta del servidor web donde se instala el sitio si pasan los controles')
    x = p.parse_args()
    if x.solo_tablero:
        solo_tablero()
        sys.exit(0)
    try:
        sys.exit(main(x.sin_buscador, x.publicar_en))
    except Exception as e:   # noqa: BLE001
        log(f'ERROR: {e}')
        sys.exit(1)
