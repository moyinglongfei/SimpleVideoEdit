const projectPath = (host) => host === 'ae' ? '/ae/projects' : '/projects'

export function readApi(request, { apiBase, scriptItemPath, youtubeLoginPath }) {
  return {
    getWorkspace: (options) => request('/workspace', options),
    getHostTimelines: () => request('/workspace/host-timelines'),
    listWorkspaces: () => request('/workspaces'),

    listProjects: (host, options) => request(projectPath(host), options),
    async getProject(host, id, options) {
      try {
        return await request(`${projectPath(host)}/${encodeURIComponent(id)}`, options)
      } catch (error) {
        if (error.status === 404) return null
        throw error
      }
    },
    getProjectChanges: (host, id, afterVersion, options) => request(`${projectPath(host)}/${encodeURIComponent(id)}/changes`, {
      ...options, query: { after_version: afterVersion },
    }),
    listEffects: (host, options) => request(host === 'ae' ? '/ae/effects' : '/effects', options),
    listOperations: (limit, beforeId) => request('/operations', { query: { limit, before_id: beforeId } }),
    getScriptItemLayout: (host, projectId, itemId, options) => request(`${scriptItemPath(host, projectId, itemId)}/layout`, options),
    watchResources(onChange) {
      const events = new EventSource(`${apiBase}/events`)
      events.addEventListener('resources', ({ data }) => onChange(JSON.parse(data)))
      return () => events.close()
    },

    listDownloadLogins: () => request('/download-login'),
    getYoutubeLogin: () => request(youtubeLoginPath),
  }
}
