"""Copia al repositorio de la nube (nube/cazacontratos) el código y los datos fijos del proyecto local.

Se corre en el computador del proyecto cada vez que se cambie un script, la plantilla o el buscador,
y luego se sube el cambio con git. El código en Python no tiene rutas fijas: usa SECOP_DIR o, si no
está definida, la carpeta del repositorio.

Uso: python py/sincronizar.py [--destino carpeta]
"""
import argparse
import shutil
from pathlib import Path

ORIGEN = Path(__file__).resolve().parent.parent
FIJOS = [  # plantilla del tablero, buscador y base aprobada al 30 de septiembre de 2026
    'actualizar/pagina_publicada.html', 'actualizar/dashboard_antes_buscador.html', 'actualizar/datos_30sep_RESPALDO.json',
    'buscador/panel.css', 'buscador/panel.html', 'buscador/panel.js', 'buscador/tinta_rojo.css',
    'buscador/responsive.css', 'buscador/analitica.js',
]
# SECOP I integrado anterior a 2024 y descargas que se reemplazan cada día (el barrido compara contra la anterior)
CARPETAS = ['orden', 's1agg', 's1tot', 's1_respaldo_integrado', 'despliegue']
DOCKERIGNORE = '.git\nsitio\nanterior\nsalida\nbuscador/*.json\nbuscador/pub\nactualizar/cache\nactualizar/tmp_*\nactualizar/logs\n__pycache__\n'
# lo que hacía la versión en PowerShell y Bash: se borra del repositorio para que no haya dos versiones
VIEJOS = ['*.ps1', '*.cs', 'actualizar/*.ps1', 'actualizar/*.sh', 'buscador/*.ps1', 'nube/*.ps1']


def sincronizar(destino):
    destino = Path(destino)
    (destino / 'py').mkdir(parents=True, exist_ok=True)
    for f in (ORIGEN / 'py').glob('*.py'):
        shutil.copyfile(f, destino / 'py' / f.name)
    for rel in FIJOS:
        (destino / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ORIGEN / rel, destino / rel)
    for f in ORIGEN.glob('*.csv'):
        if f.name != '_lote.csv':
            shutil.copyfile(f, destino / f.name)
    for c in CARPETAS:
        shutil.rmtree(destino / c, ignore_errors=True)
        shutil.copytree(ORIGEN / c, destino / c)
    (destino / '.dockerignore').write_text(DOCKERIGNORE, encoding='utf-8')
    borrados = 0
    for patron in VIEJOS:
        for f in destino.glob(patron):
            f.unlink()
            borrados += 1
    archivos = [f for f in destino.rglob('*') if f.is_file() and '.git' not in f.parts]
    ruta_local = '\\' + 'Users' + '\\'   # una ruta de Windows escrita a mano no debe llegar al repositorio
    for f in archivos:
        if f.suffix in ('.py', '.yml', '.md') and ruta_local in f.read_text(encoding='utf-8', errors='ignore'):
            raise RuntimeError(f'quedó una ruta del computador en {f}')
    mb = sum(f.stat().st_size for f in archivos) / 2**20
    print(f'Repositorio al día: {len(archivos)} archivos, {mb:.1f} MB en {destino}'
          + (f' · {borrados} scripts viejos de PowerShell/Bash borrados' if borrados else ''))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--destino', default=str(ORIGEN / 'nube' / 'cazacontratos'))
    sincronizar(p.parse_args().destino)
