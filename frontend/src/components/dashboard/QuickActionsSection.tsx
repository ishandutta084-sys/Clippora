import { Link } from 'react-router-dom'
import { ArrowRight, Film, Sparkles, Upload, Video, type LucideIcon } from 'lucide-react'

interface QuickActionItem {
  label: string
  description: string
  to: string
  icon: LucideIcon
  highlight?: boolean
}

const QUICK_ACTIONS: QuickActionItem[] = [
  {
    label: 'Upload a video',
    description: 'Ingest a new source MP4 into the workspace',
    to: '/app/upload',
    icon: Upload,
    highlight: true,
  },
  {
    label: 'View all videos',
    description: 'Browse your uploaded source video library',
    to: '/app/videos',
    icon: Video,
  },
  {
    label: 'View generated clips',
    description: 'Inspect rendered vertical 9:16 clips & exports',
    to: '/app/clips',
    icon: Film,
  },
  {
    label: 'View generated content',
    description: 'Manage titles, hooks, captions, and hashtags',
    to: '/app/content',
    icon: Sparkles,
  },
]

export const QuickActionsSection = () => {
  return (
    <section
      aria-labelledby="quick-actions-heading"
      className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 shadow-[4px_4px_0px_0px_#0A0A0A]"
    >
      <div className="pb-4 border-b-2 border-[#0A0A0A]">
        <h3 id="quick-actions-heading" className="text-lg font-black tracking-tight text-[#0A0A0A]">
          Quick Actions
        </h3>
        <p className="text-xs text-neutral-600">
          Navigate directly to core workspace workflows
        </p>
      </div>

      <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-3">
        {QUICK_ACTIONS.map((action) => {
          const Icon = action.icon
          return (
            <Link
              key={action.to}
              to={action.to}
              className={`group flex items-center justify-between gap-3 p-3.5 rounded-lg border-2 border-[#0A0A0A] transition-all shadow-[2px_2px_0px_0px_#0A0A0A] hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63] ${
                action.highlight
                  ? 'bg-[#FFE600] text-[#0A0A0A]'
                  : 'bg-[#F5F5F5] text-[#0A0A0A] hover:bg-white'
              }`}
            >
              <div className="flex items-center gap-3 min-w-0">
                <div className="flex items-center justify-center w-9 h-9 rounded-lg bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] shrink-0">
                  <Icon className="w-4 h-4" aria-hidden="true" />
                </div>
                <div className="min-w-0">
                  <p className="text-sm font-bold text-[#0A0A0A] truncate">
                    {action.label}
                  </p>
                  <p className="text-xs text-neutral-700 truncate">
                    {action.description}
                  </p>
                </div>
              </div>
              <ArrowRight
                className="w-4 h-4 shrink-0 transition-transform group-hover:translate-x-0.5"
                aria-hidden="true"
              />
            </Link>
          )
        })}
      </div>
    </section>
  )
}
