import { useState, useEffect } from 'react'
import { motion, useReducedMotion } from 'framer-motion'
import { API_URL } from '../config'

type Status = 'checking' | 'connected' | 'unreachable'

const POLL_INTERVAL_MS = 15_000

const LABELS: Record<Status, string> = {
  checking:    'checking...',
  connected:   'online',
  unreachable: 'offline',
}

export default function BackendStatus() {
  const [status, setStatus] = useState<Status>('checking')
  const reduceMotion = useReducedMotion()

  useEffect(() => {
    const check = async () => {
      try {
        const res = await fetch(`${API_URL}/api/health`)
        setStatus(res.ok ? 'connected' : 'unreachable')
      } catch {
        setStatus('unreachable')
      }
    }
    void check()
    const timer = setInterval(() => void check(), POLL_INTERVAL_MS)
    return () => clearInterval(timer)
  }, [])

  return (
    <div className={`backend-status backend-status--${status}`} role="status">
      {status === 'connected' && !reduceMotion ? (
        <motion.span
          className="backend-status__dot"
          animate={{
            boxShadow: [
              '0 0 0 0 rgba(74,222,128,0)',
              '0 0 0 6px rgba(74,222,128,0.2)',
              '0 0 0 12px rgba(74,222,128,0)',
            ],
          }}
          transition={{ duration: 2, repeat: Infinity, ease: 'easeOut' }}
        />
      ) : (
        <span className="backend-status__dot" />
      )}
      <span className="backend-status__label">
        <span className="visually-hidden">Backend </span>
        {LABELS[status]}
      </span>
    </div>
  )
}
