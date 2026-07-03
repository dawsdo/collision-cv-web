import type { Detection, CollisionRisk } from '../types/detections'

interface Props {
  detections: Detection[]
  risks: CollisionRisk[]
}

export default function CollisionRiskLayer({ detections, risks }: Props) {
  if (risks.length === 0) return null

  // Index detections by track id for O(1) center lookups
  const byId = new Map<number, Detection>()
  for (const det of detections) {
    if (det.id != null) byId.set(det.id, det)
  }

  return (
    <>
      {risks.map(risk => {
        const a = byId.get(risk.id_a)
        const b = byId.get(risk.id_b)
        if (!a || !b) return null

        const [x1a, y1a, x2a, y2a] = a.bbox
        const [x1b, y1b, x2b, y2b] = b.bbox
        const cxa = (x1a + x2a) / 2
        const cya = (y1a + y2a) / 2
        const cxb = (x1b + x2b) / 2
        const cyb = (y1b + y2b) / 2

        return (
          <g key={`${risk.id_a}-${risk.id_b}`}>
            <line
              x1={cxa}
              y1={cya}
              x2={cxb}
              y2={cyb}
              stroke="rgba(248,113,113,0.9)"
              strokeWidth={2.5}
            />
            <text
              x={(cxa + cxb) / 2}
              y={(cya + cyb) / 2 - 8}
              fill="rgba(248,113,113,0.95)"
              fontSize={13}
              fontFamily="'JetBrains Mono', monospace"
              textAnchor="middle"
            >
              {risk.ttc.toFixed(1)}s
            </text>
          </g>
        )
      })}
    </>
  )
}
