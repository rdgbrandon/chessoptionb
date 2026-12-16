"""Builds the fact sheets given to the LLM. Every value comes from Stockfish or from code."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property

import chess

from app.analysis.clock import MoveTime, move_times
from app.analysis.human_model import Prediction
from app.analysis.key_moments import key_moments
from app.analysis.lines import material_change, settled_line
from app.analysis.motifs import find_motifs
from app.analysis.phase import phase_of
from app.analysis.review import GameReview, MoveReview, credit_played_moves, review_game
from app.analysis.classify import BEST_MARGIN, ERRORS, GOOD_MARGIN, STRONG, Classification
from app.analysis.sacrifice import is_sacrifice
from app.analysis.winprob import move_accuracy, win_pct
from app.analysis.words import describe_move, owned, purposes
from app.coach.key_points import key_points
from app.db import Game
from app.engine.stockfish import Line

@dataclass(frozen=True)
class AnalyzedGame:
    """One game with everything the engine and the rules found out about it."""

    game: Game
    positions: list[chess.Board]
    lines: list[list[Line]]
    review: GameReview
    times: list[MoveTime]

    @classmethod
    def build(cls, game: Game, positions: list[chess.Board], lines: Sequence[list[Line]]) -> "AnalyzedGame":
        credited = credit_played_moves(positions, lines)
        return cls(
            game=game,
            positions=positions,
            lines=credited,
            review=review_game(positions, credited),
            times=move_times(game.pgn, game.time_control),
        )

    @property
    def plies(self) -> int:
        return len(self.review.moves)

    @cached_property
    def moves_san(self) -> list[str]:
        return [before.san(after.peek()) for before, after in zip(self.positions, self.positions[1:])]

    def move_label(self, ply: int) -> str:
        """For example "12. Nf3" or "12... Nf6"."""
        before = self.positions[ply - 1]
        return f"{before.fullmove_number}{'.' if before.turn == chess.WHITE else '...'} {self.moves_san[ply - 1]}"

    def rating(self, white: bool) -> int:
        return self.game.white_rating if white else self.game.black_rating


def move_sheet(game: AnalyzedGame, ply: int, student_is_white: bool) -> dict:
    """Everything the coach may say about one move. Scores are from the side of the player who moved."""
    before, after = game.positions[ply - 1], game.positions[ply]
    move = after.peek()
    reviewed = game.review.moves[ply - 1]
    best, *others = game.lines[ply - 1]
    reply = game.lines[ply][0]
    is_white = before.turn == chess.WHITE
    time = game.times[ply - 1]
    played_line = Line(cp=reply.cp, mate=reply.mate, pv=[move.uci(), *reply.pv])
    is_best = best.pv[0] == move.uci()

    sheet = {
        "ply": ply,
        "move_number": before.fullmove_number,
        "side": chess.COLOR_NAMES[before.turn],
        "moved_by": "student" if is_white == student_is_white else "opponent of the student",
        "player_rating": game.rating(is_white),
        "fen_before": before.fen(),
        "played": {
            "san": before.san(move),
            "uci": move.uci(),
            "in_words": describe_move(before, move),
            "purposes": purposes(before, move),
        },
        "classification": reviewed.classification.label,
        "eval_before": score(best),
        "eval_after": score(reply, flip=True),
        "ep_loss": round(reviewed.ep_loss, 2),
        "key_points": key_points(
            before,
            after,
            game.lines[ply - 1],
            reply,
            reviewed.classification,
            reviewed.ep_loss,
            change=material_change(before, played_line),
            best_change=material_change(before, best),
        ),
    }
    if is_best:
        sheet["best"] = "the played move is the engine's first choice"
    else:
        sheet["best"] = line_facts(before, best) | {"motifs_after": _motifs_after(before, best)}
    alternative = next((line for line in others if line.pv[0] != move.uci()), None)
    if alternative:
        sheet["second_best"] = {
            "san": before.san(chess.Move.from_uci(alternative.pv[0])),
            # A short search can score its lines from different depths; second best is never above best.
            "win_pct": min(score(alternative)["win_pct"], score(best)["win_pct"]),
        }
    if not after.is_game_over():
        line = line_facts(before, played_line)
        follow_up = {
            "note": "the engine's best play for both sides after the played move",
            "pv_san": line["pv_san"],
            "in_words": line["in_words"],
            "material_change": line["material_change"],
            "motifs_after_reply": _motifs_after(after, reply),
        }
        sheet["refutation" if reviewed.ep_loss >= GOOD_MARGIN else "expected_line"] = follow_up
    motifs_before, motifs_after = find_motifs(before), find_motifs(after, reply.mate)
    sheet |= {
        "motifs_before_move": motifs_before,
        "motifs_after_move": motifs_after,
        # Own pieces that were already in danger and still are: often the real reason for an error.
        "left_unsolved": [
            motif
            for motif in motifs_before
            if motif in motifs_after and motif.startswith(sheet["side"]) and motif.endswith(("_hanging", "_trapped"))
        ],
        "phase": phase_of(before, ply),
        # Losing a piece by mistake is not a sacrifice.
        "is_sacrifice": reviewed.classification == Classification.BRILLIANT
        or (reviewed.ep_loss <= BEST_MARGIN and is_sacrifice(before, move, reply, game.lines[ply - 1])),
    }
    if time.remaining_s is not None and time.spent_s is not None:
        sheet |= {
            "clock_remaining_s": round(time.remaining_s),
            "time_spent_s": round(time.spent_s),
            "in_time_trouble": time.in_time_trouble,
        }
    return sheet


def human_facts(game: AnalyzedGame, ply: int, prediction: Prediction) -> dict:
    """The `human_model` block: what players of the mover's level would do. It says nothing about this player."""
    before = game.positions[ply - 1]
    side, san = chess.COLOR_NAMES[before.turn].capitalize(), game.moves_san[ply - 1]
    top_san = before.san(prediction.top_move)
    played, top = _percent(prediction.played_prob), _percent(prediction.top_prob)
    if prediction.is_unusual:
        points = [f"{san} is an unusual move for players at {side}'s level: {played} of them would play it."]
    else:
        points = [f"{played.capitalize()} of players at {side}'s level would play {san} here."]
    if top_san != san:
        points.append(f"Their most common choice is {top_san} ({top}).")
    origin = game.positions[ply].peek().from_square
    # That the moved piece matters for its own move needs no mention.
    if pieces := [owned(before, square) for square in prediction.top_squares if square != origin]:
        points.append(f"What catches their eye most is {' and '.join(pieces[:2])}.")
    return {
        "source": "Maia-3, a model that predicts the moves of human players",
        "side": side.lower(),
        "san": san,
        "rating_used": prediction.rating_used,
        "played_prob": round(prediction.played_prob, 3),
        "top_move": {"san": top_san, "prob": round(prediction.top_prob, 3)},
        "top_squares": [chess.square_name(square) for square in prediction.top_squares],
        "in_words": points,
    }


def _percent(share: float) -> str:
    return "fewer than 1%" if share < 0.005 else f"about {100 * share:.0f}%"


def score(line: Line, flip: bool = False) -> dict:
    """An evaluation for the side to move, or for the other side with `flip`."""
    sign = -1 if flip else 1
    chance = win_pct(line)
    result: dict = {"win_pct": round(100 - chance if flip else chance, 1)}
    if line.mate is None:
        return {"cp": sign * line.cp} | result
    if line.mate == 0:
        return {"checkmate": True} | result
    return {"mate_in": sign * line.mate} | result


def line_facts(board: chess.Board, line: Line) -> dict:
    """A line in SAN and in words, with the material it wins or loses for the side to move."""
    moves = settled_line(board, line)
    walk = board.copy(stack=False)
    san, words = [], []
    for move in moves:
        words.append(describe_move(walk, move))
        san.append(walk.san_and_push(move))
    return {
        "san": san[0],
        "pv_san": san,
        "in_words": words,
        "win_pct": score(line)["win_pct"],
        "material_change": _in_words(material_change(board, line)),
    }


def _in_words(change: int) -> str:
    if change == 0:
        return "material stays level"
    return f"{'wins' if change > 0 else 'loses'} material worth {abs(change)} pawn{'s' if abs(change) > 1 else ''}"


def _motifs_after(board: chess.Board, line: Line) -> list[str]:
    """Motifs that the first move of a line creates."""
    if not line.pv:
        return []
    after = board.copy(stack=False)
    after.push(chess.Move.from_uci(line.pv[0]))
    known = set(find_motifs(board))
    return [motif for motif in find_motifs(after) if motif not in known]


def moment(game: AnalyzedGame, reviewed: MoveReview) -> dict:
    """A key moment as the review page shows it."""
    before = game.positions[reviewed.ply - 1]
    return {
        "ply": reviewed.ply,
        "move_number": before.fullmove_number,
        "side": chess.COLOR_NAMES[before.turn],
        "san": game.moves_san[reviewed.ply - 1],
        "classification": reviewed.classification.value,
        "best_san": reviewed.best.san,
    }


def game_overview(game: AnalyzedGame, student_is_white: bool) -> dict:
    """Who played whom, how it ended and how accurately."""
    meta = game.game
    side, other = ("white", "black") if student_is_white else ("black", "white")
    result = meta.white_result if student_is_white else meta.black_result
    other_result = meta.black_result if student_is_white else meta.white_result
    return {
        "student": {"side": side, "rating": game.rating(student_is_white)},
        "opponent": {"side": other, "rating": game.rating(not student_is_white)},
        "result": _result_in_words(result, other_result),
        "opening": meta.opening,
        "time_class": meta.time_class,
        "moves_played": (game.plies + 1) // 2,
        "approximate_accuracy": {
            name: round(value, 1)
            for name, value in (("student", game.review.accuracy[side]), ("opponent", game.review.accuracy[other]))
            if value is not None
        },
    }


def game_sheet(game: AnalyzedGame, student_is_white: bool) -> dict:
    """The facts for a summary of the whole game."""
    own = [move for move in game.review.moves if (move.ply % 2 == 1) == student_is_white]
    moments = key_moments(game.review, student_is_white)
    sheet = game_overview(game, student_is_white) | {
        "student_move_counts": dict(Counter(move.classification.label for move in own)),
        "student_accuracy_by_phase": _accuracy_by_phase(game, own),
        "key_moments": [_moment_facts(game, move, student_is_white) for move in moments],
        "patterns": _patterns(game, moments, student_is_white),
    }
    errors = [move for move in moments if move.classification in ERRORS]
    if errors:
        worst = max(errors, key=lambda move: move.ep_loss)
        facts = next(facts for facts in sheet["key_moments"] if facts["ply"] == worst.ply)
        sheet["costliest_moment"] = (
            f"{facts['move']} in the {facts['phase']}: {facts['side'].capitalize()}'s winning chances "
            f"fell from {facts['win_pct_before']:.0f}% to {facts['win_pct_after']:.0f}%"
        )
    trouble = [move for move in own if game.times[move.ply - 1].in_time_trouble]
    if any(game.times[move.ply - 1].spent_s is not None for move in own):
        sheet["time_trouble"] = {
            "student_moves_with_under_10_percent_of_the_clock": len(trouble),
            "of_which_errors": sum(move.classification in ERRORS for move in trouble),
        }
    return sheet


def _moment_facts(game: AnalyzedGame, reviewed: MoveReview, student_is_white: bool) -> dict:
    """A shorter fact sheet: several of these have to fit next to each other."""
    sheet = move_sheet(game, reviewed.ply, student_is_white)
    facts = {
        "ply": reviewed.ply,
        "side": sheet["side"],
        "move": game.move_label(reviewed.ply),
        "san": sheet["played"]["san"],
        "classification": sheet["classification"],
        "phase": sheet["phase"],
        "win_pct_before": sheet["eval_before"]["win_pct"],
        "win_pct_after": sheet["eval_after"]["win_pct"],
        "key_points": sheet["key_points"],
    }
    if isinstance(sheet["best"], dict):
        facts["best_san"] = sheet["best"]["san"]
    return facts


def notable_moves(game: AnalyzedGame, student_is_white: bool) -> list[dict]:
    """Every strong move and error of both players, in game order and without details."""
    return [
        {
            "ply": move.ply,
            "move": game.move_label(move.ply),
            "played_by": "student" if (move.ply % 2 == 1) == student_is_white else "opponent",
            "classification": move.classification.label,
        }
        for move in game.review.moves
        if move.classification in STRONG + ERRORS
    ]


def _patterns(game: AnalyzedGame, moments: list[MoveReview], student_is_white: bool) -> list[str]:
    """What several of the student's errors have in common."""
    errors = [move for move in moments if move.classification in ERRORS]
    sheets = [move_sheet(game, move.ply, student_is_white) for move in errors]
    own = "white" if student_is_white else "black"
    ignored = [sheet["played"]["san"] for sheet in sheets if sheet["left_unsolved"]]
    exposed = [
        sheet["played"]["san"]
        for sheet in sheets
        if not sheet["left_unsolved"]
        and any(motif.startswith(own) and motif.endswith("_hanging") for motif in sheet["motifs_after_move"])
    ]
    trouble = [sheet["played"]["san"] for sheet in sheets if sheet.get("in_time_trouble")]
    patterns = []
    if ignored:
        patterns.append(
            f"{len(ignored)} of the {len(errors)} errors ({', '.join(ignored)}) ignored a piece that was already in danger"
        )
    if exposed:
        patterns.append(
            f"{len(exposed)} of the {len(errors)} errors ({', '.join(exposed)}) left a piece or pawn where it could be taken"
        )
    if trouble:
        patterns.append(f"{len(trouble)} of the {len(errors)} errors ({', '.join(trouble)}) were made in time trouble")
    return patterns


def _accuracy_by_phase(game: AnalyzedGame, own: list[MoveReview]) -> dict[str, float]:
    phases: dict[str, list[float]] = {}
    for move in own:
        if move.classification != Classification.FORCED:
            phase = phase_of(game.positions[move.ply - 1], move.ply)
            phases.setdefault(phase, []).append(move_accuracy(100 * move.ep_loss))
    return {phase: round(sum(values) / len(values), 1) for phase, values in phases.items()}


ENDINGS = {
    "checkmated": "by checkmate",
    "resigned": "by resignation",
    "timeout": "on time",
    "abandoned": "because the game was abandoned",
    "agreed": "by agreement",
    "repetition": "by repetition",
    "stalemate": "by stalemate",
    "insufficient": "because neither side could mate",
    "50move": "by the 50-move rule",
    "timevsinsufficient": "because time ran out without mating material",
}


def _result_in_words(own: str, other: str) -> str:
    if own == "win":
        return f"you won {ENDINGS.get(other, '')}".strip()
    if other == "win":
        return f"you lost {ENDINGS.get(own, '')}".strip()
    return f"draw {ENDINGS.get(own, '')}".strip()
