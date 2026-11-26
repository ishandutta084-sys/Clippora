import { useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertCircle, ArrowUpRight, Film, RefreshCw, Upload, Video } from 'lucide-react'
import { videoService } from '../../services/videoService'
import type { VideoListItem } from '../../types/api'
import { formatDate, formatDuration } from '../../utils/formatters'

export interface RecentVideosSectionProps {
  videos: VideoListItem[]
  isLoading: boolean
  errorMessage: string | null
  onRetry: () => void
}

function getStatusBadgeClasses(status: string): string {
  switch (status.toUpperCase()) {
    case 'READY':
      return 'bg-[#FFE600] text-[#0A0A0A]'
    case 'PROCESSING':
      return 'bg-[#FF2E63] text-white'
    case 'FAILED':
      return 'bg-[#0A0A0A] text-white'
    default:
      return 'bg-[#F5F5F5] text-[#0A0A0A]'
  }
}

const VideoThumbnail = ({ video }: { video: VideoListItem }) => {
  const [imgFailed, setImgFailed] = useState(false)
  const resolvedUrl =
    video.thumbnail_status === 'COMPLETED' && !imgFailed
      ? videoService.resolveThumbnailUrl(video.thumbnail_url)
      : null

  if (!resolvedUrl) {
    return (
      <div className="w-20 h-12 rounded-md bg-[#F5F5F5] border-2 border-[#0A0A0A] flex items-center justify-center shrink-0">
        <Film className="w-4 h-4 text-neutral-500" aria-hidden="true" />
      </div>
    )
  }

  return (
    <img
      src={resolvedUrl}
      alt={`Thumbnail for ${video.original_filename}`}
      onError={() => setImgFailed(true)}
      className="w-20 h-12 rounded-md object-cover border-2 border-[#0A0A0A] bg-[#0A0A0A] shrink-0"
    />
  )
}

export const RecentVideosSection = ({
  videos,
  isLoading,
  errorMessage,
  onRetry,
}: RecentVideosSectionProps) => {
  return (
    <section
      aria-labelledby="recent-videos-heading"
      className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 shadow-[4px_4px_0px_0px_#0A0A0A]"
    >
      <div className="flex items-center justify-between gap-4 pb-4 border-b-2 border-[#0A0A0A]">
        <div>
          <h3 id="recent-videos-heading" className="text-lg font-black tracking-tight text-[#0A0A0A]">
            Recent Videos
          </h3>
          <p className="text-xs text-neutral-600">
            Latest source videos from your local Clippora library
          </p>
        </div>

        <Link
          to="/app/videos"
          className="inline-flex items-center gap-1.5 text-xs font-bold px-3 py-1.5 rounded-lg bg-[#F5F5F5] text-[#0A0A0A] border-2 border-[#0A0A0A] hover:bg-[#FFE600] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
        >
          <span>View Library</span>
          <ArrowUpRight className="w-3.5 h-3.5" aria-hidden="true" />
        </Link>
      </div>

      {/* Loading State */}
      {isLoading && (
        <div className="mt-4 space-y-3" aria-busy="true" aria-label="Loading recent videos">
          {[0, 1, 2].map((index) => (
            <div
              key={index}
              className="flex items-center gap-4 p-3 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] animate-pulse"
            >
              <div className="w-20 h-12 rounded-md bg-neutral-300 shrink-0" />
              <div className="flex-1 space-y-2">
                <div className="h-4 w-48 bg-neutral-300 rounded" />
                <div className="h-3 w-32 bg-neutral-300 rounded" />
              </div>
              <div className="h-6 w-20 bg-neutral-300 rounded" />
            </div>
          ))}
        </div>
      )}

      {/* Error State */}
      {!isLoading && errorMessage && (
        <div
          role="alert"
          className="mt-4 p-5 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4"
        >
          <div className="flex items-start gap-3">
            <AlertCircle className="w-5 h-5 text-[#FF2E63] shrink-0 mt-0.5" aria-hidden="true" />
            <div>
              <p className="text-sm font-bold text-[#0A0A0A]">
                Unable to load recent videos
              </p>
              <p className="text-xs text-neutral-700 mt-0.5">{errorMessage}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center justify-center gap-2 px-3.5 py-2 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FFE600] transition-colors shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
          >
            <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
            <span>Retry</span>
          </button>
        </div>
      )}

      {/* Empty State */}
      {!isLoading && !errorMessage && videos.length === 0 && (
        <div className="mt-4 p-6 rounded-lg border-2 border-dashed border-[#0A0A0A] bg-[#F5F5F5] text-center">
          <div className="mx-auto w-10 h-10 rounded-lg bg-[#FFE600] border-2 border-[#0A0A0A] flex items-center justify-center mb-3">
            <Video className="w-5 h-5 text-[#0A0A0A]" aria-hidden="true" />
          </div>
          <p className="text-sm font-bold text-[#0A0A0A]">No source videos uploaded yet</p>
          <p className="text-xs text-neutral-600 mt-1 max-w-md mx-auto">
            Upload an MP4 or ingest a video to start generating transcripts, moment candidates, and vertical clips.
          </p>
          <Link
            to="/app/upload"
            className="mt-4 inline-flex items-center gap-2 px-4 py-2 text-xs font-bold bg-[#FF2E63] text-white border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#E01E53] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
          >
            <Upload className="w-3.5 h-3.5" aria-hidden="true" />
            <span>Upload Video</span>
          </Link>
        </div>
      )}

      {/* Loaded List */}
      {!isLoading && !errorMessage && videos.length > 0 && (
        <ul className="mt-4 space-y-3" role="list">
          {videos.map((video) => (
            <li
              key={video.video_id}
              className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3 rounded-lg border-2 border-[#0A0A0A] bg-white hover:bg-[#F5F5F5] transition-colors"
            >
              <div className="flex items-center gap-3.5 min-w-0">
                <VideoThumbnail video={video} />
                <div className="min-w-0">
                  <p
                    className="text-sm font-bold text-[#0A0A0A] truncate"
                    title={video.original_filename}
                  >
                    {video.original_filename}
                  </p>
                  <div className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs font-mono text-neutral-600">
                    <span>Uploaded {formatDate(video.created_at)}</span>
                    <span aria-hidden="true">•</span>
                    <span>Duration {formatDuration(video.duration_seconds)}</span>
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-between sm:justify-end gap-3 shrink-0">
                <span
                  className={`px-2 py-0.5 text-[11px] font-mono font-bold uppercase tracking-wider border border-[#0A0A0A] rounded ${getStatusBadgeClasses(
                    video.upload_status
                  )}`}
                >
                  {video.upload_status}
                </span>
                <Link
                  to={`/app/videos/${video.video_id}`}
                  className="inline-flex items-center gap-1 text-xs font-bold text-[#0A0A0A] hover:text-[#FF2E63] px-2 py-1 rounded border border-transparent hover:border-[#0A0A0A] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
                >
                  <span>Open</span>
                  <ArrowUpRight className="w-3.5 h-3.5" aria-hidden="true" />
                </Link>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
