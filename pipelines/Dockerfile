# Batch image for the offline data pipeline (specs FR-062, plan Complexity Tracking). It is run on demand with
# `docker compose --profile pipeline run --rm pipeline run`, never as an always-on service, and it is the only image whose own code
# fetches from the network. The web, worker and maintenance code must not (backend/app/tests/test_no_outbound.py).
FROM python:3.15-slim@sha256:65a65fc7b30b06cb6df4930fd4650697cb23f4c2698ab81fc87e4b031bc36928

LABEL org.opencontainers.image.source="https://github.com/Ryan-wong123/Jobslahfinder"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /pipeline

RUN apt-get update && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.lock ./
RUN python -m pip install --no-cache-dir --upgrade pip setuptools \
    && find /usr/local/lib -path '*/pip/_vendor/*' \( -name vendor.txt -o -name 'bom.cdx.json' \) -delete \
    && python -m pip install --no-cache-dir --require-hashes -r requirements.lock

COPY pipelines ./pipelines
COPY contracts ./contracts
COPY marts ./marts
COPY sources.yml ./sources.yml

RUN adduser --disabled-password --gecos "" pipeuser
USER pipeuser

ENTRYPOINT ["python", "-m", "pipelines"]
CMD ["run"]
