export const API_BASE = '/api/v1'

export async function api<T>(path: string, options: RequestInit = {}, token?: string): Promise<T> {
  const headers = new Headers(options.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (!(options.body instanceof FormData) && !(options.body instanceof URLSearchParams) && options.body) {
    headers.set('Content-Type', 'application/json')
  }

  const response = await fetch(`${API_BASE}${path}`, { ...options, headers })
  if (!response.ok) {
    let message = `Request failed (${response.status})`
    try {
      const body = await response.json()
      message = body.detail || body.message || message
    } catch {
      // Keep the status-based fallback.
    }
    throw new Error(typeof message === 'string' ? message : JSON.stringify(message))
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export interface ProfileDraft {
  full_name: string | null
  email: string | null
  phone: string | null
  location: string | null
  professional_summary: string | null
  skills: string[]
  education: string[]
  work_experience: string[]
  projects: string[]
  certifications: string[]
}

export interface ProfileResponse {
  data: Record<string, unknown>
  confirmed: boolean
  source_filename: string | null
}

export interface JobSource {
  id: string
  provider: 'greenhouse' | 'lever'
  board_token: string
  company_name: string
  region: 'global' | 'eu'
  enabled: boolean
}

export interface Job {
  id: string
  provider: string
  source_job_id: string
  company_name: string
  title: string
  location: string | null
  employment_type: string | null
  salary_min: number | null
  salary_max: number | null
  salary_currency: string | null
  description: string | null
  job_url: string
  application_url: string | null
  published_at: string | null
  first_seen_at: string
}

export interface JobSearchResponse {
  scanned: number
  matched: number
  source_errors: Array<{ company_name: string; provider: string; message: string }>
  jobs: Job[]
}
