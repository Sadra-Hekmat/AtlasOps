FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /workspace
COPY services/python-requirements.txt /tmp/requirements.txt
COPY packages/python/atlasops_observability /tmp/atlasops_observability
RUN pip install --upgrade pip && \
    pip install -r /tmp/requirements.txt && \
    pip install /tmp/atlasops_observability

WORKDIR /app
COPY demo/parcelflow/notification_worker /app
EXPOSE 8103
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8103"]
