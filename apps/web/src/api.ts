export interface Health {
  status: string
  service: string
  version: string
  database: string
  trace_id: string | null
}

export interface SystemSummary {
  project_name: string
  service_count: number
  dependency_count: number
  phase: string
}

export type EdgeStatus = 'confirmed' | 'unobserved' | 'undeclared'

interface TrafficMetrics {
  requests_per_minute: number
  error_rate: number | null
  p95_ms: number | null
}

export interface TopologyNode extends TrafficMetrics {
  id: string
  name: string
  kind: string
  runtime: string | null
  telemetry_name: string | null
  declared: boolean
  health: 'healthy' | 'degraded' | 'failing' | 'unknown'
}

export interface TopologyEdge extends TrafficMetrics {
  id: string
  source: string
  target: string
  protocol: string
  status: EdgeStatus
}

export interface Topology {
  window_minutes: number
  telemetry_available: boolean
  nodes: TopologyNode[]
  edges: TopologyEdge[]
}

async function request<T>(path: string, acceptedStatuses: number[] = []): Promise<T> {
  const response = await fetch(path)
  if (!response.ok && !acceptedStatuses.includes(response.status)) {
    throw new Error(`Request failed with ${response.status}`)
  }
  return response.json() as Promise<T>
}

export const api = {
  // A 503 still carries a health body that says what is wrong.
  health: () => request<Health>('/api/v1/health', [503]),
  system: () => request<SystemSummary>('/api/v1/system'),
  topology: (windowMinutes: number) => request<Topology>(`/api/v1/topology?window_minutes=${windowMinutes}`),
}
