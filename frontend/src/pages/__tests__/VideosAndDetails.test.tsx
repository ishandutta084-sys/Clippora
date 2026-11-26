import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../services/apiClient'
import { videoService } from '../../services/videoService'
import VideoDetailsPage from '../VideoDetailsPage'
import VideosPage from '../VideosPage'

vi.mock('../../services/videoService', () => ({
  videoService: {
    listVideos: vi.fn(),
    getStorageSummary: vi.fn(),
    getVideoDetails: vi.fn(),
    getVideoTranscript: vi.fn(),
    deleteVideo: vi.fn(),
    uploadVideo: vi.fn(),
    ingestYouTube: vi.fn(),
    resolveThumbnailUrl: vi.fn((url: string | null | undefined) =>
      url ? `http://127.0.0.1:8000${url}` : null
    ),
  },
}))

const mockedVideoService = vi.mocked(videoService)

const sampleVideo = {
  video_id: 'v-1',
  original_filename: 'podcast_ep1.mp4',
  file_size: 2048000,
  mime_type: 'video/mp4',
  upload_status: 'UPLOADED',
  created_at: '2026-11-26T10:00:00',
  duration_seconds: 125,
  width: 1920,
  height: 1080,
  frame_rate: 30,
  video_codec: 'h264',
  audio_codec: 'aac',
  metadata_status: 'COMPLETED',
  thumbnail_status: 'COMPLETED',
  thumbnail_url: '/api/videos/v-1/thumbnail',
}

function renderLibrary(initialUrl = '/app/videos') {
  return render(
    <MemoryRouter initialEntries={[initialUrl]}>
      <Routes>
        <Route path="/app/videos" element={<VideosPage />} />
        <Route path="/app/videos/:videoId" element={<VideoDetailsPage />} />
      </Routes>
    </MemoryRouter>
  )
}

describe('VideosPage and VideoDetailsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockedVideoService.getStorageSummary.mockResolvedValue({
      total_videos_db: 1,
      total_video_files: 1,
      total_thumbnail_files: 1,
      total_video_bytes: 2048000,
      total_thumbnail_bytes: 12000,
      total_storage_bytes: 2060000,
      human_readable_total: '2.0 MB',
      human_readable_video: '2.0 MB',
      human_readable_thumbnail: '11.7 KB',
    })
    mockedVideoService.listVideos.mockResolvedValue({
      items: [sampleVideo],
      total_count: 1,
      page: 1,
      limit: 20,
      total_pages: 1,
    })
  })

  it('loads videos, storage summary, thumbnail, search, filters, and pagination', async () => {
    mockedVideoService.listVideos.mockResolvedValueOnce({
      items: [sampleVideo],
      total_count: 25,
      page: 1,
      limit: 20,
      total_pages: 2,
    })

    renderLibrary()

    await waitFor(() => {
      expect(screen.getByText('podcast_ep1.mp4')).toBeInTheDocument()
      expect(screen.getAllByText('2.0 MB').length).toBeGreaterThanOrEqual(1)
      expect(screen.getAllByText('Page 1 of 2').length).toBeGreaterThanOrEqual(1)
    })

    const thumb = screen.getByAltText(/thumbnail for podcast_ep1\.mp4/i)
    expect(thumb).toHaveAttribute('src', 'http://127.0.0.1:8000/api/videos/v-1/thumbnail')

    // Search triggers backend query
    const searchInput = screen.getByLabelText(/search videos by filename/i)
    fireEvent.change(searchInput, { target: { value: 'podcast' } })
    fireEvent.click(screen.getByRole('button', { name: /^search$/i }))

    await waitFor(() => {
      expect(mockedVideoService.listVideos).toHaveBeenLastCalledWith(
        expect.objectContaining({ page: 1, search: 'podcast' }),
        expect.anything()
      )
    })

    // Status filter triggers backend query
    fireEvent.change(screen.getByLabelText(/filter by processing status/i), {
      target: { value: 'READY' },
    })

    await waitFor(() => {
      expect(mockedVideoService.listVideos).toHaveBeenLastCalledWith(
        expect.objectContaining({ page: 1, status: 'READY' }),
        expect.anything()
      )
    })
  })

  it('handles empty library, no search results, and API error with retry', async () => {
    mockedVideoService.listVideos
      .mockRejectedValueOnce(new ApiError('Backend unavailable', { isNetworkError: true }))
      .mockResolvedValueOnce({
        items: [],
        total_count: 0,
        page: 1,
        limit: 20,
        total_pages: 0,
      })

    renderLibrary()

    await waitFor(() => {
      expect(screen.getByText(/backend unavailable/i)).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /retry/i }))

    await waitFor(() => {
      expect(screen.getByText(/your video library is empty/i)).toBeInTheDocument()
    })
  })

  it('handles delete confirmation, failed deletion preserving page, and successful deletion refresh', async () => {
    mockedVideoService.deleteVideo
      .mockRejectedValueOnce(new ApiError('Delete failed on server', { status: 500 }))
      .mockResolvedValueOnce({
        status: 'SUCCESS',
        message: 'Deleted',
        video_id: 'v-1',
        deleted_video_file: true,
        deleted_thumbnail_file: true,
      })

    renderLibrary()

    await waitFor(() => {
      expect(screen.getByText('podcast_ep1.mp4')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /delete podcast_ep1\.mp4/i }))
    expect(screen.getByRole('dialog')).toBeInTheDocument()

    // Failed delete preserves dialog and shows error
    fireEvent.click(screen.getByRole('button', { name: /confirm delete/i }))
    await waitFor(() => {
      expect(screen.getByText(/delete failed on server/i)).toBeInTheDocument()
    })
    expect(screen.getByRole('dialog')).toBeInTheDocument()

    // Retry delete succeeds and refreshes library
    fireEvent.click(screen.getByRole('button', { name: /confirm delete/i }))
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
    expect(mockedVideoService.listVideos).toHaveBeenCalledTimes(2)
  })

  it('loads VideoDetailsPage and displays metadata and transcription status', async () => {
    mockedVideoService.getVideoDetails.mockResolvedValue({
      video_id: 'v-1',
      original_filename: 'podcast_ep1.mp4',
      file_size: 2048000,
      mime_type: 'video/mp4',
      upload_status: 'UPLOADED',
      created_at: '2026-11-26T10:00:00',
      metadata_status: 'COMPLETED',
      metadata: {
        duration_seconds: 125,
        width: 1920,
        height: 1080,
        frame_rate: 30,
        video_codec: 'h264',
        audio_codec: 'aac',
      },
      thumbnail_status: 'PENDING',
      thumbnail_url: null,
    })
    mockedVideoService.getVideoTranscript.mockRejectedValue(
      new ApiError('Not found', { status: 404 })
    )

    renderLibrary('/app/videos/v-1')

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'podcast_ep1.mp4' })).toBeInTheDocument()
      expect(screen.getByText('Not transcribed')).toBeInTheDocument()
      expect(screen.getByText('1920 × 1080')).toBeInTheDocument()
      expect(screen.getByLabelText(/no thumbnail available/i)).toBeInTheDocument()
    })
  })
})
