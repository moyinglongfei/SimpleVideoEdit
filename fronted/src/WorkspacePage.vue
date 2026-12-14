<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import OperationTable from './OperationTable.vue'
import { aeProjectUrl, date, projectUrl } from './catalogFormat.js'

const workspaces = ref(null)
const prProjects = ref([])
const aeProjects = ref([])
const workspaceId = ref(null)
const prProjectId = ref('')
const aeProjectId = ref('')
const saving = ref(false)
const saveError = ref('')
const connectionError = ref(false)
const operations = ref(null)
const historyError = ref(false)
const older = ref(null)
const hasMore = ref(true)
const loadingOlder = ref(false)
const olderError = ref(false)
const downloadLogins = ref([])
const loginBusy = ref({})
const loginErrors = ref({})
const youtubeLogin = ref(null)
const youtubeBusy = ref(false)
const youtubeError = ref('')
const youtubeStatuses = {
  opening: '正在打开系统 Chrome 隐身窗口…',
  awaiting_confirmation: '请在 Chrome 隐身窗口手动登录 Google，回到 YouTube 并看到头像后，在这里确认。',
  saving: '正在关闭临时浏览器并加密保存…',
  retrying_download: '登录已保存，正在重试下载…',
  completed: 'YouTube 登录已加密保存。',
  failed: 'YouTube 登录未完成。',
  cancelling: '正在关闭临时浏览器…',
  cancelled: '已取消登录。',
}
const loginStatuses = {
  awaiting_cookies: '等待提交 Cookie', downloading: '正在下载',
  completed: '下载完成', failed: '下载失败', cancelled: '已取消',
}
const pageSize = 30
const controller = new AbortController()
let refreshTimer
let workspaceGeneration = 0
let youtubeGeneration = 0

const workspace = computed(() => workspaces.value?.find((row) => row.is_current))
const activePR = computed(() => prProjects.value.find((project) => project.project_id === workspace.value?.pr_project_id))
const activeAE = computed(() => aeProjects.value.find((project) => project.project_id === workspace.value?.ae_project_id))
const youtubeSession = computed(() => youtubeLogin.value?.session)
const youtubeActive = computed(() => ['opening', 'awaiting_confirmation', 'saving', 'retrying_download', 'cancelling']
  .includes(youtubeSession.value?.status))

const visibleOperations = computed(() => {
  const rows = [...(older.value ?? []), ...(operations.value ?? [])]
  return [...new Map(rows.map((row) => [row.id, row])).values()].sort((a, b) => b.id - a.id)
})

async function readJson(path, options = {}) {
  const response = await fetch(path, { ...options, signal: controller.signal, cache: 'no-store' })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = body?.detail
    throw new Error(typeof detail === 'string' ? detail : detail?.message ?? '请求失败。')
  }
  return response.json()
}

async function refreshWorkspace() {
  const generation = workspaceGeneration
  const loginGeneration = youtubeGeneration
  const [current, prCatalog, aeCatalog, history, logins, youtube] = await Promise.allSettled([
    readJson('/api/workspaces'), readJson('/api/projects'), readJson('/api/ae/projects'), readJson(`/api/operations?limit=${pageSize}`),
    readJson('/api/download-login'), readJson('/api/youtube-login'),
  ])
  if (controller.signal.aborted) return
  connectionError.value = current.status === 'rejected'
  historyError.value = history.status === 'rejected'
  if (current.status === 'fulfilled' && generation === workspaceGeneration) {
    const previous = workspaces.value?.find((row) => row.workspace_id === workspaceId.value)
    workspaces.value = current.value
    if (workspaceId.value === null) {
      chooseWorkspace(workspace.value?.workspace_id ?? '')
    } else if (previous) {
      const updated = current.value.find((row) => row.workspace_id === workspaceId.value)
      if (prProjectId.value === (previous.pr_project_id ?? '')) prProjectId.value = updated?.pr_project_id ?? ''
      if (aeProjectId.value === (previous.ae_project_id ?? '')) aeProjectId.value = updated?.ae_project_id ?? ''
    }
  }
  if (prCatalog.status === 'fulfilled') prProjects.value = prCatalog.value
  if (aeCatalog.status === 'fulfilled') aeProjects.value = aeCatalog.value
  if (logins.status === 'fulfilled') downloadLogins.value = logins.value
  if (youtube.status === 'fulfilled' && loginGeneration === youtubeGeneration && !youtubeBusy.value) {
    youtubeLogin.value = youtube.value
  }
  if (history.status === 'fulfilled') {
    if (older.value) {
      const oldestLiveId = history.value.at(-1)?.id ?? 0
      older.value = visibleOperations.value.filter((row) => row.id < oldestLiveId)
    }
    operations.value = history.value
  }
  refreshTimer = setTimeout(refreshWorkspace, 1500)
}

async function handleYoutubeLogin(action, requestId = null) {
  if (youtubeBusy.value) return
  youtubeBusy.value = true
  youtubeError.value = ''
  youtubeGeneration++
  const endpoint = '/api/youtube-login'
  const sessionId = youtubeSession.value?.session_id
  try {
    if (action === 'forget') {
      youtubeLogin.value = await readJson(endpoint, { method: 'DELETE' })
    } else {
      const path = {
        start: requestId ? `${endpoint}?request_id=${encodeURIComponent(requestId)}` : endpoint,
        confirm: `${endpoint}/${sessionId}/confirm`,
        cancel: `${endpoint}/${sessionId}`,
      }[action]
      const session = await readJson(path, { method: action === 'cancel' ? 'DELETE' : 'POST' })
      youtubeLogin.value = { ...youtubeLogin.value, session }
    }
  } catch (error) {
    if (!controller.signal.aborted) youtubeError.value = error.message
  } finally {
    youtubeGeneration++
    youtubeBusy.value = false
  }
}

async function handleDownloadLogin(request, form = null) {
  const id = request.request_id
  if (loginBusy.value[id]) return
  loginBusy.value[id] = true
  loginErrors.value[id] = ''
  try {
    const options = { method: 'DELETE' }
    if (form !== null) {
      const file = new FormData(form).get('cookies')
      if (!(file instanceof File) || file.size === 0) throw new Error('请选择 cookies.txt。')
      options.method = 'POST'
      options.headers = { 'Content-Type': 'text/plain; charset=utf-8' }
      options.body = file
      form.reset()
    }
    await readJson(`/api/download-login/${encodeURIComponent(id)}`, options)
    downloadLogins.value = await readJson('/api/download-login')
  } catch (error) {
    if (!controller.signal.aborted) loginErrors.value[id] = error.message
  } finally {
    loginBusy.value[id] = false
  }
}

function chooseWorkspace(id) {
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
    const changes = {}
    if (prProjectId.value !== (selected?.pr_project_id ?? '')) changes.pr_project_id = prProjectId.value || null
    if (aeProjectId.value !== (selected?.ae_project_id ?? '')) changes.ae_project_id = aeProjectId.value || null
    const updated = await readJson(id ? `/api/workspaces/${encodeURIComponent(id)}` : '/api/workspaces', {
      method: id ? 'PATCH' : 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(changes),
    })
    workspaceGeneration++
    workspaces.value = [updated, ...(workspaces.value ?? []).filter((row) => row.workspace_id !== updated.workspace_id)
      .map((row) => ({ ...row, is_current: false }))]
    chooseWorkspace(updated.workspace_id)
  } catch (error) {
    if (!controller.signal.aborted) saveError.value = error.message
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
    const page = await readJson(`/api/operations?limit=${pageSize}&before_id=${oldestId}`)
    if (controller.signal.aborted) return
    older.value.push(...page)
    hasMore.value = page.length === pageSize
  } catch {
    if (!controller.signal.aborted) olderError.value = true
  } finally {
    loadingOlder.value = false
  }
}

onMounted(refreshWorkspace)
onUnmounted(() => {
  controller.abort()
  clearTimeout(refreshTimer)
})
</script>

<template>
  <section aria-labelledby="workspace-heading">
    <h1 id="workspace-heading">工作间</h1>
    <p v-if="connectionError">无法连接后端，请确认 FastAPI 已启动。</p>
    <p v-else-if="workspaces === null">正在读取工作间…</p>
    <template v-else>
      <div v-if="workspace" class="current">
        <p>当前工作间 <code>{{ workspace.workspace_id }}</code></p>
        <p>PR 工程 <a v-if="activePR" :href="projectUrl(activePR.project_id)">{{ activePR.name }}</a>
          <code v-else>{{ workspace.pr_project_id ?? '暂未关联' }}</code>
        </p>
        <p>AE 工程 <a v-if="activeAE" :href="aeProjectUrl(activeAE.project_id)">{{ activeAE.project_name }}</a>
          <code v-else>{{ workspace.ae_project_id ?? '暂未关联' }}</code>
        </p>
        <small>创建于 {{ date(workspace.created_at) }} · 更新于 {{ date(workspace.updated_at) }}</small>
      </div>
      <p v-else>暂无工作间。</p>
      <form class="workspace-form" @submit.prevent="applyWorkspace">
        <label>工作间
          <select :value="workspaceId" :disabled="saving" @change="chooseWorkspace($event.target.value)">
            <option value="">新建工作间</option>
            <option v-for="row in workspaces" :key="row.workspace_id" :value="row.workspace_id">
              {{ row.workspace_id }}{{ row.is_current ? '（当前）' : '' }}
            </option>
          </select>
        </label>
        <label>PR 工程
          <select v-model="prProjectId" :disabled="saving">
            <option value="">暂不关联</option>
            <option v-if="prProjectId && !prProjects.some((project) => project.project_id === prProjectId)" :value="prProjectId">
              {{ prProjectId }}
            </option>
            <option v-for="project in prProjects" :key="project.project_id" :value="project.project_id">
              {{ project.name }}
            </option>
          </select>
        </label>
        <label>AE 工程
          <select v-model="aeProjectId" :disabled="saving">
            <option value="">暂不关联</option>
            <option v-if="aeProjectId && !aeProjects.some((project) => project.project_id === aeProjectId)" :value="aeProjectId">
              {{ aeProjectId }}
            </option>
            <option v-for="project in aeProjects" :key="project.project_id" :value="project.project_id">
              {{ project.project_name }}
            </option>
          </select>
        </label>
        <button type="submit" :disabled="saving">{{ workspaceId ? '更新并切换' : '创建工作间' }}</button>
      </form>
      <p v-if="saveError" role="status">{{ saveError }}</p>
    </template>
  </section>
  <section aria-labelledby="download-login-heading">
    <h2 id="download-login-heading">下载登录</h2>
    <article class="download-login">
      <strong>YouTube</strong>
      <span v-if="youtubeLogin?.credential_updated_at">上次保存于 {{ date(youtubeLogin.credential_updated_at) }}</span>
      <p v-if="youtubeSession" role="status">{{ youtubeSession.message || youtubeStatuses[youtubeSession.status] }}</p>
      <p v-if="youtubeError" role="alert">{{ youtubeError }}</p>
      <div class="workspace-form">
        <button v-if="!youtubeActive" type="button" :disabled="youtubeBusy" @click="handleYoutubeLogin('start')">
          {{ youtubeLogin?.credential_updated_at ? '重新登录 YouTube' : '打开 YouTube 登录' }}
        </button>
        <button v-if="youtubeSession?.status === 'awaiting_confirmation'" type="button" :disabled="youtubeBusy"
          @click="handleYoutubeLogin('confirm')">已登录，保存凭据</button>
        <button v-if="['opening', 'awaiting_confirmation'].includes(youtubeSession?.status)" type="button"
          :disabled="youtubeBusy" @click="handleYoutubeLogin('cancel')">取消登录</button>
        <button v-if="youtubeLogin?.credential_updated_at && !youtubeActive" type="button" :disabled="youtubeBusy"
          @click="handleYoutubeLogin('forget')">清除保存的凭据</button>
      </div>
    </article>
    <article v-for="request in downloadLogins" :key="request.request_id" class="download-login">
      <strong>{{ request.site }}</strong>
      <span aria-live="polite">{{ loginStatuses[request.status] }}</span>
      <small>请求 {{ request.request_id.slice(0, 8) }}</small>
      <form v-if="request.status === 'awaiting_cookies'" class="workspace-form"
        @submit.prevent="handleDownloadLogin(request, $event.currentTarget)">
        <button v-if="request.browser_login === 'youtube'" type="button" :disabled="youtubeBusy || youtubeActive"
          @click="handleYoutubeLogin('start', request.request_id)">登录 YouTube 并重试</button>
        <label>该网站的 Netscape cookies.txt
          <input name="cookies" type="file" accept=".txt,text/plain" :disabled="loginBusy[request.request_id]" required>
        </label>
        <button type="submit" :disabled="loginBusy[request.request_id]">提交并重试</button>
        <button type="button" :disabled="loginBusy[request.request_id]" @click="handleDownloadLogin(request)">取消</button>
      </form>
      <p v-if="loginErrors[request.request_id] || request.error" role="status">
        {{ loginErrors[request.request_id] || request.error?.message }}
      </p>
    </article>
  </section>
  <section aria-labelledby="operations-heading">
    <h2 id="operations-heading">操作记录</h2>
    <p v-if="historyError" role="status">暂时无法读取操作记录。</p>
    <p v-else-if="!operations">正在读取操作记录…</p>
    <OperationTable v-if="operations" :operations="visibleOperations" />
    <p v-if="olderError" role="status">暂时无法读取更早的操作。</p>
    <button v-if="hasMore && visibleOperations.length >= pageSize" type="button" :disabled="loadingOlder" @click="loadOlder">
      {{ loadingOlder ? '正在读取…' : '加载更早的记录' }}
    </button>
  </section>
</template>

<style scoped>
.current { padding: 0.8rem 1rem; border: 1px solid #e1e5ea; border-radius: 0.5rem; background: #fff; }
.current p { margin: 0.35rem 0; overflow-wrap: anywhere; }
.current small { color: #586578; }
.workspace-form { display: flex; flex-wrap: wrap; align-items: end; gap: 0.75rem; margin-top: 1rem; }
.workspace-form label { display: grid; gap: 0.3rem; min-width: 0; max-width: 100%; }
select, button { font: inherit; }
.download-login { border: 1px solid #e1e5ea; border-radius: 0.5rem; padding: 0.75rem 1rem; margin-block: 0.5rem; background: #fff; }
.download-login > span { margin-left: 0.75rem; color: #586578; }
.download-login > small { display: block; margin-top: 0.3rem; color: #586578; }
</style>
