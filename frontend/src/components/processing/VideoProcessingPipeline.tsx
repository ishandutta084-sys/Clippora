import type { TranscriptDetailResponse } from '../../types/api'
import { MomentAndRenderStageCard } from './MomentAndRenderStageCard'
import { TranscriptionStageCard } from './TranscriptionStageCard'

export interface VideoProcessingPipelineProps {
  videoId: string
  transcript: TranscriptDetailResponse | null
  onTranscriptReady: () => void
}

export const VideoProcessingPipeline = ({
  videoId,
  transcript,
  onTranscriptReady,
}: VideoProcessingPipelineProps) => {
  return (
    <section
      aria-labelledby="processing-pipeline-heading"
      className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 shadow-[4px_4px_0px_0px_#0A0A0A] space-y-5"
    >
      <div className="pb-3 border-b-2 border-[#0A0A0A]">
        <h3
          id="processing-pipeline-heading"
          className="text-sm font-mono font-bold uppercase tracking-wider text-[#0A0A0A]"
        >
          Processing Pipeline
        </h3>
        <p className="text-xs text-neutral-600 mt-0.5">
          Run transcription, moment detection, and batch clip rendering in sequence.
        </p>
      </div>

      <div className="space-y-4">
        <TranscriptionStageCard
          videoId={videoId}
          transcript={transcript}
          onTranscriptReady={onTranscriptReady}
        />
        <MomentAndRenderStageCard videoId={videoId} transcript={transcript} />
      </div>
    </section>
  )
}
