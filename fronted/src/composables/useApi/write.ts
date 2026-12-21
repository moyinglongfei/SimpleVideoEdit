import { i18n } from '../../i18n/index'

import type { components, paths } from './generated'
import type { ApiPaths, Request } from './index'

type CreateWorkspace = paths['/api/workspaces']['post']
type UpdateWorkspace = paths['/api/workspaces/{workspace_id}']['patch']
type LayoutRoute = paths['/api/scripts/{project_type}/{project_id}/items/{script_item_id}/layout']
type LayoutHistory = paths['/api/scripts/{project_type}/{project_id}/items/{script_item_id}/layout/{action}']['post']
type EditScriptItem = paths['/api/scripts/{project_type}/{project_id}/items/{script_item_id}']['patch']
type CreateScript = paths['/api/scripts/{project_type}/{project_id}']['post']
type AddScriptItem = paths['/api/scripts/{project_type}/{project_id}/chapters/{chapter_id}/items']['post']
type Host = LayoutRoute['get']['parameters']['path']['project_type']
type HistoryAction = LayoutHistory['parameters']['path']['action']
type WorkspacePatch = CreateWorkspace['requestBody']['content']['application/json']
  & UpdateWorkspace['requestBody']['content']['application/json']
type CreatedWorkspace = CreateWorkspace['responses'][201]['content']['application/json']
type UpdatedWorkspace = UpdateWorkspace['responses'][200]['content']['application/json']
type LayoutSave = LayoutRoute['put']['requestBody']['content']['application/json']
type SavedLayout = LayoutRoute['put']['responses'][200]['content']['application/json']
type LayoutRestore = LayoutHistory['requestBody']['content']['application/json']
type RestoredLayout = LayoutHistory['responses'][200]['content']['application/json']
type ScriptItemPatch = EditScriptItem['requestBody']['content']['application/json']
type EditedScript = EditScriptItem['responses'][200]['content']['application/json']
type AcceptedCookies = paths['/api/download-login/{request_id}']['post']['responses'][202]['content']['application/json']
type CancelledDownload = paths['/api/download-login/{request_id}']['delete']['responses'][200]['content']['application/json']
type YoutubeSession = components['schemas']['YoutubeSession']

export function writeApi(request: Request, { projectScriptPath, scriptItemPath, youtubeLoginPath }:
  Omit<ApiPaths, 'apiBase'> & { projectScriptPath: (host: Host, projectId: string) => string }) {
  return {
    saveWorkspace: (id: string | null, json: WorkspacePatch) => id
      ? request<UpdatedWorkspace>(`/workspaces/${encodeURIComponent(id)}`, { method: 'PATCH', json })
      : request<CreatedWorkspace>('/workspaces', { method: 'POST', json }),
    savePreference: (id: string, json: components['schemas']['PreferenceDraft']) => id
      ? request<components['schemas']['Preference']>(`/preferences/${encodeURIComponent(id)}`, { method: 'PUT', json })
      : request<components['schemas']['Preference']>('/preferences', { method: 'POST', json }),
    activatePreference: (id: string) => request<components['schemas']['Preference']>(`/preferences/${encodeURIComponent(id)}/activate`, { method: 'POST' }),
    savePrompt: (id: string, json: components['schemas']['PromptEntryDraft']) => request<components['schemas']['PromptEntry']>(
      id ? `/preferences/prompts/${encodeURIComponent(id)}` : '/preferences/prompts', { method: id ? 'PUT' : 'POST', json }),
    savePromptPreset: (id: string, json: components['schemas']['PromptPresetDraft']) => request<components['schemas']['PromptPreset']>(
      id ? `/preferences/prompt-presets/${encodeURIComponent(id)}` : '/preferences/prompt-presets', { method: id ? 'PUT' : 'POST', json }),

    patchScriptItem: (host: Host, projectId: string, itemId: string, json: ScriptItemPatch) => request<EditedScript>(
      scriptItemPath(host, projectId, itemId),
      { method: 'PATCH', json, errorMessage: i18n.global.t('ui.scriptValidation') },
    ),
    createScript: (host: Host, projectId: string, json: CreateScript['requestBody']['content']['application/json']) =>
      request<CreateScript['responses'][201]['content']['application/json']>(projectScriptPath(host, projectId), { method: 'POST', json }),
    appendScriptItem: (host: Host, projectId: string, chapterId: string, json: AddScriptItem['requestBody']['content']['application/json']) =>
      request<EditedScript>(`${projectScriptPath(host, projectId)}/chapters/${encodeURIComponent(chapterId)}/items`, { method: 'POST', json }),
    saveScriptItemLayout: (host: Host, projectId: string, itemId: string, json: LayoutSave) => request<SavedLayout>(`${scriptItemPath(host, projectId, itemId)}/layout`, { method: 'PUT', json }),
    restoreScriptItemLayout: (host: Host, projectId: string, itemId: string, action: HistoryAction, json: LayoutRestore) =>
      request<RestoredLayout>(`${scriptItemPath(host, projectId, itemId)}/layout/${action}`, { method: 'POST', json }),

    submitDownloadCookies: (id: string, file: File) => request<AcceptedCookies>(`/download-login/${encodeURIComponent(id)}`, {
      method: 'POST', headers: { 'Content-Type': 'text/plain; charset=utf-8' }, body: file,
    }),
    cancelDownloadLogin: (id: string) => request<CancelledDownload>(`/download-login/${encodeURIComponent(id)}`, { method: 'DELETE' }),

    startYoutubeLogin: (requestId: string | null) => request<YoutubeSession>(youtubeLoginPath, { method: 'POST', query: { request_id: requestId } }),
    confirmYoutubeLogin: (sessionId: string) => request<YoutubeSession>(`${youtubeLoginPath}/${encodeURIComponent(sessionId)}/confirm`, { method: 'POST' }),
    cancelYoutubeLogin: (sessionId: string) => request<YoutubeSession>(`${youtubeLoginPath}/${encodeURIComponent(sessionId)}`, { method: 'DELETE' }),
    forgetYoutubeLogin: () => request<components['schemas']['YoutubeLogin']>(youtubeLoginPath, { method: 'DELETE' }),
  }
}
