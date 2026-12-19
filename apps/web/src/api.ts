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
  services: () => request<ServiceSummary[]>('/api/v1/services'),
}
