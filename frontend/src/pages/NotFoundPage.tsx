import { Link } from 'react-router-dom'
import { AlertTriangle, ArrowLeft, LayoutDashboard } from 'lucide-react'

export const NotFoundPage = () => {
  return (
    <div className="min-h-screen flex items-center justify-center bg-[#F5F5F5] text-[#0A0A0A] p-4 sm:p-6 selection:bg-[#FFE600] selection:text-[#0A0A0A]">
      <main className="w-full max-w-lg bg-white border-2 border-[#0A0A0A] rounded-xl p-6 sm:p-8 shadow-[6px_6px_0px_0px_#0A0A0A]">
        <div className="inline-flex items-center gap-2 px-2.5 py-1 text-xs font-mono font-bold uppercase tracking-wider bg-[#FFE600] text-[#0A0A0A] border-2 border-[#0A0A0A] rounded mb-4">
          <AlertTriangle className="w-3.5 h-3.5" aria-hidden="true" />
          <span>404 — Route Not Found</span>
        </div>

        <h1 className="text-3xl sm:text-4xl font-black tracking-tight text-[#0A0A0A]">
          This timeline doesn&apos;t exist.
        </h1>

        <p className="mt-3 text-sm sm:text-base text-neutral-700 leading-relaxed">
          The page you requested could not be found. Return to the Clippora landing page or jump directly into the workspace.
        </p>

        <div className="mt-6 flex flex-col sm:flex-row gap-3">
          <Link
            to="/"
            className="inline-flex items-center justify-center gap-2 px-4 py-2.5 text-sm font-bold bg-white text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#0A0A0A] hover:text-white transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
          >
            <ArrowLeft className="w-4 h-4" aria-hidden="true" />
            <span>Back to Home</span>
          </Link>

          <Link
            to="/app/dashboard"
            className="inline-flex items-center justify-center gap-2 px-4 py-2.5 text-sm font-bold bg-[#FF2E63] text-white border-2 border-[#0A0A0A] rounded-lg shadow-[2px_2px_0px_0px_#0A0A0A] hover:bg-[#E01E53] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF2E63]"
          >
            <LayoutDashboard className="w-4 h-4" aria-hidden="true" />
            <span>Open Workspace</span>
          </Link>
        </div>
      </main>
    </div>
  )
}

export default NotFoundPage
