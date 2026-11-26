import { HardDrive } from 'lucide-react'
import type { StorageSummaryResponse } from '../../types/api'

export interface StorageSummaryBarProps {
  summary: StorageSummaryResponse | null
  isLoading: boolean
  hasError: boolean
}

export const StorageSummaryBar = ({
  summary,
  isLoading,
  hasError,
}: StorageSummaryBarProps) => {
  const items = [
    {
      label: 'Stored Videos',
      value: isLoading
        ? '…'
        : hasError || !summary
          ? 'Unavailable'
          : String(summary.total_videos_db),
    },
    {
      label: 'Video Files',
      value: isLoading
        ? '…'
        : hasError || !summary
          ? 'Unavailable'
          : String(summary.total_video_files),
    },
    {
      label: 'Video Storage',
      value: isLoading
        ? '…'
        : hasError || !summary
          ? 'Unavailable'
          : summary.human_readable_video,
    },
    {
      label: 'Thumbnail Storage',
      value: isLoading
        ? '…'
        : hasError || !summary
          ? 'Unavailable'
          : summary.human_readable_thumbnail,
    },
    {
      label: 'Total Usage',
      value: isLoading
        ? '…'
        : hasError || !summary
          ? 'Unavailable'
          : summary.human_readable_total,
    },
  ]

  return (
    <section
      aria-labelledby="storage-summary-heading"
      className="bg-white border-2 border-[#0A0A0A] rounded-xl p-4 sm:p-5 shadow-[4px_4px_0px_0px_#0A0A0A]"
    >
      <div className="flex items-center gap-2 mb-3">
        <HardDrive className="w-4 h-4 text-[#FF2E63]" aria-hidden="true" />
        <h3
          id="storage-summary-heading"
          className="text-xs font-mono font-bold uppercase tracking-wider text-[#0A0A0A]"
        >
          Local Storage Summary
        </h3>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
        {items.map((item) => (
          <div
            key={item.label}
            className="p-3 rounded-lg bg-[#F5F5F5] border-2 border-[#0A0A0A]"
          >
            <p className="text-[11px] font-mono font-bold uppercase tracking-wider text-neutral-600">
              {item.label}
            </p>
            <p className="mt-1 text-base sm:text-lg font-black text-[#0A0A0A] font-mono">
              {item.value}
            </p>
          </div>
        ))}
      </div>
    </section>
  )
}
