export type Vertex = [number, number]

export function polygonCenter(vertices: readonly Vertex[]) {
  if (!vertices.length) return { x: 0, y: 0 }

  const scale = vertices.reduce((max, [x, y]) => Math.max(max, Math.abs(x), Math.abs(y)), 1)
  const [originX, originY] = vertices[0].map((coordinate) => coordinate / scale)
  let [previousX, previousY] = vertices[vertices.length - 1]
  previousX = previousX / scale - originX
  previousY = previousY / scale - originY
  let twiceArea = 0, momentX = 0, momentY = 0
  let left = 0, right = 0, top = 0, bottom = 0, sumX = 0, sumY = 0

  for (const [px, py] of vertices) {
    const x = px / scale - originX, y = py / scale - originY
    const cross = previousX * y - x * previousY
    twiceArea += cross
    momentX += (previousX + x) * cross
    momentY += (previousY + y) * cross
    left = Math.min(left, x)
    right = Math.max(right, x)
    top = Math.min(top, y)
    bottom = Math.max(bottom, y)
    sumX += x
    sumY += y
    previousX = x
    previousY = y
  }

  if (Math.abs(twiceArea) > 1e-12 * (right - left) * (bottom - top)) {
    const x = momentX / (3 * twiceArea), y = momentY / (3 * twiceArea)
    if (left <= x && x <= right && top <= y && y <= bottom) {
      return { x: (originX + x) * scale, y: (originY + y) * scale }
    }
  }
  return { x: (sumX / vertices.length + originX) * scale, y: (sumY / vertices.length + originY) * scale }
}
