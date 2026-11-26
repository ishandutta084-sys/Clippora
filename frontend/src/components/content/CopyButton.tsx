import { useEffect, useState } from 'react'
import { Check, Copy } from 'lucide-react'

export interface CopyButtonProps {
  text: string
  label?: string
  className?: string
}

export const CopyButton = ({
  text,
  label = 'Copy',
  className = '',
}: CopyButtonProps) => {
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    if (!copied) {
      return
    }
    const id = window.setTimeout(() => setCopied(false), 1500)
    return () => window.clearTimeout(id)
  }, [copied])

  const handleCopy = async () => {
    if (!text) {
      return
    }
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
    } catch {
      // Clipboard unavailable in restricted context
    }
  }

  return (
    <button
      type="button"
      onClick={() => void handleCopy()}
      disabled={!text}
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-md hover:bg-[#FFE600] disabled:opacity-40 transition-colors ${className}`}
    >
      {copied ? (
        <>
          <Check className="w-3.5 h-3.5 text-[#0A0A0A]" aria-hidden="true" />
          <span>Copied</span>
        </>
      ) : (
        <>
          <Copy className="w-3.5 h-3.5" aria-hidden="true" />
          <span>{label}</span>
        </>
      )}
    </button>
  )
}
