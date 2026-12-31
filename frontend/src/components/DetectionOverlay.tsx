import type { Detection } from '../types/detections'
import SceneOverlay from './SceneOverlay'

type Props = {
  imageUrl: string
  width: number
  height: number
  detections: Detection[]
}

export default function DetectionOverlay({ imageUrl, width, height, detections }: Props) {
  return (
    <div className="detection-container">
      <img src={imageUrl} alt="Your upload" style={{ width: '100%', display: 'block' }} />
      <SceneOverlay width={width} height={height} frame={{ detections, proximity: [], collisions: [] }} />
    </div>
  )
}
