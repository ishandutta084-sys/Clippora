import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import WorkspaceLayout from './layouts/WorkspaceLayout'
import ClipsPage from './pages/ClipsPage'
import ContentPage from './pages/ContentPage'
import DashboardPage from './pages/DashboardPage'
import Home from './pages/Home'
import NotFoundPage from './pages/NotFoundPage'
import SettingsPage from './pages/SettingsPage'
import UploadPage from './pages/UploadPage'
import VideoDetailsPage from './pages/VideoDetailsPage'
import VideosPage from './pages/VideosPage'

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        {/* Marketing Landing Page */}
        <Route path="/" element={<Home />} />

        {/* Clippora Application Workspace */}
        <Route path="/app" element={<WorkspaceLayout />}>
          <Route index element={<Navigate to="/app/dashboard" replace />} />
          <Route path="dashboard" element={<DashboardPage />} />
          <Route path="videos" element={<VideosPage />} />
          <Route path="videos/:videoId" element={<VideoDetailsPage />} />
          <Route path="upload" element={<UploadPage />} />
          <Route path="clips" element={<ClipsPage />} />
          <Route path="content" element={<ContentPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>

        {/* Global Fallback */}
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </BrowserRouter>
  )
}

export default App
