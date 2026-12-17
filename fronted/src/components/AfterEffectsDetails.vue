<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { aeProjectUrl, date, kindLabel, number, projectUrl, translatedLabel } from '../utils/catalogFormat'

import type { components } from '../composables/useApi/generated'

type Schemas = components['schemas']

const props = defineProps<{ project: Schemas['AfterEffectsDetails'] }>()
const { t } = useI18n()
const compositions = computed(() => props.project.compositions ?? [])
const compNames = computed(() => new Map(compositions.value.map((comp) => [comp.comp_id, comp.name])))
const compName = (id: number | null) => id == null ? '—' : (compNames.value.get(id) ?? t('ae.composition', { id }))
const folders = computed(() => props.project.folders ?? [])
const folderPaths = computed(() => {
  const byId = new Map(folders.value.map((folder) => [folder.folder_id, folder]))
  return new Map(folders.value.map((folder) => {
    const names = [], seen = new Set()
    let current: typeof folder | undefined = folder
    while (current && !seen.has(current.folder_id)) {
      names.unshift(current.name)
      seen.add(current.folder_id)
      current = current.parent_folder_id === null ? undefined : byId.get(current.parent_folder_id)
    }
    return [folder.folder_id, names.join(' / ')]
  }))
})
const folderPath = (id: number) => folderPaths.value.get(id) ?? t('ae.folder', { id })
const layerName = (layers: Schemas['Layer'][], id: number) => layers.find((layer) => layer.layer_id === id)?.name ?? t('ae.layer', { id })
const seconds = (value: number | null | undefined) => number(value, t('ui.unitSeconds'))
const display = (value: unknown) => value == null ? '—' : typeof value === 'object' ? JSON.stringify(value) : String(value)
const pathLabel = (path?: (string | number)[]) => path?.join(' / ') || '—'
const easeLabel = (handles?: Schemas['KeyframeEase'][]) => handles?.map(({ speed, influence }) =>
  `${number(speed)} / ${number(influence, '%')}`).join(' · ') || '—'
</script>

<template>
  <section class="panel" aria-labelledby="ae-project-info">
    <h2 id="ae-project-info">{{ $t('ui.aeProjectInfo') }}</h2>
    <dl>
      <div><dt>{{ $t('ui.projectPath') }}</dt><dd class="wrap">{{ project.project_path }}</dd></div>
      <div><dt>{{ $t('ui.projectId') }}</dt><dd><code>{{ project.project_id }}</code></dd></div>
      <div><dt>{{ $t('ui.editVersion') }}</dt><dd>{{ project.edit_version ?? '—' }}</dd></div>
      <div><dt>{{ $t('ui.aeRevision') }}</dt><dd>{{ project.revision ?? '—' }}</dd></div>
      <div><dt>{{ $t('ui.activeComposition') }}</dt><dd>{{ compName(project.active_comp_id) }}</dd></div>
      <div><dt>{{ $t('ui.colorDepth') }}</dt><dd>{{ number(project.bits_per_channel, $t('ui.bitsPerChannel')) }}</dd></div>
      <div><dt>{{ $t('ui.lastEdited') }}</dt><dd>{{ date(project.edited_at) }}</dd></div>
      <div><dt>{{ $t('ui.lastSaved') }}</dt><dd>{{ date(project.saved_at) }}</dd></div>
    </dl>
    <p v-if="project.dirty">{{ $t('ui.snapshotDirty') }}</p>
  </section>

  <section aria-labelledby="ae-compositions">
    <h2 id="ae-compositions">{{ $t('ae.compositions', { count: compositions.length }) }}</h2>
    <p v-if="!compositions.length">{{ $t('ui.noCompositions') }}</p>
    <details v-for="comp in compositions" :key="comp.comp_id" class="panel composition"
      :open="comp.comp_id === project.active_comp_id">
      <summary><strong>{{ comp.name }}</strong><span>#{{ comp.comp_id }} · {{ $t('ae.layerCount', { count: comp.layer_count }) }}</span></summary>
      <dl>
        <div><dt>{{ $t('ui.frame') }}</dt><dd>{{ comp.width }} × {{ comp.height }} px · {{ number(comp.frame_rate, ' fps') }}</dd></div>
        <div><dt>{{ $t('ui.compositionDuration') }}</dt><dd>{{ seconds(comp.duration_seconds) }}</dd></div>
        <div><dt>{{ $t('ui.startTimecode') }}</dt><dd>{{ seconds(comp.display_start_seconds) }}<template v-if="comp.drop_frame"> · {{ $t('ui.dropFrame') }}</template></dd></div>
        <div><dt>{{ $t('ui.pixelAspect') }}</dt><dd>{{ number(comp.pixel_aspect) }}</dd></div>
        <div><dt>{{ $t('ui.parentComposition') }}</dt><dd>{{ comp.parent_comp_ids?.map(compName).join('、') || '—' }}</dd></div>
      </dl>
      <p v-if="!comp.layers?.length">{{ $t('ui.noLayers') }}</p>
      <details v-for="layer in comp.layers" :key="layer.layer_id ?? layer.index" class="layer">
        <summary>
          <strong>{{ layer.index }} · {{ layer.name }}</strong>
          <span>{{ kindLabel(layer.kind) }} · {{ seconds(layer.in_point_seconds) }}–{{ seconds(layer.out_point_seconds) }}</span>
          <span v-if="layer.locked">{{ $t('ui.locked') }}</span>
          <span v-if="layer.enabled === false">{{ $t('ui.disabled') }}</span>
        </summary>
        <dl>
          <div><dt>{{ $t('ui.layerId') }}</dt><dd><code>{{ layer.layer_id ?? '—' }}</code></dd></div>
          <div v-if="layer.element_id"><dt>{{ $t('ui.assetId') }}</dt><dd><code>{{ layer.element_id }}</code></dd></div>
          <div v-if="layer.source"><dt>{{ $t('ui.source') }}</dt><dd class="wrap">{{ layer.source.path ?? layer.source.name }}<template v-if="layer.source.missing"> · {{ $t('ui.missing') }}</template></dd></div>
          <div v-if="layer.parent_layer_id != null"><dt>{{ $t('ui.parentLayer') }}</dt><dd>{{ layerName(comp.layers, layer.parent_layer_id) }} · #{{ layer.parent_layer_id }}</dd></div>
          <div v-if="layer.track_matte_layer_id != null"><dt>{{ $t('ui.trackMatte') }}</dt><dd>{{ layerName(comp.layers, layer.track_matte_layer_id) }} · #{{ layer.track_matte_layer_id }} · {{ layer.track_matte_type }}</dd></div>
          <div v-if="layer.blending_mode"><dt>{{ $t('ui.blending') }}</dt><dd>{{ layer.blending_mode }}</dd></div>
          <div><dt>{{ $t('ui.startStretch') }}</dt><dd>{{ seconds(layer.start_time_seconds) }} / {{ number(layer.stretch_percent, '%') }}</dd></div>
          <div v-if="layer.edit_version != null"><dt>{{ $t('ui.layerVersion') }}</dt><dd>{{ layer.edit_version }} · {{ date(layer.edited_at) }}</dd></div>
          <div v-if="layer.has_audio"><dt>{{ $t('ui.audio') }}</dt><dd>{{ $t(layer.audio_enabled ? 'ui.enabled' : 'ui.muted') }}</dd></div>
          <div v-if="layer.three_d_layer || layer.time_remap_enabled"><dt>{{ $t('ui.layerState') }}</dt><dd>{{ [layer.three_d_layer && '3D', layer.time_remap_enabled && $t('ui.timeRemap')].filter(Boolean).join(' · ') }}</dd></div>
          <div v-if="layer.text != null"><dt>{{ $t('ui.textLayer') }}</dt><dd class="wrap">{{ layer.text }}<small v-if="layer.text_style">{{ layer.text_style.font }} · {{ number(layer.text_style.font_size, ' px') }}</small></dd></div>
        </dl>
        <details v-if="Object.keys(layer.transform ?? {}).length" class="property">
          <summary>{{ $t('ui.transform') }}</summary>
          <dl>
            <div v-for="(entry, key) in layer.transform" :key="key">
              <dt>{{ translatedLabel('transform', key) }}</dt>
              <dd>{{ display(entry.value) }}<template v-if="entry.keyframe_count"> · {{ $t('ae.frameCount', { count: entry.keyframe_count }) }}</template><template v-if="entry.expression_enabled"> · {{ $t('ui.expression') }}</template></dd>
            </div>
          </dl>
        </details>
        <details v-if="layer.animation?.length" class="property">
          <summary>{{ $t('ae.animation', { count: layer.animation.length }) }}</summary>
          <details v-for="item in layer.animation" :key="JSON.stringify(item.property_path)" class="property">
            <summary>{{ item.name }} · {{ $t('ae.frameCount', { count: item.keyframe_count }) }}</summary>
            <code>{{ pathLabel(item.property_path) }}</code>
            <p v-if="item.expression_enabled" class="wrap">{{ item.expression }}</p>
            <div v-if="item.keyframes?.length" class="table-scroll">
              <table>
                <thead><tr><th>{{ $t('ui.time') }}</th><th>{{ $t('ui.value') }}</th><th>{{ $t('ui.interpolation') }}</th><th>{{ $t('ui.inEase') }}</th><th>{{ $t('ui.outEase') }}</th></tr></thead>
                <tbody><tr v-for="key in item.keyframes" :key="key.time_seconds">
                  <td>{{ seconds(key.time_seconds) }}</td><td class="wrap">{{ display(key.value) }}</td>
                  <td>{{ translatedLabel('interpolation', key.in_interpolation || '—') }} / {{ translatedLabel('interpolation', key.out_interpolation || '—') }}</td>
                  <td>{{ easeLabel(key.in_ease) }}</td><td>{{ easeLabel(key.out_ease) }}</td>
                </tr></tbody>
              </table>
            </div>
          </details>
        </details>
        <details v-if="layer.effects?.length" class="property">
          <summary>{{ $t('project.effects', { count: layer.effects.length }) }}</summary>
          <details v-for="effect in layer.effects" :key="effect.index" class="property">
            <summary>{{ effect.index }} · {{ effect.name }}<span v-if="effect.enabled === false">{{ $t('ui.disabled') }}</span></summary>
            <code>{{ effect.match_name }}</code>
            <div v-if="effect.parameters?.length" class="table-scroll">
              <table>
                <thead><tr><th>{{ $t('ui.paramPath') }}</th><th>{{ $t('ui.value') }}</th></tr></thead>
                <tbody><tr v-for="parameter in effect.parameters" :key="JSON.stringify(parameter.property_path)">
                  <td><code>{{ pathLabel(parameter.property_path) }}</code></td><td class="wrap">{{ display(parameter.value) }}</td>
                </tr></tbody>
              </table>
            </div>
          </details>
        </details>
      </details>
    </details>
  </section>

  <section class="panel" aria-labelledby="ae-materials">
    <h2 id="ae-materials">{{ $t('ae.assets', { count: project.elements?.length ?? 0 }) }}</h2>
    <p v-if="!project.elements?.length">{{ $t('ui.noAssets') }}</p>
    <div v-else class="table-scroll">
      <table>
        <thead><tr><th>{{ $t('ui.assetType') }}</th><th>{{ $t('ui.aeFolder') }}</th><th>{{ $t('ui.otherProjects') }}</th><th>{{ $t('ui.sourceAnalysis') }}</th></tr></thead>
        <tbody><tr v-for="element in project.elements" :key="element.element_id">
          <td class="wrap">{{ element.path ?? kindLabel(element.kind) }}<small>{{ kindLabel(element.kind) }} · <code>{{ element.element_id }}</code></small></td>
          <td>{{ element.ae_projects?.[project.project_id]?.map(folderPath).join('、') || $t('ui.projectRoot') }}</td>
          <td class="wrap">
            <small v-for="id in element.pr_project_ids" :key="`pr-${id}`"><a :href="projectUrl(id)">PR · {{ id }}</a></small>
            <small v-for="id in (element.ae_project_ids ?? []).filter((id) => id !== project.project_id)" :key="`ae-${id}`"><a :href="aeProjectUrl(id)">AE · {{ id }}</a></small>
          </td>
          <td class="wrap">{{ element.analyze ?? '—' }}<small v-if="element.source">{{ element.source }}</small></td>
        </tr></tbody>
      </table>
    </div>
    <details v-if="folders.length" class="property">
      <summary>{{ $t('ae.folders', { count: folders.length }) }}</summary>
      <ul><li v-for="folder in folders" :key="folder.folder_id">{{ folderPath(folder.folder_id) }} · #{{ folder.folder_id }}</li></ul>
    </details>
  </section>
</template>

<style scoped>
.panel { padding: 1rem; border: 1px solid #e1e5ea; border-radius: 0.6rem; background: #fff; }
.composition + .composition { margin-top: 0.8rem; }
.layer { border-top: 1px solid #e1e5ea; padding: 0.65rem 0; }
summary { line-height: 1.7; overflow-wrap: anywhere; }
summary span { display: inline-block; margin-inline-start: 0.75rem; }
dt, small, summary span { color: #586578; font-size: 0.875rem; }
dl { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr)); gap: 0.8rem; }
dd { margin: 0.25rem 0 0; }
small { display: block; }
.wrap, code { overflow-wrap: anywhere; }
.property { margin-top: 0.65rem; }
.table-scroll { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; }
th, td { text-align: left; vertical-align: top; padding: 0.45rem; border-bottom: 1px solid #e1e5ea; }
</style>
