import { Settings } from 'lucide-react'
import { PlaceholderView } from '../components/workspace/PlaceholderView'
import { API_BASE_URL } from '../services/apiClient'

export const SettingsPage = () => (
  <PlaceholderView
    title="Workspace Settings"
    route="/app/settings"
    icon={Settings}
    description={`Configure Clippora workspace defaults, rendering presets, and API connectivity (currently targeting ${API_BASE_URL} via VITE_API_BASE_URL). Interactive settings will be added in a future Phase 7 task.`}
    plannedCapabilities={[
      'Verify live FastAPI backend connectivity (/health)',
      'Default vertical conversion and smart-crop preferences',
      'Default subtitle styling and burn-in presets',
      'Default social platform and content language preferences',
    ]}
    primaryActionLabel="Back to Dashboard"
    primaryActionTo="/app/dashboard"
  />
)

export default SettingsPage
