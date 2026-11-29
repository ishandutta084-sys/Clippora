import { useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertCircle,
  ArrowUpRight,
  CheckCircle2,
  Link2,
  Loader2,
  RefreshCw,
} from 'lucide-react'
import { videoService } from '../../services/videoService'
import { ApiError } from '../../services/apiClient'
import { useJobPolling } from '../../hooks/useJobPolling'
import type { YouTubeIngestionJobResponse } from '../../types/api'
import { validateYouTubeUrlInput } from '../../utils/uploadValidation'

const INGESTION_STORAGE_KEY = 'clippora_active_youtube_ingestion_job'

function readPersistedJobId(): string | null {
  try {
    return window.localStorage.getItem(INGESTION_STORAGE_KEY)
  } catch {
    return null
  }
}

function persistJobId(jobId: string | null): void {
  try {
    if (jobId) {
      window.localStorage.setItem(INGESTION_STORAGE_KEY, jobId)
    } else {
      window.localStorage.removeItem(INGESTION_STORAGE_KEY)
    }
  } catch {
    // Ignore storage errors
  }
}

export type YouTubeIngestStatus =
  | 'idle'
  | 'validating'
  | 'submitting'
  | 'downloading'
  | 'completed'
  | 'failed'

export interface YouTubeIngestCardProps {
  onSuccess?: (videoId: string) => void
}

export const YouTubeIngestCard = ({ onSuccess }: YouTubeIngestCardProps) => {
  const [url, setUrl] = useState('')
  const [confirmRights, setConfirmRights] = useState(false)
  const [jobId, setJobId] = useState<string | null>(() => readPersistedJobId())
  const [job, setJob] = useState<YouTubeIngestionJobResponse | null>(null)
  const [status, setStatus] = useState<YouTubeIngestStatus>(() =>
    readPersistedJobId() ? 'submitting' : 'idle'
  )
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [isRetrying, setIsRetrying] = useState(false)
  const [isCancelling, setIsCancelling] = useState(false)

  const isDownloading = status === 'downloading'
  const isBusy = status === 'validating' || status === 'submitting' || isDownloading

  const fetchJob = useCallback(
    (id: string, signal: AbortSignal) =>
      videoService.getYouTubeIngestionJob(id, { signal }),
    []
  )

  const handleJobData = useCallback(
    (data: YouTubeIngestionJobResponse) => {
      setJob(data)
      if (data.status === 'INGESTED') {
        setStatus('completed')
        setErrorMessage(null)
        persistJobId(null)
        setJobId(null)
        if (data.video_id) {
          onSuccess?.(data.video_id)
        }
      } else if (data.status === 'FAILED' || data.status === 'CANCELLED') {
        setStatus('failed')
        setErrorMessage(data.error_message ?? data.status_message ?? 'YouTube ingestion failed.')
      } else {
        setStatus(data.status === 'DOWNLOADING' ? 'downloading' : 'submitting')
        setErrorMessage(null)
      }
    },
    [onSuccess]
  )

  const handleJobError = useCallback((error: Error) => {
    if (error instanceof ApiError && error.status === 404) {
      persistJobId(null)
      setJobId(null)
      setJob(null)
      setStatus('idle')
      return
    }
    setErrorMessage(error.message)
  }, [])

  useJobPolling<YouTubeIngestionJobResponse>({
    jobId,
    enabled: Boolean(jobId) && status !== 'failed' && status !== 'completed',
    intervalMs: 1500,
    fetcher: fetchJob,
    onData: handleJobData,
    onError: handleJobError,
  })

  const submitYouTube = async () => {
    if (isBusy) {
      return
    }

    persistJobId(null)
    setJobId(null)
    setStatus('validating')
    setErrorMessage(null)
    setJob(null)

    const validation = validateYouTubeUrlInput(url)
    if (!validation.valid) {
      setStatus('failed')
      setErrorMessage(validation.error ?? 'Invalid YouTube URL.')
      return
    }

    if (!confirmRights) {
      setStatus('failed')
      setErrorMessage(
        'You must confirm that you have the necessary rights or permission to process this video content.'
      )
      return
    }

    setStatus('submitting')

    try {
      const response = await videoService.ingestYouTube({
        url: url.trim(),
        confirm_rights: confirmRights,
      })
      persistJobId(response.job_id)
      setJobId(response.job_id)
      setJob(response)
      setStatus(
        response.status === 'DOWNLOADING'
          ? 'downloading'
          : response.status === 'INGESTED'
            ? 'completed'
            : 'submitting'
      )
      if (response.status === 'INGESTED' && response.video_id) {
        persistJobId(null)
        setJobId(null)
        onSuccess?.(response.video_id)
      }
    } catch (error) {
      setStatus('failed')
      setErrorMessage(
        error instanceof Error
          ? error.message
          : 'YouTube ingestion failed due to an unexpected error.'
      )
    }
  }

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    void submitYouTube()
  }

  const retryYouTube = async () => {
    if (!jobId || isRetrying) {
      return
    }
    setIsRetrying(true)
    setErrorMessage(null)
    try {
      const response = await videoService.retryYouTubeIngestionJob(jobId)
      setJob(response)
      setStatus('submitting')
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : 'YouTube ingestion retry failed.'
      )
    } finally {
      setIsRetrying(false)
    }
  }

  const cancelYouTube = async () => {
    if (!jobId || isCancelling) {
      return
    }
    setIsCancelling(true)
    try {
      setJob(await videoService.cancelYouTubeIngestionJob(jobId))
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : 'Failed to cancel YouTube ingestion.'
      )
    } finally {
      setIsCancelling(false)
    }
  }

  return (
    <section
      aria-labelledby="youtube-ingest-heading"
      className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 shadow-[4px_4px_0px_0px_#0A0A0A] space-y-5"
    >
      <div className="flex items-start justify-between gap-4 pb-4 border-b-2 border-[#0A0A0A]">
        <div>
          <span className="inline-block px-2 py-0.5 text-[11px] font-mono font-bold uppercase tracking-wider bg-[#FF2E63] text-white border border-[#0A0A0A] rounded mb-1.5">
            URL Ingestion
          </span>
          <h3 id="youtube-ingest-heading" className="text-xl font-black tracking-tight text-[#0A0A0A]">
            Ingest from YouTube
          </h3>
          <p className="text-xs sm:text-sm text-neutral-600 mt-0.5">
            Paste a public YouTube video link you are authorized to process.
          </p>
        </div>
        <span className="px-2.5 py-1 text-xs font-mono font-bold bg-[#F5F5F5] text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-md uppercase">
          {job?.status ?? status}
        </span>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4" noValidate>
        <div>
          <label
            htmlFor="youtube-url-input"
            className="block text-xs font-mono font-bold uppercase tracking-wider text-[#0A0A0A] mb-1.5"
          >
            YouTube Video URL
          </label>
          <div className="relative">
            <Link2
              className="w-4 h-4 text-neutral-500 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
              aria-hidden="true"
            />
            <input
              id="youtube-url-input"
              type="url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              disabled={isBusy}
              placeholder="https://www.youtube.com/watch?v=..."
              className="w-full pl-10 pr-3.5 py-2.5 text-sm bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg focus:outline-none focus:ring-2 focus:ring-[#FF2E63] disabled:opacity-50"
            />
          </div>
          <p className="mt-1.5 text-[11px] text-neutral-600">
            Supports <code className="font-mono">youtube.com/watch?v=...</code>,{' '}
            <code className="font-mono">youtu.be/...</code>, and{' '}
            <code className="font-mono">youtube.com/shorts/...</code>. Playlists are not supported.
          </p>
        </div>

        <label className="flex items-start gap-2.5 p-3 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] cursor-pointer">
          <input
            type="checkbox"
            checked={confirmRights}
            onChange={(e) => setConfirmRights(e.target.checked)}
            disabled={isBusy}
            className="mt-0.5 w-4 h-4 accent-[#FF2E63] border-2 border-[#0A0A0A] rounded shrink-0"
          />
          <span className="text-xs font-medium text-[#0A0A0A] leading-relaxed">
            I confirm that I own or have explicit rights/permission to download and process this video.
          </span>
        </label>

        <button
          type="submit"
          disabled={isBusy}
          className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 text-sm font-bold bg-[#0A0A0A] text-white border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#FFE600] hover:bg-neutral-800 disabled:opacity-50 disabled:cursor-not-allowed transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
        >
          {isBusy ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
              <span>{status === 'downloading' ? 'Downloading YouTube video...' : 'Preparing YouTube video...'}</span>
            </>
          ) : (
            <>
              <Link2 className="w-4 h-4" aria-hidden="true" />
              <span>Ingest YouTube Video</span>
            </>
          )}
        </button>
      </form>

      {/* Persistent job state; progress is shown only when yt-dlp provides a total. */}
      {job && status !== 'completed' && (
        <div
          aria-live="polite"
          className="p-4 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] flex items-start gap-2.5"
        >
          {['QUEUED', 'DOWNLOADING'].includes(job.status) && (
            <Loader2 className="w-4 h-4 animate-spin text-[#FF2E63] shrink-0 mt-0.5" aria-hidden="true" />
          )}
          <div className="min-w-0 flex-1">
            <p className="text-xs text-neutral-700 leading-relaxed">
              {job.status_message ?? 'Preparing YouTube video.'}
            </p>
            {job.error_message && (
              <p className="text-xs text-[#B42318] mt-1">{job.error_message}</p>
            )}
            {job.progress_percentage !== null && job.progress_percentage !== undefined && (
              <div className="mt-2">
                <div className="flex justify-between text-[11px] font-mono font-bold">
                  <span>Download progress</span>
                  <span>{job.progress_percentage}%</span>
                </div>
                <div
                  role="progressbar"
                  aria-valuenow={job.progress_percentage}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  className="w-full h-2.5 bg-white border border-[#0A0A0A] rounded overflow-hidden"
                >
                  <div
                    className="h-full bg-[#FF2E63]"
                    style={{ width: `${job.progress_percentage}%` }}
                  />
                </div>
              </div>
            )}
          </div>
          {job.status === 'DOWNLOADING' && (
            <button type="button" disabled={isCancelling} onClick={() => void cancelYouTube()}>
              {isCancelling ? 'Cancelling…' : 'Cancel'}
            </button>
          )}
        </div>
      )}

      {/* Error State */}
      {errorMessage && (
        <div
          role="alert"
          className="p-4 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] flex flex-col gap-3"
        >
          <div className="flex items-start gap-2.5">
            <AlertCircle className="w-5 h-5 text-[#FF2E63] shrink-0 mt-0.5" aria-hidden="true" />
            <div>
              <p className="text-sm font-bold text-[#0A0A0A]">YouTube ingestion failed</p>
              <p className="text-xs text-neutral-700 mt-0.5">{errorMessage}</p>
            </div>
          </div>
          {!isBusy && (
            <button
              type="button"
              onClick={() => {
                if (jobId) {
                  void retryYouTube()
                } else {
                  void submitYouTube()
                }
              }}
              className="self-start inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FFE600]"
            >
              <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
              <span>{isRetrying ? 'Retrying…' : 'Retry'}</span>
            </button>
          )}
        </div>
      )}

      {/* Success State */}
      {status === 'completed' && job?.video_id && (
        <div
          role="status"
          className="p-4 rounded-lg border-2 border-[#0A0A0A] bg-[#FFE600]/25 space-y-2.5"
        >
          <div className="flex items-start gap-2.5">
            <CheckCircle2 className="w-5 h-5 text-[#0A0A0A] shrink-0 mt-0.5" aria-hidden="true" />
            <div className="min-w-0">
              <p className="text-sm font-black text-[#0A0A0A]">
                YouTube video ingested
              </p>
              <p className="text-xs font-mono text-neutral-700 mt-0.5 break-all">
                ID: {job.video_id} • Status: {job.status}
              </p>
            </div>
          </div>
          <Link
            to="/app/videos"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-bold bg-[#0A0A0A] text-white border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#FF2E63] hover:bg-neutral-800"
          >
            <span>View Library</span>
            <ArrowUpRight className="w-3.5 h-3.5" aria-hidden="true" />
          </Link>
        </div>
      )}
    </section>
  )
}
