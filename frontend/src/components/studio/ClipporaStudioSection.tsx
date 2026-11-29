import { useCallback, useRef, useState } from 'react'
import {
  AlertCircle,
  Archive,
  CheckCircle2,
  Download,
  FileVideo,
  Link2,
  Loader2,
  RefreshCw,
  Scissors,
  Sparkles,
  Subtitles,
  Upload,
  X,
} from 'lucide-react'
import { isJobActive, useJobPolling } from '../../hooks/useJobPolling'
import { ApiError } from '../../services/apiClient'
import { clippingService } from '../../services/clippingService'
import { processingService } from '../../services/processingService'
import { videoService } from '../../services/videoService'
import type {
  ClipCountOption,
  ClippingJobResponse,
  UploadProgressEvent,
  YouTubeIngestionJobResponse,
} from '../../types/api'
import { formatDuration } from '../../utils/formatters'
import {
  formatBytes,
  MAX_UPLOAD_SIZE_MB,
  validateMp4File,
  validateYouTubeUrlInput,
} from '../../utils/uploadValidation'
import { Container } from '../ui/Container'

const CLIP_COUNT_OPTIONS: ClipCountOption[] = [10, 30, 50, 100]
const STORAGE_KEY = 'clippora_active_clipping_job'
const YOUTUBE_INGESTION_STORAGE_KEY = 'clippora_active_youtube_ingestion_job'

function readPersistedJobId(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY)
  } catch {
    return null
  }
}

function persistJobId(jobId: string | null): void {
  try {
    if (jobId) {
      window.localStorage.setItem(STORAGE_KEY, jobId)
    } else {
      window.localStorage.removeItem(STORAGE_KEY)
    }
  } catch {
    // Ignore storage errors
  }
}

function readPersistedIngestionJobId(): string | null {
  try {
    return window.localStorage.getItem(YOUTUBE_INGESTION_STORAGE_KEY)
  } catch {
    return null
  }
}

function persistIngestionJobId(jobId: string | null): void {
  try {
    if (jobId) {
      window.localStorage.setItem(YOUTUBE_INGESTION_STORAGE_KEY, jobId)
    } else {
      window.localStorage.removeItem(YOUTUBE_INGESTION_STORAGE_KEY)
    }
  } catch {
    // Ignore storage errors
  }
}

function getStageLabel(stage: string): string {
  switch (stage) {
    case 'queued':
    case 'extracting_audio':
      return 'Preparing video'
    case 'transcribing_priority':
    case 'chunking_audio':
      return 'Processing priority segment'
    case 'transcribing':
      return 'Transcribing audio'
    case 'detecting_moments':
    case 'ranking_candidates':
      return 'Finding best moments'
    case 'rendering_priority':
      return 'Rendering first 3 clips'
    case 'creating_clips':
      return 'Rendering clips'
    case 'adding_subtitles':
      return 'Adding subtitles'
    case 'finalizing':
      return 'Finalizing clips'
    case 'completed':
      return 'All available clips completed'
    case 'partially_completed':
      return 'All available clips completed (partial)'
    case 'cancelled':
      return 'Processing cancelled'
    case 'failed':
      return 'Processing failed'
    default:
      return 'Processing video'
  }
}

export const ClipporaStudioSection = () => {
  const fileInputRef = useRef<HTMLInputElement | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  const [inputMode, setInputMode] = useState<'file' | 'youtube'>('file')
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [youtubeUrl, setYoutubeUrl] = useState('')
  const [confirmRights, setConfirmRights] = useState(false)
  const [clipCount, setClipCount] = useState<ClipCountOption>(10)
  const [isDragActive, setIsDragActive] = useState(false)
  const [uploadProgress, setUploadProgress] = useState<UploadProgressEvent | null>(null)
  const [isUploading, setIsUploading] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  const [jobId, setJobId] = useState<string | null>(() => readPersistedJobId())
  const [job, setJob] = useState<ClippingJobResponse | null>(null)
  const [ingestionJobId, setIngestionJobId] = useState<string | null>(
    () => readPersistedIngestionJobId()
  )
  const [ingestionJob, setIngestionJob] =
    useState<YouTubeIngestionJobResponse | null>(null)
  const [isRetrying, setIsRetrying] = useState(false)
  const [isRetryingIngestion, setIsRetryingIngestion] = useState(false)
  const [isCancelling, setIsCancelling] = useState(false)
  const [isCancellingIngestion, setIsCancellingIngestion] = useState(false)
  const [isExportingZip, setIsExportingZip] = useState(false)
  const [exportError, setExportError] = useState<string | null>(null)

  const isJobRunning = Boolean(jobId) && (job === null || isJobActive(job.status))
  const isIngestionRunning =
    Boolean(ingestionJobId) &&
    (ingestionJob === null ||
      ingestionJob.status === 'QUEUED' ||
      ingestionJob.status === 'DOWNLOADING' ||
      (ingestionJob.status === 'INGESTED' &&
        Boolean(ingestionJob.requested_clip_count) &&
        !ingestionJob.clipping_job_id &&
        !ingestionJob.error_message))
  const isBusy = isUploading || isJobRunning || isIngestionRunning

  const fetchJob = useCallback(
    (id: string, signal: AbortSignal) => clippingService.getClippingJob(id, { signal }),
    []
  )

  const handleJobData = useCallback((data: ClippingJobResponse) => {
    setJob(data)
    setErrorMessage(null)
  }, [])

  const handleJobError = useCallback((error: Error) => {
    if (error instanceof ApiError && error.status === 404) {
      persistJobId(null)
      setJobId(null)
      setJob(null)
      return
    }
    setErrorMessage(error.message)
  }, [])

  useJobPolling<ClippingJobResponse>({
    jobId,
    enabled: Boolean(jobId) && (job === null || isJobActive(job.status)),
    intervalMs: 1500,
    fetcher: fetchJob,
    onData: handleJobData,
    onError: handleJobError,
  })

  const fetchIngestionJob = useCallback(
    (id: string, signal: AbortSignal) =>
      videoService.getYouTubeIngestionJob(id, { signal }),
    []
  )

  const handleIngestionJobData = useCallback(
    (data: YouTubeIngestionJobResponse) => {
      setIngestionJob(data)
      setErrorMessage(data.error_message ?? null)
      if (data.status === 'INGESTED' && data.clipping_job_id) {
        persistIngestionJobId(null)
        setIngestionJobId(null)
        persistJobId(data.clipping_job_id)
        setJobId(data.clipping_job_id)
        setJob(null)
      } else if (data.status === 'INGESTED' && data.error_message) {
        setErrorMessage(`Video ready, but clipping could not start: ${data.error_message}`)
      }
    },
    []
  )

  const handleIngestionJobError = useCallback((error: Error) => {
    if (error instanceof ApiError && error.status === 404) {
      persistIngestionJobId(null)
      setIngestionJobId(null)
      setIngestionJob(null)
      return
    }
    setErrorMessage(error.message)
  }, [])

  useJobPolling<YouTubeIngestionJobResponse>({
    jobId: ingestionJobId,
    enabled: isIngestionRunning,
    intervalMs: 1500,
    fetcher: fetchIngestionJob,
    onData: handleIngestionJobData,
    onError: handleIngestionJobError,
  })

  const handleFilePicked = (file: File | null) => {
    if (isBusy) {
      return
    }
    setErrorMessage(null)
    if (!file) {
      setSelectedFile(null)
      return
    }
    const validation = validateMp4File(file)
    if (!validation.valid) {
      setSelectedFile(null)
      setErrorMessage(validation.error ?? 'Selected file is invalid.')
      return
    }
    setSelectedFile(file)
  }

  const handleDrop = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    event.stopPropagation()
    setIsDragActive(false)
    if (!isBusy) {
      handleFilePicked(event.dataTransfer.files?.[0] ?? null)
    }
  }

  const handleStartClipping = async () => {
    if (isBusy) {
      return
    }

    if (inputMode === 'youtube') {
      const ytValidation = validateYouTubeUrlInput(youtubeUrl)
      if (!ytValidation.valid) {
        setErrorMessage(ytValidation.error ?? 'Please enter a valid YouTube URL.')
        return
      }
      if (!confirmRights) {
        setErrorMessage(
          'Please confirm that you own or have permission to process this YouTube video.'
        )
        return
      }

      const controller = new AbortController()
      abortRef.current = controller
      setIsUploading(true)
      setErrorMessage(null)
      setExportError(null)
      persistJobId(null)
      setJobId(null)
      setJob(null)
      persistIngestionJobId(null)
      setIngestionJobId(null)
      setIngestionJob(null)

      try {
        const response = await clippingService.startYouTubeClippingJob(
          {
            url: youtubeUrl.trim(),
            confirm_rights: confirmRights,
            requested_clip_count: clipCount,
          },
          { signal: controller.signal }
        )
        persistIngestionJobId(response.job_id)
        setIngestionJobId(response.job_id)
        setIngestionJob(response)
      } catch (error) {
        if (error instanceof ApiError && error.isAborted) {
          setErrorMessage('Request was cancelled.')
        } else {
          setErrorMessage(
            error instanceof Error ? error.message : 'Failed to ingest YouTube video.'
          )
        }
      } finally {
        setIsUploading(false)
        abortRef.current = null
      }
      return
    }

    if (!selectedFile) {
      return
    }
    const validation = validateMp4File(selectedFile)
    if (!validation.valid) {
      setErrorMessage(validation.error ?? 'Selected file is invalid.')
      return
    }

    const controller = new AbortController()
    abortRef.current = controller
    setIsUploading(true)
    setErrorMessage(null)
    setExportError(null)
    persistIngestionJobId(null)
    setIngestionJobId(null)
    setIngestionJob(null)
    persistJobId(null)
    setJobId(null)
    setJob(null)
    setUploadProgress({
      loaded: 0,
      total: selectedFile.size,
      percentage: 0,
      isAwaitingServer: false,
    })

    try {
      const response = await clippingService.startClippingJob(selectedFile, clipCount, {
        signal: controller.signal,
        onProgress: (evt) => setUploadProgress(evt),
      })
      persistJobId(response.job_id)
      setJobId(response.job_id)
      setJob(response)
    } catch (error) {
      if (error instanceof ApiError && error.isAborted) {
        setErrorMessage('Upload was cancelled.')
      } else {
        setErrorMessage(
          error instanceof Error ? error.message : 'Failed to start clipping job.'
        )
      }
    } finally {
      setIsUploading(false)
      setUploadProgress(null)
      abortRef.current = null
    }
  }

  const handleRetryJob = async () => {
    if (!jobId || isRetrying) {
      return
    }
    setIsRetrying(true)
    setErrorMessage(null)
    try {
      const updated = await clippingService.retryClippingJob(jobId)
      setJob(updated)
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : 'Failed to retry clipping job.'
      )
    } finally {
      setIsRetrying(false)
    }
  }

  const handleRetryIngestion = async () => {
    if (!ingestionJobId || isRetryingIngestion) {
      return
    }
    setIsRetryingIngestion(true)
    setErrorMessage(null)
    try {
      const updated = await videoService.retryYouTubeIngestionJob(ingestionJobId)
      setIngestionJob(updated)
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : 'Failed to retry YouTube ingestion.'
      )
    } finally {
      setIsRetryingIngestion(false)
    }
  }

  const handleCancelIngestion = async () => {
    if (!ingestionJobId || isCancellingIngestion) {
      return
    }
    setIsCancellingIngestion(true)
    try {
      const updated = await videoService.cancelYouTubeIngestionJob(ingestionJobId)
      setIngestionJob(updated)
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : 'Failed to cancel YouTube ingestion.'
      )
    } finally {
      setIsCancellingIngestion(false)
    }
  }

  const handleResetSession = () => {
    if (isBusy) {
      return
    }
    persistJobId(null)
    setJobId(null)
    setJob(null)
    persistIngestionJobId(null)
    setIngestionJobId(null)
    setIngestionJob(null)
    setSelectedFile(null)
    setErrorMessage(null)
    setExportError(null)
  }

  const handleDownloadBatchZip = async () => {
    if (!job?.render_job_id || isExportingZip) {
      return
    }
    setIsExportingZip(true)
    setExportError(null)
    try {
      const exp = await processingService.prepareBatchExport(job.render_job_id)
      await processingService.downloadBatchExportZip(
        job.render_job_id,
        exp.archive_filename
      )
    } catch (error) {
      setExportError(
        error instanceof Error ? error.message : 'Failed to export ZIP archive.'
      )
    } finally {
      setIsExportingZip(false)
    }
  }

  const completedClips = (job?.clips ?? []).filter(
    (c) => c.status === 'completed' && Boolean(c.stream_url)
  )
  const completedCount = job?.completed_clip_count ?? completedClips.length
  const failedCount =
    job?.failed_clip_count ??
    (job?.clips ?? []).filter((c) => c.status === 'failed').length
  const foundTotal = job?.found_clip_count ?? (job?.clips.length ?? 0)
  const remainingCount =
    job?.remaining_clip_count ??
    Math.max(0, foundTotal - completedCount - failedCount)
  const priorityReady =
    job?.priority_clips_ready ??
    (foundTotal > 0 && completedCount >= Math.min(3, foundTotal))

  return (
    <section
      id="clippora-studio"
      aria-labelledby="clippora-studio-heading"
      className="scroll-mt-28 py-16 sm:py-24 bg-[#F5F5F5] border-t-4 border-b-4 border-[#0A0A0A]"
    >
      <Container size="default">
        {/* Studio Header */}
        <div className="max-w-3xl mb-8">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-mono font-bold uppercase tracking-wider bg-[#FFE600] text-[#0A0A0A] border-2 border-[#0A0A0A] rounded shadow-[2px_2px_0px_0px_#0A0A0A] mb-3">
            <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
            <span>One-Click AI Studio</span>
          </span>
          <h2
            id="clippora-studio-heading"
            className="text-3xl sm:text-4xl font-black tracking-tight text-[#0A0A0A]"
          >
            Clippora Studio
          </h2>
          <p className="mt-2 text-sm sm:text-base text-neutral-700">
            Attach your MP4 video, choose how many clips you want, and press Start Clipping. Clippora automatically finds the best moments and renders vertical 9:16 shorts with burned-in subtitles.
          </p>
        </div>

        {/* Main Studio Card: Setup / Progress */}
        {!job && (
          <div className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 sm:p-8 shadow-[6px_6px_0px_0px_#0A0A0A] space-y-6">
            {/* Step 1: Attach Video or YouTube URL */}
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <span className="text-xs font-mono font-bold uppercase tracking-wider text-[#0A0A0A]">
                  1. Attach Video (MP4 up to {MAX_UPLOAD_SIZE_MB} MB or YouTube URL)
                </span>
                <div className="inline-flex rounded-lg border-2 border-[#0A0A0A] overflow-hidden bg-white">
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => {
                      setInputMode('file')
                      setErrorMessage(null)
                    }}
                    className={`px-3 py-1.5 text-xs font-bold inline-flex items-center gap-1.5 transition-colors ${
                      inputMode === 'file'
                        ? 'bg-[#0A0A0A] text-white'
                        : 'bg-white text-[#0A0A0A] hover:bg-[#F5F5F5]'
                    }`}
                  >
                    <FileVideo className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>Upload MP4</span>
                  </button>
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => {
                      setInputMode('youtube')
                      setErrorMessage(null)
                    }}
                    className={`px-3 py-1.5 text-xs font-bold inline-flex items-center gap-1.5 border-l-2 border-[#0A0A0A] transition-colors ${
                      inputMode === 'youtube'
                        ? 'bg-[#0A0A0A] text-white'
                        : 'bg-white text-[#0A0A0A] hover:bg-[#F5F5F5]'
                    }`}
                  >
                    <Link2 className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>YouTube URL</span>
                  </button>
                </div>
              </div>

              {inputMode === 'file' ? (
                <>
                  {selectedFile && !isBusy && (
                    <div className="flex justify-end">
                      <button
                        type="button"
                        onClick={() => setSelectedFile(null)}
                        className="inline-flex items-center gap-1 text-xs font-bold text-[#FF2E63] hover:underline"
                      >
                        <X className="w-3.5 h-3.5" aria-hidden="true" />
                        <span>Replace Video</span>
                      </button>
                    </div>
                  )}

                  <div
                    onDrop={handleDrop}
                    onDragOver={(e) => {
                      e.preventDefault()
                      if (!isBusy && !isDragActive) setIsDragActive(true)
                    }}
                    onDragLeave={(e) => {
                      e.preventDefault()
                      setIsDragActive(false)
                    }}
                    className={`rounded-xl border-2 border-dashed p-6 sm:p-8 text-center transition-colors ${
                      isDragActive
                        ? 'border-[#FF2E63] bg-[#FFE600]/25'
                        : 'border-[#0A0A0A] bg-[#F5F5F5]'
                    }`}
                  >
                    <input
                      ref={fileInputRef}
                      type="file"
                      accept=".mp4,video/mp4"
                      disabled={isBusy}
                      onChange={(e) => {
                        handleFilePicked(e.target.files?.[0] ?? null)
                        e.target.value = ''
                      }}
                      aria-label="Attach MP4 video file"
                      className="sr-only"
                    />

                    {selectedFile ? (
                      <div className="flex flex-col items-center gap-2">
                        <div className="w-12 h-12 rounded-xl bg-[#FFE600] border-2 border-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A] flex items-center justify-center">
                          <FileVideo className="w-6 h-6 text-[#0A0A0A]" aria-hidden="true" />
                        </div>
                        <p className="text-sm sm:text-base font-black text-[#0A0A0A] break-all">
                          {selectedFile.name}
                        </p>
                        <p className="text-xs font-mono text-neutral-600">
                          {formatBytes(selectedFile.size)} • MP4 ready
                        </p>
                      </div>
                    ) : (
                      <div className="space-y-3">
                        <div className="mx-auto w-12 h-12 rounded-xl bg-white border-2 border-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A] flex items-center justify-center">
                          <Upload className="w-5 h-5 text-[#FF2E63]" aria-hidden="true" />
                        </div>
                        <div>
                          <p className="text-sm sm:text-base font-bold text-[#0A0A0A]">
                            Drag and drop your MP4 video here
                          </p>
                          <p className="text-xs text-neutral-600 mt-0.5">
                            or browse from your computer
                          </p>
                        </div>
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => fileInputRef.current?.click()}
                          className="inline-flex items-center gap-2 px-4 py-2 text-sm font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FFE600] transition-colors"
                        >
                          <FileVideo className="w-4 h-4" aria-hidden="true" />
                          <span>Browse Files</span>
                        </button>
                      </div>
                    )}
                  </div>
                </>
              ) : (
                <div className="rounded-xl border-2 border-[#0A0A0A] bg-[#F5F5F5] p-5 space-y-3">
                  <div className="relative">
                    <Link2
                      className="w-4 h-4 text-neutral-500 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
                      aria-hidden="true"
                    />
                    <input
                      type="url"
                      value={youtubeUrl}
                      onChange={(e) => setYoutubeUrl(e.target.value)}
                      disabled={isBusy}
                      aria-label="YouTube video URL"
                      placeholder="https://www.youtube.com/watch?v=..."
                      className="w-full pl-10 pr-3.5 py-2.5 text-sm bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg focus:outline-none focus:ring-2 focus:ring-[#FF2E63] disabled:opacity-50"
                    />
                  </div>
                  <label className="flex items-start gap-2.5 text-xs font-medium text-[#0A0A0A] cursor-pointer">
                    <input
                      type="checkbox"
                      checked={confirmRights}
                      onChange={(e) => setConfirmRights(e.target.checked)}
                      disabled={isBusy}
                      className="mt-0.5 w-4 h-4 accent-[#FF2E63] border-2 border-[#0A0A0A] rounded shrink-0"
                    />
                    <span>
                      I confirm that I own or have explicit permission to process this YouTube video.
                    </span>
                  </label>
                </div>
              )}
            </div>

            {/* Step 2: Choose Clip Count */}
            <div className="space-y-3">
              <span className="block text-xs font-mono font-bold uppercase tracking-wider text-[#0A0A0A]">
                2. Choose Clip Count
              </span>
              <div
                className="grid grid-cols-2 sm:grid-cols-4 gap-3"
                role="group"
                aria-label="Choose clip count"
              >
                {CLIP_COUNT_OPTIONS.map((count) => {
                  const active = clipCount === count
                  return (
                    <button
                      key={count}
                      type="button"
                      disabled={isBusy}
                      onClick={() => setClipCount(count)}
                      className={`py-3 px-4 text-sm font-black rounded-xl border-2 border-[#0A0A0A] transition-all ${
                        active
                          ? 'bg-[#FFE600] text-[#0A0A0A] shadow-[3px_3px_0px_0px_#0A0A0A]'
                          : 'bg-white text-[#0A0A0A] hover:bg-[#F5F5F5]'
                      }`}
                    >
                      {count} clips
                    </button>
                  )
                })}
              </div>
            </div>

            {/* Upload Progress Bar (when uploading) */}
            {isUploading && uploadProgress && (
              <div
                aria-live="polite"
                className="p-4 rounded-xl border-2 border-[#0A0A0A] bg-[#F5F5F5] space-y-2"
              >
                <div className="flex items-center justify-between text-xs font-mono font-bold text-[#0A0A0A]">
                  <span className="inline-flex items-center gap-2">
                    <Loader2 className="w-4 h-4 animate-spin text-[#FF2E63]" aria-hidden="true" />
                    {uploadProgress.isAwaitingServer
                      ? 'Uploaded — starting AI clipping pipeline...'
                      : 'Uploading video...'}
                  </span>
                  <span>{uploadProgress.percentage}%</span>
                </div>
                <div
                  role="progressbar"
                  aria-valuenow={uploadProgress.percentage}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  className="w-full h-3 bg-white border-2 border-[#0A0A0A] rounded overflow-hidden"
                >
                  <div
                    className="h-full bg-[#FF2E63] transition-all duration-150"
                    style={{ width: `${uploadProgress.percentage}%` }}
                  />
                </div>
              </div>
            )}

            {/* Error Alert */}
            {errorMessage && (
              <div
                role="alert"
                className="p-4 rounded-xl border-2 border-[#0A0A0A] bg-[#F5F5F5] flex items-start gap-2.5 text-sm"
              >
                <AlertCircle className="w-5 h-5 text-[#FF2E63] shrink-0 mt-0.5" aria-hidden="true" />
                <span className="font-medium text-[#0A0A0A]">{errorMessage}</span>
              </div>
            )}

            {ingestionJob && !job && (
              <div
                role={ingestionJob.status === 'FAILED' ? 'alert' : 'status'}
                aria-live="polite"
                className="p-4 rounded-xl border-2 border-[#0A0A0A] bg-[#F5F5F5] space-y-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-start gap-2.5">
                    {isIngestionRunning ? (
                      <Loader2 className="w-4 h-4 animate-spin text-[#FF2E63] shrink-0 mt-0.5" aria-hidden="true" />
                    ) : ingestionJob.status === 'FAILED' ? (
                      <AlertCircle className="w-4 h-4 text-[#FF2E63] shrink-0 mt-0.5" aria-hidden="true" />
                    ) : (
                      <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
                    )}
                    <div>
                      <p className="text-sm font-bold text-[#0A0A0A]">
                        {ingestionJob.status === 'QUEUED'
                          ? 'Preparing YouTube video.'
                          : ingestionJob.status === 'DOWNLOADING'
                            ? 'Downloading YouTube video.'
                            : ingestionJob.status === 'INGESTED'
                              ? 'Video ready. Starting clipping.'
                              : ingestionJob.status === 'CANCELLED'
                                ? 'YouTube ingestion cancelled.'
                                : 'YouTube download failed.'}
                      </p>
                      {ingestionJob.status_message && (
                        <p className="mt-1 text-xs text-neutral-700">
                          {ingestionJob.status_message}
                        </p>
                      )}
                      {ingestionJob.error_message && (
                        <p className="mt-1 text-xs text-[#B42318]">
                          {ingestionJob.error_message}
                        </p>
                      )}
                    </div>
                  </div>
                  {(['FAILED', 'CANCELLED'].includes(ingestionJob.status) ||
                    (ingestionJob.status === 'INGESTED' &&
                      Boolean(ingestionJob.error_message))) && (
                    <button
                      type="button"
                      disabled={isRetryingIngestion}
                      onClick={() => void handleRetryIngestion()}
                      className="inline-flex items-center gap-2 px-3 py-2 text-xs font-bold bg-[#FFE600] text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg disabled:opacity-50"
                    >
                      <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
                      <span>{isRetryingIngestion ? 'Retrying…' : 'Retry download'}</span>
                    </button>
                  )}
                  {ingestionJob.status === 'DOWNLOADING' && (
                    <button
                      type="button"
                      disabled={isCancellingIngestion}
                      onClick={() => void handleCancelIngestion()}
                      className="inline-flex items-center gap-2 px-3 py-2 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg disabled:opacity-50"
                    >
                      <X className="w-3.5 h-3.5" aria-hidden="true" />
                      <span>{isCancellingIngestion ? 'Cancelling…' : 'Cancel download'}</span>
                    </button>
                  )}
                </div>
                {ingestionJob.progress_percentage !== null &&
                  ingestionJob.progress_percentage !== undefined && (
                    <div className="space-y-1">
                      <div className="flex justify-between text-[11px] font-mono font-bold">
                        <span>Download progress</span>
                        <span>{ingestionJob.progress_percentage}%</span>
                      </div>
                      <div
                        role="progressbar"
                        aria-valuenow={ingestionJob.progress_percentage}
                        aria-valuemin={0}
                        aria-valuemax={100}
                        className="h-2.5 bg-white border border-[#0A0A0A] rounded overflow-hidden"
                      >
                        <div
                          className="h-full bg-[#FF2E63]"
                          style={{ width: `${ingestionJob.progress_percentage}%` }}
                        />
                      </div>
                    </div>
                  )}
              </div>
            )}

            {/* YouTube Downloading Banner */}
            {isUploading && inputMode === 'youtube' && (
              <div
                aria-live="polite"
                className="p-4 rounded-xl border-2 border-[#0A0A0A] bg-[#F5F5F5] flex items-center gap-2.5 text-xs font-mono font-bold text-[#0A0A0A]"
              >
                <Loader2 className="w-4 h-4 animate-spin text-[#FF2E63]" aria-hidden="true" />
                <span>Preparing the YouTube ingestion job...</span>
              </div>
            )}

            {/* Step 3: START CLIPPING */}
            <div className="pt-2 flex flex-col sm:flex-row sm:items-center gap-3">
              <button
                type="button"
                disabled={
                  isBusy ||
                  (inputMode === 'file' ? !selectedFile : !youtubeUrl.trim())
                }
                onClick={() => void handleStartClipping()}
                className="w-full sm:w-auto inline-flex items-center justify-center gap-2.5 px-8 py-4 text-base font-black uppercase tracking-wide bg-[#FF2E63] text-white border-2 border-[#0A0A0A] rounded-xl shadow-[4px_4px_0px_0px_#0A0A0A] hover:bg-[#E01E53] disabled:opacity-50 disabled:cursor-not-allowed transition-all"
              >
                {isUploading ? (
                  <>
                    <Loader2 className="w-5 h-5 animate-spin" aria-hidden="true" />
                    <span>{inputMode === 'youtube' ? 'Ingesting…' : 'Uploading…'}</span>
                  </>
                ) : (
                  <>
                    <Scissors className="w-5 h-5 -rotate-45" aria-hidden="true" />
                    <span>Start Clipping</span>
                  </>
                )}
              </button>

              {isUploading && (
                <button
                  type="button"
                  onClick={() => abortRef.current?.abort()}
                  className="px-4 py-3 text-sm font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-xl hover:bg-[#F5F5F5]"
                >
                  Cancel
                </button>
              )}
            </div>
          </div>
        )}

        {/* Active / Completed Job Experience */}
        {job && (
          <div className="space-y-6">
            <div className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 sm:p-8 shadow-[6px_6px_0px_0px_#0A0A0A] space-y-5">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                  <span className="inline-block px-2.5 py-0.5 text-[11px] font-mono font-bold uppercase tracking-wider bg-[#FFE600] text-[#0A0A0A] border border-[#0A0A0A] rounded mb-2">
                    {job.status}
                  </span>
                  <h3 className="text-xl sm:text-2xl font-black text-[#0A0A0A] flex items-center gap-2">
                    {isJobActive(job.status) ? (
                      <Loader2 className="w-5 h-5 animate-spin text-[#FF2E63]" aria-hidden="true" />
                    ) : job.status === 'failed' ? (
                      <AlertCircle className="w-5 h-5 text-[#FF2E63]" aria-hidden="true" />
                    ) : (
                      <CheckCircle2 className="w-5 h-5 text-[#0A0A0A]" aria-hidden="true" />
                    )}
                    <span>{getStageLabel(job.current_stage)}</span>
                  </h3>
                  {job.status_message && (
                    <p className="mt-1 text-sm text-neutral-700">{job.status_message}</p>
                  )}
                </div>

                {isJobActive(job.status) && (
                  <button
                    type="button"
                    disabled={isCancelling}
                    onClick={() => {
                      if (!jobId) return
                      setIsCancelling(true)
                      void clippingService
                        .cancelClippingJob(jobId)
                        .then((updated) => setJob(updated))
                        .catch((err) =>
                          setErrorMessage(
                            err instanceof Error ? err.message : 'Failed to cancel job.'
                          )
                        )
                        .finally(() => setIsCancelling(false))
                    }}
                    className="inline-flex items-center gap-2 px-4 py-2 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#F5F5F5] disabled:opacity-50"
                  >
                    <X className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>{isCancelling ? 'Cancelling…' : 'Cancel'}</span>
                  </button>
                )}

                {!isJobActive(job.status) && (
                  <div className="flex flex-wrap items-center gap-2.5">
                    {(job.status === 'failed' ||
                      job.status === 'partially_completed' ||
                      job.status === 'cancelled') && (
                      <button
                        type="button"
                        disabled={isRetrying}
                        onClick={() => void handleRetryJob()}
                        className="inline-flex items-center gap-2 px-4 py-2 text-xs font-bold bg-[#FFE600] text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-yellow-300 disabled:opacity-50"
                      >
                        <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
                        <span>{isRetrying ? 'Retrying…' : 'Retry'}</span>
                      </button>
                    )}

                    <button
                      type="button"
                      onClick={handleResetSession}
                      className="inline-flex items-center gap-2 px-4 py-2 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#F5F5F5]"
                    >
                      <Upload className="w-3.5 h-3.5" aria-hidden="true" />
                      <span>Clip Another Video</span>
                    </button>
                  </div>
                )}
              </div>

              {/* Honest Progressive Status & Clip Counts (no invented percentage) */}
              {isJobActive(job.status) && (
                <div className="p-4 rounded-xl border-2 border-[#0A0A0A] bg-[#F5F5F5] space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-mono font-bold text-[#0A0A0A]">
                    <span className="inline-flex items-center gap-2">
                      <Loader2 className="w-3.5 h-3.5 animate-spin text-[#FF2E63]" aria-hidden="true" />
                      <span>
                        {priorityReady && remainingCount > 0
                          ? 'First clips completed — remaining clips processing in background'
                          : `Stage: ${getStageLabel(job.current_stage)}`}
                      </span>
                    </span>
                    {foundTotal > 0 && (
                      <span>
                        {completedCount} of {foundTotal} completed
                      </span>
                    )}
                  </div>

                  {(foundTotal > 0 || job.transcription_progress || job.incremental_detection) && (
                    <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono font-bold">
                      {job.transcription_progress && (
                        <span className="px-2 py-0.5 rounded bg-white text-[#0A0A0A] border border-[#0A0A0A]">
                          Chunks: {job.transcription_progress.completed_chunks}/{job.transcription_progress.total_chunks}
                        </span>
                      )}
                      {job.incremental_detection && (
                        <span className="px-2 py-0.5 rounded bg-white text-[#0A0A0A] border border-[#0A0A0A]">
                          Candidates: {job.incremental_detection.candidates_accepted}
                        </span>
                      )}
                      {foundTotal > 0 && (
                        <span className="px-2 py-0.5 rounded bg-[#FFE600] text-[#0A0A0A] border border-[#0A0A0A]">
                          Completed: {completedCount}
                        </span>
                      )}
                      {remainingCount > 0 && (
                        <span className="px-2 py-0.5 rounded bg-white text-[#0A0A0A] border border-[#0A0A0A]">
                          Remaining processing: {remainingCount}
                        </span>
                      )}
                      {failedCount > 0 && (
                        <span className="px-2 py-0.5 rounded bg-white text-[#FF2E63] border border-[#0A0A0A]">
                          Failed: {failedCount}
                        </span>
                      )}
                    </div>
                  )}
                </div>
              )}

              {!isJobActive(job.status) && foundTotal > 0 && (
                <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono font-bold">
                  <span className="px-2 py-0.5 rounded bg-[#FFE600] text-[#0A0A0A] border border-[#0A0A0A]">
                    Completed: {completedCount}
                  </span>
                  {failedCount > 0 && (
                    <span className="px-2 py-0.5 rounded bg-white text-[#FF2E63] border border-[#0A0A0A]">
                      Failed: {failedCount}
                    </span>
                  )}
                </div>
              )}

              {/* Error Banner */}
              {(errorMessage || job.error_message) && (
                <div
                  role="alert"
                  className="p-4 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] text-xs font-medium text-[#FF2E63]"
                >
                  {errorMessage ?? job.error_message}
                </div>
              )}

              {/* Batch ZIP Action when clips are ready */}
              {completedClips.length > 0 && job.render_job_id && (
                <div className="pt-2 border-t-2 border-[#0A0A0A] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <p className="text-sm font-bold text-[#0A0A0A]">
                    {completedClips.length} vertical 9:16 clip
                    {completedClips.length === 1 ? '' : 's'} ready with burned-in subtitles
                  </p>
                  <button
                    type="button"
                    disabled={isExportingZip}
                    onClick={() => void handleDownloadBatchZip()}
                    className="inline-flex items-center justify-center gap-2 px-4 py-2.5 text-xs font-bold bg-[#0A0A0A] text-white border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#FFE600] hover:bg-neutral-800 disabled:opacity-50"
                  >
                    {isExportingZip ? (
                      <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
                    ) : (
                      <Archive className="w-4 h-4" aria-hidden="true" />
                    )}
                    <span>{isExportingZip ? 'Preparing ZIP…' : 'Download All as ZIP'}</span>
                  </button>
                </div>
              )}

              {exportError && (
                <div role="alert" className="text-xs font-medium text-[#FF2E63]">
                  {exportError}
                </div>
              )}
            </div>

            {/* Automatic Results Grid */}
            {completedClips.length > 0 && (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
                {completedClips.map((clip) => {
                  const streamUrl = clippingService.resolveMediaUrl(clip.stream_url)
                  const downloadUrl = clippingService.resolveMediaUrl(clip.download_url)
                  const posterUrl = clippingService.resolveMediaUrl(clip.thumbnail_url)
                  return (
                    <article
                      key={clip.item_id}
                      className="bg-white border-2 border-[#0A0A0A] rounded-xl overflow-hidden shadow-[4px_4px_0px_0px_#0A0A0A] flex flex-col"
                    >
                      <div className="bg-[#0A0A0A] aspect-[9/16] max-h-96 flex items-center justify-center">
                        {streamUrl && (
                          <video
                            controls
                            preload="metadata"
                            poster={posterUrl ?? undefined}
                            src={streamUrl}
                            className="w-full h-full object-contain"
                          />
                        )}
                      </div>

                      <div className="p-4 space-y-3 flex-1 flex flex-col justify-between">
                        <div className="space-y-1.5">
                          <div className="flex items-center justify-between gap-2">
                            <span className="px-2 py-0.5 text-[10px] font-mono font-bold uppercase bg-[#FFE600] text-[#0A0A0A] border border-[#0A0A0A] rounded">
                              Clip #{clip.item_index + 1}
                            </span>
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[10px] font-mono font-bold uppercase bg-[#F5F5F5] text-[#0A0A0A] border border-[#0A0A0A] rounded">
                              <Subtitles className="w-3 h-3 text-[#FF2E63]" aria-hidden="true" />
                              <span>{clip.subtitles_burned ? 'Subtitled' : 'No Subtitles'}</span>
                            </span>
                          </div>

                          <p className="text-sm font-black text-[#0A0A0A] truncate" title={clip.source_filename}>
                            {clip.source_filename}
                          </p>
                          <p className="text-xs font-mono text-neutral-600">
                            Duration: {formatDuration(clip.duration_seconds)} •{' '}
                            {clip.file_size ? formatBytes(clip.file_size) : 'MP4'}
                          </p>
                        </div>

                        {downloadUrl && (
                          <a
                            href={downloadUrl}
                            download={clip.output_filename ?? `clip_${clip.item_index + 1}.mp4`}
                            className="w-full inline-flex items-center justify-center gap-2 px-3.5 py-2 text-xs font-bold bg-[#FF2E63] text-white border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#E01E53]"
                          >
                            <Download className="w-3.5 h-3.5" aria-hidden="true" />
                            <span>Download MP4</span>
                          </a>
                        )}
                      </div>
                    </article>
                  )
                })}
              </div>
            )}
          </div>
        )}
      </Container>
    </section>
  )
}
