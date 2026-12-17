<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import OperationTable from '../components/OperationTable.vue'
import { useApi } from '../composables/useApi/index'
import { useLifecycle } from '../composables/useLifecycle'
import { aeProjectUrl, date, projectUrl, translatedLabel } from '../utils/catalogFormat'

import type { Ref } from 'vue'
import type { components, paths } from '../composables/useApi/generated'

type Schemas = components['schemas']
type Host = paths['/api/scripts/{project_type}/{project_id}/items/{script_item_id}/layout']['get']['parameters']['path']['project_type']
type HostTimelines = paths['/api/workspace/host-timelines']['get']['responses'][200]['content']['application/json']
type WorkspacePatch = paths['/api/workspaces']['post']['requestBody']['content']['application/json']
  & paths['/api/workspaces/{workspace_id}']['patch']['requestBody']['content']['application/json']
type Operation = Schemas['OperationRecord']
type DownloadLogin = Schemas['DownloadLogin']

const workspaces = ref<Schemas['Workspace'][] | null>(null)
const hostTimelines = ref<HostTimelines | null>(null)
const hostStateError = ref(false)
const prProjects = ref<Schemas['PremiereSummary'][]>([])
const aeProjects = ref<Schemas['AfterEffectsSummary'][]>([])
const workspaceId = ref<string | null>(null)
const prProjectId = ref('')
const aeProjectId = ref('')
const saving = ref(false)
const saveError = ref('')
const connectionError = ref(false)
const operations = ref<Operation[] | null>(null)
const historyError = ref(false)
const older = ref<Operation[] | null>(null)
const hasMore = ref(true)
const loadingOlder = ref(false)
const olderError = ref(false)
const downloadLogins = ref<DownloadLogin[]>([])
const loginBusy = ref<Record<string, boolean>>({})
const loginErrors = ref<Record<string, string>>({})
const youtubeLogin = ref<Schemas['YoutubeLogin'] | null>(null)
const youtubeBusy = ref(false)
const youtubeError = ref('')
const { t } = useI18n()
const pageSize = 30
const controller = new AbortController()
const api = useApi({ signal: controller.signal })
let expiryTimer: ReturnType<typeof setTimeout> | undefined
const generations = new Map<string, number>()
let workspaceGeneration = 0
let youtubeGeneration = 0

const { workspace, setWorkspace, subscribe } = useLifecycle()
const adobeHosts: { id: Host; name: string; link: string; timeline: string }[] = [
  { id: 'pr', name: 'Premiere Pro', link: 'Pymiere Link', timeline: 'ui.sequence' },
  { id: 'ae', name: 'After Effects', link: 'AE Link', timeline: 'ui.activeComposition' },
]
const activePR = computed(() => prProjects.value.find((project) => project.project_id === workspace.value?.pr_project_id))
const activeAE = computed(() => aeProjects.value.find((project) => project.project_id === workspace.value?.ae_project_id))
const youtubeSession = computed(() => youtubeLogin.value?.session)
const youtubeActive = computed(() => ['opening', 'awaiting_confirmation', 'saving', 'retrying_download', 'cancelling']
  .includes(youtubeSession.value?.status ?? ''))

const visibleOperations = computed(() => {
  const rows = [...(older.value ?? []), ...(operations.value ?? [])]
  return [...new Map(rows.map((row) => [row.id, row])).values()].sort((a, b) => b.id - a.id)
})

async function load<T>(key: string, request: () => Promise<T>, apply: (result: T) => void, error?: Ref<boolean>) {
  const generation = (generations.get(key) ?? 0) + 1
  generations.set(key, generation)
  const current = () => !controller.signal.aborted && generations.get(key) === generation
  try {
    const result = await request()
    if (!current()) return
    if (error) error.value = false
    apply(result)
  } catch {
    if (current() && error) error.value = true
  }
}

function connectionStatus(host: { id: Host }) {
  if (hostStateError.value) return 'workspace.hostUnavailable'
  const status = hostTimelines.value?.status?.[host.id]
  if (!status) return 'ui.loading'
  if (!status.running) return 'workspace.hostStopped'
  if (status.bridge_ready === null) return 'workspace.linkChecking'
  return status.bridge_ready ? 'workspace.linkReady' : 'workspace.linkDisconnected'
}

function refreshDownloads() {
  return load('downloads', api.listDownloadLogins, (rows) => {
    downloadLogins.value = rows
    clearTimeout(expiryTimer)
    const expiry = Math.min(...rows.map((row) => row.expires_in ?? Infinity))
    if (Number.isFinite(expiry)) expiryTimer = setTimeout(refreshDownloads, expiry * 1000 + 100)
  })
}

function refreshWorkspace(changed: (key: string) => boolean = () => true) {
  const generation = workspaceGeneration
  const loginGeneration = youtubeGeneration
  if (changed('workspace')) load('workspace', api.listWorkspaces, (rows) => {
    if (generation !== workspaceGeneration) return
    const previous = workspaces.value?.find((row) => row.workspace_id === workspaceId.value)
    workspaces.value = rows
    setWorkspace(rows.find((row) => row.is_current))
    if (workspaceId.value === null) {
      chooseWorkspace(workspace.value?.workspace_id ?? '')
    } else if (previous) {
      const updated = rows.find((row) => row.workspace_id === workspaceId.value)
      if (prProjectId.value === (previous.pr_project_id ?? '')) prProjectId.value = updated?.pr_project_id ?? ''
      if (aeProjectId.value === (previous.ae_project_id ?? '')) aeProjectId.value = updated?.ae_project_id ?? ''
    }
  }, connectionError)
  if (changed('project:pr')) load('pr', () => api.listProjects('pr'), (rows) => { prProjects.value = rows })
  if (changed('project:ae')) load('ae', () => api.listProjects('ae'), (rows) => { aeProjects.value = rows })
  if (changed('host-timelines')) load('host-timelines', api.getHostTimelines, (result) => {
    hostTimelines.value = result
  }, hostStateError)
  if (changed('downloads')) refreshDownloads()
  if (changed('youtube')) load('youtube', api.getYoutubeLogin, (result) => {
    if (loginGeneration === youtubeGeneration && !youtubeBusy.value) youtubeLogin.value = result
  })
  if (changed('operations')) load('operations', () => api.listOperations(pageSize), (rows) => {
    if (older.value) {
      const oldestLiveId = rows.at(-1)?.id ?? 0
      older.value = visibleOperations.value.filter((row) => row.id < oldestLiveId)
    }
    operations.value = rows
  }, historyError)
}

async function handleYoutubeLogin(action: 'start' | 'confirm' | 'cancel' | 'forget', requestId: string | null = null) {
  if (youtubeBusy.value) return
  youtubeBusy.value = true
  youtubeError.value = ''
  youtubeGeneration++
  const sessionId = youtubeSession.value?.session_id
  try {
    if (action === 'forget') {
      youtubeLogin.value = await api.forgetYoutubeLogin()
      return
    }
    const session = action === 'start' ? await api.startYoutubeLogin(requestId)
      : sessionId && await (action === 'confirm' ? api.confirmYoutubeLogin(sessionId) : api.cancelYoutubeLogin(sessionId))
    if (session) youtubeLogin.value = { credential_updated_at: youtubeLogin.value?.credential_updated_at ?? null, session }
  } catch (error) {
    if (!controller.signal.aborted) youtubeError.value = error instanceof Error ? error.message : String(error)
  } finally {
    youtubeGeneration++
    youtubeBusy.value = false
    if (!controller.signal.aborted) refreshWorkspace((key) => key === 'youtube')
  }
}

async function handleDownloadLogin(request: DownloadLogin, form: HTMLFormElement | null = null) {
  const id = request.request_id
  if (loginBusy.value[id]) return
  loginBusy.value[id] = true
  loginErrors.value[id] = ''
  try {
    if (form !== null) {
      const file = new FormData(form).get('cookies')
      if (!(file instanceof File) || file.size === 0) throw new Error(t('ui.cookieRequired'))
      form.reset()
      await api.submitDownloadCookies(id, file)
    } else {
      await api.cancelDownloadLogin(id)
    }
    await refreshDownloads()
  } catch (error) {
    if (!controller.signal.aborted) loginErrors.value[id] = error instanceof Error ? error.message : String(error)
  } finally {
    loginBusy.value[id] = false
  }
}

function chooseWorkspace(id: string) {
  workspaceId.value = id
  const selected = workspaces.value?.find((row) => row.workspace_id === id)
  prProjectId.value = selected?.pr_project_id ?? ''
  aeProjectId.value = selected?.ae_project_id ?? ''
  saveError.value = ''
}

async function applyWorkspace() {
  if (saving.value) return
  saving.value = true
  saveError.value = ''
  workspaceGeneration++
  try {
    const id = workspaceId.value
    const selected = workspaces.value?.find((row) => row.workspace_id === id)
    const changes: WorkspacePatch = {}
    if (prProjectId.value !== (selected?.pr_project_id ?? '')) changes.pr_project_id = prProjectId.value || null
    if (aeProjectId.value !== (selected?.ae_project_id ?? '')) changes.ae_project_id = aeProjectId.value || null
    const updated = await api.saveWorkspace(id, changes)
    setWorkspace(updated)
    workspaceGeneration++
    workspaces.value = [updated, ...(workspaces.value ?? []).filter((row) => row.workspace_id !== updated.workspace_id)
      .map((row) => ({ ...row, is_current: false }))]
    chooseWorkspace(updated.workspace_id)
  } catch (error) {
    if (!controller.signal.aborted) saveError.value = error instanceof Error ? error.message : String(error)
  } finally {
    saving.value = false
  }
}

async function loadOlder() {
  const oldestId = visibleOperations.value.at(-1)?.id
  if (!oldestId || loadingOlder.value) return
  older.value ??= []
  loadingOlder.value = true
  olderError.value = false
  try {
    const page = await api.listOperations(pageSize, oldestId)
    if (controller.signal.aborted) return
    older.value.push(...page)
    hasMore.value = page.length === pageSize
  } catch {
    if (!controller.signal.aborted) olderError.value = true
  } finally {
    loadingOlder.value = false
  }
}

const unsubscribe = subscribe(refreshWorkspace)
onMounted(() => refreshWorkspace())
onUnmounted(() => {
  controller.abort()
  clearTimeout(expiryTimer)
  unsubscribe()
})
</script>

<template>
  <section aria-labelledby="workspace-heading">
    <h1 id="workspace-heading">{{ $t('nav.workspace') }}</h1>
    <div class="host-status">
      <article v-for="host in adobeHosts" :key="host.id" class="current">
        <div class="host-heading">
          <strong>{{ host.name }}</strong>
          <span role="status" class="connection" :class="{ connected: !hostStateError && hostTimelines?.status?.[host.id]?.bridge_ready }">
            {{ $t(connectionStatus(host), { link: host.link }) }}
          </span>
        </div>
        <p v-if="!hostStateError && hostTimelines?.status?.[host.id]?.bridge_ready">
          <small>{{ $t(host.timeline) }}</small>
          <span v-if="hostTimelines[host.id]" :title="hostTimelines[host.id]?.project_path ?? undefined">
            {{ hostTimelines[host.id]?.name || hostTimelines[host.id]?.id }}
          </span>
          <span v-else>{{ $t('workspace.noLiveTimeline') }}</span>
        </p>
      </article>
    </div>
    <p v-if="connectionError">{{ $t('ui.workspaceOffline') }}</p>
    <p v-else-if="workspaces === null">{{ $t('ui.workspaceLoading') }}</p>
    <template v-else>
      <div v-if="workspace" class="current">
        <p>{{ $t('ui.activeWorkspace') }} <code>{{ workspace.workspace_id }}</code></p>
        <p>{{ $t('ui.prProject') }} <a v-if="activePR" :href="projectUrl(activePR.project_id)">{{ activePR.name }}</a>
          <code v-else>{{ workspace.pr_project_id ?? $t('ui.notLinked') }}</code>
          <span v-if="workspace.pr_sequence_id != null"> · {{ $t('workspace.toolTarget') }} <code>{{ workspace.pr_sequence_id }}</code></span>
        </p>
        <p>{{ $t('ui.aeProject') }} <a v-if="activeAE" :href="aeProjectUrl(activeAE.project_id)">{{ activeAE.project_name }}</a>
          <code v-else>{{ workspace.ae_project_id ?? $t('ui.notLinked') }}</code>
          <span v-if="workspace.ae_comp_id != null"> · {{ $t('workspace.toolTarget') }} <code>{{ workspace.ae_comp_id }}</code></span>
        </p>
        <small>{{ $t('workspace.createdUpdated', { created: date(workspace.created_at), updated: date(workspace.updated_at) }) }}</small>
      </div>
      <p v-else>{{ $t('ui.noWorkspace') }}</p>
      <form class="workspace-form" @submit.prevent="applyWorkspace">
        <label>{{ $t('nav.workspace') }}
          <select :value="workspaceId" :disabled="saving" @change="chooseWorkspace(($event.target as HTMLSelectElement).value)">
            <option value="">{{ $t('ui.newWorkspace') }}</option>
            <option v-for="row in workspaces" :key="row.workspace_id" :value="row.workspace_id">
              {{ row.workspace_id }}{{ row.is_current ? $t('ui.currentSuffix') : '' }}
            </option>
          </select>
        </label>
        <label>{{ $t('ui.prProject') }}
          <select v-model="prProjectId" :disabled="saving">
            <option value="">{{ $t('ui.noLink') }}</option>
            <option v-if="prProjectId && !prProjects.some((project) => project.project_id === prProjectId)" :value="prProjectId">
              {{ prProjectId }}
            </option>
            <option v-for="project in prProjects" :key="project.project_id" :value="project.project_id">
              {{ project.name }}
            </option>
          </select>
        </label>
        <label>{{ $t('ui.aeProject') }}
          <select v-model="aeProjectId" :disabled="saving">
            <option value="">{{ $t('ui.noLink') }}</option>
            <option v-if="aeProjectId && !aeProjects.some((project) => project.project_id === aeProjectId)" :value="aeProjectId">
              {{ aeProjectId }}
            </option>
            <option v-for="project in aeProjects" :key="project.project_id" :value="project.project_id">
              {{ project.project_name }}
            </option>
          </select>
        </label>
        <button type="submit" :disabled="saving">{{ $t(workspaceId ? 'ui.updateAndSwitch' : 'ui.createWorkspace') }}</button>
      </form>
      <p v-if="saveError" role="status">{{ saveError }}</p>
    </template>
  </section>
  <section aria-labelledby="download-login-heading">
    <h2 id="download-login-heading">{{ $t('ui.downloadLogin') }}</h2>
    <article class="download-login">
      <strong>YouTube</strong>
      <span v-if="youtubeLogin?.credential_updated_at">{{ $t('workspace.credentialSaved', { date: date(youtubeLogin.credential_updated_at) }) }}</span>
      <p v-if="youtubeSession" role="status">{{ youtubeSession.message || translatedLabel('youtube', youtubeSession.status) }}</p>
      <p v-if="youtubeError" role="alert">{{ youtubeError }}</p>
      <div class="workspace-form">
        <button v-if="!youtubeActive" type="button" :disabled="youtubeBusy" @click="handleYoutubeLogin('start')">
          {{ $t(youtubeLogin?.credential_updated_at ? 'ui.youtubeRelogin' : 'ui.youtubeOpen') }}
        </button>
        <button v-if="youtubeSession?.status === 'awaiting_confirmation'" type="button" :disabled="youtubeBusy"
          @click="handleYoutubeLogin('confirm')">{{ $t('ui.youtubeConfirm') }}</button>
        <button v-if="['opening', 'awaiting_confirmation'].includes(youtubeSession?.status ?? '')" type="button"
          :disabled="youtubeBusy" @click="handleYoutubeLogin('cancel')">{{ $t('ui.youtubeCancel') }}</button>
        <button v-if="youtubeLogin?.credential_updated_at && !youtubeActive" type="button" :disabled="youtubeBusy"
          @click="handleYoutubeLogin('forget')">{{ $t('ui.youtubeForget') }}</button>
      </div>
    </article>
    <article v-for="request in downloadLogins" :key="request.request_id" class="download-login">
      <strong>{{ request.site }}</strong>
      <span aria-live="polite">{{ translatedLabel('download', request.status) }}</span>
      <small>{{ $t('workspace.request', { id: request.request_id.slice(0, 8) }) }}</small>
      <form v-if="request.status === 'awaiting_cookies'" class="workspace-form"
        @submit.prevent="handleDownloadLogin(request, $event.currentTarget as HTMLFormElement)">
        <button v-if="request.browser_login === 'youtube'" type="button" :disabled="youtubeBusy || youtubeActive"
          @click="handleYoutubeLogin('start', request.request_id)">{{ $t('ui.youtubeRetry') }}</button>
        <label>{{ $t('ui.cookieFile') }}
          <input name="cookies" type="file" accept=".txt,text/plain" :disabled="loginBusy[request.request_id]" required>
        </label>
        <button type="submit" :disabled="loginBusy[request.request_id]">{{ $t('ui.submitRetry') }}</button>
        <button type="button" :disabled="loginBusy[request.request_id]" @click="handleDownloadLogin(request)">{{ $t('ui.cancel') }}</button>
      </form>
      <p v-if="loginErrors[request.request_id] || request.error" role="status">
        {{ loginErrors[request.request_id] || request.error?.message }}
      </p>
    </article>
  </section>
  <section aria-labelledby="operations-heading">
    <h2 id="operations-heading">{{ $t('ui.operations') }}</h2>
    <p v-if="historyError" role="status">{{ $t('ui.historyError') }}</p>
    <p v-else-if="!operations">{{ $t('ui.historyLoading') }}</p>
    <OperationTable v-if="operations" :operations="visibleOperations" />
    <p v-if="olderError" role="status">{{ $t('ui.olderError') }}</p>
    <button v-if="hasMore && visibleOperations.length >= pageSize" type="button" :disabled="loadingOlder" @click="loadOlder">
      {{ $t(loadingOlder ? 'ui.loading' : 'ui.loadOlder') }}
    </button>
  </section>
</template>

<style scoped>
.current { padding: 0.8rem 1rem; border: 1px solid #e1e5ea; border-radius: 0.5rem; background: #fff; }
.current p { margin: 0.35rem 0; overflow-wrap: anywhere; }
.current small { color: #586578; }
.host-status { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 17rem), 1fr)); gap: 0.75rem; margin-block: 1rem; }
.host-heading { display: flex; flex-wrap: wrap; align-items: center; gap: 0.35rem 0.75rem; justify-content: space-between; }
.host-status small { display: inline-block; margin-inline-end: 0.5rem; }
.connection { padding: 0.15rem 0.5rem; border-radius: 0.3rem; background: #eef2f7; color: #465366; font-size: 0.85rem; }
.connection.connected { background: #e5f4ec; color: #176047; }
.workspace-form { display: flex; flex-wrap: wrap; align-items: end; gap: 0.75rem; margin-top: 1rem; }
.workspace-form label { display: grid; gap: 0.3rem; min-width: 0; max-width: 100%; }
select, button { font: inherit; }
.download-login { border: 1px solid #e1e5ea; border-radius: 0.5rem; padding: 0.75rem 1rem; margin-block: 0.5rem; background: #fff; }
.download-login > span { margin-left: 0.75rem; color: #586578; }
.download-login > small { display: block; margin-top: 0.3rem; color: #586578; }
</style>
