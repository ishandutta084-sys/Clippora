export const MAX_UPLOAD_SIZE_MB = 2048
export const MAX_UPLOAD_SIZE_BYTES = MAX_UPLOAD_SIZE_MB * 1024 * 1024
export const ALLOWED_VIDEO_EXTENSIONS = ['.mp4']
export const ALLOWED_VIDEO_MIME_TYPES = ['video/mp4', 'application/mp4']

export interface FileValidationResult {
  valid: boolean
  error?: string
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) {
    return '0 B'
  }
  if (bytes < 1024) {
    return `${bytes} B`
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`
  }
  if (bytes < 1024 * 1024 * 1024) {
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  }
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`
}

export function validateMp4File(file: File): FileValidationResult {
  const lowerName = file.name.toLowerCase()
  const hasValidExt = ALLOWED_VIDEO_EXTENSIONS.some((ext) => lowerName.endsWith(ext))
  if (!hasValidExt) {
    return {
      valid: false,
      error: 'Unsupported file extension. Only MP4 videos (.mp4) are allowed.',
    }
  }

  if (file.size === 0) {
    return {
      valid: false,
      error: 'Selected file is empty (0 bytes). Please choose a valid MP4 video.',
    }
  }

  if (file.size > MAX_UPLOAD_SIZE_BYTES) {
    return {
      valid: false,
      error: `File size (${formatBytes(file.size)}) exceeds the maximum allowed limit of ${MAX_UPLOAD_SIZE_MB} MB (2 GB).`,
    }
  }

  if (file.type && !ALLOWED_VIDEO_MIME_TYPES.includes(file.type.toLowerCase())) {
    return {
      valid: false,
      error: `Unsupported MIME type '${file.type}'. Expected 'video/mp4'.`,
    }
  }

  return { valid: true }
}

const YOUTUBE_HOSTS = new Set([
  'youtube.com',
  'www.youtube.com',
  'm.youtube.com',
  'youtu.be',
])

const VIDEO_ID_REGEX = /^[A-Za-z0-9_-]{11}$/

export function validateYouTubeUrlInput(rawUrl: string): FileValidationResult {
  const trimmed = rawUrl.trim()
  if (!trimmed) {
    return { valid: false, error: 'Please enter a YouTube video URL.' }
  }

  let parsed: URL
  try {
    parsed = new URL(trimmed)
  } catch {
    return {
      valid: false,
      error: 'Invalid URL format. Paste a full YouTube URL (e.g. https://www.youtube.com/watch?v=...).',
    }
  }

  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    return {
      valid: false,
      error: 'URL must start with http:// or https://.',
    }
  }

  const host = parsed.hostname.toLowerCase()
  if (!YOUTUBE_HOSTS.has(host)) {
    return {
      valid: false,
      error: 'Unsupported URL host. Only youtube.com and youtu.be URLs are accepted.',
    }
  }

  if (parsed.pathname.startsWith('/playlist') || (parsed.searchParams.has('list') && !parsed.searchParams.has('v'))) {
    return {
      valid: false,
      error: 'YouTube playlists are not supported. Please paste a single video URL.',
    }
  }

  let videoId: string | null = null
  if (host === 'youtu.be') {
    const segment = parsed.pathname.replace(/^\/+/, '').split('/')[0]
    videoId = segment || null
  } else if (parsed.pathname === '/watch') {
    videoId = parsed.searchParams.get('v')
  } else if (parsed.pathname.startsWith('/shorts/') || parsed.pathname.startsWith('/embed/')) {
    const parts = parsed.pathname.split('/').filter(Boolean)
    videoId = parts[1] || null
  }

  if (!videoId || !VIDEO_ID_REGEX.test(videoId)) {
    return {
      valid: false,
      error: 'Could not find a valid 11-character YouTube video ID in that URL.',
    }
  }

  return { valid: true }
}
