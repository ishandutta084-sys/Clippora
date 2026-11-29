import { useState, useEffect } from 'react'
import { Scissors, Menu, X, ArrowRight } from 'lucide-react'
import { Button } from '../ui/Button'
import { Container } from '../ui/Container'
import { useLandingSectionNavigation } from '../../hooks/useLandingSectionNavigation'

interface NavLink {
  label: string
  sectionId: string
}

const navLinks: NavLink[] = [
  { label: 'Product', sectionId: 'clippora-studio' },
  { label: 'Features', sectionId: 'features' },
  { label: 'How It Works', sectionId: 'how-it-works' },
  { label: 'FAQ', sectionId: 'faq' },
]

export const Navbar = () => {
  const [isOpen, setIsOpen] = useState(false)
  const [isScrolled, setIsScrolled] = useState(false)
  const navigateToLandingSection = useLandingSectionNavigation()

  useEffect(() => {
    const handleScroll = () => {
      setIsScrolled(window.scrollY > 20)
    }
    window.addEventListener('scroll', handleScroll)
    return () => window.removeEventListener('scroll', handleScroll)
  }, [])

  return (
    <header className="sticky top-4 z-50 w-full px-4 sm:px-6">
      <Container size="default" className="!px-0">
        <nav
          aria-label="Main Navigation"
          className={`relative mx-auto flex items-center justify-between px-4 sm:px-6 py-2.5 rounded-xl sm:rounded-2xl transition-all duration-200 border-2 border-[#0A0A0A] bg-white ${
            isScrolled
              ? 'shadow-[4px_4px_0px_0px_#0A0A0A]'
              : 'shadow-[2px_2px_0px_0px_#0A0A0A]'
          }`}
        >
          {/* Logo / Brand Wordmark */}
          <a
            href="#top"
            className="flex items-center gap-2.5 group focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63] rounded-lg"
          >
            <div className="flex items-center justify-center w-8 h-8 rounded-lg bg-[#FF2E63] text-white border-2 border-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A] group-hover:-translate-y-0.5 transition-transform">
              <Scissors className="w-4 h-4 -rotate-45" />
            </div>
            <span className="text-xl font-black tracking-tight text-[#0A0A0A]">
              Clippora<span className="text-[#FF2E63]">.</span>
            </span>
            <span className="hidden sm:inline-block text-[10px] font-mono font-bold uppercase tracking-wider bg-[#FFE600] text-[#0A0A0A] px-1.5 py-0.5 border border-[#0A0A0A] rounded">
              Beta
            </span>
          </a>

          {/* Desktop Navigation Links */}
          <div className="hidden md:flex items-center gap-7">
            {navLinks.map((link) => (
              <a
                key={link.label}
                href={`/#${link.sectionId}`}
                onClick={(event) => {
                  event.preventDefault()
                  navigateToLandingSection(link.sectionId)
                }}
                className="text-sm font-bold text-[#0A0A0A] hover:text-[#FF2E63] transition-colors duration-150 py-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63] rounded"
              >
                {link.label}
              </a>
            ))}
          </div>

          {/* Desktop Actions */}
          <div className="hidden md:flex items-center gap-4">
            <a
              href="#signin"
              className="text-sm font-bold text-[#0A0A0A] hover:text-[#FF2E63] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63] rounded px-2 py-1"
            >
              Sign In
            </a>
            <Button
              size="small"
              variant="primary"
              className="rounded-lg gap-1.5 group"
              onClick={() => navigateToLandingSection('clippora-studio')}
            >
              <span>Get Started</span>
              <ArrowRight className="w-3.5 h-3.5 transition-transform duration-150 group-hover:translate-x-0.5" />
            </Button>
          </div>

          {/* Mobile Menu Button */}
          <button
            type="button"
            onClick={() => setIsOpen(!isOpen)}
            aria-label={isOpen ? 'Close menu' : 'Open menu'}
            aria-expanded={isOpen}
            className="md:hidden p-1.5 text-[#0A0A0A] hover:text-[#FF2E63] border-2 border-[#0A0A0A] rounded-lg bg-[#FFE600] shadow-[2px_2px_0px_0px_#0A0A0A] active:translate-x-[1px] active:translate-y-[1px] active:shadow-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
          >
            {isOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </button>
        </nav>

        {/* Mobile Dropdown Panel */}
        {isOpen && (
          <div className="md:hidden mt-2 p-5 rounded-xl border-2 border-[#0A0A0A] bg-white shadow-[4px_4px_0px_0px_#0A0A0A] animate-in fade-in slide-in-from-top-2 duration-150">
            <div className="flex flex-col gap-3">
              {navLinks.map((link) => (
                <a
                  key={link.label}
                  href={`/#${link.sectionId}`}
                  onClick={(event) => {
                    event.preventDefault()
                    setIsOpen(false)
                    navigateToLandingSection(link.sectionId)
                  }}
                  className="px-3 py-2 text-base font-bold text-[#0A0A0A] hover:text-white hover:bg-[#0A0A0A] rounded-lg transition-colors border border-transparent hover:border-[#0A0A0A]"
                >
                  {link.label}
                </a>
              ))}
              <div className="pt-3 mt-1 border-t-2 border-[#0A0A0A] flex flex-col gap-3">
                <a
                  href="#signin"
                  onClick={() => setIsOpen(false)}
                  className="px-3 py-2 text-center text-sm font-bold text-[#0A0A0A] hover:text-[#FF2E63]"
                >
                  Sign In
                </a>
                <Button
                  size="medium"
                  variant="primary"
                  className="w-full justify-center rounded-lg"
                  onClick={() => {
                    setIsOpen(false)
                    navigateToLandingSection('clippora-studio')
                  }}
                >
                  Get Started
                </Button>
              </div>
            </div>
          </div>
        )}
      </Container>
    </header>
  )
}

export default Navbar
