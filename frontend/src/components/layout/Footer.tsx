import { Scissors, ArrowUp } from 'lucide-react'
import { Container } from '../ui/Container'

export const Footer = () => {
  const currentYear = new Date().getFullYear()

  return (
    <footer className="relative bg-[#0A0A0A] text-white border-t-2 border-[#0A0A0A] pt-16 sm:pt-20 pb-12 overflow-hidden">
      {/* Decorative filmstrip perforation top bar */}
      <div
        aria-hidden="true"
        className="absolute top-0 left-0 right-0 h-3 bg-[#0A0A0A] border-b border-neutral-800 flex justify-between px-2 overflow-hidden opacity-60"
      >
        {Array.from({ length: 48 }).map((_, i) => (
          <span
            key={i}
            className="w-2 h-1.5 bg-neutral-800 rounded-xs inline-block my-auto shrink-0"
          />
        ))}
      </div>

      <Container size="default">
        {/* Main 4-Column Footer Grid */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-12 gap-10 pb-16 border-b-2 border-neutral-800">
          {/* Column 1 — Clippora Brand (5 Cols on Desktop) */}
          <div className="lg:col-span-5 flex flex-col items-start gap-4">
            {/* Wordmark Logo */}
            <a
              href="#top"
              className="flex items-center gap-2.5 group focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63] rounded-lg"
            >
              <div className="flex items-center justify-center w-8 h-8 rounded-lg bg-[#FF2E63] text-white border-2 border-white shadow-[2px_2px_0px_0px_#FFE600] group-hover:-translate-y-0.5 transition-transform">
                <Scissors className="w-4 h-4 -rotate-45" />
              </div>
              <span className="text-2xl font-black tracking-tight text-white">
                CLIPPORA<span className="text-[#FF2E63]">.</span>
              </span>
            </a>

            {/* Brand Description */}
            <p className="text-sm font-medium text-neutral-400 max-w-sm leading-relaxed">
              Turn long videos into engaging shorts. Discover moments, create clips, and publish more efficiently.
            </p>

            {/* Brand Tape Badge */}
            <div className="mt-1">
              <span className="inline-block px-2.5 py-1 rounded bg-[#FFE600] text-[#0A0A0A] border-2 border-white shadow-[2px_2px_0px_0px_#FF2E63] font-mono text-[11px] font-black uppercase tracking-wider -rotate-1">
                AI-POWERED VIDEO CLIPPING
              </span>
            </div>
          </div>

          {/* Column 2 — Product Navigation (2 Cols on Desktop) */}
          <div className="lg:col-span-2">
            <p className="font-mono text-xs font-black uppercase tracking-wider text-white mb-4 flex items-center gap-1.5">
              <span className="w-1.5 h-1.5 bg-[#FF2E63] inline-block" />
              Product
            </p>
            <ul className="flex flex-col gap-2.5 text-sm font-bold text-neutral-400">
              <li>
                <a
                  href="#features"
                  className="hover:text-[#FFE600] transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#FFE600] rounded"
                >
                  Features
                </a>
              </li>
              <li>
                <a
                  href="#how-it-works"
                  className="hover:text-[#FFE600] transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#FFE600] rounded"
                >
                  How It Works
                </a>
              </li>
              <li>
                <a
                  href="#faq"
                  className="hover:text-[#FFE600] transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#FFE600] rounded"
                >
                  FAQ
                </a>
              </li>
            </ul>
          </div>

          {/* Column 3 — Company (2 Cols on Desktop) */}
          <div className="lg:col-span-2">
            <p className="font-mono text-xs font-black uppercase tracking-wider text-white mb-4 flex items-center gap-1.5">
              <span className="w-1.5 h-1.5 bg-[#FFE600] inline-block" />
              Company
            </p>
            <ul className="flex flex-col gap-2.5 text-sm font-medium text-neutral-400">
              <li>
                <span className="text-neutral-400 select-none">About Kairos Studio</span>
              </li>
              <li>
                <span className="text-neutral-400 select-none">Our Vision</span>
              </li>
            </ul>
          </div>

          {/* Column 4 — Stay Connected (3 Cols on Desktop) */}
          <div className="lg:col-span-3 flex flex-col items-start">
            <p className="font-mono text-xs font-black uppercase tracking-wider text-white mb-4 flex items-center gap-1.5">
              <span className="w-1.5 h-1.5 bg-[#FF2E63] inline-block" />
              Stay Connected
            </p>
            <p className="text-sm font-medium text-neutral-400 leading-relaxed mb-4">
              Follow Clippora as we build the next generation of video storytelling tools. Stay connected for release updates.
            </p>
            <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-neutral-900 border border-neutral-800 font-mono text-xs text-neutral-300">
              <span className="w-2 h-2 rounded-full bg-[#FF2E63] animate-pulse" />
              <span className="text-[11px] font-bold">PRE-RELEASE DEVELOPMENT</span>
            </div>
          </div>
        </div>

        {/* ================= KAIROS STUDIO BRANDING SECTION ================= */}
        <div className="pt-12 pb-10 border-b-2 border-neutral-800 text-center sm:text-left flex flex-col sm:flex-row items-center justify-between gap-6">
          <div className="flex flex-col gap-1.5">
            <span className="font-mono text-xs sm:text-sm font-black tracking-widest uppercase text-[#FFE600]">
              BUILT WITH PURPOSE BY
            </span>
            <h3 className="text-3xl sm:text-4xl md:text-5xl font-black tracking-tight text-white">
              KAIROS STUDIO<span className="text-[#FF2E63]">.</span>
            </h3>
            <p className="text-sm sm:text-base font-bold text-neutral-300 mt-1">
              Clippora is a product by Kairos Studio.
            </p>
          </div>

          {/* Back to Top Quick Action */}
          <a
            href="#top"
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-neutral-900 border-2 border-neutral-700 text-white font-mono text-xs font-bold hover:bg-[#FFE600] hover:text-[#0A0A0A] hover:border-[#0A0A0A] shadow-[2px_2px_0px_0px_#FF2E63] transition-all group shrink-0"
          >
            <span>BACK TO TOP</span>
            <ArrowUp className="w-3.5 h-3.5 transition-transform group-hover:-translate-y-0.5" />
          </a>
        </div>

        {/* Bottom Legal & Attribution Bar */}
        <div className="pt-8 flex flex-col sm:flex-row items-center justify-between gap-4 text-xs font-medium text-neutral-500">
          <p className="font-mono">
            &copy; {currentYear} Kairos Studio. All rights reserved.
          </p>
          <p className="font-mono text-neutral-400 font-bold">
            Clippora &mdash; A Kairos Studio Product.
          </p>
        </div>
      </Container>
    </footer>
  )
}

export default Footer
