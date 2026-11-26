import { useEffect, useRef } from 'react'
import { ApiError } from '../services/apiClient'

export const ACTIVE_JOB_STATUSES = new Set(['queued', 'processing'])

export function isJobActive(status: string | null | undefined): boolean {
  if (!status) {
    return false
  }
  return ACTIVE_JOB_STATUSES.has(status.toLowerCase())
}

export interface UseJobPollingOptions<T> {
  jobId: string | null
  enabled: boolean
  intervalMs?: number
  fetcher: (jobId: string, signal: AbortSignal) => Promise<T>
  onData: (data: T) => void
  onError?: (error: Error) => void
}

export function useJobPolling<T>({
  jobId,
  enabled,
  intervalMs = 2000,
  fetcher,
  onData,
  onError,
}: UseJobPollingOptions<T>): void {
  const fetcherRef = useRef(fetcher)
  const onDataRef = useRef(onData)
  const onErrorRef = useRef(onError)

  useEffect(() => {
    fetcherRef.current = fetcher
    onDataRef.current = onData
    onErrorRef.current = onError
  }, [fetcher, onData, onError])

  useEffect(() => {
    if (!jobId || !enabled) {
      return
    }

    let cancelled = false
    let timerId: number | undefined
    let inFlightController: AbortController | null = null

    const pollOnce = async () => {
      if (cancelled) {
        return
      }
      inFlightController?.abort()
      const controller = new AbortController()
      inFlightController = controller

      try {
        const result = await fetcherRef.current(jobId, controller.signal)
        if (!cancelled) {
          onDataRef.current(result)
        }
      } catch (error) {
        if (cancelled) {
          return
        }
        if (error instanceof ApiError && error.isAborted) {
          return
        }
        onErrorRef.current?.(
          error instanceof Error ? error : new Error('Failed to poll job status.')
        )
      } finally {
        if (!cancelled) {
          timerId = window.setTimeout(() => {
            void pollOnce()
          }, intervalMs)
        }
      }
    }

    void pollOnce()

    return () => {
      cancelled = true
      if (timerId !== undefined) {
        window.clearTimeout(timerId)
      }
      inFlightController?.abort()
    }
  }, [jobId, enabled, intervalMs])
}
