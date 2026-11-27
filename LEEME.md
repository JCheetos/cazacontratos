# Cazacontratos · actualización diaria en la nube

Este repositorio actualiza solo, todos los días, el tablero Cazacontratos de El Espectador. No necesita ningún computador prendido. Corre en GitHub Actions (una máquina Linux que GitHub presta por unas horas), descarga los datos abiertos del SECOP en datos.gov.co, rehace el tablero y el buscador, revisa que las cifras cuadren y, si todo está bien, publica en GitHub Pages.

Si algo falla o no cuadra, no se publica nada. El sitio sigue con la versión del día anterior y se abre un aviso (issue) en el repositorio con lo que pasó.

Todo el código está en Python (carpeta `py/`) y solo usa la biblioteca estándar: no hay que instalar paquetes.

## Qué hace cada día

1. **3:00 a. m. (hora de Colombia).** Arranca el flujo `.github/workflows/actualizar.yml`.
2. **Dos descargas completas del SECOP** (`py/correr.py`, que llama a `py/actualizar.py` dos veces): una con corte al 30 de septiembre de 2026 y otra hasta hoy. Es el mismo método que se usaba en el computador. En octubre de 2026 la base de SECOP II en datos abiertos dejó de mostrar unos 130.000 contratos, así que las cifras hasta el 30 de septiembre quedan congeladas (`actualizar/datos_30sep_RESPALDO.json`) y a ellas se suma lo firmado después. Lo nuevo es la diferencia entre las dos descargas del mismo día (`py/sumar.py`).
3. **Índice del buscador** (`py/buscador.py`), con los contratos de COP 50 millones o más de SECOP II, más los que se recuperan del SECOP Integrado y los integrantes de consorcios. Los archivos de más de 12 MB se parten en dos o más.
4. **Controles**. Todos fallan cerrados: si falta con qué comparar, no se publica.
   - Cada descarga se compara con la última descarga del mismo corte que pasó los controles (`py/actualizar.py`). Esas descargas se publican con el sitio, en `base/`, y la corrida siguiente las trae de ahí. Si dice «NO SE PUBLICA», la corrida se detiene ahí.
   - Las dos descargas del día deben coincidir en todo lo firmado hasta el 30 de septiembre; si una llegó a medias, la suma de lo nuevo saldría mal (`py/correr.py`).
   - Al final, `py/publicar.py verificar` compara el sitio nuevo con lo que está publicado:
   - que el tablero tenga los datos adentro, bien cerrados dentro de su etiqueta (un texto del SECOP no puede inyectar código), y que la fecha sea la de hoy;
   - que el total de contratos no baje más de 0,5 % ni suba más de 5 % de un día para otro;
   - que el valor total no se mueva por fuera de -2 % / +5 %;
   - que ningún año anterior al actual pierda contratos (esas cifras están congeladas) y que el año en curso no baje más de 1 %;
   - que el buscador no pierda más de 3 % de los contratos y que cada archivo tenga los contratos que dice el índice.
5. **Publicación** en GitHub Pages: `index.html` (el tablero, con su política de seguridad de contenido), `buscador/*.json`, `datos.json` y `base/*.json` (contra los que se compara al día siguiente) y `estado.json` (fecha, hora y alertas).
6. **Avisos.** Si no se publica, se abre un aviso (issue) con el final del registro; si ya hay uno abierto, se le agrega un comentario. Cuando una corrida vuelve a publicar, los avisos se cierran solos.

Si datos.gov.co se cae a mitad de camino, la descarga se reintenta hasta tres veces en la misma corrida. Nadie tiene que autorizar las corridas diarias: solo se interviene si llega un aviso.

Casi todo el tiempo se va en las descargas de datos.gov.co; la construcción de los datos tarda segundos y el índice del buscador, unos dos minutos. Para ahorrar tiempo, la segunda descarga reutiliza las consultas idénticas que ya hizo la primera ese mismo día (meses y años cerrados, procesos de los contratos grandes), las descargas del buscador corren en paralelo con las otras y todo se pide comprimido.

## Qué hace cada archivo de `py/`

| Archivo | Qué hace |
|---|---|
| `correr.py` | La actualización completa, de principio a fin. Es lo que corre el flujo de GitHub. |
| `actualizar.py` | Una corrida de descarga y construcción, con su bitácora (`actualizar/logs/`), su estado y el resumen de cambios. |
| `descargas.py` | Consultas agregadas a SECOP II, SECOP I y los primeros seis días de agosto de los años de cambio de gobierno. |
| `depuracion.py` | Cotejo de los contratos de más de 10.000 millones con su proceso y descarte de las cifras erróneas. |
| `secop1.py` | SECOP I desde 2024 con el dataset oficial y orden de las entidades. |
| `construir.py` | Arma `datos.json`: tipos, departamentos, instituciones, unidades y todas las series. |
| `orden.py` | Agrega el orden de las entidades (territorial, nacional, CAR) y corrige NIT cruzados de SECOP I. |
| `cce.py` | Cifras de Colombia Compra Eficiente y ensamblado del tablero. |
| `sumar.py` | Suma lo nuevo a la base aprobada del 30 de septiembre. |
| `tablero.py` | Inserta el buscador en la plantilla del tablero. |
| `buscador.py` | Descargas e índice del buscador. |
| `publicar.py` | Carpeta del sitio y controles antes de publicar. |
| `comun.py` | Piezas compartidas: consultas, lectura de CSV, normalización de nombres y NIT. |
| `servir.py` | Vista previa local del tablero en http://localhost:8765. |
| `sincronizar.py` | Se usa en el computador del proyecto: copia a este repositorio el código y los datos fijos. |

## Cómo ponerlo a andar (una sola vez)

1. **Crear el repositorio.** Puede ir en la cuenta u organización de El Espectador en GitHub. Si es **público**, los minutos de GitHub Actions no cuestan. Si es privado, cada corrida gasta minutos de máquina Linux (los más baratos de GitHub), y publicar en Pages desde un repositorio privado exige un plan pago. Los datos son públicos y el código no tiene claves, así que no hay nada que esconder.
2. **Subir esta carpeta:**
   ```bash
   git init -b main
   git add .
   git commit -m "Cazacontratos: actualización diaria"
   git remote add origin https://github.com/ORGANIZACION/cazacontratos.git
   git push -u origin main
   ```
3. **Activar Pages.** En *Settings → Pages → Build and deployment → Source*, elegir **GitHub Actions**.
4. **Dominio propio (opcional).** Si se quiere publicar en un subdominio, por ejemplo `cazacontratos.elespectador.com`, se configura en *Settings → Pages → Custom domain*. Además hay que crear la variable `SITIO_URL` con esa dirección, sin `/` al final, en *Settings → Secrets and variables → Actions → Variables*. Sin esa variable, la comparación busca la versión publicada en `https://ORGANIZACION.github.io/cazacontratos`.
5. **Primera corrida.** Se dispara sola al subir el código (o en *Actions → Actualizar Cazacontratos → Run workflow*). Mientras GitHub no registre ninguna publicación del sitio, el flujo publica sin versión anterior con qué comparar; desde la segunda, exige la comparación. Si algún día el sitio publicado se pierde, la opción **primera_publicacion** del flujo manual permite volver a empezar.
6. **Avisos por correo.** Para que lleguen los avisos de fallas, quien vaya a responder debe vigilar el repositorio (*Watch → Custom → Issues*).

## Cuando llega un aviso de falla

El aviso dice si falló una descarga (datos.gov.co suele caerse o responder lento) o si un control encontró algo raro, y enlaza la corrida. Los registros completos quedan 30 días en la corrida, en el archivo «registros».

- **Si fue una caída de datos.gov.co**, basta con volver a correr el flujo más tarde o esperar al día siguiente.
- **Si fue un control**, hay que mirar qué cifra se movió. Si el cambio es real (por ejemplo, una depuración oficial de Colombia Compra Eficiente), se corre el flujo a mano con la opción **forzar** y se publica con esas alertas aceptadas.
- **Para probar algo rápido**, la opción **sin_buscador** reutiliza el índice del buscador publicado y se ahorra esa parte.

## Cómo correrlo en otro computador

Con Python 3.10 o más reciente, en Linux, Mac o Windows, desde la carpeta del repositorio:

```bash
python py/correr.py
```

```bash
python py/publicar.py verificar
```

Para rehacer solo una parte, cada archivo de `py/` se puede correr suelto, por ejemplo `python py/construir.py`. La carpeta de trabajo es la del repositorio; para usar otra, se define la variable `SECOP_DIR`.

## En los servidores del periódico

No hace falta GitHub. Basta un servidor con Python 3.10 o más reciente (Linux, Mac o Windows) y salida a internet hacia datos.gov.co. No hay paquetes que instalar ni base de datos.

1. **Copiar el repositorio** a una carpeta del servidor, por ejemplo `/opt/cazacontratos`.
2. **Probar una vez a mano:**
   ```bash
   cd /opt/cazacontratos && SECOP_PRIMERA=true TZ=America/Bogota python3 py/correr.py --publicar-en /srv/cazacontratos/sitio
   ```
   (`SECOP_PRIMERA=true` solo la primera vez: sin versión publicada, los controles no dejan publicar). Al terminar, `/srv/cazacontratos/sitio` es un enlace a la versión publicada, con `index.html` y las carpetas `buscador/` y `base/`. Cada actualización cambia ese enlace de una sola vez, sin un momento sin sitio. Las últimas cinco versiones quedan en `/srv/cazacontratos/.sitio-versiones` y `python3 py/publicar.py volver --destino /srv/cazacontratos/sitio` regresa a la anterior. El servidor web debe servir solo `/srv/cazacontratos/sitio`: en `despliegue/nginx-cazacontratos.conf` está la configuración, con las cabeceras de seguridad y la regla que no deja ver las versiones guardadas.

   **Compresión (importante).** Los archivos del buscador pesan unos 230 MB sin comprimir y una búsqueda por tema puede pedir más de 100 MB. Con gzip viajan varias veces más livianos. En nginx, dentro del `server` del sitio:
   ```nginx
   gzip on;
   gzip_types application/json text/css application/javascript;
   gzip_min_length 1024;
   location /buscador/ { expires 1d; }
   ```
   En Apache basta `AddOutputFilterByType DEFLATE application/json text/html text/css application/javascript`. Si hay CDN, que comprima también los `.json`.
3. **Programarlo todos los días.** En `despliegue/` están listos un temporizador de systemd (`cazacontratos.service` y `cazacontratos.timer`, a las 3:00 a. m. de Colombia sin importar la zona del servidor, con el proceso aislado), una línea de crontab (`crontab.txt`) y un `Dockerfile` que corre sin root.
4. **Clave de datos.gov.co (recomendada).** datos.gov.co limita las consultas sin clave. Una clave gratuita (*App Token*, se pide en datos.gov.co con una cuenta) va en `/etc/cazacontratos/secretos.env` con permisos 600 (hay un ejemplo en `despliegue/secretos.env.ejemplo`), nunca escrita en el servicio, el crontab ni la línea de comandos. En GitHub va como secreto `SOCRATA_APP_TOKEN`. Con clave se pueden hacer más consultas simultáneas con `SECOP_HILOS=8`.

El proceso termina con código 0 si publicó, 1 si falló un paso (descarga caída, por ejemplo) y 2 si los controles no dejaron publicar. En los dos últimos casos el sitio no se toca. La bitácora del día queda en `actualizar/logs/` y el resultado de los controles en `salida/verificacion.md`; el sistema de monitoreo del periódico puede vigilar el código de salida o ese archivo.

Para ver el tablero en el propio computador antes de publicar: `python py/servir.py` y abrir http://localhost:8765.

## Cómo cambiar el tablero o el código

**La página se edita en un solo archivo: `actualizar/pagina_publicada.html`.** Es el tablero tal como está publicado (diseño, buscador y scripts ya unidos), con la marca `/*__DATOS__*/` en el lugar donde cada corrida pone los datos del día. Para ver un cambio sin descargar nada: `python py/correr.py --solo-tablero` y luego `python py/servir.py`.

Los archivos `actualizar/dashboard_antes_buscador.html` y `buscador/panel.*`, `tinta_rojo.css` y `responsive.css` son las piezas con las que se armaba la página hasta noviembre de 2026. Quedan como respaldo: mientras exista `pagina_publicada.html`, el proceso no las usa.

Los cambios se hacen en el computador del proyecto. Después se corre `python py/sincronizar.py`, que copia a este repositorio el código, la plantilla y los datos fijos, y luego se sube el cambio con `git commit` y `git push`.

## Cosas que hay que saber

- **El cambio de año ya está resuelto.** Desde 2027, `sumar.py` deja 2026 calculado con el método de los dos cortes y toma los años nuevos tal como llegan en la descarga del día, porque la caída de octubre de 2026 no los afectó. Si el SECOP agrega un tipo de contrato, un orden o un departamento nuevo, el proceso se detiene a propósito («cambió la lista de …») y no publica hasta que alguien lo revise.
- **Antes era PowerShell.** Hasta noviembre de 2026 esto corría con scripts de PowerShell y Bash en Windows. La versión en Python da las mismas cifras: se comparó tabla por tabla con la última corrida en PowerShell. Solo cambió un caso en el que la versión vieja se equivocaba (un NIT de SECOP I con un tabulador adentro).
- **La medición de clics.** Cada clic, filtro y búsqueda se envía a `window.dataLayer` como un evento `cazacontratos`. Si la página donde se publique tiene Google Tag Manager o GA4, lo recoge. El conteo interno que se veía en el artefacto de Claude no funciona fuera de Claude, y el tablero lo omite sin errores.
- **El buscador consulta en línea los contratos pequeños.** Con «Cualquier valor», los contratos de menos de COP 50 millones se buscan directamente en datos.gov.co. Eso funciona en GitHub Pages y en cualquier sitio propio; dentro del artefacto de Claude no, y ahí el buscador ofrece el enlace de descarga.
- **El artefacto de Claude no se actualiza con esto.** La versión beta de claude.ai queda con los datos del día en que se publicó. La versión que se actualiza sola es la de GitHub Pages, o la de los servidores del periódico si el equipo técnico prefiere copiar ahí la carpeta `sitio`.
- **No hay claves ni contraseñas.** Todo lo que se descarga es público y el flujo solo usa el permiso que GitHub da a cada corrida.
- **Seguridad.** Los textos del SECOP los escribe cualquiera que registre un contrato, así que la página nunca los trata como código: los datos van escapados dentro de su etiqueta y los nombres se muestran como texto. Además, `index.html` lleva una política de seguridad de contenido que solo deja correr los scripts propios de la página (por su huella sha256) y conectarse con el sitio y con datos.gov.co; los controles no publican una página sin ella. Las acciones de GitHub van fijadas por hash. La medición de clics no envía nombres de contratistas ni de entidades.
- **Para incrustarlo en un artículo**, con un iframe al subdominio propio (no al dominio principal). El ejemplo está al final de `despliegue/nginx-cazacontratos.conf`.
