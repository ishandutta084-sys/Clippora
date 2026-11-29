import { apiClient, buildApiUrl } from './apiClient'
import type {
  ApiRequestOptions,
  ClipCountOption,
  ClippingJobResponse,
  UploadProgressEvent,
  YouTubeIngestionJobResponse,
} from '../types/api'

export const clippingService = {
  startClippingJob(
    file: File,
    requestedClipCount: ClipCountOption,
    options: ApiRequestOptions & {
      onProgress?: (event: UploadProgressEvent) => void
    } = {}
  ): Promise<ClippingJobResponse> {
    const formData = new FormData()
    formData.append('file', file)
    formData.append('requested_clip_count', String(requestedClipCount))
    return apiClient.uploadWithProgress<ClippingJobResponse>(
      '/api/clipping-jobs',
      formData,
      options
    )
  },

  startYouTubeClippingJob(
    payload: {
      url: string
      confirm_rights: boolean
      requested_clip_count: ClipCountOption
    },
    options?: ApiRequestOptions
  ): Promise<YouTubeIngestionJobResponse> {
    return apiClient.post<YouTubeIngestionJobResponse>(
      '/api/clipping-jobs/youtube',
      payload,
      options
    )
  },

  getClippingJob(
    jobId: string,
    options?: ApiRequestOptions
  ): Promise<ClippingJobResponse> {
    return apiClient.get<ClippingJobResponse>(
      `/api/clipping-jobs/${encodeURIComponent(jobId)}`,
      options
    )
  },

  retryClippingJob(
    jobId: string,
    options?: ApiRequestOptions
  ): Promise<ClippingJobResponse> {
    return apiClient.post<ClippingJobResponse>(
      `/api/clipping-jobs/${encodeURIComponent(jobId)}/retry`,
      undefined,
      options
    )
  },

  cancelClippingJob(
    jobId: string,
    options?: ApiRequestOptions
  ): Promise<ClippingJobResponse> {
    return apiClient.post<ClippingJobResponse>(
      `/api/clipping-jobs/${encodeURIComponent(jobId)}/cancel`,
      undefined,
      options
    )
  },

  resolveMediaUrl(relativeUrl: string | null | undefined): string | null {
    if (!relativeUrl) {
      return null
    }
    if (relativeUrl.startsWith('http://') || relativeUrl.startsWith('https://')) {
      return relativeUrl
    }
    return buildApiUrl(relativeUrl)
  },
}
