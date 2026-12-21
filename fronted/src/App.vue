<script setup lang="ts">
import { computed, defineAsyncComponent, onMounted, onUnmounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { setLanguage } from './i18n/index'
import { provideLifecycle } from './composables/useLifecycle'
import CatalogPage from './views/CatalogPage.vue'
import ProjectsPage from './views/ProjectsPage.vue'
import WorkspacePage from './views/WorkspacePage.vue'
import PromptsPage from './views/PromptsPage.vue'

const LayoutPage = defineAsyncComponent(() => import('./views/LayoutPage.vue'))
const { locale } = useI18n()
const hash = ref(window.location.hash)
const catalogRoute = computed(() => /^#\/data\/?$/.test(hash.value))
const layoutRoute = computed(() => hash.value.match(/^#\/layout(?:\/(pr|ae)\/([^/]+)\/([^/]+))?\/?$/))
const projectRoute = computed(() => hash.value.match(/^#\/(ae\/)?projects(?:\/([^/]+))?\/?$/))
const projectHost = computed(() => projectRoute.value?.[1] ? 'ae' : 'pr')
const promptsRoute = computed(() => /^#\/prompts\/?$/.test(hash.value))
const isWorkspacePage = computed(() => !projectRoute.value && !catalogRoute.value && !layoutRoute.value && !promptsRoute.value)
provideLifecycle(hash, isWorkspacePage)
function decodeRoutePart(value?: string) {
  if (!value) return undefined
  try {
    return decodeURIComponent(value)
  } catch {
    return value
  }
}
const projectId = computed(() => decodeRoutePart(projectRoute.value?.[2]))
const readHash = () => { hash.value = window.location.hash }

onMounted(() => window.addEventListener('hashchange', readHash))
onUnmounted(() => window.removeEventListener('hashchange', readHash))
</script>

<template>
  <header class="site-header">
    <a class="brand" href="#/">SimpleVideoEdit</a>
    <nav :aria-label="$t('nav.main')">
      <a href="#/" :aria-current="isWorkspacePage ? 'page' : undefined">{{ $t('nav.workspace') }}</a>
      <a href="#/projects" :aria-current="projectRoute ? 'page' : undefined">{{ $t('nav.projects') }}</a>
      <a href="#/layout" :aria-current="layoutRoute ? 'page' : undefined">{{ $t('nav.layout') }}</a>
      <a href="#/data" :aria-current="catalogRoute ? 'page' : undefined">{{ $t('nav.data') }}</a>
      <a href="#/prompts" :aria-current="promptsRoute ? 'page' : undefined">{{ $t('preference.managePrompts') }}</a>
    </nav>
    <select class="language" :aria-label="$t('nav.language')" :value="locale" @change="setLanguage(($event.target as HTMLSelectElement).value === 'en' ? 'en' : 'zh-CN')">
      <option value="zh-CN" lang="zh-CN">中文</option>
      <option value="en" lang="en">English</option>
    </select>
  </header>
  <main>
    <template v-if="projectRoute">
      <nav class="project-nav" :aria-label="$t('nav.projectHost')">
        <a href="#/projects" :aria-current="projectHost === 'pr' ? 'page' : undefined">Premiere Pro</a>
        <a href="#/ae/projects" :aria-current="projectHost === 'ae' ? 'page' : undefined">After Effects</a>
      </nav>
      <ProjectsPage :project-id="projectId" :host="projectHost" />
    </template>
    <LayoutPage v-else-if="layoutRoute" :key="hash" :initial-host="layoutRoute[1] === 'ae' ? 'ae' : layoutRoute[1] ? 'pr' : undefined"
      :initial-project-id="decodeRoutePart(layoutRoute[2])" :initial-item-id="decodeRoutePart(layoutRoute[3])" />
    <CatalogPage v-else-if="catalogRoute" />
    <PromptsPage v-else-if="promptsRoute" />
    <WorkspacePage v-else />
  </main>
</template>

<style>
:root {
  color: #192131;
  background: #f6f7fa;
  font-family: system-ui, sans-serif;
}
body { margin: 0; }
.site-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 1.5rem;
  padding: 0.85rem max(1rem, calc((100vw - 72rem) / 2));
  background: #fff;
  border-bottom: 1px solid #e1e5ea;
}
.site-header a { text-decoration: none; }
.brand { color: inherit; font-weight: 720; }
nav { display: flex; flex-wrap: wrap; gap: 0.4rem; }
.language { margin-inline-start: auto; border: 1px solid #ccd5e1; border-radius: 0.4rem; padding: 0.32rem 0.5rem; font: inherit; color: #192131; background: #fff; }
nav a { padding: 0.35rem 0.75rem; border-radius: 0.4rem; color: #465366; }
nav a[aria-current] { color: #163f7c; background: #e7eefb; font-weight: 650; }
.project-nav { margin-block-end: 1rem; }
main { max-width: 72rem; padding: 1.5rem 1rem 3rem; margin: auto; }
section { margin-block-end: 1.8rem; }
h1 { margin-block: 0.5rem 1rem; }
h2 { margin-block: 0.85rem; font-size: 1.2rem; }
a { color: #174e9d; }
button, summary { cursor: pointer; }
</style>
