import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import {
  ArrowLeft,
  Film,
  LayoutDashboard,
  Menu,
  Scissors,
  Settings,
  Sparkles,
  Upload,
  Video,
  X,
  type LucideIcon,
} from 'lucide-react'
import { API_BASE_URL } from '../services/apiClient'

export interface WorkspaceNavItem {
  label: string
  to: string
  icon: LucideIcon
  description: string
}

const WORKSPACE_NAV_ITEMS: WorkspaceNavItem[] = [
  {
    label: 'Dashboard',
    to: '/app/dashboard',
    icon: LayoutDashboard,
    description: 'Workspace overview and pipeline status',
  },
  {
    label: 'My Videos',
    to: '/app/videos',
    icon: Video,
    description: 'Source video library and metadata',
  },
  {
    label: 'Upload Video',
    to: '/app/upload',
    icon: Upload,
    description: 'Ingest new long-form source videos',
  },
  {
    label: 'Generated Clips',
    to: '/app/clips',
    icon: Film,
    description: 'Rendered vertical clips and batch exports',
  },
  {
    label: 'AI Content',
    to: '/app/content',
    icon: Sparkles,
    description: 'Titles, hooks, captions, and hashtags',
  },
  {
    label: 'Settings',
    to: '/app/settings',
    icon: Settings,
    description: 'API connection and workspace preferences',
  },
]

function getRouteMeta(pathname: string): WorkspaceNavItem | undefined {
  return WORKSPACE_NAV_ITEMS.find(
    (item) => pathname === item.to || pathname.startsWith(`${item.to}/`)
  )
}

export interface WorkspaceLayoutProps {
  headerSlot?: React.ReactNode
}

export const WorkspaceLayout = ({ headerSlot }: WorkspaceLayoutProps) => {
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const location = useLocation()
  const activeRoute = getRouteMeta(location.pathname)

  useEffect(() => {
    if (!mobileNavOpen) {
      return
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setMobileNavOpen(false)
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [mobileNavOpen])

  const renderNavLinks = () => (
    <ul className="space-y-1.5" role="list">
      {WORKSPACE_NAV_ITEMS.map((item) => {
        const Icon = item.icon
        return (
          <li key={item.to}>
            <NavLink
              to={item.to}
              onClick={() => setMobileNavOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm font-bold transition-all duration-150 border-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63] focus-visible:ring-offset-2 ${
                  isActive
                    ? 'bg-[#FFE600] text-[#0A0A0A] border-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A]'
                    : 'bg-white text-[#0A0A0A] border-transparent hover:border-[#0A0A0A] hover:bg-[#F5F5F5]'
                }`
              }
            >
              <Icon className="w-4 h-4 shrink-0" aria-hidden="true" />
              <span>{item.label}</span>
            </NavLink>
          </li>
        )
      })}
    </ul>
  )

  return (
    <div className="min-h-screen flex bg-[#F5F5F5] text-[#0A0A0A] selection:bg-[#FFE600] selection:text-[#0A0A0A]">
      <a
        href="#workspace-main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:px-4 focus:py-2 focus:bg-[#FFE600] focus:text-[#0A0A0A] focus:font-bold focus:border-2 focus:border-[#0A0A0A] focus:rounded-lg focus:shadow-[2px_2px_0px_0px_#0A0A0A]"
      >
        Skip to main content
      </a>

      {/* Desktop Sidebar */}
      <aside
        aria-label="Workspace Sidebar"
        className="hidden lg:flex lg:flex-col lg:w-64 lg:shrink-0 bg-white border-r-2 border-[#0A0A0A]"
      >
        <div className="h-16 px-5 flex items-center justify-between border-b-2 border-[#0A0A0A]">
          <Link
            to="/app/dashboard"
            className="flex items-center gap-2.5 group focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63] rounded-lg"
          >
            <div className="flex items-center justify-center w-8 h-8 rounded-lg bg-[#FF2E63] text-white border-2 border-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A] group-hover:-translate-y-0.5 transition-transform">
              <Scissors className="w-4 h-4 -rotate-45" aria-hidden="true" />
            </div>
            <span className="text-lg font-black tracking-tight text-[#0A0A0A]">
              Clippora<span className="text-[#FF2E63]">.</span>
            </span>
          </Link>
          <span className="text-[10px] font-mono font-bold uppercase tracking-wider bg-[#FFE600] text-[#0A0A0A] px-1.5 py-0.5 border border-[#0A0A0A] rounded">
            App
          </span>
        </div>

        <nav aria-label="Workspace Navigation" className="flex-1 p-4 overflow-y-auto">
          <p className="px-3.5 mb-2 text-[11px] font-mono font-bold uppercase tracking-wider text-neutral-500">
            Workspace
          </p>
          {renderNavLinks()}
        </nav>

        <div className="p-4 border-t-2 border-[#0A0A0A] bg-[#F5F5F5] space-y-3">
          <div className="px-3 py-2 bg-white border-2 border-[#0A0A0A] rounded-lg">
            <p className="text-[10px] font-mono font-bold uppercase tracking-wider text-neutral-500">
              API Target
            </p>
            <p className="text-xs font-mono font-semibold text-[#0A0A0A] truncate mt-0.5" title={API_BASE_URL}>
              {API_BASE_URL}
            </p>
          </div>
          <Link
            to="/"
            className="flex items-center justify-center gap-2 w-full px-3 py-2 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#0A0A0A] hover:text-white transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
          >
            <ArrowLeft className="w-3.5 h-3.5" aria-hidden="true" />
            <span>Back to Home</span>
          </Link>
        </div>
      </aside>

      {/* Mobile / Tablet Drawer Overlay */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Workspace Navigation Menu">
          <div
            className="fixed inset-0 bg-[#0A0A0A]/50"
            onClick={() => setMobileNavOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-50 flex flex-col w-72 max-w-[85vw] h-full bg-white border-r-2 border-[#0A0A0A] shadow-[6px_0px_0px_0px_#0A0A0A]">
            <div className="h-16 px-4 flex items-center justify-between border-b-2 border-[#0A0A0A]">
              <Link
                to="/app/dashboard"
                className="flex items-center gap-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63] rounded-lg"
              >
                <div className="flex items-center justify-center w-8 h-8 rounded-lg bg-[#FF2E63] text-white border-2 border-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A]">
                  <Scissors className="w-4 h-4 -rotate-45" aria-hidden="true" />
                </div>
                <span className="text-lg font-black tracking-tight text-[#0A0A0A]">
                  Clippora<span className="text-[#FF2E63]">.</span>
                </span>
              </Link>
              <button
                type="button"
                onClick={() => setMobileNavOpen(false)}
                aria-label="Close navigation menu"
                className="p-1.5 rounded-lg border-2 border-[#0A0A0A] bg-[#FFE600] text-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
              >
                <X className="w-4 h-4" aria-hidden="true" />
              </button>
            </div>

            <nav aria-label="Mobile Workspace Navigation" className="flex-1 p-4 overflow-y-auto">
              {renderNavLinks()}
            </nav>

            <div className="p-4 border-t-2 border-[#0A0A0A] bg-[#F5F5F5]">
              <Link
                to="/"
                className="flex items-center justify-center gap-2 w-full px-3 py-2 text-xs font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#0A0A0A] hover:text-white transition-colors"
              >
                <ArrowLeft className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Back to Home</span>
              </Link>
            </div>
          </aside>
        </div>
      )}

      {/* Main Column */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Workspace Header Bar */}
        <header className="h-16 bg-white border-b-2 border-[#0A0A0A] px-4 sm:px-6 lg:px-8 flex items-center justify-between gap-4 shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open navigation menu"
              aria-expanded={mobileNavOpen}
              className="lg:hidden p-2 rounded-lg border-2 border-[#0A0A0A] bg-[#FFE600] text-[#0A0A0A] shadow-[2px_2px_0px_0px_#0A0A0A] active:translate-x-[1px] active:translate-y-[1px] active:shadow-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
            >
              <Menu className="w-4 h-4" aria-hidden="true" />
            </button>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="text-[11px] font-mono font-bold uppercase tracking-wider text-neutral-500">
                  Workspace
                </span>
                <span className="text-neutral-400" aria-hidden="true">
                  /
                </span>
                <h1 className="text-base sm:text-lg font-black tracking-tight text-[#0A0A0A] truncate">
                  {activeRoute?.label ?? 'Clippora App'}
                </h1>
              </div>
              {activeRoute?.description && (
                <p className="hidden sm:block text-xs text-neutral-600 truncate">
                  {activeRoute.description}
                </p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-3 shrink-0">
            {headerSlot ?? (
              <span className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-mono font-bold bg-[#F5F5F5] text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-md">
                Phase 7.1 Shell
              </span>
            )}
          </div>
        </header>

        {/* Main Content Area */}
        <main id="workspace-main" className="flex-1 p-4 sm:p-6 lg:p-8 overflow-y-auto">
          <div className="max-w-6xl mx-auto">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}

export default WorkspaceLayout
