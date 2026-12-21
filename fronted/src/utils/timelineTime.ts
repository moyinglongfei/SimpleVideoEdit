export const TICKS_PER_SECOND = 254_016_000_000

const fractionalRates = new Map([
  [23.976, 24_000 / 1001],
  [29.97, 30_000 / 1001],
  [59.94, 60_000 / 1001],
])

export function exactFrameRate(frameRate: number): number {
  return fractionalRates.get(frameRate) ?? frameRate
}

export function frameRateFromTicks(frameTicks: number): number {
  return TICKS_PER_SECOND / frameTicks
}

export function secondsToFrames(seconds: number, frameRate: number): number {
  const frameTicks = Math.floor(TICKS_PER_SECOND / exactFrameRate(frameRate))
  const ticks = Math.round(seconds * TICKS_PER_SECOND)
  return Math.floor((ticks + Math.floor(frameTicks / 2)) / frameTicks)
}

export function framesToSeconds(frames: number, frameRate: number): number {
  const frameTicks = Math.floor(TICKS_PER_SECOND / exactFrameRate(frameRate))
  return Number((frames * frameTicks / TICKS_PER_SECOND).toFixed(6))
}

export function frameTimecode(frame: number, frameRate: number, dropFrame = false): string {
  const exactRate = exactFrameRate(frameRate)
  const fps = Math.max(1, Math.round(exactRate))
  const usesDropFrame = dropFrame && (fps === 30 || fps === 60) && Math.abs(exactRate - fps * 1000 / 1001) < 1e-6
  let count = Math.abs(frame)
  if (usesDropFrame) {
    const drop = fps / 15
    const minute = fps * 60 - drop
    const tenMinutes = 10 * minute + drop
    count += 9 * drop * Math.floor(count / tenMinutes)
      + drop * Math.max(0, Math.floor((count % tenMinutes - drop) / minute))
  }
  const seconds = Math.floor(count / fps)
  const [hours, minutes, secs, frames] = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60, count % fps]
    .map((part) => String(part).padStart(2, '0'))
  return `${frame < 0 ? '-' : ''}${hours}:${minutes}:${secs}${usesDropFrame ? ';' : ':'}${frames}`
}
