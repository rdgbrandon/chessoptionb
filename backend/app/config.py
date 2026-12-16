"""Application settings, read from the environment or the repo-root .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = BACKEND_DIR.parent / ".env"

# Slope of the Lichess curve from centipawns to win probability. Independent of
# rating for now; a per-rating-band value could replace it.
WIN_PCT_SLOPE = 0.00368208

Vendor = Literal["gemini", "anthropic", "openai"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    chesscom_user_agent: str = "chess-coach/0.1 (contact: you@example.com)"

    database_path: str = "data/chess_coach.db"
    # A Postgres database for hosts without a lasting disk. If set, the SQLite file is not used.
    database_url: str = ""

    stockfish_path: str = "/usr/games/stockfish"
    engine_time_per_move: float = 0.25
    engine_depth: int = 18
    engine_multipv: int = 3
    engine_pool_size: int = 2

    # How many of a player's latest games the profile is based on.
    profile_games: int = 50
    # How many of them the coach learns from, in the background. It takes about 10 seconds per game.
    history_games: int = 500

    llm_provider: Literal["api", "ollama"] = "api"
    api_vendor: Vendor = "gemini"
    gemini_api_key: str = ""
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    api_model: str = ""
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:4b-instruct"
    # Where to keep an API key that the user enters in the browser. The start script and Docker set it. If it is empty,
    # as on a public site, the app does not accept keys.
    key_file: str = ""

    # Country codes, such as "DE,FR", where a public site may not offer its language model. Only works on Vercel.
    coach_blocked_countries: str = ""

    maia_enabled: bool = False
    maia_model: str = "maia3-5m"

    @property
    def database_file(self) -> Path:
        return BACKEND_DIR / self.database_path  # an absolute path replaces BACKEND_DIR


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if not settings.key_file or Path(settings.key_file) == ENV_FILE:
        return settings
    # Docker hands .env over as environment variables. A key that was entered in the browser is newer, so it wins.
    saved = {name.lower(): value for name, value in dotenv_values(settings.key_file).items()}
    return Settings(**saved)
