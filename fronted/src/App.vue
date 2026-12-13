<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import CatalogPage from './CatalogPage.vue'
import ProjectsPage from './ProjectsPage.vue'
import WorkspacePage from './WorkspacePage.vue'

const hash = ref(window.location.hash)
const catalogRoute = computed(() => /^#\/data\/?$/.test(hash.value))
const projectRoute = computed(() => hash.value.match(/^#\/(ae\/)?projects(?:\/([^/]+))?\/?$/))
const projectHost = computed(() => projectRoute.value?.[1] ? 'ae' : 'pr')
const projectId = computed(() => {
  if (!projectRoute.value?.[2]) return null
  try {
    return decodeURIComponent(projectRoute.value[2])
  } catch {
    return projectRoute.value[2]
  }
})
const readHash = () => { hash.value = window.location.hash }

onMounted(() => window.addEventListener('hashchange', readHash))
onUnmounted(() => window.removeEventListener('hashchange', readHash))
</script>

<template>
  <header class="site-header">
    <a class="brand" href="#/">SimpleVideoEdit</a>
    <nav aria-label="主导航">
      <a href="#/" :aria-current="projectRoute || catalogRoute ? undefined : 'page'">工作间</a>
      <a href="#/projects" :aria-current="projectRoute ? 'page' : undefined">项目</a>
      <a href="#/data" :aria-current="catalogRoute ? 'page' : undefined">数据</a>
    </nav>
  </header>
  <main>
    <template v-if="projectRoute">
      <nav class="project-nav" aria-label="工程类型">
        <a href="#/projects" :aria-current="projectHost === 'pr' ? 'page' : undefined">Premiere Pro</a>
        <a href="#/ae/projects" :aria-current="projectHost === 'ae' ? 'page' : undefined">After Effects</a>
      </nav>
      <ProjectsPage :project-id="projectId" :host="projectHost" />
    </template>
    <CatalogPage v-else-if="catalogRoute" />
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
nav { display: flex; gap: 0.4rem; }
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
