"""API response models."""

from typing import Literal

import chess
from pydantic import BaseModel, Field

from app.analysis.human_model import Prediction
from app.coach.personas import DEFAULT_ID
from app.coach.providers.base import Provider
from app.config import Vendor
from app.db import Game

Side = Literal["white", "black"]
Outcome = Literal["win", "loss", "draw"]

DRAW_RESULTS = {"agreed", "repetition", "stalemate", "insufficient", "50move", "timevsinsufficient"}


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class WithCoach(BaseModel):
    """A request to one of the coaches."""

    coach: str = DEFAULT_ID


class StudentSide(WithCoach):
    """Whose side the coach takes."""

    side: Side

    @property
    def is_white(self) -> bool:
        return self.side == "white"


class ChatRequest(StudentSide):
    """A question about the game. `turns` ends with the student's question; `ply` is the position on the board."""

    turns: list[ChatTurn] = Field(min_length=1, max_length=40)
    ply: int = Field(ge=0)


class CoachDescription(BaseModel):
    """`replaces` is the id of a coach that the new one takes the place of."""

    description: str = Field(min_length=3, max_length=400)
    replaces: str | None = None


class LanguageModel(BaseModel):
    """What writes the coach's answers."""

    provider: str
    model: str
    # False as long as a hosted model has no API key.
    is_ready: bool

    @classmethod
    def of(cls, provider: Provider) -> "LanguageModel":
        return cls(provider=provider.name, model=provider.model, is_ready=provider.is_ready)


class ApiKey(BaseModel):
    """A key that the user enters in the browser."""

    vendor: Vendor
    key: str = Field(max_length=1000)


class Features(BaseModel):
    """What this installation can do beyond the basics."""

    human_model: bool
    language_model: LanguageModel
    # Whether the user can enter an API key in the browser.
    accepts_key: bool


class HumanMove(BaseModel):
    """What players of the mover's level would play, according to Maia-3."""

    # The mover's rating on Chess.com, and the Lichess blitz rating that Maia-3 was given for it.
    rating: int
    rating_used: int
    played_prob: float
    top_san: str
    top_uci: str
    top_prob: float
    # The prediction of an unusual move explains nothing, so it comes without squares.
    is_unusual: bool
    # How much the piece on each square speaks for the played move, compared with the strongest one (1).
    heat: dict[str, float]
    top_squares: list[str]

    @classmethod
    def of(cls, prediction: Prediction, before: chess.Board, rating: int) -> "HumanMove":
        return cls(
            rating=rating,
            rating_used=prediction.rating_used,
            played_prob=prediction.played_prob,
            top_san=before.san(prediction.top_move),
            top_uci=prediction.top_move.uci(),
            top_prob=prediction.top_prob,
            is_unusual=prediction.is_unusual,
            heat={chess.square_name(square): round(share, 3) for square, share in prediction.heat.items()},
            top_squares=[chess.square_name(square) for square in prediction.top_squares],
        )


class PlayerSummary(BaseModel):
    username: str
    avatar: str | None
    ratings: dict[str, int]


class GameListItem(BaseModel):
    """One game, told from the side of the player whose list it is in."""

    id: str
    side: Side
    rating: int
    opponent: str
    opponent_rating: int
    outcome: Outcome
    # Chess.com's code for how the game ended, such as "checkmated" or "timeout".
    reason: str
    time_class: str
    time_control: str
    end_time: int
    opening: str | None

    @classmethod
    def for_player(cls, game: Game, username: str) -> "GameListItem":
        is_white = game.white_name.lower() == username.lower()
        white = (game.white_name, game.white_rating, game.white_result)
        black = (game.black_name, game.black_rating, game.black_result)
        (_, rating, result), (opponent, opponent_rating, opponent_result) = (
            (white, black) if is_white else (black, white)
        )
        outcome: Outcome = "win" if result == "win" else "draw" if result in DRAW_RESULTS else "loss"
        return cls(
            id=game.id,
            side="white" if is_white else "black",
            rating=rating,
            opponent=opponent,
            opponent_rating=opponent_rating,
            outcome=outcome,
            reason=opponent_result if outcome == "win" else result,
            time_class=game.time_class,
            time_control=game.time_control,
            end_time=game.end_time,
            opening=game.opening,
        )


class GameDetail(BaseModel):
    id: str
    url: str
    pgn: str
    time_class: str
    time_control: str
    end_time: int
    opening: str | None
