import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { AlertCircle, Loader2, Search, Sparkles } from 'lucide-react'
import { ContentBundleView } from '../components/content/ContentBundleView'
import { ApiError } from '../services/apiClient'
import { contentService } from '../services/contentService'
import { processingService } from '../services/processingService'
import type {
  FullClipContentBundle,
  RenderJobItemResponse,
  SocialPlatform,
  UpdateContentSelectionRequest,
} from '../types/api'
import { formatDate, formatDuration } from '../utils/formatters'

const PLATFORM_OPTIONS: Array<{ id: SocialPlatform; label: string }> = [
  { id: 'instagram_reels', label: 'Instagram Reels' },
  { id: 'youtube_shorts', label: 'YouTube Shorts' },
  { id: 'tiktok', label: 'TikTok' },
]

function findPersistedBatchIds(): string[] {
  const ids: string[] = []
  try {
    for (let i = 0; i < window.localStorage.length; i += 1) {
      const key = window.localStorage.key(i)
      if (key && key.startsWith('clippora_render_job_')) {
        const val = window.localStorage.getItem(key)
        if (val && !ids.includes(val)) {
          ids.push(val)
        }
      }
    }
  } catch {
    // Ignore storage errors
  }
  return ids
}

export const ContentPage = () => {
  const [searchParams, setSearchParams] = useSearchParams()
  const initialClipId = searchParams.get('clipId') ?? ''
  const initialBatchId = searchParams.get('batchId') ?? ''

  const [batchIdInput, setBatchIdInput] = useState(
    () => initialBatchId || findPersistedBatchIds()[0] || ''
  )
  const [batchClips, setBatchClips] = useState<RenderJobItemResponse[]>([])
  const [isLoadingClips, setIsLoadingClips] = useState(false)

  const [clipIdInput, setClipIdInput] = useState(initialClipId)
  const [selectedClipId, setSelectedClipId] = useState(initialClipId)
  const [platform, setPlatform] = useState<SocialPlatform>('youtube_shorts')
  const [language, setLanguage] = useState('en')
  const [variationCount, setVariationCount] = useState(3)

  const [bundles, setBundles] = useState<FullClipContentBundle[]>([])
  const [selectedVersionIndex, setSelectedVersionIndex] = useState(0)
  const [isLoadingContent, setIsLoadingContent] = useState(false)
  const [isGenerating, setIsGenerating] = useState(false)
  const [isUpdatingSelection, setIsUpdatingSelection] = useState(false)
  const [isDeletingVersion, setIsDeletingVersion] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  const loadBatchClips = useCallback(async (batchId: string) => {
    const trimmed = batchId.trim()
    if (!trimmed) {
      return
    }
    setIsLoadingClips(true)
    try {
      const items = await processingService.getRenderBatchItems(trimmed)
      const completed = items.filter(
        (it) => it.status === 'completed' && Boolean(it.extracted_clip_id)
      )
      setBatchClips(completed)
      if (!selectedClipId && completed.length > 0 && completed[0].extracted_clip_id) {
        const firstClipId = completed[0].extracted_clip_id
        setSelectedClipId(firstClipId)
        setClipIdInput(firstClipId)
      }
    } catch {
      setBatchClips([])
    } finally {
      setIsLoadingClips(false)
    }
  }, [selectedClipId])

  useEffect(() => {
    if (batchIdInput.trim()) {
      void loadBatchClips(batchIdInput)
    }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const fetchClipContent = useCallback(
    async (clipId: string, targetPlatform: SocialPlatform) => {
      if (!clipId) {
        setBundles([])
        return
      }
      setIsLoadingContent(true)
      setErrorMessage(null)
      try {
        const result = await contentService.listClipContent(clipId, {
          platform: targetPlatform,
        })
        setBundles(result)
        setSelectedVersionIndex(0)
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) {
          setBundles([])
          setErrorMessage(error.message)
        } else {
          setBundles([])
          setErrorMessage(
            error instanceof Error ? error.message : 'Unable to load saved content.'
          )
        }
      } finally {
        setIsLoadingContent(false)
      }
    },
    []
  )

  useEffect(() => {
    if (selectedClipId) {
      const next = new URLSearchParams(searchParams)
      next.set('clipId', selectedClipId)
      if (batchIdInput.trim()) {
        next.set('batchId', batchIdInput.trim())
      }
      setSearchParams(next, { replace: true })
      void fetchClipContent(selectedClipId, platform)
    }
  }, [selectedClipId, platform, fetchClipContent]) // eslint-disable-line react-hooks/exhaustive-deps

  const handleGenerate = async () => {
    if (!selectedClipId || isGenerating) {
      return
    }
    setIsGenerating(true)
    setErrorMessage(null)
    try {
      await contentService.generateClipContent(selectedClipId, {
        platforms: [platform],
        language: language.trim() || 'en',
        variation_count: variationCount,
      })
      await fetchClipContent(selectedClipId, platform)
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : 'Failed to generate content.'
      )
    } finally {
      setIsGenerating(false)
    }
  }

  const handleSelectVariation = async (
    contentId: string,
    payload: UpdateContentSelectionRequest
  ) => {
    setIsUpdatingSelection(true)
    setErrorMessage(null)
    try {
      const updated = await contentService.updateContentSelection(contentId, payload)
      setBundles((prev) =>
        prev.map((b) => (b.content.content_id === contentId ? updated : b))
      )
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : 'Failed to update variation selection.'
      )
    } finally {
      setIsUpdatingSelection(false)
    }
  }

  const handleDeleteVersion = async (contentId: string) => {
    setIsDeletingVersion(true)
    setErrorMessage(null)
    try {
      await contentService.deleteContentVersion(contentId)
      await fetchClipContent(selectedClipId, platform)
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : 'Failed to delete content version.'
      )
    } finally {
      setIsDeletingVersion(false)
    }
  }

  const activeBundle = bundles[selectedVersionIndex] ?? null

  return (
    <div className="space-y-6">
      {/* Header */}
      <header className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 shadow-[4px_4px_0px_0px_#0A0A0A]">
        <span className="inline-block px-2 py-0.5 text-[11px] font-mono font-bold uppercase tracking-wider bg-[#FFE600] text-[#0A0A0A] border border-[#0A0A0A] rounded mb-2">
          Phase 6 Content Engine
        </span>
        <h2 className="text-2xl sm:text-3xl font-black tracking-tight text-[#0A0A0A]">
          AI Social Content Workspace
        </h2>
        <p className="mt-1 text-sm text-neutral-700 max-w-2xl">
          Select a rendered clip and generate transcript-grounded titles, hooks, captions, descriptions, and hashtags.
        </p>
      </header>

      {/* Clip & Platform Selector */}
      <section
        aria-label="Clip and platform configuration"
        className="bg-white border-2 border-[#0A0A0A] rounded-xl p-5 shadow-[4px_4px_0px_0px_#0A0A0A] space-y-5"
      >
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {/* Batch Loader */}
          <form
            onSubmit={(e) => {
              e.preventDefault()
              void loadBatchClips(batchIdInput)
            }}
            className="space-y-2"
          >
            <label
              htmlFor="content-batch-input"
              className="block text-xs font-mono font-bold uppercase tracking-wider text-[#0A0A0A]"
            >
              Load Completed Clips from Batch Job
            </label>
            <div className="flex gap-2">
              <input
                id="content-batch-input"
                type="text"
                value={batchIdInput}
                onChange={(e) => setBatchIdInput(e.target.value)}
                placeholder="Render batch job ID..."
                className="flex-1 px-3 py-2 text-sm bg-white border-2 border-[#0A0A0A] rounded-lg"
              />
              <button
                type="submit"
                disabled={isLoadingClips || !batchIdInput.trim()}
                className="px-3.5 py-2 text-xs font-bold bg-[#0A0A0A] text-white border-2 border-[#0A0A0A] rounded-lg disabled:opacity-50"
              >
                {isLoadingClips ? 'Loading…' : 'Load'}
              </button>
            </div>
          </form>

          {/* Direct Clip ID */}
          <form
            onSubmit={(e) => {
              e.preventDefault()
              setSelectedClipId(clipIdInput.trim())
            }}
            className="space-y-2"
          >
            <label
              htmlFor="content-clip-input"
              className="block text-xs font-mono font-bold uppercase tracking-wider text-[#0A0A0A]"
            >
              Active Clip ID
            </label>
            <div className="flex gap-2">
              <div className="relative flex-1">
                <Search
                  className="w-4 h-4 text-neutral-500 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
                  aria-hidden="true"
                />
                <input
                  id="content-clip-input"
                  type="text"
                  value={clipIdInput}
                  onChange={(e) => setClipIdInput(e.target.value)}
                  placeholder="Enter rendered clip ID..."
                  className="w-full pl-9 pr-3 py-2 text-sm bg-white border-2 border-[#0A0A0A] rounded-lg"
                />
              </div>
              <button
                type="submit"
                disabled={!clipIdInput.trim()}
                className="px-3.5 py-2 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg hover:bg-[#FFE600] disabled:opacity-50"
              >
                Select Clip
              </button>
            </div>
          </form>
        </div>

        {/* Batch Clips Selector Strip */}
        {batchClips.length > 0 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {batchClips.map((clip) => {
              const cid = clip.extracted_clip_id ?? ''
              const isSelected = selectedClipId === cid
              return (
                <button
                  key={clip.item_id}
                  type="button"
                  onClick={() => {
                    setSelectedClipId(cid)
                    setClipIdInput(cid)
                  }}
                  className={`text-left p-3 rounded-lg border-2 border-[#0A0A0A] transition-colors ${
                    isSelected ? 'bg-[#FFE600]' : 'bg-[#F5F5F5] hover:bg-white'
                  }`}
                >
                  <p className="text-xs font-black text-[#0A0A0A] truncate">
                    {clip.final_output_filename ?? `Clip #${clip.item_index + 1}`}
                  </p>
                  <p className="text-[11px] font-mono text-neutral-700 mt-0.5">
                    {formatDuration(clip.final_duration_seconds ?? clip.end_time - clip.start_time)} •{' '}
                    {formatDate(clip.created_at)} • {clip.status}
                  </p>
                </button>
              )
            })}
          </div>
        )}

        {/* Platform + Generation Controls */}
        <div className="pt-4 border-t-2 border-[#0A0A0A] flex flex-col lg:flex-row lg:items-end justify-between gap-4">
          <div className="space-y-2">
            <span className="block text-xs font-mono font-bold uppercase tracking-wider text-[#0A0A0A]">
              Target Platform
            </span>
            <div className="flex flex-wrap gap-2" role="group" aria-label="Target platform">
              {PLATFORM_OPTIONS.map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setPlatform(opt.id)}
                  className={`px-3.5 py-2 text-xs font-bold border-2 border-[#0A0A0A] rounded-lg transition-colors ${
                    platform === opt.id
                      ? 'bg-[#FF2E63] text-white shadow-[2px_2px_0px_0px_#0A0A0A]'
                      : 'bg-white text-[#0A0A0A] hover:bg-[#F5F5F5]'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap items-end gap-3">
            <label className="block">
              <span className="block text-[11px] font-mono font-bold uppercase text-neutral-600 mb-1">
                Language
              </span>
              <input
                type="text"
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className="w-20 px-2.5 py-2 text-xs font-mono bg-white border-2 border-[#0A0A0A] rounded-lg"
              />
            </label>

            <label className="block">
              <span className="block text-[11px] font-mono font-bold uppercase text-neutral-600 mb-1">
                Variations
              </span>
              <select
                value={variationCount}
                onChange={(e) => setVariationCount(Number(e.target.value))}
                className="px-2.5 py-2 text-xs font-mono bg-white border-2 border-[#0A0A0A] rounded-lg"
              >
                <option value={1}>1</option>
                <option value={2}>2</option>
                <option value={3}>3</option>
              </select>
            </label>

            <button
              type="button"
              disabled={!selectedClipId || isGenerating}
              onClick={() => void handleGenerate()}
              className="inline-flex items-center gap-2 px-4 py-2 text-sm font-bold bg-[#FF2E63] text-white border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#E01E53] disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isGenerating ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
                  <span>Generating…</span>
                </>
              ) : (
                <>
                  <Sparkles className="w-4 h-4" aria-hidden="true" />
                  <span>Generate Content</span>
                </>
              )}
            </button>
          </div>
        </div>
      </section>

      {/* Error */}
      {errorMessage && (
        <div
          role="alert"
          className="bg-white border-2 border-[#0A0A0A] rounded-xl p-4 shadow-[4px_4px_0px_0px_#0A0A0A] flex items-start gap-2.5 text-xs"
        >
          <AlertCircle className="w-4 h-4 text-[#FF2E63] shrink-0 mt-0.5" aria-hidden="true" />
          <span className="font-medium text-[#0A0A0A]">{errorMessage}</span>
        </div>
      )}

      {/* Loading */}
      {isLoadingContent && (
        <div
          aria-busy="true"
          className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 shadow-[4px_4px_0px_0px_#0A0A0A] animate-pulse h-40"
        />
      )}

      {/* Empty State */}
      {!isLoadingContent && !activeBundle && (
        <section className="bg-white border-2 border-dashed border-[#0A0A0A] rounded-xl p-8 text-center space-y-2">
          <Sparkles className="w-6 h-6 text-[#FF2E63] mx-auto" aria-hidden="true" />
          <h3 className="text-base font-black text-[#0A0A0A]">
            {selectedClipId
              ? `No saved content for ${platform} yet`
              : 'Select a rendered clip to get started'}
          </h3>
          <p className="text-xs text-neutral-600 max-w-md mx-auto">
            {selectedClipId
              ? 'Click Generate Content above to create transcript-grounded titles, hooks, captions, descriptions, and hashtags.'
              : 'Load a render batch or enter a rendered clip ID above.'}
          </p>
        </section>
      )}

      {/* Version Switcher & Active Bundle */}
      {!isLoadingContent && bundles.length > 0 && activeBundle && (
        <div className="space-y-4">
          {bundles.length > 1 && (
            <div className="flex flex-wrap items-center gap-2">
              {bundles.map((b, idx) => (
                <button
                  key={b.content.content_id}
                  type="button"
                  onClick={() => setSelectedVersionIndex(idx)}
                  className={`px-3 py-1.5 text-xs font-mono font-bold border-2 border-[#0A0A0A] rounded-lg ${
                    idx === selectedVersionIndex
                      ? 'bg-[#0A0A0A] text-white'
                      : 'bg-white text-[#0A0A0A] hover:bg-[#F5F5F5]'
                  }`}
                >
                  v{b.content.version_number}
                </button>
              ))}
            </div>
          )}

          <ContentBundleView
            bundle={activeBundle}
            isUpdating={isUpdatingSelection}
            isDeleting={isDeletingVersion}
            onSelectVariation={(id, payload) => void handleSelectVariation(id, payload)}
            onDeleteVersion={(id) => void handleDeleteVersion(id)}
          />
        </div>
      )}
    </div>
  )
}

export default ContentPage
