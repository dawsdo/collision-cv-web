import type { Detection, CollisionRisk } from '../types/detections'
import { placePairs } from '../lib/pairs'

interface Props {
  detections: Detection[]
  risks: CollisionRisk[]
  imageHeight: number
}

export default function CollisionRiskLayer({ detections, risks, imageHeight }: Props) {
  // Scales with the frame, like the box labels, so it stays readable in HD video.
  const fontSize = Math.max(imageHeight * 0.0225, 13)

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
            y={(from.y + to.y) / 2 - fontSize * 0.6}
            fill="rgba(248,113,113,0.95)"
            fontSize={fontSize}
            fontFamily="'JetBrains Mono', monospace"
            fontWeight="600"
            textAnchor="middle"
            stroke="rgba(0,0,0,0.75)"
            strokeWidth={fontSize * 0.2}
            paintOrder="stroke"
          >
            {pair.ttc.toFixed(1)}s
          </text>
        </g>
      ))}
    </>
  )
}
