import type { SceneFrame } from '../types/detections'
import BoundingBoxLayer from './BoundingBoxLayer'
import CollisionRiskLayer from './CollisionRiskLayer'
import ProximityLayer from './ProximityLayer'

interface Props {
  width: number
  height: number
  frame: SceneFrame
}

/** Boxes, close pairs and collision risks, drawn over an image or video of this size. */
export default function SceneOverlay({ width, height, frame }: Props) {
  return (
    <svg
      className="scene-overlay"
      viewBox={`0 0 ${width} ${height}`}
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <ProximityLayer detections={frame.detections} pairs={frame.proximity} />
      <CollisionRiskLayer detections={frame.detections} risks={frame.collisions} imageHeight={height} />
      <BoundingBoxLayer detections={frame.detections} imageHeight={height} />
    </svg>
  )
}
