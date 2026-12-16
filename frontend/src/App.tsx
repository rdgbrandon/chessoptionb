import { useState } from 'react'
import { Navigate, Route, Routes } from 'react-router'
import { FEATURES_URL, type Features } from './api'
import { CoachesProvider } from './hooks/useCoaches'
import { useJson } from './hooks/useJson'
import Coaches from './pages/Coaches'
import GameList from './pages/GameList'
import GameReview from './pages/GameReview'
import Home from './pages/Home'
import Profile from './pages/Profile'
import Puzzles from './pages/Puzzles'
import Setup from './pages/Setup'

export default function App() {
  const { data, retry } = useJson<Features>(FEATURES_URL)
  const [isSkipped, setSkipped] = useState(false)
  if (data?.accepts_key && !data.language_model.is_ready && !isSkipped) {
    return <Setup onSaved={retry} onSkip={() => setSkipped(true)} />
  }
  return (
    <CoachesProvider>
      <Routes>
        <Route index element={<Home />} />
        <Route path="coaches" element={<Coaches />} />
        <Route path="players/:username" element={<GameList />} />
        <Route path="players/:username/profile" element={<Profile />} />
        <Route path="players/:username/puzzles/:weakness" element={<Puzzles />} />
        <Route path="players/:username/games/:gameId" element={<GameReview />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </CoachesProvider>
  )
}
