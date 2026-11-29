import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../services/apiClient'
import { videoService } from '../../services/videoService'
import DashboardPage from '../DashboardPage'
import UploadPage from '../UploadPage'

vi.mock('../../services/videoService', () => ({
  videoService: {
    listVideos: vi.fn(),
    uploadVideo: vi.fn(),
    ingestYouTube: vi.fn(),
    getYouTubeIngestionJob: vi.fn(),
    retryYouTubeIngestionJob: vi.fn(),
    cancelYouTubeIngestionJob: vi.fn(),
    resolveThumbnailUrl: vi.fn((url: string | null | undefined) =>
      url ? `http://127.0.0.1:8000${url}` : null
    ),
  },
}))

const mockedVideoService = vi.mocked(videoService)

function renderUploadPage() {
  return render(
    <MemoryRouter initialEntries={['/app/upload']}>
      <Routes>
        <Route path="/app/upload" element={<UploadPage />} />
        <Route path="/app/videos" element={<div>Video Library Route</div>} />
        <Route path="/app/dashboard" element={<DashboardPage />} />
      </Routes>
    </MemoryRouter>
  )
}

function makeFile(name: string, size: number, type = 'video/mp4'): File {
  const file = new File(['x'], name, { type })
  Object.defineProperty(file, 'size', { value: size })
  return file
}

describe('UploadPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockedVideoService.listVideos.mockResolvedValue({
      items: [],
      total_count: 0,
      page: 1,
      limit: 5,
      total_pages: 0,
    })
  })

  it('rejects invalid file extensions and empty files on selection', () => {
    renderUploadPage()
    const fileInput = screen.getByLabelText(/choose mp4 video file/i)

    fireEvent.change(fileInput, {
      target: { files: [makeFile('clip.mov', 1024, 'video/quicktime')] },
    })
    expect(screen.getByText(/only mp4 videos \(\.mp4\) are allowed/i)).toBeInTheDocument()

    fireEvent.change(fileInput, {
      target: { files: [makeFile('empty.mp4', 0, 'video/mp4')] },
    })
    expect(screen.getByText(/selected file is empty \(0 bytes\)/i)).toBeInTheDocument()
  })

  it('rejects files exceeding 2048 MB', () => {
    renderUploadPage()
    const fileInput = screen.getByLabelText(/choose mp4 video file/i)
    const oversized = 2048 * 1024 * 1024 + 1

    fireEvent.change(fileInput, {
      target: { files: [makeFile('huge.mp4', oversized, 'video/mp4')] },
    })
    expect(screen.getByText(/exceeds the maximum allowed limit/i)).toBeInTheDocument()
  })

  it('tracks upload progress without showing 100% before confirmation, prevents duplicate submits, and refreshes library', async () => {
    let resolveUpload!: (val: Awaited<ReturnType<typeof videoService.uploadVideo>>) => void
    mockedVideoService.uploadVideo.mockImplementation((_file, options) => {
      options?.onProgress?.({
        loaded: 50,
        total: 100,
        percentage: 50,
        isAwaitingServer: false,
      })
      return new Promise((resolve) => {
        resolveUpload = resolve
      })
    })

    renderUploadPage()
    const fileInput = screen.getByLabelText(/choose mp4 video file/i)
    fireEvent.change(fileInput, {
      target: { files: [makeFile('demo.mp4', 2048, 'video/mp4')] },
    })

    const startBtn = screen.getByRole('button', { name: /start upload/i })
    fireEvent.click(startBtn)

    await waitFor(() => {
      expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '50')
    })
    // Start button replaced by Cancel while uploading (prevents duplicate submission)
    expect(screen.queryByRole('button', { name: /start upload/i })).not.toBeInTheDocument()
    expect(mockedVideoService.uploadVideo).toHaveBeenCalledTimes(1)

    resolveUpload({
      status: 'success',
      video_id: 'vid-123',
      original_filename: 'demo.mp4',
      file_size: 2048,
      mime_type: 'video/mp4',
      processing_status: 'UPLOADED',
      metadata_status: 'COMPLETED',
      thumbnail_status: 'COMPLETED',
      thumbnail_url: '/api/videos/vid-123/thumbnail',
    })

    await waitFor(() => {
      expect(screen.getByText(/video uploaded and ingested/i)).toBeInTheDocument()
      expect(screen.getAllByText(/vid-123/i).length).toBeGreaterThanOrEqual(1)
    })
    expect(mockedVideoService.listVideos).toHaveBeenCalledWith({ page: 1, limit: 5 })
  })

  it('handles upload failure and allows retry', async () => {
    mockedVideoService.uploadVideo
      .mockRejectedValueOnce(new ApiError('Backend validation failed', { status: 400 }))
      .mockResolvedValueOnce({
        status: 'success',
        video_id: 'vid-retry',
        original_filename: 'retry.mp4',
        file_size: 2048,
        mime_type: 'video/mp4',
        processing_status: 'UPLOADED',
        metadata_status: 'COMPLETED',
        thumbnail_status: 'COMPLETED',
        thumbnail_url: null,
      })

    renderUploadPage()
    const fileInput = screen.getByLabelText(/choose mp4 video file/i)
    fireEvent.change(fileInput, {
      target: { files: [makeFile('retry.mp4', 2048, 'video/mp4')] },
    })

    fireEvent.click(screen.getByRole('button', { name: /start upload/i }))

    await waitFor(() => {
      expect(screen.getByText(/backend validation failed/i)).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /^retry$/i }))

    await waitFor(() => {
      expect(screen.getAllByText(/vid-retry/i).length).toBeGreaterThanOrEqual(1)
    })
  })

  it('validates YouTube URL and rights confirmation before submission, and handles success & network errors', async () => {
    renderUploadPage()

    const urlInput = screen.getByLabelText(/youtube video url/i)
    const submitBtn = screen.getByRole('button', { name: /ingest youtube video/i })

    fireEvent.change(urlInput, { target: { value: 'https://example.com/video' } })
    fireEvent.click(submitBtn)
    expect(screen.getByText(/only youtube\.com and youtu\.be urls are accepted/i)).toBeInTheDocument()

    fireEvent.change(urlInput, {
      target: { value: 'https://www.youtube.com/watch?v=dQw4w9WgXcQ' },
    })
    fireEvent.click(submitBtn)
    expect(screen.getByText(/necessary rights or permission/i)).toBeInTheDocument()

    const checkbox = screen.getByRole('checkbox')
    fireEvent.click(checkbox)

    mockedVideoService.ingestYouTube.mockRejectedValueOnce(
      new ApiError('Network request failed', { isNetworkError: true })
    )
    fireEvent.click(submitBtn)

    await waitFor(() => {
      expect(screen.getByText(/network request failed/i)).toBeInTheDocument()
    })

    mockedVideoService.ingestYouTube.mockResolvedValueOnce({
      job_id: 'youtube-job-999',
      status: 'INGESTED',
      video_id: 'yt-999',
      created_at: '2026-11-27T10:00:00',
      updated_at: '2026-11-27T10:01:00',
    })
    fireEvent.click(submitBtn)

    await waitFor(() => {
      expect(screen.getByText(/youtube video ingested/i)).toBeInTheDocument()
      expect(screen.getAllByText(/yt-999/i).length).toBeGreaterThanOrEqual(1)
    })
  })

  it('shows the downloader failure reason and retries the persisted job', async () => {
    renderUploadPage()
    fireEvent.change(screen.getByLabelText(/youtube video url/i), {
      target: { value: 'https://www.youtube.com/watch?v=dQw4w9WgXcQ' },
    })
    fireEvent.click(screen.getByRole('checkbox'))
    mockedVideoService.ingestYouTube.mockResolvedValue({
      job_id: 'youtube-job-failed',
      status: 'QUEUED',
      created_at: '2026-11-27T10:00:00',
      updated_at: '2026-11-27T10:00:00',
    })
    mockedVideoService.getYouTubeIngestionJob.mockResolvedValue({
      job_id: 'youtube-job-failed',
      status: 'FAILED',
      error_message: 'Video is unavailable.',
      created_at: '2026-11-27T10:00:00',
      updated_at: '2026-11-27T10:01:00',
    })
    mockedVideoService.retryYouTubeIngestionJob.mockResolvedValue({
      job_id: 'youtube-job-failed',
      status: 'QUEUED',
      status_message: 'Preparing YouTube video.',
      created_at: '2026-11-27T10:00:00',
      updated_at: '2026-11-27T10:02:00',
    })

    fireEvent.click(screen.getByRole('button', { name: /ingest youtube video/i }))

    await waitFor(() => {
      expect(screen.getAllByText(/video is unavailable/i).length).toBeGreaterThan(0)
      expect(screen.getByRole('button', { name: /^retry$/i })).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /^retry$/i }))
    await waitFor(() => {
      expect(mockedVideoService.retryYouTubeIngestionJob).toHaveBeenCalledWith(
        'youtube-job-failed'
      )
    })
  })

  it('renders DashboardPage without regression', async () => {
    render(
      <MemoryRouter initialEntries={['/app/dashboard']}>
        <Routes>
          <Route path="/app/dashboard" element={<DashboardPage />} />
        </Routes>
      </MemoryRouter>
    )

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /dashboard/i })).toBeInTheDocument()
    })
  })
})
