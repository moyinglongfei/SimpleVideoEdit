import { i18n } from '../../i18n/index.js'

export function writeApi(request, { scriptItemPath, youtubeLoginPath }) {
  return {
    saveWorkspace: (id, json) => id
      ? request(`/workspaces/${encodeURIComponent(id)}`, { method: 'PATCH', json })
      : request('/workspaces', { method: 'POST', json }),

    patchScriptItem: (host, projectId, itemId, json) => request(
      scriptItemPath(host, projectId, itemId),
      { method: 'PATCH', json, errorMessage: i18n.global.t('ui.scriptValidation') },
    ),
    saveScriptItemLayout: (host, projectId, itemId, json) => request(`${scriptItemPath(host, projectId, itemId)}/layout`, { method: 'PUT', json }),
    restoreScriptItemLayout: (host, projectId, itemId, action, revision) =>
      request(`${scriptItemPath(host, projectId, itemId)}/layout/${action}`, { method: 'POST', json: { revision } }),

    submitDownloadCookies: (id, file) => request(`/download-login/${encodeURIComponent(id)}`, {
      method: 'POST', headers: { 'Content-Type': 'text/plain; charset=utf-8' }, body: file,
    }),
    cancelDownloadLogin: (id) => request(`/download-login/${encodeURIComponent(id)}`, { method: 'DELETE' }),

    startYoutubeLogin: (requestId) => request(youtubeLoginPath, { method: 'POST', query: { request_id: requestId } }),
    confirmYoutubeLogin: (sessionId) => request(`${youtubeLoginPath}/${encodeURIComponent(sessionId)}/confirm`, { method: 'POST' }),
    cancelYoutubeLogin: (sessionId) => request(`${youtubeLoginPath}/${encodeURIComponent(sessionId)}`, { method: 'DELETE' }),
    forgetYoutubeLogin: () => request(youtubeLoginPath, { method: 'DELETE' }),
  }
}
