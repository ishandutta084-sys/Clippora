import { useCallback, useEffect, useState } from 'react'
import { DashboardHeader } from '../components/dashboard/DashboardHeader'
import { OverviewStats } from '../components/dashboard/OverviewStats'
import { QuickActionsSection } from '../components/dashboard/QuickActionsSection'
import { RecentActivitySection } from '../components/dashboard/RecentActivitySection'
import { RecentVideosSection } from '../components/dashboard/RecentVideosSection'
import { ApiError } from '../services/apiClient'
import { videoService } from '../services/videoService'
import type { VideoListItem } from '../types/api'

interface DashboardState {
  videos: VideoListItem[]
  totalVideos: number | null
  processingVideos: number | null
  isLoading: boolean
  errorMessage: string | null
}

const INITIAL_STATE: DashboardState = {
  videos: [],
  totalVideos: null,
  processingVideos: null,
  isLoading: true,
  errorMessage: null,
}

export const DashboardPage = () => {
  const [state, setState] = useState<DashboardState>(INITIAL_STATE)
  const [refreshToken, setRefreshToken] = useState(0)

  const handleRefresh = useCallback(() => {
    setRefreshToken((prev) => prev + 1)
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    let active = true

    const loadDashboard = async () => {
      setState((prev) => ({
        ...prev,
        isLoading: true,
        errorMessage: null,
      }))

      try {
        const [recentResult, processingResult] = await Promise.all([
          videoService.listVideos({ page: 1, limit: 5 }, { signal: controller.signal }),
          videoService.listVideos(
            { page: 1, limit: 1, status: 'PROCESSING' },
            { signal: controller.signal }
          ),
        ])

        if (!active) {
          return
        }

        setState({
          videos: recentResult.items,
          totalVideos: recentResult.total_count,
          processingVideos: processingResult.total_count,
          isLoading: false,
          errorMessage: null,
        })
      } catch (error) {
        if (!active) {
          return
        }
        if (error instanceof ApiError && error.isAborted) {
          return
        }

        const message =
          error instanceof Error
            ? error.message
            : 'Unable to connect to the Clippora backend.'

        setState({
          videos: [],
          totalVideos: null,
          processingVideos: null,
          isLoading: false,
          errorMessage: message,
        })
      }
    }

    void loadDashboard()

    return () => {
      active = false
      controller.abort()
    }
  }, [refreshToken])

  return (
    <div className="space-y-6">
      <DashboardHeader onRefresh={handleRefresh} isRefreshing={state.isLoading} />

      <OverviewStats
        totalVideos={state.totalVideos}
        processingVideos={state.processingVideos}
        isLoading={state.isLoading}
        hasError={Boolean(state.errorMessage)}
      />

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        <div className="xl:col-span-7 space-y-6">
          <RecentVideosSection
            videos={state.videos}
            isLoading={state.isLoading}
            errorMessage={state.errorMessage}
            onRetry={handleRefresh}
          />
        </div>

        <div className="xl:col-span-5 space-y-6">
          <RecentActivitySection />
          <QuickActionsSection />
        </div>
      </div>
    </div>
  )
}

export default DashboardPage
