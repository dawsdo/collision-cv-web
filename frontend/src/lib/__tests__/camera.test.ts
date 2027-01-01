import { afterEach, expect, it, vi } from 'vitest'
import { openCamera } from '../camera'

afterEach(() => vi.unstubAllGlobals())

it('reports a camera that stops by itself', async () => {
  const track = new EventTarget()
  const stream = { getVideoTracks: () => [track] }
  vi.stubGlobal('navigator', { mediaDevices: { getUserMedia: async () => stream } })

  const onLost = vi.fn()
  expect(await openCamera(onLost)).toBe(stream)
  expect(onLost).not.toHaveBeenCalled()
  track.dispatchEvent(new Event('ended'))
  expect(onLost).toHaveBeenCalledOnce()
})
