import { io, Socket } from 'socket.io-client'
import type { Detection } from '../types/detections'

interface LiveStreamCallbacks {
  onConnect: () => void
  onDisconnect: () => void
  onDetections: (data: {
    frame_id: number
    detections: Detection[]
    width: number
    height: number
    inference_time_ms: number
  }, latencyMs: number) => void
  /** The server turned the frame away without processing it. */
  onThrottled: () => void
  onError: (error: string) => void
}

/** "busy" and "offline" mean the frame was dropped, not queued. */
export type SendResult = 'sent' | 'busy' | 'offline'

/**
 * Sends webcam frames one at a time: while a frame waits for its reply, new ones
 * are turned away. That keeps end-to-end latency bounded by one frame.
 */
export class LiveStreamController {
  private socket: Socket | null = null
  // When the frame that is waiting for a reply was sent, or null if none is.
  // Everything that ends the wait has to clear this, or no frame is sent again.
  private inFlightSince: number | null = null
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
    this.socket.on('connect', () => this.callbacks.onConnect())
    this.socket.on('disconnect', () => {
      this.inFlightSince = null
      this.callbacks.onDisconnect()
    })
    this.socket.on('connect_error', (err: Error) => this.callbacks.onError(err.message))
    this.socket.on('detections', (data) => {
      const latencyMs = this.inFlightSince === null ? 0 : performance.now() - this.inFlightSince
      this.inFlightSince = null
      this.callbacks.onDetections(data, latencyMs)
    })
    this.socket.on('frame_throttled', () => {
      this.inFlightSince = null
      this.callbacks.onThrottled()
    })
    this.socket.on('detection_error', (data: { frame_id: number; error: string }) => {
      this.inFlightSince = null
      this.callbacks.onError(`Frame ${data.frame_id}: ${data.error}`)
    })
  }

  disconnect(): void {
    this.socket?.disconnect()
    this.socket = null
    this.inFlightSince = null
  }

  sendFrame(jpegBlob: Blob, frameId: number): SendResult {
    if (!this.socket?.connected) return 'offline'
    if (this.inFlightSince !== null) return 'busy'
    this.inFlightSince = performance.now()
    void this.emitFrame(this.socket, jpegBlob, frameId)
    return 'sent'
  }

  private async emitFrame(socket: Socket, jpegBlob: Blob, frameId: number): Promise<void> {
    const buffer = await jpegBlob.arrayBuffer()
    // Checked again after the wait: emitting while disconnected would queue the
    // frame and deliver it late, once the connection is back.
    if (socket.connected) socket.emit('frame', { frame_id: frameId, frame: buffer })
  }
}
