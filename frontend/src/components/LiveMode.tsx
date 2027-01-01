import { useState, useEffect, useRef, useCallback } from 'react'
import { motion, useReducedMotion } from 'framer-motion'
import LiveWarnings from './LiveWarnings'
import OverlayKey from './OverlayKey'
import SceneOverlay from './SceneOverlay'
import { API_URL } from '../config'
import { LiveStreamController } from '../lib/liveStream'
import { useFrameCapture } from '../hooks/useFrameCapture'
import { updateWarnings } from '../lib/warnings'
import type { CollisionWarning } from '../lib/warnings'
import type { LiveFrame } from '../types/detections'

const FPS = 10
const JPEG_QUALITY = 0.7

type LiveState = 'idle' | 'active' | 'error'

export default function LiveMode() {
  const [liveState, setLiveState] = useState<LiveState>('idle')
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [capturing, setCapturing] = useState(false)
  const reduceMotion = useReducedMotion()

  const [connected, setConnected] = useState(false)
  const [latestFrame, setLatestFrame] = useState<LiveFrame | null>(null)
  const [warnings, setWarnings] = useState<CollisionWarning[]>([])
  const [detectionFPS, setDetectionFPS] = useState(0)
  const [latencyMs, setLatencyMs] = useState<number | null>(null)
  const [droppedFrames, setDroppedFrames] = useState(0)

  const controllerRef = useRef<LiveStreamController | null>(null)
  const detectionCountRef = useRef(0)
  const detectionFpsIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const droppedCountRef = useRef(0)

  const handleFrame = useCallback((blob: Blob, frameId: number) => {
    if (controllerRef.current?.sendFrame(blob, frameId) === 'busy') droppedCountRef.current++
  }, [])

  // Old boxes and warnings would look current over the moving video.
  const clearScene = useCallback(() => {
    setLatestFrame(null)
    setWarnings([])
  }, [])

  const stopEverything = useCallback(() => {
    setCapturing(false)
    controllerRef.current?.disconnect()
    controllerRef.current = null
    if (detectionFpsIntervalRef.current) {
      clearInterval(detectionFpsIntervalRef.current)
      detectionFpsIntervalRef.current = null
    }
    detectionCountRef.current = 0
    droppedCountRef.current = 0
    setConnected(false)
    clearScene()
    setDetectionFPS(0)
    setLatencyMs(null)
    setDroppedFrames(0)
  }, [clearScene])

  const failWith = useCallback((message: string) => {
    stopEverything()
    setErrorMsg(message)
    setLiveState('error')
  }, [stopEverything])

  const { videoRef, isReady, captureFPS } = useFrameCapture({
    enabled: capturing,
    fps: FPS,
    jpegQuality: JPEG_QUALITY,
    onFrame: handleFrame,
    onError: failWith,
  })

  // Clean up everything on unmount (handles tab switches)
  useEffect(() => {
    return () => {
      stopEverything()
    }
  }, [stopEverything])

  const handleStart = () => {
    setLiveState('active')
    setCapturing(true)

    const controller = new LiveStreamController(API_URL, {
      onConnect: () => setConnected(true),
      onDisconnect: () => {
        setConnected(false)
        clearScene()
      },
      onStale: clearScene,
      onFrameLost: () => {
        droppedCountRef.current++
      },
      onDetections: (data, latency) => {
        detectionCountRef.current++
        const now = performance.now()
        setLatencyMs(Math.round(latency))
        setLatestFrame(data)
        setWarnings(previous => updateWarnings(previous, data, now))
      },
      onError: failWith,
    })
    controller.connect()
    controllerRef.current = controller

    detectionFpsIntervalRef.current = setInterval(() => {
      setDetectionFPS(detectionCountRef.current)
      detectionCountRef.current = 0
      setDroppedFrames(droppedCountRef.current)
    }, 1000)
  }

  const handleStop = () => {
    stopEverything()
    setLiveState('idle')
  }

  if (liveState === 'idle') {
    return (
      <div className="live-mode-card">
        <p className="live-mode-card__title">Live Detection</p>
        <p className="live-mode-card__desc">
          Webcam detection, tracking and collision warnings · YOLOv8 · 10 FPS capture
        </p>
        <motion.button
          className="live-btn live-btn--primary"
          onClick={handleStart}
          whileHover={{ scale: 1.02 }}
          whileTap={{ scale: 0.98 }}
          transition={{ duration: 0.1 }}
        >
          Begin
        </motion.button>
      </div>
    )
  }

  if (liveState === 'error') {
    return (
      <div className="live-mode-card live-mode-card--error">
        <p className="live-mode-card__title">Live Detection</p>
        <p className="live-mode-card__error" role="alert">{errorMsg ?? 'An unknown error occurred.'}</p>
        <button
          className="live-btn live-btn--secondary"
          onClick={() => {
            setErrorMsg(null)
            setLiveState('idle')
          }}
        >
          Try again
        </button>
      </div>
    )
  }

  // Active state
  return (
    <div className="live-mode-active">
      <div className="live-stats">
        <div className="live-stat">
          <span className="live-stat__label">Status</span>
          <span className="live-stat__val">
            <motion.span
              className="live-stat__dot"
              style={{ background: connected ? '#4ade80' : '#f59e0b' }}
              animate={connected && !reduceMotion ? {
                boxShadow: [
                  '0 0 0 0 rgba(74,222,128,0)',
                  '0 0 0 6px rgba(74,222,128,0.2)',
                  '0 0 0 12px rgba(74,222,128,0)',
                ],
              } : {}}
              transition={{ duration: 2, repeat: Infinity, ease: 'easeOut' }}
            />
            {connected ? 'Online' : 'Connecting'}
          </span>
        </div>
        <div className="live-stat">
          <span className="live-stat__label">Capture</span>
          <span className="live-stat__val">{captureFPS} fps</span>
        </div>
        <div className="live-stat">
          <span className="live-stat__label">Detection</span>
          <span className="live-stat__val">{detectionFPS} fps</span>
        </div>
        {latencyMs != null && (
          <div className="live-stat">
            <span className="live-stat__label">Latency</span>
            <span className="live-stat__val">{latencyMs}ms</span>
          </div>
        )}
        <div className="live-stat">
          <span className="live-stat__label">Dropped</span>
          <span className="live-stat__val">{droppedFrames}</span>
        </div>
        <button className="live-stats__end" onClick={handleStop}>
          End session
        </button>
      </div>

      <div className="live-video-container">
        {!isReady && <div className="live-waiting">Starting camera…</div>}
        <video ref={videoRef} className="live-video" muted playsInline />
        {isReady && latestFrame && (
          <SceneOverlay width={latestFrame.width} height={latestFrame.height} frame={latestFrame} />
        )}
      </div>
      <LiveWarnings warnings={warnings} detecting={latestFrame !== null} />
      <OverlayKey />
    </div>
  )
}
