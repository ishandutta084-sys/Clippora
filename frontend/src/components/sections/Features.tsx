import {
  BrainCircuit,
  AudioLines,
  Zap,
  Subtitles,
  Smartphone,
  Layers,
  Sparkles,
  Check,
  Scissors,
  Clock,
  TrendingUp,
} from 'lucide-react'
import { Container } from '../ui/Container'

export const Features = () => {
  return (
    <section id="features" className="relative py-20 md:py-28 bg-white border-t-3 border-[#0A0A0A] overflow-hidden">
      <Container size="default">
        {/* Section Header */}
        <div className="flex flex-col items-center text-center max-w-3xl mx-auto mb-14 md:mb-20">
          {/* Section Badge */}
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-md bg-[#FFE600] text-[#0A0A0A] border-2 border-[#0A0A0A] shadow-[3px_3px_0px_0px_#0A0A0A] text-xs font-mono font-black tracking-wider uppercase mb-5 -rotate-1">
            <Sparkles className="w-3.5 h-3.5 text-[#FF2E63]" />
            <span>WHAT CLIPPORA CAN DO</span>
          </div>

          {/* Heading */}
          <h2 className="text-3xl sm:text-5xl md:text-6xl font-black tracking-tight text-[#0A0A0A] leading-[1.12]">
            Everything You Need to{' '}
            <span className="inline-block bg-[#FF2E63] text-white px-3 sm:px-4 py-0.5 border-2 border-[#0A0A0A] shadow-[4px_4px_0px_0px_#0A0A0A] -rotate-1">
              Create Better Shorts.
            </span>
          </h2>

          {/* Supporting Text */}
          <p className="mt-5 text-base sm:text-lg text-neutral-700 font-medium max-w-2xl leading-relaxed">
            From discovering the perfect moment to preparing your clips for publishing,
            Clippora simplifies the entire workflow.
          </p>
        </div>

        {/* 6 High-Contrast Black Feature Cards Grid */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 lg:gap-8 max-w-6xl mx-auto">
          {/* Card 1: AI Moment Detection */}
          <article className="group relative flex flex-col justify-between rounded-2xl bg-[#0A0A0A] text-white border-3 border-[#0A0A0A] p-6 sm:p-7 shadow-[6px_6px_0px_0px_#FFE600] hover:-translate-y-1.5 hover:shadow-[8px_8px_0px_0px_#FFE600] transition-all duration-200">
            <div>
              {/* Header: Icon & Tape Tag */}
              <div className="flex items-center justify-between gap-3 mb-5">
                <div className="w-12 h-12 rounded-xl bg-[#FF2E63] border-2 border-white flex items-center justify-center text-white shadow-[2px_2px_0px_0px_#FFFFFF] group-hover:scale-105 transition-transform">
                  <BrainCircuit className="w-6 h-6" />
                </div>
                <span className="text-[11px] font-mono font-black bg-[#FFE600] text-[#0A0A0A] px-2.5 py-1 rounded border border-[#0A0A0A]">
                  TAPE 01 // ANALYSIS
                </span>
              </div>

              {/* Title & Description */}
              <h3 className="text-xl font-black text-white group-hover:text-[#FFE600] transition-colors tracking-tight">
                AI Moment Detection
              </h3>
              <p className="mt-2.5 text-sm text-neutral-300 font-medium leading-relaxed">
                Automatically analyzes transcripts to identify potentially engaging moments and conversational highlights across hours of footage.
              </p>
            </div>

            {/* Custom Micro-Visual: Transcript Highlight */}
            <div className="mt-6 pt-4 border-t border-neutral-800">
              <div className="p-2.5 rounded-lg bg-neutral-900 border border-neutral-800 text-[11px] font-mono leading-relaxed">
                <div className="flex items-center justify-between text-neutral-500 text-[10px] pb-1 border-b border-neutral-800 mb-1.5">
                  <span className="flex items-center gap-1">
                    <Scissors className="w-3 h-3 text-[#FF2E63]" /> TRANSCRIPT PARSER
                  </span>
                  <span className="text-[#FFE600]">98.2% CONFIDENCE</span>
                </div>
                <span className="text-neutral-400">&ldquo;The real inflection happened when we &rdquo;</span>
                <span className="bg-[#FFE600] text-[#0A0A0A] px-1 py-0.5 rounded font-bold">
                  stopped manual editing
                </span>
                <span className="text-neutral-400">&hellip;&ldquo;</span>
              </div>
            </div>
          </article>

          {/* Card 2: Smart Transcription */}
          <article className="group relative flex flex-col justify-between rounded-2xl bg-[#0A0A0A] text-white border-3 border-[#0A0A0A] p-6 sm:p-7 shadow-[6px_6px_0px_0px_#FF2E63] hover:-translate-y-1.5 hover:shadow-[8px_8px_0px_0px_#FF2E63] transition-all duration-200">
            <div>
              {/* Header: Icon & Tape Tag */}
              <div className="flex items-center justify-between gap-3 mb-5">
                <div className="w-12 h-12 rounded-xl bg-[#FFE600] border-2 border-white flex items-center justify-center text-[#0A0A0A] shadow-[2px_2px_0px_0px_#FFFFFF] group-hover:scale-105 transition-transform">
                  <AudioLines className="w-6 h-6" />
                </div>
                <span className="text-[11px] font-mono font-black bg-[#FF2E63] text-white px-2.5 py-1 rounded border border-[#0A0A0A]">
                  TAPE 02 // WHISPER
                </span>
              </div>

              {/* Title & Description */}
              <h3 className="text-xl font-black text-white group-hover:text-[#FF2E63] transition-colors tracking-tight">
                Smart Transcription
              </h3>
              <p className="mt-2.5 text-sm text-neutral-300 font-medium leading-relaxed">
                Converts speech into timestamped text to support accurate clip selection, sentence-level trimming, and searchable content archives.
              </p>
            </div>

            {/* Custom Micro-Visual: Timestamped Waveform */}
            <div className="mt-6 pt-4 border-t border-neutral-800">
              <div className="p-2.5 rounded-lg bg-neutral-900 border border-neutral-800 text-[11px] font-mono">
                <div className="flex items-center justify-between text-[10px] text-neutral-400 mb-1.5">
                  <span className="text-[#FFE600] font-bold">00:04:18.240</span>
                  <span className="text-[#FF2E63] font-bold">SYNC: 100%</span>
                </div>
                {/* Mini audio visualizer bar */}
                <div className="flex items-center gap-[2px] h-5 opacity-90">
                  {[20, 50, 80, 40, 95, 60, 30, 85, 100, 70, 45, 90, 60, 30, 75, 95, 40].map((h, i) => (
                    <div
                      key={i}
                      style={{ height: `${h}%` }}
                      className={`w-full rounded-xs ${i >= 6 && i <= 12 ? 'bg-[#FF2E63]' : 'bg-[#FFE600]'}`}
                    />
                  ))}
                </div>
              </div>
            </div>
          </article>

          {/* Card 3: Viral Hook Detection */}
          <article className="group relative flex flex-col justify-between rounded-2xl bg-[#0A0A0A] text-white border-3 border-[#0A0A0A] p-6 sm:p-7 shadow-[6px_6px_0px_0px_#FFE600] hover:-translate-y-1.5 hover:shadow-[8px_8px_0px_0px_#FFE600] transition-all duration-200">
            <div>
              {/* Header: Icon & Tape Tag */}
              <div className="flex items-center justify-between gap-3 mb-5">
                <div className="w-12 h-12 rounded-xl bg-[#FF2E63] border-2 border-white flex items-center justify-center text-white shadow-[2px_2px_0px_0px_#FFFFFF] group-hover:scale-105 transition-transform">
                  <Zap className="w-6 h-6" />
                </div>
                <span className="text-[11px] font-mono font-black bg-[#FFE600] text-[#0A0A0A] px-2.5 py-1 rounded border border-[#0A0A0A]">
                  TAPE 03 // HOOKS
                </span>
              </div>

              {/* Title & Description */}
              <h3 className="text-xl font-black text-white group-hover:text-[#FFE600] transition-colors tracking-tight">
                Viral Hook Detection
              </h3>
              <p className="mt-2.5 text-sm text-neutral-300 font-medium leading-relaxed">
                Highlights curiosity-driven openings, emotional moments, and strong storytelling segments that keep audiences hooked past the 3-second mark.
              </p>
            </div>

            {/* Custom Micro-Visual: Spike Gauge */}
            <div className="mt-6 pt-4 border-t border-neutral-800">
              <div className="p-2.5 rounded-lg bg-neutral-900 border border-neutral-800 text-[11px] font-mono">
                <div className="flex items-center justify-between mb-1.5">
                  <span className="text-neutral-400 text-[10px] flex items-center gap-1">
                    <TrendingUp className="w-3 h-3 text-[#FFE600]" /> HOOK RETENTION
                  </span>
                  <span className="text-[#FF2E63] font-bold text-xs">98 / 100</span>
                </div>
                <div className="w-full h-2 rounded-full bg-neutral-800 overflow-hidden flex">
                  <div className="h-full bg-gradient-to-r from-[#FFE600] to-[#FF2E63] w-[98%]" />
                </div>
              </div>
            </div>
          </article>

          {/* Card 4: Auto Subtitles */}
          <article className="group relative flex flex-col justify-between rounded-2xl bg-[#0A0A0A] text-white border-3 border-[#0A0A0A] p-6 sm:p-7 shadow-[6px_6px_0px_0px_#FF2E63] hover:-translate-y-1.5 hover:shadow-[8px_8px_0px_0px_#FF2E63] transition-all duration-200">
            <div>
              {/* Header: Icon & Tape Tag */}
              <div className="flex items-center justify-between gap-3 mb-5">
                <div className="w-12 h-12 rounded-xl bg-[#FFE600] border-2 border-white flex items-center justify-center text-[#0A0A0A] shadow-[2px_2px_0px_0px_#FFFFFF] group-hover:scale-105 transition-transform">
                  <Subtitles className="w-6 h-6" />
                </div>
                <span className="text-[11px] font-mono font-black bg-[#FF2E63] text-white px-2.5 py-1 rounded border border-[#0A0A0A]">
                  TAPE 04 // CAPTIONS
                </span>
              </div>

              {/* Title & Description */}
              <h3 className="text-xl font-black text-white group-hover:text-[#FF2E63] transition-colors tracking-tight">
                Auto Subtitles
              </h3>
              <p className="mt-2.5 text-sm text-neutral-300 font-medium leading-relaxed">
                Generates synchronized subtitles from the actual video transcript with social-ready animated presets and keyword highlights.
              </p>
            </div>

            {/* Custom Micro-Visual: Animated Caption Display */}
            <div className="mt-6 pt-4 border-t border-neutral-800">
              <div className="p-2.5 rounded-lg bg-black border border-neutral-800 text-center">
                <span className="text-xs font-black uppercase text-white tracking-wide">
                  Master the prompt.{' '}
                  <span className="bg-[#FFE600] text-[#0A0A0A] px-1 py-0.5 rounded font-black">
                    10X RESULTS.
                  </span>
                </span>
              </div>
            </div>
          </article>

          {/* Card 5: Smart Vertical Cropping */}
          <article className="group relative flex flex-col justify-between rounded-2xl bg-[#0A0A0A] text-white border-3 border-[#0A0A0A] p-6 sm:p-7 shadow-[6px_6px_0px_0px_#FFE600] hover:-translate-y-1.5 hover:shadow-[8px_8px_0px_0px_#FFE600] transition-all duration-200">
            <div>
              {/* Header: Icon & Tape Tag */}
              <div className="flex items-center justify-between gap-3 mb-5">
                <div className="w-12 h-12 rounded-xl bg-[#FF2E63] border-2 border-white flex items-center justify-center text-white shadow-[2px_2px_0px_0px_#FFFFFF] group-hover:scale-105 transition-transform">
                  <Smartphone className="w-6 h-6" />
                </div>
                <span className="text-[11px] font-mono font-black bg-[#FFE600] text-[#0A0A0A] px-2.5 py-1 rounded border border-[#0A0A0A]">
                  TAPE 05 // 9:16 CROP
                </span>
              </div>

              {/* Title & Description */}
              <h3 className="text-xl font-black text-white group-hover:text-[#FFE600] transition-colors tracking-tight">
                Smart Vertical Cropping
              </h3>
              <p className="mt-2.5 text-sm text-neutral-300 font-medium leading-relaxed">
                Prepares landscape footage for vertical short-form formats, intelligently tracking and centering the active speaker in a 9:16 canvas.
              </p>
            </div>

            {/* Custom Micro-Visual: Aspect Ratio Wireframe */}
            <div className="mt-6 pt-4 border-t border-neutral-800">
              <div className="p-2.5 rounded-lg bg-neutral-900 border border-neutral-800 flex items-center justify-between text-[11px] font-mono">
                <div className="flex items-center gap-2">
                  <span className="px-1.5 py-0.5 rounded bg-neutral-800 text-neutral-400 text-[10px]">
                    16:9 RAW
                  </span>
                  <span className="text-[#FF2E63] font-bold">&rarr;</span>
                  <span className="px-1.5 py-0.5 rounded bg-[#FF2E63] text-white text-[10px] font-bold">
                    9:16 VERTICAL
                  </span>
                </div>
                <span className="text-[#FFE600] text-[10px] font-bold">SPEAKER LOCKED</span>
              </div>
            </div>
          </article>

          {/* Card 6: Batch Clip Generation */}
          <article className="group relative flex flex-col justify-between rounded-2xl bg-[#0A0A0A] text-white border-3 border-[#0A0A0A] p-6 sm:p-7 shadow-[6px_6px_0px_0px_#FF2E63] hover:-translate-y-1.5 hover:shadow-[8px_8px_0px_0px_#FF2E63] transition-all duration-200">
            <div>
              {/* Header: Icon & Tape Tag */}
              <div className="flex items-center justify-between gap-3 mb-5">
                <div className="w-12 h-12 rounded-xl bg-[#FFE600] border-2 border-white flex items-center justify-center text-[#0A0A0A] shadow-[2px_2px_0px_0px_#FFFFFF] group-hover:scale-105 transition-transform">
                  <Layers className="w-6 h-6" />
                </div>
                <span className="text-[11px] font-mono font-black bg-[#FF2E63] text-white px-2.5 py-1 rounded border border-[#0A0A0A]">
                  TAPE 06 // WORKFLOW
                </span>
              </div>

              {/* Title & Description */}
              <h3 className="text-xl font-black text-white group-hover:text-[#FF2E63] transition-colors tracking-tight">
                Batch Clip Generation
              </h3>
              <p className="mt-2.5 text-sm text-neutral-300 font-medium leading-relaxed">
                Organizes multiple clip-generation tasks into a controlled processing workflow, producing multiple ready-to-publish shorts simultaneously.
              </p>
            </div>

            {/* Custom Micro-Visual: Batch Pipeline Slots */}
            <div className="mt-6 pt-4 border-t border-neutral-800">
              <div className="grid grid-cols-4 gap-1.5 text-center font-mono text-[10px] font-bold">
                <div className="p-1 rounded bg-neutral-900 border border-neutral-700 text-[#FFE600] flex items-center justify-center gap-0.5">
                  <Check className="w-2.5 h-2.5 text-[#FFE600]" /> 01
                </div>
                <div className="p-1 rounded bg-neutral-900 border border-neutral-700 text-[#FFE600] flex items-center justify-center gap-0.5">
                  <Check className="w-2.5 h-2.5 text-[#FFE600]" /> 02
                </div>
                <div className="p-1 rounded bg-neutral-900 border border-neutral-700 text-[#FFE600] flex items-center justify-center gap-0.5">
                  <Check className="w-2.5 h-2.5 text-[#FFE600]" /> 03
                </div>
                <div className="p-1 rounded bg-[#FF2E63] text-white flex items-center justify-center gap-0.5">
                  <Clock className="w-2.5 h-2.5 text-white" /> 04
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
