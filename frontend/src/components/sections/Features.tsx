import {
  Scissors,
  Captions,
  Smartphone,
  Layers,
  Wand2,
  Download,
  Sparkles,
  ArrowRight,
  Check,
  Film,
} from 'lucide-react'
import { Container } from '../ui/Container'

export const Features = () => {
  return (
    <section id="features" className="scroll-mt-28 relative py-20 md:py-28 bg-white border-t-2 border-[#0A0A0A] overflow-hidden">
      <Container size="default">
        {/* Section Header */}
        <div className="flex flex-col items-center text-center max-w-3xl mx-auto mb-14 md:mb-20">
          {/* Eyebrow Tape Badge */}
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded bg-[#FFE600] text-[#0A0A0A] border-2 border-[#0A0A0A] shadow-[3px_3px_0px_0px_#0A0A0A] text-xs font-mono font-black tracking-wider uppercase mb-5 -rotate-1">
            <Sparkles className="w-3.5 h-3.5 text-[#FF2E63]" />
            <span>BUILT FOR THE NEXT GENERATION OF CREATORS</span>
          </div>

          {/* Heading */}
          <h2 className="text-3xl sm:text-5xl md:text-6xl font-black tracking-tight text-[#0A0A0A] leading-[1.12]">
            Everything You Need to{' '}
            <span className="inline-block bg-[#FF2E63] text-white px-3 sm:px-4 py-0.5 border-2 border-[#0A0A0A] shadow-[4px_4px_0px_0px_#0A0A0A] -rotate-1">
              Turn Videos Into Content.
            </span>
          </h2>

          {/* Description */}
          <p className="mt-5 text-base sm:text-lg text-neutral-700 font-medium max-w-2xl leading-relaxed">
            From discovering powerful moments to exporting polished shorts, Clippora simplifies your entire clipping workflow.
          </p>
        </div>

        {/* 6 Feature Cards Grid */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 lg:gap-8 max-w-6xl mx-auto">
          {/* Card 1 — AI Moment Detection */}
          <article className="group relative flex flex-col justify-between rounded-xl bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] p-6 sm:p-7 shadow-[4px_4px_0px_0px_#0A0A0A] hover:-translate-y-1.5 hover:shadow-[6px_6px_0px_0px_#0A0A0A] transition-all duration-200">
            <div>
              {/* Header: Icon & Category Tag */}
              <div className="flex items-center justify-between gap-3 mb-5">
                <div className="w-12 h-12 rounded-lg bg-[#FF2E63] border-2 border-[#0A0A0A] flex items-center justify-center text-white shadow-[2px_2px_0px_0px_#0A0A0A] group-hover:rotate-6 transition-transform">
                  <Scissors className="w-6 h-6" />
                </div>
                <span className="text-[11px] font-mono font-black bg-[#FFE600] text-[#0A0A0A] px-2.5 py-1 rounded border border-[#0A0A0A] shadow-[1px_1px_0px_0px_#0A0A0A]">
                  TAPE 01 // MOMENTS
                </span>
              </div>

              {/* Title & Description */}
              <h3 className="text-xl font-black text-[#0A0A0A] tracking-tight group-hover:text-[#FF2E63] transition-colors">
                AI Moment Detection
              </h3>
              <p className="mt-2.5 text-sm text-neutral-600 font-medium leading-relaxed">
                Automatically discover engaging moments, powerful hooks, and interesting segments in long-form videos.
              </p>
            </div>

            {/* CSS-Only Visual: Mini Timeline with highlighted segments */}
            <div className="mt-6 pt-4 border-t-2 border-[#0A0A0A]/10">
              <div className="p-3 rounded-lg bg-[#F5F5F5] border-2 border-[#0A0A0A] font-mono text-[11px]">
                <div className="flex items-center justify-between text-[10px] font-bold text-neutral-500 mb-2">
                  <span>00:00:00</span>
                  <span className="text-[#0A0A0A] bg-[#FFE600] px-1 rounded border border-[#0A0A0A]">2 CLIPS FOUND</span>
                  <span>00:45:12</span>
                </div>
                {/* Visual timeline track */}
                <div className="relative h-6 bg-white border border-[#0A0A0A] rounded overflow-hidden flex items-center px-1">
                  {/* Subtle waveform ticks */}
                  <div className="absolute inset-0 flex items-center justify-between px-1.5 opacity-20 pointer-events-none">
                    {Array.from({ length: 24 }).map((_, i) => (
                      <span key={i} className="w-[1px] h-3 bg-[#0A0A0A]" />
                    ))}
                  </div>

                  {/* Highlighted Yellow Segment */}
                  <div
                    className="absolute left-[15%] w-[28%] h-4 bg-[#FFE600] border border-[#0A0A0A] rounded-xs flex items-center justify-center text-[9px] font-black text-[#0A0A0A] shadow-[1px_1px_0px_0px_#0A0A0A]"
                    title="Segment 1"
                  >
                    HOOK #1
                  </div>

                  {/* Highlighted Pink Segment */}
                  <div
                    className="absolute left-[55%] w-[32%] h-4 bg-[#FF2E63] border border-[#0A0A0A] rounded-xs flex items-center justify-center text-[9px] font-black text-white shadow-[1px_1px_0px_0px_#0A0A0A]"
                    title="Segment 2"
                  >
                    KEY MOMENT
                  </div>

                  {/* Red Playhead needle */}
                  <div className="absolute left-[30%] top-0 bottom-0 w-[2px] bg-[#0A0A0A] z-10">
                    <div className="w-2 h-2 -ml-[3px] bg-[#FF2E63] rotate-45 border border-[#0A0A0A]" />
                  </div>
                </div>
              </div>
            </div>
          </article>

          {/* Card 2 — Accurate AI Subtitles */}
          <article className="group relative flex flex-col justify-between rounded-xl bg-[#F5F5F5] text-[#0A0A0A] border-2 border-[#0A0A0A] p-6 sm:p-7 shadow-[4px_4px_0px_0px_#0A0A0A] hover:-translate-y-1.5 hover:shadow-[6px_6px_0px_0px_#0A0A0A] transition-all duration-200">
            <div>
              {/* Header: Icon & Category Tag */}
              <div className="flex items-center justify-between gap-3 mb-5">
                <div className="w-12 h-12 rounded-lg bg-[#FFE600] border-2 border-[#0A0A0A] flex items-center justify-center text-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A] group-hover:rotate-6 transition-transform">
                  <Captions className="w-6 h-6" />
                </div>
                <span className="text-[11px] font-mono font-black bg-white text-[#0A0A0A] px-2.5 py-1 rounded border border-[#0A0A0A] shadow-[1px_1px_0px_0px_#0A0A0A]">
                  TAPE 02 // SUBTITLES
                </span>
              </div>

              {/* Title & Description */}
              <h3 className="text-xl font-black text-[#0A0A0A] tracking-tight group-hover:text-[#FF2E63] transition-colors">
                Accurate AI Subtitles
              </h3>
              <p className="mt-2.5 text-sm text-neutral-600 font-medium leading-relaxed">
                Generate synchronized subtitles using timestamped speech transcription.
              </p>
            </div>

            {/* CSS-Only Visual: Mini Video Caption Preview with Highlighted Words */}
            <div className="mt-6 pt-4 border-t-2 border-[#0A0A0A]/10">
              <div className="p-3 rounded-lg bg-[#0A0A0A] text-white border-2 border-[#0A0A0A] font-mono text-[11px]">
                <div className="flex items-center justify-between text-[10px] text-neutral-400 pb-1.5 border-b border-neutral-800 mb-2">
                  <span className="text-[#FFE600] font-bold">LIVE SYNC PREVIEW</span>
                  <span className="text-neutral-400">00:03.420</span>
                </div>
                {/* Caption Frame */}
                <div className="py-2 px-1 text-center font-sans">
                  <p className="text-xs sm:text-sm font-black uppercase tracking-wide text-neutral-200">
                    &ldquo;Stop spending{' '}
                    <span className="inline-block bg-[#FFE600] text-[#0A0A0A] px-1.5 py-0.5 rounded border border-[#0A0A0A] shadow-[2px_2px_0px_0px_#FF2E63] font-black">
                      HOURS EDITING
                    </span>{' '}
                    manually&rdquo;
                  </p>
                </div>
              </div>
            </div>
          </article>

          {/* Card 3 — Smart Vertical Cropping */}
          <article className="group relative flex flex-col justify-between rounded-xl bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] p-6 sm:p-7 shadow-[4px_4px_0px_0px_#0A0A0A] hover:-translate-y-1.5 hover:shadow-[6px_6px_0px_0px_#0A0A0A] transition-all duration-200">
            <div>
              {/* Header: Icon & Category Tag */}
              <div className="flex items-center justify-between gap-3 mb-5">
                <div className="w-12 h-12 rounded-lg bg-[#FF2E63] border-2 border-[#0A0A0A] flex items-center justify-center text-white shadow-[2px_2px_0px_0px_#0A0A0A] group-hover:rotate-6 transition-transform">
                  <Smartphone className="w-6 h-6" />
                </div>
                <span className="text-[11px] font-mono font-black bg-[#FFE600] text-[#0A0A0A] px-2.5 py-1 rounded border border-[#0A0A0A] shadow-[1px_1px_0px_0px_#0A0A0A]">
                  TAPE 03 // 9:16 CROP
                </span>
              </div>

              {/* Title & Description */}
              <h3 className="text-xl font-black text-[#0A0A0A] tracking-tight group-hover:text-[#FF2E63] transition-colors">
                Smart Vertical Cropping
              </h3>
              <p className="mt-2.5 text-sm text-neutral-600 font-medium leading-relaxed">
                Transform landscape videos into vertical 9:16 formats designed for short-form platforms.
              </p>
            </div>

            {/* CSS-Only Visual: Landscape-to-vertical transformation illustration */}
            <div className="mt-6 pt-4 border-t-2 border-[#0A0A0A]/10">
              <div className="p-3 rounded-lg bg-[#F5F5F5] border-2 border-[#0A0A0A] font-mono text-[11px]">
                <div className="flex items-center justify-between text-[10px] text-neutral-500 mb-2">
                  <span className="font-bold">16:9 SOURCE</span>
                  <span className="text-[#FF2E63] font-black flex items-center gap-1">
                    AUTO REFRAME <ArrowRight className="w-3 h-3" />
                  </span>
                </div>
                {/* 16:9 canvas with centered 9:16 highlight */}
                <div className="relative h-14 bg-neutral-200 border-2 border-dashed border-[#0A0A0A]/60 rounded flex items-center justify-center overflow-hidden">
                  <span className="absolute left-2 text-[9px] text-neutral-400 font-bold">16:9 RAW</span>
                  {/* Active 9:16 window */}
                  <div className="relative w-10 h-12 bg-white border-2 border-[#0A0A0A] rounded-xs shadow-[2px_2px_0px_0px_#FF2E63] flex flex-col items-center justify-center">
                    <span className="w-3 h-3 rounded-full bg-[#FFE600] border border-[#0A0A0A] mb-0.5" />
                    <span className="text-[7px] font-black text-[#0A0A0A] leading-tight">9:16</span>
                  </div>
                  <span className="absolute right-2 text-[9px] text-[#0A0A0A] font-black bg-[#FFE600] px-1 rounded border border-[#0A0A0A]">
                    TRACKED
                  </span>
                </div>
              </div>
            </div>
          </article>

          {/* Card 4 — Batch Clip Generation */}
          <article className="group relative flex flex-col justify-between rounded-xl bg-[#F5F5F5] text-[#0A0A0A] border-2 border-[#0A0A0A] p-6 sm:p-7 shadow-[4px_4px_0px_0px_#0A0A0A] hover:-translate-y-1.5 hover:shadow-[6px_6px_0px_0px_#0A0A0A] transition-all duration-200">
            <div>
              {/* Header: Icon & Category Tag */}
              <div className="flex items-center justify-between gap-3 mb-5">
                <div className="w-12 h-12 rounded-lg bg-[#FFE600] border-2 border-[#0A0A0A] flex items-center justify-center text-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A] group-hover:rotate-6 transition-transform">
                  <Layers className="w-6 h-6" />
                </div>
                <span className="text-[11px] font-mono font-black bg-white text-[#0A0A0A] px-2.5 py-1 rounded border border-[#0A0A0A] shadow-[1px_1px_0px_0px_#0A0A0A]">
                  TAPE 04 // BATCH
                </span>
              </div>

              {/* Title & Description */}
              <h3 className="text-xl font-black text-[#0A0A0A] tracking-tight group-hover:text-[#FF2E63] transition-colors">
                Batch Clip Generation
              </h3>
              <p className="mt-2.5 text-sm text-neutral-600 font-medium leading-relaxed">
                Generate multiple clips from a single source video with organized processing.
              </p>
            </div>

            {/* CSS-Only Visual: Stack of clip cards labelled 01, 02, 03 */}
            <div className="mt-6 pt-4 border-t-2 border-[#0A0A0A]/10">
              <div className="p-3 rounded-lg bg-white border-2 border-[#0A0A0A] font-mono text-[11px]">
                <div className="flex items-center justify-between text-[10px] text-neutral-500 mb-2">
                  <span className="font-bold">QUEUE PIPELINE</span>
                  <span className="text-[#0A0A0A] font-black bg-[#FFE600] px-1 rounded border border-[#0A0A0A]">
                    3 OF 3 PROCESSED
                  </span>
                </div>
                {/* Horizontal row of stacked badge cards */}
                <div className="grid grid-cols-3 gap-2 text-center">
                  <div className="p-1.5 rounded bg-[#F5F5F5] border-2 border-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A]">
                    <span className="text-[9px] font-black text-neutral-500 block">CLIP 01</span>
                    <span className="text-[10px] font-black text-[#0A0A0A] flex items-center justify-center gap-0.5 mt-0.5">
                      <Check className="w-3 h-3 text-[#FF2E63]" /> READY
                    </span>
                  </div>
                  <div className="p-1.5 rounded bg-[#F5F5F5] border-2 border-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A]">
                    <span className="text-[9px] font-black text-neutral-500 block">CLIP 02</span>
                    <span className="text-[10px] font-black text-[#0A0A0A] flex items-center justify-center gap-0.5 mt-0.5">
                      <Check className="w-3 h-3 text-[#FF2E63]" /> READY
                    </span>
                  </div>
                  <div className="p-1.5 rounded bg-[#FFE600] border-2 border-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A]">
                    <span className="text-[9px] font-black text-[#0A0A0A] block">CLIP 03</span>
                    <span className="text-[10px] font-black text-[#0A0A0A] flex items-center justify-center gap-0.5 mt-0.5">
                      <Check className="w-3 h-3 text-[#FF2E63]" /> READY
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </article>

          {/* Card 5 — AI Hooks & Captions */}
          <article className="group relative flex flex-col justify-between rounded-xl bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] p-6 sm:p-7 shadow-[4px_4px_0px_0px_#0A0A0A] hover:-translate-y-1.5 hover:shadow-[6px_6px_0px_0px_#0A0A0A] transition-all duration-200">
            <div>
              {/* Header: Icon & Category Tag */}
              <div className="flex items-center justify-between gap-3 mb-5">
                <div className="w-12 h-12 rounded-lg bg-[#FF2E63] border-2 border-[#0A0A0A] flex items-center justify-center text-white shadow-[2px_2px_0px_0px_#0A0A0A] group-hover:rotate-6 transition-transform">
                  <Wand2 className="w-6 h-6" />
                </div>
                <span className="text-[11px] font-mono font-black bg-[#FFE600] text-[#0A0A0A] px-2.5 py-1 rounded border border-[#0A0A0A] shadow-[1px_1px_0px_0px_#0A0A0A]">
                  TAPE 05 // HOOKS
                </span>
              </div>

              {/* Title & Description */}
              <h3 className="text-xl font-black text-[#0A0A0A] tracking-tight group-hover:text-[#FF2E63] transition-colors">
                AI Hooks & Captions
              </h3>
              <p className="mt-2.5 text-sm text-neutral-600 font-medium leading-relaxed">
                Generate engaging hooks, titles, descriptions, and hashtags for your clips.
              </p>
            </div>

            {/* CSS-Only Visual: Small mock social media caption card */}
            <div className="mt-6 pt-4 border-t-2 border-[#0A0A0A]/10">
              <div className="p-3 rounded-lg bg-[#F5F5F5] border-2 border-[#0A0A0A] font-mono text-[11px]">
                <div className="flex items-center justify-between text-[10px] text-neutral-500 mb-1.5">
                  <span className="font-bold flex items-center gap-1">
                    <Sparkles className="w-3 h-3 text-[#FF2E63]" /> COPY ENGINE
                  </span>
                  <span className="text-[#FF2E63] font-bold">VIRAL SCORE: 96</span>
                </div>
                <div className="p-2 rounded bg-white border border-[#0A0A0A] text-[11px] leading-tight text-neutral-800">
                  <p className="font-bold text-[#0A0A0A]">
                    &ldquo;Nobody talks about this video editing rule... 🔥&rdquo;
                  </p>
                  <div className="flex items-center gap-1.5 mt-1.5 text-[9px] font-bold text-[#FF2E63]">
                    <span>#creator</span>
                    <span>#shorts</span>
                    <span>#growth</span>
                  </div>
                </div>
              </div>
            </div>
          </article>

          {/* Card 6 — Preview & Export */}
          <article className="group relative flex flex-col justify-between rounded-xl bg-[#F5F5F5] text-[#0A0A0A] border-2 border-[#0A0A0A] p-6 sm:p-7 shadow-[4px_4px_0px_0px_#0A0A0A] hover:-translate-y-1.5 hover:shadow-[6px_6px_0px_0px_#0A0A0A] transition-all duration-200">
            <div>
              {/* Header: Icon & Category Tag */}
              <div className="flex items-center justify-between gap-3 mb-5">
                <div className="w-12 h-12 rounded-lg bg-[#FFE600] border-2 border-[#0A0A0A] flex items-center justify-center text-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A] group-hover:rotate-6 transition-transform">
                  <Download className="w-6 h-6" />
                </div>
                <span className="text-[11px] font-mono font-black bg-white text-[#0A0A0A] px-2.5 py-1 rounded border border-[#0A0A0A] shadow-[1px_1px_0px_0px_#0A0A0A]">
                  TAPE 06 // EXPORT
                </span>
              </div>

              {/* Title & Description */}
              <h3 className="text-xl font-black text-[#0A0A0A] tracking-tight group-hover:text-[#FF2E63] transition-colors">
                Preview & Export
              </h3>
              <p className="mt-2.5 text-sm text-neutral-600 font-medium leading-relaxed">
                Review your generated clips and download individual videos or organized batches.
              </p>
            </div>

            {/* CSS-Only Visual: Mini export panel with MP4 and 9:16 labels */}
            <div className="mt-6 pt-4 border-t-2 border-[#0A0A0A]/10">
              <div className="p-3 rounded-lg bg-white border-2 border-[#0A0A0A] font-mono text-[11px]">
                <div className="flex items-center justify-between text-[10px] text-neutral-500 mb-2">
                  <span className="font-bold flex items-center gap-1">
                    <Film className="w-3 h-3 text-[#0A0A0A]" /> EXPORT PRESET
                  </span>
                  <span className="text-neutral-600 font-bold">1080 × 1920</span>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5">
                    <span className="px-2 py-1 rounded bg-[#0A0A0A] text-white text-[10px] font-black border border-[#0A0A0A]">
                      MP4
                    </span>
                    <span className="px-2 py-1 rounded bg-[#FFE600] text-[#0A0A0A] text-[10px] font-black border border-[#0A0A0A]">
                      9:16
                    </span>
                    <span className="px-1.5 py-1 text-[10px] text-neutral-600 font-bold">
                      60 FPS
                    </span>
                  </div>
                  <span className="px-2 py-1 rounded bg-[#FF2E63] text-white text-[10px] font-black border border-[#0A0A0A] shadow-[1px_1px_0px_0px_#0A0A0A] flex items-center gap-1">
                    <Download className="w-2.5 h-2.5" /> EXPORT
                  </span>
                </div>
              </div>
            </div>
          </article>
        </div>
      </Container>
    </section>
  )
}

export default Features
