import { useMemo, useState } from 'react'
import Board from '../components/Board'
import MoveList from '../components/MoveList'
import NavigationControls from '../components/NavigationControls'
import PlayerBar from '../components/PlayerBar'
import { useGameNavigation } from '../hooks/useGameNavigation'
import { parseGame, sideOf, type ParsedGame } from '../lib/pgn'

interface GameReviewProps {
  pgn: string
  username: string
}

export default function GameReview({ pgn, username }: GameReviewProps) {
  const game = useMemo(() => {
    try {
      return parseGame(pgn)
    } catch {
      return null
    }
  }, [pgn])

  if (!game) {
    return (
      <p role="alert" className="p-8 text-center">
        This game could not be read. Its PGN is not valid.
      </p>
    )
  }
  // A new game starts again from its first position.
  return <Review key={pgn} game={game} username={username} />
}

function Review({ game, username }: { game: ParsedGame; username: string }) {
  const userSide = sideOf(game, username)
  const [flipped, setFlipped] = useState(false)
  const navigation = useGameNavigation(game.moves.length)

  const opponentSide = userSide === 'white' ? 'black' : 'white'
  const bottomSide = flipped ? opponentSide : userSide
  const topSide = flipped ? userSide : opponentSide
  const currentMove = game.moves[navigation.ply - 1]

  return (
    <main className="mx-auto flex max-w-[1500px] flex-col gap-4 p-3 lg:h-screen lg:flex-row lg:justify-center lg:gap-6 lg:p-4">
      <section aria-label="Board" className="w-full lg:w-[min(58vw,calc(100vh-7rem))]">
        <PlayerBar player={game[topSide]} side={topSide} isUser={topSide === userSide} />
        <Board fen={currentMove?.fenAfter ?? game.startFen} orientation={bottomSide} lastMove={currentMove} />
        <PlayerBar player={game[bottomSide]} side={bottomSide} isUser={bottomSide === userSide} />
      </section>

      <section
        aria-label="Game review"
        className="flex h-[26rem] w-full flex-col overflow-hidden rounded-lg bg-panel lg:h-full lg:w-[min(38vw,30rem)]"
      >
        <header className="border-b border-white/5 px-4 py-3">
          <h1 className="text-base font-bold">{game.event ?? 'Game review'}</h1>
          <p className="text-sm text-ink-faint">
            {[game.date?.replaceAll('.', '-'), game.result].filter(Boolean).join(' · ')}
          </p>
        </header>
        <MoveList moves={game.moves} currentPly={navigation.ply} onSelect={navigation.goTo} />
        <footer className="border-t border-white/5 p-3">
          <NavigationControls
            navigation={navigation}
            totalPlies={game.moves.length}
            onFlip={() => setFlipped((value) => !value)}
          />
        </footer>
      </section>
    </main>
  )
}
