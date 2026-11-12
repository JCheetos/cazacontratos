"""Vista previa local del tablero: http://localhost:8765

Sirve contratos_dashboard.html y los archivos del buscador (buscador/pub/buscador), como quedarían publicados.
Con --sitio sirve en cambio la carpeta sitio/ que arma la actualización.

Uso: python py/servir.py [--puerto 8765] [--sitio]
"""
import argparse
import functools
import http.server
from pathlib import Path

from comun import ruta


class Tablero(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        p = path.split('?', 1)[0].split('#', 1)[0]
        if p.startswith('/buscador/'):
            return str(ruta('buscador', 'pub', 'buscador', Path(p).name))
        return str(ruta('contratos_dashboard.html'))

    def log_message(self, *a):
        pass


def servir(puerto=8765, sitio=False):
    if sitio:
        manejador = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ruta('sitio')))
    else:
        manejador = Tablero
    with http.server.ThreadingHTTPServer(('127.0.0.1', puerto), manejador) as s:
        print(f'Tablero en http://localhost:{puerto}  (Ctrl+C para terminar)', flush=True)
        s.serve_forever()


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--puerto', type=int, default=8765)
    p.add_argument('--sitio', action='store_true', help='servir la carpeta sitio/ en vez del proyecto')
    x = p.parse_args()
    servir(x.puerto, x.sitio)
