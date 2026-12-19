# AtlasOps

**AtlasOps compares the architecture you declared with the one that is actually running.** It reads live distributed traces, draws the system as an interactive map, shows the health of every service, and highlights connections that nobody declared.

It comes with ParcelFlow, a small instrumented shop, so you can see it work on a real distributed system on your own machine.

![The System Atlas during the demo: the Payments API is failing, and an undeclared call from the Notification Worker to the Orders API is highlighted in orange](docs/images/system-atlas.png)

## Three-minute demo

Start the stack (see [Start everything](#start-everything)), open http://localhost:3000, and keep traffic running in one terminal:

```bash
make demo
```

Then, in a second terminal:

| Step | Command | What the map shows |
|---|---|---|
| 1 | | Declared connections turn solid as traffic confirms them |
| 2 | `make demo-drift` | The notification worker starts calling the Orders API: an undeclared connection, in orange |
| 3 | `make demo-incident` | Half of all payments are declined and the Payments API turns red |
| 4 | `make demo-recover` | Both return to normal as old traffic leaves the time window |

Select any service for its request rate, error rate, p95 latency, connections, and a link to its traces in Grafana.

## How the map works

1. Services send OpenTelemetry traces to the Collector, which forwards them to Tempo.
2. Tempo condenses them into service-to-service metrics and writes those to Prometheus.
3. `GET /api/v1/topology` merges them with the dependencies declared in PostgreSQL.

| Connection | Meaning |
|---|---|
| Confirmed | Declared, and seen in recent traffic |
| Not seen | Declared, but no traffic in the selected window |
| Undeclared | Seen in traffic, but missing from the declared architecture |

A service is *degraded* from 5% failed requests and *failing* from 20%. If Prometheus is unavailable, the declared map still loads and says that live data is missing. [ADR 0003](docs/adrs/0003-derive-topology-from-service-graph-metrics.md) explains the design.

## What is included

- **AtlasOps web:** React 19 + TypeScript + Vite dashboard with a React Flow system map
- **AtlasOps API:** FastAPI control plane with PostgreSQL, SQLAlchemy, and Alembic
- **ParcelFlow demo:** gateway, orders API, payments API, and notification worker
- **Messaging:** RabbitMQ for asynchronous notification events
- **Telemetry:** OpenTelemetry traces, metrics, and logs from every Python service
- **Local observability:** OpenTelemetry Collector, Prometheus, Tempo, Loki, and Grafana
- **Automation:** GitHub Actions for linting, unit tests, the web build, and a full-stack smoke test

## Architecture

```text
Browser
   │
   ▼
AtlasOps Web ───────────────► AtlasOps API ─────────► PostgreSQL
                                  │  ▲
                                  │  └── live topology (from Prometheus)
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

About 2% of payments are declined on purpose and return HTTP 402. The order is then stored as `payment_declined`; successful orders become `paid`.

The payments service has a configurable failure rate. Change `PAYMENT_FAILURE_RATE` in `.env`, or run `make demo-incident`.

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

## Failure handling

| Failure | What happens |
|---|---|
| Payment declined | HTTP 402, order marked `payment_declined` |
| Payments service down | HTTP 503, order marked `payment_failed` |
| RabbitMQ down after payment | Checkout still succeeds; the lost notification is logged and recorded on the trace |
| Malformed queue message | Moved to the `notifications.dead` queue so it cannot block later messages |
| AtlasOps database down | Health endpoint returns HTTP 503 and the dashboard says so |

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
npm ci
npm run dev:web
```

### AtlasOps API

```bash
make setup                  # creates .venv from the lockfiles; needs uv
source .venv/bin/activate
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
make setup       # create .venv with the locked dependencies (needs uv)
make test        # run static checks and Python tests
make demo        # send steady demo traffic (see Three-minute demo)
make smoke       # check a running stack from checkout to telemetry
make lock        # refresh the Python lockfiles after changing dependencies
make reset       # remove containers and local volumes
```

## Repository map

```text
apps/web/                         AtlasOps React dashboard
services/api/                     AtlasOps FastAPI control plane
services/python.Dockerfile        Shared image definition for all Python services
services/requirements*.in|.lock   Python dependencies and their lockfiles
packages/python/atlasops_observability/
                                  Shared OpenTelemetry bootstrap package
demo/parcelflow/gateway/          Demo edge service
demo/parcelflow/orders_api/       Demo order persistence service
demo/parcelflow/payments_api/     Demo payment authorization service
demo/parcelflow/notification_worker/
                                  Demo RabbitMQ consumer
observability/                    Collector, Tempo, Loki, Prometheus, Grafana
infra/postgres/                   Local database initialization
scripts/                          Validation, unit-test, and smoke-test helpers
.github/workflows/ci.yml          Lint, unit tests, web build, and full-stack smoke test
```

## Status

- [x] **Phase 1, foundation:** services, telemetry pipeline, migrations, CI configuration
- [x] **Phase 2, topology:** live map, drift detection, service health
- [ ] **Phase 3, deployments:** GitHub webhook ingestion and deployment history
- [ ] **Phase 4, observability:** logs and traces inside AtlasOps
- [ ] **Phase 5, incidents:** automatic incidents, timeline, and manual rollback

AtlasOps has no authentication yet, so run it locally only.

## License

MIT
