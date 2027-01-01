import { describe, expect, it } from 'vitest'
import { errorText, isLiveFrame, isUploadResponse } from '../parse'

const detection = { class: 'car', confidence: 0.9, bbox: [0, 0, 10, 10], id: 1 }
const pair = { id_a: 1, id_b: 2, center_distance: 20, box_gap: 5, is_close: true }
const risk = { id_a: 1, id_b: 2, closing_speed: 12, ttc: 0.8, risk: true }
const scene = { detections: [detection], proximity: [pair], collisions: [risk] }
const live = { ...scene, frame_id: 3, width: 640, height: 480, inference_time_ms: 12.5 }

describe('isLiveFrame', () => {
  it('accepts a full reply', () => {
    expect(isLiveFrame(live)).toBe(true)
  })

  it.each([
    ['nothing', undefined],
    ['a list', [live]],
    ['no collisions field', { ...live, collisions: undefined }],
    ['no proximity field', { ...live, proximity: undefined }],
    ['a risk without both ids', { ...live, collisions: [{ ...risk, id_a: undefined }] }],
    ['a risk without a speed', { ...live, collisions: [{ ...risk, closing_speed: undefined }] }],
    ['a short box', { ...live, detections: [{ ...detection, bbox: [0, 0, 10] }] }],
    ['a text id', { ...live, detections: [{ ...detection, id: '1' }] }],
    ['a time to contact that is not a number', { ...live, collisions: [{ ...risk, ttc: null }] }],
    ['a width that is not finite', { ...live, width: NaN }],
  ])('rejects %s', (_, value) => {
    expect(isLiveFrame(value)).toBe(false)
  })
})

describe('isUploadResponse', () => {
  const image = { type: 'image', width: 640, height: 480, detections: [{ ...detection, id: undefined }] }
  const video = { type: 'video', width: 640, height: 480, duration: 2, frames: [{ ...scene, timestamp: 0 }] }

  it('accepts image and video results', () => {
    expect(isUploadResponse(image)).toBe(true)
    expect(isUploadResponse(video)).toBe(true)
  })

  it('rejects an unknown type, a broken detection or a frame with no timestamp', () => {
    expect(isUploadResponse({ ...image, detections: [{ class: 'car' }] })).toBe(false)
    expect(isUploadResponse({ ...image, type: 'audio' })).toBe(false)
    expect(isUploadResponse({ ...video, frames: [scene] })).toBe(false)
  })
})

describe('errorText', () => {
  it('reads the message, or returns null if there is none', () => {
    expect(errorText({ error: 'No file provided' })).toBe('No file provided')
    expect(errorText({ error: 5 })).toBeNull()
    expect(errorText('oops')).toBeNull()
  })
})
