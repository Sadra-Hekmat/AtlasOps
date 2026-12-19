



# AtlasOps is a strong flagship project

This is not another “task manager, but dark mode” portfolio project. AtlasOps can demonstrate **product thinking, frontend visualization, backend systems, DevOps, cloud infrastructure, and observability** in one coherent product.

The positioning should be:

> **AtlasOps maps how software moves from source code to production, shows what changed, identifies what broke, and helps teams recover.**

Your trend justification is also accurate. GitHub’s latest Octoverse report, published in October 2025, reported that TypeScript became GitHub’s most-used language in August 2025, while Python remained one of the dominant languages, especially around AI development. citeturn185412search0turn185412search9turn185412search37

## Do not build every feature first

Your original scope contains roughly four separate SaaS products hiding inside one trench coat:

1. Infrastructure topology
2. Observability platform
3. Incident-management system
4. Product-planning platform

The first release should focus on one complete story:

> **A deployment occurs, AtlasOps detects it, maps the affected services, identifies a failure, creates an incident, and rolls the application back.**

Leave the roadmap board, advanced ADR management, AI diagnosis, Kubernetes discovery, and fully automatic rollback for later.

## Recommended MVP

The MVP should contain six screens.

### 1. System Atlas

An interactive topology showing:

- Services
- Databases
- Queues
- External APIs
- Containers
- Network relationships
- Current health
- Last deployment

Use **React Flow** for the graph. It is designed for interactive node-based React interfaces, supports custom typed nodes, handles edges and interactions, and fits this use case far better than drawing SVG paths while questioning your life choices. citeturn148005search4turn148005search8

Each node should display:

```text
Orders API
Healthy

p95: 142 ms
Errors: 0.8%
Deployed: 17 min ago
Version: 8f47c2a
```

Clicking a node opens its service page.

### 2. Service Detail

Show:

- Current version
- Environment
- Health status
- Request rate
- Error rate
- p50 and p95 latency
- Recent logs
- Recent traces
- Dependencies
- Deployment history
- Related incidents
- Owned ADRs

Do not store every raw log and trace in PostgreSQL. Store service metadata, deployments, incidents, relationships, and telemetry references there. Let an observability backend handle high-volume telemetry.

### 3. Deployment History

Consume GitHub Actions events and display:

- Commit SHA
- Branch
- Author
- Workflow
- Environment
- Start and finish time
- Status
- Deployed image tag
- Related pull request
- Services affected

GitHub’s REST API supports listing workflow runs, retrieving logs, rerunning workflows, cancelling runs, and manually dispatching workflows. That gives AtlasOps a legitimate integration path instead of a collection of suspiciously convenient fake buttons. citeturn185412search5turn185412search7turn185412search33

### 4. Observability Explorer

Provide three linked views:

- Metrics
- Logs
- Traces

A user should be able to move between them using shared identifiers:

```text
service.name
deployment.environment
service.version
trace_id
span_id
container.id
git.commit.sha
```

OpenTelemetry is a sensible foundation because its Collector can receive, process, and export telemetry to different backends, avoiding hard coupling between AtlasOps and one monitoring vendor. citeturn185412search1turn185412search53turn185412search54

### 5. Incident Timeline

An incident might look like:

```text
14:02  Deployment completed
14:04  Payment API error rate exceeded 5%
14:05  Checkout API latency increased
14:05  Incident automatically opened
14:06  Deployment 8f47c2a marked as suspected cause
14:08  Rollback approved
14:11  Previous image deployed
14:13  Error rate returned to normal
14:15  Incident resolved
```

This screen is probably your strongest portfolio feature because it connects product, infrastructure, telemetry, and operations into one understandable narrative.

### 6. ADR Viewer

Keep ADRs as Markdown files inside the repository:

```text
docs/adrs/
├── 0001-use-postgresql.md
├── 0002-adopt-opentelemetry.md
└── 0003-deploy-to-container-apps.md
```

AtlasOps reads and displays them alongside the services they affect. Do not build a full collaborative document editor. Humanity already has enough Markdown editors.

---

# System architecture

```text
                       ┌─────────────────────┐
                       │      GitHub         │
                       │ Actions / Webhooks  │
                       └──────────┬──────────┘
                                  │
                                  ▼
┌────────────────┐       ┌───────────────────┐
│ Instrumented   │ OTLP  │ OpenTelemetry     │
│ Applications   ├──────►│ Collector         │
└────────────────┘       └─────────┬─────────┘
                                   │
              ┌────────────────────┼────────────────────┐
              ▼                    ▼                    ▼
         Metrics backend      Trace backend        Log backend
         Prometheus/Azure     Tempo/Azure          Loki/Azure

                                  │
                                  ▼
                       ┌──────────────────────┐
                       │ AtlasOps Control     │
                       │ Plane               │
                       │                     │
                       │ FastAPI API         │
                       │ Event processor     │
                       │ Topology engine     │
                       │ Incident engine     │
                       │ Rollback controller │
                       └──────────┬───────────┘
                                  │
                                  ▼
                       ┌──────────────────────┐
                       │ PostgreSQL           │
                       │ Metadata and events  │
                       └──────────┬───────────┘
                                  │
                                  ▼
                       ┌──────────────────────┐
                       │ React AtlasOps UI    │
                       └──────────────────────┘
```

## Concrete stack

### Frontend

```text
React
TypeScript
Vite
React Flow
TanStack Query
Zustand
Tailwind CSS
Recharts
OpenAPI-generated API client
```

### Backend

```text
Python
FastAPI
Pydantic
SQLAlchemy
Alembic
PostgreSQL
WebSockets or Server-Sent Events
```

FastAPI supports WebSockets, so the topology and incident timeline can update live without repeatedly polling the API like it is still 2008. citeturn148005search7turn148005search10

### Observability

For local development:

```text
OpenTelemetry Collector
Prometheus
Tempo
Loki
Grafana
```

For Azure:

```text
Azure Monitor
Application Insights
OpenTelemetry Collector
```

Azure Monitor supports OpenTelemetry ingestion for logs, metrics, and traces, and Azure Container Apps now documents OpenTelemetry agent integration. Keep your application instrumentation vendor-neutral even when deploying to Azure. citeturn185412search4turn185412search14turn185412search41

### Azure deployment

Use:

```text
Azure Container Apps
Azure Container Registry
Azure Database for PostgreSQL
Azure Key Vault
Application Insights
Log Analytics Workspace
Azure Storage
Terraform
```

Use **Terraform rather than Bicep** for the flagship version. Bicep is perfectly reasonable for Azure-only work, but Terraform demonstrates broader infrastructure-as-code knowledge.

---

# Repository structure

```text
atlasops/
├── apps/
│   └── web/
│       ├── src/
│       ├── public/
│       └── tests/
│
├── services/
│   ├── api/
│   │   ├── atlasops/
│   │   │   ├── api/
│   │   │   ├── models/
│   │   │   ├── topology/
│   │   │   ├── incidents/
│   │   │   ├── github/
│   │   │   └── telemetry/
│   │   └── tests/
│   │
│   └── worker/
│       ├── consumers/
│       ├── jobs/
│       └── rules/
│
├── packages/
│   └── api-client/
│
├── demo/
│   └── parcelflow/
│       ├── gateway/
│       ├── orders-api/
│       ├── payments-api/
│       ├── notification-worker/
│       └── docker-compose.yml
│
├── observability/
│   ├── otel-collector.yaml
│   ├── prometheus.yaml
│   ├── loki.yaml
│   └── tempo.yaml
│
├── infra/
│   ├── modules/
│   ├── environments/dev/
│   └── environments/prod/
│
├── docs/
│   ├── architecture/
│   └── adrs/
│
├── .github/workflows/
├── docker-compose.yml
└── README.md
```

# Core database model

Start with these tables:

```text
projects
repositories
environments
services
service_instances
service_dependencies
deployments
deployment_services
incidents
incident_events
health_snapshots
architecture_decisions
roadmap_items
ingestion_events
audit_events
```

The critical relationships are:

```text
Repository → Deployment
Deployment → Environment
Deployment → Service
Service → Dependency
Service → Health Snapshot
Incident → Service
Incident → Deployment
Incident → Timeline Events
ADR → Service
```

Store dependencies as directed edges:

```text
source_service_id
target_resource_id
dependency_type
protocol
discovery_source
confidence
last_observed_at
```

The `discovery_source` can be:

```text
manual
configuration
terraform
trace
azure
docker
```

That allows AtlasOps to distinguish declared architecture from relationships inferred at runtime.

# How topology discovery should work

Use three sources and merge them.

### Declared topology

A file stored in the monitored repository:

```yaml
services:
  - id: checkout-api
    type: service
    owner: commerce
    repository: example/checkout
    depends_on:
      - payments-api
      - orders-db

  - id: orders-db
    type: postgres
```

### Runtime topology

Process OpenTelemetry spans:

```text
checkout-api → payments-api
checkout-api → orders-db
payments-api → external-payment-provider
```

Aggregate observed calls instead of storing an edge for every span.

### Infrastructure topology

Read Terraform state or Azure resources:

```text
Container App → PostgreSQL
Container App → Key Vault
Container App → Service Bus
Container App → Container Registry image
```

The graph should show disagreements, such as a runtime dependency missing from the declared architecture. That is a genuinely interesting feature rather than decoration.

# Rollback design

Do **manual rollback first**.

The user selects a previous successful deployment. AtlasOps then dispatches a GitHub Actions rollback workflow with:

```json
{
  "environment": "production",
  "service": "payments-api",
  "image_tag": "sha-74bc18f"
}
```

Require:

- Confirmation
- Authorized user
- Known successful image
- Environment protection
- Audit event
- Health verification after deployment

Only add automatic rollback after the manual flow works. Automatic production rollback without safeguards is less “advanced DevOps” and more “automated résumé destruction.”

# Build order

## Phase 1: Foundation

- Create monorepo
- Add React and FastAPI
- Configure PostgreSQL and migrations
- Add Docker Compose
- Create the ParcelFlow demo application
- Instrument every demo service with OpenTelemetry

The official OpenTelemetry Demo can be used as an integration reference or test workload because it is specifically designed as a near-real-world microservice system for demonstrating telemetry. Your own smaller demo application should remain the main portfolio scenario so AtlasOps does not look like a reskinned tutorial. citeturn148005search0turn148005search3

## Phase 2: Topology

- Add service registration
- Create dependency API
- Build custom graph nodes
- Add graph filtering
- Add environment selection
- Add health colors
- Add service detail drawer

## Phase 3: GitHub integration

- Create GitHub App
- Validate webhook signatures
- Process workflow-run events
- Backfill deployment history
- Associate commits with services
- Display deployment overlays on the topology

## Phase 4: Observability

- Query metrics
- Search logs by service
- Display distributed traces
- Correlate telemetry with deployment versions
- Add live health updates

## Phase 5: Incidents

- Add health rules
- Open incidents automatically
- Build event timeline
- Correlate incidents with deployments
- Implement manual rollback
- Confirm recovery from telemetry

## Phase 6: Portfolio polish

- ADR viewer
- Roadmap board
- Architecture documentation
- Seeded demo incidents
- Screenshots and demo video
- Public read-only demo environment

# Your first demo scenario

Build one deliberately faulty release:

1. Version 1 of `payments-api` works normally.
2. Version 2 introduces a 30% failure rate.
3. GitHub Actions deploys version 2.
4. AtlasOps records the deployment.
5. Error rate rises.
6. `checkout-api` begins failing through its dependency.
7. Nodes turn red on the topology.
8. AtlasOps opens an incident.
9. The timeline identifies version 2 as the suspected change.
10. The user rolls back to version 1.
11. Health recovers.
12. AtlasOps resolves the incident.

That three-minute demonstration will communicate more engineering ability than twenty repositories containing calculators, URL shorteners, and abandoned authentication experiments.

## Definition of a successful MVP

AtlasOps is ready for your portfolio when someone can:

- Open the system map
- Understand the architecture
- Inspect one service
- See a real GitHub deployment
- Follow a distributed request
- Trigger a controlled failure
- Watch an incident appear
- Roll back the deployment
- See the system recover

Start with the **ParcelFlow demo system, OpenTelemetry instrumentation, and topology screen**. Everything else depends on those three pieces.