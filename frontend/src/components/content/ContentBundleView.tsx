import { Trash2 } from 'lucide-react'
import type { FullClipContentBundle, UpdateContentSelectionRequest } from '../../types/api'
import { formatDate, formatDuration } from '../../utils/formatters'
import { CopyButton } from './CopyButton'

export interface ContentBundleViewProps {
  bundle: FullClipContentBundle
  isUpdating: boolean
  isDeleting: boolean
  onSelectVariation: (
    contentId: string,
    payload: UpdateContentSelectionRequest
  ) => void
  onDeleteVersion: (contentId: string) => void
}

export const ContentBundleView = ({
  bundle,
  isUpdating,
  isDeleting,
  onSelectVariation,
  onDeleteVersion,
}: ContentBundleViewProps) => {
  const { content, packages } = bundle
  const activePackage =
    packages.find((pkg) => pkg.target_platform === content.target_platform) ??
    packages[0] ??
    null

  return (
    <div className="space-y-6">
      {/* Version Header */}
      <div className="bg-white border-2 border-[#0A0A0A] rounded-xl p-5 shadow-[4px_4px_0px_0px_#0A0A0A] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="px-2 py-0.5 text-[11px] font-mono font-bold uppercase bg-[#FFE600] text-[#0A0A0A] border border-[#0A0A0A] rounded">
              Version {content.version_number}
            </span>
            <span className="px-2 py-0.5 text-[11px] font-mono font-bold uppercase bg-[#F5F5F5] text-[#0A0A0A] border border-[#0A0A0A] rounded">
              {content.target_platform}
            </span>
            <span className="px-2 py-0.5 text-[11px] font-mono font-bold uppercase bg-[#F5F5F5] text-[#0A0A0A] border border-[#0A0A0A] rounded">
              {content.language}
            </span>
          </div>
          <p className="text-xs font-mono text-neutral-600">
            Created {formatDate(String(content.created_at))} • Method: {content.generation_method}
          </p>
        </div>

        <button
          type="button"
          disabled={isDeleting}
          onClick={() => onDeleteVersion(content.content_id)}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-bold bg-white text-[#FF2E63] border-2 border-[#0A0A0A] rounded-lg hover:bg-[#FF2E63] hover:text-white disabled:opacity-50 shrink-0"
        >
          <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
          <span>{isDeleting ? 'Deleting…' : 'Delete Version'}</span>
        </button>
      </div>

      {/* Platform-Ready Package */}
      {activePackage && (
        <section
          aria-label="Platform formatted package"
          className="bg-white border-2 border-[#0A0A0A] rounded-xl p-5 shadow-[4px_4px_0px_0px_#0A0A0A] space-y-3"
        >
          <div className="flex items-center justify-between gap-3">
            <div>
              <h4 className="text-sm font-mono font-bold uppercase tracking-wider text-[#0A0A0A]">
                Platform-Ready Package ({activePackage.target_platform})
              </h4>
              <p className="text-xs text-neutral-600">
                Formatted output ready to copy without any platform reach guarantees.
              </p>
            </div>
            <CopyButton text={activePackage.combined_text} label="Copy Full Package" />
          </div>

          <pre className="p-4 rounded-lg border-2 border-[#0A0A0A] bg-[#F5F5F5] text-xs font-mono text-[#0A0A0A] whitespace-pre-wrap break-words">
            {activePackage.combined_text}
          </pre>
        </section>
      )}

      {/* Titles */}
      {content.title_variations.length > 0 && (
        <section className="bg-white border-2 border-[#0A0A0A] rounded-xl p-5 shadow-[4px_4px_0px_0px_#0A0A0A] space-y-3">
          <h4 className="text-sm font-mono font-bold uppercase tracking-wider text-[#0A0A0A]">
            Titles ({content.title_variations.length})
          </h4>
          <div className="space-y-2.5">
            {content.title_variations.map((item) => {
              const isSelected = content.title === item.title
              return (
                <div
                  key={item.variation_id}
                  className={`p-3.5 rounded-lg border-2 border-[#0A0A0A] flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                    isSelected ? 'bg-[#FFE600]/25' : 'bg-[#F5F5F5]'
                  }`}
                >
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="px-1.5 py-0.5 text-[10px] font-mono font-bold uppercase bg-white border border-[#0A0A0A] rounded">
                        {item.style}
                      </span>
                      {isSelected && (
                        <span className="px-1.5 py-0.5 text-[10px] font-mono font-bold uppercase bg-[#FF2E63] text-white rounded">
                          Selected
                        </span>
                      )}
                    </div>
                    <p className="text-sm font-bold text-[#0A0A0A]">{item.title}</p>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    {!isSelected && (
                      <button
                        type="button"
                        disabled={isUpdating}
                        onClick={() =>
                          onSelectVariation(content.content_id, {
                            title_variation_id: item.variation_id,
                          })
                        }
                        className="px-2.5 py-1 text-xs font-bold bg-[#0A0A0A] text-white rounded-md hover:bg-neutral-800 disabled:opacity-50"
                      >
                        Select
                      </button>
                    )}
                    <CopyButton text={item.title} />
                  </div>
                </div>
              )
            })}
          </div>
        </section>
      )}

      {/* Hooks */}
      {content.hook_variations.length > 0 && (
        <section className="bg-white border-2 border-[#0A0A0A] rounded-xl p-5 shadow-[4px_4px_0px_0px_#0A0A0A] space-y-3">
          <h4 className="text-sm font-mono font-bold uppercase tracking-wider text-[#0A0A0A]">
            Hooks ({content.hook_variations.length})
          </h4>
          <div className="space-y-2.5">
            {content.hook_variations.map((item) => {
              const isSelected = content.hook === item.text
              return (
                <div
                  key={item.variation_id}
                  className={`p-3.5 rounded-lg border-2 border-[#0A0A0A] flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                    isSelected ? 'bg-[#FFE600]/25' : 'bg-[#F5F5F5]'
                  }`}
                >
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`px-1.5 py-0.5 text-[10px] font-mono font-bold uppercase border border-[#0A0A0A] rounded ${
                          item.is_spoken
                            ? 'bg-[#FFE600] text-[#0A0A0A]'
                            : 'bg-white text-[#0A0A0A]'
                        }`}
                      >
                        {item.is_spoken
                          ? 'Spoken Hook (Verbatim Transcript)'
                          : 'AI-Generated Editorial Hook (Not Spoken)'}
                      </span>
                      {item.is_spoken &&
                        item.source_start_time !== null &&
                        item.source_start_time !== undefined &&
                        item.source_end_time !== null &&
                        item.source_end_time !== undefined && (
                          <span className="text-[11px] font-mono text-neutral-600">
                            {formatDuration(item.source_start_time)}–
                            {formatDuration(item.source_end_time)}
                          </span>
                        )}
                      {isSelected && (
                        <span className="px-1.5 py-0.5 text-[10px] font-mono font-bold uppercase bg-[#FF2E63] text-white rounded">
                          Selected
                        </span>
                      )}
                    </div>
                    <p className="text-sm font-bold text-[#0A0A0A]">{item.text}</p>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    {!isSelected && (
                      <button
                        type="button"
                        disabled={isUpdating}
                        onClick={() =>
                          onSelectVariation(content.content_id, {
                            hook_variation_id: item.variation_id,
                          })
                        }
                        className="px-2.5 py-1 text-xs font-bold bg-[#0A0A0A] text-white rounded-md hover:bg-neutral-800 disabled:opacity-50"
                      >
                        Select
                      </button>
                    )}
                    <CopyButton text={item.text} />
                  </div>
                </div>
              )
            })}
          </div>
        </section>
      )}

      {/* Captions */}
      {content.caption_variations.length > 0 && (
        <section className="bg-white border-2 border-[#0A0A0A] rounded-xl p-5 shadow-[4px_4px_0px_0px_#0A0A0A] space-y-3">
          <h4 className="text-sm font-mono font-bold uppercase tracking-wider text-[#0A0A0A]">
            Captions ({content.caption_variations.length})
          </h4>
          <div className="space-y-2.5">
            {content.caption_variations.map((item) => {
              const isSelected = content.caption === item.caption
              return (
                <div
                  key={item.variation_id}
                  className={`p-3.5 rounded-lg border-2 border-[#0A0A0A] flex flex-col sm:flex-row sm:items-start justify-between gap-3 ${
                    isSelected ? 'bg-[#FFE600]/25' : 'bg-[#F5F5F5]'
                  }`}
                >
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="px-1.5 py-0.5 text-[10px] font-mono font-bold uppercase bg-white border border-[#0A0A0A] rounded">
                        {item.style}
                      </span>
                      {isSelected && (
                        <span className="px-1.5 py-0.5 text-[10px] font-mono font-bold uppercase bg-[#FF2E63] text-white rounded">
                          Selected
                        </span>
                      )}
                    </div>
                    <p className="text-xs sm:text-sm text-[#0A0A0A] whitespace-pre-wrap">
                      {item.caption}
                    </p>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    {!isSelected && (
                      <button
                        type="button"
                        disabled={isUpdating}
                        onClick={() =>
                          onSelectVariation(content.content_id, {
                            caption_variation_id: item.variation_id,
                          })
                        }
                        className="px-2.5 py-1 text-xs font-bold bg-[#0A0A0A] text-white rounded-md hover:bg-neutral-800 disabled:opacity-50"
                      >
                        Select
                      </button>
                    )}
                    <CopyButton text={item.caption} />
                  </div>
                </div>
              )
            })}
          </div>
        </section>
      )}

      {/* Descriptions */}
      {content.description_variations.length > 0 && (
        <section className="bg-white border-2 border-[#0A0A0A] rounded-xl p-5 shadow-[4px_4px_0px_0px_#0A0A0A] space-y-3">
          <h4 className="text-sm font-mono font-bold uppercase tracking-wider text-[#0A0A0A]">
            Descriptions ({content.description_variations.length})
          </h4>
          <div className="space-y-2.5">
            {content.description_variations.map((item) => {
              const isSelected = content.description === item.description
              return (
                <div
                  key={item.variation_id}
                  className={`p-3.5 rounded-lg border-2 border-[#0A0A0A] flex flex-col sm:flex-row sm:items-start justify-between gap-3 ${
                    isSelected ? 'bg-[#FFE600]/25' : 'bg-[#F5F5F5]'
                  }`}
                >
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="px-1.5 py-0.5 text-[10px] font-mono font-bold uppercase bg-white border border-[#0A0A0A] rounded">
                        {item.style}
                      </span>
                      {isSelected && (
                        <span className="px-1.5 py-0.5 text-[10px] font-mono font-bold uppercase bg-[#FF2E63] text-white rounded">
                          Selected
                        </span>
                      )}
                    </div>
                    <p className="text-xs sm:text-sm text-[#0A0A0A] whitespace-pre-wrap">
                      {item.description}
                    </p>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    {!isSelected && (
                      <button
                        type="button"
                        disabled={isUpdating}
                        onClick={() =>
                          onSelectVariation(content.content_id, {
                            description_variation_id: item.variation_id,
                          })
                        }
                        className="px-2.5 py-1 text-xs font-bold bg-[#0A0A0A] text-white rounded-md hover:bg-neutral-800 disabled:opacity-50"
                      >
                        Select
                      </button>
                    )}
                    <CopyButton text={item.description} />
                  </div>
                </div>
              )
            })}
          </div>
        </section>
      )}

      {/* Hashtags */}
      {content.hashtags.length > 0 && (
        <section className="bg-white border-2 border-[#0A0A0A] rounded-xl p-5 shadow-[4px_4px_0px_0px_#0A0A0A] space-y-3">
          <div className="flex items-center justify-between gap-3">
            <h4 className="text-sm font-mono font-bold uppercase tracking-wider text-[#0A0A0A]">
              Hashtags ({content.hashtags.length})
            </h4>
            <CopyButton text={content.hashtags.join(' ')} label="Copy Hashtags" />
          </div>
          <div className="flex flex-wrap gap-2">
            {content.hashtags.map((tag) => (
              <span
                key={tag}
                className="px-2.5 py-1 text-xs font-mono font-bold bg-[#F5F5F5] text-[#0A0A0A] border-2 border-[#0A0A0A] rounded-md"
              >
                {tag}
              </span>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
