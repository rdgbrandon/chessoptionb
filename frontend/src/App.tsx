import { useEffect, useState } from 'react'
import { isBackendUp } from './api'
import GameReview from './pages/GameReview'
import { SAMPLE_PGN, SAMPLE_USERNAME } from './lib/sampleGame'

export default function App() {
  const [backendDown, setBackendDown] = useState(false)

  useEffect(() => {
    void isBackendUp().then((up) => setBackendDown(!up))
  }, [])

  return (
    <>
      {backendDown && (
        <p role="alert" className="bg-[#8b3a33] px-4 py-2 text-center text-sm font-semibold">
          The backend is not responding. Start it with “make dev”, then reload this page.
        </p>
      )}
      <GameReview pgn={SAMPLE_PGN} username={SAMPLE_USERNAME} />
    </>
  )
}
