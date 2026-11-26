import { Link } from 'react-router-dom'
import { RefreshCw, Upload } from 'lucide-react'

export interface DashboardHeaderProps {
  onRefresh: () => void
  isRefreshing: boolean
}

export const DashboardHeader = ({ onRefresh, isRefreshing }: DashboardHeaderProps) => {
  return (
    <header className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 shadow-[4px_4px_0px_0px_#0A0A0A] flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
      <div>
        <div className="inline-flex items-center gap-2 px-2 py-0.5 text-[11px] font-mono font-bold uppercase tracking-wider bg-[#FFE600] text-[#0A0A0A] border border-[#0A0A0A] rounded mb-2">
          <span>Control Panel</span>
        </div>
        <h2 className="text-2xl sm:text-3xl font-black tracking-tight text-[#0A0A0A]">
          Dashboard
        </h2>
        <p className="mt-1 text-sm sm:text-base text-neutral-700">
          Monitor your source video library, pipeline activity, and jump into clip production.
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-3 shrink-0">
        <button
          type="button"
          onClick={onRefresh}
          disabled={isRefreshing}
          className="inline-flex items-center justify-center gap-2 px-3.5 py-2.5 text-sm font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#F5F5F5] active:translate-x-[1px] active:translate-y-[1px] active:shadow-none disabled:opacity-50 disabled:cursor-not-allowed transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
        >
          <RefreshCw
            className={`w-4 h-4 ${isRefreshing ? 'animate-spin' : ''}`}
            aria-hidden="true"
          />
          <span>Refresh</span>
        </button>

        <Link
          to="/app/upload"
          className="inline-flex items-center justify-center gap-2 px-4 py-2.5 text-sm font-bold bg-[#FF2E63] text-white border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#E01E53] active:translate-x-[1px] active:translate-y-[1px] active:shadow-none transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
        >
          <Upload className="w-4 h-4" aria-hidden="true" />
          <span>Upload Video</span>
        </Link>
      </div>
    </header>
  )
}
