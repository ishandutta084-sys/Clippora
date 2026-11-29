import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import { Navbar } from '../components/layout/Navbar'
import { Hero } from '../components/sections/Hero'
import { Features } from '../components/sections/Features'
import { HowItWorks } from '../components/sections/HowItWorks'
import { FAQ } from '../components/sections/FAQ'
import { FinalCTA } from '../components/sections/FinalCTA'
import { Footer } from '../components/layout/Footer'
import { ClipporaStudioSection } from '../components/studio/ClipporaStudioSection'

export const Home = () => {
  const location = useLocation()

  useEffect(() => {
    if (location.pathname !== '/' || !location.hash) {
      return
    }

    const sectionId = decodeURIComponent(location.hash.slice(1))
    document.getElementById(sectionId)?.scrollIntoView({
      behavior: 'smooth',
      block: 'start',
    })
  }, [location.hash, location.pathname])

  return (
    <div id="top" className="min-h-screen flex flex-col bg-white text-[#0A0A0A] selection:bg-[#FFE600] selection:text-[#0A0A0A]">
      {/* 1. Navbar */}
      <Navbar />

      {/* Main Landing Sections */}
      <main className="flex-1">
        {/* 2. Hero */}
        <Hero />

        {/* 3. Actual Clippora Studio */}
        <ClipporaStudioSection />

        {/* 4. Features */}
        <Features />

        {/* 5. HowItWorks */}
        <HowItWorks />

        {/* 6. FAQ */}
        <FAQ />

        {/* 7. Final CTA */}
        <FinalCTA />
      </main>

      {/* 8. Footer */}
      <Footer />
    </div>
  )
}

export default Home
