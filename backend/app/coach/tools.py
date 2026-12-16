"""Engine lookups that the LLM can ask for."""

import chess

from app.analysis.motifs import find_motifs
from app.analysis.words import describe_move, why_illegal
from app.coach.key_points import offered_captures
from app.coach.factsheet import AnalyzedGame, line_facts, move_sheet, score
from app.coach.providers.base import Tool
from app.engine.stockfish import EnginePool

MAX_LINE_MOVES = 10

TOOLS = [
    Tool(
        "analyze_position",
        "Get the engine's 3 best lines for a position, with evaluations and motifs.",
        {
            "type": "object",
            "properties": {"fen": {"type": "string", "description": "The position, copied exactly from a fact."}},
            "required": ["fen"],
        },
    ),
    Tool(
        "analyze_line",
        "Play moves from a position and get the engine's verdict on where they lead. "
        "Use this for any 'what if' question about a move that is not in the facts.",
        {
            "type": "object",
            "properties": {
                "fen": {"type": "string", "description": "The starting position, copied exactly from a fact."},
                "moves_san": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": 'The moves in order, such as ["Nf3", "Nc6"].',
                },
            },
            "required": ["fen", "moves_san"],
        },
    ),
    Tool(
        "get_move_facts",
        "Get the fact sheet of another move of this game.",
        {
            "type": "object",
            "properties": {
                "ply": {
                    "type": "integer",
                    "description": "Half-move number: white's move N is ply 2N-1, black's move N is ply 2N.",
                }
            },
            "required": ["ply"],
        },
    ),
]


class ToolBox:
    """Runs tool calls for one game. A bad call returns an error the model can react to."""

    def __init__(self, game: AnalyzedGame, engines: EnginePool, student_is_white: bool):
        self._game = game
        self._engines = engines
        self.student_is_white = student_is_white

    async def run(self, name: str, args: dict) -> dict:
        try:
            match name:
                case "analyze_position":
                    return await self._position(chess.Board(str(args["fen"])))
                case "analyze_line":
                    return await self.line(chess.Board(str(args["fen"])), args["moves_san"])
                case "get_move_facts":
                    return self._facts(int(args["ply"]))
        except KeyError as error:
            return {"error": f"The argument {error} is missing."}
        except (TypeError, ValueError) as error:
            return {"error": str(error)}
        return {"error": f"There is no tool named {name}."}

    async def accepted_offers(self, ply: int) -> list[dict]:
        """What happens when the opponent takes a piece that the engine would leave alone."""
        after, reply = self._game.positions[ply], self._game.lines[ply][0]
        return [await self.line(after.copy(), [after.san(move)]) for move in offered_captures(after, reply)]

    async def line(self, board: chess.Board, moves_san: list[str]) -> dict:
        if not board.is_valid():
            raise ValueError("This is not a legal position.")
        if isinstance(moves_san, str):
            moves_san = moves_san.split()
        mover = board.turn
        in_words = []
        for san in moves_san[:MAX_LINE_MOVES]:
            try:
                move = board.parse_san(str(san))
            except ValueError as error:
                raise ValueError(f"{san} is not a legal move here, because {why_illegal(board, str(san))}.") from error
            in_words.append(describe_move(board, move))
            board.push(move)
        result = {"moves_san": list(moves_san[:MAX_LINE_MOVES]), "in_words": in_words}
        if board.is_game_over():
            return result | {"game_over": "checkmate" if board.is_checkmate() else "draw"}
        best = (await self._engines.analyse_position(board))[0]
        answer = line_facts(board, best)
        chances = score(best, flip=board.turn != mover)["win_pct"]
        side, other = chess.COLOR_NAMES[mover].capitalize(), chess.COLOR_NAMES[board.turn].capitalize()
        return result | {
            "key_points": [
                f"After {' '.join(result['moves_san'])}, {side}'s winning chances are {chances:.0f}%.",
                f"{other}'s best answer is {answer['san']}: {answer['in_words'][0]}.",
            ],
            "engine_continuation": {"side_to_move": chess.COLOR_NAMES[board.turn], **answer},
            "motifs_after_line": find_motifs(board, best.mate),
        }

    async def _position(self, board: chess.Board) -> dict:
        if not board.is_valid():
            raise ValueError("This is not a legal position.")
        if board.is_game_over():
            return {"game_over": "checkmate" if board.is_checkmate() else "draw"}
        lines = await self._engines.analyse_position(board)
        return {
            "side_to_move": chess.COLOR_NAMES[board.turn],
            "best_lines": [line_facts(board, line) for line in lines],
            "motifs": find_motifs(board, lines[0].mate),
        }

    def _facts(self, ply: int) -> dict:
        if not 1 <= ply <= self._game.plies:
            raise ValueError(f"This game has plies 1 to {self._game.plies}.")
        return move_sheet(self._game, ply, self.student_is_white)
