import type { components, paths } from './generated'
import type { ApiPaths, Request, RequestOptions } from './index'

type Schemas = components['schemas']
type LayoutRead = paths['/api/scripts/{project_type}/{project_id}/items/{script_item_id}/layout']['get']
type Host = LayoutRead['parameters']['path']['project_type']
type LayoutResponse = LayoutRead['responses'][200]['content']['application/json']
type CurrentWorkspace = paths['/api/workspace']['get']['responses'][200]['content']['application/json']
type WorkspaceList = paths['/api/workspaces']['get']['responses'][200]['content']['application/json']
type HostTimelines = paths['/api/workspace/host-timelines']['get']['responses'][200]['content']['application/json']
type Effect = Schemas['PremiereEffect'] | Schemas['AfterEffectsEffect']

const projectPath = (host: Host) => host === 'ae' ? '/ae/projects' : '/projects'

export function readApi(request: Request, { apiBase, scriptItemPath, youtubeLoginPath }: ApiPaths) {
  return {
    getWorkspace: (options?: RequestOptions) => request<CurrentWorkspace>('/workspace', options),
    getHostTimelines: () => request<HostTimelines>('/workspace/host-timelines'),
    listWorkspaces: () => request<WorkspaceList>('/workspaces'),
    listPreferences: () => request<Schemas['Preference'][]>('/preferences'),
    listLocalFonts: () => request<string[]>('/preferences/fonts'),
    listPrompts: () => request<Schemas['PromptEntry'][]>('/preferences/prompts'),
    listPromptPresets: () => request<Schemas['PromptPreset'][]>('/preferences/prompt-presets'),

    listProjects: <T extends Host>(host: T, options?: RequestOptions) =>
      request<{ pr: Schemas['PremiereSummary']; ae: Schemas['AfterEffectsSummary'] }[T][]>(projectPath(host), options),
    async getProject(host: Host, id: string, options?: RequestOptions) {
      try {
        return await request<Schemas['PremiereDetails'] | Schemas['AfterEffectsDetails']>(`${projectPath(host)}/${encodeURIComponent(id)}`, options)
      } catch (error) {
        if (error instanceof Error && 'status' in error && error.status === 404) return null
        throw error
      }
    },
    getProjectChanges: (host: Host, id: string, afterVersion: number, options?: RequestOptions) => request<Schemas['ProjectChanges']>(`${projectPath(host)}/${encodeURIComponent(id)}/changes`, {
      ...options, query: { after_version: afterVersion },
    }),
    listEffects: (host: Host, options?: RequestOptions) => request<Effect[]>(host === 'ae' ? '/ae/effects' : '/effects', options),
    listOperations: (limit: number, beforeId?: number) => request<Schemas['OperationRecord'][]>('/operations', { query: { limit, before_id: beforeId } }),
    getScriptItemLayout: (host: Host, projectId: string, itemId: string, options?: RequestOptions) => request<LayoutResponse>(`${scriptItemPath(host, projectId, itemId)}/layout`, options),
    watchResources(onChange: (keys: string[]) => void) {
      const events = new EventSource(`${apiBase}/events`)
      events.addEventListener('resources', ({ data }) => {
        const keys: unknown = JSON.parse(data)
        if (Array.isArray(keys) && keys.every((key) => typeof key === 'string')) onChange(keys)
      })
      return () => events.close()
    },

    listDownloadLogins: () => request<Schemas['DownloadLogin'][]>('/download-login'),
    getYoutubeLogin: () => request<Schemas['YoutubeLogin']>(youtubeLoginPath),
  }
}
