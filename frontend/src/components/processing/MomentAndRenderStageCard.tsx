import { useCallback, useEffect, useState } from 'react'
import {
  AlertCircle,
  Film,
  Lock,
  RefreshCw,
  Sparkles,
  XCircle,
} from 'lucide-react'
import { isJobActive, useJobPolling } from '../../hooks/useJobPolling'
import { ApiError } from '../../services/apiClient'
import { processingService } from '../../services/processingService'
import type {
  RenderJobItemResponse,
  RenderJobResponse,
  TranscriptDetailResponse,
} from '../../types/api'
import { formatDate, formatDuration } from '../../utils/formatters'

export interface MomentAndRenderStageCardProps {
  videoId: string
  transcript: TranscriptDetailResponse | null
}

function getRenderStorageKey(videoId: string): string {
  return `clippora_render_job_${videoId}`
}

function readPersistedRenderJobId(videoId: string): string | null {
  try {
    return window.localStorage.getItem(getRenderStorageKey(videoId))
  } catch {
    return null
  }
}

function persistRenderJobId(videoId: string, jobId: string | null): void {
  try {
    if (jobId) {
      window.localStorage.setItem(getRenderStorageKey(videoId), jobId)
    } else {
      window.localStorage.removeItem(getRenderStorageKey(videoId))
    }
  } catch {
    // Ignore storage errors
  }
}

export const MomentAndRenderStageCard = ({
  videoId,
  transcript,
}: MomentAndRenderStageCardProps) => {
  const [renderJobId, setRenderJobId] = useState<string | null>(() =>
    readPersistedRenderJobId(videoId)
  )
  const [renderJob, setRenderJob] = useState<RenderJobResponse | null>(null)
  const [renderItems, setRenderItems] = useState<RenderJobItemResponse[]>([])
  const [renderError, setRenderError] = useState<string | null>(null)
  const [isActionBusy, setIsActionBusy] = useState(false)

  useEffect(() => {
    setRenderJobId(readPersistedRenderJobId(videoId))
    setRenderJob(null)
    setRenderItems([])
    setRenderError(null)
  }, [videoId])

  const fetchRenderState = useCallback(async (id: string, signal: AbortSignal) => {
    const [jobRes, itemsRes] = await Promise.all([
      processingService.getRenderBatchStatus(id, { signal }),
      processingService.getRenderBatchItems(id, { signal }),
    ])
    return { job: jobRes, items: itemsRes }
  }, [])

  useJobPolling<{ job: RenderJobResponse; items: RenderJobItemResponse[] }>({
    jobId: renderJobId,
    enabled:
      Boolean(renderJobId) && (renderJob === null || isJobActive(renderJob.status)),
    intervalMs: 2500,
    fetcher: fetchRenderState,
    onData: ({ job, items }) => {
      setRenderJob(job)
      setRenderItems(items)
      setRenderError(null)
    },
    onError: (err) => {
      if (err instanceof ApiError && err.status === 404) {
        persistRenderJobId(videoId, null)
        setRenderJobId(null)
        setRenderJob(null)
        setRenderItems([])
        return
      }
      setRenderError(err.message)
    },
  })

  const handleCancelRender = async () => {
    if (!renderJob || renderJob.status !== 'queued' || isActionBusy) {
      return
    }
    setIsActionBusy(true)
    setRenderError(null)
    try {
      const updated = await processingService.cancelRenderBatch(renderJob.job_id)
      setRenderJob(updated)
    } catch (error) {
      setRenderError(
        error instanceof Error ? error.message : 'Failed to cancel render job.'
      )
    } finally {
      setIsActionBusy(false)
    }
  }

  const handleRetryRender = async () => {
    if (!renderJob || isActionBusy) {
      return
    }
    setIsActionBusy(true)
    setRenderError(null)
    try {
      const updated = await processingService.retryRenderBatch(renderJob.job_id)
      setRenderJob(updated)
    } catch (error) {
      setRenderError(
        error instanceof Error ? error.message : 'Failed to retry failed clips.'
      )
    } finally {
      setIsActionBusy(false)
    }
  }

  const hasTranscript = Boolean(transcript)

  return (
    <div className="space-y-4">
      {/* Step 2: AI Moment Detection */}
      <div className="p-5 rounded-xl border-2 border-[#0A0A0A] bg-white space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 pb-3 border-b-2 border-[#0A0A0A]">
          <div>
            <span className="inline-block px-2 py-0.5 text-[10px] font-mono font-bold uppercase tracking-wider bg-[#F5F5F5] text-[#0A0A0A] border border-[#0A0A0A] rounded mb-1.5">
              Step 2 • Moment Detection
            </span>
            <h4 className="text-lg font-black text-[#0A0A0A] flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-[#FF2E63]" aria-hidden="true" />
              <span>Detect Interesting Moments</span>
            </h4>
          </div>
          <span className="self-start px-2.5 py-1 text-xs font-mono font-bold uppercase bg-[#F5F5F5] text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-md">
            {!hasTranscript ? 'locked' : 'endpoint unavailable'}
          </span>
        </div>

        {!hasTranscript ? (
          <div className="p-3.5 rounded-lg border-2 border-dashed border-[#0A0A0A] bg-[#F5F5F5] flex items-center gap-2.5 text-xs text-neutral-700">
            <Lock className="w-4 h-4 shrink-0" aria-hidden="true" />
            <span>Complete transcription (Step 1) before running AI moment detection.</span>
          </div>
        ) : (
          <div className="p-4 rounded-lg border-2 border-dashed border-[#0A0A0A] bg-[#F5F5F5] space-y-1.5 text-xs text-neutral-700">
            <p className="font-bold text-[#0A0A0A]">
              Backend HTTP endpoint for moment detection is not yet exposed
            </p>
            <p className="leading-relaxed">
              Transcript is ready, but Phase 4{' '}
              <code className="font-mono bg-white px-1 border border-[#0A0A0A] rounded">
                detect_moments_for_video
              </code>{' '}
              currently exists only as a backend Python service without a FastAPI route in{' '}
              <code className="font-mono bg-white px-1 border border-[#0A0A0A] rounded">
                backend/app/api/routes/
              </code>
              .
            </p>
          </div>
        )}
      </div>

      {/* Step 3: Clip Rendering */}
      <div className="p-5 rounded-xl border-2 border-[#0A0A0A] bg-white space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 pb-3 border-b-2 border-[#0A0A0A]">
          <div>
            <span className="inline-block px-2 py-0.5 text-[10px] font-mono font-bold uppercase tracking-wider bg-[#F5F5F5] text-[#0A0A0A] border border-[#0A0A0A] rounded mb-1.5">
              Step 3 • Batch Rendering
            </span>
            <h4 className="text-lg font-black text-[#0A0A0A] flex items-center gap-2">
              <Film className="w-4 h-4 text-[#FF2E63]" aria-hidden="true" />
              <span>Generate &amp; Render Clips</span>
            </h4>
          </div>
          <span className="self-start px-2.5 py-1 text-xs font-mono font-bold uppercase bg-[#F5F5F5] text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-md">
            {renderJob ? renderJob.status : 'requires candidates'}
          </span>
        </div>

        {!renderJob && (
          <div className="p-4 rounded-lg border-2 border-dashed border-[#0A0A0A] bg-[#F5F5F5] flex items-start gap-2.5 text-xs text-neutral-700">
            <Lock className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
            <p className="leading-relaxed">
              <code className="font-mono bg-white px-1 border border-[#0A0A0A] rounded">
                POST /api/render/batches
              </code>{' '}
              requires at least one validated moment candidate (
              <code className="font-mono">candidate_id</code>,{' '}
              <code className="font-mono">start_time</code>,{' '}
              <code className="font-mono">end_time</code>). Clip rendering unlocks once Step 2
              moment detection exposes candidates over HTTP.
            </p>
          </div>
        )}

        {/* Active / Existing Render Batch Monitor */}
        {renderJob && (
          <div className="p-4 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-mono font-bold text-[#0A0A0A]">
              <span>
                Batch {renderJob.job_id.slice(0, 8)}… • Stage: {renderJob.current_stage}
              </span>
              <span>{Math.round(renderJob.progress_percentage)}%</span>
            </div>

            <div
              role="progressbar"
              aria-valuenow={Math.round(renderJob.progress_percentage)}
              aria-valuemin={0}
              aria-valuemax={100}
              className="w-full h-3 bg-white border-2 border-[#0A0A0A] rounded overflow-hidden"
            >
              <div
                className="h-full bg-[#FF2E63] transition-all duration-200"
                style={{
                  width: `${Math.min(100, Math.max(0, renderJob.progress_percentage))}%`,
                }}
              />
            </div>

            <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] font-mono text-neutral-700">
              <span>Completed: {renderJob.completed_clips}/{renderJob.total_clips}</span>
              <span>Failed: {renderJob.failed_clips}</span>
              {renderJob.started_at && <span>Started: {formatDate(renderJob.started_at)}</span>}
              {renderJob.completed_at && (
                <span>Completed: {formatDate(renderJob.completed_at)}</span>
              )}
            </div>

            {renderJob.status === 'partially_completed' && (
              <p className="text-xs font-medium text-[#0A0A0A]">
                Batch partially completed: {renderJob.completed_clips} succeeded,{' '}
                {renderJob.failed_clips} failed.
              </p>
            )}

            {renderJob.error_summary && (
              <div className="p-2.5 rounded border border-[#0A0A0A] bg-white text-xs text-[#FF2E63]">
                {renderJob.error_summary}
              </div>
            )}

            <div className="flex flex-wrap gap-2">
              {renderJob.status === 'queued' && (
                <button
                  type="button"
                  disabled={isActionBusy}
                  onClick={() => void handleCancelRender()}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg hover:bg-[#FFE600] disabled:opacity-50"
                >
                  <XCircle className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>Cancel Queued Batch</span>
                </button>
              )}

              {(renderJob.status === 'failed' ||
                renderJob.status === 'partially_completed') &&
                renderJob.failed_clips > 0 && (
                  <button
                    type="button"
                    disabled={isActionBusy}
                    onClick={() => void handleRetryRender()}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-bold bg-[#FF2E63] text-white border-2 border-[#0A0A0A] rounded-lg hover:bg-[#E01E53] disabled:opacity-50"
                  >
                    <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>Retry Failed Clips</span>
                  </button>
                )}
            </div>

            {renderItems.length > 0 && (
              <ul className="space-y-2 pt-2 border-t border-[#0A0A0A]/20" role="list">
                {renderItems.map((item) => (
                  <li
                    key={item.item_id}
                    className="p-2.5 rounded border border-[#0A0A0A] bg-white flex flex-col sm:flex-row sm:items-center justify-between gap-1 text-xs font-mono"
                  >
                    <span>
                      Clip #{item.item_index + 1} ({formatDuration(item.start_time)}–
                      {formatDuration(item.end_time)})
                    </span>
                    <span className="font-bold">
                      {item.status} ({item.current_stage})
                      {item.error_message ? ` — ${item.error_message}` : ''}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}

        {renderError && (
          <div
            role="alert"
            className="p-3 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] flex items-start gap-2 text-xs"
          >
            <AlertCircle className="w-4 h-4 text-[#FF2E63] shrink-0 mt-0.5" aria-hidden="true" />
            <span>{renderError}</span>
          </div>
        )}
      </div>
    </div>
  )
}
