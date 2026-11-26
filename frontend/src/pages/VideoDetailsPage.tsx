import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  AlertCircle,
  ArrowLeft,
  RefreshCw,
  Trash2,
} from 'lucide-react'
import { DeleteVideoDialog } from '../components/videos/DeleteVideoDialog'
import { VideoProcessingPipeline } from '../components/processing/VideoProcessingPipeline'
import { VideoThumbnail } from '../components/videos/VideoThumbnail'
import { ApiError } from '../services/apiClient'
import { videoService } from '../services/videoService'
import type { TranscriptDetailResponse, VideoDetailsResponse } from '../types/api'
import { formatDate, formatDuration, formatResolution } from '../utils/formatters'
import { formatBytes } from '../utils/uploadValidation'

export interface VideoDetailsPageProps {
  videoId?: string
  onBack?: () => void
}

export const VideoDetailsPage = ({
  videoId: videoIdProp,
  onBack,
}: VideoDetailsPageProps = {}) => {
  const params = useParams<{ videoId: string }>()
  const videoId = videoIdProp ?? params.videoId
  const navigate = useNavigate()

  const [video, setVideo] = useState<VideoDetailsResponse | null>(null)
  const [transcript, setTranscript] = useState<TranscriptDetailResponse | null>(null)
  const [transcriptChecked, setTranscriptChecked] = useState(false)
  const [isLoading, setIsLoading] = useState(true)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)

  const [isDeleteOpen, setIsDeleteOpen] = useState(false)
  const [isDeleting, setIsDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  const handleReload = useCallback(() => {
    setReloadToken((prev) => prev + 1)
  }, [])

  useEffect(() => {
    if (!videoId) {
      setIsLoading(false)
      setErrorMessage('Missing video ID.')
      return
    }

    const controller = new AbortController()
    let active = true

    const loadDetails = async () => {
      setIsLoading(true)
      setErrorMessage(null)
      setTranscriptChecked(false)

      try {
        const details = await videoService.getVideoDetails(videoId, {
          signal: controller.signal,
        })
        if (!active) {
          return
        }
        setVideo(details)
        setIsLoading(false)

        try {
          const transcriptRes = await videoService.getVideoTranscript(videoId, {
            signal: controller.signal,
          })
          if (active) {
            setTranscript(transcriptRes)
            setTranscriptChecked(true)
          }
        } catch (err) {
          if (!active) {
            return
          }
          if (err instanceof ApiError && err.status === 404) {
            setTranscript(null)
            setTranscriptChecked(true)
          } else {
            setTranscript(null)
            setTranscriptChecked(false)
          }
        }
      } catch (error) {
        if (!active) {
          return
        }
        if (error instanceof ApiError && error.isAborted) {
          return
        }
        setVideo(null)
        setIsLoading(false)
        setErrorMessage(
          error instanceof Error ? error.message : 'Unable to load video details.'
        )
      }
    }

    void loadDetails()

    return () => {
      active = false
      controller.abort()
    }
  }, [videoId, reloadToken])

  const handleConfirmDelete = async () => {
    if (!video || isDeleting) {
      return
    }
    setIsDeleting(true)
    setDeleteError(null)
    try {
      await videoService.deleteVideo(video.video_id)
      if (onBack) {
        onBack()
      } else {
        navigate('/app/videos', { replace: true })
      }
    } catch (error) {
      setIsDeleting(false)
      setDeleteError(
        error instanceof Error ? error.message : 'Failed to delete video.'
      )
    }
  }

  return (
    <div className="space-y-6">
      {/* Top Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        {onBack ? (
          <button
            type="button"
            onClick={onBack}
            className="inline-flex items-center gap-2 px-3.5 py-2 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FFE600]"
          >
            <ArrowLeft className="w-4 h-4" aria-hidden="true" />
            <span>Back to My Videos</span>
          </button>
        ) : (
          <Link
            to="/app/videos"
            className="inline-flex items-center gap-2 px-3.5 py-2 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FFE600]"
          >
            <ArrowLeft className="w-4 h-4" aria-hidden="true" />
            <span>Back to My Videos</span>
          </Link>
        )}

        {video && (
          <button
            type="button"
            onClick={() => {
              setDeleteError(null)
              setIsDeleteOpen(true)
            }}
            className="inline-flex items-center gap-2 px-3.5 py-2 text-xs font-bold bg-white text-[#FF2E63] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FF2E63] hover:text-white transition-colors"
          >
            <Trash2 className="w-4 h-4" aria-hidden="true" />
            <span>Delete Video</span>
          </button>
        )}
      </div>

      {/* Loading */}
      {isLoading && (
        <div
          aria-busy="true"
          className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 shadow-[4px_4px_0px_0px_#0A0A0A] animate-pulse space-y-4"
        >
          <div className="h-7 w-64 bg-neutral-200 rounded" />
          <div className="h-44 w-full max-w-sm bg-neutral-200 rounded-lg" />
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="h-16 bg-neutral-200 rounded-lg" />
            ))}
          </div>
        </div>
      )}

      {/* Error */}
      {!isLoading && errorMessage && (
        <div
          role="alert"
          className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 shadow-[4px_4px_0px_0px_#0A0A0A] flex flex-col sm:flex-row sm:items-center justify-between gap-4"
        >
          <div className="flex items-start gap-3">
            <AlertCircle className="w-5 h-5 text-[#FF2E63] shrink-0 mt-0.5" aria-hidden="true" />
            <div>
              <h2 className="text-base font-black text-[#0A0A0A]">
                Unable to load video details
              </h2>
              <p className="text-xs text-neutral-700 mt-1">{errorMessage}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleReload}
            className="inline-flex items-center gap-2 px-3.5 py-2 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FFE600] shrink-0"
          >
            <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
            <span>Retry</span>
          </button>
        </div>
      )}

      {/* Details */}
      {!isLoading && !errorMessage && video && (
        <div className="space-y-6">
          <section className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 shadow-[4px_4px_0px_0px_#0A0A0A]">
            <div className="flex flex-col lg:flex-row gap-6">
              <VideoThumbnail
                thumbnailUrl={video.thumbnail_url}
                thumbnailStatus={video.thumbnail_status}
                alt={`Thumbnail for ${video.original_filename}`}
                className="w-full max-w-sm aspect-video"
              />

              <div className="flex-1 min-w-0 space-y-4">
                <div>
                  <span className="inline-block px-2 py-0.5 text-[11px] font-mono font-bold uppercase tracking-wider bg-[#FFE600] text-[#0A0A0A] border border-[#0A0A0A] rounded mb-2">
                    Video Details
                  </span>
                  <h2
                    className="text-xl sm:text-2xl font-black tracking-tight text-[#0A0A0A] break-words"
                  >
                    {video.original_filename}
                  </h2>
                  <p className="text-xs font-mono text-neutral-600 mt-1 break-all">
                    ID: {video.video_id}
                  </p>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                  <div className="p-3 rounded-lg bg-[#F5F5F5] border-2 border-[#0A0A0A]">
                    <p className="text-[11px] font-mono font-bold uppercase text-neutral-600">
                      Processing Status
                    </p>
                    <p className="mt-1 text-sm font-black text-[#0A0A0A]">
                      {video.upload_status}
                    </p>
                  </div>
                  <div className="p-3 rounded-lg bg-[#F5F5F5] border-2 border-[#0A0A0A]">
                    <p className="text-[11px] font-mono font-bold uppercase text-neutral-600">
                      Metadata Status
                    </p>
                    <p className="mt-1 text-sm font-black text-[#0A0A0A]">
                      {video.metadata_status}
                    </p>
                  </div>
                  <div className="p-3 rounded-lg bg-[#F5F5F5] border-2 border-[#0A0A0A]">
                    <p className="text-[11px] font-mono font-bold uppercase text-neutral-600">
                      Thumbnail Status
                    </p>
                    <p className="mt-1 text-sm font-black text-[#0A0A0A]">
                      {video.thumbnail_status}
                    </p>
                  </div>
                  <div className="p-3 rounded-lg bg-[#F5F5F5] border-2 border-[#0A0A0A]">
                    <p className="text-[11px] font-mono font-bold uppercase text-neutral-600">
                      Transcription
                    </p>
                    <p className="mt-1 text-sm font-black text-[#0A0A0A]">
                      {transcript
                        ? transcript.transcription_status
                        : transcriptChecked
                          ? 'Not transcribed'
                          : 'Unavailable'}
                    </p>
                  </div>
                  <div className="p-3 rounded-lg bg-[#F5F5F5] border-2 border-[#0A0A0A]">
                    <p className="text-[11px] font-mono font-bold uppercase text-neutral-600">
                      File Size
                    </p>
                    <p className="mt-1 text-sm font-black font-mono text-[#0A0A0A]">
                      {formatBytes(video.file_size)}
                    </p>
                  </div>
                  <div className="p-3 rounded-lg bg-[#F5F5F5] border-2 border-[#0A0A0A]">
                    <p className="text-[11px] font-mono font-bold uppercase text-neutral-600">
                      Upload Date
                    </p>
                    <p className="mt-1 text-sm font-black font-mono text-[#0A0A0A]">
                      {formatDate(video.created_at)}
                    </p>
                  </div>
                </div>
              </div>
            </div>

            {(video.metadata_error || video.thumbnail_error) && (
              <div className="mt-4 p-4 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] space-y-1 text-xs">
                {video.metadata_error && (
                  <p className="text-[#FF2E63] font-medium">
                    Metadata error: {video.metadata_error}
                  </p>
                )}
                {video.thumbnail_error && (
                  <p className="text-[#FF2E63] font-medium">
                    Thumbnail error: {video.thumbnail_error}
                  </p>
                )}
              </div>
            )}
          </section>

          {/* Technical Properties */}
          <section className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 shadow-[4px_4px_0px_0px_#0A0A0A]">
            <h3 className="text-sm font-mono font-bold uppercase tracking-wider text-[#0A0A0A] mb-4">
              Technical Properties
            </h3>
            <dl className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4 text-xs">
              <div>
                <dt className="font-mono uppercase text-neutral-500">Duration</dt>
                <dd className="mt-1 font-mono font-bold text-sm text-[#0A0A0A]">
                  {formatDuration(video.metadata?.duration_seconds)}
                </dd>
              </div>
              <div>
                <dt className="font-mono uppercase text-neutral-500">Resolution</dt>
                <dd className="mt-1 font-mono font-bold text-sm text-[#0A0A0A]">
                  {formatResolution(video.metadata?.width, video.metadata?.height)}
                </dd>
              </div>
              <div>
                <dt className="font-mono uppercase text-neutral-500">Frame Rate</dt>
                <dd className="mt-1 font-mono font-bold text-sm text-[#0A0A0A]">
                  {video.metadata?.frame_rate ? `${video.metadata.frame_rate} fps` : '—'}
                </dd>
              </div>
              <div>
                <dt className="font-mono uppercase text-neutral-500">Video Codec</dt>
                <dd className="mt-1 font-mono font-bold text-sm text-[#0A0A0A]">
                  {video.metadata?.video_codec || '—'}
                </dd>
              </div>
              <div>
                <dt className="font-mono uppercase text-neutral-500">Audio Codec</dt>
                <dd className="mt-1 font-mono font-bold text-sm text-[#0A0A0A]">
                  {video.metadata?.audio_codec || '—'}
                </dd>
              </div>
              <div>
                <dt className="font-mono uppercase text-neutral-500">MIME Type</dt>
                <dd className="mt-1 font-mono font-bold text-sm text-[#0A0A0A]">
                  {video.mime_type}
                </dd>
              </div>
            </dl>
          </section>

          <VideoProcessingPipeline
            videoId={video.video_id}
            transcript={transcript}
            onTranscriptReady={handleReload}
          />
        </div>
      )}

      <DeleteVideoDialog
        isOpen={isDeleteOpen}
        filename={video?.original_filename ?? ''}
        isDeleting={isDeleting}
        errorMessage={deleteError}
        onConfirm={() => void handleConfirmDelete()}
        onCancel={() => {
          if (!isDeleting) {
            setIsDeleteOpen(false)
            setDeleteError(null)
          }
        }}
      />
    </div>
  )
}

export default VideoDetailsPage
