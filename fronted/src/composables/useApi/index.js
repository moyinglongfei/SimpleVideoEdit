import { i18n } from '../../i18n/index.js'
import { readApi } from './read.js'
import { writeApi } from './write.js'

const apiBase = '/api'
const youtubeLoginPath = '/youtube-login'
const scriptItemPath = (host, projectId, itemId) =>
  `/scripts/${host}/${encodeURIComponent(projectId)}/items/${encodeURIComponent(itemId)}`

export function useApi({ signal } = {}) {
  async function request(path, { query, json, errorMessage = i18n.global.t('ui.requestError'), ...init } = {}) {
    const params = new URLSearchParams()
    for (const [key, value] of Object.entries(query ?? {})) {
      if (value != null) params.set(key, value)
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
      const body = await response.json().catch(() => null)
      const detail = body?.detail
      const message = typeof detail === 'string' ? detail : detail?.message
      throw Object.assign(new Error(message ?? errorMessage), { status: response.status })
    }
    return response.status === 204 ? null : response.json()
  }

  return {
    ...readApi(request, { apiBase, scriptItemPath, youtubeLoginPath }),
    ...writeApi(request, { scriptItemPath, youtubeLoginPath }),
  }
}
