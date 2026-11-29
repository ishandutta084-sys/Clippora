export type ApiPrimitive = string | number | boolean | null | undefined

export interface ApiRequestOptions {
  params?: Record<string, ApiPrimitive>
  headers?: Record<string, string>
  signal?: AbortSignal
  timeoutMs?: number
}

export interface ApiErrorPayload {
  detail?: string | Array<{ loc?: Array<string | number>; msg?: string; type?: string }>
  message?: string
  error?: string
}

export interface HealthResponse {
  status: string
  application?: string
  version?: string
  [key: string]: unknown
}

export interface VideoMetadata {
  duration_seconds?: number | null
  width?: number | null
  height?: number | null
  frame_rate?: number | null
  video_codec?: string | null
  pixel_format?: string | null
  bitrate?: number | null
  audio_codec?: string | null
  audio_sample_rate?: number | null
  audio_channels?: number | null
  format_name?: string | null
}

export interface VideoUploadResponse {
  status: string
  video_id: string
  original_filename: string
  file_size: number
  mime_type: string
  processing_status: string
  metadata_status: string
  metadata?: VideoMetadata | null
  metadata_error?: string | null
  thumbnail_status: string
  thumbnail_url?: string | null
  thumbnail_error?: string | null
}

export interface VideoDetailsResponse {
  video_id: string
  original_filename: string
  file_size: number
  mime_type: string
  upload_status: VideoUploadStatus
  created_at: string
  metadata_status: ExtractionStatus
  metadata?: VideoMetadata | null
  metadata_error?: string | null
  thumbnail_status: ExtractionStatus
  thumbnail_url?: string | null
  thumbnail_error?: string | null
}

export interface VideoDeleteResponse {
  status: string
  message: string
  video_id: string
  deleted_video_file: boolean
  deleted_thumbnail_file: boolean
}

export interface TranscriptDetailResponse {
  video_id: string
  transcript_id: string
  language?: string | null
  language_probability?: number | null
  audio_duration: number
  processing_duration: number
  transcription_status: string
  created_at: string
  updated_at: string
  full_text: string
  segment_count: number
}

export interface YouTubeIngestRequest {
  url: string
  confirm_rights: boolean
}

export interface YouTubeIngestResponse {
  status: string
  video_id: string
  original_title: string
  original_filename: string
  downloaded_filename: string
  file_size: number
  duration?: number | null
  mime_type: string
  processing_status: string
  metadata_status: string
  metadata?: VideoMetadata | null
  metadata_error?: string | null
  thumbnail_status: string
  thumbnail_url?: string | null
  thumbnail_error?: string | null
}

export interface YouTubeIngestionJobResponse {
  job_id: string
  status: 'QUEUED' | 'DOWNLOADING' | 'INGESTED' | 'FAILED' | 'CANCELLED' | string
  status_message?: string | null
  downloaded_bytes?: number | null
  total_bytes?: number | null
  progress_percentage?: number | null
  error_message?: string | null
  video_id?: string | null
  clipping_job_id?: string | null
  requested_clip_count?: number | null
  created_at: string
  updated_at: string
}

export interface UploadProgressEvent {
  loaded: number
  total: number
  percentage: number
  isAwaitingServer: boolean
}

export type VideoUploadStatus = 'UPLOADED' | 'PROCESSING' | 'READY' | 'FAILED' | string
export type ExtractionStatus = 'PENDING' | 'COMPLETED' | 'FAILED' | string

export interface VideoListItem {
  video_id: string
  original_filename: string
  file_size: number
  mime_type: string
  upload_status: VideoUploadStatus
  created_at: string
  duration_seconds: number | null
  width: number | null
  height: number | null
  frame_rate: number | null
  video_codec: string | null
  audio_codec: string | null
  metadata_status: ExtractionStatus
  thumbnail_status: ExtractionStatus
  thumbnail_url: string | null
}

export interface VideoListResponse {
  items: VideoListItem[]
  total_count: number
  page: number
  limit: number
  total_pages: number
}

export interface StorageSummaryResponse {
  total_videos_db: number
  total_video_files: number
  total_thumbnail_files: number
  total_video_bytes: number
  total_thumbnail_bytes: number
  total_storage_bytes: number
  human_readable_total: string
  human_readable_video: string
  human_readable_thumbnail: string
}

export interface JobStatusResponse {
  job_id: string
  video_id: string
  status: string
  progress: number
  current_stage: string
  language_requested?: string | null
  error_message?: string | null
  transcript_id?: string | null
  created_at: string
  started_at?: string | null
  completed_at?: string | null
  updated_at: string
}

export interface JobSubmissionResponse {
  job_id: string
  video_id: string
  status: string
  progress: number
  current_stage: string
  status_url: string
}

export interface JobCancelResponse {
  status: string
  message: string
  job_id: string
  video_id: string
  current_stage: string
}

export interface BatchCandidateInput {
  candidate_id: string
  start_time: number
  end_time: number
  video_id?: string | null
}

export interface BatchRenderRequest {
  video_id: string
  candidates: BatchCandidateInput[]
  requested_output_count?: number | null
  conversion_mode?: 'fit' | 'center_crop' | 'smart_crop'
  subtitles_enabled?: boolean
  subtitle_format?: 'srt' | 'vtt'
  subtitle_preset?: 'classic' | 'bold_shorts' | 'minimal' | 'custom'
  output_width?: number
  output_height?: number
}

export interface RenderJobItemResponse {
  item_id: string
  job_id: string
  video_id: string
  candidate_id: string
  item_index: number
  start_time: number
  end_time: number
  status: string
  current_stage: string
  extracted_clip_id?: string | null
  variant_id?: string | null
  subtitle_id?: string | null
  burned_clip_id?: string | null
  final_output_filename?: string | null
  final_file_size?: number | null
  final_duration_seconds?: number | null
  error_message?: string | null
  created_at: string
  updated_at: string
}

export interface BatchExportManifestClip {
  clip_id?: string | null
  candidate_id: string
  filename: string
  file_size: number
  duration_seconds?: number | null
  start_time: number
  end_time: number
  status: string
}

export interface BatchExportManifest {
  job_id: string
  video_id: string
  exported_at: string
  total_exported: number
  clips: BatchExportManifestClip[]
}

export interface BatchExportResponse {
  job_id: string
  video_id: string
  archive_filename: string
  archive_size: number
  exported_clip_count: number
  download_url: string
  manifest: BatchExportManifest
}

export interface RenderJobResponse {
  job_id: string
  video_id: string
  status: string
  total_clips: number
  completed_clips: number
  failed_clips: number
  progress_percentage: number
  current_stage: string
  export_zip_filename?: string | null
  export_zip_size?: number | null
  error_summary?: string | null
  created_at: string
  started_at?: string | null
  completed_at?: string | null
  updated_at: string
  status_url: string
}

export type SocialPlatform = 'instagram_reels' | 'youtube_shorts' | 'tiktok'

export interface TitleVariation {
  variation_id: string
  title: string
  style: string
  is_ai_generated: boolean
  label: string
}

export interface HookVariation {
  variation_id: string
  text: string
  hook_type: 'spoken' | 'editorial' | string
  is_spoken: boolean
  is_ai_generated: boolean
  label: string
  source_start_time?: number | null
  source_end_time?: number | null
}

export interface CaptionVariation {
  variation_id: string
  caption: string
  style: string
  is_ai_generated: boolean
  label: string
}

export interface DescriptionVariation {
  variation_id: string
  description: string
  style: string
  is_ai_generated: boolean
  label: string
}

export interface HashtagItem {
  tag: string
  group: 'topic' | 'niche_category' | 'general_content' | string
  source_term: string
}

export interface ContentValidationResult {
  is_valid: boolean
  errors: string[]
  warnings: string[]
}

export interface ClipContentRecord {
  content_id: string
  video_id: string
  clip_id: string
  candidate_id?: string | null
  version_number: number
  target_platform: SocialPlatform | string
  language: string
  generation_method: string
  status: string
  title?: string | null
  title_style?: string | null
  title_variations: TitleVariation[]
  hook?: string | null
  is_hook_spoken: boolean
  hook_type?: string | null
  hook_source_start?: number | null
  hook_source_end?: number | null
  hook_variations: HookVariation[]
  caption?: string | null
  caption_style?: string | null
  caption_variations: CaptionVariation[]
  description?: string | null
  description_style?: string | null
  description_variations: DescriptionVariation[]
  hashtags: string[]
  hashtag_items: HashtagItem[]
  error_message?: string | null
  created_at: string
  updated_at: string
}

export interface PlatformContentPackage {
  package_id?: string | null
  clip_id: string
  video_id: string
  source_content_id: string
  source_content_version: number
  package_version: number
  target_platform: SocialPlatform | string
  selected_title: string
  selected_hook: string
  hook_type?: string | null
  formatted_caption: string
  formatted_description: string
  hashtags: string[]
  combined_text: string
  validation: ContentValidationResult
  created_at: string
}

export interface FullClipContentBundle {
  content: ClipContentRecord
  packages: PlatformContentPackage[]
  warnings: string[]
}

export interface BatchContentGenerationResult {
  clip_id: string
  video_id: string
  results: FullClipContentBundle[]
}

export interface GenerateContentRequest {
  platforms?: SocialPlatform[]
  language?: string
  variation_count?: number
  candidate_category?: string
  include_short_description?: boolean
  target_hashtag_count?: number
}

export interface UpdateContentSelectionRequest {
  title_variation_id?: string
  hook_variation_id?: string
  caption_variation_id?: string
  description_variation_id?: string
}

export interface DeleteContentResponse {
  status: string
  content_id: string
  message: string
}

export type ClipCountOption = 10 | 30 | 50 | 100

export interface ClipResultItem {
  item_id: string
  clip_id?: string | null
  burned_clip_id?: string | null
  candidate_id: string
  item_index: number
  start_time: number
  end_time: number
  duration_seconds: number
  file_size?: number | null
  output_filename?: string | null
  source_filename: string
  subtitles_burned: boolean
  status: string
  error_message?: string | null
  stream_url?: string | null
  download_url?: string | null
  thumbnail_url?: string | null
}

export interface TranscriptionChunkProgress {
  total_chunks: number
  completed_chunks: number
  failed_chunks: number
  active_chunks: number[]
  percentage: number
  status: string
}

export interface IncrementalDetectionProgress {
  transcript_chunks_completed: number
  transcript_chunks_remaining: number
  candidates_detected: number
  candidates_accepted: number
  candidates_rejected: number
  candidates_awaiting_context: number
  candidates_ready_for_rendering: number
  candidates_rendered: number
  duplicates_removed?: number
}

export interface ClippingJobResponse {
  job_id: string
  video_id: string
  render_job_id?: string | null
  status: 'queued' | 'processing' | 'completed' | 'partially_completed' | 'failed' | 'cancelled' | string
  current_stage: string
  progress_percentage: number
  requested_clip_count: number
  found_clip_count?: number | null
  completed_clip_count?: number
  failed_clip_count?: number
  remaining_clip_count?: number
  priority_clips_ready?: boolean
  is_background_processing?: boolean
  transcription_progress?: TranscriptionChunkProgress | null
  incremental_detection?: IncrementalDetectionProgress | null
  status_message?: string | null
  error_message?: string | null
  created_at: string
  started_at?: string | null
  completed_at?: string | null
  updated_at: string
  clips: ClipResultItem[]
}
