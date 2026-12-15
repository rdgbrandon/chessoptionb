"""API response models."""

from typing import Literal

from pydantic import BaseModel, Field

from app.db import Game

Side = Literal["white", "black"]
Outcome = Literal["win", "loss", "draw"]

DRAW_RESULTS = {"agreed", "repetition", "stalemate", "insufficient", "50move", "timevsinsufficient"}


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class StudentSide(BaseModel):
    """Whose side the coach takes."""

    side: Side

    @property
    def is_white(self) -> bool:
        return self.side == "white"


class ChatRequest(StudentSide):
    """A question about the game. `turns` ends with the student's question; `ply` is the position on the board."""

    turns: list[ChatTurn] = Field(min_length=1, max_length=40)
    ply: int = Field(ge=0)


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
