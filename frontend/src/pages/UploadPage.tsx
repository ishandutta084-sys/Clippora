import { useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight } from 'lucide-react'
import { Mp4UploadCard } from '../components/upload/Mp4UploadCard'
import { YouTubeIngestCard } from '../components/upload/YouTubeIngestCard'
import { videoService } from '../services/videoService'

export interface UploadPageProps {
  onViewLibrary?: () => void
}

export const UploadPage = ({ onViewLibrary }: UploadPageProps = {}) => {
  const [lastIngestedId, setLastIngestedId] = useState<string | null>(null)
  const [librarySynced, setLibrarySynced] = useState(false)

  const handleIngestionSuccess = useCallback(async (videoId: string) => {
    setLastIngestedId(videoId)
    setLibrarySynced(false)
    try {
      await videoService.listVideos({ page: 1, limit: 5 })
      setLibrarySynced(true)
    } catch {
      // Non-fatal: video was already ingested on backend
      setLibrarySynced(false)
    }
  }, [])

  return (
    <div className="space-y-6">
      <header className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 shadow-[4px_4px_0px_0px_#0A0A0A] flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <span className="inline-block px-2 py-0.5 text-[11px] font-mono font-bold uppercase tracking-wider bg-[#FFE600] text-[#0A0A0A] border border-[#0A0A0A] rounded mb-2">
            Ingestion Pipeline
          </span>
          <h2 className="text-2xl sm:text-3xl font-black tracking-tight text-[#0A0A0A]">
            Upload Your Video
          </h2>
          <p className="mt-1 text-sm sm:text-base text-neutral-700 max-w-2xl">
            Add a long-form MP4 from your device or ingest an authorized YouTube video into your Clippora library.
          </p>
        </div>

        {onViewLibrary ? (
          <button
            type="button"
            onClick={onViewLibrary}
            className="inline-flex items-center justify-center gap-2 px-4 py-2.5 text-sm font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FFE600] transition-colors shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
          >
            <span>My Videos</span>
            <ArrowRight className="w-4 h-4" aria-hidden="true" />
          </button>
        ) : (
          <Link
            to="/app/videos"
            className="inline-flex items-center justify-center gap-2 px-4 py-2.5 text-sm font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FFE600] transition-colors shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
          >
            <span>My Videos</span>
            <ArrowRight className="w-4 h-4" aria-hidden="true" />
          </Link>
        )}
      </header>

      {lastIngestedId && (
        <div
          role="status"
          className="px-4 py-3 rounded-xl border-2 border-[#0A0A0A] bg-white shadow-[2px_2px_0px_0px_#0A0A0A] flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs font-mono"
        >
          <span>
            Latest ingested video ID: <strong>{lastIngestedId}</strong>
            {librarySynced ? ' (library refreshed)' : ''}
          </span>
          <Link to="/app/videos" className="font-bold text-[#FF2E63] hover:underline">
            Open Video Library →
          </Link>
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        <div className="xl:col-span-7">
          <Mp4UploadCard onSuccess={(res) => void handleIngestionSuccess(res.video_id)} />
        </div>
        <div className="xl:col-span-5">
          <YouTubeIngestCard onSuccess={(res) => void handleIngestionSuccess(res.video_id)} />
        </div>
      </div>
    </div>
  )
}

export default UploadPage
