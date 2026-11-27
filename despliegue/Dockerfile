# Cazacontratos en un contenedor. Solo necesita Python: no hay paquetes que instalar.
# (La actualización principal corre en GitHub Actions; esto es para un servidor propio del periódico).
#
#   docker build -t cazacontratos -f despliegue/Dockerfile .
#   docker run --rm --env-file /etc/cazacontratos/secretos.env -v /srv/cazacontratos:/publicado cazacontratos
#
# El token de datos.gov.co va en un archivo (--env-file, permisos 600), nunca con -e en la línea de comandos:
# así no queda en el historial de la terminal ni a la vista de otros usuarios en la lista de procesos.
#
# nginx sirve /srv/cazacontratos/sitio, que es un enlace a la versión vigente. El contenedor arma el sitio nuevo,
# lo revisa contra lo publicado y, si pasa, cambia el enlace de una sola vez. Las últimas versiones quedan en
# /srv/cazacontratos/.sitio-versiones (oculta: nginx no la sirve). /srv/cazacontratos debe pertenecer al uid 10001.
# Para volver a la versión anterior:
#   docker run --rm -v /srv/cazacontratos:/publicado cazacontratos python py/publicar.py volver --destino /publicado/sitio
FROM python:3.12-slim
ENV TZ=America/Bogota PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8 SECOP_DIR=/app
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/* \
 && useradd --system --uid 10001 --home-dir /app --shell /usr/sbin/nologin cazacontratos
WORKDIR /app
COPY --chown=cazacontratos:cazacontratos . /app
# sin root: el proceso solo puede escribir en /app y en el volumen montado
USER cazacontratos
CMD ["python", "py/correr.py", "--publicar-en", "/publicado/sitio"]
