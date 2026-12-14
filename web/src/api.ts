import { QueryClient } from '@tanstack/react-query'

export const base = import.meta.env.BASE_URL
export const endpoint = base + 'api'
export const authEvent = 'moki:unauthorized'
export const client = new QueryClient({
  defaultOptions: {
    queries: {
      gcTime: 0, staleTime: 0, retry: false, networkMode: 'always',
      refetchOnWindowFocus: 'always', refetchOnReconnect: 'always',
    },
    mutations: { retry: false, networkMode: 'always' },
  },
})

export function message(error: unknown) {
  return error instanceof Error ? error.message : 'Não foi possível concluir. Tente de novo.'
}

export class ApiError extends Error {
  readonly status: number
  constructor(status: number, description: string) {
    super(description)
    this.status = status
  }
}

type Request = { method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'; body?: unknown; signal?: AbortSignal }

export async function request<T = void>(path: string, options: Request = {}): Promise<T> {
  const { method = 'GET', body, signal } = options
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (method !== 'GET') headers['X-Moki'] = '1'
  const data = body instanceof FormData ? body : JSON.stringify(body)
  if (typeof data === 'string') headers['Content-Type'] = 'application/json'
  const timer = AbortSignal.timeout(path.endsWith('/messages') ? 195_000 : method === 'GET' ? 20_000 : 60_000)
  let response: Response
  try {
    response = await fetch(endpoint + path, {
      // WebKit e Firefox enviam Origin nula em POST same-origin com no-referrer.
      // Referência permitida apenas para a própria API, sem mudar a regra dos links externos.
      headers, body: data, method, mode: 'same-origin', credentials: 'same-origin', referrerPolicy: 'same-origin',
      cache: 'no-store', redirect: 'error', signal: signal ? AbortSignal.any([signal, timer]) : timer,
    })
  } catch {
    throw new Error(timer.aborted
      ? 'O servidor demorou a responder. Confira a atividade antes de tentar de novo.'
      : 'Não consegui acessar o Moki. Confira se o servidor local está em execução.')
  }
  if (response.status === 401) {
    window.dispatchEvent(new Event(authEvent))
    throw new Error('Sessão encerrada. Reabra o Moki pelo início local.')
  }
  const value = response.status === 204 ? null : await response.json().catch(() => undefined)
  if (!response.ok) {
    const detail = typeof value?.detail === 'string' && value.detail.trim() ? value.detail.slice(0, 500) : null
    throw new ApiError(response.status, detail || (response.status === 422
      ? 'Confira os campos e limites do formulário.'
      : 'Não foi possível concluir o pedido (' + response.status + ').'))
  }
  if (value === undefined && method === 'GET') throw new Error('Resposta inesperada do servidor local.')
  return value as T
}

export function post<T = void>(path: string, body: unknown = {}) {
  return request<T>(path, { method: 'POST', body })
}

export function refresh() {
  return client.invalidateQueries({ queryKey: ['moki'] })
}

export function projectPath(id: string) {
  return '/projects/' + encodeURIComponent(id)
}

/** O fragmento não sai do navegador como parte da URL. Remover antes da primeira consulta. */
export function exchangeToken() {
  if (!location.hash.startsWith('#token=')) return Promise.resolve()
  const token = new URLSearchParams(location.hash.slice(1)).get('token')
  history.replaceState(null, '', location.pathname)
  return post('/session', { token })
}

