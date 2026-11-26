import { useCallback, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertCircle,
  ArrowUpRight,
  CheckCircle2,
  FileVideo,
  Loader2,
  RefreshCw,
  Upload,
  X,
} from 'lucide-react'
import { ApiError } from '../../services/apiClient'
import { videoService } from '../../services/videoService'
import type { UploadProgressEvent, VideoUploadResponse } from '../../types/api'
import { formatDuration } from '../../utils/formatters'
import {
  formatBytes,
  MAX_UPLOAD_SIZE_MB,
  validateMp4File,
} from '../../utils/uploadValidation'

export type Mp4UploadStatus =
  | 'idle'
  | 'selected'
  | 'validating'
  | 'uploading'
  | 'processing'
  | 'completed'
  | 'failed'

export interface Mp4UploadCardProps {
  onSuccess?: (response: VideoUploadResponse) => void
}

export const Mp4UploadCard = ({ onSuccess }: Mp4UploadCardProps) => {
  const inputRef = useRef<HTMLInputElement | null>(null)
  const abortControllerRef = useRef<AbortController | null>(null)

  const [status, setStatus] = useState<Mp4UploadStatus>('idle')
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [isDragActive, setIsDragActive] = useState(false)
  const [progress, setProgress] = useState<UploadProgressEvent | null>(null)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [result, setResult] = useState<VideoUploadResponse | null>(null)

  const isBusy = status === 'validating' || status === 'uploading' || status === 'processing'

  const handleFilePicked = useCallback(
    (file: File | null) => {
      if (isBusy) {
        return
      }
      setErrorMessage(null)
      setResult(null)
      setProgress(null)

      if (!file) {
        setSelectedFile(null)
        setStatus('idle')
        return
      }

      setStatus('validating')
      const validation = validateMp4File(file)
      if (!validation.valid) {
        setSelectedFile(file)
        setStatus('failed')
        setErrorMessage(validation.error ?? 'Selected file is invalid.')
        return
      }

      setSelectedFile(file)
      setStatus('selected')
    },
    [isBusy]
  )

  const handleInputChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0] ?? null
    handleFilePicked(file)
    // Reset input so selecting the same file again triggers onChange
    event.target.value = ''
  }

  const handleDrop = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    event.stopPropagation()
    setIsDragActive(false)
    if (isBusy) {
      return
    }
    const file = event.dataTransfer.files?.[0] ?? null
    handleFilePicked(file)
  }

  const handleDragOver = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    event.stopPropagation()
    if (!isBusy && !isDragActive) {
      setIsDragActive(true)
    }
  }

  const handleDragLeave = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    event.stopPropagation()
    setIsDragActive(false)
  }

  const startUpload = async () => {
    if (!selectedFile || isBusy) {
      return
    }

    setStatus('validating')
    setErrorMessage(null)
    setResult(null)

    const validation = validateMp4File(selectedFile)
    if (!validation.valid) {
      setStatus('failed')
      setErrorMessage(validation.error ?? 'Selected file is invalid.')
      return
    }

    const controller = new AbortController()
    abortControllerRef.current = controller

    setStatus('uploading')
    setProgress({
      loaded: 0,
      total: selectedFile.size,
      percentage: 0,
      isAwaitingServer: false,
    })

    try {
      const response = await videoService.uploadVideo(selectedFile, {
        signal: controller.signal,
        onProgress: (evt) => {
          setProgress(evt)
          if (evt.isAwaitingServer) {
            setStatus('processing')
          }
        },
      })

      setStatus('completed')
      setResult(response)
      setProgress({
        loaded: selectedFile.size,
        total: selectedFile.size,
        percentage: 100,
        isAwaitingServer: false,
      })
      onSuccess?.(response)
    } catch (error) {
      if (error instanceof ApiError && error.isAborted) {
        setStatus('selected')
        setProgress(null)
        setErrorMessage('Upload was cancelled.')
        return
      }

      setStatus('failed')
      setProgress(null)
      setErrorMessage(
        error instanceof Error
          ? error.message
          : 'Upload failed due to an unexpected error.'
      )
    } finally {
      abortControllerRef.current = null
    }
  }

  const handleCancelUpload = () => {
    abortControllerRef.current?.abort()
  }

  const handleReset = () => {
    if (isBusy) {
      return
    }
    setSelectedFile(null)
    setStatus('idle')
    setProgress(null)
    setErrorMessage(null)
    setResult(null)
  }

  const thumbnailUrl = result?.thumbnail_url
    ? videoService.resolveThumbnailUrl(result.thumbnail_url)
    : null

  return (
    <section
      aria-labelledby="mp4-upload-heading"
      className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 shadow-[4px_4px_0px_0px_#0A0A0A] space-y-5"
    >
      <div className="flex items-start justify-between gap-4 pb-4 border-b-2 border-[#0A0A0A]">
        <div>
          <span className="inline-block px-2 py-0.5 text-[11px] font-mono font-bold uppercase tracking-wider bg-[#FFE600] text-[#0A0A0A] border border-[#0A0A0A] rounded mb-1.5">
            Direct File Upload
          </span>
          <h3 id="mp4-upload-heading" className="text-xl font-black tracking-tight text-[#0A0A0A]">
            Upload MP4 Video
          </h3>
          <p className="text-xs sm:text-sm text-neutral-600 mt-0.5">
            Supports MP4 container files up to {MAX_UPLOAD_SIZE_MB} MB (2 GB).
          </p>
        </div>
        <span className="px-2.5 py-1 text-xs font-mono font-bold bg-[#F5F5F5] text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-md uppercase">
          {status}
        </span>
      </div>

      {/* Dropzone */}
      <div
        onDrop={handleDrop}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        className={`rounded-xl border-2 border-dashed p-6 sm:p-8 text-center transition-colors ${
          isDragActive
            ? 'border-[#FF2E63] bg-[#FFE600]/25'
            : 'border-[#0A0A0A] bg-[#F5F5F5]'
        } ${isBusy ? 'opacity-75 cursor-not-allowed' : ''}`}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".mp4,video/mp4"
          onChange={handleInputChange}
          disabled={isBusy}
          aria-label="Choose MP4 video file"
          className="sr-only"
        />

        <div className="mx-auto w-12 h-12 rounded-xl bg-white border-2 border-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A] flex items-center justify-center mb-3">
          <Upload className="w-5 h-5 text-[#FF2E63]" aria-hidden="true" />
        </div>

        <p className="text-sm sm:text-base font-bold text-[#0A0A0A]">
          Drag and drop your MP4 file here
        </p>
        <p className="text-xs text-neutral-600 mt-1">
          Only <code className="font-mono bg-white px-1 border border-[#0A0A0A] rounded">.mp4</code>{' '}
          containers (<code className="font-mono">video/mp4</code>) up to {MAX_UPLOAD_SIZE_MB} MB
        </p>

        <div className="mt-4 flex flex-wrap items-center justify-center gap-3">
          <button
            type="button"
            disabled={isBusy}
            onClick={() => inputRef.current?.click()}
            className="inline-flex items-center justify-center gap-2 px-4 py-2 text-sm font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FFE600] disabled:opacity-50 disabled:cursor-not-allowed transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
          >
            <FileVideo className="w-4 h-4" aria-hidden="true" />
            <span>Browse Files</span>
          </button>

          {selectedFile && !isBusy && (
            <button
              type="button"
              onClick={handleReset}
              className="inline-flex items-center justify-center gap-1.5 px-3 py-2 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg hover:bg-neutral-200 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
            >
              <X className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Clear</span>
            </button>
          )}
        </div>
      </div>

      {/* Selected File Summary */}
      {selectedFile && (
        <div className="p-4 rounded-lg border-2 border-[#0A0A0A] bg-white flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="min-w-0">
            <p className="text-sm font-bold text-[#0A0A0A] truncate" title={selectedFile.name}>
              {selectedFile.name}
            </p>
            <p className="text-xs font-mono text-neutral-600 mt-0.5">
              {formatBytes(selectedFile.size)} • {selectedFile.type || 'video/mp4'}
            </p>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {isBusy ? (
              <button
                type="button"
                onClick={handleCancelUpload}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-bold bg-[#0A0A0A] text-white border-2 border-[#0A0A0A] rounded-lg hover:bg-neutral-800 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
              >
                <X className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Cancel</span>
              </button>
            ) : (
              status !== 'completed' && (
                <button
                  type="button"
                  onClick={startUpload}
                  disabled={isBusy}
                  className="inline-flex items-center gap-2 px-4 py-2 text-sm font-bold bg-[#FF2E63] text-white border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#E01E53] disabled:opacity-50 disabled:cursor-not-allowed transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
                >
                  <Upload className="w-4 h-4" aria-hidden="true" />
                  <span>{status === 'failed' ? 'Retry Upload' : 'Start Upload'}</span>
                </button>
              )
            )}
          </div>
        </div>
      )}

      {/* Progress Indicator */}
      {(status === 'uploading' || status === 'processing') && progress && (
        <div
          aria-live="polite"
          className="p-4 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] space-y-2"
        >
          <div className="flex items-center justify-between text-xs font-mono font-bold text-[#0A0A0A]">
            <span className="inline-flex items-center gap-2">
              <Loader2 className="w-3.5 h-3.5 animate-spin text-[#FF2E63]" aria-hidden="true" />
              {status === 'processing'
                ? 'Uploaded — finalizing metadata & thumbnail on server...'
                : 'Uploading MP4 to backend...'}
            </span>
            <span>{progress.percentage}%</span>
          </div>
          <div
            role="progressbar"
            aria-valuenow={progress.percentage}
            aria-valuemin={0}
            aria-valuemax={100}
            className="w-full h-3 bg-white border-2 border-[#0A0A0A] rounded overflow-hidden"
          >
            <div
              className="h-full bg-[#FF2E63] transition-all duration-150"
              style={{ width: `${progress.percentage}%` }}
            />
          </div>
        </div>
      )}

      {/* Error Alert */}
      {errorMessage && (
        <div
          role="alert"
          className="p-4 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] flex flex-col sm:flex-row sm:items-center justify-between gap-3"
        >
          <div className="flex items-start gap-2.5">
            <AlertCircle className="w-5 h-5 text-[#FF2E63] shrink-0 mt-0.5" aria-hidden="true" />
            <div>
              <p className="text-sm font-bold text-[#0A0A0A]">Upload failed</p>
              <p className="text-xs text-neutral-700 mt-0.5">{errorMessage}</p>
            </div>
          </div>

          {selectedFile && validateMp4File(selectedFile).valid && !isBusy && (
            <button
              type="button"
              onClick={startUpload}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FFE600] shrink-0"
            >
              <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Retry</span>
            </button>
          )}
        </div>
      )}

      {/* Success Response */}
      {status === 'completed' && result && (
        <div
          role="status"
          className="p-4 rounded-lg border-2 border-[#0A0A0A] bg-[#FFE600]/25 space-y-3"
        >
          <div className="flex items-start gap-2.5">
            <CheckCircle2 className="w-5 h-5 text-[#0A0A0A] shrink-0 mt-0.5" aria-hidden="true" />
            <div className="min-w-0 flex-1">
              <p className="text-sm font-black text-[#0A0A0A]">
                Video uploaded and ingested
              </p>
              <p className="text-xs font-mono text-neutral-700 mt-0.5 break-all">
                ID: {result.video_id} • Status: {result.processing_status}
              </p>
            </div>
          </div>

          <div className="flex flex-col sm:flex-row items-start sm:items-center gap-3 pt-2 border-t border-[#0A0A0A]/20">
            {thumbnailUrl && (
              <img
                src={thumbnailUrl}
                alt={`Thumbnail for ${result.original_filename}`}
                className="w-24 h-14 object-cover rounded border-2 border-[#0A0A0A] bg-[#0A0A0A]"
              />
            )}
            <div className="text-xs font-mono text-neutral-800 space-y-0.5 flex-1">
              <p>Filename: {result.original_filename}</p>
              <p>
                Size: {formatBytes(result.file_size)} • Duration:{' '}
                {formatDuration(result.metadata?.duration_seconds)}
              </p>
              <p>
                Metadata: {result.metadata_status} • Thumbnail: {result.thumbnail_status}
              </p>
            </div>
            <Link
              to="/app/videos"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-bold bg-[#0A0A0A] text-white border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#FF2E63] hover:bg-neutral-800 shrink-0"
            >
              <span>View Library</span>
              <ArrowUpRight className="w-3.5 h-3.5" aria-hidden="true" />
            </Link>
          </div>
        </div>
      )}
    </section>
  )
}
