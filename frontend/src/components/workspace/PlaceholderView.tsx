import type { LucideIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

export interface PlaceholderViewProps {
  title: string
  route: string
  description: string
  icon: LucideIcon
  plannedCapabilities: string[]
  primaryActionLabel?: string
  primaryActionTo?: string
}

export const PlaceholderView = ({
  title,
  route,
  description,
  icon: Icon,
  plannedCapabilities,
  primaryActionLabel,
  primaryActionTo,
}: PlaceholderViewProps) => {
  return (
    <section aria-labelledby="page-heading" className="space-y-6">
      {/* Main Editorial Card */}
      <div className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 sm:p-8 shadow-[4px_4px_0px_0px_#0A0A0A]">
        <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4">
          <div className="flex items-start gap-4">
            <div className="flex items-center justify-center w-12 h-12 rounded-xl bg-[#FFE600] text-[#0A0A0A] border-2 border-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A] shrink-0">
              <Icon className="w-6 h-6" aria-hidden="true" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2 mb-1.5">
                <span className="inline-block px-2 py-0.5 text-[11px] font-mono font-bold uppercase tracking-wider bg-[#FF2E63] text-white border border-[#0A0A0A] rounded">
                  Placeholder View
                </span>
                <code className="text-xs font-mono font-semibold text-neutral-600 bg-[#F5F5F5] px-2 py-0.5 rounded border border-[#0A0A0A]">
                  {route}
                </code>
              </div>
              <h2 id="page-heading" className="text-2xl sm:text-3xl font-black tracking-tight text-[#0A0A0A]">
                {title}
              </h2>
              <p className="mt-2 text-sm sm:text-base text-neutral-700 max-w-2xl leading-relaxed">
                {description}
              </p>
            </div>
          </div>

          {primaryActionLabel && primaryActionTo && (
            <Link
              to={primaryActionTo}
              className="inline-flex items-center justify-center px-4 py-2 text-sm font-bold bg-[#0A0A0A] text-white border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#FFE600] hover:bg-neutral-800 transition-colors shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
            >
              {primaryActionLabel}
            </Link>
          )}
        </div>
      </div>

      {/* Planned Scope Card */}
      <div className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 shadow-[4px_4px_0px_0px_#0A0A0A]">
        <h3 className="text-sm font-mono font-bold uppercase tracking-wider text-[#0A0A0A] mb-3">
          Planned in Upcoming Phase 7 Tasks
        </h3>
        <ul className="grid grid-cols-1 sm:grid-cols-2 gap-3" role="list">
          {plannedCapabilities.map((item) => (
            <li
              key={item}
              className="flex items-start gap-2.5 p-3 rounded-lg bg-[#F5F5F5] border-2 border-[#0A0A0A] text-sm font-medium text-[#0A0A0A]"
            >
              <span
                className="mt-1.5 w-2 h-2 rounded-full bg-[#FF2E63] shrink-0"
                aria-hidden="true"
              />
              <span>{item}</span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}
