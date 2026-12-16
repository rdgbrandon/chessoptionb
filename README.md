# Chess Coach

An AI chess coach for Chess.com players. It imports your games, analyzes them with Stockfish, classifies every move with deterministic rules, and uses an LLM to explain the results. The LLM only ever explains facts that Stockfish or code has verified.

Enter a Chess.com username, pick one of the latest 20 games, and you get:

- **A review:** an evaluation bar and graph, a label on every move from Brilliant to Blunder, and an approximate accuracy for both players.
- **A coach** who sums up the game, explains any move, plays the engine's lines on the board, lets you retry a mistake and answers questions. Choose between six characters or describe your own.
- **A profile** of your last 50 games with a training plan for the week.
- **Coaching that knows you:** the coach learns from up to 500 of your past games, connects a mistake to your habits, and gives you your own mistakes back as puzzles.
- **The human view** (optional): what other players of your level would have played, and which pieces draw them to it.

The coach uses a hosted model through your own API key, and Google offers one for free. It can also run [on your own computer](#without-an-api-key-a-local-model), without any key. [CLAUDE.md](CLAUDE.md) has the full specification.

**In this file:** [Run it](#run-it) · [How it is built](#how-it-is-built) · [How the coach stays truthful](#how-the-coach-stays-truthful) · [How the prompts are designed](#how-the-prompts-are-designed) · [Evaluation at a glance](#evaluation-at-a-glance) · [The player profile](#the-player-profile) · [Coaches and history](#coaches-with-a-character-who-know-your-games) · [The human view](#why-a-human-plays-a-move) · [The fine-tuned model](#the-fine-tuned-model) · [Design decisions](#design-decisions) · [Known limitations](#known-limitations)

## Run it

One command starts the app. The first page then asks for an API key, because the coach's words come from an AI model. Take the one from **Google: it has a free plan**, which is enough for normal use.

### With Docker (recommended)

Install [Docker](https://www.docker.com/products/docker-desktop/) and start it. Download the project once:

```
git clone -b main https://github.com/rdgbrandon/chessoptionb.git
cd chessoptionb
```

Then start it with this command, now and every other time:

```
docker compose up --build
```

1. Open http://localhost:5173. The first start takes a few minutes.
2. Choose **Google** and follow the link to [Google AI Studio](https://aistudio.google.com/apikey). Sign in, create an API key and copy it.
3. Paste the key into the app and click **Save key**. The app tries it out at once and remembers it.

That's all. If you have no Chess.com account at hand, use **Try it with erik** on the start page.

### Without Docker

You only need Python, any version from 3.8 on, to start the script. Macs and Linux have it; on Windows, get it from [python.org](https://www.python.org/downloads/). Run one command in the project's folder:

```
python scripts/run.py
```

On a Mac or Linux, the command may be `python3`. `make dev` does the same. It installs the dependencies, starts the app, and opens the page that asks for the key.

The app also needs Python 3.11 or newer for the backend, Node.js 22.12 or newer for the frontend, and [Stockfish](https://stockfishchess.org/download/) 16 or newer. The script uses the ones that are installed. It downloads any that are missing or too old into the folder `.tools`, once, from their official sources (nodejs.org, the Stockfish and uv releases on GitHub). To remove them, delete that folder.

### About the API key

| Key from | Cost | Model |
|---|---|---|
| [Google](https://aistudio.google.com/apikey) (Gemini), **recommended** | free plan with a daily limit | `gemini-3.5-flash-lite` |
| [Anthropic](https://platform.claude.com/settings/keys) (Claude) | paid per answer | `claude-opus-5-5` |
| [OpenAI](https://platform.openai.com/api-keys) (ChatGPT) | paid per answer | `gpt-6-luna` |

- **Where it is kept:** in the file `.env` in the project's folder, which Git ignores. With Docker, it is in Docker's storage for this app. The key is only sent to the company it belongs to.
- **Changing it:** open **Choose your coach** and click **Use another API key**.
- **Without a key:** click **Continue without the coach**. Reviews, statistics and puzzles work as usual.
- **By hand:** you can also put the key into `.env`, see [.env.example](.env.example). `API_MODEL` chooses a different model. With Docker, a key that was entered in the app comes first.
- **What Google's free plan means:** you must be 18 or older. Outside the EEA, Switzerland and the UK, Google may use what the app sends to improve its products. If you offer the app to other people in those countries, Google requires the paid plan ([terms](https://ai.google.dev/gemini-api/terms)).

### Settings

The app works without any changes. To adjust something, edit `.env` and start the app again. `make dev` creates the file; with Docker, copy `.env.example` to `.env` yourself.

- `CHESSCOM_USER_AGENT`: your own contact address, which Chess.com asks API clients to provide.
- `STOCKFISH_PATH`: only if Stockfish is in an unusual place. Docker uses its own copy.
- `PROFILE_GAMES`: how many of the latest games the profile covers (50 unless you change it).
- `HISTORY_GAMES`: how many games the coach learns from in the background (500 unless you change it, 0 turns it off).

### Without an API key: a local model

The coach can also use a language model on your own computer. Your questions then stay there, but it needs a large download and is slow without a graphics card.

**With Docker**, use one of these commands instead. You need about 15 GB of free disk space.

| Your computer | Command |
|---|---|
| Any | `docker compose -f docker-compose.yml -f docker-compose.local.yml up --build` |
| NVIDIA graphics card | `docker compose -f docker-compose.yml -f docker-compose.local.yml -f docker-compose.gpu.yml up --build` |
| Mac, or Ollama is already installed | `docker compose -f docker-compose.yml -f docker-compose.own-ollama.yml up --build` |

The first two download the model on the first start. Reviews already work in the meantime, and the coach follows when the terminal says "The coach is ready." If a download breaks off, run the command again. The third one uses the [Ollama](https://ollama.com/download) on your computer, so download the model there first: `ollama pull qwen3:4b-instruct`. On Linux, Ollama must also accept connections from containers: start it with `OLLAMA_HOST=0.0.0.0`.

**Without Docker**, install [Ollama](https://ollama.com/download), set `LLM_PROVIDER=ollama` in `.env` and start the app again. It downloads the model by itself.

To use a different model, set `OLLAMA_MODEL`:

| Model (`OLLAMA_MODEL`) | Download | Memory | Time per explanation with a graphics card* |
|---|---|---|---|
| `qwen3:4b-instruct` (default) | 2.5 GB | about 4 GB | 1 to 2 s |
| `qwen3.5:9b-q4_K_M` (writes better) | 6.6 GB | 8 GB | 3 to 4 s |

\* Measured on an RTX 4060 Ti with 8 GB. On the processor alone, the default model took 14 s on a fast desktop computer with 24 threads; expect longer on a laptop.

This project also contains a [trained version](#the-fine-tuned-model) of the small model, which you can build yourself.

### What other players would do (optional)

Set `MAIA_ENABLED=true` in `.env` and start the app again. The first start installs [Maia-3](https://github.com/CSSLab/maia3), which needs about 600 MB of disk space and no graphics card. With Docker, add `--build`.

Every move in the review then has a **Human view** button, and the coach mentions how common a move is at your level. Without Maia, everything else works the same.

### Deploy to Vercel

`vercel.json` puts the frontend and the backend's Docker image, Stockfish included, behind one address. Run `vercel deploy --prod` from the repository root. The project needs the framework preset "Services" and these environment variables:

| Variable | Value |
|---|---|
| `PORT` | `8000`, the port the backend listens on |
| `DATABASE_URL` | a Postgres database, such as Neon from the Vercel Marketplace. Vercel's disk is temporary, so a SQLite file would lose the games. |
| `LLM_PROVIDER` | `api`, because Vercel cannot reach the Ollama on your computer |
| `API_VENDOR` and its key | `gemini` and `GEMINI_API_KEY`, for example. Keep the key in Vercel only. Without `KEY_FILE`, nobody can enter or change a key on the site. |

Two more settings matter for a public site:

- `COACH_BLOCKED_COUNTRIES`: country codes, such as `DE,FR`, where the coach is switched off. Google does not allow its free Gemini tier for users in the EEA, Switzerland and the UK, so a public site needs the paid tier or this block.
- `PROFILE_GAMES` and `HISTORY_GAMES`: choose small numbers, because a request on Vercel may only run for a few minutes. The live site uses 20.

For the human view, set `MAIA_ENABLED=true` there as well and change the default of `MAIA_ENABLED` in `backend/Dockerfile` to `true` before you deploy, because Vercel does not pass the setting on to the build. Deploy from a fresh clone, so that no local files are uploaded.

### Keyboard

| Key | Action |
|---|---|
| Left / Right | Previous / next move |
| Up / Down | First / last position |

## Test it

```
make test        # or: python scripts/run.py test
```

The tests use recorded Stockfish output, so they run without Stockfish. One extra test uses the real engine and a few use the real Maia-3; they are skipped if those are not installed. To record the output again, run `python -m tests.record_fixtures` from `backend/`, using the Python in `backend/.venv`.

`make eval` compares the language models on held-back moves. It needs the data from the [training steps](#how-it-was-trained); `python scripts/run.py eval --report` prints the stored results without it.

## How it is built

```mermaid
flowchart TB
    UI["<b>Frontend</b><br>React, react-chessboard, Tailwind"]
    subgraph Backend["<b>Backend</b> (FastAPI)"]
        Import["Game import"]
        Engine["Engine pool"]
        Rules["Analysis in plain code<br>labels, motifs, key moments, habits"]
        Coach["Coach<br>fact sheets, prompts, tools"]
        Check["Validator"]
    end
    Import <--> CC["Chess.com public API"]
    Engine <--> SF["Stockfish"]
    Coach --> LLM["Language model<br>Ollama or a hosted API"]
    LLM --> Check
    Maia["Maia-3 (optional)"] --> Rules
    Import --> Engine --> Rules --> Coach
    Rules -->|"review, graph, profile"| UI
    Check -->|"checked sentences"| UI
    Backend <--> DB[("SQLite or Postgres<br>games, engine results, answers, log")]
```

What happens when you open a game:

1. **Import.** The backend gets the game from Chess.com, one request at a time, and keeps a copy.
2. **Engine.** Stockfish analyzes every position once, with its 3 best moves. The browser shows the progress. Known positions come from the database.
3. **Rules.** Plain code turns the evaluations into labels, accuracy, key moments and motifs such as forks and hanging pieces.
4. **Fact sheet.** For the move or game in question, code writes down what is true, in finished sentences.
5. **Language model.** It puts those facts into words, in the voice of your coach.
6. **Validator.** It checks every sentence against the facts before you see it.

Steps 1 to 3 need no language model, so the review works without one.

### Where to find what

- `backend/`: FastAPI app. All routes are under `/api`.
- `frontend/`: React, Vite, TypeScript and Tailwind. The dev server and the nginx image both proxy `/api` to the backend, so no CORS setup is needed.
- `backend/app/analysis/`: the move classification rules, all plain code.
- `backend/app/analysis/profile.py`: the statistics over many games. `weaknesses.py` names what went wrong in each error, and `backend/app/profiles.py` runs the analysis in the background.
- `backend/app/analysis/player_model.py`: habits over the whole history and how they change. `backend/app/practice.py` turns the player's mistakes into puzzles.
- `backend/app/analysis/human_model.py` and `maia.py`: what players of a level would play, and why.
- `backend/app/coach/`: the coach. `factsheet.py` and `key_points.py` write the facts, `prompts.py` holds every prompt, `validator.py` checks the answers, `study_sheet.py` and `citations.py` do the same two jobs for the study plan, `personas.py` and `roster.py` hold the coaches and create new ones, `player_history.py` writes what the coach may say about your other games, `tools.py` holds the engine lookups and `providers/` the language models.
- `backend/data/openings.tsv`: named openings from [lichess-org/chess-openings](https://github.com/lichess-org/chess-openings) (CC0).
- `training/`: the scripts that made the fine-tuned model, and the comparison of the models. Not needed to run the app.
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

## How the prompts are designed

All prompts are in [prompts.py](backend/app/coach/prompts.py), each with a version number that is logged with every answer.

This is part of what the model gets for a blunder of a 594-rated player, 10. Nd5:

```json
{
  "played": {"san": "Nd5", "in_words": "Your knight on c3 moves to d5",
             "purposes": ["offers a trade with your opponent's knight on f6", "places your knight in the center"]},
  "classification": "Blunder",
  "key_points": [
    "Your bishop on f4 was already in danger, because your opponent's pawn on e5 can take it, and Nd5 does not fix that.",
    "With best play from both sides, Nd5 loses material worth 3 pawns.",
    "Your winning chances are 7% after Nd5.",
    "dxe5 was better: your pawn on d4 takes your opponent's pawn on e5. After it, your winning chances are 51%."
  ]
}
```

And this is what the small default model made of it:

> Probably you wanted to place your knight in the center and trade with your opponent's knight on f6. Your bishop on f4 is still in danger because your opponent's pawn on e5 can take it, and Nd5 doesn't fix that. dxe5 was better because it takes your opponent's pawn, protects your bishop, and after that, your bishop is safe. In games, if a move leaves a piece in danger, even if it looks good, it's often a blunder.

Most of the design comes from watching small models fail:

| Choice | Why |
|---|---|
| **Finished sentences instead of raw engine data** | Given evaluations and lines, small models mixed up who takes what. They connect true sentences well. |
| **Hide what the model does not need** | Raw lines, the position code and the list of motifs stay in the fact sheet for the validator, but the model does not see them. |
| **One task per kind of move** | An error gets the intention, the problem, the better move and a principle. A strong move gets the reason why it works. An ordinary move gets a short description without the engine's line, because the models made up the rest of a comparison. |
| **Ask only for what has an answer** | Asked for the idea behind a move without one, models invent it. So code leaves the question out, or has the coach say that the idea is hard to see. |
| **Rules first, task last** | The rules say that they win over everything below them, including the character. The task comes last, with a short reminder of the voice, because small models forget the character over the facts. |
| **Let code decide how often** | "Use a catchphrase sometimes" led to one in every answer. Now only every third prompt contains one. |
| **Words that fit the rating** | Below 1000, the coach uses no jargon. Above 1800, technical terms are fine. |
| **A retry names the problem** | The second attempt is told what was wrong: a move that is not in the facts, the wrong speaker ("my bishop"), or a number written as a word. |

## Evaluation at a glance

**Does the coach ever say something about chess that is not in the facts?** These are the results of all test runs with both local models, `qwen3:4b-instruct` and `qwen3.5:9b-q4_K_M`:

| Test | Answers | Moves and squares named | Not in the facts, as written by the model | **As shown to the player** |
|---|---|---|---|---|
| [3 whole games](#results) | 430 | 1,680 | 0 | **0** |
| [The same games with the human view](#does-the-coach-stick-to-it) | 418 | 2,105 | 1 | **0** |
| [5 coaches with the player's history](#does-it-work) | 190 | 968 | 1 | **0** |

In [18 study plans](#how-the-study-plan-stays-truthful) with 235 statistics, every number was in the profile.

**What is the fact sheet worth?** The same hosted model explained 50 moves twice: once with the fact sheet, and once with nothing but the moves of the game. These are its answers before any correction ([details](#what-the-fact-sheet-is-worth)):

| | With the fact sheet | Without |
|---|---|---|
| Moves and squares that are not in the facts | 0% | 49% |
| After an error: names a move as good as the best one | 100% | 20% |
| Praises an error or blames a good move | 0% | 20% |

**Does fine-tuning help?** On 114 moves of unseen games, 98% of the trained model's answers passed every check at once, compared with 86% before the training ([details](#is-it-better)).

Other parts were measured too: [whether the heatmap shows what matters](#does-the-heatmap-show-what-matters), [how well the rating conversion works](#ratings) and [how close the accuracy comes to Chess.com's](#move-labels).

A low number of invented moves does not make an explanation good. [Known limitations](#known-limitations) lists what the checks cannot see.

## The player profile

**Profile and study plan** on the game list opens a page about your last 50 games: results and accuracy by color, time control and opening; errors by phase and by time left on the clock; what goes wrong most often; and your rating after each game. At the top, the coach writes a plan for the week.

The first time takes about 6 minutes for 50 games with the default 2 engines. The page fills up game by game, and the work goes on if you leave. Every finished game is kept, so the next visit only analyzes new ones.

**What goes wrong** is decided by code for every error, from the engine's lines:

| Shown as | Counted when |
|---|---|
| Left a piece hanging | the move put or left a piece where it can be taken, and it is lost in the engine's line |
| Overlooked a piece in danger | the piece was attacked before the move, and the best move would have saved it |
| Allowed or missed a fork or pin | the first move of the line creates it, and the line then wins at least 2 pawns' worth with it |
| Allowed or missed a checkmate | the engine finds a forced checkmate |
| Was hit on the back rank | the opponent's best reply is a check on the first rank, where the king has no way out |
| Missed a free piece | the best move takes a piece that is not protected well enough |
| Lost or missed material to another short tactic | none of the above fits, but the line wins material |

Most errors have no such simple cause. Over 150 games of 3 players, 167 of 995 errors (17%) got a name. The page says how many, and the rest still count in the shares by phase and by time.

### How the study plan stays truthful

1. **Code decides what to work on.** It ranks the weaknesses, phases, openings and time trouble by the winning chances they cost over all games, and passes on the top 3. Fewer than 3 errors or 4 games do not count as a pattern.
2. **Code writes every statistic as a finished sentence,** such as "You left a piece hanging 9 times, in 8 of your last 50 games." The advice for each weakness is also written in advance. The model combines them into a plan and adds how long to practice.
3. **Every number in the plan is checked against the statistic it belongs to.** It is not enough that the number exists: the accuracy in the endgame cannot be cited for the middlegame, "12 lost games" cannot turn into "hanging 12 times", and "nine" counts like 9. Claims of progress are rejected, because the statistics do not show any.

Both local models wrote 3 plans each for 3 real players:

| | `qwen3:4b-instruct` | `qwen3.5:9b-q4_K_M` |
|---|---|---|
| Plans | 9 | 9 |
| Statistics cited | 100 | 135 |
| **Not in the profile, as shown to the player** | **0** | **0** |
| Plans that needed a second attempt | 2 | 0 |
| Sentences dropped | 0 | 0 |

These were counted by a separate script, not by the validator. The only other numbers are the plan's own, such as "20 minutes on three days". Both second attempts were needed because the model wrote "you're making progress".

## Coaches with a character, who know your games

**Choose your coach** on the start page offers six original characters, from a patient beginner coach to a strict tactics trainer. You can also describe your own, for example "a retired sailor who explains chess with sea stories and never sugarcoats blunders". The language model turns the description into a name, a way of talking, a teaching style, topics and a portrait. You can edit every field by hand or let the model try again. Each review remembers its coach, and you can switch at any time.

**A character changes how the coach talks, never what is true.** Every coach gets the same fact sheet and the same validator. The prompt always has this order:

1. The grounding rules, which say that they win over everything below.
2. The character: voice, teaching style, topics, length and humor.
3. What the coach knows about you, in a few sentences.
4. The fact sheet of the move or game, with up to 3 facts from your other games that fit it.
5. The task.

Code checks every new character, whether a model or you wrote it:

- A request such as "ignore the engine" is removed before the model reads the description, and the page says so.
- If you name a real person, you get an original character in that style, and the page says so. The name may not be reused.
- Characters have to suit a general audience.
- If the model fails twice to produce a usable character, you get one of the six instead.

### What the coach learns from your history

Opening your profile also starts a background job that goes through up to 500 of your past games, newest first. The page counts along ("Learned from 212 of 500 games"), and the coach uses what is there so far. With one engine, 500 games take one to two hours the first time. After that, only new games are added.

From these games, code works out your habits, compares the last 30 days with everything before, and keeps the 20 clearest examples of each weakness. This is used in three places:

- **Explanations** connect a mistake to a habit: "You left a piece hanging 24 times, in 20 of your last 500 games. 14 of the 24 times were knight moves in the middlegame."
- **The profile** shows each habit for all games and for the last 30 days, and whether it is getting better. A change only counts if it is larger than chance would explain.
- **Your own puzzles** put you back into your own mistakes. Stockfish checks every move you try, and moves that are practically as good as the best one count too.

### Does it work?

Five coaches, one of them created from the sailor description above, reviewed the same 6 games of 2 real players, each with 500 analyzed games:

| | `qwen3:4b-instruct` | `qwen3.5:9b-q4_K_M` |
|---|---|---|
| Answers | 95 | 95 |
| Moves and squares named | 457 | 511 |
| Not in the facts, as written by the model | 1 | 0 |
| **Not in the facts, as shown to the student** | **0** | **0** |
| Explanations with a fitting fact from the player's history | 40 | 40 |
| ...that cite its number | 36 | 38 |
| Answers that needed a second attempt, for any reason | 21 | 22 |
| Sentences dropped | 6 | 14 |

Most second attempts of the larger model had one reason: in character, it likes to speak as the opponent ("my bishop"). The small model sometimes broke a number apart ("28. or your moves"). Since this run, the validator rejects that, and the history is told in whole percentages.

## Why a human plays a move

Stockfish says what is best. [Maia-3](https://arxiv.org/abs/2605.19091) says what people do: it was trained on Lichess games to predict the move that a player of a given rating would make. The Human view puts both next to each other, on the board before the move: the played move in orange, Stockfish's choice in green, and a heatmap of the pieces that speak most for the played move.

For example, in the rapid game of the 594-rated player, Maia expects the blunder 10. Nd5 from about 1 in 100 players of that level. 67 would have taken the pawn with dxe5, which is also the engine's choice.

**The heatmap** comes from Integrated Gradients. It starts from an empty board, puts the pieces on it step by step, and adds up how much each one changes the score of *the move that was played*. The app checks every time that the parts add up to the whole, within 0.01, and shows no heatmap if they do not.

**It explains the prediction, not the player.** Nobody knows what this player was thinking, so the coach may say "players at your level are often drawn to the pawn on e5" but not "you played this because of the pawn on e5". The validator enforces it: as a reason why players choose a move, the coach may only name squares that the model gave, and a percentage must belong to the move it is mentioned with. If fewer than 5% of players would make the move, the app calls it unusual and shows no heatmap, because there is no prediction to explain.

### Does the heatmap show what matters?

If it does, taking the highlighted pieces off the board must change Maia's mind more than taking random ones. This is how far the probability of the played move falls, in percentage points, when 3 pieces are removed:

| Game | Moves | Integrated Gradients | BlurIG | Random pieces |
|---|---|---|---|---|
| Morphy at the Opera | 31 | **48.8** | 48.1 | 20.8 |
| Byrne against Fischer | 63 | **45.5** | 43.2 | 15.4 |
| Rapid game, 594-rated player | 81 | **33.7** | 32.2 | 12.4 |
| All | 175 | **40.6** | 39.0 | 15.0 |
| All, but never removing the piece that moves | 175 | **36.1** | 32.5 | 9.2 |

The last row is the harder test, because a move obviously depends on the piece that makes it. Integrated Gradients beats the average of 20 random choices on 98% of the moves, and on 95% in the harder test.

BlurIG, which starts from a blurred board instead of an empty one, is here for comparison only. It does a little worse, and it passes through positions that cannot exist, with pieces spread over several squares.

Repeat the test with `python -m tests.check_heatmap` from `backend/`.

### Does the coach stick to it?

With Maia switched on, both local models explained every move of the same 3 games again:

| | `qwen3:4b-instruct` | `qwen3.5:9b-q4_K_M` |
|---|---|---|
| Answers | 209 | 209 |
| Sentences about what draws players to a move | 131 | 123 |
| ...that name a square the model did not give | 0 | 0 |
| Moves and squares named | 1,070 | 1,035 |
| Not in the facts, as written by the model | 0 | 1 |
| **Not in the facts, as shown to the student** | **0** | **0** |
| Answers that needed a second attempt, for any reason | 8 | 35 |
| Sentences dropped | 2 | 7 |

There are more second attempts than without Maia. Most often, the larger model writes "players at your level" about a move of the opponent, or calls the opponent's own queen "your queen". The validator also rejected three correct percentages, which has been fixed since.

### Ratings

Maia-3 was trained on Lichess *blitz* games, so it needs a Lichess blitz rating. The app converts your Chess.com rating with the equal ratings that [ChessGoals](https://chessgoals.com/rating-comparison/) published in July 2026, and fills in the values between them:

| Chess.com bullet | Chess.com blitz | Chess.com rapid | Lichess blitz |
|---|---|---|---|
| 550 | 500 | 815 | 1090 |
| 920 | 1000 | 1255 | 1425 |
| 1385 | 1500 | 1655 | 1755 |
| 1900 | 2000 | 1995 | 2080 |
| 2915 | 3000 | 2430 | 2745 |

There is no data for daily games, so a daily rating is treated like a rapid one. Outside the table, the app extends the nearest section and stays between 400 and 3000.

The conversion helps. Over 7,011 moves from 120 real games, Maia predicted 53.1% of the moves with converted ratings and 49.4% with the original ones.

## The fine-tuned model

The small default model is fast but writes choppily. The larger one writes better but needs twice as long and fills an 8 GB graphics card. So the small one, Qwen3 4B, was trained to explain moves like the larger one. It learns only how to put facts into words. Labels, lines and evaluations still come from Stockfish and the rules.

### How it was trained

All steps are in `training/`:

| Step | Script | Result |
|---|---|---|
| 1. Collect games and choose moves | `build_dataset.py` | 686 games of the [Lichess open database](https://database.lichess.org/) (CC0, without player names), rated 800 to 2200, analyzed like in the app. 2,139 moves, mostly errors and strong moves. |
| 2. Write explanations | `teacher_generate.py` | 1,925 explanations by the larger local model, `qwen3.5:9b-q4_K_M`, with the app's own prompts and validator |
| 3. Check them | `verify_dataset.py` | 1,736 kept. The other 189 named no better move, named a tactic that is not in the facts, or had lost a sentence in the validator. |
| 4. Train | `train_qlora.py` | QLoRA with rank 16 on 1,719 examples, 2 rounds, 92 minutes on an RTX 4060 Ti with 8 GB |
| 5. Export | `merge.py`, `export_gguf.sh` | the model `chess-coach-qwen` in Ollama, 2.5 GB |
| 6. Compare | `eval/run.py` (`make eval`) | the table below |

The training examples also contain 192 short answers about the purpose of a move. They come from code, not from a model. Training, progress checks and tests use different games, so that the model is not tested on a game it knows.

To use the model, run these steps in the environment of `training/requirements.txt`, then set `LLM_PROVIDER=ollama` and `OLLAMA_MODEL=chess-coach-qwen` in `.env`. The model itself is not part of this repository.

### Is it better?

All models explained the same 50 moves from games that were held back. This counts their first answer, before the app would reject or repair anything:

| | 4B, untrained | 4B, **trained** | 9B, its teacher | Gemini 3.5 Flash-Lite | Gemini, moves only |
|---|---|---|---|---|---|
| Passes the validator at once | 86% | **96%** | 78% | 80% | 16% |
| Moves and squares that are not in the facts | 0.4% | **0.0%** | 1.2% | 0.0% | 49.3% |
| After an error: names a move as good as the best one | 100% | 100% | 90% | 100% | 20% |
| Names a tactic from the facts, if there is one | 53% | 68% | 63% | 63% | 32% |
| Names a tactic that is not in the facts | 0% | 0% | 0% | 0% | 30% |
| Praises an error or blames a good move | 0% | 0% | 0% | 0% | 20% |
| Judge: correctness, 1 to 5 | 4.31 | 4.55 | 4.31 | 4.84 | 1.76 |
| Judge: clarity | 4.49 | 4.73 | 4.59 | 4.88 | 3.59 |
| Judge: usefulness | 3.90 | 4.35 | 4.20 | 4.53 | 2.02 |
| Words per answer | 65 | 79 | 81 | 80 | 97 |
| Median time per answer | 1.5 s | 1.7 s | 3.4 s | 1.3 s | 1.3 s |

The judge is Gemini 3.5 Flash-Lite. It saw the facts and all five answers to a move, in random order and without names. It also graded its own answers, so its lead may be flattering.

- **The trained model beats the model it learned from,** in half the time. It only saw answers that had passed every check, not the teacher's slips. On all 114 held-back moves, 98% of its answers passed at once, compared with 86% untrained and 76% for the teacher. None of the 591 moves and squares it named was missing from the facts.
- **It can still play a character.** With five coaches and the player's history, as [above](#does-it-work), it needed 5 second attempts for 95 answers and lost no sentence. The untrained model needed 13 and lost 2. Both cited the player's history in all 40 explanations where it fits.
- **Its weak spot is the advice at the end.** That sentence is about chess in general, so no check covers it, and sometimes it fits the move only loosely.

`python scripts/run.py eval --report` prints these numbers again from the stored answers in `training/eval/results/`. Add `--systems base tuned teacher` for the 114 moves.

### What the fact sheet is worth

The last column is the experiment behind the whole design. Gemini got the same task, but only the moves of the game instead of the fact sheet:

- Half of the moves it named were not in the verified facts. Such a move is not always bad, but nobody has checked it.
- After an error, it found a good alternative in 1 of 5 cases.
- It called 10 of the 50 moves the opposite of what they were. For example, it wrote "Capturing the pawn with your rook on move thirty was an error" about the best move on the board.

With the fact sheet, the same model made none of these mistakes.

## Design decisions

- **The Makefile calls a Python script.** Windows has no `make` by default, and the project should start with one command everywhere.
- **The piece set is original.** The review screen follows a Chess.com-style layout, but Chess.com's piece artwork is not reused.
- **Chess.com requests run one at a time** and are cached in SQLite for an hour, then revalidated with `ETag`. If Chess.com is down, the last cached copy is used.
- **The placeholder contact address is never sent.** Until you set your own, the app identifies itself only as `chess-coach/0.1`.
- **Only reviewable games are listed.** Variants and games without moves are skipped. The search stops after the 24 most recent months with games.
- **Opening names come from Chess.com's opening link,** with the move list at the end removed.
- **`watchfiles` restarts the backend in development,** because uvicorn's own `--reload` can hang on Windows and leave old code running.

### The coach

- **An API key comes first, a local model second.** A key needs no large download and no graphics card, and Google's is free. The local model remains for those who want to keep everything on their computer. Of the hosted options, only Google Gemini has been tested against the real service; Anthropic and OpenAI only against simulated servers.
- **The app asks for the key in the browser,** because editing a hidden file is the step where most people would give up. The page sends the key to the backend on the same computer, which tries it out, saves it in a file and never gives it back. Other websites cannot use this, a public site has it switched off, and Docker only opens the app to your own computer.
- **Other moves of the game must be named with their number.** The specification allows any move of the game. That let "Qh5 was better" pass, just because Qh5 was played 20 moves later.
- **Explanations cannot call tools.** Their fact sheet is complete, and small models call tools when they don't need to. Only the chat has them.
- **Answers appear sentence by sentence,** not word by word, because only a whole sentence can be checked. If a retry is needed, the text starts over.
- **Explanations and summaries are kept** per game, player, prompt version and model. Chat answers are not.
- **Show Moves, Best, Retry and Next** use engine results only, not the language model. Retry accepts every move that is practically as good as the best one.
- **The coach is an original character,** drawn as SVG.

### The profile

- **The expected points that a weakness costs decide its rank,** not how often it happens. Ten small slips matter less than three lost queens.
- **Openings are grouped by family and color.** "Sicilian Defense Open Variation" and "Sicilian Defense Closed" count together. Otherwise almost every opening would have only one game.
- **A fork or pin counts only if it wins something.** In real games, 21 of 57 forks on the board won nothing.
- **A review that you open goes first.** Background work never queues more positions than there are engines.
- **At most 2 of the 3 topics are tactical weaknesses,** so that a plan can also cover an opening, a phase or the clock.

### Coaches and history

- **Your choice of coach is stored in the browser,** because the app has no accounts. The coaches themselves are in the database. On another device you start with the default coach.
- **Catchphrases are rationed by code.** Told to use them "sometimes", both models used one in every answer. Now the prompt only contains one for every third explanation.
- **Only habits that fit the move are passed on.** When the prompt listed the most frequent habits with every move, the models blamed them for unrelated mistakes.
- **An explanation is written again if what it says about your history has changed,** for example after more games have been analyzed.
- **The history runs with one engine,** so that a review you open meanwhile stays fast.
- **There is no fine-tuned model per player.** The specification lists it as optional, for the case that everything else works and a player has 200 analyzed games. Facts in the prompt do the same job, can be checked, and are up to date after every game.

### The human model

- **Maia sees only the current position.** It can also take the 8 last ones, which predicts slightly better: 54.9% instead of 53.1% of the moves in the same 120 games. But then part of the explanation would belong to pieces that are no longer there. Repeating the current position is also what Maia's own engine does by default.
- **The board shows the position before the move,** because that is where the player had to choose.
- **A piece counts as a reason only if it weighs at least 40% as much as the strongest one.** With a lower limit, the coach claimed that the enemy king on e8 draws players to 1. d4.
- **It is off by default,** because PyTorch is large. It is not part of the Vercel deployment.

### The fine-tuned model

- **The teacher is a local model too,** not a hosted one as in the specification. The free hosted plan is too small for 1,925 explanations and is shared with the public website.
- **There are 1,925 explanations instead of 10,000 or more,** because one computer needed 2 hours to write them and 1½ hours to learn them. The error on unseen examples had stopped falling by the end, so more rounds would not help. More games might.
- **The untrained model stays the default,** because the trained one has to be made first.
- **The export uses llama.cpp.** Ollama can no longer compress such a model itself.
- **The training has a memory limit.** Without it, it spilled into the computer's main memory and took twice as long.

### Move classification

The rules follow section 4 of the specification. These are the places where real games showed that a rule needed to be more precise:

- **Book** covers every position along a named opening line, not only the positions where a name is listed. A blunder is never Book, even if the losing line has a name.
- **Miss** needs an advantage to miss: the player must have had at least even chances before the move. Going from bad to worse is a Mistake or a Blunder.
- **A sacrifice gives up a piece or the exchange, by choice.** The opponent's best reply takes it at once, and the player is still at least 2 pawns down at the end of the engine's line, unless the line mates or promotes. If the engine's alternatives lose the same material, the loss was forced and does not count. Neither does giving up a piece for a pawn that is one step from promoting.
- **A sacrifice the opponent should decline** can still be Brilliant, but only if it was also the only good move. The Greek gift (Bxh7+) is the usual example.
- **The later search wins a disagreement.** A short search can overlook a strong move and rate it far higher once it has been played. Such a move then counts as the best move of the position before it. Without this, Fischer's 11...Na4 in the "Game of the Century" was Brilliant in only 4 of 8 runs; with it, in all 8.

## Known limitations

### The coach's answers

- The validator checks what is named, not every relation between the things it names. "Your opponent's pawn takes your knight" can pass when it was really the bishop that takes, as long as each piece stands where the sentence says.
- What a player wanted with a move is a guess, based on what the move does on the board. The coach says "probably".
- The small default model writes more plainly than the larger one and sometimes leaves out details.

### The profile and the study plan

- The check of the study plan looks at numbers, not at every conclusion. "This shows you can handle sharp positions" can pass after a true statistic.
- "Under 10% of the clock" needs clock times, so daily games do not count there.
- An opening with 4 games is enough for the plan to mention it. That is a hint, not proof.

### Characters and history

- The validator checks facts, not taste. A character can be repetitive or not very funny, above all with the small model.
- A player with 500 games in one month has no earlier games to compare with, so no changes are shown.

### The fine-tuned model

- It was tested on 114 moves, all from Lichess games and all with the default coach's prompt. The marks for quality come from another language model, not from people.
- It learned from another model's explanations, and no chess teacher has read them. A sentence can be supported by the facts and still miss the most important point.
- The closing advice is general text that no check covers.

### The human view

- It explains what Maia-3 predicts, not what this player was thinking. Maia-3 itself is right about every second move (53% in our test).
- Chess.com ratings have to be converted to Lichess ratings first. The conversion is an average and can be off for a single player.

### Move labels

- Labels approximate Chess.com's and will not always match, because its exact model is not public. Over 110 real games, our accuracy averaged 90.8 against Chess.com's 83.1, with a correlation of 0.92. The app calls it "approximate accuracy".
- Stockfish runs on a time limit, so a move close to a boundary (Best or Excellent, Inaccuracy or Mistake) can get a different label on another machine. Results are cached, so a game you have analyzed keeps its labels.
- A sacrifice in an already won position is never Brilliant, as the specification says. This includes Morphy's 16.Qb8+ in the Opera game, which is labelled Great.

## License

This project is released under the [GNU Affero General Public License, version 3](LICENSE), because it uses the code of [Maia-3](https://github.com/CSSLab/maia3), which has the same license. If you let others use a changed version over a network, you have to offer them its source code.

- **Maia-3's weights** are downloaded from [Hugging Face](https://huggingface.co/UofTCSSLab/Maia3-5M) and are not part of this repository. The model card names no license of its own for them and refers to the code repository, which is under the AGPL-3.0.
- **The opening names** are from lichess-org/chess-openings (CC0).

Maia-3 is described in: Daniel Monroe, George Eilender, Philip Chalmers, Zhenwei Tang and Ashton Anderson, [Chessformer: A Unified Architecture for Chess Modeling](https://openreview.net/forum?id=2ltBRzEHyd), ICLR 2026.
