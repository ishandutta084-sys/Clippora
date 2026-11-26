import type {
  ApiErrorPayload,
  ApiPrimitive,
  ApiRequestOptions,
  HealthResponse,
  UploadProgressEvent,
} from '../types/api'

const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8000'
const DEFAULT_TIMEOUT_MS = 30_000

function normalizeBaseUrl(rawUrl: string | undefined): string {
  const trimmed = rawUrl?.trim()
  if (!trimmed) {
    return DEFAULT_API_BASE_URL
  }
  return trimmed.replace(/\/+$/, '')
}

export const API_BASE_URL = normalizeBaseUrl(import.meta.env.VITE_API_BASE_URL)

export class ApiError extends Error {
  readonly status: number
  readonly details?: unknown
  readonly isNetworkError: boolean
  readonly isTimeout: boolean
  readonly isAborted: boolean

  constructor(
    message: string,
    options: {
      status?: number
      details?: unknown
      isNetworkError?: boolean
      isTimeout?: boolean
      isAborted?: boolean
    } = {}
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = options.status ?? 0
    this.details = options.details
    this.isNetworkError = options.isNetworkError ?? false
    this.isTimeout = options.isTimeout ?? false
    this.isAborted = options.isAborted ?? false
  }
}

export function buildApiUrl(
  path: string,
  params?: Record<string, ApiPrimitive>
): string {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`
  const url = new URL(`${API_BASE_URL}${normalizedPath}`)

  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null) {
        url.searchParams.set(key, String(value))
      }
    }
  }

  return url.toString()
}

function extractErrorMessage(payload: unknown, fallbackStatus: number): string {
  if (typeof payload === 'string' && payload.trim()) {
    return payload
  }

  if (payload && typeof payload === 'object') {
    const data = payload as ApiErrorPayload
    if (typeof data.detail === 'string' && data.detail.trim()) {
      return data.detail
    }
    if (Array.isArray(data.detail) && data.detail.length > 0) {
      const firstMsg = data.detail.find((item) => item?.msg)?.msg
      if (firstMsg) {
        return firstMsg
      }
    }
    if (typeof data.message === 'string' && data.message.trim()) {
      return data.message
    }
    if (typeof data.error === 'string' && data.error.trim()) {
      return data.error
    }
  }

  return `Request failed with status ${fallbackStatus}`
}

async function parseResponseBody(response: Response): Promise<unknown> {
  if (response.status === 204) {
    return null
  }

  const contentType = response.headers.get('content-type') ?? ''
  if (contentType.includes('application/json')) {
    try {
      return await response.json()
    } catch {
      return null
    }
  }

  try {
    const text = await response.text()
    return text || null
  } catch {
    return null
  }
}

async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  options: ApiRequestOptions = {}
): Promise<T> {
  const { params, headers = {}, signal, timeoutMs = DEFAULT_TIMEOUT_MS } = options
  const url = buildApiUrl(path, params)

  const controller = new AbortController()
  let timedOut = false

  const handleExternalAbort = () => {
    controller.abort(signal?.reason)
  }

  if (signal) {
    if (signal.aborted) {
      controller.abort(signal.reason)
    } else {
      signal.addEventListener('abort', handleExternalAbort, { once: true })
    }
  }

  const timeoutId =
    timeoutMs > 0
      ? window.setTimeout(() => {
          timedOut = true
          controller.abort()
        }, timeoutMs)
      : undefined

  const isFormData = typeof FormData !== 'undefined' && body instanceof FormData
  const requestHeaders: Record<string, string> = {
    Accept: 'application/json',
    ...headers,
  }

  let serializedBody: BodyInit | undefined
  if (body !== undefined) {
    if (isFormData) {
      serializedBody = body as FormData
    } else {
      requestHeaders['Content-Type'] = requestHeaders['Content-Type'] ?? 'application/json'
      serializedBody = JSON.stringify(body)
    }
  }

  try {
    const response = await fetch(url, {
      method,
      headers: requestHeaders,
      body: serializedBody,
      signal: controller.signal,
    })

    const payload = await parseResponseBody(response)

    if (!response.ok) {
      throw new ApiError(extractErrorMessage(payload, response.status), {
        status: response.status,
        details: payload,
      })
    }

    return payload as T
  } catch (error) {
    if (error instanceof ApiError) {
      throw error
    }

    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new ApiError(
        timedOut ? `Request timed out after ${timeoutMs}ms` : 'Request was aborted',
        {
          isTimeout: timedOut,
          isAborted: !timedOut,
        }
      )
    }

    throw new ApiError(
      error instanceof Error ? error.message : 'Network request failed',
      { isNetworkError: true, details: error }
    )
  } finally {
    if (timeoutId !== undefined) {
      window.clearTimeout(timeoutId)
    }
    if (signal) {
      signal.removeEventListener('abort', handleExternalAbort)
    }
  }
}

export const apiClient = {
  baseUrl: API_BASE_URL,

  get<T>(path: string, options?: ApiRequestOptions): Promise<T> {
    return request<T>('GET', path, undefined, options)
  },

  post<T>(path: string, body?: unknown, options?: ApiRequestOptions): Promise<T> {
    return request<T>('POST', path, body, options)
  },

  put<T>(path: string, body?: unknown, options?: ApiRequestOptions): Promise<T> {
    return request<T>('PUT', path, body, options)
  },

  patch<T>(path: string, body?: unknown, options?: ApiRequestOptions): Promise<T> {
    return request<T>('PATCH', path, body, options)
  },

  delete<T>(path: string, options?: ApiRequestOptions): Promise<T> {
    return request<T>('DELETE', path, undefined, options)
  },

  upload<T>(
    path: string,
    formData: FormData,
    options?: ApiRequestOptions
  ): Promise<T> {
    return request<T>('POST', path, formData, options)
  },

  uploadWithProgress<T>(
    path: string,
    formData: FormData,
    options: ApiRequestOptions & {
      onProgress?: (event: UploadProgressEvent) => void
    } = {}
  ): Promise<T> {
    const {
      params,
      headers = {},
      signal,
      timeoutMs = 300_000,
      onProgress,
    } = options
    const url = buildApiUrl(path, params)

    return new Promise<T>((resolve, reject) => {
      if (signal?.aborted) {
        reject(new ApiError('Upload was aborted', { isAborted: true }))
        return
      }

      const xhr = new XMLHttpRequest()
      xhr.open('POST', url, true)
      xhr.timeout = timeoutMs
      xhr.setRequestHeader('Accept', 'application/json')

      for (const [key, value] of Object.entries(headers)) {
        if (key.toLowerCase() !== 'content-type') {
          xhr.setRequestHeader(key, value)
        }
      }

      const cleanup = () => {
        signal?.removeEventListener('abort', handleAbort)
      }

      const handleAbort = () => {
        xhr.abort()
      }

      signal?.addEventListener('abort', handleAbort, { once: true })

      xhr.upload.onprogress = (event) => {
        if (!onProgress || !event.lengthComputable || event.total <= 0) {
          return
        }
        const rawPct = Math.round((event.loaded / event.total) * 100)
        // Never report 100% until the server confirms a successful response
        const cappedPct = Math.min(99, Math.max(0, rawPct))
        onProgress({
          loaded: event.loaded,
          total: event.total,
          percentage: cappedPct,
          isAwaitingServer: event.loaded >= event.total,
        })
      }

      xhr.upload.onload = () => {
        onProgress?.({
          loaded: 1,
          total: 1,
          percentage: 99,
          isAwaitingServer: true,
        })
      }

      xhr.onload = () => {
        cleanup()
        let parsedPayload: unknown = null
        if (xhr.responseText) {
          try {
            parsedPayload = JSON.parse(xhr.responseText)
          } catch {
            parsedPayload = xhr.responseText
          }
        }

        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(parsedPayload as T)
          return
        }

        reject(
          new ApiError(extractErrorMessage(parsedPayload, xhr.status), {
            status: xhr.status,
            details: parsedPayload,
          })
        )
      }

      xhr.onerror = () => {
        cleanup()
        reject(
          new ApiError(
            'Network error while uploading. Check that the backend server is running and CORS is enabled.',
            { isNetworkError: true }
          )
        )
      }

      xhr.ontimeout = () => {
        cleanup()
        reject(
          new ApiError(`Upload timed out after ${timeoutMs}ms`, {
            isTimeout: true,
          })
        )
      }

      xhr.onabort = () => {
        cleanup()
        reject(new ApiError('Upload was aborted', { isAborted: true }))
      }

      xhr.send(formData)
    })
  },

  health(options?: ApiRequestOptions): Promise<HealthResponse> {
    return request<HealthResponse>('GET', '/health', undefined, options)
  },
}
