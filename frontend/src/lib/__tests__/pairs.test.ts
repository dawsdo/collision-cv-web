import { describe, expect, it } from 'vitest'
import type { Detection } from '../../types/detections'
import { boxCenter, placePairs } from '../pairs'

function det(id: number | undefined, bbox: Detection['bbox']): Detection {
  return { id, class: 'car', confidence: 0.9, bbox }
}

describe('placePairs', () => {
  const detections = [det(1, [0, 0, 20, 10]), det(2, [100, 50, 140, 70])]

  it('finds the middle of a box', () => {
    expect(boxCenter([0, 0, 20, 10])).toEqual({ x: 10, y: 5 })
  })

  it('places a pair on the centers of its two boxes', () => {
    const [placed] = placePairs(detections, [{ id_a: 1, id_b: 2 }])
    expect(placed.from).toEqual({ x: 10, y: 5 })
    expect(placed.to).toEqual({ x: 120, y: 60 })
  })

  it('gives a pair the same key whichever object the server lists first', () => {
    const [one] = placePairs(detections, [{ id_a: 1, id_b: 2 }])
    const [other] = placePairs(detections, [{ id_a: 2, id_b: 1 }])
    expect(one.key).toBe(other.key)
  })

  it('leaves out pairs with a missing or untracked object', () => {
    expect(placePairs(detections, [{ id_a: 1, id_b: 9 }])).toEqual([])
    expect(placePairs([det(undefined, [0, 0, 1, 1])], [{ id_a: 1, id_b: 2 }])).toEqual([])
  })
})
