import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { clippingService } from '../../services/clippingService'
import { videoService } from '../../services/videoService'
import type { ClippingJobResponse } from '../../types/api'
import { Navbar } from '../../components/layout/Navbar'
import Home from '../Home'

vi.mock('../../services/clippingService', () => ({
  clippingService: {
    startClippingJob: vi.fn(),
    startYouTubeClippingJob: vi.fn(),
    getClippingJob: vi.fn(),
    retryClippingJob: vi.fn(),
    resolveMediaUrl: vi.fn((url: string | null | undefined) =>
      url ? `http://127.0.0.1:8000${url}` : null
    ),
  },
}))

vi.mock('../../services/videoService', () => ({
  videoService: {
    getYouTubeIngestionJob: vi.fn(),
    retryYouTubeIngestionJob: vi.fn(),
    cancelYouTubeIngestionJob: vi.fn(),
  },
}))

const mockedClipping = vi.mocked(clippingService)
const mockedVideo = vi.mocked(videoService)

const completedJob: ClippingJobResponse = {
  job_id: 'clip-job-1',
  video_id: 'vid-1',
  render_job_id: 'render-1',
  status: 'completed',
  current_stage: 'completed',
  progress_percentage: 100,
  requested_clip_count: 30,
  found_clip_count: 1,
  status_message: 'Only 1 suitable moments were found out of 30 requested.',
  created_at: '2026-11-27T10:00:00',
  updated_at: '2026-11-27T10:01:00',
  clips: [
    {
      item_id: 'item-1',
      clip_id: 'c-1',
      burned_clip_id: 'b-1',
      candidate_id: 'cand-1',
      item_index: 0,
      start_time: 0,
      end_time: 18,
      duration_seconds: 18,
      file_size: 420000,
      output_filename: 'burned_clip_1.mp4',
      source_filename: 'talk.mp4',
      subtitles_burned: true,
      status: 'completed',
      stream_url: '/api/clips/item-1/stream',
      download_url: '/api/clips/item-1/download',
      thumbnail_url: '/api/videos/vid-1/thumbnail',
    },
  ],
}

describe('Root Page Unified One-Click Clippora Studio', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    window.localStorage.clear()
  })

  it('preserves landing page, validates file, starts unified job, and displays finished subtitled clips', async () => {
    mockedClipping.startClippingJob.mockResolvedValue({
      ...completedJob,
      status: 'queued',
      current_stage: 'queued',
      progress_percentage: 0,
      clips: [],
    })
    mockedClipping.getClippingJob.mockResolvedValue(completedJob)

    render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<Home />} />
        </Routes>
      </MemoryRouter>
    )

    // Landing page preserved
    expect(screen.getByRole('heading', { level: 1 })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /clippora studio/i })).toBeInTheDocument()

    // No engineering buttons exposed
    expect(screen.queryByRole('button', { name: /detect moments/i })).not.toBeInTheDocument()

    const fileInput = screen.getByLabelText(/attach mp4 video file/i)

    // Invalid file rejected
    const badFile = new File(['x'], 'bad.mov', { type: 'video/quicktime' })
    fireEvent.change(fileInput, { target: { files: [badFile] } })
    expect(screen.getByText(/only mp4 videos \(\.mp4\) are allowed/i)).toBeInTheDocument()

    // Valid file + choose 30 clips + Start Clipping
    const goodFile = new File(['ftyp'], 'talk.mp4', { type: 'video/mp4' })
    Object.defineProperty(goodFile, 'size', { value: 2048 })
    fireEvent.change(fileInput, { target: { files: [goodFile] } })
    fireEvent.click(screen.getByRole('button', { name: /30 clips/i }))
    const startButtons = screen.getAllByRole('button', { name: /start clipping/i })
    fireEvent.click(startButtons[startButtons.length - 1])

    await waitFor(() => {
      expect(mockedClipping.startClippingJob).toHaveBeenCalledWith(
        goodFile,
        30,
        expect.anything()
      )
      expect(screen.getByText(/only 1 suitable moments were found/i)).toBeInTheDocument()
      expect(screen.getByText(/subtitled/i)).toBeInTheDocument()
      expect(screen.getByRole('link', { name: /download mp4/i })).toHaveAttribute(
        'href',
        'http://127.0.0.1:8000/api/clips/item-1/download'
      )
    })
  })

  it('places the functional Studio after the Hero and removes the decorative showcase', () => {
    const { container } = render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<Home />} />
        </Routes>
      </MemoryRouter>
    )

    const sectionIds = Array.from(container.querySelectorAll('main > section')).map(
      (section) => section.id
    )

    expect(sectionIds).toEqual([
      '',
      'clippora-studio',
      'features',
      'how-it-works',
      'faq',
      '',
    ])
    expect(screen.queryByText(/the clippora difference/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/source master video/i)).not.toBeInTheDocument()
  })

  it('routes landing navigation from other routes to the root section targets', async () => {
    const originalDescriptor = Object.getOwnPropertyDescriptor(
      HTMLElement.prototype,
      'scrollIntoView'
    )
    const scrolledSectionIds: string[] = []
    Object.defineProperty(HTMLElement.prototype, 'scrollIntoView', {
      configurable: true,
      value: function (this: HTMLElement) {
        scrolledSectionIds.push(this.id)
      },
    })

    try {
      render(
        <MemoryRouter initialEntries={['/app/videos']}>
          <Routes>
            <Route path="/app/videos" element={<Navbar />} />
            <Route path="/" element={<Home />} />
          </Routes>
        </MemoryRouter>
      )

      const nav = within(screen.getByRole('navigation', { name: 'Main Navigation' }))
      expect(nav.getByRole('link', { name: 'Product' })).toHaveAttribute(
        'href',
        '/#clippora-studio'
      )
      expect(nav.getByRole('link', { name: 'Features' })).toHaveAttribute(
        'href',
        '/#features'
      )
      expect(nav.getByRole('link', { name: 'How It Works' })).toHaveAttribute(
        'href',
        '/#how-it-works'
      )
      expect(nav.getByRole('link', { name: 'FAQ' })).toHaveAttribute('href', '/#faq')

      fireEvent.click(nav.getByRole('link', { name: 'Product' }))

      await waitFor(() => {
        expect(screen.getByRole('heading', { name: /clippora studio/i })).toBeInTheDocument()
        expect(scrolledSectionIds).toContain('clippora-studio')
      })

      fireEvent.click(screen.getByRole('button', { name: /get started/i }))
      fireEvent.click(screen.getAllByRole('button', { name: /start clipping/i })[0])
      fireEvent.click(screen.getByRole('link', { name: /open clippora studio/i }))

      await waitFor(() => {
        expect(scrolledSectionIds.filter((id) => id === 'clippora-studio')).toHaveLength(4)
      })

      fireEvent.click(
        within(screen.getByRole('navigation', { name: 'Main Navigation' })).getByRole(
          'link',
          { name: 'Features' }
        )
      )
      fireEvent.click(
        within(screen.getByRole('navigation', { name: 'Main Navigation' })).getByRole(
          'link',
          { name: 'How It Works' }
        )
      )
      fireEvent.click(
        within(screen.getByRole('navigation', { name: 'Main Navigation' })).getByRole(
          'link',
          { name: 'FAQ' }
        )
      )

      await waitFor(() => {
        expect(scrolledSectionIds).toEqual(
          expect.arrayContaining(['features', 'how-it-works', 'faq'])
        )
      })
    } finally {
      if (originalDescriptor) {
        Object.defineProperty(HTMLElement.prototype, 'scrollIntoView', originalDescriptor)
      } else {
        Reflect.deleteProperty(HTMLElement.prototype, 'scrollIntoView')
      }
    }
  })

  it('restores persisted job results after browser refresh', async () => {
    window.localStorage.setItem('clippora_active_clipping_job', 'clip-job-1')
    mockedClipping.getClippingJob.mockResolvedValue(completedJob)

    render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<Home />} />
        </Routes>
      </MemoryRouter>
    )

    await waitFor(() => {
      expect(mockedClipping.getClippingJob).toHaveBeenCalledWith(
        'clip-job-1',
        expect.anything()
      )
      expect(screen.getByText('talk.mp4')).toBeInTheDocument()
    })
  })

  it('restores YouTube download progress after browser refresh', async () => {
    window.localStorage.setItem(
      'clippora_active_youtube_ingestion_job',
      'youtube-ingestion-1'
    )
    mockedVideo.getYouTubeIngestionJob.mockResolvedValue({
      job_id: 'youtube-ingestion-1',
      status: 'DOWNLOADING',
      status_message: 'Downloading YouTube video.',
      downloaded_bytes: 50,
      total_bytes: 100,
      progress_percentage: 50,
      video_id: null,
      created_at: '2026-11-27T10:00:00',
      updated_at: '2026-11-27T10:00:30',
    })

    render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<Home />} />
        </Routes>
      </MemoryRouter>
    )

    await waitFor(() => {
      expect(mockedVideo.getYouTubeIngestionJob).toHaveBeenCalledWith(
        'youtube-ingestion-1',
        expect.anything()
      )
      expect(
        screen.getAllByText('Downloading YouTube video.').length
      ).toBeGreaterThan(0)
      expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '50')
    })
  })

  it('supports YouTube URL mode with validation and starts unified YouTube clipping job', async () => {
    mockedClipping.startYouTubeClippingJob.mockResolvedValue({
      job_id: 'youtube-ingestion-1',
      status: 'QUEUED',
      status_message: 'Preparing YouTube video.',
      requested_clip_count: 10,
      video_id: null,
      clipping_job_id: null,
      created_at: '2026-11-27T10:00:00',
      updated_at: '2026-11-27T10:00:00',
    })
    mockedVideo.getYouTubeIngestionJob.mockResolvedValue({
      job_id: 'youtube-ingestion-1',
      status: 'INGESTED',
      status_message: 'Starting clipping.',
      requested_clip_count: 10,
      video_id: 'vid-1',
      clipping_job_id: 'clip-job-1',
      created_at: '2026-11-27T10:00:00',
      updated_at: '2026-11-27T10:01:00',
    })
    mockedClipping.getClippingJob.mockResolvedValue(completedJob)

    render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<Home />} />
        </Routes>
      </MemoryRouter>
    )

    fireEvent.click(screen.getByRole('button', { name: /youtube url/i }))

    const urlInput = screen.getByLabelText(/youtube video url/i)
    fireEvent.change(urlInput, {
      target: { value: 'https://www.youtube.com/watch?v=dQw4w9WgXcQ' },
    })

    const startButtons = screen.getAllByRole('button', { name: /start clipping/i })
    fireEvent.click(startButtons[startButtons.length - 1])
    expect(screen.getByText(/own or have permission to process/i)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('checkbox'))
    fireEvent.click(startButtons[startButtons.length - 1])

    await waitFor(() => {
      expect(mockedClipping.startYouTubeClippingJob).toHaveBeenCalledWith(
        {
          url: 'https://www.youtube.com/watch?v=dQw4w9WgXcQ',
          confirm_rights: true,
          requested_clip_count: 10,
        },
        expect.anything()
      )
      expect(mockedVideo.getYouTubeIngestionJob).toHaveBeenCalledWith(
        'youtube-ingestion-1',
        expect.anything()
      )
      expect(screen.getByText('talk.mp4')).toBeInTheDocument()
    })
  })
})
