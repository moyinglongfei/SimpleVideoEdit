import { frameRateFromTicks, secondsToFrames, TICKS_PER_SECOND } from './timelineTime'

import type { components } from '../composables/useApi/generated'

type Schemas = components['schemas']
type LaneKind = 'video' | 'audio' | 'caption' | 'layer' | 'script'

export type TimelineMarker = { frame: number; label: string }
export type TimelineSpan = {
  id: string
  name: string
  startFrame: number
  endFrame: number
  transition?: boolean
  disabled?: boolean
}

export type TimelineLane = {
  id: string
  label: string
  name: string
  kind: LaneKind
  locked?: boolean
  muted?: boolean
  disabled?: boolean
  solo?: boolean
  spans: TimelineSpan[]
  markers: TimelineMarker[]
}

type TimelineData = {
  frameRate: number
  durationFrames: number
  displayStartFrame: number
  dropFrame: boolean
  lanes: TimelineLane[]
}

type SequenceSource = Pick<Schemas['Sequence'], 'timebase' | 'settings' | 'tracks' | 'transitions'>

const trackPrefixes: Record<string, string> = { video: 'V', audio: 'A', caption: 'C' }
const trackGroups: Record<string, number> = { caption: 0, video: 1, audio: 3 }

export function trackLabel(type: string, index: number | string) {
  return `${trackPrefixes[type] ?? type}${index}`
}

export function premiereTimeline(sequence: Partial<SequenceSource>, clips: readonly Schemas['Clip'][]): TimelineData | null {
  const frameTicks = Number(sequence.timebase)
  if (!Number.isFinite(frameTicks) || frameTicks <= 0) return null

  type Track = { type: string; index: number; lane: TimelineLane }
  const tracks = new Map<string, Track>()
  function getLane(type: string, index: number) {
    const id = `${type}:${index}`
    const existing = tracks.get(id)
    if (existing) return existing.lane
    const kind = type === 'video' || type === 'audio' || type === 'caption' ? type : 'layer'
    const lane: TimelineLane = { id, label: trackLabel(type, index), name: '', kind, spans: [], markers: [] }
    tracks.set(id, { type, index, lane })
    return lane
  }

  function ticks(value: string | number | null | undefined, seconds = NaN) {
    const exact = value == null || value === '' || (typeof value === 'string' && !value.trim()) ? NaN : Number(value)
    return Number.isFinite(exact) ? exact : seconds * TICKS_PER_SECOND
  }

  let durationFrames = 0
  function addSpan(lane: TimelineLane, item: { start_ticks?: string; end_ticks?: string; start_seconds: number; end_seconds: number },
    span: Omit<TimelineSpan, 'startFrame' | 'endFrame'>) {
    const startTicks = ticks(item.start_ticks, item.start_seconds)
    const endTicks = ticks(item.end_ticks, item.end_seconds)
    if (!Number.isFinite(startTicks) || !Number.isFinite(endTicks) || endTicks <= startTicks || endTicks <= 0) return
    const startFrame = Math.max(0, Math.round(startTicks / frameTicks))
    const endFrame = Math.max(startFrame + 1, Math.round(endTicks / frameTicks))
    lane.spans.push({ ...span, startFrame, endFrame })
    durationFrames = Math.max(durationFrames, endFrame)
    return startFrame
  }

  for (const [key, track] of Object.entries(sequence.tracks ?? {})) {
    const [type, index] = key.split(':')
    if (!type || !index || !Number.isInteger(Number(index))) continue
    const lane = getLane(type, Number(index))
    Object.assign(lane, { name: track.name, locked: track.locked, muted: track.muted })
  }
  for (const clip of clips) {
    addSpan(getLane(clip.track_type, clip.track_number), clip, {
      id: `clip:${clip.clip_id}`, name: clip.name, disabled: clip.properties?.disabled === true,
    })
  }
  for (const [id, transition] of Object.entries(sequence.transitions ?? {})) {
    const lane = getLane(transition.track_type, transition.track_number)
    const start = addSpan(lane, transition, { id: `transition:${id}`, name: transition.name, transition: true })
    if (start === undefined) continue
    const cut = ticks(transition.cut_ticks)
    const frame = Number.isFinite(cut) ? Math.round(cut / frameTicks)
      : transition.cut_frame == null ? NaN : start + transition.cut_frame
    if (Number.isFinite(frame)) lane.markers.push({ frame, label: transition.name })
  }

  const displayFormat = sequence.settings?.video_display_format
  const offset = ticks(sequence.settings?.zero_ticks, 0)
  const lanes = [...tracks.values()].sort((a, b) => (trackGroups[a.type] ?? 2) - (trackGroups[b.type] ?? 2)
    || a.type.localeCompare(b.type) || (a.type === 'audio' ? a.index - b.index : b.index - a.index))
  return { frameRate: frameRateFromTicks(frameTicks), durationFrames, displayStartFrame: Math.round(offset / frameTicks),
    dropFrame: displayFormat === 102 || displayFormat === 106, lanes: lanes.map(({ lane }) => lane) }
}

export function afterEffectsTimeline(comp: Schemas['Composition']): TimelineData | null {
  if (!Number.isFinite(comp.frame_rate) || comp.frame_rate <= 0) return null
  const frameAt = (seconds: number) => secondsToFrames(seconds, comp.frame_rate)
  const durationFrames = Math.max(0, frameAt(comp.duration_seconds))
  const lanes = [...(comp.layers ?? [])].sort((a, b) => a.index - b.index).map((layer): TimelineLane => {
    const inPoint = Math.min(layer.in_point_seconds, layer.out_point_seconds)
    const outPoint = Math.max(layer.in_point_seconds, layer.out_point_seconds)
    const startFrame = Math.max(0, frameAt(inPoint))
    const endFrame = Math.min(durationFrames, Math.max(startFrame + 1, frameAt(outPoint)))
    const id = String(layer.layer_id ?? `index:${layer.index}`)
    const markers = new Map<number, Set<string>>()
    for (const property of layer.animation ?? []) {
      for (const key of property.keyframes ?? []) {
        const frame = frameAt(key.time_seconds)
        if (!Number.isFinite(frame) || frame < 0 || frame >= durationFrames) continue
        const names = markers.get(frame) ?? new Set<string>()
        names.add(property.name)
        markers.set(frame, names)
      }
    }
    return { id, label: String(layer.index), name: layer.name, kind: layer.has_audio && layer.has_video === false ? 'audio' : 'layer',
      locked: layer.locked, muted: layer.has_audio === true && layer.audio_enabled === false,
      disabled: layer.enabled === false, solo: layer.solo,
      spans: outPoint > inPoint && outPoint > 0 && endFrame > startFrame
        ? [{ id, name: layer.name, startFrame, endFrame }] : [],
      markers: [...markers].map(([frame, names]) => ({ frame, label: [...names].join(' · ') })),
    }
  })
  return { frameRate: comp.frame_rate, durationFrames, displayStartFrame: frameAt(comp.display_start_seconds) || 0,
    dropFrame: comp.drop_frame, lanes }
}
