FROM python:3.15-slim@sha256:b70a7fb3e60ceaf202ec9643be7d05cfddd334840ec58c54cda64242d743e41d AS runtime

LABEL org.opencontainers.image.source="https://github.com/Ryan-wong123/Jobslahfinder"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Apply signed distribution security updates even when the base digest predates
# a newly published fix. Release images are scanned and deployed by digest.
RUN apt-get update && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends bubblewrap \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.lock ./
# pip's vendor manifest/SBOM pin a vendored pkg_resources version that scanners
# misreport as an installed (vulnerable) setuptools; they are metadata only.
RUN python -m pip install --no-cache-dir --upgrade pip setuptools \
    && find /usr/local/lib -path '*/pip/_vendor/*' \( -name vendor.txt -o -name 'bom.cdx.json' \) -delete \
    && python -m pip install --no-cache-dir --require-hashes -r requirements.lock

COPY app ./app
COPY risk_engine ./risk_engine
COPY alembic.ini ./alembic.ini
COPY alembic ./alembic

RUN adduser --disabled-password --gecos "" appuser \
    && mkdir -p /var/lib/jobapp/uploads \
    && mkdir -p /var/lib/jobapp/risk-engine \
    && chown -R appuser:appuser /var/lib/jobapp
RUN chmod 700 /var/lib/jobapp/uploads /var/lib/jobapp/risk-engine

USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM runtime AS final
