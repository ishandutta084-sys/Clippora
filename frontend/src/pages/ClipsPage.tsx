import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertCircle,
  Archive,
  CheckSquare,
  Download,
  Film,
  Info,
  Loader2,
  Play,
  RefreshCw,
  Search,
  Square,
  Upload,
} from 'lucide-react'
import { processingService } from '../services/processingService'
import type {
  BatchExportResponse,
  RenderJobItemResponse,
  RenderJobResponse,
} from '../types/api'
import { formatDate, formatDuration } from '../utils/formatters'
import { formatBytes } from '../utils/uploadValidation'

function findPersistedRenderJobIds(): string[] {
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

export const ClipsPage = () => {
  const [batchIdInput, setBatchIdInput] = useState('')
  const [activeBatchId, setActiveBatchId] = useState<string | null>(null)
  const [batchJob, setBatchJob] = useState<RenderJobResponse | null>(null)
  const [items, setItems] = useState<RenderJobItemResponse[]>([])
  const [selectedItem, setSelectedItem] = useState<RenderJobItemResponse | null>(null)
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set())
  const [searchTerm, setSearchTerm] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  const [isExporting, setIsExporting] = useState(false)
  const [isDownloadingZip, setIsDownloadingZip] = useState(false)
  const [exportResult, setExportResult] = useState<BatchExportResponse | null>(null)
  const [exportError, setExportError] = useState<string | null>(null)

  const [persistedBatchIds] = useState<string[]>(() => findPersistedRenderJobIds())

  const loadBatch = useCallback(async (jobId: string) => {
    const trimmed = jobId.trim()
    if (!trimmed) {
      return
    }
    setIsLoading(true)
    setErrorMessage(null)
    setExportError(null)
    setExportResult(null)
    setActiveBatchId(trimmed)
    setSelectedItem(null)
    setSelectedIds(new Set())
    try {
      const [jobRes, itemsRes] = await Promise.all([
        processingService.getRenderBatchStatus(trimmed),
        processingService.getRenderBatchItems(trimmed),
      ])
      setBatchJob(jobRes)
      setItems(itemsRes)
      if (itemsRes.length > 0) {
        setSelectedItem(itemsRes[0])
      }
    } catch (error) {
      setBatchJob(null)
      setItems([])
      setErrorMessage(
        error instanceof Error ? error.message : 'Unable to load batch clips.'
      )
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    if (persistedBatchIds.length > 0) {
      const firstId = persistedBatchIds[0]
      setBatchIdInput(firstId)
      void loadBatch(firstId)
    }
  }, [persistedBatchIds, loadBatch])

  const handleLookupSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    void loadBatch(batchIdInput)
  }

  const filteredItems = items.filter((item) => {
    if (!searchTerm.trim()) {
      return true
    }
    const q = searchTerm.trim().toLowerCase()
    return (
      item.candidate_id.toLowerCase().includes(q) ||
      item.status.toLowerCase().includes(q) ||
      (item.final_output_filename ?? '').toLowerCase().includes(q) ||
      (item.extracted_clip_id ?? '').toLowerCase().includes(q)
    )
  })

  const eligibleFilteredItems = filteredItems.filter(
    (item) => item.status === 'completed' && Boolean(item.final_output_filename)
  )

  const toggleSelectItem = (item: RenderJobItemResponse) => {
    if (item.status !== 'completed' || !item.final_output_filename) {
      return
    }
    setSelectedIds((prev) => {
      const next = new Set(prev)
      if (next.has(item.item_id)) {
        next.delete(item.item_id)
      } else {
        next.add(item.item_id)
      }
      return next
    })
  }

  const handleSelectAllEligible = () => {
    setSelectedIds(new Set(eligibleFilteredItems.map((it) => it.item_id)))
  }

  const handleClearSelection = () => {
    setSelectedIds(new Set())
  }

  const handlePrepareExport = async () => {
    if (!batchJob || isExporting || eligibleFilteredItems.length === 0) {
      return
    }
    setIsExporting(true)
    setExportError(null)
    try {
      const res = await processingService.prepareBatchExport(batchJob.job_id)
      setExportResult(res)
      setBatchJob((prev) =>
        prev
          ? {
              ...prev,
              export_zip_filename: res.archive_filename,
              export_zip_size: res.archive_size,
            }
          : prev
      )
    } catch (error) {
      setExportError(
        error instanceof Error ? error.message : 'Failed to prepare ZIP export.'
      )
    } finally {
      setIsExporting(false)
    }
  }

  const handleDownloadZip = async (jobId: string, filename?: string | null) => {
    if (isDownloadingZip) {
      return
    }
    setIsDownloadingZip(true)
    setExportError(null)
    try {
      await processingService.downloadBatchExportZip(jobId, filename ?? undefined)
    } catch (error) {
      setExportError(
        error instanceof Error ? error.message : 'Failed to download ZIP archive.'
      )
    } finally {
      setIsDownloadingZip(false)
    }
  }

  const existingArchiveFilename =
    exportResult?.archive_filename ?? batchJob?.export_zip_filename ?? null
  const existingArchiveSize =
    exportResult?.archive_size ?? batchJob?.export_zip_size ?? null

  return (
    <div className="space-y-6">
      {/* Header */}
      <header className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 shadow-[4px_4px_0px_0px_#0A0A0A] flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <span className="inline-block px-2 py-0.5 text-[11px] font-mono font-bold uppercase tracking-wider bg-[#FFE600] text-[#0A0A0A] border border-[#0A0A0A] rounded mb-2">
            Clips &amp; Export Center
          </span>
          <h2 className="text-2xl sm:text-3xl font-black tracking-tight text-[#0A0A0A]">
            Generated Clips &amp; Exports
          </h2>
          <p className="mt-1 text-sm text-neutral-700 max-w-2xl">
            Inspect rendered clips, select completed outputs, and create or download batch ZIP archives.
          </p>
        </div>

        <Link
          to="/app/videos"
          className="inline-flex items-center justify-center gap-2 px-4 py-2.5 text-sm font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#FFE600] shrink-0"
        >
          <span>My Videos</span>
        </Link>
      </header>

      {/* Honest Backend Capability Banner */}
      <section
        aria-label="Backend clip API status"
        className="bg-white border-2 border-[#0A0A0A] rounded-xl p-5 shadow-[4px_4px_0px_0px_#0A0A0A]"
      >
        <div className="flex items-start gap-3">
          <Info className="w-5 h-5 text-[#FF2E63] shrink-0 mt-0.5" aria-hidden="true" />
          <div className="text-xs text-neutral-700 space-y-1 leading-relaxed">
            <p className="font-bold text-sm text-[#0A0A0A]">
              Batch ZIP export is active; single-clip download and global clip/export history endpoints are not yet exposed
            </p>
            <p>
              <code className="font-mono bg-[#F5F5F5] px-1 border border-[#0A0A0A] rounded">
                POST /api/render/batches/&#123;job_id&#125;/export
              </code>{' '}
              and{' '}
              <code className="font-mono bg-[#F5F5F5] px-1 border border-[#0A0A0A] rounded">
                GET /api/render/batches/&#123;job_id&#125;/export/download
              </code>{' '}
              package and download all completed clips in the batch. Single-clip MP4 streaming/download and global export history require additional backend routes.
            </p>
          </div>
        </div>
      </section>

      {/* Batch Lookup Bar */}
      <section
        aria-label="Lookup batch render job"
        className="bg-white border-2 border-[#0A0A0A] rounded-xl p-5 shadow-[4px_4px_0px_0px_#0A0A0A] space-y-4"
      >
        <form onSubmit={handleLookupSubmit} className="flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search
              className="w-4 h-4 text-neutral-500 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
              aria-hidden="true"
            />
            <input
              type="text"
              value={batchIdInput}
              onChange={(e) => setBatchIdInput(e.target.value)}
              placeholder="Enter a render batch job ID..."
              aria-label="Render batch job ID"
              className="w-full pl-10 pr-3.5 py-2 text-sm bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg focus:outline-none focus:ring-2 focus:ring-[#FF2E63]"
            />
          </div>
          <button
            type="submit"
            disabled={isLoading || !batchIdInput.trim()}
            className="px-4 py-2 text-sm font-bold bg-[#0A0A0A] text-white border-2 border-[#0A0A0A] rounded-lg hover:bg-neutral-800 disabled:opacity-50 shrink-0"
          >
            {isLoading ? 'Loading…' : 'Load Batch Clips'}
          </button>
        </form>

        {items.length > 0 && (
          <input
            type="search"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Filter loaded clips by filename, candidate ID, or status..."
            aria-label="Filter loaded clips"
            className="w-full px-3.5 py-2 text-sm bg-[#F5F5F5] text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg focus:outline-none focus:ring-2 focus:ring-[#FF2E63]"
          />
        )}
      </section>

      {/* Export Center Toolbar & Archive Status */}
      {batchJob && items.length > 0 && (
        <section
          aria-labelledby="export-center-heading"
          className="bg-white border-2 border-[#0A0A0A] rounded-xl p-5 shadow-[4px_4px_0px_0px_#0A0A0A] space-y-4"
        >
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
            <div>
              <h3
                id="export-center-heading"
                className="text-sm font-mono font-bold uppercase tracking-wider text-[#0A0A0A] flex items-center gap-2"
              >
                <Archive className="w-4 h-4 text-[#FF2E63]" aria-hidden="true" />
                <span>Batch ZIP Export Center</span>
              </h3>
              <p className="text-xs text-neutral-600 mt-0.5">
                {selectedIds.size} selected ({eligibleFilteredItems.length} eligible completed clips)
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                disabled={eligibleFilteredItems.length === 0}
                onClick={handleSelectAllEligible}
                className="px-3 py-1.5 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg hover:bg-[#FFE600] disabled:opacity-40"
              >
                Select All Completed
              </button>

              {selectedIds.size > 0 && (
                <button
                  type="button"
                  onClick={handleClearSelection}
                  className="px-3 py-1.5 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg hover:bg-[#F5F5F5]"
                >
                  Clear Selection
                </button>
              )}

              <button
                type="button"
                disabled={
                  isExporting ||
                  selectedIds.size === 0 ||
                  eligibleFilteredItems.length === 0
                }
                onClick={() => void handlePrepareExport()}
                className="inline-flex items-center gap-2 px-4 py-2 text-xs font-bold bg-[#FF2E63] text-white border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#E01E53] disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {isExporting ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />
                    <span>Preparing ZIP…</span>
                  </>
                ) : (
                  <>
                    <Archive className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>Create Batch ZIP</span>
                  </>
                )}
              </button>
            </div>
          </div>

          {exportError && (
            <div
              role="alert"
              className="p-3 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] flex items-start gap-2 text-xs"
            >
              <AlertCircle className="w-4 h-4 text-[#FF2E63] shrink-0 mt-0.5" aria-hidden="true" />
              <span>{exportError}</span>
            </div>
          )}

          {existingArchiveFilename && (
            <div className="p-4 rounded-lg border-2 border-[#0A0A0A] bg-[#FFE600]/20 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="text-xs space-y-0.5 min-w-0">
                <p className="font-black text-[#0A0A0A]">Export Archive Ready</p>
                <p className="font-mono text-neutral-700 truncate">
                  {existingArchiveFilename}
                  {existingArchiveSize ? ` (${formatBytes(existingArchiveSize)})` : ''}
                  {exportResult ? ` • ${exportResult.exported_clip_count} clips` : ''}
                </p>
              </div>

              <button
                type="button"
                disabled={isDownloadingZip}
                onClick={() =>
                  void handleDownloadZip(batchJob.job_id, existingArchiveFilename)
                }
                className="inline-flex items-center gap-2 px-4 py-2 text-xs font-bold bg-[#0A0A0A] text-white border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#FF2E63] hover:bg-neutral-800 disabled:opacity-50 shrink-0"
              >
                {isDownloadingZip ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />
                ) : (
                  <Download className="w-3.5 h-3.5" aria-hidden="true" />
                )}
                <span>{isDownloadingZip ? 'Downloading…' : 'Download ZIP'}</span>
              </button>
            </div>
          )}
        </section>
      )}

      {/* Error */}
      {errorMessage && (
        <div
          role="alert"
          className="bg-white border-2 border-[#0A0A0A] rounded-xl p-5 shadow-[4px_4px_0px_0px_#0A0A0A] flex flex-col sm:flex-row sm:items-center justify-between gap-4"
        >
          <div className="flex items-start gap-3">
            <AlertCircle className="w-5 h-5 text-[#FF2E63] shrink-0 mt-0.5" aria-hidden="true" />
            <div>
              <p className="text-sm font-bold text-[#0A0A0A]">Unable to load batch clips</p>
              <p className="text-xs text-neutral-700 mt-0.5">{errorMessage}</p>
            </div>
          </div>
          {activeBatchId && (
            <button
              type="button"
              onClick={() => void loadBatch(activeBatchId)}
              className="inline-flex items-center gap-2 px-3.5 py-2 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg hover:bg-[#FFE600]"
            >
              <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Retry</span>
            </button>
          )}
        </div>
      )}

      {/* Empty State */}
      {!isLoading && !errorMessage && items.length === 0 && (
        <section className="bg-white border-2 border-dashed border-[#0A0A0A] rounded-xl p-8 text-center space-y-3">
          <div className="mx-auto w-11 h-11 rounded-lg bg-[#FFE600] border-2 border-[#0A0A0A] flex items-center justify-center">
            <Film className="w-5 h-5 text-[#0A0A0A]" aria-hidden="true" />
          </div>
          <h3 className="text-base font-black text-[#0A0A0A]">No rendered clips loaded</h3>
          <p className="text-xs text-neutral-600 max-w-md mx-auto">
            {activeBatchId
              ? `Batch '${activeBatchId}' returned 0 clip items.`
              : 'Enter a render batch job ID above, or upload and process a video first.'}
          </p>
          <div className="pt-1 flex justify-center gap-3">
            <Link
              to="/app/upload"
              className="inline-flex items-center gap-2 px-4 py-2 text-xs font-bold bg-[#FF2E63] text-white border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A]"
            >
              <Upload className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Upload Video</span>
            </Link>
          </div>
        </section>
      )}

      {/* Loaded Clips Grid + Details Panel */}
      {!isLoading && !errorMessage && filteredItems.length > 0 && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
          <div className="xl:col-span-7 grid grid-cols-1 sm:grid-cols-2 gap-4">
            {filteredItems.map((item) => {
              const isSelected = selectedItem?.item_id === item.item_id
              const isChecked = selectedIds.has(item.item_id)
              const isEligible =
                item.status === 'completed' && Boolean(item.final_output_filename)
              return (
                <div
                  key={item.item_id}
                  className={`p-4 rounded-xl border-2 border-[#0A0A0A] transition-all shadow-[4px_4px_0px_0px_#0A0A0A] space-y-3 ${
                    isSelected ? 'bg-[#FFE600]/25' : 'bg-white'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <button
                      type="button"
                      disabled={!isEligible}
                      onClick={() => toggleSelectItem(item)}
                      aria-label={
                        isEligible
                          ? `Select clip ${item.item_index + 1}`
                          : `Clip ${item.item_index + 1} ineligible for export`
                      }
                      className="inline-flex items-center gap-1.5 text-xs font-mono font-bold text-[#0A0A0A] disabled:opacity-40"
                    >
                      {isChecked ? (
                        <CheckSquare className="w-4 h-4 text-[#FF2E63]" aria-hidden="true" />
                      ) : (
                        <Square className="w-4 h-4" aria-hidden="true" />
                      )}
                      <span>Clip #{item.item_index + 1}</span>
                    </button>

                    <span className="px-2 py-0.5 text-[10px] font-mono font-bold uppercase bg-[#FFE600] text-[#0A0A0A] border border-[#0A0A0A] rounded">
                      {item.status}
                    </span>
                  </div>

                  <button
                    type="button"
                    onClick={() => setSelectedItem(item)}
                    className="w-full text-left space-y-1"
                  >
                    <p className="text-sm font-black text-[#0A0A0A] truncate">
                      {item.final_output_filename ?? `Candidate ${item.candidate_id}`}
                    </p>
                    <p className="text-xs font-mono text-neutral-600">
                      {formatDuration(item.start_time)} – {formatDuration(item.end_time)} •{' '}
                      {formatDuration(item.final_duration_seconds ?? item.end_time - item.start_time)}
                    </p>
                  </button>

                  <div className="flex items-center justify-between text-[11px] font-mono text-neutral-600 pt-2 border-t border-[#0A0A0A]/20">
                    <span>{item.final_file_size ? formatBytes(item.final_file_size) : '—'}</span>
                    <span>{formatDate(item.created_at)}</span>
                  </div>
                </div>
              )
            })}
          </div>

          {selectedItem && (
            <aside
              aria-label="Selected clip details"
              className="xl:col-span-5 bg-white border-2 border-[#0A0A0A] rounded-xl p-6 shadow-[4px_4px_0px_0px_#0A0A0A] space-y-4"
            >
              <div className="pb-3 border-b-2 border-[#0A0A0A]">
                <span className="inline-block px-2 py-0.5 text-[10px] font-mono font-bold uppercase bg-[#FFE600] text-[#0A0A0A] border border-[#0A0A0A] rounded mb-1.5">
                  Clip Details
                </span>
                <h3 className="text-lg font-black text-[#0A0A0A] break-all">
                  {selectedItem.final_output_filename ?? `Clip #${selectedItem.item_index + 1}`}
                </h3>
              </div>

              <div className="p-4 rounded-lg border-2 border-dashed border-[#0A0A0A] bg-[#F5F5F5] text-center space-y-2">
                <Play className="w-6 h-6 text-neutral-500 mx-auto" aria-hidden="true" />
                <p className="text-xs font-bold text-[#0A0A0A]">
                  Video preview unavailable
                </p>
                <p className="text-[11px] text-neutral-600">
                  Backend has no MP4 streaming endpoint (<code className="font-mono">/api/clips/&#123;id&#125;/stream</code>).
                </p>
              </div>

              <dl className="grid grid-cols-2 gap-3 text-xs">
                <div>
                  <dt className="font-mono uppercase text-neutral-500">Status</dt>
                  <dd className="mt-0.5 font-mono font-bold">{selectedItem.status}</dd>
                </div>
                <div>
                  <dt className="font-mono uppercase text-neutral-500">Stage</dt>
                  <dd className="mt-0.5 font-mono font-bold">{selectedItem.current_stage}</dd>
                </div>
                <div>
                  <dt className="font-mono uppercase text-neutral-500">Timestamps</dt>
                  <dd className="mt-0.5 font-mono font-bold">
                    {formatDuration(selectedItem.start_time)} – {formatDuration(selectedItem.end_time)}
                  </dd>
                </div>
                <div>
                  <dt className="font-mono uppercase text-neutral-500">File Size</dt>
                  <dd className="mt-0.5 font-mono font-bold">
                    {selectedItem.final_file_size ? formatBytes(selectedItem.final_file_size) : '—'}
                  </dd>
                </div>
                <div className="col-span-2">
                  <dt className="font-mono uppercase text-neutral-500">Source Video</dt>
                  <dd className="mt-0.5 font-mono font-bold break-all">
                    <Link to={`/app/videos/${selectedItem.video_id}`} className="text-[#FF2E63] hover:underline">
                      {selectedItem.video_id}
                    </Link>
                  </dd>
                </div>
                <div className="col-span-2">
                  <dt className="font-mono uppercase text-neutral-500">Batch Job</dt>
                  <dd className="mt-0.5 font-mono font-bold break-all">
                    {batchJob?.job_id} ({batchJob?.status})
                  </dd>
                </div>
              </dl>

              <button
                type="button"
                disabled
                title="Single-clip MP4 download endpoint is not yet exposed by the backend"
                className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 text-sm font-bold bg-[#F5F5F5] text-neutral-500 border-2 border-[#0A0A0A] rounded-lg cursor-not-allowed"
              >
                <Download className="w-4 h-4" aria-hidden="true" />
                <span>Single-Clip Download Unavailable</span>
              </button>
            </aside>
          )}
        </div>
      )}
    </div>
  )
}

export default ClipsPage
