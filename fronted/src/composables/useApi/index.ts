import { i18n } from '../../i18n/index'
import { readApi } from './read'
import { writeApi } from './write'
import type { components, paths } from './generated'

type Host = paths['/api/scripts/{project_type}/{project_id}/items/{script_item_id}/layout']['get']['parameters']['path']['project_type']

const apiBase = '/api'
const youtubeLoginPath = '/youtube-login'
const projectScriptPath = (host: Host, projectId: string) => `/scripts/${host}/${encodeURIComponent(projectId)}`
const scriptItemPath = (host: Host, projectId: string, itemId: string) =>
  `${projectScriptPath(host, projectId)}/items/${encodeURIComponent(itemId)}`

export interface RequestOptions extends RequestInit {
  query?: Record<string, string | number | null | undefined>
  json?: unknown
  errorMessage?: string
}

export type Request = <T = unknown>(path: string, options?: RequestOptions) => Promise<T>
export interface ApiPaths {
  apiBase: string
  scriptItemPath: typeof scriptItemPath
  youtubeLoginPath: string
}

export function useApi({ signal }: { signal?: AbortSignal } = {}) {
  async function request<T>(path: string, { query, json, errorMessage = i18n.global.t('ui.requestError'), ...init }: RequestOptions = {}): Promise<T> {
    const params = new URLSearchParams()
    for (const [key, value] of Object.entries(query ?? {})) {
      if (value != null) params.set(key, String(value))
    }
    const search = params.size ? `?${params}` : ''
    if (json !== undefined) {
      const headers = new Headers(init.headers)
      headers.set('Content-Type', 'application/json')
      init.headers = headers
      init.body = JSON.stringify(json)
    }
    const response = await fetch(`${apiBase}${path}${search}`, { cache: 'no-store', signal, ...init })
    if (!response.ok) {
      const body: components['schemas']['ApiError'] | null = await response.json().catch(() => null)
      const detail = body?.detail
      const message = typeof detail === 'string' ? detail
        : detail && typeof detail === 'object' && 'message' in detail ? detail.message : undefined
      throw Object.assign(new Error(message ?? errorMessage), { status: response.status })
    }
    return (response.status === 204 ? null : await response.json()) as T
  }

  return {
    ...readApi(request, { apiBase, scriptItemPath, youtubeLoginPath }),
    ...writeApi(request, { projectScriptPath, scriptItemPath, youtubeLoginPath }),
  }
}
