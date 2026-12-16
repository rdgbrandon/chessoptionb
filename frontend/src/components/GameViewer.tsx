import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { humanMoveUrl, type HumanMove as Prediction } from '../api'
import type { AnalysisState } from '../hooks/useAnalysis'
import { positionOf, useBoardView } from '../hooks/useBoardView'
import { useCoach } from '../hooks/useCoach'
import { Speaker, useCoaches } from '../hooks/useCoaches'
import { useGameNavigation } from '../hooks/useGameNavigation'
import { useJson } from '../hooks/useJson'
import { CLASSIFICATIONS, hasBetterMove } from '../lib/classification'
import { parseGame, sideOf, type ParsedGame } from '../lib/pgn'
import AnalysisSummary from './AnalysisSummary'
import Board from './Board'
import CoachChat from './CoachChat'
import CoachPicker from './CoachPicker'
import EvalBar from './EvalBar'
import GameSummary from './GameSummary'
import HumanMove from './HumanMove'
import MoveCard from './MoveCard'
import MoveList from './MoveList'
import NavigationControls from './NavigationControls'
import PlayerBar from './PlayerBar'

interface GameViewerProps {
  gameId: string
  pgn: string
  /** The player under review; the board faces their side. */
  username: string
  /** Title block of the side panel. */
  header?: ReactNode
  analysis: AnalysisState
  onRetryAnalysis: () => void
  /** Whether the backend can tell what players of some level would play. */
  hasHumanModel?: boolean
}

/** Steps through one game: board, players, move list, controls and the coach. */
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

type Tab = 'review' | 'chat'
const TABS: [Tab, string][] = [
  ['review', 'Review'],
  ['chat', 'Ask the coach'],
]

function Viewer({ gameId, game, username, header, analysis, onRetryAnalysis, hasHumanModel }: ViewerProps) {
  const userSide = sideOf(game, username)
  const [flipped, setFlipped] = useState(false)
  const [tab, setTab] = useState<Tab>('review')
  const [humanView, setHumanView] = useState(false)
  const navigation = useGameNavigation(game.moves.length)
  const { coachOf, chooseFor, isReady } = useCoaches()
  const reviewer = coachOf(gameId)
  const coach = useCoach(gameId, userSide, reviewer.id, analysis.status === 'done' && isReady)
  const board = useBoardView(navigation.ply)

  // The review stays with this coach, also if the user chooses another one for new reviews.
  const isReviewed = coach.summary.status === 'done'
  useEffect(() => {
    if (isReviewed) chooseFor(gameId, reviewer.id)
  }, [isReviewed, gameId, reviewer.id, chooseFor])

  const opponentSide = userSide === 'white' ? 'black' : 'white'
  const bottomSide = flipped ? opponentSide : userSide
  const topSide = flipped ? userSide : opponentSide
  const currentMove = game.moves[navigation.ply - 1]

  const review = analysis.status === 'done' ? analysis.review : undefined
  const moveReview = review?.moves[navigation.ply - 1]
  const bestMove = currentMove && moveReview && hasBetterMove(moveReview, currentMove.uci) ? moveReview.best.uci : undefined
  const fenBefore = game.moves[navigation.ply - 2]?.fenAfter ?? game.startFen
  // A player without a choice tells nothing about other players.
  const canCompare = hasHumanModel && moveReview !== undefined && moveReview.classification !== 'forced'
  const showsHumans = canCompare && humanView && !board.view
  const human = useJson<Prediction>(showsHumans ? humanMoveUrl(gameId, navigation.ply) : null)

  const position = board.view
    ? positionOf(board.view)
    : showsHumans
      ? // The prediction is about the position in which the player had to choose.
        { fen: fenBefore, playedMove: currentMove?.uci, bestMove, heat: human.data?.heat }
      : {
          fen: currentMove?.fenAfter ?? game.startFen,
          lastMove: currentMove,
          classification: moveReview?.classification,
          bestMove,
        }

  /** The next strong move or error of either player, or else simply the next move. */
  function goToNext() {
    const notable = review?.moves.find(
      ({ ply, classification }) => ply > navigation.ply && CLASSIFICATIONS[classification].notable,
    )
    navigation.goTo(notable?.ply ?? navigation.ply + 1)
  }

  const panel =
    tab === 'chat' ? (
      <CoachChat
        chat={coach.chat}
        moves={game.moves}
        currentPly={navigation.ply}
        onAsk={coach.ask}
        isReady={review !== undefined}
      />
    ) : (
      <>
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
          intro={
            review && <GameSummary summary={coach.summary} onRetry={coach.retrySummary} onSelect={navigation.goTo} />
          }
          detail={
            currentMove &&
            moveReview && (
              <MoveCard
                move={currentMove}
                review={moveReview}
                fenBefore={fenBefore}
                board={board}
                explanation={coach.explanations[navigation.ply]}
                humans={
                  showsHumans && (
                    <HumanMove move={currentMove} review={moveReview} prediction={human.data} error={human.error} />
                  )
                }
                onToggleHumans={canCompare ? () => setHumanView(!humanView) : undefined}
                onExplain={() => coach.explain(navigation.ply)}
                onAsk={() => setTab('chat')}
                onNext={navigation.ply < game.moves.length ? goToNext : undefined}
              />
            )
          }
        />
      </>
    )

  return (
    <main className="mx-auto flex max-w-[1500px] flex-col gap-4 p-3 lg:h-screen lg:flex-row lg:justify-center lg:gap-6 lg:p-4">
      <section aria-label="Board" className="w-full lg:w-[min(58vw,calc(100vh-5rem))]">
        <PlayerBar player={game[topSide]} side={topSide} isUser={topSide === userSide} />
        <div className="flex gap-2">
          <EvalBar evaluation={navigation.ply === 0 ? review?.start : moveReview?.evaluation} orientation={bottomSide} />
          <div className="min-w-0 flex-1">
            <Board
              {...position}
              orientation={bottomSide}
              onMove={board.view?.kind === 'retry' && !board.view.attempt ? board.tryMove : undefined}
            />
          </div>
        </div>
        <PlayerBar player={game[bottomSide]} side={bottomSide} isUser={bottomSide === userSide} />
      </section>

      <section
        aria-label="Game review"
        className="flex h-[40rem] w-full flex-col overflow-hidden rounded-lg bg-panel lg:h-full lg:w-[min(38vw,30rem)]"
      >
        <header className="space-y-2 border-b border-white/5 px-4 py-3">
          {header}
          <CoachPicker label="Coach for this review" coach={reviewer} onChange={(id) => chooseFor(gameId, id)} />
        </header>
        <div role="tablist" aria-label="Review panel" className="flex shrink-0 bg-black/20">
          {TABS.map(([name, label]) => (
            <button
              key={name}
              type="button"
              role="tab"
              id={`tab-${name}`}
              aria-selected={tab === name}
              aria-controls="review-panel"
              onClick={() => setTab(name)}
              className="flex-1 cursor-pointer py-2 text-sm font-semibold text-ink-faint hover:text-white aria-selected:bg-panel aria-selected:text-white"
            >
              {label}
            </button>
          ))}
        </div>
        <div role="tabpanel" id="review-panel" aria-labelledby={`tab-${tab}`} className="flex min-h-0 flex-1 flex-col">
          <Speaker value={reviewer}>{panel}</Speaker>
        </div>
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
