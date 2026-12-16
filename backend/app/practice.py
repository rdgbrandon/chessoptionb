"""The player's own mistakes as puzzles. Stockfish gives the answers and checks every try."""

from typing import Literal

import chess
from pydantic import BaseModel, Field
from sqlalchemy import Engine
from sqlmodel import Session

from app.analysis.classify import BEST_MARGIN
from app.analysis.lines import settled_line
from app.analysis.player_model import PlayerModel
from app.analysis.review import game_positions
from app.analysis.weaknesses import Weakness
from app.analysis.winprob import win_pct
from app.db import Game
from app.engine.stockfish import EnginePool
from app.schemas import GameListItem, Side


class Puzzle(BaseModel):
    """A position in which the player went wrong. `line` is the engine's, in UCI notation, and starts with the answer."""

    game_id: str
    ply: int
    weakness: Weakness
    side: Side
    fen: str
    played_san: str
    best_san: str
    line: list[str]
    opponent: str
    end_time: int


class Attempt(BaseModel):
    """A move to try, in UCI notation."""

    move: str = Field(pattern=r"^[a-h][1-8][a-h][1-8][qrbn]?$")


class Verdict(BaseModel):
    """`good` moves are practically as good as the best one."""

    san: str
    verdict: Literal["best", "good", "wrong"]


async def puzzles(model: PlayerModel, weakness: Weakness, database: Engine, engines: EnginePool) -> list[Puzzle]:
    """The clearest examples of one weakness, the costliest first."""
    found = []
    for example in model.examples.get(weakness, []):
        with Session(database) as session:
            game = session.get(Game, example.game_id)
        if not game:
            continue
        item = GameListItem.for_player(game, model.username)
        before, after = game_positions(game.pgn)[example.ply - 1 : example.ply + 1]
        best = (await engines.analyse_position(before))[0]
        line = settled_line(before, best)
        found.append(
            Puzzle(
                game_id=game.id,
                ply=example.ply,
                weakness=weakness,
                side=item.side,
                fen=before.fen(),
                played_san=before.san(after.peek()),
                best_san=before.san(line[0]),
                line=[move.uci() for move in line],
                opponent=item.opponent,
                end_time=item.end_time,
            )
        )
    return found


async def judge(board: chess.Board, move: chess.Move, engines: EnginePool) -> Verdict:
    """Compare a legal move with the engine's best one."""
    best = (await engines.analyse_position(board))[0]
    san = board.san(move)
    if move.uci() == best.pv[0]:
        return Verdict(san=san, verdict="best")
    after = board.copy()
    after.push(move)
    reply = (await engines.analyse_position(after))[0]
    is_good = win_pct(best) - (100 - win_pct(reply)) <= 100 * BEST_MARGIN
    return Verdict(san=san, verdict="good" if is_good else "wrong")
