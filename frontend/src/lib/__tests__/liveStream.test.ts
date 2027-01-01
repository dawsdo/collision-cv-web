import { beforeEach, expect, it, vi } from 'vitest'
import { LiveStreamController } from '../liveStream'

/** Stands in for a Socket.IO connection. The test plays the server's part. */
class FakeSocket {
  connected = false
  sent: unknown[] = []
  private handlers: Record<string, (payload?: unknown) => void> = {}

  on(event: string, handler: (payload?: unknown) => void) {
    this.handlers[event] = handler
  }

  emit(event: string, payload: { frame_id: number }) {
    this.sent.push([event, payload.frame_id])
  }

  disconnect() {
    this.receive('disconnect')
  }

  receive(event: string, payload?: unknown) {
    if (event === 'connect') this.connected = true
    if (event === 'disconnect') this.connected = false
    this.handlers[event]?.(payload)
  }
}

let socket: FakeSocket
vi.mock('socket.io-client', () => ({ io: () => socket }))

const REPLY = {
  frame_id: 1,
  detections: [],
  proximity: [],
  collisions: [],
  width: 640,
  height: 480,
  inference_time_ms: 5,
}
const callbacks = {
  onConnect: vi.fn(),
  onDisconnect: vi.fn(),
  onDetections: vi.fn(),
  onThrottled: vi.fn(),
  onError: vi.fn(),
}
const jpeg = new Blob(['jpeg'])
let stream: LiveStreamController

beforeEach(() => {
  vi.clearAllMocks()
  socket = new FakeSocket()
  stream = new LiveStreamController('http://localhost:5000', callbacks)
  stream.connect()
})

it('drops frames captured before the connection is up, then sends', async () => {
  expect(stream.sendFrame(jpeg, 0)).toBe('offline')
  socket.receive('connect')
  expect(stream.sendFrame(jpeg, 1)).toBe('sent')
  await vi.waitFor(() => expect(socket.sent).toEqual([['frame', 1]]))
})

it('sends one frame at a time', () => {
  socket.receive('connect')
  expect(stream.sendFrame(jpeg, 1)).toBe('sent')
  expect(stream.sendFrame(jpeg, 2)).toBe('busy')
})

it.each([
  ['a result', 'detections', REPLY],
  ['being turned away', 'frame_throttled', { frame_id: 1, reason: 'rate' }],
  ['an error', 'detection_error', { frame_id: 1, error: 'corrupt frame' }],
  ['a reply it cannot read', 'detections', { frame_id: 1 }],
])('sends the next frame after %s', (_, event, payload) => {
  socket.receive('connect')
  stream.sendFrame(jpeg, 1)
  socket.receive(event, payload)
  expect(stream.sendFrame(jpeg, 2)).toBe('sent')
})

it('sends again after losing the connection with a frame in flight', () => {
  socket.receive('connect')
  stream.sendFrame(jpeg, 1)
  socket.receive('disconnect')
  expect(stream.sendFrame(jpeg, 2)).toBe('offline')
  socket.receive('connect')
  expect(stream.sendFrame(jpeg, 3)).toBe('sent')
})

it('does not queue a frame if the connection drops while it is being read', async () => {
  socket.receive('connect')
  stream.sendFrame(jpeg, 1)
  socket.receive('disconnect')
  await new Promise(resolve => setTimeout(resolve, 20))
  expect(socket.sent).toEqual([])
})

it('reports results, and errors in words', () => {
  socket.receive('connect')
  socket.receive('detections', REPLY)
  expect(callbacks.onDetections).toHaveBeenCalledWith(REPLY, 0)
  socket.receive('detection_error', { frame_id: 1, error: 'corrupt frame' })
  expect(callbacks.onError).toHaveBeenLastCalledWith('Detection failed: corrupt frame')
  socket.receive('detections', { frame_id: 1 })
  expect(callbacks.onError).toHaveBeenLastCalledWith('Unexpected reply from the server')
})
