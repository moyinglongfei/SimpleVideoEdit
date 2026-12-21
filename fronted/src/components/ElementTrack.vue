<script setup lang="ts">
import Konva from 'konva'
import { onMounted, onUnmounted, ref, shallowRef } from 'vue'

const surface = ref<HTMLDivElement | null>(null)
const layer = shallowRef<Konva.Layer>()
let stage: Konva.Stage | undefined
let resize: ResizeObserver | undefined

onMounted(() => {
  const container = surface.value
  if (!container) return
  const view = new Konva.Stage({ container, width: container.clientWidth, height: 40 })
  const drawing = new Konva.Layer()
  view.add(drawing)
  layer.value = drawing
  stage = view
  resize = new ResizeObserver(() => view.width(container.clientWidth))
  resize.observe(container)
})

onUnmounted(() => {
  resize?.disconnect()
  stage?.destroy()
})
</script>

<template>
  <div ref="surface" class="element-track" />
  <slot v-if="layer" :layer="layer" />
</template>

<style scoped>
.element-track { position: absolute; inset: 4px 0; overflow: hidden; touch-action: pan-y; }
</style>
