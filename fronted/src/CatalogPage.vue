<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { date } from './catalogFormat.js'

const effects = ref(null)
const effectsError = ref(false)
const controller = new AbortController()
let timer

const effectGroups = computed(() => [
  { category: 'video_effect', label: '普通视频效果' },
  { category: 'video_transition', label: '视频过渡' },
].map((group) => ({
  ...group,
  items: effects.value?.filter((effect) => effect.category === group.category) ?? [],
})))

async function read(path) {
  const response = await fetch(path, { signal: controller.signal, cache: 'no-store' })
  if (!response.ok) throw new Error('Request failed')
  return response.json()
}

async function refresh() {
  try {
    const result = await read('/api/effects')
    if (!controller.signal.aborted) {
      effects.value = result
      effectsError.value = false
    }
  } catch {
    if (!controller.signal.aborted) effectsError.value = true
  } finally {
    if (!controller.signal.aborted) timer = setTimeout(refresh, 2000)
  }
}

onMounted(refresh)
onUnmounted(() => {
  controller.abort()
  clearTimeout(timer)
})
</script>

<template>
  <h1>数据总览</h1>
  <section class="panel" aria-labelledby="effects-heading">
    <h2 id="effects-heading">Premiere 效果目录</h2>
    <p v-if="effectsError" role="status">暂时无法刷新效果目录。</p>
    <p v-else-if="effects === null" role="status">正在读取效果目录…</p>
    <p v-else-if="!effects.length">暂无已同步的效果。</p>
    <template v-if="effects?.length">
      <p class="effect-meta">Premiere Pro {{ effects[0].premiere_version }} · 同步于 {{ date(effects[0].synced_at) }}</p>
      <div class="effect-groups">
        <div v-for="group in effectGroups" :key="group.category">
          <h3 :id="group.category">{{ group.label }}（{{ group.items.length }}）</h3>
          <ul v-if="group.items.length" class="effect-list" :aria-labelledby="group.category" tabindex="0">
            <li v-for="effect in group.items" :key="effect.name">{{ effect.name }}</li>
          </ul>
        </div>
      </div>
    </template>
  </section>

</template>

<style scoped>
.panel { padding: 1rem; border: 1px solid #e1e5ea; border-radius: 0.6rem; background: #fff; }
ul { margin: 0; padding-inline-start: 1.1rem; }
.effect-meta { color: #586578; font-size: 0.875rem; }
.effect-groups { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr)); gap: 0.75rem 1.5rem; }
.effect-groups h3 { margin: 0 0 0.4rem; font-size: 1rem; }
.effect-list { max-block-size: 16rem; overflow-y: auto; overflow-wrap: anywhere; }
</style>
