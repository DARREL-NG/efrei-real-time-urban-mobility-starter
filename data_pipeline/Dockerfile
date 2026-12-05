# syntax=docker/dockerfile:1
# Image du pipeline ETL — contexte de build : racine du dépôt
FROM python:3.11-slim AS builder
WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.11-slim
ARG VERSION=dev
ARG VCS_REF=unknown
LABEL org.opencontainers.image.title="urban-mobility-etl" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${VCS_REF}"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin etl
WORKDIR /app
COPY --from=builder /install /usr/local
COPY starter ./starter
COPY data_pipeline ./data_pipeline
COPY database ./database
USER 10001
EXPOSE 8001
HEALTHCHECK --interval=60s --timeout=5s --start-period=30s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/metrics', timeout=4)"]
CMD ["python", "-m", "data_pipeline"]
