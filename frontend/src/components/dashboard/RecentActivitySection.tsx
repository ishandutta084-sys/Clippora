import { Activity } from 'lucide-react'

export const RecentActivitySection = () => {
  return (
    <section
      aria-labelledby="recent-activity-heading"
      className="bg-white border-2 border-[#0A0A0A] rounded-xl p-6 shadow-[4px_4px_0px_0px_#0A0A0A]"
    >
      <div className="flex items-center justify-between gap-3 pb-4 border-b-2 border-[#0A0A0A]">
        <div>
          <h3 id="recent-activity-heading" className="text-lg font-black tracking-tight text-[#0A0A0A]">
            Recent Activity &amp; Jobs
          </h3>
          <p className="text-xs text-neutral-600">
            Transcription and batch rendering job history
          </p>
        </div>
        <span className="px-2 py-0.5 text-[11px] font-mono font-bold uppercase tracking-wider bg-[#F5F5F5] text-[#0A0A0A] border border-[#0A0A0A] rounded">
          Unavailable
        </span>
      </div>

      <div className="mt-4 p-5 rounded-lg border-2 border-dashed border-[#0A0A0A] bg-[#F5F5F5]">
        <div className="flex items-start gap-3">
          <div className="flex items-center justify-center w-9 h-9 rounded-lg bg-[#FFE600] text-[#0A0A0A] border-2 border-[#0A0A0A] shrink-0">
            <Activity className="w-4 h-4" aria-hidden="true" />
          </div>
          <div>
            <p className="text-sm font-bold text-[#0A0A0A]">
              Global job list endpoint not yet available
            </p>
            <p className="text-xs text-neutral-700 mt-1 leading-relaxed">
              The backend currently exposes individual job lookups (
              <code className="font-mono bg-white px-1 py-0.5 border border-[#0A0A0A] rounded">
                GET /api/jobs/&#123;job_id&#125;
              </code>{' '}
              and{' '}
              <code className="font-mono bg-white px-1 py-0.5 border border-[#0A0A0A] rounded">
                GET /api/render/batches/&#123;job_id&#125;
              </code>
              ) without a paginated list endpoint for recent jobs.
            </p>
            <p className="text-xs text-neutral-600 mt-2">
              Planned columns once available: Job type, Video filename, Status, Progress, and Last updated.
            </p>
          </div>
        </div>
      </div>
    </section>
  )
}
