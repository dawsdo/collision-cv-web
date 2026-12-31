import { API_URL } from '../config'
import { isUploadResponse } from '../lib/parse'
import type { UploadResponse } from '../types/detections'

export async function uploadFile(file: File): Promise<UploadResponse> {
  const body = new FormData()
  body.append('file', file)

  let res: Response
  try {
    res = await fetch(`${API_URL}/api/upload`, { method: 'POST', body })
  } catch {
    throw new Error('Network error: could not reach backend')
  }

  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText)
    throw new Error(`Server error ${res.status}: ${text}`)
  }

  const data: unknown = await res.json().catch(() => null)
  if (!isUploadResponse(data)) throw new Error('Unexpected reply from the server')
  return data
}
