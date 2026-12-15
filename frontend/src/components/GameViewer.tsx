import { useMemo, useState, type ReactNode } from 'react'
import type { AnalysisState } from '../hooks/useAnalysis'
import { useGameNavigation } from '../hooks/useGameNavigation'
import { hasBetterMove } from '../lib/classification'
import { parseGame, sideOf, type ParsedGame } from '../lib/pgn'
import AnalysisSummary from './AnalysisSummary'
import Board from './Board'
import EvalBar from './EvalBar'
import MoveCard from './MoveCard'
import MoveList from './MoveList'
import NavigationControls from './NavigationControls'
import PlayerBar from './PlayerBar'

interface GameViewerProps {
  pgn: string
  /** The player under review; the board faces their side. */
  username: string
  /** Title block of the side panel. */
  header?: ReactNode
  analysis: AnalysisState
  onRetryAnalysis: () => void
}

/** Steps through one game: board, players, move list and controls. */
export default function GameViewer({ pgn, ...props }: GameViewerProps) {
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
  return <Viewer key={pgn} game={game} {...props} />
}

type ViewerProps = Omit<GameViewerProps, 'pgn'> & { game: ParsedGame }

function Viewer({ game, username, header, analysis, onRetryAnalysis }: ViewerProps) {
  const userSide = sideOf(game, username)
  const [flipped, setFlipped] = useState(false)
  const navigation = useGameNavigation(game.moves.length)

  const opponentSide = userSide === 'white' ? 'black' : 'white'
  const bottomSide = flipped ? opponentSide : userSide
  const topSide = flipped ? userSide : opponentSide
  const currentMove = game.moves[navigation.ply - 1]

  const review = analysis.status === 'done' ? analysis.review : undefined
  const moveReview = review?.moves[navigation.ply - 1]
  const bestMove = currentMove && moveReview && hasBetterMove(moveReview, currentMove.uci) ? moveReview.best.uci : undefined

  return (
    <main className="mx-auto flex max-w-[1500px] flex-col gap-4 p-3 lg:h-screen lg:flex-row lg:justify-center lg:gap-6 lg:p-4">
      <section aria-label="Board" className="w-full lg:w-[min(58vw,calc(100vh-5rem))]">
        <PlayerBar player={game[topSide]} side={topSide} isUser={topSide === userSide} />
        <div className="flex gap-2">
          <EvalBar evaluation={navigation.ply === 0 ? review?.start : moveReview?.evaluation} orientation={bottomSide} />
          <div className="min-w-0 flex-1">
            <Board
              fen={currentMove?.fenAfter ?? game.startFen}
              orientation={bottomSide}
              lastMove={currentMove}
              classification={moveReview?.classification}
              bestMove={bestMove}
            />
          </div>
        </div>
        <PlayerBar player={game[bottomSide]} side={bottomSide} isUser={bottomSide === userSide} />
      </section>

      <section
        aria-label="Game review"
        className="flex h-[40rem] w-full flex-col overflow-hidden rounded-lg bg-panel lg:h-full lg:w-[min(38vw,30rem)]"
      >
        {header && <header className="border-b border-white/5 px-4 py-3">{header}</header>}
        <AnalysisSummary
          analysis={analysis}
          onRetry={onRetryAnalysis}
          game={game}
          currentPly={navigation.ply}
          onSelect={navigation.goTo}
        />
        <MoveList
          moves={game.moves}
          currentPly={navigation.ply}
          onSelect={navigation.goTo}
          reviews={review?.moves}
          detail={currentMove && moveReview && <MoveCard move={currentMove} review={moveReview} />}
        />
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
