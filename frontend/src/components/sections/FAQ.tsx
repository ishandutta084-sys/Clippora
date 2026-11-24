import { useState } from 'react'
import { Plus, Minus, Sparkles, HelpCircle } from 'lucide-react'
import { Container } from '../ui/Container'

interface FAQItem {
  question: string
  answer: string
  tag: string
}

const faqs: FAQItem[] = [
  {
    question: 'What is Clippora?',
    answer:
      'Clippora is an AI-powered video clipping platform designed to help creators identify interesting moments in longer videos and turn them into short-form content.',
    tag: 'OVERVIEW',
  },
  {
    question: 'What types of videos can I use?',
    answer:
      'Clippora is being designed to support video uploads and supported YouTube links. Availability may depend on the source, format, and applicable platform permissions.',
    tag: 'FORMATS',
  },
  {
    question: 'How does Clippora find interesting moments?',
    answer:
      'It uses transcription and content analysis to identify potentially engaging sections. You can review the suggested moments rather than relying on a promise that every clip will go viral.',
    tag: 'AI CURATION',
  },
  {
    question: 'Can I choose how many clips I generate?',
    answer:
      'The planned workflow supports different clip quantities. The number of usable clips depends on the source video\'s content and the quality of the detected moments.',
    tag: 'OUTPUT',
  },
  {
    question: 'Will subtitles match what is actually said?',
    answer:
      'Subtitles are intended to be generated from the video\'s transcript and synchronized with the audio. Always review the result before publishing.',
    tag: 'CAPTIONS',
  },
  {
    question: 'Can I edit clips before downloading?',
    answer:
      'The planned workflow includes previewing clips and adjusting selected moments before export. More editing controls may be introduced as Clippora develops.',
    tag: 'EDITING',
  },
  {
    question: 'How long does processing take?',
    answer:
      'Processing time depends on video length, file size, transcription, and available hardware. We don\'t promise a fixed processing time.',
    tag: 'PERFORMANCE',
  },
  {
    question: 'Is Clippora free?',
    answer:
      'Clippora is currently being developed with a focus on accessible, low-cost video creation. Final pricing and plan details will be announced when they are ready.',
    tag: 'PRICING',
  },
]

export const FAQ = () => {
  // First item open by default per specification
  const [openIndex, setOpenIndex] = useState<number | null>(0)

  const toggleAccordion = (index: number) => {
    setOpenIndex(openIndex === index ? null : index)
  }

  return (
    <section id="faq" className="relative py-20 md:py-28 bg-white border-t-3 border-[#0A0A0A] overflow-hidden">
      <Container size="default">
        {/* Section Header */}
        <div className="flex flex-col items-center text-center max-w-3xl mx-auto mb-14 md:mb-20">
          {/* Section Badge */}
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-md bg-[#FFE600] text-[#0A0A0A] border-2 border-[#0A0A0A] shadow-[3px_3px_0px_0px_#0A0A0A] text-xs font-mono font-black tracking-wider uppercase mb-5 -rotate-1">
            <Sparkles className="w-3.5 h-3.5 text-[#FF2E63]" />
            <span>GOT QUESTIONS?</span>
          </div>

          {/* Headline */}
          <h2 className="text-3xl sm:text-5xl md:text-6xl font-black tracking-tight text-[#0A0A0A] leading-[1.12]">
            Questions? We&apos;ve Got{' '}
            <span className="inline-block bg-[#FF2E63] text-white px-3 sm:px-4 py-0.5 border-2 border-[#0A0A0A] shadow-[4px_4px_0px_0px_#0A0A0A] -rotate-1">
              Answers.
            </span>
          </h2>

          {/* Supporting Text */}
          <p className="mt-5 text-base sm:text-lg text-neutral-700 font-medium max-w-2xl leading-relaxed">
            Everything you need to know before turning your long videos into short-form content.
          </p>
        </div>

        {/* Accordion Stack Container */}
        <div className="max-w-3xl mx-auto flex flex-col gap-4">
          {faqs.map((faq, index) => {
            const isOpen = openIndex === index
            const questionNumber = `0${index + 1}`

            return (
              <div
                key={faq.question}
                className={`rounded-xl border-3 border-[#0A0A0A] transition-all duration-200 ${
                  isOpen
                    ? 'bg-white shadow-[6px_6px_0px_0px_#FFE600]'
                    : 'bg-neutral-50 shadow-[4px_4px_0px_0px_#0A0A0A] hover:bg-white hover:shadow-[5px_5px_0px_0px_#0A0A0A]'
                }`}
              >
                {/* Accordion Header / Toggle Button */}
                <button
                  type="button"
                  id={`faq-question-${index}`}
                  aria-expanded={isOpen}
                  aria-controls={`faq-answer-${index}`}
                  onClick={() => toggleAccordion(index)}
                  className="w-full text-left p-4 sm:p-5 flex items-center justify-between gap-4 cursor-pointer select-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63] focus-visible:ring-offset-2 rounded-xl"
                >
                  <div className="flex items-center gap-3 sm:gap-4 min-w-0">
                    {/* Tape-inspired Step Tag */}
                    <span
                      className={`font-mono text-xs font-black px-2 py-0.5 rounded border border-[#0A0A0A] shrink-0 ${
                        isOpen
                          ? 'bg-[#FFE600] text-[#0A0A0A]'
                          : 'bg-white text-neutral-700'
                      }`}
                    >
                      Q.{questionNumber}
                    </span>

                    <h3 className="text-base sm:text-lg font-black text-[#0A0A0A] tracking-tight leading-snug truncate sm:text-clip">
                      {faq.question}
                    </h3>
                  </div>

                  {/* Toggle Plus/Minus Icon Box */}
                  <div
                    className={`w-8 h-8 rounded-lg border-2 border-[#0A0A0A] flex items-center justify-center shrink-0 transition-colors shadow-[2px_2px_0px_0px_#0A0A0A] ${
                      isOpen
                        ? 'bg-[#FF2E63] text-white'
                        : 'bg-white text-[#0A0A0A] group-hover:bg-[#FFE600]'
                    }`}
                  >
                    {isOpen ? (
                      <Minus className="w-4 h-4 stroke-[3]" />
                    ) : (
                      <Plus className="w-4 h-4 stroke-[3]" />
                    )}
                  </div>
                </button>

                {/* Collapsible Answer Body */}
                {isOpen && (
                  <div
                    id={`faq-answer-${index}`}
                    role="region"
                    aria-labelledby={`faq-question-${index}`}
                    className="px-4 sm:px-5 pb-5 pt-1 border-t-2 border-neutral-200 animate-in fade-in slide-in-from-top-1 duration-150"
                  >
                    <p className="text-sm sm:text-base text-neutral-700 font-medium leading-relaxed">
                      {faq.answer}
                    </p>

                    <div className="mt-3 flex items-center gap-2 font-mono text-[10px] font-bold text-neutral-400 uppercase">
                      <span className="w-1.5 h-1.5 rounded-full bg-[#FF2E63]" />
                      <span>Topic: {faq.tag}</span>
                    </div>
                  </div>
                )}
              </div>
            )
          })}
        </div>

        {/* Bottom Help Ribbon */}
        <div className="mt-14 max-w-3xl mx-auto p-4 sm:p-5 rounded-xl bg-neutral-100 border-2 border-[#0A0A0A] shadow-[4px_4px_0px_0px_#0A0A0A] flex flex-col sm:flex-row items-center justify-between gap-3 text-center sm:text-left">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-[#FFE600] border border-[#0A0A0A] flex items-center justify-center text-[#0A0A0A] shrink-0 font-bold">
              <HelpCircle className="w-4 h-4" />
            </div>
            <p className="text-xs sm:text-sm font-bold text-[#0A0A0A]">
              Have a question not listed here? We are updating our workflow documentation regularly.
            </p>
          </div>
          <span className="text-xs font-mono font-black text-[#FF2E63] shrink-0 uppercase tracking-wider">
            EARLY ACCESS SUPPORT
          </span>
        </div>
      </Container>
    </section>
  )
}

export default FAQ
