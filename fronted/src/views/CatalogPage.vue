<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useLifecycle } from '../composables/useLifecycle'
import { useApi } from '../composables/useApi/index'
import { date } from '../utils/catalogFormat'

import type { components, paths } from '../composables/useApi/generated'

type Effect = components['schemas']['PremiereEffect'] | components['schemas']['AfterEffectsEffect']
type Host = paths['/api/scripts/{project_type}/{project_id}/items/{script_item_id}/layout']['get']['parameters']['path']['project_type']

const api = useApi()
const { subscribe } = useLifecycle()
const { t } = useI18n()
const effects = ref<Effect[] | null>(null)
const effectsError = ref(false)
const host = ref<Host>('pr')
const search = ref('')
const catalogVersion = computed(() => {
  const first = effects.value?.[0]
  return first && ('ae_version' in first ? first.ae_version : first.premiere_version)
})

const effectGroups = computed(() => {
  const ae = host.value === 'ae'
  const labels: Record<string, string> = { video_effect: t('ui.videoEffect'), video_transition: t('ui.videoTransition') }
  const groups = new Map<string, { category: string; label: string; items: { name: string; matchName?: string }[] }>()
  const query = search.value.trim().toLocaleLowerCase()
  for (const effect of effects.value ?? []) {
    const name = 'display_name' in effect ? effect.display_name : effect.name
    const matchName = 'match_name' in effect ? effect.match_name : undefined
    const category = effect.category || t('ui.uncategorized')
    if (query && ![name, matchName, labels[category] ?? category].some((value) => value?.toLocaleLowerCase().includes(query))) continue
    let group = groups.get(category)
    if (!group) {
      group = { category, label: ae ? category : (labels[category] ?? category), items: [] }
      groups.set(category, group)
    }
    group.items.push({ name, matchName })
  }
  return [...groups.values()]
})

watch(host, (active, _, onCleanup) => {
  const controller = new AbortController()
  effects.value = null
  effectsError.value = false
  search.value = ''
  let generation = 0

  async function refresh() {
    const current = ++generation
    try {
      const result = await api.listEffects(active, { signal: controller.signal })
      if (controller.signal.aborted || current !== generation) return
      effects.value = result
      effectsError.value = false
    } catch {
      if (!controller.signal.aborted && current === generation) effectsError.value = true
    }
  }

  const unsubscribe = subscribe((changed) => {
    if (changed('effects:' + active)) refresh()
  })
  refresh()
  onCleanup(() => {
    controller.abort()
    unsubscribe()
  })
}, { immediate: true })
</script>

<template>
  <h1>{{ $t('ui.overview') }}</h1>
  <div class="hosts" :aria-label="$t('ui.effectHost')" role="group">
    <button type="button" :aria-pressed="host === 'pr'" @click="host = 'pr'">Premiere Pro</button>
    <button type="button" :aria-pressed="host === 'ae'" @click="host = 'ae'">After Effects</button>
  </div>
  <section class="panel" aria-labelledby="effects-heading">
    <h2 id="effects-heading">{{ $t('catalog.title', { host: host === 'ae' ? 'After Effects' : 'Premiere' }) }}</h2>
    <p v-if="effectsError" role="status">{{ $t('ui.effectRefreshError') }}</p>
    <p v-else-if="effects === null" role="status">{{ $t('ui.effectLoading') }}</p>
    <p v-else-if="!effects.length">{{ $t('ui.noEffects') }}</p>
    <template v-if="effects?.length">
      <p class="effect-meta">{{ $t('catalog.metadata', { version: catalogVersion, count: effects.length, date: date(effects[0].synced_at) }) }}</p>
      <label class="search">{{ $t('ui.searchEffects') }} <input v-model="search" type="search" :placeholder="$t('ui.effectSearchPlaceholder')"></label>
      <p v-if="!effectGroups.length" role="status">{{ $t('ui.noMatches') }}</p>
      <div class="effect-groups">
        <details v-for="(group, index) in effectGroups" :key="group.category" :open="host === 'pr' || !!search.trim()">
          <summary :id="`effect-group-${index}`">{{ group.label }}（{{ group.items.length }}）</summary>
          <ul class="effect-list" :aria-labelledby="`effect-group-${index}`" tabindex="0">
            <li v-for="effect in group.items" :key="effect.matchName ?? effect.name">
              {{ effect.name }}<small v-if="effect.matchName"><code>{{ effect.matchName }}</code></small>
            </li>
          </ul>
        </details>
      </div>
    </template>
  </section>

</template>

<style scoped>
.panel { padding: 1rem; border: 1px solid #e1e5ea; border-radius: 0.6rem; background: #fff; }
.hosts { display: flex; gap: 0.4rem; margin-block-end: 0.8rem; }
.hosts button, .search input { padding: 0.35rem 0.6rem; border: 1px solid #e1e5ea; border-radius: 0.4rem; background: #fff; font: inherit; color: inherit; }
.hosts button[aria-pressed="true"] { color: #163f7c; background: #e7eefb; font-weight: 650; }
.search { display: block; margin-block-end: 0.8rem; }
.search input { max-width: 100%; box-sizing: border-box; }
ul { margin: 0; padding-inline-start: 1.1rem; }
.effect-meta { color: #586578; font-size: 0.875rem; }
.effect-groups { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr)); gap: 0.75rem 1.5rem; }
.effect-groups summary { margin-block-end: 0.4rem; font-weight: 650; }
.effect-list { max-block-size: 16rem; overflow-y: auto; overflow-wrap: anywhere; }
small { display: block; color: #586578; }
</style>
