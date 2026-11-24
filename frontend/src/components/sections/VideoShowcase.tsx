import { useState } from 'react'
import {
  Play,
  Pause,
  Sparkles,
  Flame,
  Clock,
  Volume2,
  Maximize2,
  CheckCircle2,
  Share2,
  Film,
  Sliders,
} from 'lucide-react'
import { Container } from '../ui/Container'

interface Clip {
  id: string
  title: string
  duration: string
  score: number
  subtitle: string
  highlightWord: string
  hookType: string
  aspect: string
}

const generatedClips: Clip[] = [
  {
    id: 'clip-1',
    title: 'The AI Revolution Nobody Expected',
    duration: '00:28',
    score: 98,
    subtitle: 'The biggest breakthroughs won’t come from bigger models, but ',
    highlightWord: 'smarter agents.',
    hookType: 'Contrarian Hook',
    aspect: '9:16 Vertical',
  },
  {
    id: 'clip-2',
    title: 'This Changes Everything',
    duration: '00:19',
    score: 94,
    subtitle: 'When you automate repetitive tasks, creative velocity goes ',
    highlightWord: '10x instantly.',
    hookType: 'High Retention',
    aspect: '9:16 Vertical',
  },
  {
    id: 'clip-3',
    title: 'The Future Is Already Here',
    duration: '00:24',
    score: 91,
    subtitle: 'The real question is not if AI changes content, but how fast you ',
    highlightWord: 'adapt to it.',
    hookType: 'Story Climax',
    aspect: '9:16 Vertical',
  },
]

export const VideoShowcase = () => {
  const [isPlaying, setIsPlaying] = useState(false)
  const [activeClip, setActiveClip] = useState<string | null>(null)

  return (
    <section id="product" className="relative py-20 md:py-32 bg-white border-t-3 border-[#0A0A0A] overflow-hidden">
      <Container size="default">
        {/* Section Header */}
        <div className="flex flex-col items-center text-center max-w-3xl mx-auto mb-14 md:mb-20">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-md bg-[#FFE600] text-[#0A0A0A] border-2 border-[#0A0A0A] shadow-[3px_3px_0px_0px_#0A0A0A] text-xs font-mono font-black tracking-wider uppercase mb-5 -rotate-1">
            <Sparkles className="w-3.5 h-3.5 text-[#FF2E63]" />
            <span>THE CLIPPORA DIFFERENCE</span>
          </div>

          <h2 className="text-3xl sm:text-5xl md:text-6xl font-black tracking-tight text-[#0A0A0A] leading-[1.12]">
            One Long Video.{' '}
            <span className="inline-block bg-[#FF2E63] text-white px-3 sm:px-4 py-0.5 border-2 border-[#0A0A0A] shadow-[4px_4px_0px_0px_#0A0A0A] rotate-1">
              Endless Viral Possibilities.
            </span>
          </h2>

          <p className="mt-5 text-base sm:text-lg text-neutral-700 font-medium max-w-2xl leading-relaxed">
            Turn hours of raw footage into a collection of engaging, ready-to-publish
            short-form videos. Let Clippora find the moments worth watching.
          </p>
        </div>

        {/* AI Analysis Status Ribbon */}
        <div className="mb-8 p-3.5 sm:p-4 rounded-xl bg-[#F5F5F5] border-2 border-[#0A0A0A] shadow-[4px_4px_0px_0px_#0A0A0A] flex flex-wrap items-center justify-between gap-4 text-xs font-mono font-bold">
          <div className="flex items-center gap-3">
            <span className="flex h-3 w-3 relative">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-[#FF2E63] opacity-75" />
              <span className="relative inline-flex rounded-full h-3 w-3 bg-[#FF2E63]" />
            </span>
            <span className="font-black text-[#0A0A0A] uppercase tracking-wider">Analyzing video</span>
            <span className="text-neutral-400 hidden sm:inline">&bull;</span>
            <span className="text-neutral-600 hidden sm:inline font-medium">Deep Transcript & Audio Pacing Scan</span>
          </div>

          <div className="flex flex-wrap items-center gap-3 sm:gap-5 text-[#0A0A0A]">
            <div className="flex items-center gap-1.5 bg-white px-3 py-1 rounded border border-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A]">
              <Clock className="w-3.5 h-3.5 text-[#FF2E63]" />
              <span>48 minutes processed</span>
            </div>
            <div className="flex items-center gap-1.5 bg-[#FFE600] text-[#0A0A0A] px-3 py-1 rounded border border-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A] font-black">
              <Sparkles className="w-3.5 h-3.5 text-[#FF2E63]" />
              <span>12 promising moments discovered</span>
            </div>
            <div className="hidden lg:flex items-center gap-1.5 text-[#0A0A0A]">
              <CheckCircle2 className="w-4 h-4 text-[#FF2E63]" />
              <span>AI Detection Ready</span>
            </div>
          </div>
        </div>

        {/* Studio Workspace Layout */}
        <div className="rounded-2xl p-4 sm:p-6 bg-white border-3 border-[#0A0A0A] shadow-[8px_8px_0px_0px_#0A0A0A]">
          {/* Top Stage Bar with Tape Label */}
          <div className="flex items-center justify-between pb-4 mb-4 border-b-2 border-[#0A0A0A] text-xs font-mono">
            <div className="flex items-center gap-2">
              <Film className="w-4 h-4 text-[#FF2E63]" />
              <span className="font-black text-[#0A0A0A] uppercase">Source Master Video</span>
              <span className="text-neutral-400">/</span>
              <span className="font-bold text-neutral-600">The Future of Artificial Intelligence</span>
            </div>
            <div className="flex items-center gap-3">
              <span className="bg-[#FFE600] text-[#0A0A0A] px-2.5 py-0.5 rounded font-black border border-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A]">
                48:32 TOTAL
              </span>
              <span className="hidden sm:inline-block text-neutral-500 font-bold">1080p 60fps</span>
            </div>
          </div>

          {/* Dual Panel Grid: 16:9 Master Preview + Vertical Clips */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            {/* Left 7 Columns: Landscape 16:9 Video Preview & Timeline */}
            <div className="lg:col-span-7 flex flex-col gap-4">
              {/* 16:9 Master Video Viewport: Black background with white controls */}
              <div className="relative aspect-video rounded-xl bg-[#0A0A0A] border-2 border-[#0A0A0A] overflow-hidden flex flex-col justify-between p-4 group text-white">
                {/* Subtle Grid Texture */}
                <div className="absolute inset-0 bg-[linear-gradient(to_right,#ffffff08_1px,transparent_1px),linear-gradient(to_bottom,#ffffff08_1px,transparent_1px)] bg-[size:20px_20px] opacity-40 pointer-events-none" />

                {/* Top Overlay */}
                <div className="relative z-10 flex items-center justify-between text-xs font-mono">
                  <div className="flex items-center gap-2 px-2.5 py-1 rounded bg-black/80 border border-white/20 text-white font-bold">
                    <span className="w-2 h-2 rounded-full bg-[#FF2E63] animate-pulse" />
                    <span>The Future of Artificial Intelligence</span>
                  </div>
                  <span className="px-2 py-1 rounded bg-black/80 border border-white/20 text-[#FFE600] font-black">
                    18:42 / 48:32
                  </span>
                </div>

                {/* Center Hot Pink Play Button Overlay */}
                <div className="relative z-10 flex items-center justify-center my-auto">
                  <button
                    type="button"
                    onClick={() => setIsPlaying(!isPlaying)}
                    aria-label={isPlaying ? 'Pause master video' : 'Play master video'}
                    className="w-16 h-16 rounded-full bg-[#FF2E63] hover:bg-[#E01E53] hover:scale-105 active:scale-95 text-white flex items-center justify-center shadow-[4px_4px_0px_0px_#FFFFFF] cursor-pointer transition-transform border-2 border-white"
                  >
                    {isPlaying ? (
                      <Pause className="w-6 h-6 fill-current" />
                    ) : (
                      <Play className="w-6 h-6 fill-current translate-x-0.5" />
                    )}
                  </button>
                </div>

                {/* On-Screen Subtitle Simulation with Yellow Highlight */}
                <div className="relative z-10 text-center max-w-md mx-auto">
                  <div className="inline-block px-3.5 py-1.5 rounded-lg bg-black/95 border-2 border-[#FFE600] text-xs sm:text-sm font-bold text-white shadow-[2px_2px_0px_0px_#FFE600]">
                    &ldquo;The models that thrive are the ones{' '}
                    <span className="bg-[#FFE600] text-[#0A0A0A] px-1 rounded font-black">
                      tuned for real creator workflows.
                    </span>
                    &rdquo;
                  </div>
                </div>

                {/* Simulated Playback Controls Bar: White controls */}
                <div className="relative z-10 mt-2 p-2 rounded-lg bg-black/90 border border-white/20 flex items-center justify-between gap-3 text-xs text-white font-mono">
                  <button
                    type="button"
                    onClick={() => setIsPlaying(!isPlaying)}
                    aria-label="Toggle playback"
                    className="hover:text-[#FFE600] transition-colors"
                  >
                    {isPlaying ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4 fill-current" />}
                  </button>

                  {/* Scrubber Progress Bar */}
                  <div className="flex-1 relative h-2 bg-neutral-800 rounded-full overflow-hidden cursor-pointer border border-neutral-700">
                    <div className="absolute left-0 top-0 bottom-0 w-[42%] bg-[#FF2E63]" />
                  </div>

                  <span className="font-bold text-[#FFE600]">18:42</span>

                  <div className="flex items-center gap-2">
                    <Volume2 className="w-4 h-4 hover:text-[#FFE600] cursor-pointer" />
                    <Maximize2 className="w-3.5 h-3.5 hover:text-[#FFE600] cursor-pointer" />
                  </div>
                </div>
              </div>

              {/* Timeline: White/Light-Grey Track with Strong Black Border */}
              <div className="p-3.5 rounded-xl bg-white border-2 border-[#0A0A0A] shadow-[3px_3px_0px_0px_#0A0A0A]">
                <div className="flex items-center justify-between text-xs font-mono font-bold text-[#0A0A0A] mb-2">
                  <div className="flex items-center gap-1.5">
                    <Sliders className="w-3.5 h-3.5 text-[#FF2E63]" />
                    <span>TIMELINE & SPEECH TRACK</span>
                  </div>
                  <span className="text-[#FF2E63]">3 VIRAL SEGMENTS MARKED</span>
                </div>

                {/* Timeline Time Ruler Labels */}
                <div className="flex justify-between text-[10px] font-mono text-neutral-500 pb-1 px-1 border-b border-neutral-200 mb-2">
                  <span>00:00</span>
                  <span>10:00</span>
                  <span>20:00</span>
                  <span>30:00</span>
                  <span>40:00</span>
                  <span>48:32</span>
                </div>

                {/* Multi-Track Waveform Scrubber: Light-Grey Track with Strong Black Border */}
                <div className="relative h-12 w-full bg-[#F5F5F5] rounded-lg overflow-hidden flex items-center px-2 border-2 border-[#0A0A0A]">
                  {/* Waveform Bars */}
                  <div className="w-full flex items-center justify-between gap-[2px]">
                    {[
                      25, 40, 65, 30, 85, 95, 75, 45, 20, 80, 95, 70, 40, 90, 100, 80, 50, 35,
                      60, 80, 95, 90, 45, 70, 85, 100, 75, 55, 85, 100, 65, 45, 25, 55, 75, 95,
                      65, 45, 90, 100, 80, 55, 35, 75, 90, 65, 45, 30, 65, 85, 100, 75, 50, 35,
                    ].map((h, i) => {
                      const isHighlighted =
                        (i >= 8 && i <= 15) || (i >= 22 && i <= 28) || (i >= 38 && i <= 44)
                      return (
                        <div
                          key={i}
                          style={{ height: `${h}%` }}
                          className={`w-full rounded-xs transition-colors ${
                            isHighlighted
                              ? 'bg-[#FFE600] border-t border-[#0A0A0A]'
                              : 'bg-neutral-300'
                          }`}
                        />
                      )
                    })}
                  </div>

                  {/* Selected Timeline Segments: Electric Yellow Highlight */}
                  <div className="absolute left-[16%] w-[14%] top-0 bottom-0 bg-[#FFE600]/40 border-x-2 border-[#0A0A0A] pointer-events-none flex items-start justify-center pt-0.5">
                    <span className="text-[9px] font-mono font-black text-[#0A0A0A] bg-[#FFE600] px-1 rounded-xs border border-[#0A0A0A]">
                      Clip 1
                    </span>
                  </div>
                  <div className="absolute left-[42%] w-[12%] top-0 bottom-0 bg-[#FFE600]/40 border-x-2 border-[#0A0A0A] pointer-events-none flex items-start justify-center pt-0.5">
                    <span className="text-[9px] font-mono font-black text-[#0A0A0A] bg-[#FFE600] px-1 rounded-xs border border-[#0A0A0A]">
                      Clip 2
                    </span>
                  </div>
                  <div className="absolute left-[72%] w-[12%] top-0 bottom-0 bg-[#FFE600]/40 border-x-2 border-[#0A0A0A] pointer-events-none flex items-start justify-center pt-0.5">
                    <span className="text-[9px] font-mono font-black text-[#0A0A0A] bg-[#FFE600] px-1 rounded-xs border border-[#0A0A0A]">
                      Clip 3
                    </span>
                  </div>

                  {/* Hot Pink Timeline Playhead */}
                  <div className="absolute left-[38%] top-0 bottom-0 w-[3px] bg-[#FF2E63] z-10">
                    <div className="w-3 h-2 -ml-1 top-0 bg-[#FFE600] border border-[#0A0A0A]" />
                  </div>
                </div>
              </div>
            </div>

            {/* Right 5 Columns: Generated 9:16 Vertical Clips with White Backgrounds and Strong Black Borders */}
            <div className="lg:col-span-5 flex flex-col gap-3.5">
              <div className="flex items-center justify-between pb-1 text-xs font-mono">
                <span className="font-black text-[#0A0A0A] flex items-center gap-1.5 uppercase tracking-wider">
                  <Flame className="w-4 h-4 text-[#FF2E63] fill-[#FF2E63]" />
                  AI Generated Shorts (9:16)
                </span>
                <span className="text-neutral-500 font-bold">3 Export-Ready</span>
              </div>

              {/* 3 Vertical Clip Cards */}
              {generatedClips.map((clip) => {
                const isActive = activeClip === clip.id

                return (
                  <article
                    key={clip.id}
                    onMouseEnter={() => setActiveClip(clip.id)}
                    onMouseLeave={() => setActiveClip(null)}
                    className={`relative p-3.5 rounded-xl border-2 border-[#0A0A0A] transition-all duration-200 flex gap-3.5 items-center group cursor-pointer bg-white ${
                      isActive
                        ? 'shadow-[6px_6px_0px_0px_#FF2E63] -translate-y-0.5'
                        : 'shadow-[4px_4px_0px_0px_#0A0A0A] hover:shadow-[5px_5px_0px_0px_#0A0A0A]'
                    }`}
                  >
                    {/* Vertical 9:16 Miniature Phone Canvas with CSS-based styling */}
                    <div className="relative w-20 sm:w-24 aspect-[9/16] rounded-lg overflow-hidden bg-[#0A0A0A] border-2 border-[#0A0A0A] shrink-0 flex flex-col justify-between p-1.5 text-white">
                      {/* Top inside vertical preview */}
                      <div className="flex justify-between items-center text-[9px] font-black font-mono">
                        <span className="px-1 py-0.5 rounded bg-[#FF2E63] text-white">
                          9:16
                        </span>
                        <span className="text-[#FFE600]">{clip.duration}</span>
                      </div>

                      {/* Center Play Graphic */}
                      <div className="my-auto text-center">
                        <div className="w-7 h-7 rounded-full bg-[#FF2E63] mx-auto flex items-center justify-center text-white mb-1 group-hover:scale-110 transition-transform shadow-[1px_1px_0px_0px_#FFFFFF]">
                          <Play className="w-3.5 h-3.5 fill-current translate-x-0.5" />
                        </div>
                        <p className="text-[7px] font-black uppercase text-[#FFE600] leading-tight bg-black/90 px-1 py-0.5 rounded border border-[#FFE600]/40">
                          AI Top Pick
                        </p>
                      </div>

                      {/* Bottom Caption Pill */}
                      <div className="text-[8px] font-mono text-center truncate bg-neutral-900 border border-neutral-700 rounded px-1 text-neutral-300">
                        Auto-Captions
                      </div>
                    </div>

                    {/* Clip Info & Metrics */}
                    <div className="flex-1 min-w-0 flex flex-col justify-between h-full py-0.5">
                      <div>
                        {/* Virality Score: Black badge with yellow text, and hot pink hook label */}
                        <div className="flex items-center justify-between gap-2 mb-1.5">
                          <div className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[#0A0A0A] text-[#FFE600] border border-[#0A0A0A] font-mono text-[10px] font-black shadow-[1px_1px_0px_0px_#FFE600]">
                            <Flame className="w-3 h-3 text-[#FF2E63] fill-[#FF2E63]" />
                            <span>{clip.score}% VIRALITY</span>
                          </div>
                          <span className="text-[10px] font-mono font-bold text-[#FF2E63] uppercase">
                            {clip.hookType}
                          </span>
                        </div>

                        {/* Title */}
                        <h4 className="text-sm font-black text-[#0A0A0A] group-hover:text-[#FF2E63] transition-colors line-clamp-1">
                          {clip.title}
                        </h4>

                        {/* Subtitle Snippet */}
                        <p className="text-xs text-neutral-600 line-clamp-2 mt-1 leading-snug font-medium">
                          &ldquo;{clip.subtitle}
                          <span className="bg-[#FFE600] text-[#0A0A0A] px-1 rounded font-black">{clip.highlightWord}</span>
                          &rdquo;
                        </p>
                      </div>

                      {/* Bottom Action Row */}
                      <div className="mt-3 pt-2 border-t-2 border-[#0A0A0A] flex items-center justify-between text-xs font-mono font-bold">
                        <span className="text-neutral-500 text-[11px] flex items-center gap-1">
                          <Clock className="w-3 h-3 text-[#0A0A0A]" /> {clip.duration}
                        </span>
                        <div className="flex items-center gap-1 text-[11px] text-[#0A0A0A] group-hover:text-[#FF2E63] transition-colors">
                          <span>Preview Clip</span>
                          <Share2 className="w-3 h-3 text-[#FF2E63]" />
                        </div>
                      </div>
                    </div>
                  </article>
                )
              })}
            </div>
          </div>
        </div>
      </Container>
    </section>
  )
}

export default VideoShowcase
