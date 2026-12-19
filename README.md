# AtlasOps — Phase 1 Foundation

AtlasOps is a visual operations platform that will map an application from source code to production. This repository is the Phase 1 foundation: a working monorepo, a React control-plane shell, a FastAPI API with PostgreSQL and Alembic, a small ParcelFlow microservice demo, and an OpenTelemetry observability stack.

## What is included

- **AtlasOps web:** React 19 + TypeScript + Vite dashboard shell
- **AtlasOps API:** FastAPI control plane with PostgreSQL, SQLAlchemy, and Alembic
- **ParcelFlow demo:** gateway, orders API, payments API, and notification worker
- **Messaging:** RabbitMQ for asynchronous notification events
- **Telemetry:** OpenTelemetry traces, metrics, and logs from every Python service
- **Local observability:** OpenTelemetry Collector, Prometheus, Tempo, Loki, and Grafana
- **Automation:** GitHub Actions checks for Python, frontend, and Compose files

## Architecture

```text
Browser
   │
   ▼
AtlasOps Web ───────────────► AtlasOps API ─────────► PostgreSQL
                                  │
                                  └──────── OTLP ──────────────┐
                                                               │
ParcelFlow Gateway ──HTTP──► Orders API ───────────► PostgreSQL │
        │                                                      │
        ├────────HTTP────────► Payments API                     │
        │                                                      │
        └──── RabbitMQ ──────► Notification Worker              │
                                                               ▼
                                                  OpenTelemetry Collector
                                                   │       │        │
                                                   ▼       ▼        ▼
                                                Tempo  Prometheus  Loki
                                                   └───────┬────────┘
                                                           ▼
                                                        Grafana
```

## Prerequisites

- Docker Engine 25+ with Docker Compose v2
- 6 GB of free RAM recommended for the complete stack
- Node.js 22+ and Python 3.12+ only if running services outside Docker

## Start everything

```bash
cp .env.example .env
docker compose up --build
```

The first build downloads several observability images, because apparently one dashboard requires half the internet.

### URLs

| Component | URL |
|---|---|
| AtlasOps web | http://localhost:3000 |
| AtlasOps API docs | http://localhost:8000/docs |
| ParcelFlow gateway docs | http://localhost:8100/docs |
| Orders API docs | http://localhost:8101/docs |
| Payments API docs | http://localhost:8102/docs |
| Notification worker health | http://localhost:8103/health |
| RabbitMQ management | http://localhost:15672 |
| Grafana | http://localhost:3001 |
| Prometheus | http://localhost:9090 |

Default local credentials are defined in `.env.example` and are intentionally not production credentials.

## Run the demo transaction

```bash
curl -X POST http://localhost:8100/checkout \
  -H 'Content-Type: application/json' \
  -d '{"customer_email":"dev@example.com","sku":"atlas-keyboard","quantity":1,"amount":149.00}'
```

Run several requests to create useful traces:

```bash
for i in $(seq 1 10); do
  curl -s -X POST http://localhost:8100/checkout \
    -H 'Content-Type: application/json' \
    -d "{\"customer_email\":\"dev@example.com\",\"sku\":\"item-$i\",\"quantity\":1,\"amount\":$((20+i))}";
  echo
 done
```

The payments service has a configurable failure rate. Set `PAYMENT_FAILURE_RATE=0.30` in `.env` to simulate a damaged deployment later.

## Explore telemetry

1. Open Grafana at http://localhost:3001.
2. Use **Explore**.
3. Select **Tempo** to inspect distributed traces.
4. Search by service name such as `parcelflow-gateway`.
5. Select **Prometheus** and query:

```promql
rate(http_server_request_duration_seconds_count[5m])
```

6. Select **Loki** and query:

```logql
{service_name="parcelflow-gateway"}
```

## AtlasOps API and migration commands

```bash
# Apply migrations
docker compose run --rm api alembic upgrade head

# Create a new migration after editing models
docker compose run --rm api alembic revision --autogenerate -m "describe change"

# Inspect seeded services
curl http://localhost:8000/api/v1/services
```

## Local development without Docker

### Frontend

```bash
npm install
npm run dev:web
```

### AtlasOps API

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r services/python-requirements.txt
pip install -e packages/python/atlasops_observability
cd services/api
alembic upgrade head
uvicorn atlasops_api.main:app --reload --port 8000
```

You still need PostgreSQL, RabbitMQ, and an OTLP endpoint. The easiest compromise is:

```bash
docker compose up postgres rabbitmq otel-collector tempo loki prometheus grafana
```

## Useful commands

```bash
make up          # build and start the stack
make down        # stop containers
make logs        # follow application logs
make test        # run local static checks and Python tests
make smoke       # execute the demo checkout smoke test
make reset       # remove containers and local volumes
```

## Repository map

```text
apps/web/                         AtlasOps React dashboard
services/api/                     AtlasOps FastAPI control plane
packages/python/atlasops_observability/
                                  Shared OpenTelemetry bootstrap package
demo/parcelflow/gateway/          Demo edge service
demo/parcelflow/orders_api/       Demo order persistence service
demo/parcelflow/payments_api/     Demo payment authorization service
demo/parcelflow/notification_worker/
                                  Demo RabbitMQ consumer
observability/                    Collector, Tempo, Loki, Prometheus, Grafana
infra/postgres/                   Local database initialization
scripts/                          Validation and smoke-test helpers
```

## Phase 1 completion checklist

- [x] Monorepo created
- [x] React and FastAPI applications created
- [x] PostgreSQL and Alembic configured
- [x] Docker Compose environment created
- [x] ParcelFlow demo services created
- [x] Every Python service instrumented with OpenTelemetry
- [x] Local traces, metrics, and logs pipeline configured
- [x] CI and validation scripts included

## Deliberate Phase 1 limits

This phase does **not** yet discover topology, ingest GitHub deployments, evaluate incidents, or trigger rollbacks. It creates the application and telemetry substrate those features will consume in later phases. Building the control room before laying the wiring would be stylish, but not useful.

## License

MIT
