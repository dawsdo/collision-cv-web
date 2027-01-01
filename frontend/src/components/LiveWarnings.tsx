import type { CollisionWarning } from '../lib/warnings'

interface Props {
  warnings: CollisionWarning[]
  /** False until the first result, and while the connection is down. */
  detecting: boolean
}

/** One line under the live video with the most urgent warning. */
export default function LiveWarnings({ warnings, detecting }: Props) {
  const [soonest, ...others] = warnings
  // Screen readers get the pairs without the countdown, in an order that doesn't
  // change with it. Not atomic: only a newly added pair is read out, not all of them.
  const byKey = [...warnings].sort((a, b) => a.key.localeCompare(b.key))

  return (
    <div className={`live-warnings${soonest ? ' live-warnings--active' : ''}`}>
      <p>
        {soonest ? (
          <>
            <strong>Collision risk</strong>
            <span>{soonest.label}</span>
            <span className="live-warnings__time">{soonest.ttc.toFixed(1)}s</span>
            {others.length > 0 && <span>+{others.length} more</span>}
          </>
        ) : detecting ? (
          'No warnings'
        ) : (
          // Not "No warnings": that would claim someone is looking.
          'Waiting for detection…'
        )}
      </p>
      <div className="visually-hidden" role="alert" aria-atomic="false">
        {byKey.map(warning => (
          <p key={warning.key}>Collision risk: {warning.label}</p>
        ))}
      </div>
    </div>
  )
}
