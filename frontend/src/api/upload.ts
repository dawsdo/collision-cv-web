import { API_URL } from '../config'
import { errorText, isUploadResponse } from '../lib/parse'
import type { UploadResponse } from '../types/detections'

// Same limit as MAX_CONTENT_LENGTH in backend/app.py. Checked here too, because the
// server hangs up on a larger file before the browser can read its answer.
const MAX_UPLOAD_BYTES = 100 * 1024 * 1024

export async function uploadFile(file: File): Promise<UploadResponse> {
  if (file.size > MAX_UPLOAD_BYTES) throw new Error('This file is over the 100 MB limit')

  const body = new FormData()
  body.append('file', file)

  let res: Response
  try {
    res = await fetch(`${API_URL}/api/upload`, { method: 'POST', body })
  } catch {
    throw new Error("Can't reach the backend. Check that it's running, then try again.")
  }

  const data: unknown = await res.json().catch(() => null)
  if (!res.ok) throw new Error(errorText(data) ?? `Server error ${res.status}`)
  if (!isUploadResponse(data)) throw new Error('Unexpected reply from the server')
  return data
}
