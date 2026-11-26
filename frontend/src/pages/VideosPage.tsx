import { useCallback, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  AlertCircle,
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  Search,
  Trash2,
  Upload,
  Video,
  X,
} from 'lucide-react'
import { DeleteVideoDialog } from '../components/videos/DeleteVideoDialog'
import { StorageSummaryBar } from '../components/videos/StorageSummaryBar'
import { VideoThumbnail } from '../components/videos/VideoThumbnail'
import { ApiError } from '../services/apiClient'
import { videoService } from '../services/videoService'
import type { StorageSummaryResponse, VideoListItem } from '../types/api'
import { formatDate, formatDuration, formatResolution } from '../utils/formatters'
import { formatBytes } from '../utils/uploadValidation'

const STATUS_OPTIONS = ['', 'UPLOADED', 'PROCESSING', 'READY', 'FAILED'] as const
const EXTRACTION_OPTIONS = ['', 'PENDING', 'COMPLETED', 'FAILED'] as const
const PAGE_SIZE_OPTIONS = [10, 20, 50, 100] as const

function parsePositiveInt(raw: string | null, fallback: number): number {
  const num = Number(raw)
  return Number.isInteger(num) && num >= 1 ? num : fallback
}

function parsePageSize(raw: string | null): number {
  const num = Number(raw)
  return PAGE_SIZE_OPTIONS.includes(num as (typeof PAGE_SIZE_OPTIONS)[number]) ? num : 20
}

export interface VideosPageProps {
  onSelectVideo?: (videoId: string) => void
  onGoUpload?: () => void
}

export const VideosPage = ({ onSelectVideo, onGoUpload }: VideosPageProps = {}) => {
  const [searchParams, setSearchParams] = useSearchParams()

  const page = parsePositiveInt(searchParams.get('page'), 1)
  const limit = parsePageSize(searchParams.get('limit'))
  const search = searchParams.get('search') ?? ''
  const statusFilter = searchParams.get('status') ?? ''
  const metadataStatusFilter = searchParams.get('metadata_status') ?? ''
  const thumbnailStatusFilter = searchParams.get('thumbnail_status') ?? ''

  const [searchInput, setSearchInput] = useState(search)
  const [videos, setVideos] = useState<VideoListItem[]>([])
  const [totalCount, setTotalCount] = useState(0)
  const [totalPages, setTotalPages] = useState(0)
  const [isLoading, setIsLoading] = useState(true)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  const [storageSummary, setStorageSummary] = useState<StorageSummaryResponse | null>(null)
  const [isStorageLoading, setIsStorageLoading] = useState(true)
  const [storageError, setStorageError] = useState(false)

  const [deleteTarget, setDeleteTarget] = useState<VideoListItem | null>(null)
  const [isDeleting, setIsDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  const [reloadToken, setReloadToken] = useState(0)

  const hasActiveFilters = Boolean(
    search || statusFilter || metadataStatusFilter || thumbnailStatusFilter
  )

  useEffect(() => {
    setSearchInput(search)
  }, [search])

  const updateQueryParams = useCallback(
    (updates: Record<string, string | number | null>) => {
      const next = new URLSearchParams(searchParams)
      for (const [key, val] of Object.entries(updates)) {
        if (val === null || val === '') {
          next.delete(key)
        } else {
          next.set(key, String(val))
        }
      }
      setSearchParams(next)
    },
    [searchParams, setSearchParams]
  )

  useEffect(() => {
    const controller = new AbortController()
    let active = true

    const loadLibrary = async () => {
      setIsLoading(true)
      setErrorMessage(null)

      try {
        const res = await videoService.listVideos(
          {
            page,
            limit,
            search: search || undefined,
            status: statusFilter || undefined,
            metadata_status: metadataStatusFilter || undefined,
            thumbnail_status: thumbnailStatusFilter || undefined,
          },
          { signal: controller.signal }
        )

        if (!active) {
          return
        }
        setVideos(res.items)
        setTotalCount(res.total_count)
        setTotalPages(res.total_pages)
        setIsLoading(false)
      } catch (error) {
        if (!active) {
          return
        }
        if (error instanceof ApiError && error.isAborted) {
          return
        }
        setVideos([])
        setIsLoading(false)
        setErrorMessage(
          error instanceof Error ? error.message : 'Unable to load video library.'
        )
      }
    }

    void loadLibrary()

    return () => {
      active = false
      controller.abort()
    }
  }, [page, limit, search, statusFilter, metadataStatusFilter, thumbnailStatusFilter, reloadToken])

  useEffect(() => {
    const controller = new AbortController()
    let active = true

    const loadStorage = async () => {
      setIsStorageLoading(true)
      setStorageError(false)
      try {
        const res = await videoService.getStorageSummary({ signal: controller.signal })
        if (!active) {
          return
        }
        setStorageSummary(res)
        setIsStorageLoading(false)
      } catch (error) {
        if (!active) {
          return
        }
        if (error instanceof ApiError && error.isAborted) {
          return
        }
        setStorageSummary(null)
        setStorageError(true)
        setIsStorageLoading(false)
      }
    }

    void loadStorage()

    return () => {
      active = false
      controller.abort()
    }
  }, [reloadToken])

  const handleSearchSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    updateQueryParams({ search: searchInput.trim() || null, page: 1 })
  }

  const handleClearFilters = () => {
    setSearchInput('')
    setSearchParams({ limit: String(limit) })
  }

  const handleRefresh = () => {
    setReloadToken((prev) => prev + 1)
  }

  const handleConfirmDelete = async () => {
    if (!deleteTarget || isDeleting) {
      return
    }
    setIsDeleting(true)
    setDeleteError(null)
    try {
      await videoService.deleteVideo(deleteTarget.video_id)
      setDeleteTarget(null)
      setIsDeleting(false)
      setReloadToken((prev) => prev + 1)
    } catch (error) {
      setIsDeleting(false)
      setDeleteError(
        error instanceof Error ? error.message : 'Failed to delete video.'
      )
    }
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <header className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 shadow-[4px_4px_0px_0px_#0A0A0A] flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <span className="inline-block px-2 py-0.5 text-[11px] font-mono font-bold uppercase tracking-wider bg-[#FFE600] text-[#0A0A0A] border border-[#0A0A0A] rounded mb-2">
            Media Library
          </span>
          <h2 className="text-2xl sm:text-3xl font-black tracking-tight text-[#0A0A0A]">
            My Videos
          </h2>
          <p className="mt-1 text-sm text-neutral-700">
            Search, filter, inspect technical metadata, and manage your uploaded source videos.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 shrink-0">
          <button
            type="button"
            onClick={handleRefresh}
            disabled={isLoading}
            className="inline-flex items-center gap-2 px-3.5 py-2.5 text-sm font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#F5F5F5] disabled:opacity-50"
          >
            <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin' : ''}`} aria-hidden="true" />
            <span>Refresh</span>
          </button>

          {onGoUpload ? (
            <button
              type="button"
              onClick={onGoUpload}
              className="inline-flex items-center gap-2 px-4 py-2.5 text-sm font-bold bg-[#FF2E63] text-white border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#E01E53]"
            >
              <Upload className="w-4 h-4" aria-hidden="true" />
              <span>Upload Video</span>
            </button>
          ) : (
            <Link
              to="/app/upload"
              className="inline-flex items-center gap-2 px-4 py-2.5 text-sm font-bold bg-[#FF2E63] text-white border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#E01E53]"
            >
              <Upload className="w-4 h-4" aria-hidden="true" />
              <span>Upload Video</span>
            </Link>
          )}
        </div>
      </header>

      {/* Storage Summary */}
      <StorageSummaryBar
        summary={storageSummary}
        isLoading={isStorageLoading}
        hasError={storageError}
      />

      {/* Search & Filters */}
      <section
        aria-label="Search and filter videos"
        className="bg-white border-2 border-[#0A0A0A] rounded-xl p-4 sm:p-5 shadow-[4px_4px_0px_0px_#0A0A0A] space-y-4"
      >
        <form onSubmit={handleSearchSubmit} className="flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search
              className="w-4 h-4 text-neutral-500 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
              aria-hidden="true"
            />
            <input
              type="search"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search by original filename..."
              aria-label="Search videos by filename"
              className="w-full pl-10 pr-3.5 py-2 text-sm bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg focus:outline-none focus:ring-2 focus:ring-[#FF2E63]"
            />
          </div>
          <button
            type="submit"
            className="px-4 py-2 text-sm font-bold bg-[#0A0A0A] text-white border-2 border-[#0A0A0A] rounded-lg hover:bg-neutral-800 shrink-0"
          >
            Search
          </button>
          {hasActiveFilters && (
            <button
              type="button"
              onClick={handleClearFilters}
              className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 text-sm font-bold bg-[#FFE600] text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg hover:bg-yellow-300 shrink-0"
            >
              <X className="w-4 h-4" aria-hidden="true" />
              <span>Clear Filters</span>
            </button>
          )}
        </form>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <label className="block">
            <span className="block text-[11px] font-mono font-bold uppercase tracking-wider text-neutral-600 mb-1">
              Processing Status
            </span>
            <select
              value={statusFilter}
              onChange={(e) => updateQueryParams({ status: e.target.value || null, page: 1 })}
              aria-label="Filter by processing status"
              className="w-full px-3 py-2 text-sm bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg"
            >
              {STATUS_OPTIONS.map((opt) => (
                <option key={opt || 'all'} value={opt}>
                  {opt || 'All Statuses'}
                </option>
              ))}
            </select>
          </label>

          <label className="block">
            <span className="block text-[11px] font-mono font-bold uppercase tracking-wider text-neutral-600 mb-1">
              Metadata Status
            </span>
            <select
              value={metadataStatusFilter}
              onChange={(e) =>
                updateQueryParams({ metadata_status: e.target.value || null, page: 1 })
              }
              aria-label="Filter by metadata status"
              className="w-full px-3 py-2 text-sm bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg"
            >
              {EXTRACTION_OPTIONS.map((opt) => (
                <option key={opt || 'all'} value={opt}>
                  {opt || 'All Metadata'}
                </option>
              ))}
            </select>
          </label>

          <label className="block">
            <span className="block text-[11px] font-mono font-bold uppercase tracking-wider text-neutral-600 mb-1">
              Thumbnail Status
            </span>
            <select
              value={thumbnailStatusFilter}
              onChange={(e) =>
                updateQueryParams({ thumbnail_status: e.target.value || null, page: 1 })
              }
              aria-label="Filter by thumbnail status"
              className="w-full px-3 py-2 text-sm bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg"
            >
              {EXTRACTION_OPTIONS.map((opt) => (
                <option key={opt || 'all'} value={opt}>
                  {opt || 'All Thumbnails'}
                </option>
              ))}
            </select>
          </label>

          <label className="block">
            <span className="block text-[11px] font-mono font-bold uppercase tracking-wider text-neutral-600 mb-1">
              Per Page
            </span>
            <select
              value={limit}
              onChange={(e) => updateQueryParams({ limit: Number(e.target.value), page: 1 })}
              aria-label="Videos per page"
              className="w-full px-3 py-2 text-sm bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg"
            >
              {PAGE_SIZE_OPTIONS.map((size) => (
                <option key={size} value={size}>
                  {size} per page
                </option>
              ))}
            </select>
          </label>
        </div>
      </section>

      {/* Video List / States */}
      <section
        aria-label="Video library results"
        className="bg-white border-2 border-[#0A0A0A] rounded-xl p-5 sm:p-6 shadow-[4px_4px_0px_0px_#0A0A0A]"
      >
        <div className="flex items-center justify-between gap-4 pb-4 border-b-2 border-[#0A0A0A]">
          <p className="text-xs font-mono font-bold uppercase tracking-wider text-neutral-600">
            {isLoading ? 'Loading videos…' : `${totalCount} video${totalCount === 1 ? '' : 's'} found`}
          </p>
          {totalPages > 0 && (
            <p className="text-xs font-mono font-bold text-[#0A0A0A]">
              Page {page} of {totalPages}
            </p>
          )}
        </div>

        {/* Loading */}
        {isLoading && (
          <div className="mt-4 space-y-3" aria-busy="true">
            {[0, 1, 2].map((idx) => (
              <div
                key={idx}
                className="h-20 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] animate-pulse"
              />
            ))}
          </div>
        )}

        {/* Error */}
        {!isLoading && errorMessage && (
          <div
            role="alert"
            className="mt-4 p-5 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] flex flex-col sm:flex-row sm:items-center justify-between gap-4"
          >
            <div className="flex items-start gap-3">
              <AlertCircle className="w-5 h-5 text-[#FF2E63] shrink-0 mt-0.5" aria-hidden="true" />
              <div>
                <p className="text-sm font-bold text-[#0A0A0A]">Unable to load videos</p>
                <p className="text-xs text-neutral-700 mt-0.5">{errorMessage}</p>
              </div>
            </div>
            <button
              type="button"
              onClick={handleRefresh}
              className="inline-flex items-center gap-2 px-3.5 py-2 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FFE600] shrink-0"
            >
              <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Retry</span>
            </button>
          </div>
        )}

        {/* Empty / No Search Results */}
        {!isLoading && !errorMessage && videos.length === 0 && (
          <div className="mt-4 p-8 rounded-lg border-2 border-dashed border-[#0A0A0A] bg-[#F5F5F5] text-center">
            <div className="mx-auto w-11 h-11 rounded-lg bg-[#FFE600] border-2 border-[#0A0A0A] flex items-center justify-center mb-3">
              <Video className="w-5 h-5 text-[#0A0A0A]" aria-hidden="true" />
            </div>
            {hasActiveFilters ? (
              <>
                <p className="text-base font-bold text-[#0A0A0A]">No matching videos found</p>
                <p className="text-xs text-neutral-600 mt-1">
                  Try adjusting your search query or clearing active filters.
                </p>
                <button
                  type="button"
                  onClick={handleClearFilters}
                  className="mt-4 inline-flex items-center gap-2 px-4 py-2 text-xs font-bold bg-[#0A0A0A] text-white border-2 border-[#0A0A0A] rounded-lg"
                >
                  Clear Filters
                </button>
              </>
            ) : (
              <>
                <p className="text-base font-bold text-[#0A0A0A]">Your video library is empty</p>
                <p className="text-xs text-neutral-600 mt-1">
                  Upload an MP4 or ingest a YouTube video to get started.
                </p>
                <Link
                  to="/app/upload"
                  className="mt-4 inline-flex items-center gap-2 px-4 py-2 text-xs font-bold bg-[#FF2E63] text-white border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A]"
                >
                  <Upload className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>Upload Video</span>
                </Link>
              </>
            )}
          </div>
        )}

        {/* Video Rows */}
        {!isLoading && !errorMessage && videos.length > 0 && (
          <ul className="mt-4 space-y-3" role="list">
            {videos.map((video) => (
              <li
                key={video.video_id}
                className="p-4 rounded-xl border-2 border-[#0A0A0A] bg-white hover:bg-[#F5F5F5] transition-colors flex flex-col lg:flex-row lg:items-center justify-between gap-4"
              >
                <div className="flex items-start sm:items-center gap-4 min-w-0">
                  <Link to={`/app/videos/${video.video_id}`} className="shrink-0">
                    <VideoThumbnail
                      thumbnailUrl={video.thumbnail_url}
                      thumbnailStatus={video.thumbnail_status}
                      alt={`Thumbnail for ${video.original_filename}`}
                    />
                  </Link>

                  <div className="min-w-0 space-y-1">
                    <Link
                      to={`/app/videos/${video.video_id}`}
                      className="block text-sm sm:text-base font-black text-[#0A0A0A] hover:text-[#FF2E63] truncate"
                      title={video.original_filename}
                    >
                      {video.original_filename}
                    </Link>

                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs font-mono text-neutral-600">
                      <span>Uploaded {formatDate(video.created_at)}</span>
                      <span aria-hidden="true">•</span>
                      <span>{formatBytes(video.file_size)}</span>
                      <span aria-hidden="true">•</span>
                      <span>Duration {formatDuration(video.duration_seconds)}</span>
                      <span aria-hidden="true">•</span>
                      <span>{formatResolution(video.width, video.height)}</span>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 pt-0.5">
                      <span className="px-2 py-0.5 text-[10px] font-mono font-bold uppercase bg-[#FFE600] text-[#0A0A0A] border border-[#0A0A0A] rounded">
                        Status: {video.upload_status}
                      </span>
                      <span className="px-2 py-0.5 text-[10px] font-mono font-bold uppercase bg-white text-[#0A0A0A] border border-[#0A0A0A] rounded">
                        Metadata: {video.metadata_status}
                      </span>
                      <span className="px-2 py-0.5 text-[10px] font-mono font-bold uppercase bg-white text-[#0A0A0A] border border-[#0A0A0A] rounded">
                        Thumb: {video.thumbnail_status}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="flex items-center justify-end gap-2.5 shrink-0">
                  {onSelectVideo ? (
                    <button
                      type="button"
                      onClick={() => onSelectVideo(video.video_id)}
                      className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FFE600]"
                    >
                      <span>Details</span>
                      <ArrowUpRight className="w-3.5 h-3.5" aria-hidden="true" />
                    </button>
                  ) : (
                    <Link
                      to={`/app/videos/${video.video_id}`}
                      className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FFE600]"
                    >
                      <span>Details</span>
                      <ArrowUpRight className="w-3.5 h-3.5" aria-hidden="true" />
                    </Link>
                  )}

                  <button
                    type="button"
                    onClick={() => {
                      setDeleteError(null)
                      setDeleteTarget(video)
                    }}
                    aria-label={`Delete ${video.original_filename}`}
                    className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-bold bg-white text-[#FF2E63] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FF2E63] hover:text-white transition-colors"
                  >
                    <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>Delete</span>
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}

        {/* Pagination */}
        {!isLoading && !errorMessage && totalPages > 1 && (
          <nav
            aria-label="Video library pagination"
            className="mt-6 pt-4 border-t-2 border-[#0A0A0A] flex items-center justify-between gap-4"
          >
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => updateQueryParams({ page: page - 1 })}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FFE600] disabled:opacity-40 disabled:cursor-not-allowed"
            >
              <ChevronLeft className="w-4 h-4" aria-hidden="true" />
              <span>Previous</span>
            </button>

            <span className="text-xs font-mono font-bold text-[#0A0A0A]">
              Page {page} of {totalPages}
            </span>

            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => updateQueryParams({ page: page + 1 })}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FFE600] disabled:opacity-40 disabled:cursor-not-allowed"
            >
              <span>Next</span>
              <ChevronRight className="w-4 h-4" aria-hidden="true" />
            </button>
          </nav>
        )}
      </section>

      <DeleteVideoDialog
        isOpen={Boolean(deleteTarget)}
        filename={deleteTarget?.original_filename ?? ''}
        isDeleting={isDeleting}
        errorMessage={deleteError}
        onConfirm={() => void handleConfirmDelete()}
        onCancel={() => {
          if (!isDeleting) {
            setDeleteTarget(null)
            setDeleteError(null)
          }
        }}
      />
    </div>
  )
}

export default VideosPage
