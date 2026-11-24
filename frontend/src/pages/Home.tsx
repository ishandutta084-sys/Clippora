import { Navbar } from '../components/layout/Navbar'
import { Hero } from '../components/sections/Hero'
import { VideoShowcase } from '../components/sections/VideoShowcase'
import { Features } from '../components/sections/Features'
import { HowItWorks } from '../components/sections/HowItWorks'
import { FAQ } from '../components/sections/FAQ'
import { FinalCTA } from '../components/sections/FinalCTA'
import { Footer } from '../components/layout/Footer'

export const Home = () => {
  return (
    <div id="top" className="min-h-screen flex flex-col bg-white text-[#0A0A0A] selection:bg-[#FFE600] selection:text-[#0A0A0A]">
      {/* Floating Header Navigation */}
      <Navbar />

      {/* Main Landing Content with all sections preserved */}
      <main className="flex-1">
        <Hero />
        <VideoShowcase />
        <Features />
        <HowItWorks />
        <FAQ />
        <FinalCTA />
      </main>

      {/* Site Footer */}
      <Footer />
    </div>
  )
}

export default Home
