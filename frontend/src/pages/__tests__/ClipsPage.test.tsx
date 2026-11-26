import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../services/apiClient'
import { processingService } from '../../services/processingService'
import ClipsPage from '../ClipsPage'

vi.mock('../../services/processingService', () => ({
  processingService: {
    startTranscription: vi.fn(),
    getTranscriptionJob: vi.fn(),
    cancelTranscriptionJob: vi.fn(),
    createBatchRender: vi.fn(),
    getRenderBatchStatus: vi.fn(),
    getRenderBatchItems: vi.fn(),
    cancelRenderBatch: vi.fn(),
    retryRenderBatch: vi.fn(),
    prepareBatchExport: vi.fn(),
    getBatchExportDownloadUrl: vi.fn((id: string) => `http://127.0.0.1:8000/api/render/batches/${id}/export/download`),
    downloadBatchExportZip: vi.fn(),
  },
}))

const mockedProcessing = vi.mocked(processingService)

function renderClipsPage() {
  return render(
    <MemoryRouter initialEntries={['/app/clips']}>
      <Routes>
        <Route path="/app/clips" element={<ClipsPage />} />
        <Route path="/app/videos" element={<div>Videos</div>} />
        <Route path="/app/videos/:videoId" element={<div>Video Details</div>} />
        <Route path="/app/upload" element={<div>Upload</div>} />
      </Routes>
    </MemoryRouter>
  )
}

describe('ClipsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    window.localStorage.clear()
  })

  it('renders honest empty state and missing endpoint notice when no batch is loaded', () => {
    renderClipsPage()
    expect(screen.getByRole('heading', { name: /generated clips/i })).toBeInTheDocument()
    expect(screen.getByText(/no rendered clips loaded/i)).toBeInTheDocument()
    expect(
      screen.getByText(/batch zip export is active; single-clip download/i)
    ).toBeInTheDocument()
  })

  it('loads real batch clip items and displays clip details', async () => {
    mockedProcessing.getRenderBatchStatus.mockResolvedValue({
      job_id: 'batch-1',
      video_id: 'vid-1',
      status: 'completed',
      total_clips: 1,
      completed_clips: 1,
      failed_clips: 0,
      progress_percentage: 100,
      current_stage: 'completed',
      created_at: '2026-11-26T10:00:00',
      updated_at: '2026-11-26T10:00:05',
      status_url: '/api/render/batches/batch-1',
    })
    mockedProcessing.getRenderBatchItems.mockResolvedValue([
      {
        item_id: 'item-1',
        job_id: 'batch-1',
        video_id: 'vid-1',
        candidate_id: 'cand-1',
        item_index: 0,
        start_time: 0,
        end_time: 18,
        status: 'completed',
        current_stage: 'completed',
        final_output_filename: 'clip_001.mp4',
        final_file_size: 512000,
        final_duration_seconds: 18,
        created_at: '2026-11-26T10:00:00',
        updated_at: '2026-11-26T10:00:05',
      },
    ])

    renderClipsPage()

    fireEvent.change(screen.getByLabelText(/render batch job id/i), {
      target: { value: 'batch-1' },
    })
    fireEvent.click(screen.getByRole('button', { name: /load batch clips/i }))

    await waitFor(() => {
      expect(screen.getAllByText('clip_001.mp4').length).toBeGreaterThanOrEqual(1)
      expect(screen.getByText(/video preview unavailable/i)).toBeInTheDocument()
      expect(screen.getByText(/single-clip download unavailable/i)).toBeInTheDocument()
    })
  })

  it('displays error state when batch lookup fails', async () => {
    mockedProcessing.getRenderBatchStatus.mockRejectedValue(
      new ApiError('Batch not found', { status: 404 })
    )
    mockedProcessing.getRenderBatchItems.mockRejectedValue(
      new ApiError('Batch not found', { status: 404 })
    )

    renderClipsPage()
    fireEvent.change(screen.getByLabelText(/render batch job id/i), {
      target: { value: 'missing-batch' },
    })
    fireEvent.click(screen.getByRole('button', { name: /load batch clips/i }))

    await waitFor(() => {
      expect(screen.getByText(/batch not found/i)).toBeInTheDocument()
    })
  })

  it('supports selecting eligible completed clips, creating a ZIP export, and downloading it', async () => {
    mockedProcessing.getRenderBatchStatus.mockResolvedValue({
      job_id: 'batch-exp',
      video_id: 'vid-1',
      status: 'partially_completed',
      total_clips: 2,
      completed_clips: 1,
      failed_clips: 1,
      progress_percentage: 100,
      current_stage: 'partially_completed',
      created_at: '2026-11-26T10:00:00',
      updated_at: '2026-11-26T10:00:05',
      status_url: '/api/render/batches/batch-exp',
    })
    mockedProcessing.getRenderBatchItems.mockResolvedValue([
      {
        item_id: 'item-ok',
        job_id: 'batch-exp',
        video_id: 'vid-1',
        candidate_id: 'cand-1',
        item_index: 0,
        start_time: 0,
        end_time: 18,
        status: 'completed',
        current_stage: 'completed',
        final_output_filename: 'clip_ok.mp4',
        final_file_size: 512000,
        final_duration_seconds: 18,
        created_at: '2026-11-26T10:00:00',
        updated_at: '2026-11-26T10:00:05',
      },
      {
        item_id: 'item-bad',
        job_id: 'batch-exp',
        video_id: 'vid-1',
        candidate_id: 'cand-2',
        item_index: 1,
        start_time: 20,
        end_time: 38,
        status: 'failed',
        current_stage: 'failed',
        error_message: 'Failed',
        created_at: '2026-11-26T10:00:00',
        updated_at: '2026-11-26T10:00:05',
      },
    ])
    mockedProcessing.prepareBatchExport.mockResolvedValue({
      job_id: 'batch-exp',
      video_id: 'vid-1',
      archive_filename: 'clippora_batch_exp.zip',
      archive_size: 520000,
      exported_clip_count: 1,
      download_url: '/api/render/batches/batch-exp/export/download',
      manifest: {
        job_id: 'batch-exp',
        video_id: 'vid-1',
        exported_at: '2026-11-26T10:01:00Z',
        total_exported: 1,
        clips: [],
      },
    })
    mockedProcessing.downloadBatchExportZip.mockResolvedValue()

    renderClipsPage()

    fireEvent.change(screen.getByLabelText(/render batch job id/i), {
      target: { value: 'batch-exp' },
    })
    fireEvent.click(screen.getByRole('button', { name: /load batch clips/i }))

    await waitFor(() => {
      expect(screen.getByText(/1 eligible completed clips/i)).toBeInTheDocument()
    })

    // Failed clip checkbox is disabled
    expect(screen.getByLabelText(/clip 2 ineligible for export/i)).toBeDisabled()

    fireEvent.click(screen.getByRole('button', { name: /select all completed/i }))
    expect(screen.getByText(/1 selected/i)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /create batch zip/i }))

    await waitFor(() => {
      expect(mockedProcessing.prepareBatchExport).toHaveBeenCalledWith('batch-exp')
      expect(screen.getByText(/clippora_batch_exp\.zip/i)).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /download zip/i }))
    await waitFor(() => {
      expect(mockedProcessing.downloadBatchExportZip).toHaveBeenCalledWith(
        'batch-exp',
        'clippora_batch_exp.zip'
      )
    })
  })
})
