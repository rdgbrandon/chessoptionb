# Chess Coach

An AI chess coach for Chess.com players. It imports your games, analyzes them with Stockfish, classifies every move with deterministic rules, and uses an LLM to explain the results. The LLM only ever explains facts that Stockfish or code has verified.

**Status:** Milestones 1 to 4 are done. Enter a Chess.com username and pick one of the latest 20 games. Stockfish reviews it: an evaluation bar and graph, a label on every move, and an approximate accuracy for both players. Then the coach sums up the game, explains any move on request, plays the engine's lines on the board, lets you retry a mistake, and answers questions. The coach runs on a local model by default, so it needs no API key. See [CLAUDE.md](CLAUDE.md) for the full specification.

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

Restart the app after changing `.env`.

### The coach's language model

Everything except the coach works without a language model. For the coach, install [Ollama](https://ollama.com/download) and download a model:

```
ollama pull qwen3:4b-instruct
```

| Model (`OLLAMA_MODEL`) | Download | Graphics memory | Time per answer* |
|---|---|---|---|
| `qwen3:4b-instruct` (default) | 2.5 GB | about 4 GB | 1 s |
| `qwen3.5:9b-q4_K_M` (writes better) | 6.6 GB | 8 GB | 2 s |

\* Average on an RTX 4060 Ti with 8 GB. A long explanation takes about twice as long. Without a graphics card, expect much longer waits.

Docker uses the Ollama on your computer too. On Linux, Ollama must accept connections from containers: start it with `OLLAMA_HOST=0.0.0.0`. If you would rather not install Ollama, run it as a container; it uses the processor unless you give it access to a graphics card:

```
docker compose --profile ollama up --build
docker compose exec ollama ollama pull qwen3:4b-instruct
```

To use a hosted model instead, set `LLM_PROVIDER=api`, `API_VENDOR` (`anthropic` or `openai`) and the matching key in `.env`. `API_MODEL` is optional for Anthropic (the default is `claude-opus-5-5`) and required for OpenAI.

### Deploy to Vercel

`vercel.json` puts the frontend and the backend's Docker image, Stockfish included, behind one address. Run `vercel deploy --prod` from the repository root. The project needs the framework preset "Services" and these environment variables:

| Variable | Value |
|---|---|
| `PORT` | `8000`, the port the backend listens on |
| `DATABASE_URL` | a Postgres database, such as Neon from the Vercel Marketplace. Vercel's disk is temporary, so a SQLite file would lose the games. |
| `LLM_PROVIDER` | `api`, because Vercel cannot reach the Ollama on your computer |
| `API_VENDOR` and its key | as described above. Keep the key in Vercel only. |

Google Gemini works through the OpenAI option: set `API_VENDOR=openai`, `OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/`, `API_MODEL` (tested with `gemini-3.5-flash-lite`) and your Google key as `OPENAI_API_KEY`. Google's free tier may not be offered to users in the EEA, Switzerland and the UK, so a public site needs the paid tier or has to block the coach there.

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
- `backend/app/coach/`: the coach. `factsheet.py` and `key_points.py` write the facts, `prompts.py` holds every prompt, `validator.py` checks the answers, `tools.py` holds the engine lookups and `providers/` the language models.
- `backend/data/openings.tsv`: named openings from [lichess-org/chess-openings](https://github.com/lichess-org/chess-openings) (CC0).
- `scripts/run.py`: the task runner behind the Makefile.

## How the coach stays truthful

Language models play chess badly and invent moves. So the model never sees a bare PGN and never calculates. It puts facts into words, and code checks the words.

```mermaid
flowchart LR
    S[Stockfish lines] --> R[Rules: labels, motifs,<br>material, key moments]
    R --> F[Fact sheet with<br>finished sentences]
    F --> V[Student's view:<br>your / your opponent's]
    V --> M[Language model]
    M -->|one sentence at a time| C{Validator}
    C -->|verified| U[Shown to the student]
    C -->|not in the facts| A[One new attempt,<br>then the sentence is dropped]
    A --> M
```

1. **Code writes the facts as finished sentences.** For example: "Your bishop on f4 was already in danger, because your opponent's pawn on e5 can take it, and Nd5 does not fix that." Small models misread raw engine lines and mix up who takes what. They are good at connecting true sentences.
2. **Every piece has an owner.** The facts say "your" and "your opponent's" from the student's side. With "White" and "Black", small models swapped the sides.
3. **The validator reads every sentence before the student does.** It checks:
   - moves, squares, and which piece of which player stands where
   - tactics such as forks and pins, and words such as "blunder", "brilliant" and "check"
   - percentages: whose winning chances they are, and in a summary also which move they belong to
4. **A failed check costs one retry.** The model starts over with a note about what was wrong. If a sentence fails again, it is dropped.
5. **Chat looks things up first.** If the question names a move, the engine checks it before the model answers. The model can also ask for other positions, lines and moves itself.
6. **Every answer is logged** in the `llmcall` table: prompt version, model, tokens, time, and everything the validator found.

### Results

Every move of 3 recorded games was explained (Morphy at the Opera, Byrne against Fischer, and a rapid game of a 594-rated player), and each game was summed up for both players:

| | `qwen3:4b-instruct` | `qwen3.5:9b-q4_K_M` |
|---|---|---|
| Answers | 215 | 215 |
| Moves and squares named | 908 | 772 |
| Not in the facts, as written by the model | 0 | 0 |
| **Not in the facts, as shown to the student** | **0** | **0** |
| Answers that needed a second attempt, for any reason | 2 | 15 |
| Sentences dropped | 0 | 1 |

So that the validator does not grade itself, a separate script replayed the moves in the shown explanations on a board. All of them were possible in the position or along the engine's lines. The moves that the summaries name by number are all real key moments.

The second attempts had other reasons. The larger model sometimes writes "my bishop" in the role of the opponent, gives the opponent's winning chances to the student, or writes numbers as words. The validator catches all three.

## Design decisions

- **The Makefile calls a Python script.** Windows has no `make` by default, and the project should start with one command everywhere.
- **The piece set is original.** The review screen follows a Chess.com-style layout, but Chess.com's piece artwork is not reused.
- **Chess.com requests run one at a time** and are cached in SQLite for an hour, then revalidated with `ETag`. If Chess.com is down, the last cached copy is used.
- **The placeholder contact address is never sent.** Until you set your own, the app identifies itself only as `chess-coach/0.1`.
- **Only reviewable games are listed.** Variants and games without moves are skipped. The search stops after the 24 most recent months with games.
- **Opening names come from Chess.com's opening link,** with the move list at the end removed.
- **`watchfiles` restarts the backend in development,** because uvicorn's own `--reload` can hang on Windows and leave old code running.

### The coach

- **A local model comes first.** The specification starts with a hosted model. This project uses a local one by default, so it runs without an account or costs, and your questions stay on your computer. Of the hosted options, only Google Gemini has been tested against the real service; Anthropic and OpenAI only against simulated servers.
- **Other moves of the game must be named with their number.** The specification allows any move of the game. That let "Qh5 was better" pass, just because Qh5 was played 20 moves later.
- **Explanations cannot call tools.** Their fact sheet is complete, and small models call tools when they don't need to. Only the chat has them.
- **Answers appear sentence by sentence,** not word by word, because only a whole sentence can be checked. If a retry is needed, the text starts over.
- **Explanations and summaries are kept** per game, player, prompt version and model. Chat answers are not.
- **Show Moves, Best, Retry and Next** use engine results only, not the language model. Retry accepts every move that is practically as good as the best one.
- **The coach is an original character,** drawn as SVG.

Limits to know about:

- The validator checks what is named, not every relation between the things it names. "Your opponent's pawn takes your knight" can pass when it was really the bishop that takes, as long as each piece stands where the sentence says.
- What a player wanted with a move is a guess, based on what the move does on the board. The coach says "probably".
- The small default model writes more plainly than the larger one and sometimes leaves out details.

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
