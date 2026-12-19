# Shared image for every Python service. Dependencies are identical, so all five
# images reuse the same layers; only the final COPY differs.
FROM python:3.12-slim AS build
RUN pip install --no-cache-dir uv==0.11.32
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
RUN uv venv /opt/venv
COPY services/requirements.lock /tmp/requirements.lock
RUN VIRTUAL_ENV=/opt/venv uv pip install --no-cache --require-hashes -r /tmp/requirements.lock
COPY packages/python/atlasops_observability /tmp/atlasops_observability
RUN VIRTUAL_ENV=/opt/venv uv pip install --no-cache --no-deps /tmp/atlasops_observability

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH
RUN useradd --system --no-create-home app
COPY --from=build /opt/venv /opt/venv
WORKDIR /app
USER app
ARG SERVICE_DIR
COPY ${SERVICE_DIR} /app
