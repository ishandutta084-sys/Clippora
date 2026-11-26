import { useEffect } from 'react'
import { AlertTriangle, Loader2, Trash2, X } from 'lucide-react'

export interface DeleteVideoDialogProps {
  isOpen: boolean
  filename: string
  isDeleting: boolean
  errorMessage: string | null
  onConfirm: () => void
  onCancel: () => void
}

export const DeleteVideoDialog = ({
  isOpen,
  filename,
  isDeleting,
  errorMessage,
  onConfirm,
  onCancel,
}: DeleteVideoDialogProps) => {
  useEffect(() => {
    if (!isOpen || isDeleting) {
      return
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        onCancel()
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [isOpen, isDeleting, onCancel])

  if (!isOpen) {
    return null
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#0A0A0A]/60"
      role="dialog"
      aria-modal="true"
      aria-labelledby="delete-dialog-title"
    >
      <div className="w-full max-w-md bg-white border-2 border-[#0A0A0A] rounded-xl p-6 shadow-[6px_6px_0px_0px_#0A0A0A] space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-lg bg-[#FF2E63] text-white border-2 border-[#0A0A0A] flex items-center justify-center shrink-0">
              <AlertTriangle className="w-5 h-5" aria-hidden="true" />
            </div>
            <h3 id="delete-dialog-title" className="text-lg font-black text-[#0A0A0A]">
              Delete Video
            </h3>
          </div>

          <button
            type="button"
            disabled={isDeleting}
            onClick={onCancel}
            aria-label="Close confirmation dialog"
            className="p-1 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] hover:bg-[#FFE600] disabled:opacity-50"
          >
            <X className="w-4 h-4" aria-hidden="true" />
          </button>
        </div>

        <p className="text-sm text-neutral-700 leading-relaxed">
          Are you sure you want to permanently delete{' '}
          <strong className="font-mono text-[#0A0A0A] break-all">{filename}</strong>?
          This removes the stored MP4 file, its thumbnail image, and associated database records.
        </p>

        {errorMessage && (
          <div
            role="alert"
            className="p-3 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] text-xs font-medium text-[#FF2E63]"
          >
            {errorMessage}
          </div>
        )}

        <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2.5 pt-2">
          <button
            type="button"
            disabled={isDeleting}
            onClick={onCancel}
            className="px-4 py-2 text-sm font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg hover:bg-[#F5F5F5] disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={isDeleting}
            onClick={onConfirm}
            className="inline-flex items-center justify-center gap-2 px-4 py-2 text-sm font-bold bg-[#FF2E63] text-white border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#E01E53] disabled:opacity-50"
          >
            {isDeleting ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
                <span>Deleting...</span>
              </>
            ) : (
              <>
                <Trash2 className="w-4 h-4" aria-hidden="true" />
                <span>Confirm Delete</span>
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  )
}
