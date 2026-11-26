import { useState } from 'react'
import { Film } from 'lucide-react'
import { videoService } from '../../services/videoService'

export interface VideoThumbnailProps {
  thumbnailUrl?: string | null
  thumbnailStatus?: string | null
  alt: string
  className?: string
}

export const VideoThumbnail = ({
  thumbnailUrl,
  thumbnailStatus,
  alt,
  className = 'w-24 h-14',
}: VideoThumbnailProps) => {
  const [imgFailed, setImgFailed] = useState(false)
  const resolvedUrl =
    thumbnailStatus === 'COMPLETED' && !imgFailed
      ? videoService.resolveThumbnailUrl(thumbnailUrl)
      : null

  if (!resolvedUrl) {
    return (
      <div
        className={`${className} rounded-lg bg-[#F5F5F5] border-2 border-[#0A0A0A] flex items-center justify-center shrink-0`}
        aria-label="No thumbnail available"
      >
        <Film className="w-5 h-5 text-neutral-500" aria-hidden="true" />
      </div>
    )
  }

  return (
    <img
      src={resolvedUrl}
      alt={alt}
      onError={() => setImgFailed(true)}
      className={`${className} rounded-lg object-cover border-2 border-[#0A0A0A] bg-[#0A0A0A] shrink-0`}
    />
  )
}
