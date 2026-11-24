import { Scissors, ArrowUp } from 'lucide-react'
import { Container } from '../ui/Container'

export const Footer = () => {
  const currentYear = new Date().getFullYear()

  return (
    <footer className="relative bg-white text-[#0A0A0A] border-t-3 border-[#0A0A0A] pt-16 pb-12 overflow-hidden">
      <Container size="default">
        {/* Main Footer Grid */}
        <div className="grid grid-cols-1 md:grid-cols-12 gap-10 pb-12 border-b-2 border-[#0A0A0A]">
          {/* Brand Info Column (6 Cols) */}
          <div className="md:col-span-6 flex flex-col items-start gap-4">
            {/* Wordmark */}
            <a
              href="#top"
              className="flex items-center gap-2.5 group focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63] rounded-lg"
            >
              <div className="flex items-center justify-center w-8 h-8 rounded-lg bg-[#FF2E63] text-white border-2 border-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A] group-hover:-translate-y-0.5 transition-transform">
                <Scissors className="w-4 h-4 -rotate-45" />
              </div>
              <span className="text-2xl font-black tracking-tight text-[#0A0A0A]">
                Clippora<span className="text-[#FF2E63]">.</span>
              </span>
            </a>

            {/* Description */}
            <p className="text-sm font-medium text-neutral-600 max-w-sm leading-relaxed">
              AI-powered tools for turning long videos into short-form content.
            </p>

            {/* Tape Label */}
            <div className="mt-1">
              <span className="inline-block px-2.5 py-1 rounded bg-[#FFE600] text-[#0A0A0A] border-2 border-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A] font-mono text-[11px] font-black uppercase tracking-wider -rotate-1">
                MADE FOR CREATORS
              </span>
            </div>
          </div>

          {/* Navigation Columns (6 Cols) */}
          <div className="md:col-span-6 grid grid-cols-2 gap-8 sm:gap-12">
            {/* Product Column */}
            <div>
              <p className="font-mono text-xs font-black uppercase tracking-wider text-[#0A0A0A] mb-4 flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 bg-[#FF2E63] inline-block" />
                Product
              </p>
              <ul className="flex flex-col gap-2.5 text-sm font-bold text-neutral-700">
                <li>
                  <a
                    href="#features"
                    className="hover:text-[#FF2E63] transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#FF2E63] rounded"
                  >
                    Features
                  </a>
                </li>
                <li>
                  <a
                    href="#how-it-works"
                    className="hover:text-[#FF2E63] transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#FF2E63] rounded"
                  >
                    How It Works
                  </a>
                </li>
                <li>
                  <a
                    href="#faq"
                    className="hover:text-[#FF2E63] transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#FF2E63] rounded"
                  >
                    FAQ
                  </a>
                </li>
              </ul>
            </div>

            {/* Explore Column */}
            <div>
              <p className="font-mono text-xs font-black uppercase tracking-wider text-[#0A0A0A] mb-4 flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 bg-[#FFE600] border border-[#0A0A0A] inline-block" />
                Explore
              </p>
              <ul className="flex flex-col gap-2.5 text-sm font-bold text-neutral-700">
                <li>
                  <a
                    href="#top"
                    className="inline-flex items-center gap-1 hover:text-[#FF2E63] transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#FF2E63] rounded group"
                  >
                    <span>Back to Top</span>
                    <ArrowUp className="w-3.5 h-3.5 transition-transform group-hover:-translate-y-0.5" />
                  </a>
                </li>
              </ul>
            </div>
          </div>
        </div>

        {/* Bottom Bar */}
        <div className="pt-8 flex flex-col sm:flex-row items-center justify-between gap-4 text-xs font-medium text-neutral-600">
          <p className="font-mono">
            &copy; {currentYear} Clippora. All rights reserved.
          </p>
          <div className="flex items-center gap-2 font-mono font-bold text-[#0A0A0A]">
            <span className="w-2 h-2 rounded-full bg-[#FF2E63]" />
            <span className="uppercase tracking-wider text-[11px]">
              BUILT FOR THE NEXT FRAME.
            </span>
          </div>
        </div>
      </Container>
    </footer>
  )
}

export default Footer
