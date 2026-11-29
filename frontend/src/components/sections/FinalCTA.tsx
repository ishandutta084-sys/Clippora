import { ArrowRight, Sparkles, Scissors, Zap, Film } from 'lucide-react'
import { Container } from '../ui/Container'
import { useLandingSectionNavigation } from '../../hooks/useLandingSectionNavigation'

export const FinalCTA = () => {
  const navigateToLandingSection = useLandingSectionNavigation()

  return (
    <section className="relative py-24 md:py-32 bg-[#0A0A0A] text-white border-t-3 border-[#0A0A0A] overflow-hidden">
      {/* Background Subtle Editorial Grid */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-[linear-gradient(to_right,#ffffff0a_1px,transparent_1px),linear-gradient(to_bottom,#ffffff0a_1px,transparent_1px)] bg-[size:48px_48px] -z-10"
      />

      {/* Decorative Filmstrip Perforation Lines on Top and Bottom */}
      <div
        aria-hidden="true"
        className="absolute top-0 left-0 right-0 h-3 bg-[#0A0A0A] border-b border-neutral-800 flex justify-between px-2 overflow-hidden opacity-60"
      >
        {Array.from({ length: 48 }).map((_, i) => (
          <span key={i} className="w-2 h-1.5 bg-neutral-700 rounded-xs inline-block my-auto shrink-0" />
        ))}
      </div>

      <Container size="default">
        <div className="relative max-w-4xl mx-auto flex flex-col items-center text-center">
          {/* Badge */}
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-md bg-[#FFE600] text-[#0A0A0A] border-2 border-white shadow-[3px_3px_0px_0px_#FF2E63] text-xs font-mono font-black tracking-wider uppercase mb-8 -rotate-1">
            <Zap className="w-3.5 h-3.5 text-[#FF2E63] fill-[#FF2E63]" />
            <span>YOUR NEXT MOVE</span>
          </div>

          {/* Main Heading */}
          <h2 className="text-3xl sm:text-5xl md:text-6xl lg:text-7xl font-black tracking-tight text-white leading-[1.08] sm:leading-[1.06]">
            Stop Scrolling Through Hours of Footage.{' '}
            <span className="block mt-2 sm:mt-3">
              Start Creating{' '}
              <span className="inline-block bg-[#FFE600] text-[#0A0A0A] px-3 sm:px-4 py-0.5 border-2 border-white shadow-[5px_5px_0px_0px_#FF2E63] -rotate-1">
                Shorts.
              </span>
            </span>
          </h2>

          {/* Supporting Text */}
          <p className="mt-7 text-base sm:text-lg md:text-xl text-neutral-300 font-medium max-w-2xl leading-relaxed">
            Your best moments deserve to be seen. Let Clippora help you turn long-form
            videos into short-form content worth sharing.
          </p>

          {/* Action Buttons wired to actual section IDs */}
          <div className="mt-10 flex flex-col sm:flex-row items-center justify-center gap-4 w-full sm:w-auto">
            {/* Primary CTA Link */}
            <a
              href="/#clippora-studio"
              onClick={(event) => {
                event.preventDefault()
                navigateToLandingSection('clippora-studio')
              }}
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-8 py-3.5 rounded-xl bg-[#FF2E63] text-white hover:bg-[#E01E53] border-2 border-white shadow-[4px_4px_0px_0px_#FFE600] active:translate-x-[1px] active:translate-y-[1px] active:shadow-none font-bold text-base tracking-tight transition-all"
            >
              <span>Start Clipping</span>
              <ArrowRight className="w-4 h-4" />
            </a>

            {/* Secondary CTA Link */}
            <a
              href="/#clippora-studio"
              onClick={(event) => {
                event.preventDefault()
                navigateToLandingSection('clippora-studio')
              }}
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-8 py-3.5 rounded-xl bg-white text-[#0A0A0A] hover:bg-neutral-100 border-2 border-white shadow-[4px_4px_0px_0px_#FF2E63] active:translate-x-[1px] active:translate-y-[1px] active:shadow-none font-bold text-base tracking-tight transition-all"
            >
              <span>Open Clippora Studio</span>
            </a>
          </div>

          {/* Decorative Closing Label */}
          <div className="mt-12 flex flex-wrap items-center justify-center gap-3">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded bg-neutral-900 border border-neutral-700 font-mono text-xs font-black text-[#FFE600] tracking-wider uppercase">
              <Scissors className="w-3.5 h-3.5 text-[#FF2E63]" />
              <span>MAKE EVERY MOMENT COUNT.</span>
            </div>
            <div className="hidden sm:inline-flex items-center gap-2 px-3 py-1 rounded bg-neutral-900 border border-neutral-700 font-mono text-xs font-bold text-neutral-400">
              <Film className="w-3.5 h-3.5 text-white" />
              <span>TIMELINE READY</span>
            </div>
            <div className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1 rounded bg-neutral-900 border border-neutral-700 font-mono text-xs font-bold text-neutral-400">
              <Sparkles className="w-3 h-3 text-[#FF2E63]" />
              <span>AUTO 9:16</span>
            </div>
          </div>
        </div>
      </Container>
    </section>
  )
}

export default FinalCTA
