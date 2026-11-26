import { apiClient, ApiError, buildApiUrl } from './apiClient'
import type {
  ApiRequestOptions,
  BatchExportResponse,
  BatchRenderRequest,
  JobCancelResponse,
  JobStatusResponse,
  JobSubmissionResponse,
  RenderJobItemResponse,
  RenderJobResponse,
} from '../types/api'

export const processingService = {
  startTranscription(
    videoId: string,
    language?: string | null,
    options?: ApiRequestOptions
  ): Promise<JobSubmissionResponse> {
    const trimmed = language?.trim()
    return apiClient.post<JobSubmissionResponse>(
      `/api/videos/${encodeURIComponent(videoId)}/transcribe`,
      trimmed ? { language: trimmed } : {},
      options
    )
  },

  getTranscriptionJob(
    jobId: string,
    options?: ApiRequestOptions
  ): Promise<JobStatusResponse> {
    return apiClient.get<JobStatusResponse>(
      `/api/jobs/${encodeURIComponent(jobId)}`,
      options
    )
  },

  cancelTranscriptionJob(
    jobId: string,
    options?: ApiRequestOptions
  ): Promise<JobCancelResponse> {
    return apiClient.post<JobCancelResponse>(
      `/api/jobs/${encodeURIComponent(jobId)}/cancel`,
      undefined,
      options
    )
  },

  createBatchRender(
    payload: BatchRenderRequest,
    options?: ApiRequestOptions
  ): Promise<RenderJobResponse> {
    return apiClient.post<RenderJobResponse>('/api/render/batches', payload, options)
  },

  getRenderBatchStatus(
    jobId: string,
    options?: ApiRequestOptions
  ): Promise<RenderJobResponse> {
    return apiClient.get<RenderJobResponse>(
      `/api/render/batches/${encodeURIComponent(jobId)}`,
      options
    )
  },

  getRenderBatchItems(
    jobId: string,
    options?: ApiRequestOptions
  ): Promise<RenderJobItemResponse[]> {
    return apiClient.get<RenderJobItemResponse[]>(
      `/api/render/batches/${encodeURIComponent(jobId)}/items`,
      options
    )
  },

  cancelRenderBatch(
    jobId: string,
    options?: ApiRequestOptions
  ): Promise<RenderJobResponse> {
    return apiClient.post<RenderJobResponse>(
      `/api/render/batches/${encodeURIComponent(jobId)}/cancel`,
      undefined,
      options
    )
  },

  retryRenderBatch(
    jobId: string,
    options?: ApiRequestOptions
  ): Promise<RenderJobResponse> {
    return apiClient.post<RenderJobResponse>(
      `/api/render/batches/${encodeURIComponent(jobId)}/retry`,
      undefined,
      options
    )
  },

  prepareBatchExport(
    jobId: string,
    options?: ApiRequestOptions
  ): Promise<BatchExportResponse> {
    return apiClient.post<BatchExportResponse>(
      `/api/render/batches/${encodeURIComponent(jobId)}/export`,
      undefined,
      { timeoutMs: 120_000, ...options }
    )
  },

  getBatchExportDownloadUrl(jobId: string): string {
    return buildApiUrl(`/api/render/batches/${encodeURIComponent(jobId)}/export/download`)
  },

  async downloadBatchExportZip(
    jobId: string,
    filename?: string
  ): Promise<void> {
    const url = buildApiUrl(
      `/api/render/batches/${encodeURIComponent(jobId)}/export/download`
    )
    const response = await fetch(url)
    if (!response.ok) {
      let detail = `Download failed with status ${response.status}`
      try {
        const data = (await response.json()) as { detail?: string }
        if (data?.detail) {
          detail = data.detail
        }
      } catch {
        // Ignore parse error
      }
      throw new ApiError(detail, { status: response.status })
    }

    const blob = await response.blob()
    const objectUrl = URL.createObjectURL(blob)
    try {
      const link = document.createElement('a')
      link.href = objectUrl
      link.download = filename || `clippora_batch_${jobId.slice(0, 8)}.zip`
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
    } finally {
      URL.revokeObjectURL(objectUrl)
    }
  },
}
