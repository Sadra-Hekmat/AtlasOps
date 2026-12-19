import dagre from '@dagrejs/dagre'
import { useQuery } from '@tanstack/react-query'
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { Boxes, Database, Radio, ServerCog, X } from 'lucide-react'
import { useMemo, useState } from 'react'
import { api, type EdgeStatus, type Topology, type TopologyEdge, type TopologyNode } from './api'

const NODE_WIDTH = 218
const NODE_HEIGHT = 104
const WINDOWS = [2, 5, 15]

const statusText: Record<EdgeStatus, string> = {
  confirmed: 'Confirmed by traffic',
  unobserved: 'Declared, not seen',
  undeclared: 'Seen, not declared',
}
const statusColor: Record<EdgeStatus, string> = {
  confirmed: '#79e6d0',
  unobserved: '#5d687c',
  undeclared: '#ffb66e',
}

type ServiceNode = Node<{ service: TopologyNode; selected: boolean; onSelect: (id: string) => void }, 'service'>

function kindIcon(kind: string) {
  if (kind === 'database') return Database
  if (kind === 'queue') return Radio
  if (kind === 'worker') return ServerCog
  return Boxes
}

const formatRate = (value: number) => `${value >= 10 ? Math.round(value) : value.toFixed(1)}/min`
const formatPercent = (value: number | null) => (value === null ? '—' : `${(value * 100).toFixed(1)}%`)
const formatMs = (value: number | null) => (value === null ? '—' : `${Math.round(value)} ms`)

function ServiceNodeCard({ data }: NodeProps<ServiceNode>) {
  const { service, selected, onSelect } = data
  const Icon = kindIcon(service.kind)
  return (
    <>
      <Handle type="target" position={Position.Left} isConnectable={false} />
      <button
        type="button"
        className={`atlas-node nodrag nopan ${service.health} ${selected ? 'selected' : ''} ${service.declared ? '' : 'undeclared'}`}
        aria-pressed={selected}
        onClick={() => onSelect(service.id)}
      >
        <span className="atlas-node-top">
          <span className={`service-icon ${service.kind}`}><Icon size={15} /></span>
          <strong>{service.name}</strong>
        </span>
        <span className="atlas-node-health"><i />{service.declared ? service.health : `${service.health} · undeclared`}</span>
        <span className="atlas-node-metrics">
          <span>{formatRate(service.requests_per_minute)}</span>
          <span>err {formatPercent(service.error_rate)}</span>
        </span>
      </button>
      <Handle type="source" position={Position.Right} isConnectable={false} />
    </>
  )
}

const nodeTypes = { service: ServiceNodeCard }

function layout(topology: Topology): Map<string, { x: number; y: number }> {
  const graph = new dagre.graphlib.Graph().setGraph({ rankdir: 'LR', nodesep: 34, ranksep: 130 }).setDefaultEdgeLabel(() => ({}))
  for (const node of topology.nodes) graph.setNode(node.id, { width: NODE_WIDTH, height: NODE_HEIGHT })
  for (const edge of topology.edges) graph.setEdge(edge.source, edge.target)
  dagre.layout(graph)
  return new Map(
    topology.nodes.map(({ id }) => {
      const { x, y } = graph.node(id)
      return [id, { x: x - NODE_WIDTH / 2, y: y - NODE_HEIGHT / 2 }]
    }),
  )
}

function toFlowEdge(edge: TopologyEdge, dimmed: boolean): Edge {
  const color = statusColor[edge.status]
  return {
    id: edge.id,
    source: edge.source,
    target: edge.target,
    animated: edge.status === 'undeclared',
    label: edge.status === 'undeclared' ? `${edge.protocol} · undeclared` : edge.protocol,
    markerEnd: { type: MarkerType.ArrowClosed, color },
    style: {
      stroke: color,
      strokeWidth: edge.status === 'undeclared' ? 2.2 : 1.4,
      strokeDasharray: edge.status === 'confirmed' ? undefined : '6 5',
      opacity: dimmed ? 0.15 : 1,
    },
    labelStyle: { fill: color, fontFamily: 'DM Mono, monospace', fontSize: 10, opacity: dimmed ? 0.2 : 1 },
    labelBgStyle: { fill: '#0b0f16' },
  }
}

function tracesUrl(telemetryName: string) {
  const query = `{resource.service.name="${telemetryName}"}`
  const panes = {
    traces: {
      datasource: 'tempo',
      queries: [{ refId: 'A', datasource: { type: 'tempo', uid: 'tempo' }, queryType: 'traceql', query }],
      range: { from: 'now-15m', to: 'now' },
    },
  }
  return `http://localhost:3001/explore?schemaVersion=1&panes=${encodeURIComponent(JSON.stringify(panes))}`
}

function ConnectionList({ edges, topology }: { edges: TopologyEdge[]; topology: Topology }) {
  const name = (id: string) => topology.nodes.find((node) => node.id === id)?.name ?? id
  return (
    <ul className="atlas-connections">
      {edges.map((edge) => (
        <li key={edge.id} className={edge.status}>
          <strong>{name(edge.source)} → {name(edge.target)}</strong>
          <span>{statusText[edge.status]}</span>
          {edge.status !== 'unobserved' && (
            <small>{formatRate(edge.requests_per_minute)} · {formatPercent(edge.error_rate)} errors · p95 {formatMs(edge.p95_ms)}</small>
          )}
        </li>
      ))}
    </ul>
  )
}

function ServiceDetails({ service, topology, onClose }: { service: TopologyNode; topology: Topology; onClose: () => void }) {
  return (
    <>
      <div className="atlas-panel-title">
        <h3>{service.name}</h3>
        <button type="button" onClick={onClose} aria-label="Close service details"><X size={15} /></button>
      </div>
      <p>{service.runtime ?? service.kind}</p>
      <dl className="atlas-stats">
        <div><dt>Health</dt><dd className={service.health}>{service.health}</dd></div>
        <div><dt>Requests</dt><dd>{formatRate(service.requests_per_minute)}</dd></div>
        <div><dt>Errors</dt><dd>{formatPercent(service.error_rate)}</dd></div>
        <div><dt>p95 latency</dt><dd>{formatMs(service.p95_ms)}</dd></div>
      </dl>
      {service.telemetry_name && service.kind !== 'database' && (
        <a className="atlas-link" href={tracesUrl(service.telemetry_name)} target="_blank" rel="noreferrer">View traces in Grafana</a>
      )}
      <h4>Connections</h4>
      <ConnectionList topology={topology} edges={topology.edges.filter((edge) => edge.source === service.id || edge.target === service.id)} />
    </>
  )
}

function DriftSummary({ topology }: { topology: Topology }) {
  const mismatches = topology.edges.filter((edge) => edge.status !== 'confirmed')
  const confirmed = topology.edges.length - mismatches.length
  return (
    <>
      <div className="atlas-panel-title"><h3>Declared vs. live</h3></div>
      <p>{confirmed} of {topology.edges.length} connections are declared and confirmed by recent traffic.</p>
      {mismatches.length > 0 ? <ConnectionList topology={topology} edges={mismatches} /> : <p className="atlas-match">The running system matches its declared architecture.</p>}
      <p className="atlas-hint">Select a service for its health, latency and traces.</p>
    </>
  )
}

export default function Atlas() {
  const [windowMinutes, setWindowMinutes] = useState(2)
  const [onlyMismatches, setOnlyMismatches] = useState(false)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const query = useQuery({
    queryKey: ['topology', windowMinutes],
    queryFn: () => api.topology(windowMinutes),
    refetchInterval: 5_000,
    placeholderData: (previous) => previous,
  })
  const topology = query.data

  // Only recompute positions when the shape changes, not on every metrics refresh.
  const shape = topology ? [...topology.nodes, ...topology.edges].map((item) => item.id).join('|') : ''
  const positions = useMemo(() => (topology ? layout(topology) : new Map<string, { x: number; y: number }>()), [shape])

  if (!topology) {
    return (
      <p className="notice" role="status">
        {query.errorUpdateCount > 0 ? 'The AtlasOps API is not responding. Retrying every few seconds.' : 'Loading the system map…'}
      </p>
    )
  }

  const nodes: ServiceNode[] = topology.nodes.map((service) => ({
    id: service.id,
    type: 'service',
    position: positions.get(service.id) ?? { x: 0, y: 0 },
    width: NODE_WIDTH,
    height: NODE_HEIGHT,
    data: { service, selected: service.id === selectedId, onSelect: setSelectedId },
  }))
  const edges = topology.edges.map((edge) => toFlowEdge(edge, onlyMismatches && edge.status === 'confirmed'))
  const selected = topology.nodes.find((node) => node.id === selectedId)
  const hasTraffic = topology.edges.some((edge) => edge.status !== 'unobserved')

  let notice: string | null = null
  if (query.isError) notice = 'The AtlasOps API stopped responding. This is the last known state.'
  else if (!topology.telemetry_available) notice = 'Live telemetry is unavailable, so only the declared architecture is shown.'
  else if (!hasTraffic) notice = `No traffic in the last ${topology.window_minutes} minutes. Run "make demo" to send some.`

  return (
    <>
      <div className="atlas-toolbar">
        <ul className="atlas-legend">
          {(Object.keys(statusText) as EdgeStatus[]).map((status) => (
            <li key={status} className={status}><i />{statusText[status]}</li>
          ))}
        </ul>
        <label><input type="checkbox" checked={onlyMismatches} onChange={(event) => setOnlyMismatches(event.target.checked)} /> Highlight mismatches</label>
        <label>Window{' '}
          <select value={windowMinutes} onChange={(event) => setWindowMinutes(Number(event.target.value))}>
            {WINDOWS.map((minutes) => <option key={minutes} value={minutes}>{minutes} min</option>)}
          </select>
        </label>
      </div>
      {notice && <p className="notice atlas-notice" role="status">{notice}</p>}
      <div className="atlas">
        <div className="atlas-canvas">
          <ReactFlow
            key={shape}
            nodes={nodes}
            edges={edges}
            nodeTypes={nodeTypes}
            fitView
            fitViewOptions={{ padding: '44px' }}
            minZoom={0.3}
            maxZoom={1.4}
            forceColorMode="dark"
            nodesDraggable={false}
            nodesConnectable={false}
            nodesFocusable={false}
            edgesFocusable={false}
            zoomOnScroll={false}
            preventScrolling={false}
            onPaneClick={() => setSelectedId(null)}
          >
            <Background color="#1c2432" gap={22} />
            <Controls showInteractive={false} position="top-right" orientation="horizontal" />
          </ReactFlow>
        </div>
        <aside className="atlas-panel" aria-label="Map details">
          {selected
            ? <ServiceDetails service={selected} topology={topology} onClose={() => setSelectedId(null)} />
            : <DriftSummary topology={topology} />}
        </aside>
      </div>
    </>
  )
}
