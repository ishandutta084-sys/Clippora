import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { videoService } from '../../services/videoService'
import Home from '../Home'

vi.mock('../../services/videoService', () => ({
  videoService: {
    listVideos: vi.fn(),
    getStorageSummary: vi.fn(),
    getVideoDetails: vi.fn(),
    getVideoTranscript: vi.fn(),
    deleteVideo: vi.fn(),
    uploadVideo: vi.fn(),
    ingestYouTube: vi.fn(),
    resolveThumbnailUrl: vi.fn(() => null),
  },
}))

const mockedVideoService = vi.mocked(videoService)

describe('Root Page Unified Integration (Home + ClipporaStudioSection)', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockedVideoService.listVideos.mockResolvedValue({
      items: [],
      total_count: 0,
      page: 1,
      limit: 20,
      total_pages: 0,
    })
    mockedVideoService.getStorageSummary.mockResolvedValue({
      total_videos_db: 0,
      total_video_files: 0,
      total_thumbnail_files: 0,
      total_video_bytes: 0,
      total_thumbnail_bytes: 0,
      total_storage_bytes: 0,
      human_readable_total: '0 B',
      human_readable_video: '0 B',
      human_readable_thumbnail: '0 B',
    })
  })

  it('preserves landing page sections and embeds #clippora-studio with working tab navigation', async () => {
    render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<Home />} />
        </Routes>
      </MemoryRouter>
    )

    // Landing page preserved
    expect(screen.getByRole('heading', { level: 1 })).toBeInTheDocument()

    // Studio embedded
    expect(screen.getByRole('heading', { name: /clippora studio/i })).toBeInTheDocument()
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /upload your video/i })).toBeInTheDocument()
    })

    // Switch to My Videos tab
    fireEvent.click(screen.getAllByRole('button', { name: /^my videos$/i })[0])
    await waitFor(() => {
      expect(screen.getByText(/your video library is empty/i)).toBeInTheDocument()
    })

    // Switch to Clips & Exports tab
    fireEvent.click(screen.getByRole('button', { name: /clips & exports/i }))
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /generated clips & exports/i })).toBeInTheDocument()
    })

    // Switch to AI Content tab
    fireEvent.click(screen.getByRole('button', { name: /ai content/i }))
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /ai social content workspace/i })).toBeInTheDocument()
    })
  })
})
