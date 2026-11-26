import { apiClient } from './apiClient'
import type {
  ApiRequestOptions,
  BatchContentGenerationResult,
  DeleteContentResponse,
  FullClipContentBundle,
  GenerateContentRequest,
  SocialPlatform,
  UpdateContentSelectionRequest,
} from '../types/api'

export const contentService = {
  generateClipContent(
    clipId: string,
    payload: GenerateContentRequest,
    options?: ApiRequestOptions
  ): Promise<BatchContentGenerationResult> {
    return apiClient.post<BatchContentGenerationResult>(
      `/api/clips/${encodeURIComponent(clipId)}/content/generate`,
      payload,
      options
    )
  },

  listClipContent(
    clipId: string,
    params?: { platform?: SocialPlatform; version?: number },
    options?: ApiRequestOptions
  ): Promise<FullClipContentBundle[]> {
    return apiClient.get<FullClipContentBundle[]>(
      `/api/clips/${encodeURIComponent(clipId)}/content`,
      {
        ...options,
        params: {
          platform: params?.platform,
          version: params?.version,
        },
      }
    )
  },

  getContentBundle(
    contentId: string,
    options?: ApiRequestOptions
  ): Promise<FullClipContentBundle> {
    return apiClient.get<FullClipContentBundle>(
      `/api/content/${encodeURIComponent(contentId)}`,
      options
    )
  },

  updateContentSelection(
    contentId: string,
    payload: UpdateContentSelectionRequest,
    options?: ApiRequestOptions
  ): Promise<FullClipContentBundle> {
    return apiClient.patch<FullClipContentBundle>(
      `/api/content/${encodeURIComponent(contentId)}/selection`,
      payload,
      options
    )
  },

  deleteContentVersion(
    contentId: string,
    options?: ApiRequestOptions
  ): Promise<DeleteContentResponse> {
    return apiClient.delete<DeleteContentResponse>(
      `/api/content/${encodeURIComponent(contentId)}`,
      options
    )
  },
}
