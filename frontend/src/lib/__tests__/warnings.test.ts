import { describe, expect, it } from 'vitest'
import type { CollisionRisk, Detection, SceneFrame } from '../../types/detections'
import { WARNING_HOLD_MS, updateWarnings } from '../warnings'

const CLASSES = ['car', 'person', 'bus']
const detections: Detection[] = CLASSES.map((name, i) => ({
  id: i + 1,
  class: name,
  confidence: 0.9,
  bbox: [i * 50, 0, i * 50 + 20, 20],
}))

function risk(id_a: number, id_b: number, ttc: number): CollisionRisk {
  return { id_a, id_b, ttc, closing_speed: 10, risk: true }
}

function frame(...collisions: CollisionRisk[]): SceneFrame {
  return { detections, proximity: [], collisions }
}

describe('updateWarnings', () => {
  it('names both objects, lowest id first', () => {
    const [warning] = updateWarnings([], frame(risk(2, 1, 0.8)), 0)
    expect(warning.label).toBe('car #1 and person #2')
    expect(warning.ttc).toBe(0.8)
  })

  it('puts the soonest contact first', () => {
    const warnings = updateWarnings([], frame(risk(1, 2, 1.2), risk(2, 3, 0.4)), 0)
    expect(warnings.map(w => w.ttc)).toEqual([0.4, 1.2])
  })

  it('updates a pair in place, even if its order flips', () => {
    const before = updateWarnings([], frame(risk(1, 2, 1.2)), 0)
    const after = updateWarnings(before, frame(risk(2, 1, 0.9)), 100)
    expect(after).toHaveLength(1)
    expect(after[0]).toMatchObject({ ttc: 0.9, seenAt: 100 })
  })

  it('keeps the name a warning started with when the detector changes its mind', () => {
    const before = updateWarnings([], frame(risk(1, 2, 1.2)), 0)
    const renamed = { ...frame(risk(1, 2, 0.9)), detections: detections.map(d => ({ ...d, class: 'truck' })) }
    expect(updateWarnings(before, renamed, 100)[0].label).toBe('car #1 and person #2')
  })

  it('holds a warning briefly after its last frame, then drops it', () => {
    const seen = updateWarnings([], frame(risk(1, 2, 0.5)), 0)
    const held = updateWarnings(seen, frame(), WARNING_HOLD_MS - 1)
    expect(held).toEqual(seen)
    expect(updateWarnings(held, frame(), WARNING_HOLD_MS)).toEqual([])
  })
})
