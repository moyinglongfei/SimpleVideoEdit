<script setup lang="ts">
import Konva from 'konva'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { framesToSeconds } from '../utils/timelineTime'

import type { components } from '../composables/useApi/generated'

type Schemas = components['schemas']

const props = withDefaults(defineProps<{
  element: Schemas['ProjectElement'] | Schemas['ScriptItem']
  frameRate: number
  pixelsPerFrame?: number
  layer?: Konva.Layer
  firstVisibleFrame?: number
  inset?: number
  fixedStart?: boolean
  disabled?: boolean
}>(), { pixelsPerFrame: 1, firstVisibleFrame: 0, inset: 0, fixedStart: false, disabled: false })
const startFrame = defineModel<number>('startFrame', { default: 0 })
const durationFrames = defineModel<number>('durationFrames', { default: 40 })
const emit = defineEmits<{
  change: [time: { placement_seconds: number; duration_seconds: number }]
  select: []
}>()

const size = 40
const surface = ref<HTMLDivElement | null>(null)
const scale = computed(() => Number.isFinite(props.pixelsPerFrame) && props.pixelsPerFrame > 0 ? props.pixelsPerFrame : 1)
let stage: Konva.Stage | undefined
let block: Konva.Rect | undefined
let leftEdge: Konva.Line | undefined
let rightEdge: Konva.Line | undefined
let resize: ResizeObserver | undefined

let start = 0
let end = 40

const frameToX = (frame: number) => props.inset + (frame - props.firstVisibleFrame) * scale.value
const xToFrame = (x: number) => Math.round(props.firstVisibleFrame + (x - props.inset) / scale.value)

function draw() {
  if (!block || !leftEdge || !rightEdge) return
  const left = frameToX(start)
  const right = frameToX(end)
  const width = right - left
  block.setAttrs({ x: left, width })
  const hitWidth = Math.min(12, width / 2)
  leftEdge.setAttrs({ x: left, hitStrokeWidth: hitWidth })
  rightEdge.setAttrs({ x: right, hitStrokeWidth: hitWidth })
}

function syncPosition() {
  if (block?.isDragging() || leftEdge?.isDragging() || rightEdge?.isDragging()) return
  start = Number.isFinite(startFrame.value) ? Math.max(0, Math.round(startFrame.value)) : 0
  end = start + (Number.isFinite(durationFrames.value) ? Math.max(1, Math.round(durationFrames.value)) : 1)
  draw()
}

function commit() {
  if (startFrame.value === start && durationFrames.value === end - start) return
  startFrame.value = start
  durationFrames.value = end - start
  if (Number.isFinite(props.frameRate) && props.frameRate > 0) {
    emit('change', {
      placement_seconds: framesToSeconds(start, props.frameRate),
      duration_seconds: framesToSeconds(end - start, props.frameRate),
    })
  }
}

watch([startFrame, durationFrames, scale, () => props.firstVisibleFrame, () => props.inset], syncPosition)
watch(() => props.disabled, (disabled) => {
  block?.draggable(!disabled && !props.fixedStart)
  leftEdge?.draggable(!disabled && !props.fixedStart)
  rightEdge?.draggable(!disabled)
  if (!disabled) syncPosition()
})

onMounted(() => {
  const container = surface.value
  if (!container && !props.layer) return
  const layer = props.layer ?? new Konva.Layer()
  const view = props.layer?.getStage() ?? new Konva.Stage({ container: container!, width: container!.clientWidth, height: size })
  const rect = new Konva.Rect({
    width: size,
    height: size,
    fill: '#3d7ca8',
    draggable: !props.fixedStart && !props.disabled,
    dragBoundFunc(position) {
      const lastFrame = Math.max(0, Math.floor(view.width() / scale.value) - (end - start))
      const frame = Math.max(0, Math.min(lastFrame, xToFrame(position.x)))
      return { x: frameToX(frame), y: 0 }
    },
  })
  rect.on('dragmove', () => {
    const length = end - start
    start = xToFrame(rect.x())
    end = start + length
    draw()
  })
  rect.on('dragend', commit)
  rect.on('click tap', () => { if (!props.disabled) emit('select') })

  function makeEdge(left: boolean) {
    const edge = new Konva.Line({
      points: [0, 0, 0, size],
      stroke: '#91c0df',
      strokeWidth: 2,
      visible: !left || !props.fixedStart,
      draggable: !props.disabled && (!left || !props.fixedStart),
      dragBoundFunc(position) {
        const frame = xToFrame(position.x)
        const boundary = left ? Math.max(0, Math.min(end - 1, frame))
          : Math.max(start + 1, props.layer ? frame : Math.min(Math.floor(view.width() / scale.value), frame))
        return { x: frameToX(boundary), y: 0 }
      },
    })
    edge.on('dragmove', () => {
      const frame = xToFrame(edge.x())
      if (left) start = frame
      else end = frame
      draw()
    })
    edge.on('dragend', commit)
    edge.on('mouseenter', () => { view.container().style.cursor = 'ew-resize' })
    edge.on('mouseleave', () => { view.container().style.cursor = '' })
    return edge
  }

  leftEdge = makeEdge(true)
  rightEdge = makeEdge(false)
  layer.add(rect, leftEdge, rightEdge)
  rect.moveToBottom()
  if (!props.layer) {
    view.add(layer)
    stage = view
  }
  block = rect
  syncPosition()

  if (container) {
    resize = new ResizeObserver(() => { view.width(container.clientWidth) })
    resize.observe(container)
  }
})

onBeforeUnmount(() => {
  resize?.disconnect()
  block?.destroy()
  leftEdge?.destroy()
  rightEdge?.destroy()
  stage?.destroy()
})
</script>

<template>
  <div v-if="!layer" ref="surface" class="element-block" :style="{ height: `${size}px` }"
    :data-element-id="'element_id' in element ? element.element_id : element.script_item_id" />
</template>

<style scoped>
.element-block {
  width: 100%;
  min-width: 0;
  overflow: hidden;
  touch-action: pan-y;
}
</style>
