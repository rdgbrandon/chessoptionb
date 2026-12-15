# Chess Coach

An AI chess coach for Chess.com players. It imports your games, analyzes them with Stockfish, classifies every move with deterministic rules, and uses an LLM to explain the results. The LLM only ever explains facts that Stockfish or code has verified.

**Status:** Milestones 1 and 2 are done: enter a Chess.com username, see the latest 20 games, and step through any of them. Engine analysis and the coach come next. See [CLAUDE.md](CLAUDE.md) for the full specification.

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

Then open http://localhost:5173. The first run installs dependencies and creates `.env` from `.env.example`. Set `CHESSCOM_USER_AGENT` there to your own contact address, which Chess.com asks API clients to provide.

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
- **Chess.com requests run one at a time** and are cached in SQLite for an hour, then revalidated with `ETag`. If Chess.com is down, the last cached copy is used.
- **The placeholder contact address is never sent.** Until you set your own, the app identifies itself only as `chess-coach/0.1`.
- **Only reviewable games are listed.** Variants and games without moves are skipped. The search stops after the 24 most recent months with games.
- **Opening names come from Chess.com's opening link,** with the move list at the end removed.
- **`watchfiles` restarts the backend in development,** because uvicorn's own `--reload` can hang on Windows and leave old code running.
