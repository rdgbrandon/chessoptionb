import { Navigate, Route, Routes } from 'react-router'
import { CoachesProvider } from './hooks/useCoaches'
import Coaches from './pages/Coaches'
import GameList from './pages/GameList'
import GameReview from './pages/GameReview'
import Home from './pages/Home'
import Profile from './pages/Profile'
import Puzzles from './pages/Puzzles'

export default function App() {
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
