import type { Detection } from '../types/detections'

export type Point = { x: number; y: number }

export type TrackPair = { id_a: number; id_b: number }

export type PlacedPair<P extends TrackPair> = {
  key: string
  pair: P
  a: Detection
  b: Detection
  from: Point
  to: Point
}

export function boxCenter([x1, y1, x2, y2]: Detection['bbox']): Point {
  return { x: (x1 + x2) / 2, y: (y1 + y2) / 2 }
}

/** Match each pair to its two detections. Pairs missing either one are left out. */
export function placePairs<P extends TrackPair>(detections: Detection[], pairs: P[]): PlacedPair<P>[] {
  if (pairs.length === 0) return []

  const byId = new Map<number, Detection>()
  for (const det of detections) {
    if (det.id != null) byId.set(det.id, det)
  }

  return pairs.flatMap(pair => {
    const a = byId.get(pair.id_a)
    const b = byId.get(pair.id_b)
    if (!a || !b) return []
    return [{
      // The server lists a pair in detection order, which can flip between frames.
      key: `${Math.min(pair.id_a, pair.id_b)}-${Math.max(pair.id_a, pair.id_b)}`,
      pair,
      a,
      b,
      from: boxCenter(a.bbox),
      to: boxCenter(b.bbox),
    }]
  })
}
