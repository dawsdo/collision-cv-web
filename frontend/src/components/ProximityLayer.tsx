import type { Detection, ProximityPair } from '../types/detections'
import { placePairs } from '../lib/pairs'

interface Props {
  detections: Detection[]
  pairs: ProximityPair[]
}

export default function ProximityLayer({ detections, pairs }: Props) {
  return (
    <>
      {placePairs(detections, pairs).map(({ key, from, to }) => (
        <line
          key={key}
          x1={from.x}
          y1={from.y}
          x2={to.x}
          y2={to.y}
          stroke="rgba(250,204,21,0.6)"
          strokeWidth={1.5}
          strokeDasharray="8 5"
        />
      ))}
    </>
  )
}
