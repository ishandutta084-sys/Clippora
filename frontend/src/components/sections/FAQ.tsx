import { useState } from 'react'
import { Plus, Minus, Sparkles, HelpCircle } from 'lucide-react'
import { Container } from '../ui/Container'

interface FAQItem {
  id: string
  question: string
  answer: string
  category: string
}

const faqs: FAQItem[] = [
  {
    id: 'faq-1',
    question: 'What is Clippora?',
    answer:
      'Clippora is an AI-powered video clipping platform designed to help creators transform long-form videos into engaging short-form content. It helps discover interesting moments, generate subtitles, and prepare vertical clips for social media.',
    category: 'OVERVIEW',
  },
  {
    id: 'faq-2',
    question: 'How does Clippora find interesting moments?',
    answer:
      'Clippora analyzes video transcripts and contextual signals to identify potentially engaging moments, hooks, and storytelling segments. It then ranks candidate clips to help creators find promising highlights.',
    category: 'AI ANALYSIS',
  },
  {
    id: 'faq-3',
    question: 'Can I upload my own videos?',
    answer:
      'Yes. Clippora is designed to support uploading your own video files for analysis and clipping. Supported formats and upload limits will be communicated as the platform develops.',
    category: 'UPLOADS',
  },
  {
    id: 'faq-4',
    question: 'Can I use YouTube links?',
    answer:
      'Clippora is designed to support accessible YouTube video links. Video access depends on availability, permissions, and applicable platform terms. Users should only process content they have the right to use.',
    category: 'SOURCES',
  },
  {
    id: 'faq-5',
    question: 'Does Clippora automatically generate subtitles?',
    answer:
      'Clippora is designed to generate synchronized subtitles from speech transcription, helping creators prepare clips with readable captions.',
    category: 'CAPTIONS',
  },
  {
    id: 'faq-6',
    question: 'Can I create multiple shorts from one video?',
    answer:
      'Yes. Clippora is designed around batch clip generation, allowing creators to discover and prepare multiple promising clips from one source video.',
    category: 'WORKFLOW',
  },
  {
    id: 'faq-7',
    question: 'Which platforms are the clips made for?',
    answer:
      'The primary output format is vertical 9:16 video, suitable for short-form platforms such as YouTube Shorts, Instagram Reels, and TikTok.',
    category: 'FORMATS',
  },
  {
    id: 'faq-8',
    question: 'Is Clippora free to use?',
    answer:
      'Pricing and availability details will be announced as Clippora moves towards launch. Stay connected for updates.',
    category: 'PRICING',
  },
]

export const FAQ = () => {
  // Default behavior: Keep all FAQ items collapsed initially
  const [openIndex, setOpenIndex] = useState<number | null>(null)

  const toggleAccordion = (index: number) => {
    setOpenIndex(openIndex === index ? null : index)
  }

  return (
    <section id="faq" className="scroll-mt-28 relative py-20 md:py-28 bg-white border-t-2 border-[#0A0A0A] overflow-hidden">
      <Container size="default">
        {/* Section Header */}
        <div className="flex flex-col items-center text-center max-w-3xl mx-auto mb-14 md:mb-20">
          {/* Eyebrow Tape Badge */}
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded bg-[#FFE600] text-[#0A0A0A] border-2 border-[#0A0A0A] shadow-[3px_3px_0px_0px_#0A0A0A] text-xs font-mono font-black tracking-wider uppercase mb-5 -rotate-1">
            <Sparkles className="w-3.5 h-3.5 text-[#FF2E63]" />
            <span>GOT QUESTIONS?</span>
          </div>

          {/* Heading */}
          <h2 className="text-3xl sm:text-5xl md:text-6xl font-black tracking-tight text-[#0A0A0A] leading-[1.12]">
            Questions? We&apos;ve Got{' '}
            <span className="inline-block bg-[#FF2E63] text-white px-3 sm:px-4 py-0.5 border-2 border-[#0A0A0A] shadow-[4px_4px_0px_0px_#0A0A0A] -rotate-1">
              Answers.
            </span>
          </h2>

          {/* Supporting Description */}
          <p className="mt-5 text-base sm:text-lg text-neutral-700 font-medium max-w-2xl leading-relaxed">
            Everything you need to know about turning long-form videos into engaging short-form content with Clippora.
          </p>
        </div>

        {/* Interactive Accordion List */}
        <div className="max-w-3xl mx-auto flex flex-col gap-4">
          {faqs.map((faq, index) => {
            const isOpen = openIndex === index
            const questionNumber = `0${index + 1}`
            const contentId = `faq-content-${index}`
            const buttonId = `faq-button-${index}`

            return (
              <div
                key={faq.id}
                className={`rounded-xl border-2 border-[#0A0A0A] bg-white transition-all duration-200 overflow-hidden ${
                  isOpen
                    ? 'shadow-[5px_5px_0px_0px_#FF2E63]'
                    : 'shadow-[4px_4px_0px_0px_#0A0A0A] hover:shadow-[5px_5px_0px_0px_#0A0A0A] hover:-translate-y-0.5'
                }`}
              >
                {/* Accordion Trigger Button */}
                <button
                  id={buttonId}
                  aria-expanded={isOpen}
                  aria-controls={contentId}
                  onClick={() => toggleAccordion(index)}
                  className="w-full flex items-center justify-between gap-4 p-5 sm:p-6 text-left cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63] focus-visible:ring-inset group transition-colors"
                >
                  <div className="flex items-start sm:items-center gap-3.5">
                    {/* Index Tape Tag */}
                    <span
                      className={`shrink-0 w-8 h-8 rounded font-mono font-black text-xs flex items-center justify-center border border-[#0A0A0A] shadow-[1px_1px_0px_0px_#0A0A0A] transition-colors ${
                        isOpen
                          ? 'bg-[#FF2E63] text-white'
                          : 'bg-[#FFE600] text-[#0A0A0A] group-hover:bg-[#FF2E63] group-hover:text-white'
                      }`}
                    >
                      {questionNumber}
                    </span>

                    {/* Question Text */}
                    <h3 className="text-base sm:text-lg font-black text-[#0A0A0A] group-hover:text-[#FF2E63] transition-colors tracking-tight">
                      {faq.question}
                    </h3>
                  </div>

                  {/* Toggle Indicator Button */}
                  <div
                    className={`shrink-0 w-8 h-8 rounded-lg border-2 border-[#0A0A0A] flex items-center justify-center transition-all ${
                      isOpen
                        ? 'bg-[#0A0A0A] text-white shadow-[2px_2px_0px_0px_#FF2E63]'
                        : 'bg-[#F5F5F5] text-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A] group-hover:bg-[#FFE600]'
                    }`}
                  >
                    {isOpen ? (
                      <Minus className="w-4 h-4 stroke-[3]" />
                    ) : (
                      <Plus className="w-4 h-4 stroke-[3]" />
                    )}
                  </div>
                </button>

                {/* Collapsible Answer Region */}
                <div
                  id={contentId}
                  role="region"
                  aria-labelledby={buttonId}
                  className={`grid transition-[grid-template-rows] duration-200 ease-out ${
                    isOpen ? 'grid-rows-[1fr]' : 'grid-rows-[0fr]'
                  }`}
                >
                  <div className="overflow-hidden">
                    <div className="p-5 sm:p-6 pt-0 bg-white">
                      <div className="p-4 rounded-lg bg-[#F5F5F5] border-2 border-[#0A0A0A] text-neutral-800 text-sm sm:text-base font-medium leading-relaxed">
                        <div className="flex items-center gap-2 mb-2 pb-1.5 border-b border-[#0A0A0A]/10 text-[10px] font-mono font-bold text-neutral-500 uppercase tracking-wider">
                          <HelpCircle className="w-3 h-3 text-[#FF2E63]" />
                          <span>TOPIC // {faq.category}</span>
                        </div>
                        <p>{faq.answer}</p>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      </Container>
    </section>
  )
}

export default FAQ
