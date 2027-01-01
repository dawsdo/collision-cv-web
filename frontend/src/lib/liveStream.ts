import { io } from 'socket.io-client'
import type { Socket } from 'socket.io-client'
import { errorText, isLiveFrame } from './parse'
import type { LiveFrame } from '../types/detections'

// Payloads stay unknown until they have been checked.
interface ServerEvents {
  detections: (payload: unknown) => void
  frame_throttled: (payload: unknown) => void
  detection_error: (payload: unknown) => void
}

interface ClientEvents {
  frame: (payload: { frame_id: number; frame: ArrayBuffer }) => void
}

type LiveSocket = Socket<ServerEvents, ClientEvents>

interface LiveStreamCallbacks {
  onConnect: () => void
  onDisconnect: () => void
  onDetections: (frame: LiveFrame, latencyMs: number) => void
  /** A frame gave no result: the server turned it away or couldn't process it. */
  onFrameLost: () => void
  /** The last result is too old to describe the current video. */
  onStale: () => void
  /** The stream can't go on. Anything it can recover from isn't reported here. */
  onError: (error: string) => void
}

/** One bad frame is normal. This many in a row means something is really wrong. */
export const MAX_FAILURES_IN_A_ROW = 5

/** How long a lost connection may take to come back. Socket.IO keeps retrying. */
export const RECONNECT_MS = 10_000

/** How long a result stays current. A server that hangs sends no error to act on. */
export const RESULT_LIFETIME_MS = 2_000

const UNREACHABLE = "Can't reach the backend. Check that it's running, then try again."

/** "busy" and "offline" mean the frame was dropped, not queued. */
export type SendResult = 'sent' | 'busy' | 'offline'

/**
 * Sends webcam frames one at a time: while a frame waits for its reply, new ones
 * are turned away. That keeps end-to-end latency bounded by one frame.
 */
export class LiveStreamController {
  private socket: LiveSocket | null = null
  // When the frame that is waiting for a reply was sent, or null if none is.
  // Everything that ends the wait has to clear this, or no frame is sent again.
  private inFlightSince: number | null = null
  private failuresInARow = 0
  // Runs while a lost connection may still come back, and is null otherwise.
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null
  // Runs from each result until it is too old to show.
  private staleTimer: ReturnType<typeof setTimeout> | undefined
  private readonly serverUrl: string
  private readonly callbacks: LiveStreamCallbacks

  constructor(serverUrl: string, callbacks: LiveStreamCallbacks) {
    this.serverUrl = serverUrl
    this.callbacks = callbacks
  }

  connect(): void {
    this.socket = io(this.serverUrl, {
      forceNew: true,
      transports: ['polling', 'websocket'],
    })
    this.socket.on('connect', () => {
      this.stopReconnectTimer()
      this.failuresInARow = 0
      this.callbacks.onConnect()
    })
    this.socket.on('disconnect', () => {
      this.inFlightSince = null
      clearTimeout(this.staleTimer)
      this.reconnectTimer = setTimeout(() => this.callbacks.onError(UNREACHABLE), RECONNECT_MS)
      this.callbacks.onDisconnect()
    })
    this.socket.on('connect_error', () => {
      // Without the timer there was no connection to lose: the backend isn't running.
      if (this.reconnectTimer === null) this.callbacks.onError(UNREACHABLE)
    })
    this.socket.on('detections', payload => {
      const latencyMs = this.inFlightSince === null ? 0 : performance.now() - this.inFlightSince
      this.inFlightSince = null
      if (!isLiveFrame(payload)) {
        this.frameFailed('Unexpected reply from the server')
        return
      }
      this.failuresInARow = 0
      clearTimeout(this.staleTimer)
      this.staleTimer = setTimeout(() => this.callbacks.onStale(), RESULT_LIFETIME_MS)
      this.callbacks.onDetections(payload, latencyMs)
    })
    this.socket.on('frame_throttled', () => {
      this.inFlightSince = null
      this.callbacks.onFrameLost()
    })
    this.socket.on('detection_error', payload => {
      this.inFlightSince = null
      this.frameFailed(`Detection failed: ${errorText(payload) ?? 'unknown error'}`)
    })
  }

  disconnect(): void {
    this.socket?.disconnect()
    this.socket = null
    this.inFlightSince = null
    // After disconnecting, because that starts the timer.
    this.stopReconnectTimer()
  }

  private frameFailed(message: string): void {
    this.failuresInARow++
    if (this.failuresInARow >= MAX_FAILURES_IN_A_ROW) this.callbacks.onError(message)
    else this.callbacks.onFrameLost()
  }

  private stopReconnectTimer(): void {
    if (this.reconnectTimer !== null) clearTimeout(this.reconnectTimer)
    this.reconnectTimer = null
  }

  sendFrame(jpegBlob: Blob, frameId: number): SendResult {
    if (!this.socket?.connected) return 'offline'
    if (this.inFlightSince !== null) return 'busy'
    this.inFlightSince = performance.now()
    void this.emitFrame(this.socket, jpegBlob, frameId)
    return 'sent'
  }

  private async emitFrame(socket: LiveSocket, jpegBlob: Blob, frameId: number): Promise<void> {
    const buffer = await jpegBlob.arrayBuffer()
    // Checked again after the wait: emitting while disconnected would queue the
    // frame and deliver it late, once the connection is back.
    if (socket.connected) socket.emit('frame', { frame_id: frameId, frame: buffer })
  }
}
