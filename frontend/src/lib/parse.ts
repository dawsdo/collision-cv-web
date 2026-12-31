// Runtime checks for data that comes from the backend. TypeScript's types are
// gone by the time the app runs, so a changed or broken payload has to be caught
// here instead of failing somewhere inside a component.
import type {
  CollisionRisk,
  Detection,
  LiveFrame,
  ProximityPair,
  SceneFrame,
  UploadResponse,
  VideoFrame,
} from '../types/detections'

type Fields = Record<string, unknown>

function isObject(value: unknown): value is Fields {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isNumber(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value)
}

function hasNumbers(value: unknown, ...names: string[]): value is Fields {
  return isObject(value) && names.every(name => isNumber(value[name]))
}

function isListOf<T>(value: unknown, isItem: (item: unknown) => item is T): value is T[] {
  return Array.isArray(value) && value.every(isItem)
}

function isDetection(value: unknown): value is Detection {
  return (
    hasNumbers(value, 'confidence') &&
    typeof value.class === 'string' &&
    isListOf(value.bbox, isNumber) &&
    value.bbox.length === 4 &&
    (value.id === undefined || isNumber(value.id))
  )
}

function isProximityPair(value: unknown): value is ProximityPair {
  return hasNumbers(value, 'id_a', 'id_b', 'center_distance', 'box_gap') && typeof value.is_close === 'boolean'
}

function isCollisionRisk(value: unknown): value is CollisionRisk {
  return hasNumbers(value, 'id_a', 'id_b', 'closing_speed', 'ttc') && typeof value.risk === 'boolean'
}

function isSceneFrame(value: unknown): value is SceneFrame {
  return (
    isObject(value) &&
    isListOf(value.detections, isDetection) &&
    isListOf(value.proximity, isProximityPair) &&
    isListOf(value.collisions, isCollisionRisk)
  )
}

function isVideoFrame(value: unknown): value is VideoFrame {
  return hasNumbers(value, 'timestamp') && isSceneFrame(value)
}

/** The message in an `{ error: "..." }` payload, or null if it has none. */
export function errorText(value: unknown): string | null {
  return isObject(value) && typeof value.error === 'string' ? value.error : null
}

export function isLiveFrame(value: unknown): value is LiveFrame {
  return hasNumbers(value, 'frame_id', 'width', 'height', 'inference_time_ms') && isSceneFrame(value)
}

export function isUploadResponse(value: unknown): value is UploadResponse {
  if (!hasNumbers(value, 'width', 'height')) return false
  if (value.type === 'image') return isListOf(value.detections, isDetection)
  return value.type === 'video' && isNumber(value.duration) && isListOf(value.frames, isVideoFrame)
}
