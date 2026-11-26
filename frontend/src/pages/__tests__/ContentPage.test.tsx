import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../services/apiClient'
import { contentService } from '../../services/contentService'
import { processingService } from '../../services/processingService'
import type { FullClipContentBundle } from '../../types/api'
import ContentPage from '../ContentPage'

vi.mock('../../services/contentService', () => ({
  contentService: {
    generateClipContent: vi.fn(),
    listClipContent: vi.fn(),
    getContentBundle: vi.fn(),
    updateContentSelection: vi.fn(),
    deleteContentVersion: vi.fn(),
  },
}))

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
    getBatchExportDownloadUrl: vi.fn(),
    downloadBatchExportZip: vi.fn(),
  },
}))

const mockedContent = vi.mocked(contentService)
const mockedProcessing = vi.mocked(processingService)

const sampleBundle: FullClipContentBundle = {
  content: {
    content_id: 'cnt-1',
    video_id: 'vid-1',
    clip_id: 'clip-1',
    version_number: 1,
    target_platform: 'youtube_shorts',
    language: 'en',
    generation_method: 'deterministic_template',
    status: 'completed',
    title: 'How Local Caching Works',
    title_variations: [
      {
        variation_id: 't1',
        title: 'How Local Caching Works',
        style: 'educational',
        is_ai_generated: true,
        label: 'AI-generated title',
      },
      {
        variation_id: 't2',
        title: 'Why Local Caching Matters',
        style: 'curiosity',
        is_ai_generated: true,
        label: 'AI-generated title',
      },
    ],
    hook: 'We cut latency in half.',
    is_hook_spoken: true,
    hook_variations: [
      {
        variation_id: 'h1',
        text: 'We cut latency in half.',
        hook_type: 'spoken',
        is_spoken: true,
        is_ai_generated: false,
        label: 'Spoken hook from transcript',
        source_start_time: 1,
        source_end_time: 5,
      },
      {
        variation_id: 'h2',
        text: 'Here is the caching breakdown.',
        hook_type: 'editorial',
        is_spoken: false,
        is_ai_generated: true,
        label: 'AI-generated editorial hook (not spoken)',
      },
    ],
    caption: 'Quick breakdown of local caching.',
    caption_variations: [
      {
        variation_id: 'c1',
        caption: 'Quick breakdown of local caching.',
        style: 'informative_educational',
        is_ai_generated: true,
        label: 'AI-generated caption',
      },
    ],
    description: 'A short walkthrough of local caching.',
    description_variations: [
      {
        variation_id: 'd1',
        description: 'A short walkthrough of local caching.',
        style: 'standard',
        is_ai_generated: true,
        label: 'AI-generated description',
      },
    ],
    hashtags: ['#LocalCaching', '#ShortClip'],
    hashtag_items: [],
    created_at: '2026-11-26T10:00:00',
    updated_at: '2026-11-26T10:00:00',
  },
  packages: [
    {
      clip_id: 'clip-1',
      video_id: 'vid-1',
      source_content_id: 'cnt-1',
      source_content_version: 1,
      package_version: 1,
      target_platform: 'youtube_shorts',
      selected_title: 'How Local Caching Works',
      selected_hook: 'We cut latency in half.',
      formatted_caption: 'Quick breakdown of local caching.',
      formatted_description: 'A short walkthrough of local caching.',
      hashtags: ['#LocalCaching', '#ShortClip'],
      combined_text: 'How Local Caching Works\n\nA short walkthrough of local caching.\n\n#LocalCaching #ShortClip',
      validation: { is_valid: true, errors: [], warnings: [] },
      created_at: '2026-11-26T10:00:00',
    },
  ],
  warnings: [],
}

function renderContentPage(initialUrl = '/app/content') {
  return render(
    <MemoryRouter initialEntries={[initialUrl]}>
      <Routes>
        <Route path="/app/content" element={<ContentPage />} />
      </Routes>
    </MemoryRouter>
  )
}

describe('ContentPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    window.localStorage.clear()
    Object.assign(navigator, {
      clipboard: { writeText: vi.fn().mockResolvedValue(undefined) },
    })
  })

  it('loads clip from batch, generates content, distinguishes spoken vs editorial hooks, updates selection, and copies package', async () => {
    window.localStorage.setItem('clippora_render_job_vid-1', 'batch-1')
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
        extracted_clip_id: 'clip-1',
        final_output_filename: 'clip_1.mp4',
        final_duration_seconds: 18,
        created_at: '2026-11-26T10:00:00',
        updated_at: '2026-11-26T10:00:05',
      },
    ])
    mockedContent.listClipContent
      .mockResolvedValueOnce([])
      .mockResolvedValueOnce([sampleBundle])
    mockedContent.generateClipContent.mockResolvedValue({
      clip_id: 'clip-1',
      video_id: 'vid-1',
      results: [sampleBundle],
    })
    mockedContent.updateContentSelection.mockResolvedValue({
      ...sampleBundle,
      content: { ...sampleBundle.content, title: 'Why Local Caching Matters' },
    })

    renderContentPage()

    await waitFor(() => {
      expect(screen.getByText('clip_1.mp4')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /generate content/i }))

    await waitFor(() => {
      expect(mockedContent.generateClipContent).toHaveBeenCalledWith('clip-1', {
        platforms: ['youtube_shorts'],
        language: 'en',
        variation_count: 3,
      })
      expect(screen.getByText(/spoken hook \(verbatim transcript\)/i)).toBeInTheDocument()
      expect(screen.getByText(/ai-generated editorial hook \(not spoken\)/i)).toBeInTheDocument()
    })

    // Select second title variation
    fireEvent.click(screen.getAllByRole('button', { name: /^select$/i })[0])
    await waitFor(() => {
      expect(mockedContent.updateContentSelection).toHaveBeenCalledWith('cnt-1', {
        title_variation_id: 't2',
      })
    })

    // Copy full package
    fireEvent.click(screen.getByRole('button', { name: /copy full package/i }))
    await waitFor(() => {
      expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
        sampleBundle.packages[0].combined_text
      )
    })
  })

  it('displays API errors and supports deleting a content version', async () => {
    mockedContent.listClipContent
      .mockResolvedValueOnce([sampleBundle])
      .mockResolvedValueOnce([])
    mockedContent.deleteContentVersion.mockResolvedValue({
      status: 'deleted',
      content_id: 'cnt-1',
      message: 'Deleted',
    })

    renderContentPage('/app/content?clipId=clip-1')

    await waitFor(() => {
      expect(screen.getByText('How Local Caching Works')).toBeInTheDocument()
    })

    // Switch platform triggers API fetch; simulate error then delete
    mockedContent.generateClipContent.mockRejectedValueOnce(
      new ApiError('Transcript not found', { status: 404 })
    )
    fireEvent.click(screen.getByRole('button', { name: /generate content/i }))
    await waitFor(() => {
      expect(screen.getByText(/transcript not found/i)).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /delete version/i }))
    await waitFor(() => {
      expect(mockedContent.deleteContentVersion).toHaveBeenCalledWith('cnt-1')
    })
  })
})
