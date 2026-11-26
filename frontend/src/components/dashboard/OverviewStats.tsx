import { CheckCircle2, Film, Loader2, Video, type LucideIcon } from 'lucide-react'

export interface OverviewStatsProps {
  totalVideos: number | null
  processingVideos: number | null
  isLoading: boolean
  hasError: boolean
}

interface StatCardConfig {
  label: string
  value: string
  note: string
  icon: LucideIcon
  accentClass: string
  isUnavailable: boolean
}

export const OverviewStats = ({
  totalVideos,
  processingVideos,
  isLoading,
  hasError,
}: OverviewStatsProps) => {
  const cards: StatCardConfig[] = [
    {
      label: 'Total Uploaded Videos',
      value: isLoading
        ? '…'
        : hasError || totalVideos === null
          ? 'Unavailable'
          : String(totalVideos),
      note: hasError
        ? 'Could not reach /api/videos'
        : 'Live count from GET /api/videos',
      icon: Video,
      accentClass: 'bg-[#FFE600] text-[#0A0A0A]',
      isUnavailable: !isLoading && (hasError || totalVideos === null),
    },
    {
      label: 'Videos Processing',
      value: isLoading
        ? '…'
        : hasError || processingVideos === null
          ? 'Unavailable'
          : String(processingVideos),
      note: hasError
        ? 'Could not reach /api/videos'
        : 'Status = PROCESSING',
      icon: Loader2,
      accentClass: 'bg-[#FF2E63] text-white',
      isUnavailable: !isLoading && (hasError || processingVideos === null),
    },
    {
      label: 'Clips Generated',
      value: 'Unavailable',
      note: 'Requires backend clips list/count endpoint',
      icon: Film,
      accentClass: 'bg-[#F5F5F5] text-[#0A0A0A]',
      isUnavailable: true,
    },
    {
      label: 'Completed Exports',
      value: 'Unavailable',
      note: 'Requires backend render batch list endpoint',
      icon: CheckCircle2,
      accentClass: 'bg-[#F5F5F5] text-[#0A0A0A]',
      isUnavailable: true,
    },
  ]

  return (
    <section aria-labelledby="overview-stats-heading">
      <h3 id="overview-stats-heading" className="sr-only">
        Overview Statistics
      </h3>
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {cards.map((card) => {
          const Icon = card.icon
          return (
            <div
              key={card.label}
              className="bg-white border-2 border-[#0A0A0A] rounded-xl p-5 shadow-[4px_4px_0px_0px_#0A0A0A] flex flex-col justify-between gap-3"
            >
              <div className="flex items-start justify-between gap-3">
                <p className="text-xs font-mono font-bold uppercase tracking-wider text-neutral-600">
                  {card.label}
                </p>
                <div
                  className={`flex items-center justify-center w-9 h-9 rounded-lg border-2 border-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A] shrink-0 ${card.accentClass}`}
                >
                  <Icon className="w-4 h-4" aria-hidden="true" />
                </div>
              </div>

              <div>
                {isLoading && !card.isUnavailable ? (
                  <div
                    className="h-8 w-20 bg-[#F5F5F5] border border-[#0A0A0A] rounded animate-pulse"
                    aria-label="Loading statistic"
                  />
                ) : (
                  <p
                    className={`font-black tracking-tight ${
                      card.isUnavailable
                        ? 'text-lg font-mono text-neutral-500'
                        : 'text-3xl text-[#0A0A0A]'
                    }`}
                  >
                    {card.value}
                  </p>
                )}
                <p className="mt-1 text-xs text-neutral-600">{card.note}</p>
              </div>
            </div>
          )
        })}
      </div>
    </section>
  )
}
