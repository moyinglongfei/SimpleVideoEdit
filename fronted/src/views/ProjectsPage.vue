<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import AfterEffectsDetails from '../components/AfterEffectsDetails.vue'
import OperationTable from '../components/OperationTable.vue'
import { useLifecycle } from '../composables/useLifecycle'
import { useApi } from '../composables/useApi/index'
import { aeProjectUrl, date, kindLabel, layoutUrl, number, projectUrl, translatedLabel } from '../utils/catalogFormat'

import type { components, paths } from '../composables/useApi/generated'

type Schemas = components['schemas']
type Host = paths['/api/scripts/{project_type}/{project_id}/items/{script_item_id}/layout']['get']['parameters']['path']['project_type']
type ScriptItem = Schemas['ScriptItem']
type ScriptItemEdit = Pick<ScriptItem, 'text' | 'type' | 'timeline_id'> & { duration_seconds: number | null }

const props = withDefaults(defineProps<{ projectId?: string | null; host?: Host }>(), { projectId: null, host: 'pr' })
const api = useApi()
const { subscribe } = useLifecycle()
const { locale, t } = useI18n()
const isAE = computed(() => props.host === 'ae')
const data = ref<Schemas['PremiereDetails'] | Schemas['AfterEffectsDetails'] | null>(null)
const projectList = ref<(Schemas['PremiereSummary'] | Schemas['AfterEffectsSummary'])[] | null>(null)
const premiere = computed(() => data.value && 'project' in data.value ? data.value : null)
const afterEffects = computed(() => data.value && 'compositions' in data.value ? data.value : null)
const error = ref('')
const revisions = ref<Schemas['ProjectRevision'][]>([])
const scriptEditor = ref<{ id: string; original: ScriptItemEdit; draft: ScriptItemEdit; saving: boolean; error: string } | null>(null)
let scriptSaveGeneration = 0

watch([() => props.projectId, () => props.host], ([id, host], _, onCleanup) => {
  data.value = null
  projectList.value = null
  error.value = ''
  revisions.value = []
  scriptEditor.value = null
  const controller = new AbortController()
  const options = { signal: controller.signal }
  let refreshing = false
  let refreshAgain = false

  async function refresh() {
    if (refreshing) {
      refreshAgain = true
      return
    }
    refreshing = true
    const generation = scriptSaveGeneration
    try {
      if (!id) {
        const projects = await api.listProjects(host, options)
        if (!controller.signal.aborted) {
          projectList.value = projects
          error.value = ''
        }
        return
      }
      const result = await api.getProject(host, id, options)
      if (controller.signal.aborted) return
      if (result === null) {
        data.value = null
        error.value = 'ui.projectNotFound'
        return
      }
      if (generation !== scriptSaveGeneration && data.value?.scripts) result.scripts = data.value.scripts
      data.value = result
      const after = revisions.value.at(-1)?.edit_version ?? 0
      const version = 'project' in result ? result.project.edit_version : result.edit_version
      if (version > after) {
        const { changes } = await api.getProjectChanges(host, id, after, options)
        if (controller.signal.aborted) return
        revisions.value.push(...changes.filter((revision) => revision.edit_version <= version))
      }
      error.value = ''
    } catch {
      if (!controller.signal.aborted) error.value = 'ui.projectReadError'
    } finally {
      refreshing = false
      if (refreshAgain && !controller.signal.aborted) {
        refreshAgain = false
        refresh()
      }
    }
  }

  const unsubscribe = subscribe((changed) => {
    if (changed(id ? `project:${host}:${id}` : `project:${host}`)) return refresh()
    if (!id) return
    if (changed(`scripts:${host}:${id}`) || (host === 'pr' && changed(`operations:${id}`))) return refresh()
    if (changed('layout') && data.value?.scripts?.some((script) => script.chapters.some((chapter) =>
      chapter.items.some((item) => item.scene_layout_id && changed(`layout:${item.scene_layout_id}`))))) refresh()
  })
  refresh()
  onCleanup(() => {
    controller.abort()
    unsubscribe()
  })
}, { immediate: true })

const sequences = computed(() => {
  const groups = new Map<string, Partial<Schemas['Sequence']> & {
    sequence_id: string
    elements: Map<string, Schemas['PremiereElement'] & { clips: Schemas['Clip'][] }>
  }>((premiere.value?.sequences ?? []).map((sequence) => [
    sequence.sequence_id, { ...sequence, elements: new Map() },
  ]))
  const materials = new Map((premiere.value?.elements ?? []).map((element) => [element.element_id, element]))
  for (const clip of premiere.value?.clips ?? []) {
    const material = materials.get(clip.element_id)
    if (!material) continue
    let group = groups.get(clip.sequence_id)
    if (!group) {
      group = { sequence_id: clip.sequence_id, elements: new Map() }
      groups.set(clip.sequence_id, group)
    }
    const element = group.elements.get(clip.element_id)
    if (element) element.clips.push(clip)
    else group.elements.set(clip.element_id, { ...material, clips: [clip] })
  }
  return [...groups.values()].map(({ elements, ...sequence }) => ({
    ...sequence,
    elements: [...elements.values()].sort((a, b) => a.clips[0].start_seconds - b.clips[0].start_seconds),
  }))
})

const bins = computed(() => {
  const rows = premiere.value?.bins ?? []
  const byId = new Map(rows.map((bin) => [bin.bin_id, bin]))
  return rows.map((bin) => {
    const names = [], seen = new Set()
    let current: typeof bin | undefined = bin
    while (current && !seen.has(current.bin_id)) {
      seen.add(current.bin_id)
      names.unshift(current.name)
      current = current.parent_bin_id == null ? undefined : byId.get(current.parent_bin_id)
    }
    return { ...bin, path: names.join(' / ') }
  }).sort((a, b) => a.path.localeCompare(b.path, locale.value))
})
const binPaths = computed(() => new Map(bins.value.map((bin) => [bin.bin_id, bin.path])))
const binPath = (id: string | null) => id == null ? t('ui.projectRoot') : (binPaths.value.get(id) ?? id)
const materialPaths = computed(() => new Map((data.value?.elements ?? []).map((element) => [element.element_id, element.path])))
const clipNames = computed(() => new Map((premiere.value?.clips ?? []).map((clip) => [clip.element_id, clip.name])))
const materialName = (id: string) => materialPaths.value.get(id)?.split(/[\\/]/).at(-1) || clipNames.value.get(id) || id
const activeScriptId = computed(() => isAE.value ? afterEffects.value?.script_id : premiere.value?.project.script_id)
const range = (start: number | null, end: number | null) => start == null || end == null ? '—' : `${number(start)}–${number(end, t('ui.unitSeconds'))}`
const ticksPerSecond = 254016000000
const scriptTimelines = computed(() => (isAE.value ? afterEffects.value?.compositions : premiere.value?.sequences)?.map((timeline) => ({
  id: 'comp_id' in timeline ? timeline.comp_id : timeline.sequence_id, name: timeline.name,
})) ?? [])

function editScriptItem(item: ScriptItem) {
  const original = {
    text: item.text,
    type: item.type,
    duration_seconds: item.duration_seconds,
    timeline_id: item.timeline_id,
  }
  scriptEditor.value = { id: item.script_item_id, original, draft: { ...original }, saving: false, error: '' }
}

async function saveScriptItem() {
  const editor = scriptEditor.value
  const id = props.projectId
  if (!editor || editor.saving || !id) return
  editor.error = ''
  const changes = Object.fromEntries(Object.entries(editor.draft).filter(([key, value]) =>
    JSON.stringify(value) !== JSON.stringify(editor.original[key as keyof ScriptItemEdit])))
  if (!Object.keys(changes).length) {
    scriptEditor.value = null
    return
  }
  editor.saving = true
  try {
    const result = await api.patchScriptItem(props.host, id, editor.id, changes)
    if (scriptEditor.value !== editor || !data.value) return
    const { script_item_id: _itemId, ...script } = result
    scriptSaveGeneration++
    data.value.scripts = data.value.scripts.map((item) => item.script_id === script.script_id ? script : item)
    scriptEditor.value = null
  } catch (error) {
    editor.error = (error instanceof Error && error.message) || t('ui.scriptSaveError')
  } finally {
    editor.saving = false
  }
}

const tickRange = (start?: string | number | null, end?: string | number | null) => start != null && end != null && Number(start) >= 0 && Number(end) > Number(start)
  ? range(Number(start) / ticksPerSecond, Number(end) / ticksPerSecond)
  : null
const trackPrefixes: Record<string, string> = { video: 'V', audio: 'A', caption: 'C' }
const track = (type: string, index: string | number) => `${trackPrefixes[type] ?? type}${index}`
</script>

<template>
  <a v-if="projectId" :href="isAE ? '#/ae/projects' : '#/projects'">{{ $t('ui.allProjects') }}</a>
  <h1>{{ projectId ? ((isAE ? afterEffects?.project_name : premiere?.project.name) ?? $t('ui.projectDetails')) : $t('nav.projects') }}</h1>
  <p v-if="error" role="status">{{ $t(error) }}</p>
  <p v-if="!data && !projectList && !error" role="status">{{ $t('ui.loadingProjects') }}</p>

  <template v-if="projectList && !projectId">
    <p v-if="!projectList.length">{{ $t('ui.noProjects') }}</p>
    <ul v-else class="project-list">
      <li v-for="project in projectList" :key="project.project_id">
        <a class="panel project-link" :href="isAE ? aeProjectUrl(project.project_id) : projectUrl(project.project_id)">
          <strong>{{ 'project_name' in project ? project.project_name : project.name }}</strong>
          <span>{{ $t('project.assetCount', { count: project.element_count }) }} · {{ 'composition_count' in project ? $t('project.compCount', { count: project.composition_count }) : $t('project.sequenceCount', { count: project.sequence_count }) }}</span>
          <span class="path">{{ 'project_path' in project ? project.project_path : project.path }}</span>
          <span>{{ $t('project.lastEdited', { date: date(project.edited_at) }) }}</span>
          <span>{{ $t('project.version', { number: project.edit_version ?? '—' }) }}</span>
        </a>
      </li>
    </ul>
  </template>

  <template v-else-if="premiere && projectId && !isAE">
    <section class="panel" aria-labelledby="project-info">
      <h2 id="project-info">{{ $t('ui.projectInfo') }}</h2>
      <dl>
        <div><dt>{{ $t('ui.projectPath') }}</dt><dd class="path">{{ premiere.project.path }}</dd></div>
        <div><dt>{{ $t('ui.projectId') }}</dt><dd><code>{{ premiere.project.project_id }}</code></dd></div>
        <div><dt>{{ $t('ui.editVersion') }}</dt><dd>{{ premiere.project.edit_version ?? '—' }}</dd></div>
        <div><dt>{{ $t('ui.createdAt') }}</dt><dd>{{ date(premiere.project.created_at) }}</dd></div>
        <div><dt>{{ $t('ui.lastEdited') }}</dt><dd>{{ date(premiere.project.edited_at) }}</dd></div>
        <div><dt>{{ $t('ui.lastSaved') }}</dt><dd>{{ date(premiere.project.saved_at) }}</dd></div>
      </dl>
    </section>
  </template>

  <template v-if="data && projectId">
    <section class="panel" aria-labelledby="scripts-heading">
      <h2 id="scripts-heading">{{ $t('ui.script') }}</h2>
      <p v-if="!data.scripts?.length">{{ $t('ui.noScripts') }}</p>
      <details v-for="script in data.scripts" :key="script.script_id" class="element"
        :open="script.script_id === activeScriptId">
        <summary><strong>{{ script.name }}</strong><span v-if="script.script_id === activeScriptId">{{ $t('ui.activeScript') }}</span></summary>
        <section v-for="chapter in script.chapters" :key="chapter.chapter_id" class="script-chapter">
          <h3>{{ chapter.name }}</h3>
          <div class="table-scroll">
            <table>
              <thead><tr><th scope="col">{{ $t('ui.time') }}</th><th scope="col">{{ $t('ui.type') }}</th><th scope="col">{{ $t('ui.text') }}</th><th scope="col">{{ $t('ui.linkedAssets') }}</th><th scope="col">{{ $t('ui.operation') }}</th></tr></thead>
              <tbody>
                <template v-for="item in chapter.items" :key="item.script_item_id">
                <tr>
                  <td class="script-time">
                    {{ range(item.placement_seconds, item.end_seconds) }}
                    <small>{{ $t('project.duration', { value: number(item.duration_seconds, $t('ui.unitSeconds')) }) }}</small>
                    <small>{{ item.timeline ? (item.timeline.name || item.timeline.id) : $t('project.scriptTimelineMissing') }}</small>
                  </td>
                  <td>{{ item.type }}</td>
                  <td class="script-text">{{ item.text }}<small><code>{{ item.script_item_id }}</code></small></td>
                  <td>
                    <template v-if="item.audio_element_ids.length">
                      <small>{{ $t('ui.audio') }}</small>
                      <ul class="asset-items">
                        <li v-for="id in item.audio_element_ids" :key="id" :title="materialPaths.get(id) ?? id">{{ materialName(id) }}</li>
                      </ul>
                    </template>
                    <template v-if="item.other_element_ids.length">
                      <small>{{ $t('ui.other') }}</small>
                      <ul class="asset-items">
                        <li v-for="id in item.other_element_ids" :key="id" :title="materialPaths.get(id) ?? id">{{ materialName(id) }}</li>
                      </ul>
                    </template>
                    <span v-if="!item.audio_element_ids.length && !item.other_element_ids.length">—</span>
                    <details v-if="item.planned_audio_element_ids.length || item.planned_other_element_ids.length">
                      <summary>{{ $t('project.plannedAssets') }}</summary>
                      <ul class="asset-items">
                        <li v-for="id in new Set([...item.planned_audio_element_ids, ...item.planned_other_element_ids])" :key="id">
                          {{ materialName(id) }}
                        </li>
                      </ul>
                    </details>
                  </td>
                  <td class="script-actions">
                    <button type="button" :disabled="!!scriptEditor" @click="editScriptItem(item)">{{ $t('ui.edit') }}</button>
                    <a :href="layoutUrl(host, projectId, item.script_item_id)">{{ $t('layout.edit') }}</a>
                  </td>
                </tr>
                <tr v-if="scriptEditor?.id === item.script_item_id">
                  <td colspan="5">
                    <form class="script-editor" @submit.prevent="saveScriptItem">
                      <fieldset :disabled="scriptEditor.saving">
                        <label>{{ $t('ui.text') }}<textarea v-model="scriptEditor.draft.text" rows="3" required /></label>
                        <label>{{ $t('ui.type') }}<input v-model="scriptEditor.draft.type" required /></label>
                        <label>{{ $t('ui.durationSeconds') }}<input v-model.number="scriptEditor.draft.duration_seconds" type="number" min="0" step="any" required /></label>
                        <label>{{ $t('project.scriptTimeline') }}<select v-model="scriptEditor.draft.timeline_id">
                          <option :value="null">{{ $t('project.automaticTimeline') }}</option>
                          <option v-for="timeline in scriptTimelines" :key="timeline.id" :value="timeline.id">{{ timeline.name || timeline.id }}</option>
                        </select></label>
                        <div class="script-editor-actions">
                          <button type="submit">{{ $t(scriptEditor.saving ? 'ui.saving' : 'ui.save') }}</button>
                          <button type="button" @click="scriptEditor = null">{{ $t('ui.cancel') }}</button>
                        </div>
                      </fieldset>
                      <p v-if="scriptEditor.error" role="alert">{{ scriptEditor.error }}</p>
                    </form>
                  </td>
                </tr>
                </template>
              </tbody>
            </table>
          </div>
        </section>
      </details>
    </section>
  </template>

  <AfterEffectsDetails v-if="afterEffects && projectId && isAE" :project="afterEffects" />

  <template v-else-if="premiere && projectId">
    <section class="panel" aria-labelledby="assets-heading">
      <h2 id="assets-heading">{{ $t('project.assets', { count: premiere.elements.length }) }}</h2>
      <p v-if="!premiere.elements.length">{{ $t('ui.noRecordedAssets') }}</p>
      <div v-else class="table-scroll">
        <table>
          <thead><tr><th scope="col">{{ $t('ui.elementId') }}</th><th scope="col">{{ $t('ui.filePath') }}</th><th scope="col">{{ $t('ui.type') }}</th><th scope="col">{{ $t('ui.size') }}</th><th scope="col">{{ $t('ui.assetBin') }}</th><th scope="col">{{ $t('ui.linkedProjects') }}</th><th scope="col">{{ $t('ui.analysis') }}</th><th scope="col">{{ $t('ui.source') }}</th></tr></thead>
          <tbody>
            <tr v-for="element in premiere.elements" :key="element.element_id">
              <td><code>{{ element.element_id }}</code></td>
              <td class="path">{{ element.path ?? '—' }}</td>
              <td>{{ kindLabel(element.kind) }}</td>
              <td>{{ number(element.source_size_bytes, $t('ui.unitBytes')) }}</td>
              <td>
                <ul v-if="element.bin_ids_by_project[projectId]?.length" class="asset-items">
                  <li v-for="binId in element.bin_ids_by_project[projectId]" :key="binId ?? undefined" class="path">{{ binPath(binId) }}</li>
                </ul>
                <span v-else>{{ $t('ui.unassigned') }}</span>
              </td>
              <td>
                <ul class="asset-items">
                  <li v-for="id in element.project_ids" :key="id">
                    <span v-if="id === projectId">{{ premiere.project.name }}</span>
                    <a v-else :href="projectUrl(id)">{{ id }}</a>
                  </li>
                  <li v-for="id in element.ae_project_ids" :key="`ae-${id}`">
                    <a :href="aeProjectUrl(id)">AE · {{ id }}</a>
                  </li>
                </ul>
              </td>
              <td v-if="element.analyze" class="material-analysis">
                <div>{{ element.analyze }}</div>
                <details v-if="element.analysis_data?.beat_times_seconds?.length">
                  <summary>{{ $t('ui.beats') }}</summary>
                  <p>{{ element.analysis_data.beat_times_seconds.map((time) => number(time, $t('ui.unitSeconds'))).join('、') }}</p>
                </details>
                <details v-if="element.analysis_data?.onset_times_seconds?.length">
                  <summary>{{ $t('ui.onsets') }}</summary>
                  <p>{{ element.analysis_data.onset_times_seconds.map((time) => number(time, $t('ui.unitSeconds'))).join('、') }}</p>
                </details>
              </td>
              <td v-else>—</td>
              <td class="path">{{ element.source ?? '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="panel" aria-labelledby="bin-heading">
      <h2 id="bin-heading">{{ $t('project.bins', { count: bins.length }) }}</h2>
      <p v-if="!bins.length">{{ $t('ui.noBins') }}</p>
      <div v-else class="table-scroll">
        <table>
          <thead><tr><th scope="col">{{ $t('ui.binId') }}</th><th scope="col">{{ $t('ui.hierarchy') }}</th><th scope="col">{{ $t('ui.parentBinId') }}</th></tr></thead>
          <tbody>
            <tr v-for="bin in bins" :key="bin.bin_id">
              <td><code>{{ bin.bin_id }}</code></td><td class="path">{{ bin.path }}</td><td><code>{{ bin.parent_bin_id ?? '—' }}</code></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section aria-labelledby="element-heading">
      <h2 id="element-heading">{{ $t('project.timeline', { sequences: sequences.length, assets: premiere.elements.length, clips: premiere.clips.length }) }}</h2>
      <p v-if="!sequences.length">{{ $t('ui.noSequences') }}</p>
      <article v-for="sequence in sequences" :key="sequence.sequence_id" class="panel sequence">
        <h3>{{ sequence.name || $t('ui.sequence') }}</h3>
        <dl>
          <div><dt>{{ $t('ui.sequenceId') }}</dt><dd><code>{{ sequence.sequence_id }}</code></dd></div>
          <div v-if="sequence.width && sequence.height"><dt>{{ $t('ui.frameSize') }}</dt><dd>{{ sequence.width }} × {{ sequence.height }} px</dd></div>
          <div v-if="Number(sequence.timebase) > 0"><dt>{{ $t('ui.frameRate') }}</dt><dd>{{ number(ticksPerSecond / Number(sequence.timebase), ' fps') }} · {{ $t('project.ticksPerFrame', { value: sequence.timebase }) }}</dd></div>
          <div v-if="sequence.settings?.audio_sample_rate"><dt>{{ $t('ui.sampleRate') }}</dt><dd>{{ number(sequence.settings.audio_sample_rate, ' Hz') }}</dd></div>
          <div v-if="sequence.settings?.audio_channel_count != null"><dt>{{ $t('ui.audioChannels') }}</dt><dd>{{ sequence.settings.audio_channel_count }}</dd></div>
          <div v-if="tickRange(sequence.settings?.in_ticks, sequence.settings?.out_ticks)">
            <dt>{{ $t('ui.inOutPoints') }}</dt><dd>{{ tickRange(sequence.settings?.in_ticks, sequence.settings?.out_ticks) }}</dd>
          </div>
          <div v-if="sequence.settings?.work_area_enabled && tickRange(sequence.settings.work_area_in_ticks, sequence.settings.work_area_out_ticks)">
            <dt>{{ $t('ui.workArea') }}</dt><dd>{{ tickRange(sequence.settings.work_area_in_ticks, sequence.settings.work_area_out_ticks) }}</dd>
          </div>
        </dl>
        <details v-if="sequence.tracks && Object.keys(sequence.tracks).length" class="properties">
          <summary>{{ $t('project.tracks', { count: Object.keys(sequence.tracks).length }) }}</summary>
          <div class="table-scroll">
            <table>
              <thead><tr><th scope="col">{{ $t('ui.track') }}</th><th scope="col">{{ $t('ui.name') }}</th><th scope="col">{{ $t('ui.locked') }}</th><th scope="col">{{ $t('ui.muted') }}</th></tr></thead>
              <tbody>
                <tr v-for="(entry, key) in sequence.tracks" :key="key">
                  <td>{{ track(key.split(':')[0], key.split(':')[1]) }}</td><td>{{ entry.name }}</td><td>{{ $t(entry.locked ? 'ui.yes' : 'ui.no') }}</td><td>{{ $t(entry.muted ? 'ui.yes' : 'ui.no') }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </details>
        <details v-if="sequence.transitions && Object.keys(sequence.transitions).length" class="properties">
          <summary>{{ $t('project.transitions', { count: Object.keys(sequence.transitions).length }) }}</summary>
          <div class="table-scroll">
            <table>
              <thead><tr><th>{{ $t('ui.name') }}</th><th>{{ $t('ui.track') }}</th><th>{{ $t('ui.timeRange') }}</th><th>{{ $t('ui.cutFrame') }}</th><th>{{ $t('ui.adjacentClips') }}</th></tr></thead>
              <tbody>
                <tr v-for="(entry, key) in sequence.transitions" :key="key">
                  <td>{{ entry.name }}<small v-if="entry.effect_ref"><code>{{ entry.effect_ref }}</code></small></td>
                  <td>{{ track(entry.track_type, entry.track_number) }}</td>
                  <td>{{ range(entry.start_seconds, entry.end_seconds) }}</td>
                  <td>{{ entry.cut_frame ?? '—' }} / {{ entry.duration_frames ?? '—' }}</td>
                  <td><code>{{ entry.left_clip_id ?? '—' }}</code> → <code>{{ entry.right_clip_id ?? '—' }}</code></td>
                </tr>
              </tbody>
            </table>
          </div>
        </details>
        <p v-if="!sequence.elements.length">{{ $t('ui.sequenceNoAssets') }}</p>
        <details v-for="element in sequence.elements" :key="element.element_id" class="element">
          <summary>
            <strong>{{ element.clips[0]?.name ?? element.path ?? element.element_id }}</strong>
            <span>{{ kindLabel(element.kind) }} · {{ $t('project.clipCount', { count: element.clips.length }) }}</span>
          </summary>
          <dl>
            <div><dt>{{ $t('ui.elementId') }}</dt><dd><code>{{ element.element_id }}</code></dd></div>
            <div><dt>{{ $t('ui.sourceAsset') }}</dt><dd class="path">{{ element.path ?? '—' }}</dd></div>
            <div><dt>{{ $t('ui.assetDimensions') }}</dt><dd>{{ element.source_width && element.source_height ? `${element.source_width} × ${element.source_height} px` : '—' }}</dd></div>
            <div><dt>{{ $t('ui.fileSize') }}</dt><dd>{{ number(element.source_size_bytes, $t('ui.unitBytes')) }}</dd></div>
            <div><dt>{{ $t('ui.registeredAt') }}</dt><dd>{{ date(element.created_at) }}</dd></div>
          </dl>

          <div v-if="element.clips.length" class="table-scroll">
            <table>
              <thead>
                <tr><th scope="col">{{ $t('ui.trackClip') }}</th><th scope="col">{{ $t('ui.timelineRange') }}</th><th scope="col">{{ $t('ui.sourceRange') }}</th><th scope="col">{{ $t('ui.version') }}</th></tr>
              </thead>
              <tbody>
                <tr v-for="part in element.clips" :key="part.clip_id">
                  <td>
                    {{ track(part.track_type, part.track_number) }} · <code>{{ part.clip_id }}</code>
                    <small>{{ part.name }}<template v-if="part.opacity_percent != null"> · {{ $t('project.opacity', { value: number(part.opacity_percent, '%') }) }}</template></small>
                    <details v-if="part.effect_ids?.length || part.transition_effect_ids?.length">
                      <summary>{{ $t('project.effects', { count: part.effect_ids?.length ?? 0 }) }} · {{ $t('project.transitions', { count: part.transition_effect_ids?.length ?? 0 }) }}</summary>
                      <ul>
                        <li v-for="(effect, componentIndex) in part.effect_ids" :key="'effect-' + componentIndex">
                          {{ $t('project.component', { index: componentIndex }) }} · <code>{{ effect ?? '—' }}</code>
                        </li>
                        <li v-for="transition in part.transition_effect_ids" :key="'transition-' + transition">
                          {{ $t('ui.transition') }} · <code>{{ transition }}</code>
                        </li>
                      </ul>
                    </details>
                    <details v-if="part.properties && Object.keys(part.properties).length">
                      <summary>{{ $t('ui.clipProperties') }}</summary><pre>{{ JSON.stringify(part.properties, null, 2) }}</pre>
                    </details>
                  </td>
                  <td>
                    {{ range(part.start_seconds, part.end_seconds) }}
                    <small v-if="part.start_ticks != null">{{ part.start_ticks }}–{{ part.end_ticks }} ticks</small>
                  </td>
                  <td>
                    {{ range(part.source_in_seconds, part.source_out_seconds) }}
                    <small v-if="part.source_in_ticks != null">{{ part.source_in_ticks }}–{{ part.source_out_ticks }} ticks</small>
                  </td>
                  <td>{{ part.edit_version }}<small>{{ date(part.edited_at) }}</small></td>
                </tr>
              </tbody>
            </table>
          </div>
        </details>
      </article>
    </section>

  </template>

  <template v-if="data && projectId">
    <section class="panel" aria-labelledby="revision-heading">
      <h2 id="revision-heading">{{ $t('ui.versionChanges') }}</h2>
      <p v-if="!revisions.length">{{ $t('ui.noVersionChanges') }}</p>
      <details v-for="revision in [...revisions].reverse()" :key="revision.edit_version" class="element">
        <summary>
          <strong>{{ $t('project.version', { number: `${revision.base_version} → ${revision.edit_version}` }) }}</strong>
          <span>{{ translatedLabel('actions', revision.action) }}</span>
          <span>{{ $t(revision.source === 'agent' ? 'ui.tool' : (isAE ? 'ui.aeChange' : 'ui.prChange')) }} · {{ date(revision.created_at) }}</span>
        </summary>
        <p v-if="!revision.changes.length">{{ $t('ui.noTrackedChanges') }}</p>
        <details v-for="change in revision.changes" :key="JSON.stringify(change.path)" class="properties">
          <summary>{{ change.path.join(' / ') }}</summary>
          <dl>
            <div><dt>{{ $t('ui.before') }}</dt><dd><pre>{{ JSON.stringify(change.before, null, 2) }}</pre></dd></div>
            <div><dt>{{ $t('ui.after') }}</dt><dd><pre>{{ JSON.stringify(change.after, null, 2) }}</pre></dd></div>
          </dl>
        </details>
      </details>
    </section>

    <section v-if="premiere" class="panel" aria-labelledby="project-operations">
      <h2 id="project-operations">{{ $t('ui.operations') }}</h2>
      <OperationTable :operations="premiere.operations" :show-project="false" />
    </section>
  </template>
</template>

<style scoped>
.script-actions a { display: block; margin-top: 0.35rem; }
.project-list { list-style: none; display: grid; gap: 0.85rem; margin: 0; padding: 0; }
.panel { padding: 1rem; border: 1px solid #e1e5ea; border-radius: 0.6rem; background: #fff; }
.project-link { display: grid; gap: 0.35rem; color: inherit; text-decoration: none; }
.project-link:hover, .project-link:focus-visible { border-color: #174e9d; }
.project-link strong { color: #174e9d; font-size: 1.12rem; }
.project-link span, dt, small, summary span { color: #586578; }
.path, code, pre { overflow-wrap: anywhere; }
dl { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr)); gap: 0.8rem; }
dd { margin: 0.25rem 0 0; }
dt { font-size: 0.9rem; }
.sequence + .sequence { margin-top: 0.8rem; }
.sequence h3 { margin: 0 0 0.6rem; font-size: 1rem; }
.element { border-top: 1px solid #e1e5ea; padding: 0.65rem 0.25rem; }
.element > summary { line-height: 1.8; overflow-wrap: anywhere; }
.element > summary > span { display: inline-block; margin-inline-start: 0.75rem; }
.table-scroll { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; }
th, td { text-align: left; vertical-align: top; padding: 0.45rem; border-bottom: 1px solid #e1e5ea; }
small { display: block; }
.properties { margin-top: 0.8rem; }
.asset-items { margin: 0; padding-inline-start: 1.1rem; }
.asset-items li + li { margin-top: 0.4rem; }
.material-analysis { min-width: 12rem; max-width: 22rem; }
.material-analysis details p { max-height: 8rem; overflow-y: auto; margin: 0.25rem 0 0; }
.script-chapter { margin-top: 0.9rem; }
.script-chapter h3 { margin: 0 0 0.25rem; font-size: 1rem; }
.script-time { white-space: nowrap; }
.script-text { min-width: 12rem; white-space: pre-wrap; overflow-wrap: anywhere; }
.script-editor fieldset { display: grid; grid-template-columns: repeat(auto-fit, minmax(10rem, 1fr)); gap: 0.75rem; border: 0; padding: 0; }
.script-editor label { display: grid; align-content: start; gap: 0.25rem; }
.script-editor label:first-child, .script-editor-actions { grid-column: 1 / -1; }
.script-editor-actions { display: flex; gap: 0.5rem; }
pre { background: #f6f7fa; border-radius: 0.35rem; padding: 0.75rem; white-space: pre-wrap; }
</style>
