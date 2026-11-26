import { useCallback, useEffect, useState } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  Loader2,
  Play,
  RefreshCw,
  XCircle,
} from 'lucide-react'
import { isJobActive, useJobPolling } from '../../hooks/useJobPolling'
import { ApiError } from '../../services/apiClient'
import { processingService } from '../../services/processingService'
import type { JobStatusResponse, TranscriptDetailResponse } from '../../types/api'
import { formatDate, formatDuration } from '../../utils/formatters'

export interface TranscriptionStageCardProps {
  videoId: string
  transcript: TranscriptDetailResponse | null
  onTranscriptReady: () => void
}

function getStorageKey(videoId: string): string {
  return `clippora_transcription_job_${videoId}`
}

function readPersistedJobId(videoId: string): string | null {
  try {
    return window.localStorage.getItem(getStorageKey(videoId))
  } catch {
    return null
  }
}

function persistJobId(videoId: string, jobId: string | null): void {
  try {
    if (jobId) {
      window.localStorage.setItem(getStorageKey(videoId), jobId)
    } else {
      window.localStorage.removeItem(getStorageKey(videoId))
    }
  } catch {
    // Ignore storage errors in restricted environments
  }
}

export const TranscriptionStageCard = ({
  videoId,
  transcript,
  onTranscriptReady,
}: TranscriptionStageCardProps) => {
  const [language, setLanguage] = useState('')
  const [jobId, setJobId] = useState<string | null>(() => readPersistedJobId(videoId))
  const [job, setJob] = useState<JobStatusResponse | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isCancelling, setIsCancelling] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)

  const active = isJobActive(job?.status) || (Boolean(jobId) && job === null)

  // Hydrate persisted job on mount / videoId change
  useEffect(() => {
    const storedId = readPersistedJobId(videoId)
    setJobId(storedId)
    setJob(null)
    setActionError(null)
  }, [videoId])

  const fetchJobStatus = useCallback(
    (id: string, signal: AbortSignal) =>
      processingService.getTranscriptionJob(id, { signal }),
    []
  )

  const handleJobData = useCallback(
    (data: JobStatusResponse) => {
      setJob(data)
      setActionError(null)
      if (data.status === 'completed') {
        onTranscriptReady()
      }
    },
    [onTranscriptReady]
  )

  const handleJobError = useCallback(
    (error: Error) => {
      if (error instanceof ApiError && error.status === 404) {
        persistJobId(videoId, null)
        setJobId(null)
        setJob(null)
        return
      }
      setActionError(error.message)
    },
    [videoId]
  )

  useJobPolling<JobStatusResponse>({
    jobId,
    enabled: Boolean(jobId) && (job === null || isJobActive(job.status)),
    intervalMs: 2000,
    fetcher: fetchJobStatus,
    onData: handleJobData,
    onError: handleJobError,
  })

  const handleStartTranscription = async () => {
    if (isSubmitting || active) {
      return
    }
    setIsSubmitting(true)
    setActionError(null)
    try {
      const submission = await processingService.startTranscription(
        videoId,
        language || null
      )
      persistJobId(videoId, submission.job_id)
      setJobId(submission.job_id)
      setJob({
        job_id: submission.job_id,
        video_id: submission.video_id,
        status: submission.status,
        progress: submission.progress,
        current_stage: submission.current_stage,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      })
    } catch (error) {
      setActionError(
        error instanceof Error ? error.message : 'Failed to start transcription.'
      )
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleCancelJob = async () => {
    if (!job || job.status !== 'queued' || isCancelling) {
      return
    }
    setIsCancelling(true)
    setActionError(null)
    try {
      await processingService.cancelTranscriptionJob(job.job_id)
      const refreshed = await processingService.getTranscriptionJob(job.job_id)
      setJob(refreshed)
    } catch (error) {
      setActionError(
        error instanceof Error ? error.message : 'Failed to cancel transcription job.'
      )
    } finally {
      setIsCancelling(false)
    }
  }

  return (
    <div className="p-5 rounded-xl border-2 border-[#0A0A0A] bg-white space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 pb-3 border-b-2 border-[#0A0A0A]">
        <div>
          <span className="inline-block px-2 py-0.5 text-[10px] font-mono font-bold uppercase tracking-wider bg-[#FFE600] text-[#0A0A0A] border border-[#0A0A0A] rounded mb-1.5">
            Step 1 • Speech-to-Text
          </span>
          <h4 className="text-lg font-black text-[#0A0A0A]">Transcription</h4>
          <p className="text-xs text-neutral-600 mt-0.5">
            Extract audio and transcribe speech locally with Faster-Whisper.
          </p>
        </div>

        <span className="self-start px-2.5 py-1 text-xs font-mono font-bold uppercase bg-[#F5F5F5] text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-md">
          {job?.status ?? (transcript ? transcript.transcription_status : 'not started')}
        </span>
      </div>

      {/* Controls */}
      <div className="flex flex-col sm:flex-row sm:items-end gap-3">
        <label className="block flex-1 max-w-xs">
          <span className="block text-[11px] font-mono font-bold uppercase tracking-wider text-neutral-600 mb-1">
            Language Code (optional)
          </span>
          <input
            type="text"
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            disabled={isSubmitting || active}
            placeholder="Auto-detect (or e.g. en)"
            className="w-full px-3 py-2 text-sm bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg focus:outline-none focus:ring-2 focus:ring-[#FF2E63] disabled:opacity-50"
          />
        </label>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            disabled={isSubmitting || active}
            onClick={() => void handleStartTranscription()}
            className="inline-flex items-center gap-2 px-4 py-2 text-sm font-bold bg-[#FF2E63] text-white border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#E01E53] disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {isSubmitting || active ? (
              <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
            ) : transcript ? (
              <RefreshCw className="w-4 h-4" aria-hidden="true" />
            ) : (
              <Play className="w-4 h-4" aria-hidden="true" />
            )}
            <span>
              {isSubmitting
                ? 'Submitting…'
                : active
                  ? 'Transcription Active'
                  : transcript
                    ? 'Re-run Transcription'
                    : 'Start Transcription'}
            </span>
          </button>

          {job?.status === 'queued' && (
            <button
              type="button"
              disabled={isCancelling}
              onClick={() => void handleCancelJob()}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 text-sm font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FFE600] disabled:opacity-50"
            >
              <XCircle className="w-4 h-4" aria-hidden="true" />
              <span>{isCancelling ? 'Cancelling…' : 'Cancel Queued Job'}</span>
            </button>
          )}
        </div>
      </div>

      {/* Live Job Progress */}
      {job && (
        <div
          aria-live="polite"
          className="p-4 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] space-y-2.5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-mono font-bold text-[#0A0A0A]">
            <span>
              Job: {job.job_id.slice(0, 8)}… • Stage: {job.current_stage}
            </span>
            <span>{job.progress}%</span>
          </div>

          <div
            role="progressbar"
            aria-valuenow={job.progress}
            aria-valuemin={0}
            aria-valuemax={100}
            className="w-full h-3 bg-white border-2 border-[#0A0A0A] rounded overflow-hidden"
          >
            <div
              className="h-full bg-[#FF2E63] transition-all duration-200"
              style={{ width: `${Math.min(100, Math.max(0, job.progress))}%` }}
            />
          </div>

          <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] font-mono text-neutral-700">
            <span>Status: {job.status}</span>
            {job.started_at && <span>Started: {formatDate(job.started_at)}</span>}
            {job.completed_at && <span>Completed: {formatDate(job.completed_at)}</span>}
            <span>Updated: {formatDate(job.updated_at)}</span>
          </div>

          {job.status === 'processing' && (
            <p className="text-[11px] text-neutral-600">
              Running transcription jobs cannot be cancelled mid-execution.
            </p>
          )}

          {job.status === 'failed' && job.error_message && (
            <div className="p-2.5 rounded border border-[#0A0A0A] bg-white text-xs text-[#FF2E63] font-medium">
              {job.error_message}
            </div>
          )}
        </div>
      )}

      {/* Action Error */}
      {actionError && (
        <div
          role="alert"
          className="p-3.5 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] flex items-start gap-2.5 text-xs"
        >
          <AlertCircle className="w-4 h-4 text-[#FF2E63] shrink-0 mt-0.5" aria-hidden="true" />
          <span className="text-[#0A0A0A] font-medium">{actionError}</span>
        </div>
      )}

      {/* Completed Transcript Summary */}
      {transcript && (
        <div className="p-4 rounded-lg border-2 border-[#0A0A0A] bg-[#FFE600]/20 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-2.5">
            <CheckCircle2 className="w-5 h-5 text-[#0A0A0A] shrink-0 mt-0.5" aria-hidden="true" />
            <div className="text-xs space-y-0.5">
              <p className="font-black text-[#0A0A0A]">Transcript ready</p>
              <p className="font-mono text-neutral-700">
                Language: {transcript.language ?? 'auto'} • Segments: {transcript.segment_count} •
                Audio: {formatDuration(transcript.audio_duration)}
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
