import {
  ArrowRight,
  Play,
  Flame,
  Clock,
  Wand2,
  Share2,
  Check,
  Film,
  Scissors,
  Radio,
  Sliders,
} from 'lucide-react'
import { Button } from '../ui/Button'
import { Container } from '../ui/Container'

export const Hero = () => {
  return (
    <section id="product" className="relative pt-12 pb-20 md:pt-20 md:pb-32 bg-white overflow-hidden">
      {/* Decorative Editorial Background Grid Lines */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-[linear-gradient(to_right,#0A0A0A08_1px,transparent_1px),linear-gradient(to_bottom,#0A0A0A08_1px,transparent_1px)] bg-[size:40px_40px] -z-10"
      />

      <Container size="default">
        {/* Hero Header Content */}
        <div className="flex flex-col items-center text-center max-w-4xl mx-auto">
          {/* Announcement Tape Badge */}
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-md bg-[#FF2E63] text-white border-2 border-[#0A0A0A] shadow-[3px_3px_0px_0px_#0A0A0A] text-xs sm:text-sm font-mono font-black tracking-wider uppercase mb-8 -rotate-1 hover:rotate-0 transition-transform">
            <Radio className="w-4 h-4 text-[#FFE600] animate-pulse" />
            <span>AI-POWERED VIDEO CLIPPING</span>
          </div>

          {/* Main Headline */}
          <h1 className="text-4xl sm:text-6xl md:text-7xl lg:text-8xl font-black tracking-tight text-[#0A0A0A] leading-[1.08] sm:leading-[1.05]">
            Turn Long Videos Into{' '}
            <span className="inline-block bg-[#FFE600] text-[#0A0A0A] px-3 sm:px-4 py-0.5 border-2 sm:border-3 border-[#0A0A0A] shadow-[4px_4px_0px_0px_#0A0A0A] -rotate-1 mr-2 sm:mr-3">
              Viral
            </span>
            <span className="inline-block text-[#FF2E63] underline decoration-[#0A0A0A] decoration-wavy decoration-2 sm:decoration-4 underline-offset-8">
              Shorts.
            </span>
          </h1>

          {/* Supporting Paragraph */}
          <p className="mt-7 text-base sm:text-lg md:text-xl text-neutral-700 max-w-2xl font-medium leading-relaxed">
            Let AI discover your best moments, transform them into engaging short-form
            videos, and get them ready for social media.
          </p>

          {/* CTA Buttons: Strong black primary CTA with white text, secondary with white background and black border */}
          <div className="mt-8 sm:mt-10 flex flex-col sm:flex-row items-center justify-center gap-4 w-full sm:w-auto">
            <Button
              size="large"
              variant="secondary"
              onClick={() =>
                document.getElementById('clippora-studio')?.scrollIntoView({ behavior: 'smooth' })
              }
              className="w-full sm:w-auto rounded-xl px-8 gap-2.5 text-base shadow-[4px_4px_0px_0px_#FFE600] hover:-translate-y-0.5 active:translate-y-0 transition-all"
            >
              <span>Start Clipping</span>
              <ArrowRight className="w-4 h-4" />
            </Button>
            <Button
              size="large"
              variant="outline"
              onClick={() =>
                document.getElementById('features')?.scrollIntoView({ behavior: 'smooth' })
              }
              className="w-full sm:w-auto rounded-xl px-8 gap-2 text-base shadow-[4px_4px_0px_0px_#0A0A0A]"
            >
              <span>Explore Features</span>
            </Button>
          </div>

          {/* Editorial Micro-Badges */}
          <div className="mt-10 flex flex-wrap items-center justify-center gap-4 sm:gap-6 text-xs sm:text-sm font-bold text-[#0A0A0A]">
            <div className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-[#F5F5F5] border border-neutral-300">
              <span className="w-4 h-4 rounded-full bg-[#FFE600] border border-[#0A0A0A] flex items-center justify-center">
                <Check className="w-2.5 h-2.5 text-[#0A0A0A] stroke-[3]" />
              </span>
              <span>No credit card required</span>
            </div>
            <div className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-[#F5F5F5] border border-neutral-300">
              <span className="w-4 h-4 rounded-full bg-[#FF2E63] text-white border border-[#0A0A0A] flex items-center justify-center">
                <Check className="w-2.5 h-2.5 text-white stroke-[3]" />
              </span>
              <span>Automated 9:16 vertical crop</span>
            </div>
            <div className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-[#F5F5F5] border border-neutral-300">
              <span className="w-4 h-4 rounded-full bg-[#FFE600] border border-[#0A0A0A] flex items-center justify-center">
                <Check className="w-2.5 h-2.5 text-[#0A0A0A] stroke-[3]" />
              </span>
              <span>AI viral score detection</span>
            </div>
          </div>
        </div>

        {/* Hero Visual Mockup: Tape & Timeline Studio Engine */}
        <div className="relative mt-16 sm:mt-24 max-w-5xl mx-auto">
          {/* Floating Marker Badges */}
          <div className="hidden lg:flex items-center gap-2 absolute -top-5 -left-4 px-3.5 py-1.5 rounded bg-[#FFE600] text-[#0A0A0A] border-2 border-[#0A0A0A] shadow-[4px_4px_0px_0px_#0A0A0A] font-mono text-xs font-black uppercase -rotate-2 z-20">
            <Scissors className="w-3.5 h-3.5 text-[#0A0A0A]" />
            <span>AI HOOK EXTRACTION: ACTIVE</span>
          </div>

          <div className="hidden lg:flex items-center gap-2 absolute -bottom-5 -right-4 px-3.5 py-1.5 rounded bg-[#FF2E63] text-white border-2 border-[#0A0A0A] shadow-[4px_4px_0px_0px_#0A0A0A] font-mono text-xs font-black uppercase rotate-2 z-20">
            <Flame className="w-3.5 h-3.5 text-[#FFE600] fill-[#FFE600]" />
            <span>5 SHORTS EXPORT-READY (9:16)</span>
          </div>

          {/* Main Chassis */}
          <div className="relative rounded-2xl p-3 sm:p-5 bg-white border-3 border-[#0A0A0A] shadow-[8px_8px_0px_0px_#0A0A0A]">
            {/* Window Studio Header with Tape strip */}
            <div className="flex flex-wrap items-center justify-between pb-3.5 mb-3 border-b-2 border-[#0A0A0A] gap-2 text-xs font-mono">
              <div className="flex items-center gap-2">
                <span className="w-3.5 h-3.5 rounded-full bg-[#FF2E63] border border-[#0A0A0A]" />
                <span className="w-3.5 h-3.5 rounded-full bg-[#FFE600] border border-[#0A0A0A]" />
                <span className="w-3.5 h-3.5 rounded-full bg-[#0A0A0A] border border-[#0A0A0A]" />
                <span className="ml-2 font-bold text-[#0A0A0A] hidden sm:inline">
                  CLIPPORA STUDIO v2.0
                </span>
              </div>

              {/* Tape file label */}
              <div className="flex items-center gap-2 bg-[#FFE600] text-[#0A0A0A] px-3 py-1 rounded border-2 border-[#0A0A0A] font-bold shadow-[2px_2px_0px_0px_#0A0A0A]">
                <Film className="w-3.5 h-3.5 text-[#0A0A0A]" />
                <span className="truncate max-w-[170px] sm:max-w-xs">
                  EPISODE_42_SCALE.MP4
                </span>
              </div>

              {/* Timecode display */}
              <div className="flex items-center gap-2 bg-[#0A0A0A] text-[#FFE600] px-3 py-1 rounded border-2 border-[#0A0A0A] font-black">
                <span className="w-2 h-2 rounded-full bg-[#FF2E63] animate-ping" />
                <span>00:04:18:14</span>
              </div>
            </div>

            {/* Inner Studio Workstation */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
              {/* Left Column: Long-form Monitor & Timeline */}
              <div className="lg:col-span-7 flex flex-col gap-4">
                {/* 16:9 Video Monitor Display */}
                <div className="relative aspect-video rounded-xl bg-[#0A0A0A] border-2 border-[#0A0A0A] overflow-hidden flex flex-col justify-between p-4 group">
                  {/* Subtle Grid texture */}
                  <div className="absolute inset-0 bg-[linear-gradient(to_right,#ffffff08_1px,transparent_1px),linear-gradient(to_bottom,#ffffff08_1px,transparent_1px)] bg-[size:20px_20px] opacity-40" />

                  {/* Top Bar inside Monitor */}
                  <div className="relative z-10 flex items-center justify-between text-xs font-mono">
                    <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-[#FF2E63] text-white font-bold border border-white/20">
                      REC &bull; 4K 60FPS
                    </span>
                    <span className="text-[#FFE600] font-bold bg-black/80 px-2 py-0.5 rounded border border-white/20">
                      04:18 / 38:45
                    </span>
                  </div>

                  {/* Centered Hot Pink Play Trigger */}
                  <div className="relative z-10 flex flex-col items-center justify-center my-auto">
                    <div className="w-14 h-14 rounded-full bg-[#FF2E63] hover:bg-[#E01E53] text-white flex items-center justify-center shadow-[3px_3px_0px_0px_#FFFFFF] cursor-pointer transition-transform group-hover:scale-110 border-2 border-white">
                      <Play className="w-6 h-6 fill-current translate-x-0.5" />
                    </div>
                  </div>

                  {/* Subtitle Caption Overlay with Yellow Highlight */}
                  <div className="relative z-10 mx-auto max-w-md w-full text-center">
                    <div className="inline-block px-3 py-1.5 rounded-lg bg-black/90 border-2 border-[#FFE600] text-xs sm:text-sm font-bold text-white shadow-[2px_2px_0px_0px_#FFE600]">
                      &ldquo;When you master prompt workflows, you{' '}
                      <span className="bg-[#FFE600] text-[#0A0A0A] px-1 rounded font-black">
                        10x your output.
                      </span>
                      &rdquo;
                    </div>
                  </div>
                </div>

                {/* AI Detected Hook Box with Tape Styling */}
                <div className="p-3.5 rounded-xl bg-[#F5F5F5] border-2 border-[#0A0A0A] shadow-[3px_3px_0px_0px_#0A0A0A] flex items-start gap-3">
                  <div className="p-2 rounded-lg bg-[#FFE600] text-[#0A0A0A] border border-[#0A0A0A] shrink-0 font-bold">
                    <Wand2 className="w-4 h-4" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <span className="text-xs font-black text-[#0A0A0A] uppercase tracking-wider">
                        High Engagement Hook Detected
                      </span>
                      <span className="text-[11px] font-mono font-black text-white bg-[#FF2E63] px-2 py-0.5 rounded border border-[#0A0A0A]">
                        SCORE: 98/100
                      </span>
                    </div>
                    <p className="text-xs font-medium text-neutral-700 leading-relaxed truncate sm:text-clip">
                      &ldquo;The real inflection point happened when creators stopped manual editing and automated clip curation...&rdquo;
                    </p>
                  </div>
                </div>

                {/* Video Editing NLE Timeline Scrubber */}
                <div className="p-3 rounded-xl bg-white border-2 border-[#0A0A0A] shadow-[3px_3px_0px_0px_#0A0A0A]">
                  <div className="flex items-center justify-between text-xs font-mono font-bold text-[#0A0A0A] mb-2">
                    <div className="flex items-center gap-1.5">
                      <Sliders className="w-3.5 h-3.5 text-[#FF2E63]" />
                      <span>TIMELINE TRACKS</span>
                    </div>
                    <span className="text-[#FF2E63]">3 CLIPS MARKED</span>
                  </div>

                  {/* Time ruler ticks */}
                  <div className="flex justify-between text-[9px] font-mono text-neutral-500 pb-1 border-b border-neutral-300 mb-1.5 px-1">
                    <span>00:00</span>
                    <span>00:10</span>
                    <span>00:20</span>
                    <span>00:30</span>
                    <span>00:40</span>
                    <span>00:50</span>
                  </div>

                  {/* Multi-track Waveform */}
                  <div className="relative h-11 w-full bg-[#0A0A0A] rounded-lg overflow-hidden flex items-center px-2 border-2 border-[#0A0A0A]">
                    {/* Audio Waveform Bars */}
                    <div className="w-full flex items-center justify-between gap-[2px]">
                      {[
                        30, 45, 60, 25, 80, 95, 70, 40, 20, 85, 90, 65, 40, 90, 100, 75, 45, 30,
                        55, 75, 90, 85, 40, 65, 80, 95, 70, 50, 80, 95, 60, 40, 20, 50, 70, 90,
                        60, 40, 85, 100, 75, 50, 30, 70, 85, 60, 40, 25, 60, 80, 95, 70, 45, 30,
                      ].map((h, i) => (
                        <div
                          key={i}
                          style={{ height: `${h}%` }}
                          className={`w-full rounded-sm ${
                            i >= 12 && i <= 24
                              ? 'bg-[#FF2E63]'
                              : i >= 36 && i <= 44
                              ? 'bg-[#FFE600]'
                              : 'bg-neutral-600'
                          }`}
                        />
                      ))}
                    </div>

                    {/* Timeline Playhead Needles */}
                    <div className="absolute left-[34%] top-0 bottom-0 w-[2px] bg-[#FF2E63]">
                      <div className="w-3 h-2 -ml-1 top-0 bg-[#FFE600] border border-[#0A0A0A]" />
                    </div>
                  </div>
                </div>
              </div>

              {/* Right Column: High-Contrast 9:16 Vertical Shorts Stack */}
              <div className="lg:col-span-5 flex flex-col gap-3">
                <div className="flex items-center justify-between pb-1 font-mono">
                  <div className="flex items-center gap-1.5 text-xs font-black text-[#0A0A0A] uppercase tracking-wider">
                    <Flame className="w-4 h-4 text-[#FF2E63] fill-[#FF2E63]" />
                    <span>AI EXPORT SHORTS (9:16)</span>
                  </div>
                  <span className="text-[11px] font-bold text-neutral-500">1080 &times; 1920</span>
                </div>

                {/* Primary Highlight Clip Card */}
                <div className="relative p-3.5 rounded-xl bg-white border-2 border-[#0A0A0A] shadow-[4px_4px_0px_0px_#FF2E63] flex gap-3.5 items-center group">
                  {/* Phone Aspect Preview (9:16) */}
                  <div className="relative w-20 sm:w-24 aspect-[9/16] rounded-lg bg-[#0A0A0A] border-2 border-[#0A0A0A] overflow-hidden shrink-0 flex flex-col justify-between p-1.5 text-white">
                    <div className="flex justify-between items-center text-[9px] font-black">
                      <span className="px-1 py-0.2 bg-[#FF2E63] text-white rounded">VIRAL</span>
                      <span className="text-[#FFE600] font-mono">0:38</span>
                    </div>

                    {/* Simulated Subtitles in phone preview */}
                    <div className="my-auto text-center">
                      <p className="text-[8px] font-black uppercase text-[#FFE600] leading-tight bg-black px-1 py-0.5 rounded border border-[#FFE600]/40">
                        10X OUTPUT <br />
                        <span className="text-white">WITH AI</span>
                      </p>
                    </div>

                    <div className="text-[8px] font-mono text-center text-neutral-400">
                      AUTO-CROP
                    </div>
                  </div>

                  {/* Card Info */}
                  <div className="flex-1 min-w-0 flex flex-col justify-between h-full py-0.5">
                    <div>
                      <div className="flex items-center gap-2 mb-1">
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[#FFE600] border border-[#0A0A0A] text-[10px] font-black text-[#0A0A0A]">
                          98% VIRAL SCORE
                        </span>
                      </div>
                      <h4 className="text-sm font-black text-[#0A0A0A] truncate">
                        The 10x Creator Secret
                      </h4>
                      <p className="text-xs text-neutral-600 line-clamp-2 mt-1 font-medium">
                        Hook at 04:18 with high speech cadence and clear punchline.
                      </p>
                    </div>

                    <div className="mt-3 pt-2 border-t border-neutral-200 flex items-center justify-between text-xs">
                      <span className="text-neutral-500 font-mono text-[11px] flex items-center gap-1 font-bold">
                        <Clock className="w-3 h-3 text-[#0A0A0A]" /> 38s
                      </span>
                      <Button size="small" variant="primary" className="!py-1 !px-3 !text-xs rounded-lg gap-1">
                        <span>Export</span>
                        <Share2 className="w-3 h-3" />
                      </Button>
                    </div>
                  </div>
                </div>

                {/* Secondary Clip Card */}
                <div className="p-3 rounded-xl bg-white border-2 border-[#0A0A0A] shadow-[3px_3px_0px_0px_#0A0A0A] flex gap-3.5 items-center hover:-translate-y-0.5 transition-transform">
                  <div className="relative w-16 sm:w-20 aspect-[9/16] rounded-lg bg-[#0A0A0A] border-2 border-[#0A0A0A] overflow-hidden shrink-0 flex flex-col justify-between p-1.5 text-white">
                    <span className="text-[9px] font-mono text-[#FFE600]">0:45</span>
                    <p className="text-[7px] text-center font-bold text-white uppercase bg-neutral-800 px-0.5 rounded">
                      Smart Crop
                    </p>
                    <span className="text-[8px] text-neutral-400 text-center font-mono">9:16</span>
                  </div>

                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="inline-flex items-center px-1.5 py-0.5 rounded bg-[#FF2E63] text-white text-[10px] font-black border border-[#0A0A0A]">
                        94% RETENTION
                      </span>
                      <span className="text-[10px] font-mono text-neutral-500">Shorts</span>
                    </div>
                    <h4 className="text-xs sm:text-sm font-bold text-[#0A0A0A] truncate">
                      Why Manual Editing is Dead
                    </h4>
                    <p className="text-[11px] text-neutral-600 truncate mt-0.5">
                      Fast storytelling with immediate problem statement.
                    </p>
                    <div className="mt-2 flex items-center justify-between text-[11px] font-bold text-[#0A0A0A]">
                      <span className="font-mono text-neutral-500">45 sec</span>
                      <span className="text-[#FF2E63] hover:underline cursor-pointer">
                        Preview Clip &rarr;
                      </span>
                    </div>
                  </div>
                </div>

                {/* Third Clip Card */}
                <div className="p-3 rounded-xl bg-white border-2 border-[#0A0A0A] shadow-[3px_3px_0px_0px_#0A0A0A] flex gap-3.5 items-center hover:-translate-y-0.5 transition-transform hidden sm:flex">
                  <div className="relative w-16 sm:w-20 aspect-[9/16] rounded-lg bg-[#0A0A0A] border-2 border-[#0A0A0A] overflow-hidden shrink-0 flex flex-col justify-between p-1.5 text-white">
                    <span className="text-[9px] font-mono text-[#FFE600]">0:29</span>
                    <p className="text-[7px] text-center font-bold text-[#FFE600] uppercase bg-black px-0.5 rounded">
                      Fast Hook
                    </p>
                    <span className="text-[8px] text-neutral-400 text-center font-mono">Sync</span>
                  </div>

                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="inline-flex items-center px-1.5 py-0.5 rounded bg-[#FFE600] text-[#0A0A0A] text-[10px] font-black border border-[#0A0A0A]">
                        91% VIRAL
                      </span>
                      <span className="text-[10px] font-mono text-neutral-500">Reels</span>
                    </div>
                    <h4 className="text-xs sm:text-sm font-bold text-[#0A0A0A] truncate">
                      The Next 5 Years of Content
                    </h4>
                    <p className="text-[11px] text-neutral-600 truncate mt-0.5">
                      High intensity soundbite suitable for Instagram.
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </Container>
    </section>
  )
}

export default Hero
