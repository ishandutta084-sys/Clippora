import { useCallback } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'

export function useLandingSectionNavigation() {
  const navigate = useNavigate()
  const location = useLocation()

  return useCallback(
    (sectionId: string) => {
      const hash = `#${sectionId}`

      if (location.pathname === '/' && location.hash === hash) {
        document.getElementById(sectionId)?.scrollIntoView({
          behavior: 'smooth',
          block: 'start',
        })
        return
      }

      navigate({ pathname: '/', hash })
    },
    [location.hash, location.pathname, navigate]
  )
}
