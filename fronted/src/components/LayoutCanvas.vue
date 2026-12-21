<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Konva from 'konva'
import { polygonCenter } from '../utils/layoutGeometry'
import type { Vertex } from '../utils/layoutGeometry'
import type { components } from '../composables/useApi/generated'

const props = withDefaults(defineProps<{
  width: number
  height: number
  regions: (components['schemas']['LayoutRegion'] & { center: ReturnType<typeof polygonCenter> })[]
  draft?: Vertex[] | null
  selected?: number | null
  disabled?: boolean
  maxHeight?: number
  label: string
}>(), { draft: null, selected: null, disabled: false, maxHeight: 600 })
const emit = defineEmits<{
  select: [index: number | null]
  'add-point': [point: Vertex]
  'change-region': [index: number, vertices: Vertex[]]
}>()
const frame = ref<HTMLDivElement | null>(null)
const container = ref<HTMLDivElement | null>(null)
const colors = ['#60a5fa', '#fbbf24', '#34d399', '#f472b6', '#a78bfa']
const viewportInset = 28
let stage: Konva.Stage | undefined
let layer: Konva.Layer | undefined
let resizeObserver: ResizeObserver | undefined
let availableWidth = 0

const round = (value: number) => Number(value.toFixed(2))

function render() {
  const drawingLayer = layer
  if (!stage || !drawingLayer || !availableWidth) return
  let left = 0, top = 0, right = props.width, bottom = props.height
  for (const vertices of [...props.regions.map((region) => region.vertices), props.draft ?? []]) {
    for (const [x, y] of vertices) {
      left = Math.min(left, x)
      top = Math.min(top, y)
      right = Math.max(right, x)
      bottom = Math.max(bottom, y)
    }
  }
  const inset = Math.min(viewportInset, availableWidth / 8)
  const scale = Math.min(
    (availableWidth / 2 - inset) / (right / 2 - left / 2),
    (props.maxHeight / 2 - inset) / (bottom / 2 - top / 2),
    2,
  )
  stage.size({
    width: Math.min(availableWidth, Math.ceil(right * scale - left * scale + 2 * inset)),
    height: Math.min(props.maxHeight, Math.ceil(bottom * scale - top * scale + 2 * inset)),
  })
  drawingLayer.setAttrs({ x: inset - left * scale, y: inset - top * scale, scaleX: scale, scaleY: scale })
  drawingLayer.destroyChildren()
  drawingLayer.add(new Konva.Rect({
    width: props.width, height: props.height, fill: '#6388b530', stroke: '#92aac8',
    strokeWidth: 1 / scale, listening: false,
  }))

  props.regions.forEach((region, index) => {
    const color = colors[index % colors.length]
    const vertices = region.vertices
    const selected = index === props.selected
    const interactive = !props.disabled && props.draft === null
    const polygon = new Konva.Line({
      points: vertices.flat(), closed: true, fill: `${color}${selected ? '60' : '32'}`, stroke: color,
      strokeWidth: (selected ? 2 : 1) / scale, listening: interactive, draggable: interactive,
    })
    const marker = new Konva.Circle({
      ...region.center, radius: (selected ? 4 : 3) / scale, fill: '#fff', stroke: '#101827',
      strokeWidth: 1.5 / scale, listening: false,
    })
    polygon.on('click tap', (event) => {
      event.cancelBubble = true
      emit('select', index)
    })
    polygon.on('dragmove', () => marker.position({
      x: region.center.x + polygon.x(), y: region.center.y + polygon.y(),
    }))
    polygon.on('dragend', () => {
      const { x, y } = polygon.position()
      emit('change-region', index, vertices.map(([vx, vy]) => [round(vx + x), round(vy + y)]))
    })
    drawingLayer.add(polygon)
    drawingLayer.add(marker)

    const [x, y] = vertices[0]
    drawingLayer.add(new Konva.Text({ x: x + 6 / scale, y: y + 6 / scale, text: region.name, fontSize: 12 / scale,
      fill: '#f8fafc', listening: false, shadowColor: '#111827', shadowBlur: 3 }))

    if (selected && interactive) {
      vertices.forEach(([x, y], vertexIndex) => {
        const handle = new Konva.Circle({ x, y, radius: 5 / scale, fill: '#fff', stroke: color,
          strokeWidth: 2 / scale, draggable: true })
        function moveVertex() {
          const next = vertices.map<Vertex>((point, i) => i === vertexIndex
            ? [round(handle.x()), round(handle.y())] : point)
          handle.position({ x: next[vertexIndex][0], y: next[vertexIndex][1] })
          polygon.points(next.flat())
          marker.position(polygonCenter(next))
          return next
        }
        handle.on('click tap', (event) => { event.cancelBubble = true })
        handle.on('dragmove', moveVertex)
        handle.on('dragend', () => emit('change-region', index, moveVertex()))
        drawingLayer.add(handle)
      })
    }
  })

  if (props.draft?.length) {
    drawingLayer.add(new Konva.Line({ points: props.draft.flat(), stroke: '#f8fafc', strokeWidth: 2 / scale, listening: false }))
    for (const [x, y] of props.draft) {
      drawingLayer.add(new Konva.Circle({ x, y, radius: 4 / scale, fill: '#f8fafc', listening: false }))
    }
  }
  drawingLayer.batchDraw()
}

onMounted(() => {
  if (!container.value || !frame.value) return
  stage = new Konva.Stage({ container: container.value })
  layer = new Konva.Layer()
  stage.add(layer)
  stage.on('click tap', () => {
    if (props.disabled) return
    if (props.draft === null) {
      emit('select', null)
      return
    }
    const point = layer?.getRelativePointerPosition()
    if (point) emit('add-point', [round(point.x), round(point.y)])
  })
  resizeObserver = new ResizeObserver(([entry]) => {
    if (availableWidth === entry.contentRect.width) return
    availableWidth = entry.contentRect.width
    render()
  })
  resizeObserver.observe(frame.value)
  render()
})

watch(() => [props.width, props.height, props.regions, props.draft, props.selected, props.disabled, props.maxHeight], render, { deep: true })
onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  stage?.destroy()
})
</script>

<template>
  <div ref="frame" class="canvas-frame">
    <div ref="container" class="canvas-surface" :class="{ drawing: draft !== null }" role="group" :aria-label="label" />
  </div>
</template>

<style scoped>
.canvas-frame { display: grid; justify-items: center; min-width: 0; padding: 0.75rem; background: #0f1624; border-radius: 0.65rem; }
.canvas-surface { background-color: #111c2c; background-image: linear-gradient(#ffffff0b 1px, transparent 1px), linear-gradient(90deg, #ffffff0b 1px, transparent 1px); background-size: 24px 24px; outline: 1px solid #5b7392; touch-action: none; }
.drawing { cursor: crosshair; }
</style>
