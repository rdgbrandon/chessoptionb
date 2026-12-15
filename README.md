# Chess Coach

An AI chess coach for Chess.com players. It imports your games, analyzes them with Stockfish, classifies every move with deterministic rules, and uses an LLM to explain the results. The LLM only ever explains facts that Stockfish or code has verified.

**Status:** Milestone 1 of 7 is done: the project skeleton and a board that steps through a built-in sample game. Chess.com import, engine analysis and the coach come next. See [CLAUDE.md](CLAUDE.md) for the full specification.

## Run it

With Docker:

```
docker compose up --build
```

Without Docker, you need Python 3.11+ and Node.js 22.12+:

```
make dev
```

If you have no `make` (most Windows machines), run the same thing directly:

```
python scripts/run.py dev
```

Then open http://localhost:5173. The first run installs dependencies and creates `.env` from `.env.example`.

| Key | Action |
|---|---|
| Left / Right | Previous / next move |
| Up / Down | First / last position |

## Test it

```
make test        # or: python scripts/run.py test
```

## Layout

- `backend/`: FastAPI app. All routes are under `/api`.
- `frontend/`: React, Vite, TypeScript and Tailwind. The dev server and the nginx image both proxy `/api` to the backend, so no CORS setup is needed.
- `scripts/run.py`: the task runner behind the Makefile.

## Design decisions

- **The Makefile calls a Python script.** Windows has no `make` by default, and the project should start with one command everywhere.
- **The piece set is original.** The review screen follows a Chess.com-style layout, but Chess.com's piece artwork is not reused.
- **The sample game is Byrne vs Fischer, 1956,** viewed as Black. It shows that the board turns to face the user's side.
