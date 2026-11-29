import { apiClient, buildApiUrl } from './apiClient'
import type {
  ApiRequestOptions,
  StorageSummaryResponse,
  TranscriptDetailResponse,
  UploadProgressEvent,
  VideoDeleteResponse,
  VideoDetailsResponse,
  VideoListResponse,
  VideoUploadResponse,
  YouTubeIngestionJobResponse,
  YouTubeIngestRequest,
} from '../types/api'

export interface ListVideosParams {
  page?: number
  limit?: number
  search?: string
  status?: string
  metadata_status?: string
  thumbnail_status?: string
}

export const videoService = {
  listVideos(
    params: ListVideosParams = {},
    options?: ApiRequestOptions
  ): Promise<VideoListResponse> {
    return apiClient.get<VideoListResponse>('/api/videos', {
      ...options,
      params: {
        page: params.page ?? 1,
        limit: params.limit ?? 20,
        search: params.search,
        status: params.status,
        metadata_status: params.metadata_status,
        thumbnail_status: params.thumbnail_status,
      },
    })
  },

  uploadVideo(
    file: File,
    options: ApiRequestOptions & {
      onProgress?: (event: UploadProgressEvent) => void
    } = {}
  ): Promise<VideoUploadResponse> {
    const formData = new FormData()
    // Must match FastAPI parameter name: file: UploadFile = File(...)
    formData.append('file', file)
    return apiClient.uploadWithProgress<VideoUploadResponse>(
      '/api/videos/upload',
      formData,
      options
    )
  },

  ingestYouTube(
    payload: YouTubeIngestRequest,
    options?: ApiRequestOptions
  ): Promise<YouTubeIngestionJobResponse> {
    return apiClient.post<YouTubeIngestionJobResponse>(
      '/api/videos/youtube',
      payload,
      options
    )
  },

  getYouTubeIngestionJob(
    jobId: string,
    options?: ApiRequestOptions
  ): Promise<YouTubeIngestionJobResponse> {
    return apiClient.get<YouTubeIngestionJobResponse>(
      `/api/videos/youtube/jobs/${encodeURIComponent(jobId)}`,
      options
    )
  },

  retryYouTubeIngestionJob(
    jobId: string,
    options?: ApiRequestOptions
  ): Promise<YouTubeIngestionJobResponse> {
    return apiClient.post<YouTubeIngestionJobResponse>(
      `/api/videos/youtube/jobs/${encodeURIComponent(jobId)}/retry`,
      undefined,
      options
    )
  },

  cancelYouTubeIngestionJob(
    jobId: string,
    options?: ApiRequestOptions
  ): Promise<YouTubeIngestionJobResponse> {
    return apiClient.post<YouTubeIngestionJobResponse>(
      `/api/videos/youtube/jobs/${encodeURIComponent(jobId)}/cancel`,
      undefined,
      options
    )
  },

  getVideoDetails(
    videoId: string,
    options?: ApiRequestOptions
  ): Promise<VideoDetailsResponse> {
    return apiClient.get<VideoDetailsResponse>(
      `/api/videos/${encodeURIComponent(videoId)}`,
      options
    )
  },

  getStorageSummary(
    options?: ApiRequestOptions
  ): Promise<StorageSummaryResponse> {
    return apiClient.get<StorageSummaryResponse>(
      '/api/videos/storage/summary',
      options
    )
  },

  deleteVideo(
    videoId: string,
    options?: ApiRequestOptions
  ): Promise<VideoDeleteResponse> {
    return apiClient.delete<VideoDeleteResponse>(
      `/api/videos/${encodeURIComponent(videoId)}`,
      options
    )
  },

  getVideoTranscript(
    videoId: string,
    options?: ApiRequestOptions
  ): Promise<TranscriptDetailResponse> {
    return apiClient.get<TranscriptDetailResponse>(
      `/api/videos/${encodeURIComponent(videoId)}/transcript`,
      options
    )
  },

  resolveThumbnailUrl(thumbnailUrl: string | null | undefined): string | null {
    if (!thumbnailUrl) {
      return null
    }
    if (thumbnailUrl.startsWith('http://') || thumbnailUrl.startsWith('https://')) {
      return thumbnailUrl
    }
    return buildApiUrl(thumbnailUrl)
  },
}
