# Webdoo Orchestrator. Mismo Python base que Webdoo, para que las dependencias
# que instala (pip --target) sirvan dentro del contenedor de Webdoo.
#   docker build -f orchestrator/Dockerfile -t webdoo-orchestrator:dev .
ARG PYTHON_IMAGE=python:3.12-slim-bookworm
FROM ${PYTHON_IMAGE}
# pg_dump debe ser de la misma versión mayor que el servidor (o más nueva): cliente de PGDG.
ARG PG_MAJOR=16
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl gnupg \
    && curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc | gpg --dearmor -o /usr/share/keyrings/pgdg.gpg \
    && echo "deb [signed-by=/usr/share/keyrings/pgdg.gpg] https://apt.postgresql.org/pub/repos/apt bookworm-pgdg main" \
        > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update && apt-get install -y --no-install-recommends postgresql-client-${PG_MAJOR} \
    && apt-get purge -y curl gnupg && apt-get autoremove -y && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 1000 --no-create-home --shell /usr/sbin/nologin webdoo \
    && mkdir -p /var/lib/webdoo-orchestrator /var/lib/webdoo/data /var/lib/webdoo/modules \
        /var/lib/webdoo/pydeps /var/lib/webdoo/outbox \
    && chown -R webdoo:webdoo /var/lib/webdoo-orchestrator /var/lib/webdoo
COPY orchestrator/webdoo_orchestrator /opt/orchestrator/webdoo_orchestrator
COPY odoo/tools/webdoo_package.py odoo/tools/webdoo_signing.py odoo/tools/webdoo_mcp_policy.py \
    odoo/tools/webdoo_version.py /opt/orchestrator/webdoo_orchestrator/_shared/
ENV PYTHONPATH=/opt/orchestrator PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER webdoo
EXPOSE 8070
HEALTHCHECK --interval=15s --timeout=5s \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8070/v1/health', timeout=4)"
ENTRYPOINT ["python3", "-m", "webdoo_orchestrator"]
CMD ["serve"]
