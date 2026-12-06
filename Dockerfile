ARG PYTHON_IMAGE=python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
FROM ${PYTHON_IMAGE}
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY agente_riesgos_pims_v3/requirements-vps.lock /app/requirements-vps.lock
RUN pip install --no-cache-dir -r requirements-vps.lock && useradd --uid 10818 --create-home agente
COPY agente_riesgos_pims_v3/*.py /app/
COPY agente_riesgos_pims_v3/db/*.py agente_riesgos_pims_v3/db/*.sql /app/db/
COPY agente_riesgos_pims_v3/knowledge/*.py /app/knowledge/
COPY agente_riesgos_pims_v3/llm/*.py /app/llm/
COPY agente_riesgos_pims_v3/prompts/*.py /app/prompts/
COPY agente_riesgos_pims_v3/rag/*.py /app/rag/
COPY agente_riesgos_pims_v3/skills/*.py /app/skills/
COPY agente_riesgos_pims_v3/mantenimiento/*.py /app/mantenimiento/
COPY agente_riesgos_pims_v3/templates/ /app/templates/
COPY agente_riesgos_pims_v3/static/ /app/static/
COPY deploy/riesgos/gunicorn.conf.py /app/gunicorn.conf.py
USER 10818:10818
EXPOSE 8180
CMD ["gunicorn", "--config", "gunicorn.conf.py", "app:app"]
