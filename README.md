# Chess Coach

An AI chess coach for Chess.com players. It imports your games, analyzes them with Stockfish, classifies every move with deterministic rules, and uses an LLM to explain the results. The LLM only ever explains facts that Stockfish or code has verified.

**Status:** Milestones 1 to 3 are done. Enter a Chess.com username, pick one of the latest 20 games, and Stockfish reviews it: an evaluation bar and graph, a label on every move, the best move as an arrow, and an approximate accuracy for both players. The LLM coach comes next. See [CLAUDE.md](CLAUDE.md) for the full specification.

## Run it

With Docker:

```
docker compose up --build
```

Without Docker, you need Python 3.11+, Node.js 22.12+ and [Stockfish](https://stockfishchess.org/download/) 16 or newer:

```
make dev
```

If you have no `make` (most Windows machines), run the same thing directly:

```
python scripts/run.py dev
```

Then open http://localhost:5173. The first run installs dependencies and creates `.env` from `.env.example`. Then edit `.env`:

- `STOCKFISH_PATH`: the full path of your Stockfish program. Docker ignores this and uses its own copy.
- `CHESSCOM_USER_AGENT`: your own contact address, which Chess.com asks API clients to provide.

| Key | Action |
|---|---|
| Left / Right | Previous / next move |
| Up / Down | First / last position |

## Test it

```
make test        # or: python scripts/run.py test
```

The tests use recorded Stockfish output, so they run without Stockfish. One extra test uses the real engine and is skipped when there is none. To record the output again, run `python -m tests.record_fixtures` from `backend/`, using the Python in `backend/.venv`.

## Layout

- `backend/`: FastAPI app. All routes are under `/api`.
- `frontend/`: React, Vite, TypeScript and Tailwind. The dev server and the nginx image both proxy `/api` to the backend, so no CORS setup is needed.
- `backend/app/analysis/`: the move classification rules, all plain code.
- `backend/data/openings.tsv`: named openings from [lichess-org/chess-openings](https://github.com/lichess-org/chess-openings) (CC0).
- `scripts/run.py`: the task runner behind the Makefile.

## Design decisions

- **The Makefile calls a Python script.** Windows has no `make` by default, and the project should start with one command everywhere.
- **The piece set is original.** The review screen follows a Chess.com-style layout, but Chess.com's piece artwork is not reused.
- **Chess.com requests run one at a time** and are cached in SQLite for an hour, then revalidated with `ETag`. If Chess.com is down, the last cached copy is used.
- **The placeholder contact address is never sent.** Until you set your own, the app identifies itself only as `chess-coach/0.1`.
- **Only reviewable games are listed.** Variants and games without moves are skipped. The search stops after the 24 most recent months with games.
- **Opening names come from Chess.com's opening link,** with the move list at the end removed.
- **`watchfiles` restarts the backend in development,** because uvicorn's own `--reload` can hang on Windows and leave old code running.

### Move classification

The rules follow section 4 of the specification. These are the places where real games showed that a rule needed to be more precise:

- **Book** covers every position along a named opening line, not only the positions where a name is listed. A blunder is never Book, even if the losing line has a name.
- **Miss** needs an advantage to miss: the player must have had at least even chances before the move. Going from bad to worse is a Mistake or a Blunder.
- **A sacrifice gives up a piece or the exchange, by choice.** The opponent's best reply takes it at once, and the player is still at least 2 pawns down at the end of the engine's line, unless the line mates or promotes. If the engine's alternatives lose the same material, the loss was forced and does not count. Neither does giving up a piece for a pawn that is one step from promoting.
- **A sacrifice the opponent should decline** can still be Brilliant, but only if it was also the only good move. The Greek gift (Bxh7+) is the usual example.
- **The later search wins a disagreement.** A short search can overlook a strong move and rate it far higher once it has been played. Such a move then counts as the best move of the position before it. Without this, Fischer's 11...Na4 in the "Game of the Century" was Brilliant in only 4 of 8 runs; with it, in all 8.

Limits to know about:

- Labels approximate Chess.com's and will not always match, because its exact model is not public. Over 110 real games, our accuracy averaged 90.8 against Chess.com's 83.1, with a correlation of 0.92. The app calls it "approximate accuracy".
- Stockfish runs on a time limit, so a move close to a boundary (Best or Excellent, Inaccuracy or Mistake) can get a different label on another machine. Results are cached, so a game you have analyzed keeps its labels.
- A sacrifice in an already won position is never Brilliant, as the specification says. This includes Morphy's 16.Qb8+ in the Opera game, which is labelled Great.
