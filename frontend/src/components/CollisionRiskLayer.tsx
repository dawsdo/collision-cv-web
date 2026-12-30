import type { Detection, CollisionRisk } from '../types/detections'
import { placePairs } from '../lib/pairs'

interface Props {
  detections: Detection[]
  risks: CollisionRisk[]
}

export default function CollisionRiskLayer({ detections, risks }: Props) {
  return (
    <>
      {placePairs(detections, risks).map(({ key, pair, from, to }) => (
        <g key={key}>
          <line
            x1={from.x}
            y1={from.y}
            x2={to.x}
            y2={to.y}
            stroke="rgba(248,113,113,0.9)"
            strokeWidth={2.5}
          />
          <text
            x={(from.x + to.x) / 2}
            y={(from.y + to.y) / 2 - 8}
            fill="rgba(248,113,113,0.95)"
            fontSize={13}
            fontFamily="'JetBrains Mono', monospace"
            textAnchor="middle"
          >
            {pair.ttc.toFixed(1)}s
          </text>
        </g>
      ))}
    </>
  )
}
