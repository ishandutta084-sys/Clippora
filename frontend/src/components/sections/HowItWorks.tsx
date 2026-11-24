import {
  Upload,
  BrainCircuit,
  Scissors,
  Download,
  Sparkles,
  ArrowRight,
  Wand2,
  Check,
} from 'lucide-react'
import { Container } from '../ui/Container'

interface Step {
  number: string
  title: string
  description: string
  icon: typeof Upload
  tag: string
  accentColor: string
  tapeText: string
  meta: string
}

const steps: Step[] = [
  {
    number: '01',
    title: 'Upload Your Video',
    description: 'Upload a video file or provide a supported YouTube link.',
    icon: Upload,
    tag: 'SOURCE INPUT',
    accentColor: '#FFE600',
    tapeText: 'MP4 / MOV / URL',
    meta: 'Up to 4K resolution',
  },
  {
    number: '02',
    title: 'AI Finds the Moments',
    description: 'Clippora transcribes and analyzes your content to identify potentially engaging moments.',
    icon: BrainCircuit,
    tag: 'TRANSCRIPT SCAN',
    accentColor: '#FF2E63',
    tapeText: 'VIRALITY ANALYSIS',
    meta: 'Whisper-powered sync',
  },
  {
    number: '03',
    title: 'Generate Your Shorts',
    description: 'Transform selected moments into vertical clips with synchronized subtitles.',
    icon: Scissors,
    tag: 'SMART EDIT',
    accentColor: '#FFE600',
    tapeText: '9:16 VERTICAL CROP',
    meta: 'Auto speaker framing',
  },
  {
    number: '04',
    title: 'Preview & Export',
    description: 'Review your clips, make adjustments, and download your creations.',
    icon: Download,
    tag: 'OUTPUT QUEUE',
    accentColor: '#FF2E63',
    tapeText: 'READY TO POST',
    meta: 'TikTok &bull; Reels &bull; Shorts',
  },
]

export const HowItWorks = () => {
  return (
    <section id="how-it-works" className="relative py-20 md:py-28 bg-white border-t-3 border-[#0A0A0A] overflow-hidden">
      <Container size="default">
        {/* Section Header */}
        <div className="flex flex-col items-center text-center max-w-3xl mx-auto mb-16 md:mb-24">
          {/* Section Badge */}
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-md bg-[#FFE600] text-[#0A0A0A] border-2 border-[#0A0A0A] shadow-[3px_3px_0px_0px_#0A0A0A] text-xs font-mono font-black tracking-wider uppercase mb-5 -rotate-1">
            <Sparkles className="w-3.5 h-3.5 text-[#FF2E63]" />
            <span>THE WORKFLOW</span>
          </div>

          {/* Headline */}
          <h2 className="text-3xl sm:text-5xl md:text-6xl font-black tracking-tight text-[#0A0A0A] leading-[1.12]">
            From Long Video to{' '}
            <span className="inline-block bg-[#FFE600] text-[#0A0A0A] px-3 sm:px-4 py-0.5 border-2 border-[#0A0A0A] shadow-[4px_4px_0px_0px_#0A0A0A] -rotate-1">
              Ready-to-Post
            </span>{' '}
            <span className="text-[#FF2E63]">Shorts.</span>
          </h2>

          {/* Supporting Text */}
          <p className="mt-5 text-base sm:text-lg text-neutral-700 font-medium max-w-2xl leading-relaxed">
            Four simple steps take your content from a long recording to short-form videos
            ready for your audience.
          </p>
        </div>

        {/* Timeline Track Architecture */}
        <div className="relative max-w-6xl mx-auto">
          {/* Desktop Connecting Horizontal Timeline Bar */}
          <div
            aria-hidden="true"
            className="hidden lg:block absolute top-[52px] left-[6%] right-[6%] h-[4px] bg-[#0A0A0A] z-0"
          >
            {/* Timeline Tick Markers */}
            <div className="flex justify-between w-full -top-1.5 relative">
              <span className="w-2.5 h-2.5 rounded-full bg-[#FF2E63] border-2 border-[#0A0A0A]" />
              <span className="w-2.5 h-2.5 rounded-full bg-[#FFE600] border-2 border-[#0A0A0A]" />
              <span className="w-2.5 h-2.5 rounded-full bg-[#FF2E63] border-2 border-[#0A0A0A]" />
              <span className="w-2.5 h-2.5 rounded-full bg-[#FFE600] border-2 border-[#0A0A0A]" />
            </div>
          </div>

          {/* Steps Grid: 4 Columns on Desktop, 2 on Tablet, 1 on Mobile */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 sm:gap-8 relative z-10">
            {steps.map((step, idx) => {
              const Icon = step.icon

              return (
                <div
                  key={step.number}
                  className="group relative flex flex-col justify-between rounded-2xl bg-white border-3 border-[#0A0A0A] p-6 shadow-[6px_6px_0px_0px_#0A0A0A] hover:-translate-y-1.5 hover:shadow-[8px_8px_0px_0px_#FF2E63] transition-all duration-200"
                >
                  <div>
                    {/* Top Step Number Header Node */}
                    <div className="flex items-center justify-between mb-5">
                      {/* Step Number Badge */}
                      <div className="flex items-center gap-1.5">
                        <span
                          className={`w-9 h-9 rounded-lg border-2 border-[#0A0A0A] flex items-center justify-center font-mono font-black text-sm shadow-[2px_2px_0px_0px_#0A0A0A] ${
                            idx % 2 === 0
                              ? 'bg-[#FFE600] text-[#0A0A0A]'
                              : 'bg-[#FF2E63] text-white'
                          }`}
                        >
                          {step.number}
                        </span>
                        <span className="font-mono text-[10px] font-bold text-neutral-400">
                          PHASE // {step.number}
                        </span>
                      </div>

                      {/* Directional Step Arrow for Desktop */}
                      {idx < steps.length - 1 && (
                        <div className="hidden lg:flex w-7 h-7 rounded-full bg-neutral-100 border border-[#0A0A0A] items-center justify-center text-[#0A0A0A] group-hover:bg-[#FF2E63] group-hover:text-white transition-colors">
                          <ArrowRight className="w-3.5 h-3.5" />
                        </div>
                      )}
                    </div>

                    {/* Step Icon Container */}
                    <div className="w-14 h-14 rounded-xl bg-neutral-50 border-2 border-[#0A0A0A] flex items-center justify-center text-[#0A0A0A] mb-5 shadow-[3px_3px_0px_0px_#0A0A0A] group-hover:bg-[#0A0A0A] group-hover:text-white transition-all duration-200">
                      <Icon className="w-7 h-7" />
                    </div>

                    {/* Tape Tag */}
                    <div className="mb-2.5">
                      <span className="inline-block px-2 py-0.5 rounded font-mono text-[10px] font-black uppercase tracking-wider bg-neutral-100 text-[#0A0A0A] border border-[#0A0A0A]">
                        {step.tapeText}
                      </span>
                    </div>

                    {/* Step Title */}
                    <h3 className="text-lg font-black text-[#0A0A0A] group-hover:text-[#FF2E63] transition-colors tracking-tight">
                      {step.title}
                    </h3>

                    {/* Description */}
                    <p className="mt-2 text-xs sm:text-sm text-neutral-600 font-medium leading-relaxed">
                      {step.description}
                    </p>
                  </div>

                  {/* Bottom Metadata Ribbon */}
                  <div className="mt-6 pt-3.5 border-t-2 border-[#0A0A0A] flex items-center justify-between text-[11px] font-mono font-bold text-neutral-500">
                    <span className="flex items-center gap-1 text-[#0A0A0A]">
                      <Check className="w-3 h-3 text-[#FF2E63] stroke-[3]" />
                      <span>{step.tag}</span>
                    </span>
                    <span className="text-[10px] text-neutral-400">
                      {step.meta}
                    </span>
                  </div>
                </div>
              )
            })}
          </div>

          {/* Workflow Bottom Summary Tape Banner */}
          <div className="mt-12 sm:mt-16 p-4 sm:p-5 rounded-2xl bg-[#0A0A0A] text-white border-3 border-[#0A0A0A] shadow-[6px_6px_0px_0px_#FFE600] flex flex-col sm:flex-row items-center justify-between gap-4">
            <div className="flex items-center gap-3 text-center sm:text-left">
              <div className="w-10 h-10 rounded-xl bg-[#FFE600] border-2 border-white flex items-center justify-center text-[#0A0A0A] shrink-0 font-bold shadow-[2px_2px_0px_0px_#FFFFFF]">
                <Wand2 className="w-5 h-5" />
              </div>
              <div>
                <p className="font-mono text-xs font-black uppercase text-[#FFE600] tracking-wider">
                  RAPID TIME-TO-PUBLISH
                </p>
                <p className="text-sm font-bold text-white">
                  A 60-minute podcast typically yields 5 to 10 high-retention clips in under 3 minutes.
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2 font-mono text-xs font-bold text-neutral-300 bg-neutral-900 px-3 py-1.5 rounded-lg border border-neutral-700 shrink-0">
              <span className="w-2 h-2 rounded-full bg-[#FF2E63] animate-ping" />
              <span>NLE-COMPATIBLE WORKFLOW</span>
            </div>
          </div>
        </div>
      </Container>
    </section>
  )
}

export default HowItWorks
