import type { Detection, SceneFrame } from '../types/detections'
import { placePairs } from './pairs'

/** How long a warning stays up after its last frame, so a brief one can be read. */
export const WARNING_HOLD_MS = 1000

export type CollisionWarning = {
  key: string
  /** The two objects, for example "car #1 and person #2". */
  label: string
  /** Estimated seconds until the two meet, from the last frame that had this pair. */
  ttc: number
  seenAt: number
}

function describe(...pair: [Detection, Detection]): string {
  return pair
    .sort((a, b) => (a.id ?? 0) - (b.id ?? 0))
    .map(det => `${det.class} #${det.id}`)
    .join(' and ')
}

/** Combine a new frame's risks with recent ones that are still held. Soonest first. */
export function updateWarnings(previous: CollisionWarning[], frame: SceneFrame, now: number): CollisionWarning[] {
  const labels = new Map(previous.map(warning => [warning.key, warning.label]))
  const current = placePairs(frame.detections, frame.collisions).map(({ key, pair, a, b }) => ({
    key,
    // The detector can waver between classes, such as bus and car. Keep the name
    // a warning started with, so it doesn't flicker or get announced again.
    label: labels.get(key) ?? describe(a, b),
    ttc: pair.ttc,
    seenAt: now,
  }))
  const currentKeys = new Set(current.map(warning => warning.key))
  const held = previous.filter(
    warning => !currentKeys.has(warning.key) && now - warning.seenAt < WARNING_HOLD_MS,
  )
  return [...current, ...held].sort((a, b) => a.ttc - b.ttc)
}
