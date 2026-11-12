# Cazacontratos en un contenedor. Solo necesita Python: no hay paquetes que instalar.
#
#   docker build -t cazacontratos -f despliegue/Dockerfile .
#   docker run --rm -v /var/www/cazacontratos:/publicado -e SOCRATA_APP_TOKEN=... cazacontratos
#
# El servidor web debe servir /var/www/cazacontratos/sitio. El contenedor arma el sitio nuevo y reemplaza
# esa carpeta solo si pasan los controles; la versión anterior queda en /var/www/cazacontratos/sitio.anterior.
# Cada corrida empieza de cero dentro del contenedor y se compara contra lo que ya está publicado.
FROM python:3.12-slim
ENV TZ=America/Bogota PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8 SECOP_DIR=/app
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app
CMD ["python", "py/correr.py", "--publicar-en", "/publicado/sitio"]
