# CLAUDE.md — AI Chess Coach (Option B: Applied AI / GenAI)

You are building a self-contained web app: an AI chess coach that pulls a player's games from Chess.com's public API, analyzes them with Stockfish, classifies each move (Brilliant, Great, Best, Excellent, Good, Inaccuracy, Mistake, Miss, Blunder, Book), and uses an LLM to explain the player's mistakes and give study advice. **Every LLM statement about chess must come from Stockfish output or code-computed facts.**

Read this whole file before writing code. Build the milestones in order. Do not start a later milestone until the earlier one meets its acceptance criteria.

**Repository:** https://github.com/rdgbrandon/chessoptionb (currently empty). This file goes at the repository root. Commit after each milestone with a message naming it (for example, `M3: engine analysis and classification`), and push to a branch, not directly to `main`.

---

## 0. Grading priorities (these decide every trade-off)

The assignment rewards, in this order:
1. **A working, useful core experience.** A user types a Chess.com username, picks a game, and gets an explained review.
2. **Careful prompt and context design.** The LLM receives structured, engine-verified facts, not raw PGN.
3. **Grounding in real game data.** The LLM never computes chess itself. Stockfish and python-chess compute; the LLM explains.
4. Feature coverage is last. The local fine-tuned Qwen model (Milestone 6) is a **stretch goal**. The app must work fully without it, using an off-the-shelf model.

### Hard rules
- **Never ask the LLM to calculate moves, evaluations or classifications.** LLMs play and calculate chess poorly and invent moves. Classification is deterministic code (Section 4).
- **Every move the LLM mentions must exist in the fact sheet it was given** (Section 5.3 enforces this with a validator).
- Keep the app runnable with one command (`docker compose up` or `make dev`).
- Store secrets only in `.env`. Commit `.env.example`, never `.env`.

---

## 1. Tech stack

| Layer | Choice | Notes |
|---|---|---|
| Frontend | React + Vite + TypeScript | |
| Board | `react-chessboard` + `chess.js` | Do not build a board from scratch. `chess.js` handles legality and SAN on the client. |
| Styling | Tailwind CSS | |
| Backend | Python 3.11 + FastAPI | Async. Server-Sent Events (SSE) for analysis progress and streamed LLM output. |
| Chess logic | `python-chess` | PGN parsing, SAN/UCI, attackers, pins, material. |
| Engine | Stockfish 16+ binary, driven over UCI by `python-chess` (`chess.engine.SimpleEngine` / `popen_uci`) | Install in the Docker image. Path is set by the `STOCKFISH_PATH` environment variable. |
| HTTP client | `httpx` | For Chess.com. |
| Cache / DB | SQLite via `sqlmodel` | Caches API responses and per-position engine results keyed by `(fen, depth, multipv)`. |
| LLM | Provider interface with 2 implementations: `OllamaProvider` (local Qwen) and `ApiProvider` (Anthropic or OpenAI, chosen by environment variable) | Selected by the `LLM_PROVIDER` environment variable. Both must support tool/function calling or a JSON fallback. |
| Fine-tuning (stretch) | Unsloth or Hugging Face TRL `SFTTrainer`, QLoRA, export to GGUF, serve with Ollama | Section 7. |

---

## 2. Repository layout

```
chess-coach/
├── CLAUDE.md
├── README.md                 # setup, architecture diagram, design decisions, eval results
├── docker-compose.yml        # backend, frontend, optional ollama
├── .env.example
├── Makefile                  # make dev, make test, make eval
├── backend/
│   ├── app/
│   │   ├── main.py           # FastAPI app, routers
│   │   ├── config.py
│   │   ├── chesscom/client.py        # Chess.com PubAPI client + cache
│   │   ├── engine/stockfish.py       # engine pool, analyse_position(), analyse_game()
│   │   ├── analysis/
│   │   │   ├── winprob.py            # centipawns -> win probability / expected points
│   │   │   ├── classify.py           # move classification rules (Section 4)
│   │   │   ├── sacrifice.py          # sacrifice detection
│   │   │   ├── motifs.py             # tactical motif detection (fork, pin, hanging piece...)
│   │   │   ├── key_moments.py        # biggest swings in a game
│   │   │   ├── profile.py            # cross-game player statistics
│   │   │   ├── player_model.py       # retroactive personalization (Section 11.5)
│   │   │   └── human_model.py        # Maia-3 prediction and square attributions (Section 12)
│   │   ├── coach/
│   │   │   ├── factsheet.py          # builds the JSON fact sheets given to the LLM
│   │   │   ├── prompts.py            # all prompt templates live here, versioned
│   │   │   ├── tools.py              # LLM-callable tools (engine lookups)
│   │   │   ├── validator.py          # rejects LLM output that names unverified moves
│   │   │   ├── personas.py           # coach personas, prompt-created coaches (Section 11)
│   │   │   └── providers/{base,ollama,api}.py
│   │   └── db.py
│   ├── data/openings.tsv     # lichess-org/chess-openings (CC0), for "Book" detection
│   └── tests/
├── frontend/
│   └── src/
│       ├── pages/{Home,GameList,GameReview,Profile,Coaches}.tsx
│       ├── components/{Board,EvalBar,MoveList,ClassificationBadge,CoachChat,KeyMoments,CoachAvatar}.tsx
│       └── api.ts
└── training/                 # stretch goal, Section 7
    ├── build_dataset.py
    ├── teacher_generate.py
    ├── verify_dataset.py
    ├── train_qlora.py
    ├── export_gguf.sh
    └── eval/
```

---

## 3. Chess.com Published-Data API

Base URL: `https://api.chess.com/pub`. Read-only, no API key.

Endpoints to use:
- `GET /player/{username}`: profile
- `GET /player/{username}/stats`: ratings per time class (rapid, blitz, bullet, daily)
- `GET /player/{username}/games/archives`: list of monthly archive URLs
- `GET /player/{username}/games/{YYYY}/{MM}`: games for that month. Each game includes `pgn`, `white`/`black` (username, rating, result), `time_class`, `time_control`, `eco` (URL), and sometimes `accuracies`.

Requirements:
- **Send a `User-Agent` header that includes contact information** (put it in `.env` as `CHESSCOM_USER_AGENT`, for example `chess-coach/0.1 (contact: you@example.com)`). Chess.com requires this.
- Lowercase usernames in URLs.
- Make requests one at a time (no parallel fan-out). On HTTP 429, back off and retry.
- Cache archive responses in SQLite. Store and send `ETag` / `If-None-Match`. Data refreshes at most every 12 to 24 hours, so a 1-hour cache TTL is safe.
- Handle these cases: unknown user (404), user with no games, games with no moves, variant games (skip any `rules` value other than `chess`).
- Parse clock times from PGN `{[%clk 0:04:59.9]}` comments. They are used for time-trouble analysis.

---

## 4. Move classification (deterministic code, never the LLM)

### 4.1 Win probability and expected points
Convert Stockfish centipawns (from the **mover's** point of view) to win probability using the Lichess curve:

```
win_pct(cp) = 50 + 50 * (2 / (1 + exp(-0.00368208 * cp)) - 1)
```
- Mate for the mover counts as 100. Mate against the mover counts as 0.
- Expected points `EP = win_pct / 100`.
- `ep_loss = EP(best move) - EP(played move)`, both from the mover's point of view, with a floor of 0.

Chess.com's model also adjusts by player rating. Its exact model is not public. Ours is rating-independent by default. Put the curve constant in `config.py` so a rating-band adjustment can be added later.

### 4.2 Base classification (Chess.com's published expected-points cutoffs)
| Class | ep_loss lower | ep_loss upper |
|---|---|---|
| Best | 0.00 | 0.00 (the played move equals the engine's top move) |
| Excellent | 0.00 | 0.02 |
| Good | 0.02 | 0.05 |
| Inaccuracy | 0.05 | 0.10 |
| Mistake | 0.10 | 0.20 |
| Blunder | 0.20 | 1.00 |

### 4.3 Special classifications (checked in this order; the first match wins)
1. **Book**: the position after the move matches an entry in `openings.tsv` (match on the EPD/FEN position, not on the move sequence), and the game is within the first 20 plies.
2. **Forced**: only one legal move. Display it, but exclude it from accuracy and from the coach's discussion.
3. **Brilliant**, when all of these are true:
   - `ep_loss <= 0.02` (Best or Excellent),
   - the move is a **sacrifice** (4.4),
   - the mover was not losing before the move (`EP_before >= 0.30`),
   - the mover was not already completely winning (`EP_before <= 0.90`); a sacrifice in a won position is not brilliant,
   - the move is not a simple recapture of equal or greater material.
4. **Great**, when the played move is the engine's top move and the gap between engine lines 1 and 2 (MultiPV) is `>= 0.15` EP. This means it was the only good move. It does not apply if the move is already Brilliant, Forced or an obvious recapture.
5. **Miss**: the opponent's previous move was a Mistake or Blunder, and the player's move has `ep_loss >= 0.10`, so the player failed to take the advantage. Use Miss in place of Mistake or Blunder.
6. Otherwise use the base table.

### 4.4 Sacrifice detection (`sacrifice.py`)
A move is a sacrifice when the mover gives up at least 2 pawns of material net and the engine confirms the loss is real:
- Compute the mover's material balance (P=1, N=3, B=3, R=5, Q=9) before the move.
- Walk the engine's principal variation after the move for up to 6 plies. Take the **lowest** material balance for the mover along that line, and also the balance at the end of the line.
- Sacrifice when: (lowest balance minus balance before) `<= -2`, **and** the balance after 6 plies is still `<= -2` or the engine line wins it back only through a forced sequence (mate, or a promotion).
- Also count a piece left **hanging** as a sacrifice: after the move, a piece worth 3 or more is attacked and its static exchange evaluation (implement a small SEE with `board.attackers()`) is negative for the mover, and the engine's best reply captures it.
- Write unit tests with known positions: the Greek gift Bxh7+, a queen sacrifice that leads to mate, a normal trade (not a sacrifice), and a recapture (not a sacrifice).

### 4.5 Engine settings
- Per position: `multipv=3`, limit `time=0.25s` or `depth=18`, whichever comes first. Settings go in `config.py`.
- Analyze each position once. The eval after move N is the eval before move N+1. Do not analyze positions twice.
- Use a pool of 2 to 4 engine processes (`asyncio`) and stream progress to the frontend over SSE ("Analyzing move 23/71").
- Cache by `(fen, depth, multipv)`.
- Accuracy per player: use the Lichess-style per-move accuracy `103.1668 * exp(-0.04354 * (winpct_before - winpct_after)) - 3.1669`, clamped to 0 to 100, then averaged. Label this "approximate accuracy" in the UI, because it will not match Chess.com's number exactly.

---

## 5. Coach: context and prompt design (the core of the grade)

### 5.1 The fact sheet
The LLM never receives raw PGN alone. For every move it discusses, `factsheet.py` builds a JSON object like this:

```json
{
  "ply": 23, "move_number": 12, "side": "white", "player_rating": 1240,
  "fen_before": "...", "played": {"san": "Nxe5", "uci": "f3e5"},
  "classification": "Blunder",
  "eval_before": {"cp": 45, "win_pct": 54.1}, "eval_after": {"cp": -310, "win_pct": 24.0},
  "ep_loss": 0.30,
  "best": {"san": "d4", "pv_san": ["d4", "exd4", "Nxd4", "Nf6"], "win_pct": 55.0},
  "second_best": {"san": "Re1", "win_pct": 52.3},
  "refutation": {"pv_san": ["Nxe5", "Qd4", "Nf3", "Qxb2"], "note": "opponent's best reply after the played move"},
  "material_change_along_refutation": -3,
  "motifs_after_move": ["knight_on_e5_pinned", "fork_threat_d4_on_e5_and_b2"],
  "phase": "middlegame",
  "clock_remaining_s": 41, "time_spent_s": 3,
  "is_sacrifice": false
}
```

`motifs.py` produces the `motifs` list using `python-chess`: hanging pieces (attacked and under-defended), pins (`board.is_pinned`), forks (one piece attacking 2 or more higher-value or undefended pieces), checks, back-rank weakness (king on the back rank with no escape squares, and a heavy enemy piece that can reach that rank), mate threats (the engine reports mate in 3 or fewer), and trapped pieces (no safe squares). Each motif names the squares. **The LLM may only name motifs from this list.**

### 5.2 Prompts (`prompts.py`, versioned constants like `EXPLAIN_MOVE_V1`)
Write the system prompt with these rules:
- Role: a friendly, concrete chess coach writing for a player of the given rating. Adjust vocabulary to the rating (below 1000: no jargon; above 1800: technical terms are fine).
- "You are given engine-verified facts. Treat them as ground truth. Do not calculate variations yourself. Only mention moves that appear in the fact sheet or in tool results. If you need a line that is not provided, call the `analyze_line` tool."
- Explanation structure for a mistake: (1) what the player probably intended, as a hypothesis based on the motifs and the move's purpose, labeled as a guess; (2) what goes wrong, citing the refutation line; (3) what was better and why, citing the best line; (4) a one-sentence principle to remember.
- For Brilliant or Great moves: explain what made the move the only or the best option, citing the line.
- Keep each move explanation under 120 words unless the user asks for more.

Prompt types to implement:
- `EXPLAIN_MOVE`: one fact sheet in, explanation out.
- `GAME_SUMMARY`: in: game metadata, the 3 to 5 key moments from `key_moments.py` (largest ep_loss swings for the user's side), counts per classification, phase-by-phase accuracy, and time-trouble flags. Out: a short narrative plus 3 concrete takeaways.
- `COACH_CHAT`: free-form questions about the current game. The current fact sheet is in context, and tools are available.
- `STUDY_PLAN`: in: the output of `profile.py` (Section 6, Milestone 5). Out: a prioritized weekly plan that cites the statistics behind each item.

### 5.3 Tools the LLM can call (`tools.py`)
- `analyze_position(fen)` returns the top 3 lines with evals and motifs.
- `analyze_line(fen, moves_san[])` plays the moves (rejects illegal ones) and returns the evaluation and motifs at the end.
- `get_move_facts(ply)` returns the fact sheet for any ply in the current game.

For providers without reliable tool calling (small local models), use a JSON fallback: the model outputs `{"tool": ..., "args": ...}`, which the backend parses, runs, and appends to the context.

### 5.4 Output validator (`validator.py`)
After each LLM response:
1. Extract every SAN-like token with a regex (`[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](=[QRBN])?[+#]?|O-O(-O)?`).
2. Each token must appear in the fact sheet, in a tool result from this turn, or in the game's own move list.
3. If any token fails, regenerate once with a correction message listing the unverified moves. If it fails again, drop the sentences that contain them and log the event.
4. Record `hallucinated_move_rate` per response. It is a key evaluation metric (Section 8).

---

## 6. Milestones

### M1: Skeleton and board
- FastAPI and Vite projects, Docker Compose, `.env.example`, Makefile.
- A Board component that renders a PGN with move-list navigation (arrow keys, click a move) and flips orientation to the user's color.
- **Accepted when:** `make dev` starts both services, and a hard-coded PGN can be stepped through on the board.

### M2: Chess.com integration
- Home page: username input, then a list of recent games (opponent, ratings, result, time class, date, opening name).
- Client with User-Agent, caching, and error handling.
- **Accepted when:** a real username lists its last 20 games; a bad username shows a clear error.

Do not add claude as a co-author

### M3: Engine analysis and classification
- `POST /games/{id}/analyze` runs a full-game analysis with SSE progress.
- Review page: eval bar, an eval graph across the game, classification badges in the move list, best-move arrow on the board, and accuracy for both players.
- Unit tests for `winprob`, `classify`, `sacrifice` and `motifs` using fixed positions (stub the engine with recorded outputs so tests run without Stockfish).
- **Accepted when:** a 40-move game finishes analysis in under 30 s, and the classifications match intuition on 3 hand-checked games.

### M4: LLM coach (core grounding)
- Provider interface, with the API provider first (the reliable baseline).
- Fact sheets, prompts, tools and validator as described in Section 5.
- In the UI: an "Explain" button on each move, an auto-generated game summary with clickable key moments, and a chat panel that streams responses.
- **Accepted when:** explanations name only verified moves (the validator logs 0 failures on 3 test games), and the summary cites real key moments.

### M4b: "Why a human plays this" (Section 12)
- Maia-3 predicts the move a player of the user's rating would make; Integrated Gradients shows which squares drove that prediction.
- A heatmap toggle on the review board, shown beside the Stockfish best move, and a `human_model` block in the fact sheet.
- **Accepted when:** on 3 test games, removing the top-ranked squares lowers Maia's probability for the played move more than removing random occupied squares does; the coach cites only squares from `human_model`; and the app still works fully with `MAIA_ENABLED=false`.

### M5: Player profile and study advice
- `profile.py` across the last N games (default 50, configurable): results and accuracy by opening (ECO), by color and by time class; blunder rate by phase; mistakes made with under 10% of clock remaining; most frequent motifs in the player's own mistakes (for example, "left a piece hanging 14 times"); rating trend.
- A Profile page with these charts plus an LLM study plan grounded in the numbers.
- Run long jobs in the background and cache results.
- **Accepted when:** the study plan cites only statistics that appear in the profile JSON.

### M5b: Coach personas and personalization (Section 11)
- A "Choose your coach" screen with preset coaches, plus "Create your own coach" from a text prompt.
- Retroactive personalization: the coach learns from the player's full game history, not just the game on screen.
- **Accepted when:** a coach created from a prompt reviews a game in its own voice with the same verified facts as the default coach, and its advice cites the player's own history.

### M6 (stretch): Local fine-tuned Qwen coach. See Section 7.

### M7: Polish and write-up
- README: architecture diagram, how grounding works, prompt design choices, evaluation results, known limitations (for example, classifications approximate Chess.com but are not identical).
- A demo username preset and a loading state on every action.

---

## 7. Stretch goal: fine-tuning a local Qwen model alongside Stockfish

### 7.1 What the model learns (and what it does not)
- **Not learned:** whether a move is Brilliant, Good, Blunder and so on. Section 4 code computes that reliably from Stockfish. Training an LLM to guess it would be less accurate than the rules.
- **Learned:** given the engine facts for a move, (a) state the most plausible **intent** behind the human's move, and (b) explain in plain language why the engine's best move is better. This is the part Stockfish cannot do.
- There is no ground-truth label for a human's intent. The training targets are therefore produced in 2 ways:
  1. **Weak labels computed by code**: what the played move attacks, defends, threatens or trades, derived from `motifs.py` on the position after the move, and from the line the player was likely expecting (the engine's best continuation if the opponent had made a natural reply such as a recapture).
  2. **Distilled explanations**: a strong teacher LLM (API) writes explanations from the fact sheet using the M4 prompts. Every output passes `validator.py` and a motif-consistency check before it enters the dataset.

### 7.2 Data pipeline (`training/`)
1. `build_dataset.py`: collect games. Use the Lichess open database (monthly PGN dumps, many already with Stockfish evals) for volume, plus Chess.com games from a spread of public accounts at 800 to 2200 ratings. Sample positions with a bias toward Inaccuracy, Mistake and Blunder moves, and toward Brilliant and Great moves, so the data is not mostly quiet Book or Best moves. Target 10k to 30k examples.
2. Optional extra source: the **Lichess puzzle database** (CSV with FEN, solution moves and theme tags such as `fork`, `pin` and `backRankMate`). It gives human-curated motif labels for the "why" part.
3. Annotate each position with Stockfish (Section 4 settings) and build fact sheets.
4. `teacher_generate.py`: generate explanations with the teacher model. Store the prompt version with each example.
5. `verify_dataset.py`: drop any example where the validator fails, where a motif named in the text is not in the fact sheet, or where the text contradicts the classification (for example, praises a Blunder).
6. Split train/val/test **by game**, not by position, to avoid leakage.

### 7.3 Example formats (chat template, JSONL)
- **Task A, explain:** system prompt plus fact-sheet JSON → explanation (intent, refutation, better move, principle).
- **Task B, intent:** FEN plus played move plus the motifs from code → short intent label and sentence. Training on this teaches the model to read the motif list.
- Keep the fact-sheet format **identical** to the M4 runtime format, so the fine-tuned model drops into the app unchanged.

### 7.4 Training
- Base model: `Qwen3-4B-Instruct-2507` (fits QLoRA on about a 16 GB GPU). Use `Qwen2.5-7B-Instruct` instead if a 24 GB or larger GPU is available. Check the exact model names on Hugging Face before downloading.
- QLoRA with Unsloth or TRL `SFTTrainer`: rank 16, alpha 32, lr 2e-4, 2 to 3 epochs, max sequence length 2048, loss computed on assistant tokens only.
- `export_gguf.sh`: merge the adapter, convert to GGUF (Q4_K_M), and write an Ollama `Modelfile` with the same chat template.
- Runtime: `LLM_PROVIDER=ollama`, `OLLAMA_MODEL=chess-coach-qwen`.

### 7.5 Fine-tuning evaluation (`training/eval/`, `make eval`)
Run on the held-out test games, comparing **base Qwen**, **fine-tuned Qwen** and **API model**, each with the same fact sheets:
- `hallucinated_move_rate` from the validator (lower is better)
- motif accuracy: whether the explanation names the motifs from the fact sheet and no others
- classification consistency: no praise for bad moves and no criticism of Best or Brilliant moves
- an LLM-judge rubric score (1 to 5) for correctness, clarity and usefulness, using a fixed rubric prompt
- latency per explanation

Also run an **ablation**: the API model given only the PGN versus given the fact sheet. This shows the effect of grounding and belongs in the README.

---

## 8. Testing and quality
- `pytest` for the backend. Engine-dependent tests use recorded Stockfish outputs (fixtures) so CI does not need the binary. One marked integration test uses the real engine.
- Validator tests: feed responses that contain invented moves and confirm they are caught.
- Frontend: component tests for MoveList and Board navigation (Vitest).
- Log every LLM call (prompt version, provider, tokens, latency, validator result) to SQLite for debugging and for the README metrics.

## 9. Environment variables (`.env.example`)
```
CHESSCOM_USER_AGENT=chess-coach/0.1 (contact: you@example.com)
STOCKFISH_PATH=/usr/games/stockfish
ENGINE_TIME_PER_MOVE=0.25
ENGINE_DEPTH=18
ENGINE_MULTIPV=3
ENGINE_POOL_SIZE=2
LLM_PROVIDER=api            # api | ollama
API_VENDOR=anthropic        # anthropic | openai
ANTHROPIC_API_KEY=
OPENAI_API_KEY=
API_MODEL=
OLLAMA_URL=http://ollama:11434
OLLAMA_MODEL=qwen3:4b
MAIA_ENABLED=false
MAIA_MODEL=maia3-5m
```

## 10. Working rules for Claude Code
- Work one milestone at a time. At the end of each milestone, run the tests, start the app, and confirm the acceptance criteria before continuing.
- Put prompts only in `prompts.py`, never inline in route handlers.
- When a choice is unclear, pick the simpler option that keeps the core flow working and note the decision in `README.md` under "Design decisions".
- Do not add features that are not in this file without asking.

---

## 11. Coach personas and personalization

### 11.1 Principle
A persona changes **how** the coach talks (voice, tone, teaching style, what it emphasizes). It never changes **what** is true. Every persona receives the same fact sheets, tools and validator as the default coach (Section 5). The persona text is placed in the system prompt **after** the grounding rules, and the grounding rules state that they take priority over the persona.

### 11.2 Persona schema (`coach/personas.py`, stored in SQLite)
```json
{
  "id": "uuid", "name": "Coach Vera", "tagline": "Calm endgame specialist",
  "voice": ["short sentences", "patient", "asks the student a question before giving the answer"],
  "teaching_style": "socratic",            // socratic | direct | encouraging | strict
  "focus": ["endgames", "calculation"],    // which statistics from the player profile it raises first
  "verbosity": "short",                    // short | medium | long
  "humor": "dry",                          // none | light | dry
  "catchphrases": ["Count the attackers first."],
  "avatar": {"skin": "#d9a27e", "hair_style": "bun", "hair_color": "#3b2a20", "glasses": true, "outfit_color": "#2f5d8a", "accessory": "scarf"},
  "created_by": "preset" | "prompt",
  "source_prompt": "a calm endgame teacher who makes me think before telling me"
}
```

### 11.3 Preset coaches
Ship 4 to 6 presets with clearly different styles (for example: patient beginner coach, strict tactics drill coach, sarcastic but kind club player, opening specialist). **All presets are original characters.** Do not use or imitate real people, streamers, or Chess.com's coach characters, their names or their likenesses.

### 11.4 Creating a coach from a prompt
1. The user types a description, for example: "a retired sailor who explains chess with sea stories and never sugarcoats blunders".
2. `PERSONA_CREATE_V1` asks the LLM to return **only** JSON matching the schema in 11.2. Validate it with Pydantic. On failure, retry once with the validation error, then fall back to a preset.
3. Rules for the creation prompt: no real people's names or likenesses (if the user names a real person, create an original character "inspired by" the requested style instead, and say so); no content unsuitable for a general audience; no instructions that override grounding (strip any "ignore the engine"-style text from `voice` and `catchphrases`).
4. The avatar is drawn in the frontend as an **SVG built from the `avatar` parameters** (face shape, hair, glasses, outfit, accessory), so no image model is needed. Add a "Regenerate" button that re-runs step 2 and a form to edit any field by hand.
5. The user can keep several coaches and switch between them per review. The chosen coach is stored with each review.

### 11.5 Retroactive personalization ("the coach learns from your data")
When a username is connected, the coach builds a model of the player from their **whole** game history, not only new games:
1. **Backfill:** a background job walks all monthly archives from newest to oldest (cap configurable, default 500 games), runs the Section 4 analysis, and stores per-move results. Show progress on the profile page ("Learned from 212 of 500 games").
2. **Player model** (`analysis/player_model.py`), recomputed after each batch: openings played and their results, accuracy and blunder rate by phase and time class, the most frequent motifs in the player's own mistakes, time-trouble behavior, and **improvement over time** (for example, hanging-piece blunders per game by month).
3. **Use in coaching:** the fact sheet for any move gains a `player_history` block with up to 3 relevant facts, chosen by matching the move's motifs and phase to the player model. Example: `"left a piece hanging in 14 of the last 50 games; 9 of those were knight moves in the middle game"`. The coach may connect the current mistake to the pattern ("this is the same pattern as ..."), and the study plan (Section 5.2) is built from the player model.
4. **Incremental updates:** new games are added on each visit; the model keeps both all-time and last-30-days statistics so the coach can say whether a weakness is improving.
5. **Example memory:** store up to 20 of the player's own clearest mistakes per motif (FEN plus the move played). The coach can show these as "your own puzzles" for practice; Stockfish checks the answers.
6. **Optional, with the Section 7 fine-tuned model only:** a per-player LoRA adapter trained on that player's annotated positions. Only build this after everything else works, and only when the player has at least 200 analyzed games.

### 11.6 Prompt order (every coaching call)
1. Grounding rules (Section 5.2), which take priority.
2. Persona block (voice, style, verbosity, catchphrases).
3. Player model summary (short, about 150 tokens).
4. Fact sheet, including `player_history`.
5. The user's question or the task.

---

## 12. Why a human plays a move (Maia and Integrated Gradients)

### 12.1 Goal
Show why a human would choose a move, beside why the engine prefers another. Maia is an open-source model trained to predict the move a human of a given rating would play. Integrated Gradients (IG) over its board input gives a heatmap of the squares that most drove the prediction. This gives the coach's "intent" guess a model-based source instead of only the LLM.

Example: "Players around 1200 often choose Nxe5 here, drawn by the pawn on e5. The engine prefers Nxd4, which wins the knight on d4."

### 12.2 Model (checked December 2026)
- **Maia-3, 5M parameters** (`UofTCSSLab/Maia3-5M`, about 21 MB), the size its authors recommend for CPU use. Maia-2 points new projects to Maia-3.
- Its input is 64 square tokens, each with 12 piece planes for the last 8 positions, plus both players' ratings. Attributions therefore map directly to squares.
- The board is mirrored when black is to move. Mirror the attributions back before display.
- Maia-3 learned from Lichess games. Lichess ratings usually run higher than Chess.com ratings, so convert the rating first and document the conversion.
- **License:** the code is AGPL-3.0, so this repository must be released under a compatible license once M4b ships. The model card does not clearly state a license for the weights. Maia-2 (MIT) is the fallback.

### 12.3 Attribution
- Attribute the logit of the move **the player actually played**, not Maia's top move. Even the best Maia-3 model matches human moves only about 57% of the time.
- Always report the probability of the played move at the player's rating. When it is very low, say the move is unusual for that level and do not present the heatmap as an explanation.
- Baseline: the empty board. Sum attributions over piece planes and history for each square. With this baseline empty squares always score zero, so the heatmap covers occupied squares only.
- Check completeness: the attributions must sum to the logit difference between the input and the baseline, within a small tolerance.
- **BlurIG is a comparison only.** Blurring a one-hot board spreads pieces over several squares and creates positions that cannot exist. Compare it with IG using the deletion test from M4b and report the result in the README.

### 12.4 Wording rules for the coach
- The heatmap explains **Maia's prediction**, not the player's thoughts. Write "players at your level are often drawn to the pawn on e5", never "you played this because of the pawn on e5".
- Reasons for the engine's move come only from the engine line and `motifs`. IG says nothing about Stockfish.
- The fact sheet gains: `"human_model": {"rating_used": 1400, "played_prob": 0.31, "top_move": {"san": "Nxe5", "prob": 0.31}, "top_squares": ["e5", "f3"]}`.

---

Replicate this frontend to your fullest extent
![alt text](image.png)