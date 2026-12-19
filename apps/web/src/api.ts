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

export interface ServiceSummary {
  id: string
  project_id: string
  name: string
  kind: string
  runtime: string | null
  health_status: string
  endpoint: string | null
  created_at: string
}

async function request<T>(path: string): Promise<T> {
  const response = await fetch(path)
  if (!response.ok) {
    throw new Error(`Request failed with ${response.status}`)
  }
  return response.json() as Promise<T>
}

export const api = {
  health: () => request<Health>('/api/v1/health'),
  system: () => request<SystemSummary>('/api/v1/system'),
  services: () => request<ServiceSummary[]>('/api/v1/services'),
}
