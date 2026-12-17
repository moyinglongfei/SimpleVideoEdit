<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import LayoutCanvas from '../components/LayoutCanvas.vue'
import { useApi } from '../composables/useApi/index'
import { useLifecycle } from '../composables/useLifecycle'
import { aeProjectUrl, number, projectUrl } from '../utils/catalogFormat'
import { polygonCenter } from '../utils/layoutGeometry'

import type { components, paths } from '../composables/useApi/generated'
import type { Vertex } from '../utils/layoutGeometry'

type Schemas = components['schemas']
type LayoutRead = paths['/api/scripts/{project_type}/{project_id}/items/{script_item_id}/layout']['get']
type Host = LayoutRead['parameters']['path']['project_type']
type LayoutResponse = LayoutRead['responses'][200]['content']['application/json']
type HistoryAction = paths['/api/scripts/{project_type}/{project_id}/items/{script_item_id}/layout/{action}']['post']['parameters']['path']['action']

interface ProjectChoice { key: string; host: Host; id: string; name: string }
interface CanvasChoice {
  projectId: string
  name: string | null
  width: number
  height: number
  compId: number | null
  sequenceId: string | null
}

const props = defineProps<{ initialHost?: Host; initialProjectId?: string; initialItemId?: string }>()
const { t } = useI18n()
const api = useApi()
const lifecycle = useLifecycle()
const projects = ref<ProjectChoice[]>([])
const projectKey = ref('')
const projectData = ref<Schemas['PremiereDetails'] | Schemas['AfterEffectsDetails'] | null>(null)
const itemId = ref('')
const canvasKey = ref('')
const linkedCanvas = ref<CanvasChoice | null>(null)
const revision = ref<string | null>(null)
const sceneId = ref<string | null>(null)
const historyAvailable = ref<Partial<Record<HistoryAction, boolean>>>({})
const historyActions = ['undo', 'redo'] as const
const regions = ref<(Schemas['LayoutRegion'] & { center: ReturnType<typeof polygonCenter> })[]>([])
const selected = ref<number | null>(null)
const draft = ref<Vertex[] | null>(null)
const dirty = ref(false)
const saving = ref(false)
const reloading = ref(0)
const loadingCatalog = ref(true)
const loadingProject = ref(false)
const loadingItem = ref(false)
const catalogError = ref(false)
const problem = ref('')
const saved = ref(false)
const catalogRequest = new AbortController()

const keyForProject = (host: Host, id: string | null | undefined) => `${host}:${id}`
const keyForCanvas = ({ projectId, compId, sequenceId }: CanvasChoice) => JSON.stringify([projectId, compId ?? null, sequenceId ?? null])
const project = computed(() => projects.value.find((choice) => choice.key === projectKey.value))
const projectLink = computed(() => project.value?.host === 'ae'
  ? aeProjectUrl(project.value.id) : project.value && projectUrl(project.value.id))
const chapters = computed(() => (projectData.value?.scripts ?? []).flatMap((script) =>
  script.chapters.filter((chapter) => chapter.items.length).map((chapter) => ({
    id: chapter.chapter_id, name: `${script.name} / ${chapter.name}`, items: chapter.items,
  }))))
const item = computed(() => chapters.value.flatMap((chapter) => chapter.items)
  .find((entry) => entry.script_item_id === itemId.value))
const canvases = computed(() => {
  const choices: CanvasChoice[] = []
  const currentProject = project.value
  const data = projectData.value
  if (currentProject && data) {
    const rows = 'compositions' in data ? data.compositions : data.sequences
    for (const row of rows) {
      if (row.width == null || row.height == null || row.width <= 0 || row.height <= 0) continue
      choices.push({
        projectId: currentProject.id, name: row.name, width: row.width, height: row.height,
        compId: 'comp_id' in row ? row.comp_id : null, sequenceId: 'sequence_id' in row ? row.sequence_id : null,
      })
    }
  }
  const linked = linkedCanvas.value
  if (linked && !choices.some((entry) => keyForCanvas(entry) === keyForCanvas(linked))) choices.push(linked)
  return choices
})
const canvas = computed(() => canvases.value.find((entry) => keyForCanvas(entry) === canvasKey.value))
const currentRegion = computed(() => selected.value === null ? undefined : regions.value[selected.value])
const canSave = computed(() => dirty.value && !saving.value && revision.value !== null && canvas.value
  && draft.value === null && regions.value.every((region) => region.name.trim()))

function confirmDiscard() {
  return (!dirty.value && draft.value === null) || window.confirm(t('layout.discard'))
}

function changeChoice(event: Event, target: string, next: (value: string) => void) {
  const select = event.target as HTMLSelectElement
  if (!confirmDiscard()) {
    select.value = target
    return
  }
  next(select.value)
}

function warnUnloaded(event: BeforeUnloadEvent) {
  if (!dirty.value && draft.value === null && !saving.value) return
  event.preventDefault()
  event.returnValue = ''
}

const catalogs: Record<Host, ProjectChoice[]> = { pr: [], ae: [] }
const catalogErrors = new Set()
const requests = new Map<string, AbortController>()
let checkAfterSave = false

async function latest<T>(key: string, read: (options: { signal: AbortSignal }) => Promise<T>, apply: (result: T) => void, fail: () => void) {
  requests.get(key)?.abort()
  const controller = new AbortController()
  requests.set(key, controller)
  try {
    const result = await read({ signal: controller.signal })
    if (!controller.signal.aborted) apply(result)
  } catch {
    if (!controller.signal.aborted) fail()
  } finally {
    if (requests.get(key) === controller) requests.delete(key)
  }
}

function refreshCatalog(host: Host) {
  return latest(host, (options) => api.listProjects(host, options), (rows) => {
    catalogs[host] = rows.map((row) => ({
      key: keyForProject(host, row.project_id), host, id: row.project_id,
      name: 'project_name' in row ? row.project_name : row.name,
    }))
    catalogErrors.delete(host)
  }, () => catalogErrors.add(host))
}

function mergeCatalog() {
  catalogError.value = catalogErrors.size > 0
  const available = [...catalogs.pr, ...catalogs.ae]
  const preferred = project.value ?? (props.initialProjectId && props.initialHost ? {
    key: keyForProject(props.initialHost, props.initialProjectId), host: props.initialHost,
    id: props.initialProjectId, name: props.initialProjectId,
  } : null)
  if (preferred && !available.some(({ key }) => key === preferred.key)) available.unshift(preferred)
  projects.value = available
  if (!projectKey.value) {
    const workspace = lifecycle.workspace.value
    projectKey.value = [preferred?.key, keyForProject('ae', workspace?.ae_project_id),
      keyForProject('pr', workspace?.pr_project_id)]
      .find((key) => available.some((choice) => choice.key === key)) ?? available[0]?.key ?? ''
  }
}

onMounted(async () => {
  window.addEventListener('beforeunload', warnUnloaded)
  await Promise.allSettled([refreshCatalog('pr'), refreshCatalog('ae'), lifecycle.ready()])
  if (catalogRequest.signal.aborted) return
  mergeCatalog()
  loadingCatalog.value = false
})

function readProject() {
  if (!project.value) return
  const { host, id } = project.value
  latest('project', (options) => api.getProject(host, id, options), (data) => {
    loadingProject.value = false
    if (!data) {
      problem.value = 'layout.projectError'
      return
    }
    projectData.value = data
    if (problem.value === 'layout.projectError') problem.value = ''
    if (item.value || dirty.value || draft.value !== null || saving.value) return
    const items = chapters.value.flatMap((chapter) => chapter.items)
    const initial = id === props.initialProjectId && host === props.initialHost
      ? items.find((entry) => entry.script_item_id === props.initialItemId) : null
    itemId.value = (initial ?? items[0])?.script_item_id ?? ''
  }, () => {
    loadingProject.value = false
    problem.value = 'layout.projectError'
  })
}

function checkLayout() {
  if (saving.value) {
    checkAfterSave = true
    return
  }
  if (!project.value) return
  const { host, id } = project.value
  const selectedId = itemId.value
  if (!selectedId) return
  latest('layout', (options) => api.getScriptItemLayout(host, id, selectedId, options), (result) => {
    loadingItem.value = false
    if (result.revision === revision.value) {
      historyAvailable.value = { undo: result.can_undo, redo: result.can_redo }
      if (problem.value === 'layout.loadError') problem.value = ''
      return
    }
    if (dirty.value || draft.value !== null || saving.value) {
      problem.value = 'layout.conflict'
      return
    }
    applyLayout(result)
    selected.value = null
    saved.value = false
    problem.value = ''
  }, () => {
    loadingItem.value = false
    problem.value = 'layout.loadError'
  })
}

const unsubscribe = lifecycle.subscribe((changed) => {
  const hosts = (['pr', 'ae'] as const).filter((host) => changed('project:' + host))
  if (hosts.length) Promise.all(hosts.map(refreshCatalog)).then(() => {
    if (!catalogRequest.signal.aborted && !loadingCatalog.value) mergeCatalog()
  })
  if (!project.value) return
  const { host, id } = project.value
  const scope = host + ':' + id
  const refreshProject = changed('project:' + scope) || changed('scripts:' + scope)
  if (refreshProject) readProject()
  const linked = linkedCanvas.value
  const canvasChanged = linked && changed('project:' + (linked.compId != null ? 'ae:' : 'pr:') + linked.projectId)
  if (refreshProject || canvasChanged || (changed('layout') && (loadingItem.value || (sceneId.value && changed('layout:' + sceneId.value))))) checkLayout()
})

onUnmounted(() => {
  unsubscribe()
  for (const controller of requests.values()) controller.abort()
  catalogRequest.abort()
  window.removeEventListener('beforeunload', warnUnloaded)
})

watch(projectKey, () => {
  requests.get('project')?.abort()
  itemId.value = ''
  projectData.value = null
  problem.value = ''
  loadingProject.value = Boolean(project.value)
  if (project.value) readProject()
})

function applyLayout({ scene_layout: scene, revision: currentRevision, can_undo, can_redo }: LayoutResponse) {
  sceneId.value = scene?.scene_layout_id ?? null
  historyAvailable.value = { undo: can_undo, redo: can_redo }
  linkedCanvas.value = scene?.width != null && scene.height != null && scene.width > 0 && scene.height > 0 ? {
    projectId: scene.project_id, width: scene.width, height: scene.height,
    compId: scene.comp_id ?? null, sequenceId: scene.sequence_id ?? null,
    name: `${scene.comp_id != null ? 'AE' : 'PR'} · ${scene.comp_id ?? scene.sequence_id}`,
  } : null
  const active = lifecycle.workspace.value
  const target = linkedCanvas.value ?? canvases.value.find((entry) =>
    entry.compId != null ? entry.projectId === active?.ae_project_id && entry.compId === active?.ae_comp_id
      : entry.projectId === active?.pr_project_id && entry.sequenceId === active?.pr_sequence_id) ?? canvases.value[0]
  canvasKey.value = target ? keyForCanvas(target) : ''
  regions.value = (scene?.layouts ?? []).map(({ layout_id, name, vertices, center_x, center_y }) => ({
    layout_id, name, vertices, center: center_x != null && center_y != null
      ? { x: center_x, y: center_y } : polygonCenter(vertices),
  }))
  revision.value = currentRevision
  if (selected.value !== null && selected.value >= regions.value.length) selected.value = null
  dirty.value = false
}

watch([itemId, reloading], ([id]) => {
  requests.get('layout')?.abort()
  loadingItem.value = Boolean(id)
  sceneId.value = null
  revision.value = null
  historyAvailable.value = {}
  regions.value = []
  canvasKey.value = ''
  linkedCanvas.value = null
  selected.value = null
  draft.value = null
  dirty.value = false
  saved.value = false
  if (!id || !project.value) return
  problem.value = ''
  checkLayout()
})

function markDirty() {
  dirty.value = true
  saved.value = false
}

function changeCanvas(key: string) {
  const previous = canvas.value
  canvasKey.value = key
  if (previous && canvas.value) {
    const { width, height } = canvas.value
    regions.value = regions.value.map((region) => {
      const vertices = region.vertices.map<Vertex>(([x, y]) => [
        Math.round(x * width / previous.width * 100) / 100,
        Math.round(y * height / previous.height * 100) / 100,
      ])
      return { ...region, vertices, center: polygonCenter(vertices) }
    })
  }
  draft.value = null
  markDirty()
}

function addRegion(vertices: Vertex[]) {
  const names = new Set(regions.value.map((region) => region.name))
  let index = 1
  while (names.has(t('layout.defaultRegion', { index }))) index++
  regions.value.push({ name: t('layout.defaultRegion', { index }), vertices, center: polygonCenter(vertices) })
  selected.value = regions.value.length - 1
  draft.value = null
  markDirty()
}

function addRectangle() {
  if (!canvas.value) return
  const { width, height } = canvas.value
  const [left, right, top, bottom] = [width * 0.3, width * 0.7, height * 0.3, height * 0.7].map(Math.round)
  addRegion([[left, top], [right, top], [right, bottom], [left, bottom]])
}

function changeRegion(index: number, vertices: Vertex[]) {
  Object.assign(regions.value[index], { vertices, center: polygonCenter(vertices) })
  selected.value = index
  markDirty()
}

function changeCoordinate(event: Event, position: number, axis: 0 | 1) {
  if (!currentRegion.value || selected.value === null) return
  const input = event.target as HTMLInputElement
  const value = input.valueAsNumber
  const previous = currentRegion.value.vertices[position][axis]
  if (!Number.isFinite(value)) {
    input.value = String(previous)
    return
  }
  if (previous === value) return
  const vertices = currentRegion.value.vertices.map<Vertex>((point, index) => index !== position ? point
    : [axis === 0 ? value : point[0], axis === 1 ? value : point[1]])
  changeRegion(selected.value, vertices)
}

function removeRegion() {
  if (selected.value === null) return
  regions.value.splice(selected.value, 1)
  selected.value = regions.value.length ? Math.min(selected.value, regions.value.length - 1) : null
  markDirty()
}

function canRestore(action: HistoryAction) {
  return historyAvailable.value[action] && !saving.value && !dirty.value && draft.value === null
}

async function updateLayout(action: 'save' | HistoryAction) {
  const save = action === 'save'
  const target = canvas.value
  const currentRevision = revision.value
  if (!project.value || currentRevision === null || (save ? !target || !canSave.value : !canRestore(action))) return
  const { host, id } = project.value
  requests.get('layout')?.abort()
  saving.value = true
  problem.value = ''
  try {
    if (action === 'save' && target) {
      const { projectId, compId, sequenceId } = target
      applyLayout(await api.saveScriptItemLayout(host, id, itemId.value, {
        revision: currentRevision, canvas_project_id: projectId,
        ...(compId != null ? { comp_id: compId } : { sequence_id: sequenceId }),
        layouts: regions.value.map(({ layout_id, name, vertices }) => ({ layout_id, name: name.trim(), vertices })),
      }))
    } else if (action !== 'save') {
      applyLayout(await api.restoreScriptItemLayout(host, id, itemId.value, action, { revision: currentRevision }))
      selected.value = null
    }
    saved.value = true
  } catch (error) {
    problem.value = error instanceof Error && 'status' in error && error.status === 409 ? 'layout.conflict' : save ? 'layout.saveError' : 'layout.historyError'
  } finally {
    saving.value = false
    if (checkAfterSave && !catalogRequest.signal.aborted) {
      checkAfterSave = false
      checkLayout()
    }
  }
}
</script>

<template>
  <div class="layout-heading">
    <div>
      <a v-if="project" :href="projectLink">{{ $t('layout.backToProject') }}</a>
      <h1>{{ $t('layout.title') }}</h1>
    </div>
    <div class="save-controls">
      <span v-if="saved" role="status">{{ $t('layout.saved') }}</span>
      <span v-else-if="dirty">{{ $t('layout.unsaved') }}</span>
      <button v-for="action in historyActions" :key="action" type="button" :disabled="!canRestore(action)"
        :title="$t('layout.historyHint')" @click="updateLayout(action)">{{ $t(`layout.${action}`) }}</button>
      <button class="primary" type="button" :disabled="!canSave" @click="updateLayout('save')">
        {{ $t(saving ? 'ui.saving' : 'ui.save') }}
      </button>
    </div>
  </div>

  <div class="pickers">
    <label>
      <span>{{ $t('nav.projects') }}</span>
      <select :value="projectKey" :disabled="saving || !projects.length"
        @change="changeChoice($event, projectKey, (value) => projectKey = value)">
        <option v-if="!projects.length" value="">{{ $t('layout.selectProject') }}</option>
        <option v-for="entry in projects" :key="entry.key" :value="entry.key">{{ entry.host.toUpperCase() }} · {{ entry.name }}</option>
      </select>
    </label>
    <label>
      <span>{{ $t('layout.scriptItem') }}</span>
      <select :value="itemId" :disabled="saving || !chapters.length"
        @change="changeChoice($event, itemId, (value) => itemId = value)">
        <option v-if="!chapters.length" value="">{{ $t('layout.selectItem') }}</option>
        <optgroup v-for="chapter in chapters" :key="chapter.id" :label="chapter.name">
          <option v-for="entry in chapter.items" :key="entry.script_item_id" :value="entry.script_item_id">
            {{ entry.text.slice(0, 96) || entry.type }}
          </option>
        </optgroup>
      </select>
    </label>
    <label>
      <span>{{ $t('layout.canvas') }}</span>
      <select :value="canvasKey" :disabled="saving || loadingItem || draft !== null || revision === null || !canvases.length"
        @change="changeCanvas(($event.target as HTMLSelectElement).value)">
        <option v-if="!canvasKey" value="" disabled>{{ $t('layout.selectCanvas') }}</option>
        <option v-for="entry in canvases" :key="keyForCanvas(entry)" :value="keyForCanvas(entry)">
          {{ entry.name }} · {{ entry.width }} × {{ entry.height }}
        </option>
      </select>
    </label>
  </div>

  <p v-if="catalogError" role="status">{{ $t('layout.catalogError') }}</p>
  <p v-if="loadingCatalog || loadingProject || loadingItem" role="status">{{ $t('ui.loading') }}</p>
  <p v-else-if="!projects.length && !catalogError">{{ $t('layout.noProjects') }}</p>
  <p v-else-if="projectData && !chapters.length">{{ $t('layout.noItems') }}</p>
  <p v-else-if="item && revision !== null && !canvas">{{ $t('layout.noCanvas') }}</p>
  <div v-if="problem" class="problem" role="alert">
    {{ $t(problem) }}
    <button v-if="item && (problem === 'layout.conflict' || problem === 'layout.loadError')"
      type="button" @click="confirmDiscard() && reloading++">{{ $t('layout.reload') }}</button>
  </div>

  <div v-if="canvas && revision !== null" class="layout-editor">
    <section class="surface">
      <div class="toolbar">
        <template v-if="draft === null">
          <button type="button" :disabled="saving" @click="addRectangle">{{ $t('layout.rectangle') }}</button>
          <button type="button" :disabled="saving" @click="draft = []">{{ $t('layout.polygon') }}</button>
        </template>
        <template v-else>
          <button type="button" :disabled="draft.length < 3" @click="addRegion(draft)">{{ $t('layout.finish') }}</button>
          <button type="button" :disabled="!draft.length" @click="draft.pop()">{{ $t('layout.undoPoint') }}</button>
          <button type="button" @click="draft = null">{{ $t('ui.cancel') }}</button>
        </template>
        <span>{{ canvas.width }} × {{ canvas.height }} px</span>
      </div>
      <LayoutCanvas :width="canvas.width" :height="canvas.height" :regions="regions" :draft="draft"
        :selected="selected" :disabled="saving" :label="$t('layout.canvas')"
        @select="selected = $event" @add-point="draft?.push($event)" @change-region="changeRegion" />
      <p class="hint" aria-live="polite">{{ draft !== null ? $t('layout.drawHint', { count: draft.length }) : $t('layout.dragHint') }}</p>
    </section>
    <section class="inspector">
      <h2>{{ $t('layout.regions') }}</h2>
      <p v-if="!regions.length" class="hint">{{ $t('layout.noRegions') }}</p>
      <ul class="region-list">
        <li v-for="(region, index) in regions" :key="index">
          <button type="button" :aria-pressed="selected === index" :disabled="saving || draft !== null" @click="selected = index">
            <span>{{ region.name || $t('layout.unnamed') }}</span>
            <small>{{ $t('layout.vertexCount', { count: region.vertices.length }) }}</small>
          </button>
        </li>
      </ul>
      <fieldset v-if="currentRegion" :disabled="saving || draft !== null">
        <label>
          <span>{{ $t('layout.regionName') }}</span>
          <input v-model="currentRegion.name" required @input="markDirty">
        </label>
        <p class="center-coordinates">
          <span>{{ $t('layout.center') }}</span>
          <output>{{ $t('layout.centerCoordinates', { x: number(currentRegion.center.x), y: number(currentRegion.center.y) }) }}</output>
        </p>
        <table>
          <thead><tr><th scope="col">{{ $t('layout.vertex') }}</th><th scope="col">X</th><th scope="col">Y</th></tr></thead>
          <tbody>
            <tr v-for="(point, index) in currentRegion.vertices" :key="index">
              <th scope="row">{{ index + 1 }}</th>
              <td v-for="axis in [0, 1]" :key="axis">
                <input type="number" step="any" :value="point[axis]"
                  :aria-label="$t('layout.coordinate', { index: index + 1, axis: axis === 0 ? 'X' : 'Y' })"
                  @change="changeCoordinate($event, index, axis)">
              </td>
            </tr>
          </tbody>
        </table>
        <button class="remove" type="button" @click="removeRegion">{{ $t('layout.remove') }}</button>
      </fieldset>
    </section>
  </div>
</template>

<style scoped>
.layout-heading, .save-controls, .toolbar { display: flex; align-items: center; gap: 0.65rem; }
.layout-heading { justify-content: space-between; flex-wrap: wrap; }
.save-controls { font-size: 0.875rem; color: #465366; }
.pickers { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.85rem; margin-bottom: 1rem; }
label { display: grid; gap: 0.35rem; min-width: 0; font-size: 0.875rem; font-weight: 600; }
label span { color: #465366; }
select, input, button { font: inherit; color: inherit; min-height: 2.2rem; border: 1px solid #ccd5e1; border-radius: 0.4rem; background: #fff; }
select, input { box-sizing: border-box; width: 100%; padding: 0.35rem 0.5rem; }
button { padding: 0.35rem 0.7rem; }
button:disabled { opacity: 0.55; cursor: default; }
button:not(:disabled):hover { border-color: #4e70a4; }
.primary { background: #173f79; border-color: #173f79; color: #fff; }
.layout-editor { display: grid; grid-template-columns: minmax(0, 1fr) minmax(14rem, 18rem); align-items: start; gap: 1rem; }
.surface, .inspector { background: #fff; border: 1px solid #e1e5ea; border-radius: 0.65rem; padding: 0.9rem; min-width: 0; }
.toolbar { flex-wrap: wrap; margin-bottom: 0.7rem; }
.toolbar span { color: #465366; margin-inline-start: auto; font-size: 0.85rem; font-variant-numeric: tabular-nums; }
.hint { color: #566477; font-size: 0.85rem; margin: 0.75rem 0 0; }
.inspector h2 { margin: 0 0 0.75rem; }
.region-list { list-style: none; display: grid; gap: 0.4rem; padding: 0; margin: 0 0 0.85rem; }
.region-list button { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; width: 100%; text-align: start; overflow-wrap: anywhere; }
.region-list button[aria-pressed="true"] { background: #e7eefb; border-color: #8aa5d0; }
.region-list small { white-space: nowrap; color: #465366; }
fieldset { padding: 0; border: 0; margin: 0; min-width: 0; }
.center-coordinates { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 0.25rem 0.5rem; color: #465366; font-size: 0.85rem; font-variant-numeric: tabular-nums; }
table { width: 100%; border-spacing: 0.3rem; font-size: 0.85rem; margin: 0.45rem 0; }
th { font-weight: 600; }
.remove, .problem { color: #9c252c; }
.problem { padding: 0.65rem 0.75rem; border: 1px solid #f0c7ca; background: #fff3f3; border-radius: 0.4rem; margin: 0 0 1rem; }
.problem button { margin-inline-start: 0.4rem; }
@media (max-width: 740px) {
  .layout-heading, .save-controls { flex-wrap: wrap; }
  .pickers, .layout-editor { grid-template-columns: 1fr; }
}
</style>
