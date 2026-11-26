import { useState } from 'react'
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
import type { YouTubeIngestResponse } from '../../types/api'
import { formatDuration } from '../../utils/formatters'
import { formatBytes, validateYouTubeUrlInput } from '../../utils/uploadValidation'

export type YouTubeIngestStatus =
  | 'idle'
  | 'validating'
  | 'submitting'
  | 'completed'
  | 'failed'

export interface YouTubeIngestCardProps {
  onSuccess?: (response: YouTubeIngestResponse) => void
}

export const YouTubeIngestCard = ({ onSuccess }: YouTubeIngestCardProps) => {
  const [url, setUrl] = useState('')
  const [confirmRights, setConfirmRights] = useState(false)
  const [status, setStatus] = useState<YouTubeIngestStatus>('idle')
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [result, setResult] = useState<YouTubeIngestResponse | null>(null)

  const isBusy = status === 'validating' || status === 'submitting'

  const submitYouTube = async () => {
    if (isBusy) {
      return
    }

    setStatus('validating')
    setErrorMessage(null)
    setResult(null)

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

      setStatus('completed')
      setResult(response)
      onSuccess?.(response)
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
          {status}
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
              <span>Ingesting from YouTube...</span>
            </>
          ) : (
            <>
              <Link2 className="w-4 h-4" aria-hidden="true" />
              <span>Ingest YouTube Video</span>
            </>
          )}
        </button>
      </form>

      {/* Honest Submission State (no fake progress bar) */}
      {status === 'submitting' && (
        <div
          aria-live="polite"
          className="p-4 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] flex items-start gap-2.5"
        >
          <Loader2 className="w-4 h-4 animate-spin text-[#FF2E63] shrink-0 mt-0.5" aria-hidden="true" />
          <p className="text-xs text-neutral-700 leading-relaxed">
            Request submitted to backend. Server is validating, downloading MP4, extracting metadata, and generating a thumbnail.
          </p>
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
              onClick={() => void submitYouTube()}
              className="self-start inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FFE600]"
            >
              <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Retry</span>
            </button>
          )}
        </div>
      )}

      {/* Success State */}
      {status === 'completed' && result && (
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
                ID: {result.video_id} • Status: {result.processing_status}
              </p>
            </div>
          </div>
          <div className="text-xs font-mono text-neutral-800 space-y-0.5 pt-2 border-t border-[#0A0A0A]/20">
            <p className="truncate" title={result.original_title}>
              Title: {result.original_title}
            </p>
            <p>
              Size: {formatBytes(result.file_size)} • Duration: {formatDuration(result.duration)}
            </p>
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
