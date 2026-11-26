import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { VideoProcessingPipeline } from '../../components/processing/VideoProcessingPipeline'
import { processingService } from '../../services/processingService'
import type { TranscriptDetailResponse } from '../../types/api'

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
  },
}))

const mockedProcessing = vi.mocked(processingService)

const sampleTranscript: TranscriptDetailResponse = {
  video_id: 'vid-1',
  transcript_id: 'tr-1',
  language: 'en',
  language_probability: 0.99,
  audio_duration: 24,
  processing_duration: 1.5,
  transcription_status: 'completed',
  created_at: '2026-11-26T10:00:00',
  updated_at: '2026-11-26T10:00:02',
  full_text: 'Hello world',
  segment_count: 2,
}

describe('VideoProcessingPipeline', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    window.localStorage.clear()
  })

  it('starts transcription, polls job status to completion, and notifies parent', async () => {
    const onReady = vi.fn()
    mockedProcessing.startTranscription.mockResolvedValue({
      job_id: 'job-1',
      video_id: 'vid-1',
      status: 'queued',
      progress: 0,
      current_stage: 'queued',
      status_url: '/api/jobs/job-1',
    })
    mockedProcessing.getTranscriptionJob.mockResolvedValue({
      job_id: 'job-1',
      video_id: 'vid-1',
      status: 'completed',
      progress: 100,
      current_stage: 'completed',
      transcript_id: 'tr-1',
      created_at: '2026-11-26T10:00:00',
      updated_at: '2026-11-26T10:00:05',
    })

    render(
      <VideoProcessingPipeline
        videoId="vid-1"
        transcript={null}
        onTranscriptReady={onReady}
      />
    )

    // Step 2 locked before transcript
    expect(
      screen.getByText(/complete transcription \(step 1\) before running ai moment detection/i)
    ).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /start transcription/i }))

    await waitFor(() => {
      expect(mockedProcessing.startTranscription).toHaveBeenCalledWith('vid-1', null)
      expect(mockedProcessing.getTranscriptionJob).toHaveBeenCalledWith(
        'job-1',
        expect.anything()
      )
      expect(onReady).toHaveBeenCalledTimes(1)
    })
  })

  it('allows cancelling a queued transcription job', async () => {
    mockedProcessing.startTranscription.mockResolvedValue({
      job_id: 'job-q',
      video_id: 'vid-1',
      status: 'queued',
      progress: 0,
      current_stage: 'queued',
      status_url: '/api/jobs/job-q',
    })
    mockedProcessing.getTranscriptionJob
      .mockResolvedValueOnce({
        job_id: 'job-q',
        video_id: 'vid-1',
        status: 'queued',
        progress: 0,
        current_stage: 'queued',
        created_at: '2026-11-26T10:00:00',
        updated_at: '2026-11-26T10:00:00',
      })
      .mockResolvedValueOnce({
        job_id: 'job-q',
        video_id: 'vid-1',
        status: 'cancelled',
        progress: 0,
        current_stage: 'cancelled',
        created_at: '2026-11-26T10:00:00',
        updated_at: '2026-11-26T10:00:01',
      })
    mockedProcessing.cancelTranscriptionJob.mockResolvedValue({
      status: 'cancelled',
      message: 'Cancelled',
      job_id: 'job-q',
      video_id: 'vid-1',
      current_stage: 'cancelled',
    })

    render(
      <VideoProcessingPipeline
        videoId="vid-1"
        transcript={null}
        onTranscriptReady={vi.fn()}
      />
    )

    fireEvent.click(screen.getByRole('button', { name: /start transcription/i }))

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /cancel queued job/i })).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /cancel queued job/i }))

    await waitFor(() => {
      expect(mockedProcessing.cancelTranscriptionJob).toHaveBeenCalledWith('job-q')
      expect(screen.getByText(/status: cancelled/i)).toBeInTheDocument()
    })
  })

  it('shows honest missing-endpoint state for moment detection when transcript exists and supports render batch retry', async () => {
    window.localStorage.setItem('clippora_render_job_vid-1', 'render-1')
    mockedProcessing.getRenderBatchStatus.mockResolvedValue({
      job_id: 'render-1',
      video_id: 'vid-1',
      status: 'partially_completed',
      total_clips: 2,
      completed_clips: 1,
      failed_clips: 1,
      progress_percentage: 100,
      current_stage: 'partially_completed',
      created_at: '2026-11-26T10:00:00',
      updated_at: '2026-11-26T10:00:10',
      status_url: '/api/render/batches/render-1',
    })
    mockedProcessing.getRenderBatchItems.mockResolvedValue([
      {
        item_id: 'item-1',
        job_id: 'render-1',
        video_id: 'vid-1',
        candidate_id: 'cand-1',
        item_index: 0,
        start_time: 0,
        end_time: 18,
        status: 'completed',
        current_stage: 'completed',
        created_at: '2026-11-26T10:00:00',
        updated_at: '2026-11-26T10:00:05',
      },
      {
        item_id: 'item-2',
        job_id: 'render-1',
        video_id: 'vid-1',
        candidate_id: 'cand-2',
        item_index: 1,
        start_time: 20,
        end_time: 38,
        status: 'failed',
        current_stage: 'failed',
        error_message: 'FFmpeg timed out',
        created_at: '2026-11-26T10:00:00',
        updated_at: '2026-11-26T10:00:10',
      },
    ])
    mockedProcessing.retryRenderBatch.mockResolvedValue({
      job_id: 'render-1',
      video_id: 'vid-1',
      status: 'queued',
      total_clips: 2,
      completed_clips: 1,
      failed_clips: 1,
      progress_percentage: 50,
      current_stage: 'queued',
      created_at: '2026-11-26T10:00:00',
      updated_at: '2026-11-26T10:00:11',
      status_url: '/api/render/batches/render-1',
    })

    render(
      <VideoProcessingPipeline
        videoId="vid-1"
        transcript={sampleTranscript}
        onTranscriptReady={vi.fn()}
      />
    )

    expect(
      screen.getByText(/backend http endpoint for moment detection is not yet exposed/i)
    ).toBeInTheDocument()

    await waitFor(() => {
      expect(screen.getByText(/batch partially completed/i)).toBeInTheDocument()
      expect(screen.getByText(/ffmpeg timed out/i)).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /retry failed clips/i }))
    await waitFor(() => {
      expect(mockedProcessing.retryRenderBatch).toHaveBeenCalledWith('render-1')
    })
  })
})
