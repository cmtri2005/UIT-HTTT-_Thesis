export type Span = [string, string | null]
export type System = 'vilexgraph' | 'hybrid'

export interface Example { lineage_id: string; title: string; group: string; dates: string[]; question: string }

export interface Evidence {
  label: number; unit_id: string; provision_id: string | null; kind: string; ordinal: number | null
  text: string; cited: boolean; law_id: string | null; title: string; location: string
  intervals: Span[]; in_force: boolean | null
}

export interface Result {
  question: string; as_of: string; system: System; source: 'live' | 'saved'
  state: 'in_force' | 'expired' | 'abstained' | 'no_answer'
  answer: string; message: string; evidence: Evidence[]
  gold?: { answerable: boolean; answer: string | null }
  verification: { action: string; checked: number; invalid: string[] } | null
}

export interface Provision {
  provision_id: string; law_id: string | null; title: string; location: string
  versions: { ordinal: number; text: string; local: [string, string | null]; effective: Span[]
              ended_by: 'document' | 'ancestor' | null }[]
  events: { actor_number: string; operation: string; effective_on: string | null }[]
}

export interface Health { ready: boolean; error: string | null; model: string }

async function call<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(url, init)
  } catch {
    throw Error('Không kết nối được với máy chủ. Hãy kiểm tra backend đã chạy chưa.')
  }
  const body = await response.json().catch(() => null)
  if (!response.ok)
    throw Error(typeof body?.detail === 'string' ? body.detail : 'Yêu cầu không hợp lệ. Hãy kiểm tra câu hỏi và ngày.')
  return body
}

export const api = {
  health: () => call<Health>('/api/health'),
  examples: () => call<Example[]>('/api/examples'),
  saved: (lineage_id: string, as_of: string, system: System) =>
    call<Result>(`/api/saved?${new URLSearchParams({ lineage_id, as_of, system })}`),
  ask: (question: string, as_of: string) =>
    call<Result>('/api/ask', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question, as_of }),
    }),
  provision: (id: string) => call<Provision>(`/api/provisions/${encodeURIComponent(id)}`),
}

export const day = (iso: string | null) => (iso ? iso.split('-').reverse().join('/') : '')
export const span = ([from, to]: Span) => (to ? `từ ${day(from)} đến trước ${day(to)}` : `từ ${day(from)}`)
