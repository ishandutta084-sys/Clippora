import { lazy, Suspense, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowUpRight,
  Cpu,
  Film,
  Sparkles,
  Upload,
  Video,
  type LucideIcon,
} from 'lucide-react'
import { Container } from '../ui/Container'

const UploadPage = lazy(() => import('../../pages/UploadPage'))
const VideosPage = lazy(() => import('../../pages/VideosPage'))
const VideoDetailsPage = lazy(() => import('../../pages/VideoDetailsPage'))
const ClipsPage = lazy(() => import('../../pages/ClipsPage'))
const ContentPage = lazy(() => import('../../pages/ContentPage'))

type StudioTabId = 'upload' | 'videos' | 'processing' | 'clips' | 'content'

interface StudioTab {
  id: StudioTabId
  label: string
  icon: LucideIcon
}

const STUDIO_TABS: StudioTab[] = [
  { id: 'upload', label: 'Upload', icon: Upload },
  { id: 'videos', label: 'My Videos', icon: Video },
  { id: 'processing', label: 'Processing', icon: Cpu },
  { id: 'clips', label: 'Clips & Exports', icon: Film },
  { id: 'content', label: 'AI Content', icon: Sparkles },
]

export const ClipporaStudioSection = () => {
  const [activeTab, setActiveTab] = useState<StudioTabId>('upload')
  const [selectedVideoId, setSelectedVideoId] = useState<string | null>(null)

  const handleSelectVideo = (videoId: string) => {
    setSelectedVideoId(videoId)
    setActiveTab('processing')
  }

  return (
    <section
      id="clippora-studio"
      aria-labelledby="clippora-studio-heading"
      className="py-16 sm:py-24 bg-[#F5F5F5] border-t-4 border-b-4 border-[#0A0A0A]"
    >
      <Container size="default">
        {/* Studio Header */}
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-8">
          <div>
            <span className="inline-block px-2.5 py-1 text-xs font-mono font-bold uppercase tracking-wider bg-[#FFE600] text-[#0A0A0A] border-2 border-[#0A0A0A] rounded shadow-[2px_2px_0px_0px_#0A0A0A] mb-3">
              Live Workspace
            </span>
            <h2
              id="clippora-studio-heading"
              className="text-3xl sm:text-4xl font-black tracking-tight text-[#0A0A0A]"
            >
              Clippora Studio
            </h2>
            <p className="mt-2 text-sm sm:text-base text-neutral-700 max-w-2xl">
              Upload source videos, run local Whisper transcription and batch rendering, export ZIP archives, and generate platform-ready social copy.
            </p>
          </div>

          <Link
            to="/app/dashboard"
            className="inline-flex items-center justify-center gap-2 px-4 py-2.5 text-sm font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-xl shadow-[3px_3px_0px_0px_#0A0A0A] hover:bg-[#0A0A0A] hover:text-white transition-colors shrink-0"
          >
            <span>Open Full Workspace</span>
            <ArrowUpRight className="w-4 h-4" aria-hidden="true" />
          </Link>
        </div>

        {/* Studio Navigation Tabs */}
        <nav
          aria-label="Clippora Studio Sections"
          className="flex flex-wrap gap-2.5 mb-6"
        >
          {STUDIO_TABS.map((tab) => {
            const Icon = tab.icon
            const isActive = activeTab === tab.id
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`inline-flex items-center gap-2 px-4 py-2.5 text-sm font-bold rounded-xl border-2 border-[#0A0A0A] transition-all ${
                  isActive
                    ? 'bg-[#FF2E63] text-white shadow-[3px_3px_0px_0px_#0A0A0A]'
                    : 'bg-white text-[#0A0A0A] hover:bg-[#FFE600]'
                }`}
              >
                <Icon className="w-4 h-4" aria-hidden="true" />
                <span>{tab.label}</span>
              </button>
            )
          })}
        </nav>

        {/* Active Studio Module */}
        <Suspense
          fallback={
            <div className="bg-white border-2 border-[#0A0A0A] rounded-xl p-8 shadow-[4px_4px_0px_0px_#0A0A0A] text-sm font-mono text-neutral-600">
              Loading studio module…
            </div>
          }
        >
          {activeTab === 'upload' && (
            <UploadPage onViewLibrary={() => setActiveTab('videos')} />
          )}

          {activeTab === 'videos' && (
            <VideosPage
              onSelectVideo={handleSelectVideo}
              onGoUpload={() => setActiveTab('upload')}
            />
          )}

          {activeTab === 'processing' &&
            (selectedVideoId ? (
              <VideoDetailsPage
                videoId={selectedVideoId}
                onBack={() => setActiveTab('videos')}
              />
            ) : (
              <div className="bg-white border-2 border-dashed border-[#0A0A0A] rounded-xl p-8 text-center space-y-3">
                <p className="text-base font-black text-[#0A0A0A]">
                  Select a video to open processing controls
                </p>
                <p className="text-xs text-neutral-600">
                  Choose any uploaded video in My Videos to run transcription and monitor jobs.
                </p>
                <button
                  type="button"
                  onClick={() => setActiveTab('videos')}
                  className="inline-flex items-center gap-2 px-4 py-2 text-xs font-bold bg-[#0A0A0A] text-white border-2 border-[#0A0A0A] rounded-lg"
                >
                  <Video className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>Browse My Videos</span>
                </button>
              </div>
            ))}

          {activeTab === 'clips' && <ClipsPage />}

          {activeTab === 'content' && <ContentPage />}
        </Suspense>
      </Container>
    </section>
  )
}
