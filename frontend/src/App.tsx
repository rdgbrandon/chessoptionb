import { Navigate, Route, Routes } from 'react-router'
import GameList from './pages/GameList'
import GameReview from './pages/GameReview'
import Home from './pages/Home'
import Profile from './pages/Profile'

export default function App() {
  return (
    <Routes>
      <Route index element={<Home />} />
      <Route path="players/:username" element={<GameList />} />
      <Route path="players/:username/profile" element={<Profile />} />
      <Route path="players/:username/games/:gameId" element={<GameReview />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
