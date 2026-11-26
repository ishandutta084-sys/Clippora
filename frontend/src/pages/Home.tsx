import { Navbar } from '../components/layout/Navbar'
import { Hero } from '../components/sections/Hero'
import { VideoShowcase } from '../components/sections/VideoShowcase'
import { Features } from '../components/sections/Features'
import { HowItWorks } from '../components/sections/HowItWorks'
import { FAQ } from '../components/sections/FAQ'
import { Footer } from '../components/layout/Footer'
import { ClipporaStudioSection } from '../components/studio/ClipporaStudioSection'

export const Home = () => {
  return (
    <div id="top" className="min-h-screen flex flex-col bg-white text-[#0A0A0A] selection:bg-[#FFE600] selection:text-[#0A0A0A]">
      {/* 1. Navbar */}
      <Navbar />

      {/* Main Landing Sections */}
      <main className="flex-1">
        {/* 2. Hero */}
        <Hero />

        {/* 3. VideoShowcase */}
        <VideoShowcase />

        {/* 4. Features */}
        <Features />

        {/* 5. HowItWorks */}
        <HowItWorks />

        {/* 6. FAQ */}
        <FAQ />

        {/* 7. Integrated Clippora Studio */}
        <ClipporaStudioSection />
      </main>

      {/* 7. Footer */}
      <Footer />
    </div>
  )
}

export default Home
