import { useRef, useState, useEffect, useCallback } from 'react'
import { openCamera } from '../lib/camera'

interface UseFrameCaptureOptions {
  enabled: boolean
  fps: number
  jpegQuality: number
  onFrame: (blob: Blob, frameId: number) => void
  /** Called with a message to show when the camera can't be started, or stops. */
  onError: (message: string) => void
}

interface UseFrameCaptureResult {
  videoRef: React.RefObject<HTMLVideoElement | null>
  isReady: boolean
  captureFPS: number
}

export function useFrameCapture({
  enabled,
  fps,
  jpegQuality,
  onFrame,
  onError,
}: UseFrameCaptureOptions): UseFrameCaptureResult {
  const videoRef = useRef<HTMLVideoElement>(null)
  const [isReady, setIsReady] = useState(false)
  const [captureFPS, setCaptureFPS] = useState(0)

  const streamRef = useRef<MediaStream | null>(null)
  const captureIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const fpsIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const frameIdRef = useRef(0)
  const fpsCountRef = useRef(0)
  const canvasRef = useRef<HTMLCanvasElement | null>(null)

  // Stable refs so changing a callback never restarts the camera
  const onFrameRef = useRef(onFrame)
  const onErrorRef = useRef(onError)
  useEffect(() => {
    onFrameRef.current = onFrame
    onErrorRef.current = onError
  }, [onFrame, onError])

  const stopCapture = useCallback(() => {
    if (captureIntervalRef.current) {
      clearInterval(captureIntervalRef.current)
      captureIntervalRef.current = null
    }
    if (fpsIntervalRef.current) {
      clearInterval(fpsIntervalRef.current)
      fpsIntervalRef.current = null
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(t => t.stop())
      streamRef.current = null
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null
    }
    fpsCountRef.current = 0
    setIsReady(false)
    setCaptureFPS(0)
  }, [])

  useEffect(() => {
    // Turning capture off runs the cleanup below, so there is nothing to stop here.
    if (!enabled) return

    // cancelled flag guards against getUserMedia resolving after unmount/disable
    let cancelled = false

    const onCameraLost = () => {
      if (cancelled) return
      cancelled = true // so that a play() still pending below reports nothing else
      stopCapture()
      onErrorRef.current('The camera stopped. Check that it is connected, then try again.')
    }

    async function start() {
      try {
        const stream = await openCamera(onCameraLost)
        if (cancelled) {
          stream.getTracks().forEach(t => t.stop())
          return
        }

        streamRef.current = stream

        const video = videoRef.current
        if (video) {
          video.srcObject = stream
          await video.play()
        }
        // The session can end while play() is pending; don't start timers after that.
        if (cancelled) return

        if (!canvasRef.current) {
          canvasRef.current = document.createElement('canvas')
        }

        setIsReady(true)

        captureIntervalRef.current = setInterval(() => {
          const vid = videoRef.current
          const canvas = canvasRef.current
          if (!vid || !canvas || vid.readyState < 2) return

          canvas.width = vid.videoWidth
          canvas.height = vid.videoHeight
          const ctx = canvas.getContext('2d')
          if (!ctx) return

          ctx.drawImage(vid, 0, 0)
          const id = frameIdRef.current++
          canvas.toBlob(
            blob => {
              if (blob) {
                fpsCountRef.current++
                onFrameRef.current(blob, id)
              }
            },
            'image/jpeg',
            jpegQuality,
          )
        }, 1000 / fps)

        // Rolling 1-second FPS counter
        fpsIntervalRef.current = setInterval(() => {
          setCaptureFPS(fpsCountRef.current)
          fpsCountRef.current = 0
        }, 1000)
      } catch (err) {
        if (cancelled) return
        let msg = 'Camera unavailable'
        if (err instanceof DOMException) {
          if (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError') {
            msg = 'Camera permission denied'
          } else if (err.name === 'NotFoundError' || err.name === 'DevicesNotFoundError') {
            msg = 'No camera found'
          } else if (err.name === 'NotReadableError' || err.name === 'TrackStartError') {
            msg = 'Camera is in use by another app'
          }
        }
        stopCapture()
        onErrorRef.current(msg)
      }
    }

    start()

    return () => {
      cancelled = true
      stopCapture()
    }
  }, [enabled, fps, jpegQuality, stopCapture])

  return { videoRef, isReady, captureFPS }
}
