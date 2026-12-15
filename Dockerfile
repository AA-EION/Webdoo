# Webdoo: imagen de una instancia. Se construye desde el código de esta repo.
#   docker build -t webdoo:20.0 .
#   docker build -t webdoo-upgrade:21.0 --build-arg OPENUPGRADE_BRANCH=21.0 .   (imagen con OpenUpgrade)
ARG PYTHON_IMAGE=python:3.12-slim-bookworm

FROM ${PYTHON_IMAGE} AS build
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential libpq-dev libldap2-dev libsasl2-dev libxml2-dev libxslt1-dev \
        libjpeg62-turbo-dev zlib1g-dev git \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r /tmp/requirements.txt
ARG OPENUPGRADE_BRANCH=""
RUN mkdir -p /opt/openupgrade && if [ -n "$OPENUPGRADE_BRANCH" ]; then \
        git clone --depth 1 --branch "$OPENUPGRADE_BRANCH" https://github.com/OCA/OpenUpgrade.git /opt/openupgrade \
        && rm -rf /opt/openupgrade/.git \
        && pip install --no-cache-dir --prefix=/install openupgradelib ; \
    fi

# Traducciones comprimidas (xz, ~500 MB -> ~66 MB); se descomprimen al usarse,
# ver odoo/tools/webdoo_i18n.py. Corre en la plataforma de build: no depende de la arquitectura.
FROM --platform=$BUILDPLATFORM ${PYTHON_IMAGE} AS source
COPY . /opt/webdoo
# Temas: la repo no trae los temas de diseño de Odoo; se descargan de
# github.com/odoo/design-themes (commit fijo en odoo/tools/webdoo_themes.py).
# "webdoo" solo recorta las fotos que usan los temas de Webdoo; "all" suma los
# 33 temas de Odoo (~230 MB de imágenes), imagen webdoo-full.
ARG WEBDOO_THEMES=webdoo
RUN pip install --no-cache-dir Pillow \
    && python3 /opt/webdoo/odoo/tools/webdoo_themes.py fetch /opt/webdoo \
        $([ "$WEBDOO_THEMES" = "all" ] && echo --odoo-themes) \
    && python3 /opt/webdoo/odoo/tools/webdoo_i18n.py compress /opt/webdoo

FROM ${PYTHON_IMAGE}
LABEL org.opencontainers.image.title="Webdoo" \
      org.opencontainers.image.source="https://github.com/AA-EION/Webdoo" \
      org.opencontainers.image.url="https://issensoftware.com" \
      org.opencontainers.image.licenses="LGPL-3.0-only" \
      org.opencontainers.image.vendor="Issen Software Group"
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpq5 libldap-2.5-0 libsasl2-2 libxml2 libxslt1.1 libjpeg62-turbo zlib1g \
        fonts-dejavu-core ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 1000 --create-home --home-dir /var/lib/webdoo --shell /usr/sbin/nologin webdoo \
    && mkdir -p /var/lib/webdoo/data /var/lib/webdoo/modules /var/lib/webdoo/pydeps /var/lib/webdoo/outbox \
    && chown -R webdoo:webdoo /var/lib/webdoo
COPY --from=build /install /usr/local
COPY --from=build /opt/openupgrade /opt/openupgrade
COPY --from=source --chown=root:root /opt/webdoo /opt/webdoo
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    WEBDOO_RUNTIME=docker \
    PYTHONPATH=/opt/webdoo/orchestrator
USER webdoo
WORKDIR /var/lib/webdoo
EXPOSE 8069 8072
HEALTHCHECK --interval=30s --timeout=10s --start-period=120s \
    CMD python3 -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8069/web/health', timeout=8).status == 200 else 1)"
ENTRYPOINT ["/opt/webdoo/deploy/docker/entrypoint.sh"]
