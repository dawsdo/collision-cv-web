import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { LiveStreamController, MAX_FAILURES_IN_A_ROW, RECONNECT_MS, RESULT_LIFETIME_MS } from '../liveStream'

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
  onFrameLost: vi.fn(),
  onStale: vi.fn(),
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

afterEach(() => {
  stream.disconnect()
  vi.useRealTimers()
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

it('reports results', () => {
  socket.receive('connect')
  socket.receive('detections', REPLY)
  expect(callbacks.onDetections).toHaveBeenCalledWith(REPLY, 0)
})

const BAD_REPLIES: [string, string, unknown, string][] = [
  ['a frame the server could not process', 'detection_error', { error: 'corrupt frame' }, 'Detection failed: corrupt frame'],
  ['a reply it cannot read', 'detections', { frame_id: 1 }, 'Unexpected reply from the server'],
]

it.each(BAD_REPLIES)('carries on after %s, and stops only after several in a row', (_, event, payload, message) => {
  socket.receive('connect')
  for (let i = 1; i < MAX_FAILURES_IN_A_ROW; i++) socket.receive(event, payload)
  expect(callbacks.onError).not.toHaveBeenCalled()
  expect(callbacks.onFrameLost).toHaveBeenCalledTimes(MAX_FAILURES_IN_A_ROW - 1)

  socket.receive('detections', REPLY) // a good one starts the count over
  for (let i = 1; i < MAX_FAILURES_IN_A_ROW; i++) socket.receive(event, payload)
  expect(callbacks.onError).not.toHaveBeenCalled()

  socket.receive(event, payload)
  expect(callbacks.onError).toHaveBeenCalledExactlyOnceWith(message)
})

it('says so at once if the backend was never there', () => {
  socket.receive('connect_error')
  expect(callbacks.onError).toHaveBeenCalledExactlyOnceWith(expect.stringContaining("Can't reach the backend"))
})

it('survives a short restart of the backend', () => {
  vi.useFakeTimers()
  socket.receive('connect')
  socket.receive('disconnect')
  socket.receive('connect_error')
  vi.advanceTimersByTime(RECONNECT_MS - 1)
  socket.receive('connect')
  vi.advanceTimersByTime(RECONNECT_MS * 2)
  expect(callbacks.onError).not.toHaveBeenCalled()
  expect(stream.sendFrame(jpeg, 1)).toBe('sent')
})

it('gives up when the backend stays away', () => {
  vi.useFakeTimers()
  socket.receive('connect')
  socket.receive('disconnect')
  vi.advanceTimersByTime(RECONNECT_MS)
  expect(callbacks.onError).toHaveBeenCalledExactlyOnceWith(expect.stringContaining("Can't reach the backend"))
})

it('reports a result as stale when no new one follows, such as when detection hangs', () => {
  vi.useFakeTimers()
  socket.receive('connect')
  socket.receive('detections', REPLY)
  vi.advanceTimersByTime(RESULT_LIFETIME_MS - 1)
  socket.receive('detections', REPLY) // a new result starts the wait over
  vi.advanceTimersByTime(RESULT_LIFETIME_MS - 1)
  expect(callbacks.onStale).not.toHaveBeenCalled()
  vi.advanceTimersByTime(1)
  expect(callbacks.onStale).toHaveBeenCalledOnce()
})

it('reports nothing after the session was ended on purpose', () => {
  vi.useFakeTimers()
  socket.receive('connect')
  socket.receive('detections', REPLY)
  stream.disconnect()
  vi.advanceTimersByTime(RECONNECT_MS * 2)
  expect(callbacks.onError).not.toHaveBeenCalled()
  expect(callbacks.onStale).not.toHaveBeenCalled()
})
