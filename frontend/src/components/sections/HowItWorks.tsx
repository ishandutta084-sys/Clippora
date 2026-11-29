import {
  Upload,
  BrainCircuit,
  Download,
  Sparkles,
  ArrowRight,
  Film,
  Check,
  Play,
  FileVideo,
} from 'lucide-react'
import { Container } from '../ui/Container'

export const HowItWorks = () => {
  return (
    <section id="how-it-works" className="scroll-mt-28 relative py-20 md:py-28 bg-[#F5F5F5] border-t-2 border-[#0A0A0A] overflow-hidden">
      <Container size="default">
        {/* Section Header */}
        <div className="flex flex-col items-center text-center max-w-3xl mx-auto mb-16 md:mb-24">
          {/* Section Badge */}
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded bg-[#FFE600] text-[#0A0A0A] border-2 border-[#0A0A0A] shadow-[3px_3px_0px_0px_#0A0A0A] text-xs font-mono font-black tracking-wider uppercase mb-5 -rotate-1">
            <Sparkles className="w-3.5 h-3.5 text-[#FF2E63]" />
            <span>THE WORKFLOW</span>
          </div>

          {/* Heading */}
          <h2 className="text-3xl sm:text-5xl md:text-6xl font-black tracking-tight text-[#0A0A0A] leading-[1.12]">
            From Long Videos to Viral Shorts in{' '}
            <span className="inline-block bg-[#FFE600] text-[#0A0A0A] px-3 sm:px-4 py-0.5 border-2 border-[#0A0A0A] shadow-[4px_4px_0px_0px_#0A0A0A] -rotate-1">
              3 Simple Steps.
            </span>
          </h2>

          {/* Description */}
          <p className="mt-5 text-base sm:text-lg text-neutral-700 font-medium max-w-2xl leading-relaxed">
            No complicated editing workflow. Just bring your video, let Clippora find the moments, and get your clips ready to share.
          </p>
        </div>

        {/* 3-Step Interactive Workflow Grid */}
        <div className="relative max-w-6xl mx-auto">
          {/* Desktop Connecting Horizontal Rail */}
          <div
            aria-hidden="true"
            className="hidden lg:block absolute top-[68px] left-[15%] right-[15%] h-[3px] bg-[#0A0A0A] z-0"
          >
            {/* Midpoint Arrows */}
            <div className="absolute left-[33%] -top-3 transform -translate-x-1/2 flex items-center justify-center w-6 h-6 rounded-full bg-[#FFE600] border-2 border-[#0A0A0A] text-[#0A0A0A] shadow-[1px_1px_0px_0px_#0A0A0A]">
              <ArrowRight className="w-3 h-3 stroke-[3]" />
            </div>
            <div className="absolute left-[67%] -top-3 transform -translate-x-1/2 flex items-center justify-center w-6 h-6 rounded-full bg-[#FF2E63] border-2 border-[#0A0A0A] text-white shadow-[1px_1px_0px_0px_#0A0A0A]">
              <ArrowRight className="w-3 h-3 stroke-[3]" />
            </div>
          </div>

          {/* Steps Grid: 3 Columns on Desktop, Stacked on Mobile/Tablet */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-8 relative z-10">
            {/* ================= STEP 01 ================= */}
            <article className="group relative flex flex-col justify-between rounded-xl bg-white border-2 border-[#0A0A0A] p-6 sm:p-7 shadow-[5px_5px_0px_0px_#0A0A0A] hover:-translate-y-1.5 hover:shadow-[7px_7px_0px_0px_#0A0A0A] transition-all duration-200">
              <div>
                {/* Step Top Bar: Number & Category Tape */}
                <div className="flex items-center justify-between mb-5">
                  <div className="flex items-center gap-2">
                    <span className="w-10 h-10 rounded-lg bg-[#FFE600] border-2 border-[#0A0A0A] flex items-center justify-center font-mono font-black text-base text-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A]">
                      01
                    </span>
                    <span className="font-mono text-xs font-black uppercase text-neutral-500">
                      STEP // 01
                    </span>
                  </div>
                  <span className="px-2.5 py-1 rounded font-mono text-[11px] font-black uppercase bg-neutral-100 text-[#0A0A0A] border border-[#0A0A0A]">
                    SOURCE INPUT
                  </span>
                </div>

                {/* Step Title & Description */}
                <h3 className="text-xl sm:text-2xl font-black text-[#0A0A0A] group-hover:text-[#FF2E63] transition-colors tracking-tight">
                  Bring Your Content.
                </h3>
                <p className="mt-2.5 text-sm text-neutral-600 font-medium leading-relaxed">
                  Upload your video file or provide an accessible YouTube video link. Clippora prepares the source video for analysis.
                </p>
              </div>

              {/* Step 01 Visual: Upload Area with MP4 badge, filename, duration, pink upload icon, yellow highlight */}
              <div className="mt-6 pt-5 border-t-2 border-[#0A0A0A]/10">
                <div className="p-3.5 rounded-lg bg-[#FFFBE6] border-2 border-dashed border-[#0A0A0A] shadow-[inset_0_0_0_2px_#FFE600]">
                  {/* Upload Drop Zone Mockup */}
                  <div className="flex flex-col items-center justify-center text-center py-3">
                    <div className="w-12 h-12 rounded-xl bg-[#FF2E63] border-2 border-[#0A0A0A] flex items-center justify-center text-white mb-3 shadow-[2px_2px_0px_0px_#0A0A0A] group-hover:scale-105 transition-transform">
                      <Upload className="w-6 h-6 stroke-[2.5]" />
                    </div>
                    <span className="font-mono text-[10px] font-black uppercase tracking-wider text-neutral-500 mb-2">
                      DRAG & DROP OR PASTE URL
                    </span>

                    {/* Loaded File Badge */}
                    <div className="w-full bg-white border-2 border-[#0A0A0A] rounded-lg p-2.5 shadow-[2px_2px_0px_0px_#0A0A0A] flex items-center justify-between text-left">
                      <div className="flex items-center gap-2 overflow-hidden">
                        <FileVideo className="w-4 h-4 text-[#FF2E63] shrink-0" />
                        <div className="truncate">
                          <p className="text-xs font-black text-[#0A0A0A] truncate">
                            podcast_episode.mp4
                          </p>
                          <span className="text-[10px] font-mono font-bold text-neutral-500">
                            1.2 GB &bull; 1080p
                          </span>
                        </div>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0 ml-2">
                        <span className="px-1.5 py-0.5 rounded bg-[#0A0A0A] text-white font-mono text-[10px] font-black">
                          MP4
                        </span>
                        <span className="px-1.5 py-0.5 rounded bg-[#FFE600] text-[#0A0A0A] font-mono text-[10px] font-black border border-[#0A0A0A]">
                          48:32
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </article>

            {/* ================= STEP 02 ================= */}
            <article className="group relative flex flex-col justify-between rounded-xl bg-white border-2 border-[#0A0A0A] p-6 sm:p-7 shadow-[5px_5px_0px_0px_#0A0A0A] hover:-translate-y-1.5 hover:shadow-[7px_7px_0px_0px_#0A0A0A] transition-all duration-200">
              <div>
                {/* Step Top Bar: Number & Category Tape */}
                <div className="flex items-center justify-between mb-5">
                  <div className="flex items-center gap-2">
                    <span className="w-10 h-10 rounded-lg bg-[#FF2E63] border-2 border-[#0A0A0A] flex items-center justify-center font-mono font-black text-base text-white shadow-[2px_2px_0px_0px_#0A0A0A]">
                      02
                    </span>
                    <span className="font-mono text-xs font-black uppercase text-neutral-500">
                      STEP // 02
                    </span>
                  </div>
                  <span className="px-2.5 py-1 rounded font-mono text-[11px] font-black uppercase bg-[#FFE600] text-[#0A0A0A] border border-[#0A0A0A]">
                    AI MOMENT ENGINE
                  </span>
                </div>

                {/* Step Title & Description */}
                <h3 className="text-xl sm:text-2xl font-black text-[#0A0A0A] group-hover:text-[#FF2E63] transition-colors tracking-tight">
                  Discover the Best Moments.
                </h3>
                <p className="mt-2.5 text-sm text-neutral-600 font-medium leading-relaxed">
                  Clippora transcribes your video, identifies promising moments, and ranks potential clips using contextual signals.
                </p>
              </div>

              {/* Step 02 Visual: Timeline with highlighted segments, pink playhead, yellow detected moments, status labels, score */}
              <div className="mt-6 pt-5 border-t-2 border-[#0A0A0A]/10">
                <div className="p-3.5 rounded-lg bg-[#0A0A0A] text-white border-2 border-[#0A0A0A]">
                  {/* Analysis Status Header */}
                  <div className="flex items-center justify-between text-[11px] font-mono pb-2 border-b border-neutral-800 mb-3">
                    <span className="px-2 py-0.5 rounded bg-[#FFE600] text-[#0A0A0A] font-black text-[10px] border border-[#0A0A0A] flex items-center gap-1">
                      <BrainCircuit className="w-3 h-3 text-[#FF2E63]" /> 12 MOMENTS DETECTED
                    </span>
                    <span className="text-[#FF2E63] font-black text-xs">
                      SCORE: 98/100
                    </span>
                  </div>

                  {/* Multi-Segment Timeline */}
                  <div className="space-y-1.5 font-mono text-[10px]">
                    <div className="flex items-center justify-between text-neutral-400 text-[9px]">
                      <span>00:00</span>
                      <span className="text-[#FFE600]">PEAK VIRALITY</span>
                      <span>48:32</span>
                    </div>

                    <div className="relative h-7 bg-neutral-900 border border-neutral-700 rounded overflow-hidden flex items-center px-1">
                      {/* Audio waveform ticks */}
                      <div className="absolute inset-0 flex items-center justify-between px-1 opacity-20 pointer-events-none">
                        {Array.from({ length: 30 }).map((_, i) => (
                          <span key={i} className="w-[1px] h-3 bg-white" />
                        ))}
                      </div>

                      {/* Yellow Detected Moment 1 */}
                      <div
                        className="absolute left-[12%] w-[22%] h-4 bg-[#FFE600] border border-[#0A0A0A] rounded-xs flex items-center justify-center text-[8px] font-black text-[#0A0A0A] shadow-[1px_1px_0px_0px_#FFFFFF]"
                        title="Hook 1"
                      >
                        HOOK #1
                      </div>

                      {/* Yellow Detected Moment 2 */}
                      <div
                        className="absolute left-[44%] w-[28%] h-4 bg-[#FFE600] border border-[#0A0A0A] rounded-xs flex items-center justify-center text-[8px] font-black text-[#0A0A0A] shadow-[1px_1px_0px_0px_#FFFFFF]"
                        title="Hook 2"
                      >
                        HIGH RETENTION
                      </div>

                      {/* Yellow Detected Moment 3 */}
                      <div
                        className="absolute left-[78%] w-[18%] h-4 bg-[#FFE600] border border-[#0A0A0A] rounded-xs flex items-center justify-center text-[8px] font-black text-[#0A0A0A] shadow-[1px_1px_0px_0px_#FFFFFF]"
                        title="Hook 3"
                      >
                        STORY #3
                      </div>

                      {/* Pink Playhead with Marker */}
                      <div className="absolute left-[54%] top-0 bottom-0 w-[2px] bg-[#FF2E63] z-10">
                        <div className="w-2.5 h-2.5 -ml-[4px] bg-[#FF2E63] rotate-45 border border-white" />
                      </div>
                    </div>
                  </div>

                  {/* Contextual Transcript Pill */}
                  <div className="mt-2.5 pt-2 border-t border-neutral-800 flex items-center justify-between text-[10px] font-mono text-neutral-400">
                    <span className="truncate">&ldquo;This changes everything about...&rdquo;</span>
                    <span className="text-[#FFE600] font-bold shrink-0 ml-1">SYNC: 100%</span>
                  </div>
                </div>
              </div>
            </article>

            {/* ================= STEP 03 ================= */}
            <article className="group relative flex flex-col justify-between rounded-xl bg-white border-2 border-[#0A0A0A] p-6 sm:p-7 shadow-[5px_5px_0px_0px_#0A0A0A] hover:-translate-y-1.5 hover:shadow-[7px_7px_0px_0px_#0A0A0A] transition-all duration-200">
              <div>
                {/* Step Top Bar: Number & Category Tape */}
                <div className="flex items-center justify-between mb-5">
                  <div className="flex items-center gap-2">
                    <span className="w-10 h-10 rounded-lg bg-[#FFE600] border-2 border-[#0A0A0A] flex items-center justify-center font-mono font-black text-base text-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A]">
                      03
                    </span>
                    <span className="font-mono text-xs font-black uppercase text-neutral-500">
                      STEP // 03
                    </span>
                  </div>
                  <span className="px-2.5 py-1 rounded font-mono text-[11px] font-black uppercase bg-neutral-100 text-[#0A0A0A] border border-[#0A0A0A]">
                    OUTPUT QUEUE
                  </span>
                </div>

                {/* Step Title & Description */}
                <h3 className="text-xl sm:text-2xl font-black text-[#0A0A0A] group-hover:text-[#FF2E63] transition-colors tracking-tight">
                  Your Shorts Are Ready.
                </h3>
                <p className="mt-2.5 text-sm text-neutral-600 font-medium leading-relaxed">
                  Preview your selected clips, review subtitles, and export your videos in vertical 9:16 format.
                </p>
              </div>

              {/* Step 03 Visual: Three vertical clip previews, MP4 badge, 9:16 badge, download icon, yellow export-ready label */}
              <div className="mt-6 pt-5 border-t-2 border-[#0A0A0A]/10">
                <div className="p-3.5 rounded-lg bg-[#F5F5F5] border-2 border-[#0A0A0A]">
                  {/* Export Header Status */}
                  <div className="flex items-center justify-between text-[11px] font-mono mb-2.5">
                    <span className="px-2 py-0.5 rounded bg-[#FFE600] text-[#0A0A0A] font-black text-[10px] border border-[#0A0A0A]">
                      EXPORT-READY
                    </span>
                    <div className="flex items-center gap-1">
                      <span className="px-1.5 py-0.5 rounded bg-[#0A0A0A] text-white font-mono text-[9px] font-black">
                        MP4
                      </span>
                      <span className="px-1.5 py-0.5 rounded bg-[#FF2E63] text-white font-mono text-[9px] font-black">
                        9:16
                      </span>
                    </div>
                  </div>

                  {/* 3 Vertical Clip Previews Dock */}
                  <div className="grid grid-cols-3 gap-2 mb-3">
                    {/* Clip Preview 1 */}
                    <div className="relative aspect-[9/14] bg-[#0A0A0A] rounded-md border-2 border-[#0A0A0A] overflow-hidden flex flex-col justify-between p-1 shadow-[2px_2px_0px_0px_#0A0A0A]">
                      <div className="flex justify-between items-center text-[7px] font-mono text-white">
                        <span className="bg-[#FF2E63] px-1 rounded-xs font-black">01</span>
                        <span>0:42</span>
                      </div>
                      <div className="flex items-center justify-center my-auto">
                        <div className="w-5 h-5 rounded-full bg-white/20 border border-white flex items-center justify-center text-white">
                          <Play className="w-2.5 h-2.5 fill-white text-white ml-0.5" />
                        </div>
                      </div>
                      <div className="text-[7px] font-black text-center bg-[#FFE600] text-[#0A0A0A] rounded-xs py-0.5">
                        SCORE 98
                      </div>
                    </div>

                    {/* Clip Preview 2 */}
                    <div className="relative aspect-[9/14] bg-[#0A0A0A] rounded-md border-2 border-[#0A0A0A] overflow-hidden flex flex-col justify-between p-1 shadow-[2px_2px_0px_0px_#0A0A0A]">
                      <div className="flex justify-between items-center text-[7px] font-mono text-white">
                        <span className="bg-[#FFE600] text-[#0A0A0A] px-1 rounded-xs font-black">02</span>
                        <span>0:58</span>
                      </div>
                      <div className="flex items-center justify-center my-auto">
                        <div className="w-5 h-5 rounded-full bg-white/20 border border-white flex items-center justify-center text-white">
                          <Play className="w-2.5 h-2.5 fill-white text-white ml-0.5" />
                        </div>
                      </div>
                      <div className="text-[7px] font-black text-center bg-[#FFE600] text-[#0A0A0A] rounded-xs py-0.5">
                        SCORE 95
                      </div>
                    </div>

                    {/* Clip Preview 3 */}
                    <div className="relative aspect-[9/14] bg-[#0A0A0A] rounded-md border-2 border-[#0A0A0A] overflow-hidden flex flex-col justify-between p-1 shadow-[2px_2px_0px_0px_#0A0A0A]">
                      <div className="flex justify-between items-center text-[7px] font-mono text-white">
                        <span className="bg-[#FF2E63] px-1 rounded-xs font-black">03</span>
                        <span>0:35</span>
                      </div>
                      <div className="flex items-center justify-center my-auto">
                        <div className="w-5 h-5 rounded-full bg-white/20 border border-white flex items-center justify-center text-white">
                          <Play className="w-2.5 h-2.5 fill-white text-white ml-0.5" />
                        </div>
                      </div>
                      <div className="text-[7px] font-black text-center bg-[#FFE600] text-[#0A0A0A] rounded-xs py-0.5">
                        SCORE 92
                      </div>
                    </div>
                  </div>

                  {/* Download Action Strip */}
                  <div className="w-full py-1.5 px-2 rounded bg-[#0A0A0A] text-white flex items-center justify-between text-[10px] font-mono font-bold shadow-[2px_2px_0px_0px_#FF2E63]">
                    <span className="flex items-center gap-1 text-[#FFE600]">
                      <Check className="w-3 h-3 text-[#FFE600] stroke-[3]" /> BATCH READY
                    </span>
                    <span className="flex items-center gap-1 text-white bg-[#FF2E63] px-2 py-0.5 rounded text-[9px] font-black">
                      <Download className="w-3 h-3" /> DOWNLOAD ALL
                    </span>
                  </div>
                </div>
              </div>
            </article>
          </div>

          {/* Workflow Bottom Summary Tape Banner */}
          <div className="mt-12 sm:mt-16 p-4 sm:p-5 rounded-xl bg-[#0A0A0A] text-white border-2 border-[#0A0A0A] shadow-[5px_5px_0px_0px_#FFE600] flex flex-col sm:flex-row items-center justify-between gap-4">
            <div className="flex items-center gap-3 text-center sm:text-left">
              <div className="w-10 h-10 rounded-lg bg-[#FFE600] border-2 border-white flex items-center justify-center text-[#0A0A0A] shrink-0 font-bold shadow-[2px_2px_0px_0px_#FFFFFF]">
                <Film className="w-5 h-5 text-[#0A0A0A]" />
              </div>
              <div>
                <p className="font-mono text-xs font-black uppercase text-[#FFE600] tracking-wider">
                  FASTEST TIME-TO-PUBLISH
                </p>
                <p className="text-sm font-bold text-white">
                  A 60-minute video typically yields 5 to 10 high-retention vertical clips in under 3 minutes.
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2 font-mono text-xs font-bold text-neutral-300 bg-neutral-900 px-3 py-1.5 rounded-lg border border-neutral-700 shrink-0">
              <span className="w-2 h-2 rounded-full bg-[#FF2E63] animate-pulse" />
              <span>NLE-READY 9:16 TIMELINE</span>
            </div>
          </div>
        </div>
      </Container>
    </section>
  )
}

export default HowItWorks
