import { useQuery } from '@tanstack/react-query'
import { lazy, Suspense } from 'react'
import {
  Activity,
  Braces,
  Cable,
  CircleDot,
  GitBranch,
  Network,
  Radio,
  ShieldCheck,
  Workflow,
} from 'lucide-react'
import { api } from './api'

// The graph library is most of the bundle, so load it after the page shell.
const Atlas = lazy(() => import('./Atlas'))

const phaseItems = [
  { label: 'Monorepo foundation', done: true },
  { label: 'Control-plane API', done: true },
  { label: 'ParcelFlow demo', done: true },
  { label: 'Telemetry pipeline', done: true },
  { label: 'Topology discovery', done: true },
  { label: 'Deployment ingestion', done: false },
]

const completedItems = phaseItems.filter((item) => item.done).length

function App() {
  const health = useQuery({ queryKey: ['health'], queryFn: api.health, refetchInterval: 15_000 })
  // Keep retrying after a failure so the page recovers by itself once the API is up.
  const system = useQuery({
    queryKey: ['system'],
    queryFn: api.system,
    refetchInterval: (query) => (query.state.status === 'error' ? 5_000 : false),
  })

  // After a failed refetch React Query keeps the last data, so check for the error first.
  const healthData = health.isError ? undefined : health.data
  const connected = healthData?.status === 'ok'
  // Retrying without data resets a query to "pending", so only call the first attempt loading.
  const healthLoading = health.isPending && health.errorUpdateCount === 0
  const connectionLabel = connected
    ? 'Control plane online'
    : healthData ? 'Database unavailable' : healthLoading ? 'Connecting' : 'API unreachable'

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><Network size={19} /></div>
          <div>
            <strong>AtlasOps</strong>
            <span>systems control plane</span>
          </div>
        </div>

        <nav>
          <a className="nav-item active" href="#overview"><Activity size={17} /> Overview</a>
          <a className="nav-item" href="#system"><Workflow size={17} /> System Atlas</a>
          <a className="nav-item" href="#telemetry"><Radio size={17} /> Telemetry</a>
          <a className="nav-item" href="#foundation"><Braces size={17} /> Foundation</a>
        </nav>

        <div className="sidebar-footer">
          <div className="environment"><CircleDot size={14} /> local</div>
          <span>Phase 2 · v0.2.0</span>
        </div>
      </aside>

      <main>
        <header className="topbar">
          <div>
            <span className="eyebrow">FLAGSHIP PROJECT / PHASE 02</span>
            <h1>Operations, mapped.</h1>
          </div>
          <div className={`connection ${connected ? 'online' : ''}`}>
            <span /> {connectionLabel}
          </div>
        </header>

        <section className="hero-grid" id="overview">
          <article className="hero-card scanlines">
            <div className="hero-copy">
              <span className="section-kicker"><Cable size={15} /> SOURCE → PRODUCTION</span>
              <h2>One operational model for the entire application.</h2>
              <p>AtlasOps compares the architecture you declared with the calls it sees in live traces, and shows where they disagree.</p>
              <div className="hero-actions">
                <a href="#system">Explore the map</a>
                <a className="secondary" href="http://localhost:8100/docs" target="_blank" rel="noreferrer">Run ParcelFlow</a>
                <a className="secondary" href="http://localhost:3001" target="_blank" rel="noreferrer">Open Grafana</a>
              </div>
            </div>
            <div className="radar" aria-hidden="true">
              <span className="radar-ring ring-1" />
              <span className="radar-ring ring-2" />
              <span className="radar-ring ring-3" />
              <span className="radar-line horizontal" />
              <span className="radar-line vertical" />
              <span className="radar-sweep" />
              <span className="radar-node n1" />
              <span className="radar-node n2" />
              <span className="radar-node n3" />
            </div>
          </article>

          <article className="status-card">
            <div className="card-heading"><ShieldCheck size={18} /><span>Foundation status</span></div>
            <strong>{completedItems}/{phaseItems.length}</strong>
            <span className="muted">major capabilities prepared</span>
            <div className="progress"><span style={{ width: `${(completedItems / phaseItems.length) * 100}%` }} /></div>
            <div className="phase-list">
              {phaseItems.map((item) => <div key={item.label} className={item.done ? 'done' : ''}><span />{item.label}</div>)}
            </div>
          </article>
        </section>

        <section className="metrics-row">
          <article><span>Project</span><strong>{system.data?.project_name ?? '—'}</strong><small>instrumented demo system</small></article>
          <article><span>Services</span><strong>{system.data?.service_count ?? '—'}</strong><small>APIs, worker, data, queue</small></article>
          <article><span>Dependencies</span><strong>{system.data?.dependency_count ?? '—'}</strong><small>declared connections</small></article>
          <article><span>Database</span><strong>{healthData?.database ?? (healthLoading ? 'checking' : 'unknown')}</strong><small>PostgreSQL control plane</small></article>
        </section>

        <section className="section" id="system">
          <div className="section-title">
            <div><span className="eyebrow">SYSTEM ATLAS</span><h2>Declared architecture, checked against live traffic</h2></div>
            <span className="tag"><GitBranch size={14} /> local</span>
          </div>
          <Suspense fallback={<p className="notice" role="status">Loading the system map…</p>}>
            <Atlas />
          </Suspense>
        </section>

        <section className="bottom-grid" id="telemetry">
          <article className="panel telemetry-panel">
            <div className="card-heading"><Activity size={18} /><span>Telemetry pipeline</span></div>
            <div className="pipeline">
              <div><span>01</span><strong>Instrument</strong><small>FastAPI · HTTPX · SQLAlchemy · AMQP</small></div>
              <i />
              <div><span>02</span><strong>Collect</strong><small>OTLP gRPC · OpenTelemetry Collector</small></div>
              <i />
              <div><span>03</span><strong>Explore</strong><small>Tempo · Prometheus · Loki · Grafana</small></div>
            </div>
          </article>
          <article className="panel trace-panel">
            <div className="card-heading"><CircleDot size={18} /><span>Latest control-plane trace</span></div>
            <code>{healthData?.trace_id ?? 'run the stack to receive a trace id'}</code>
            <p>Trace IDs are returned by the health endpoint so the UI-to-database path can be located immediately.</p>
          </article>
        </section>

        <footer id="foundation">
          <span>AtlasOps Phase 2 topology</span>
          <span>React · FastAPI · PostgreSQL · Docker · OpenTelemetry</span>
        </footer>
      </main>
    </div>
  )
}

export default App
