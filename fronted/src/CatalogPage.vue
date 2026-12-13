<script setup>
import { computed, ref, watch } from 'vue'
import { date } from './catalogFormat.js'

const effects = ref(null)
const effectsError = ref(false)
const host = ref('pr')
const search = ref('')

const effectGroups = computed(() => {
  const ae = host.value === 'ae'
  const labels = { video_effect: '普通视频效果', video_transition: '视频过渡' }
  const groups = new Map()
  const query = search.value.trim().toLocaleLowerCase()
  for (const effect of effects.value ?? []) {
    const name = ae ? effect.display_name : effect.name
    const category = effect.category || '未分类'
    if (query && ![name, effect.match_name, labels[category] ?? category].some((value) => value?.toLocaleLowerCase().includes(query))) continue
    if (!groups.has(category)) groups.set(category, { category, label: ae ? category : (labels[category] ?? category), items: [] })
    groups.get(category).items.push({ name, matchName: effect.match_name })
  }
  return [...groups.values()]
})

watch(host, (active, _, onCleanup) => {
  const controller = new AbortController()
  const path = active === 'ae' ? '/api/ae/effects' : '/api/effects'
  effects.value = null
  effectsError.value = false
  search.value = ''
  let timer

  async function refresh() {
    try {
      const response = await fetch(path, { signal: controller.signal, cache: 'no-store' })
      if (!response.ok) throw new Error('Request failed')
      const result = await response.json()
      if (controller.signal.aborted) return
      effects.value = result
      effectsError.value = false
    } catch {
      if (!controller.signal.aborted) effectsError.value = true
    } finally {
      if (!controller.signal.aborted) timer = setTimeout(refresh, 2000)
    }
  }

  refresh()
  onCleanup(() => {
    controller.abort()
    clearTimeout(timer)
  })
}, { immediate: true })
</script>

<template>
  <h1>数据总览</h1>
  <div class="hosts" aria-label="效果目录宿主" role="group">
    <button type="button" :aria-pressed="host === 'pr'" @click="host = 'pr'">Premiere Pro</button>
    <button type="button" :aria-pressed="host === 'ae'" @click="host = 'ae'">After Effects</button>
  </div>
  <section class="panel" aria-labelledby="effects-heading">
    <h2 id="effects-heading">{{ host === 'ae' ? 'After Effects' : 'Premiere' }} 效果目录</h2>
    <p v-if="effectsError" role="status">暂时无法刷新效果目录。</p>
    <p v-else-if="effects === null" role="status">正在读取效果目录…</p>
    <p v-else-if="!effects.length">暂无已同步的效果。</p>
    <template v-if="effects?.length">
      <p class="effect-meta">版本 {{ host === 'ae' ? effects[0].ae_version : effects[0].premiere_version }} · {{ effects.length }} 个效果 · 同步于 {{ date(effects[0].synced_at) }}</p>
      <label class="search">搜索效果 <input v-model="search" type="search" placeholder="名称、匹配名或类别"></label>
      <p v-if="!effectGroups.length" role="status">没有找到匹配的效果。</p>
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
