"""Record real Stockfish output for the test games. Needs Stockfish; run from backend/:

    python -m tests.record_fixtures

The PGNs are read from the fixture file itself, so add a game there first with
"lines": [] and then run this.
"""

import asyncio
import json
import tempfile
from pathlib import Path

from app.analysis.review import game_positions
from app.config import get_settings
from app.db import create_database
from app.engine.stockfish import EnginePool

FIXTURE = Path(__file__).parent / "fixtures" / "games.json"


async def record() -> None:
    games = json.loads(FIXTURE.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        database = create_database(Path(folder) / "record.db")
        pool = EnginePool(get_settings(), database)
        for game in games.values():
            positions = game_positions(game["pgn"])
            game["lines"] = [[] for _ in positions]
            async for index, lines in pool.analyse_game(positions):
                game["lines"][index] = [line.model_dump(exclude_none=True) for line in lines]
        await pool.close()
        database.dispose()
    FIXTURE.write_text(json.dumps(games, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    asyncio.run(record())
