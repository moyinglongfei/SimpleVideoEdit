<script setup lang="ts">
import { Application, Graphics, Text, TextStyle } from 'pixi.js'
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { exactFrameRate, frameTimecode } from '../utils/timelineTime'

import type { TimelineLane, TimelineSpan } from '../utils/timelineData'

const props = defineProps<{
  frameRate: number
  durationFrames: number
  displayStartFrame?: number
  dropFrame?: boolean
  lanes?: readonly TimelineLane[]
}>()
const frame = defineModel<number>({ default: 0 })
const emit = defineEmits<{ selectSpan: [id: string] }>()
const { t } = useI18n()
const slots = defineSlots<{
  scriptTrack?(props: { spans: TimelineSpan[]; firstVisibleFrame: number; pixelsPerFrame: number; inset: number; selectSpan: (span: TimelineSpan) => void }): unknown
  scriptSpan(props: { span: TimelineSpan }): unknown
  tracks(props: {
    frameToX: (frame: number) => number
    xToFrame: (x: number) => number
    firstVisibleFrame: number
    lastVisibleFrame: number
    pixelsPerFrame: number
  }): unknown
}>()

const rulerHeight = 34
const inset = 12
const maxScale = 40
const surface = ref<HTMLElement | null>(null)
const canvas = ref<HTMLElement | null>(null)
const rulerArea = ref<HTMLElement | null>(null)
const trackArea = ref<HTMLElement | null>(null)
const scrollbarWidth = ref(0)
const rulerOffset = ref(0)
const width = ref(0)
const height = ref(0)
const fromFrame = ref(0)
const zoom = ref(1)
const failed = ref(false)
const fps = computed(() => exactFrameRate(props.frameRate))
const frameCount = computed(() => Number.isFinite(fps.value) && fps.value > 0 && Number.isFinite(props.durationFrames)
  ? Math.max(0, Math.min(Number.MAX_SAFE_INTEGER, Math.floor(props.durationFrames))) : 0)
const lastFrame = computed(() => Math.max(0, frameCount.value - 1))
const current = computed(() => clampFrame(frame.value))
const availableWidth = computed(() => Math.max(1, width.value - inset * 2))
const fitScale = computed(() => Math.min(16, availableWidth.value / Math.max(1, frameCount.value * (slots.scriptTrack ? 1.1 : 1))))
const scale = computed(() => Math.min(maxScale, fitScale.value * zoom.value))
const framesInView = computed(() => availableWidth.value / scale.value)
const maxStart = computed(() => Math.min(lastFrame.value,
  Math.max(0, Math.ceil(frameCount.value - framesInView.value - 1e-7))))
const start = computed(() => Math.min(fromFrame.value, maxStart.value))
const end = computed(() => Math.min(lastFrame.value, Math.floor(start.value + framesInView.value)))
const visibleLanes = computed(() => {
  const rightEdge = Math.min(frameCount.value, start.value + framesInView.value)
  return (props.lanes ?? []).map((lane) => {
    const spans = lane.spans.filter((span) => span.endFrame > start.value && span.startFrame < rightEdge)
      .map((span) => {
        const left = frameToX(Math.max(span.startFrame, start.value))
        const right = frameToX(Math.min(span.endFrame, rightEdge))
        return { ...span, left, width: right - left }
      })
    const markers = lane.markers.filter((marker) => marker.frame >= start.value && marker.frame <= end.value)
    const states = [lane.locked && t('ui.locked'), lane.muted && t('ui.muted'),
      lane.disabled && t('ui.disabled'), lane.solo && t('timeline.solo')].filter(Boolean).join(' · ')
    return { ...lane, spans, markers, states }
  })
})

let app: Application | undefined
let resize: ResizeObserver | undefined
let pendingRender = 0
let disposed = false
let dragPointer: number | null = null
const ruler = new Graphics()
const playhead = new Graphics()
const labels: Text[] = []
const labelStyle = new TextStyle({ fontFamily: 'monospace', fontSize: 11, fill: 0xb9c8dc })

function clampFrame(value: number) {
  return Number.isFinite(value) ? Math.max(0, Math.min(lastFrame.value, Math.round(value))) : 0
}

function frameToX(value: number) {
  return inset + (value - start.value) * scale.value
}

function xToFrame(x: number) {
  return clampFrame(start.value + (x - inset) / scale.value)
}

function seek(value: number, reveal = false) {
  if (!frameCount.value) return
  const next = clampFrame(value)
  frame.value = next
  if (!reveal) return
  if (next < start.value) fromFrame.value = next
  if (next > end.value) fromFrame.value = Math.max(0, Math.ceil(next - framesInView.value))
}

function selectScriptSpan(span: TimelineSpan) {
  if (current.value < span.startFrame || current.value >= span.endFrame) seek(Math.max(start.value, span.startFrame))
  emit('selectSpan', span.id)
}

function zoomBy(multiplier: number) {
  const anchor = current.value >= start.value && current.value <= end.value
    ? current.value : start.value + framesInView.value / 2
  const relativeX = frameToX(anchor) - inset
  zoom.value = Math.max(1, Math.min(maxScale / fitScale.value, scale.value * multiplier / fitScale.value))
  fromFrame.value = Math.max(0, Math.min(maxStart.value, Math.round(anchor - relativeX / scale.value)))
}

function scrub(event: PointerEvent) {
  const bounds = (event.currentTarget as HTMLElement).getBoundingClientRect()
  const x = Math.max(inset, Math.min(bounds.width - inset, event.clientX - bounds.left))
  seek(Math.min(end.value, xToFrame(x)))
}

function beginScrub(event: PointerEvent) {
  if (!frameCount.value || dragPointer !== null || event.button !== 0) return
  const target = event.currentTarget as HTMLElement
  dragPointer = event.pointerId
  target.focus()
  target.setPointerCapture(event.pointerId)
  scrub(event)
}

function moveScrub(event: PointerEvent) {
  if (event.pointerId === dragPointer) scrub(event)
}

function endScrub(event: PointerEvent) {
  if (event.pointerId === dragPointer) dragPointer = null
}

function seekWithKey(event: KeyboardEvent) {
  const step = Math.max(1, Math.round(fps.value))
  switch (event.key) {
    case 'ArrowLeft': case 'ArrowDown': seek(current.value - 1, true); break
    case 'ArrowRight': case 'ArrowUp': seek(current.value + 1, true); break
    case 'PageUp': seek(current.value + step, true); break
    case 'PageDown': seek(current.value - step, true); break
    case 'Home': seek(0, true); break
    case 'End': seek(lastFrame.value, true); break
    default: return
  }
  event.preventDefault()
}

function render() {
  pendingRender = 0
  if (!app || !width.value || !height.value) return
  if (app.screen.width !== width.value || app.screen.height !== height.value) {
    app.renderer.resize(width.value, height.value)
  }
  ruler.clear()
  playhead.clear()
  let labelCount = 0
  if (frameCount.value) {
    const targetStep = Math.max(72, String(frameCount.value).length * 8 + 24) / scale.value
    const magnitude = 10 ** Math.max(0, Math.floor(Math.log10(targetStep)))
    const majorStep = ([1, 2, 5, 10].find((unit) => unit * magnitude >= targetStep) ?? 10) * magnitude
    const minorStep = [10, 5, 4, 2, 1].map((divisor) => majorStep / divisor)
      .find((step) => Number.isInteger(step) && step * scale.value >= 8) ?? majorStep
    const lastTick = Math.min(frameCount.value, start.value + framesInView.value)
    for (let tick = Math.ceil(start.value / minorStep) * minorStep; tick <= lastTick; tick += minorStep) {
      const x = Math.round(frameToX(tick))
      const major = tick % majorStep === 0
      const length = major ? 11 : 5
      ruler.rect(x, rulerHeight - length, 1, length).fill(major ? 0x8395ae : 0x516079)
      if (!major) continue
      let label = labels[labelCount]
      if (!label) {
        label = new Text({ style: labelStyle })
        labels.push(label)
        app.stage.addChildAt(label, app.stage.children.length - 1)
      }
      label.text = `${tick}f`
      label.position.set(x + 4, 5)
      label.visible = x + 4 + label.width < width.value
      labelCount++
    }
    if (current.value >= start.value && current.value <= end.value) {
      const x = Math.round(frameToX(current.value))
      playhead.rect(x, 23, 1, height.value - 23).fill(0x66b7ff)
      playhead.poly([x - 5, 20, x + 6, 20, x + 6, 27, x, 33, x - 5, 27]).fill(0x66b7ff)
    }
  }
  for (let index = labelCount; index < labels.length; index++) labels[index].visible = false
  app.render()
}

function scheduleRender() {
  if (app && !pendingRender) pendingRender = requestAnimationFrame(render)
}

watch(maxStart, (limit) => { fromFrame.value = Math.min(fromFrame.value, limit) })
watch([width, height, frameCount, start, scale, current], scheduleRender, { flush: 'post' })

onMounted(async () => {
  const view = surface.value
  const mount = canvas.value
  const rulerElement = rulerArea.value
  const trackElement = trackArea.value
  if (!view || !mount || !rulerElement || !trackElement) return
  const instance = new Application()
  try {
    await instance.init({ width: 1, height: 1, autoStart: false, autoDensity: true,
      backgroundAlpha: 0, resolution: window.devicePixelRatio || 1 })
  } catch {
    if (!disposed) failed.value = true
    return
  }
  app = instance
  app.stage.addChild(ruler, playhead)
  if (disposed) {
    app.destroy(true, { children: true })
    return
  }
  mount.appendChild(app.canvas)
  resize = new ResizeObserver(() => {
    scrollbarWidth.value = trackElement.offsetWidth - trackElement.clientWidth
    rulerOffset.value = rulerElement.offsetLeft
    width.value = rulerElement.clientWidth
    height.value = view.clientHeight
  })
  resize.observe(view)
  resize.observe(rulerElement)
  resize.observe(trackElement)
})

onUnmounted(() => {
  disposed = true
  resize?.disconnect()
  cancelAnimationFrame(pendingRender)
  app?.destroy(true, { children: true })
})
</script>

<template>
  <div class="timeline" :class="{ labeled: lanes !== undefined }" role="group" :aria-label="$t('timeline.label')">
    <div class="toolbar">
      <div class="position">
        <output>{{ frameCount ? frameTimecode(current + (displayStartFrame ?? 0), fps, dropFrame) : '—' }}</output>
        <span v-if="frameCount">{{ $t('timeline.frame', { frame: current }) }} · {{ $t('timeline.frameTotal', { count: frameCount }) }}</span>
      </div>
      <div class="zoom">
        <button type="button" :aria-label="$t('timeline.zoomOut')" :title="$t('timeline.zoomOut')"
          :disabled="failed || !frameCount || scale <= fitScale" @click="zoomBy(0.5)">−</button>
        <button type="button" :aria-label="$t('timeline.zoomIn')" :title="$t('timeline.zoomIn')"
          :disabled="failed || !frameCount || scale >= maxScale" @click="zoomBy(2)">+</button>
      </div>
    </div>
    <p v-if="failed" class="failure" role="alert">{{ $t('timeline.unavailable') }}</p>
    <div v-show="!failed" ref="surface" class="surface" :style="{ '--track-scrollbar': `${scrollbarWidth}px` }">
      <div class="ruler-row">
        <span v-if="lanes !== undefined" class="ruler-heading">{{ $t('timeline.rows') }}</span>
        <div ref="rulerArea" class="ruler" role="slider" :tabindex="frameCount > 0 ? 0 : undefined"
          :style="{ height: `${rulerHeight}px` }" :aria-label="$t('timeline.playhead')" :aria-disabled="!frameCount"
          :aria-valuemin="0" :aria-valuemax="lastFrame" :aria-valuenow="current"
          :aria-valuetext="$t('timeline.frame', { frame: current })"
          @pointerdown="beginScrub" @pointermove="moveScrub" @lostpointercapture="endScrub" @keydown="seekWithKey" />
      </div>
      <div ref="trackArea" class="tracks" :tabindex="lanes?.length ? 0 : undefined" :aria-label="$t('timeline.rows')">
        <slot name="tracks" :frame-to-x="frameToX" :x-to-frame="xToFrame" :first-visible-frame="start"
          :last-visible-frame="end" :pixels-per-frame="scale">
          <p v-if="lanes && !lanes.length" class="empty">{{ $t('timeline.empty') }}</p>
          <div v-for="lane in visibleLanes" :key="lane.id" class="lane" :data-kind="lane.kind">
            <div class="lane-heading" :title="[lane.label, lane.name, lane.states].filter(Boolean).join(' · ')">
              <strong>{{ lane.label }}</strong>
              <div v-if="lane.name || lane.states" class="lane-details">
                <span v-if="lane.name">{{ lane.name }}</span>
                <small v-if="lane.states">{{ lane.states }}</small>
              </div>
            </div>
            <div class="lane-content" :class="{ disabled: lane.disabled || lane.muted }">
              <slot v-if="lane.kind === 'script'" name="scriptTrack" :spans="lane.spans" :first-visible-frame="start"
                :pixels-per-frame="scale" :inset="inset" :select-span="selectScriptSpan" />
              <component :is="lane.kind === 'script' ? 'button' : 'div'" v-for="span in lane.spans" :key="span.id" class="span"
                :type="lane.kind === 'script' ? 'button' : undefined"
                :class="{ transition: span.transition, disabled: span.disabled, 'konva-label': lane.kind === 'script' && slots.scriptTrack }"
                :style="{ left: `${span.left}px`, width: `${span.width}px` }"
                :title="$t(span.transition ? 'timeline.transitionRange' : 'timeline.spanRange', { name: span.name, start: span.startFrame, end: span.endFrame - 1 })"
                @click="lane.kind === 'script' && selectScriptSpan(span)">
                <slot v-if="lane.kind === 'script'" name="scriptSpan" :span="span">{{ span.name }}</slot>
                <template v-else>{{ span.name }}</template>
              </component>
              <span v-for="(marker, index) in lane.markers" :key="index" class="marker"
                :style="{ left: `${frameToX(marker.frame)}px` }"
                :title="$t('timeline.marker', { label: marker.label, frame: marker.frame })" />
            </div>
          </div>
        </slot>
      </div>
      <div ref="canvas" class="canvas" :style="{ left: `${rulerOffset}px` }" aria-hidden="true" />
    </div>
    <div v-if="!failed && maxStart > 0" class="scroll">
      <input type="range" :aria-label="$t('timeline.scroll')" min="0" :max="maxStart" v-model.number="fromFrame">
    </div>
  </div>
</template>

<style scoped>
.timeline { --track-header: 0px; min-width: 0; margin-block: 0.75rem; overflow: hidden; border: 1px solid #344257; border-radius: 0.5rem; background: #192232; color: #dce8f7; }
.timeline.labeled { --track-header: clamp(6.5rem, 23%, 12rem); }
.toolbar, .position, .zoom { display: flex; align-items: center; gap: 0.65rem; }
.toolbar { justify-content: space-between; padding: 0.4rem 0.7rem; border-bottom: 1px solid #344257; }
.position { flex-wrap: wrap; font-size: 0.8rem; color: #b9c8dc; }
.position output { color: #88c9ff; font: 600 0.85rem monospace; }
.zoom { gap: 0.25rem; }
.zoom button { width: 1.75rem; height: 1.65rem; border: 1px solid #526483; border-radius: 0.25rem; background: #28364b; color: inherit; font: inherit; }
.zoom button:disabled { opacity: 0.45; cursor: default; }
.surface { position: relative; overflow: hidden; }
.ruler-row, .lane { display: grid; grid-template-columns: var(--track-header) minmax(0, 1fr); }
.ruler-row { padding-right: var(--track-scrollbar); background: #202d40; }
.ruler-heading, .ruler { border-bottom: 1px solid #344257; }
.ruler-heading { display: flex; align-items: center; padding: 0 0.65rem; border-right: 1px solid #344257; font-size: 0.75rem; color: #b9c8dc; background: #263449; }
.ruler { grid-column: 2; box-sizing: border-box; cursor: ew-resize; touch-action: none; }
.ruler:focus-visible { outline: 2px solid #88c9ff; outline-offset: -2px; }
.ruler[aria-disabled='true'] { cursor: default; }
.tracks { min-height: 3.5rem; max-height: 24rem; overflow: hidden auto; }
.tracks:focus-visible { outline: 2px solid #88c9ff; outline-offset: -2px; }
.lane { --span-color: #51487c; --span-edge: #8372b6; min-height: 2rem; border-bottom: 1px solid #344257; }
.lane[data-kind='video'] { --span-color: #2c547e; --span-edge: #4f86bc; }
.lane[data-kind='audio'] { --span-color: #295b50; --span-edge: #468f7b; }
.lane[data-kind='caption'] { --span-color: #6a4c72; --span-edge: #ae75aa; }
.lane[data-kind='script'] { --span-color: #184c62; --span-edge: #4ba1a9; min-height: 3.15rem; }
.lane:nth-child(even) { background: #1d283a; }
.lane-heading { display: flex; align-items: center; gap: 0.45rem; min-width: 0; padding: 0.2rem 0.65rem; border-right: 1px solid #344257; background: #222f43; font-size: 0.75rem; }
.lane-heading strong { color: #b8cde8; font-family: monospace; }
.lane-details { display: grid; min-width: 0; }
.lane-details > * { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.lane-details small { color: #b9c8dc; }
.lane-content { position: relative; min-width: 0; overflow: hidden; }
.span { position: absolute; inset-block: 4px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; text-indent: 0.3rem; border-radius: 0.2rem; box-shadow: inset 0 0 0 1px var(--span-edge); background: var(--span-color); font-size: 0.72rem; line-height: 1.3rem; }
button.span { display: flex; align-items: center; gap: 0.35rem; border: 0; padding: 0; color: inherit; text-align: start; text-indent: 0; }
button.span:hover, button.span:focus-visible { outline: 2px solid #a5e5ee; outline-offset: -2px; }
.span.konva-label { background: transparent; box-shadow: none; pointer-events: none; }
.span.transition { --span-edge: #d5ab6b; z-index: 1; inset-block-start: 3px; inset-block-end: auto; height: 0.55rem; background: #987047; color: transparent; }
.lane-content.disabled, .span.disabled { opacity: 0.55; }
.marker { position: absolute; z-index: 1; bottom: 4px; width: 6px; height: 6px; transform: translateX(-50%) rotate(45deg); background: #f6d189; box-shadow: 0 0 0 1px #263449; }
.empty { margin: 0; padding: 1rem; color: #b9c8dc; font-size: 0.8rem; }
.canvas { position: absolute; z-index: 2; inset: 0 var(--track-scrollbar) 0 0; pointer-events: none; }
.canvas :deep(canvas) { display: block; }
.scroll { display: flex; padding: 0.2rem 0.65rem; border-top: 1px solid #344257; }
.scroll input { width: 100%; margin: 0; accent-color: #66b7ff; }
.failure { margin: 0; padding: 0.75rem; }
</style>
