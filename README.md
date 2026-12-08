# AURA (ChessLab 1800)

A local chess training app aimed at reaching ~1800 on Chess.com. It uses real chess rules (python-chess and chess.js), runs Stockfish over UCI, trains on the Lichess puzzle database and tracks your progress. On top of that sits the **Cognitive Engine**, which measures how you decide, classifies your mistakes, picks targeted exercises, schedules spaced reviews and learns which interventions actually help you. Your results in real games are the main outcome it measures.

The whole interface is in Brazilian Portuguese. These developer docs stay in English.

> Status: every module has a working version. What is minimal, experimental or still unverified is listed in [`docs/ROADMAP.md`](docs/ROADMAP.md). Read that file before you trust any number.

| Layer | Tech |
|---|---|
| Frontend | React 18 + TypeScript, Vite, Tailwind CSS, chess.js, react-chessboard, Recharts, Zustand |
| Backend | Python 3.11+ (tested on 3.13), FastAPI, SQLAlchemy 2, Alembic, python-chess |
| Database | SQLite (`%LOCALAPPDATA%\AURA\chesslab.db` in the desktop app). Migrations run on every start. PostgreSQL via `DATABASE_URL` is untested |
| Engine | Stockfish (native binary, UCI), bundled in the desktop app |
| Puzzles | Lichess puzzle database (CC0), downloaded and imported from inside the app |

## What's new in 0.7.0

- **Aberturas starts with your openings, taken from your own games.** "Das suas partidas" lists, for each colour, the openings you played at least 3 times in your imported and analysed games, named by their first moves ("Caro-Kann", "Bird, Gambito From"), with your score and the line you play most. Each one says where your first mistake of the game falls ("Em 26 de 71 partidas o seu primeiro erro veio ainda na abertura, metade delas até o lance 9.") and opens on those positions: the move you played, the best one and a link to the game. The same position gone wrong in several games is listed once. "Treinar essas N posições" (one opening) and "Treinar todas" go through them once each as "Seus erros de partida" exercises, so they also climb the 1/3/7/21 ladder. Games against the AURA and games from a set position are left out. The repertoire you type stays below, under "Seu repertório".
- **Closing AURA in the middle of a game in Jogar is abandoning it.** The game on the board is saved after every move. If the app closes before the game ends, the next start saves it as a loss by abandonment, on the day it was played, and it counts like any lost game: it is analysed for the review, counts in that day's routine and lowers your level against the AURA (unless it was practice or you used a hint). Until the next game starts, Jogar says so, with the level before and after and a link to the game. A game closed before two moves is dropped.
- **The day's session of "Seus erros de partida" works through the backlog.** A session has a fixed size, 10 positions (6 on a light day): up to 5 new moments (3), only 2 (1) while 10 or more positions are due, and the due positions fill the rest. Those on time (due a week ago at most) alternate with the late ones, the most overdue first. Until 0.6.2 at most 5 came back per session: on the owner's data 175 positions were due, most of them 12 to 15 days late or more, and none had climbed past the ladder's second step. With no game in the last 3 days, the new moments come from older games' mistakes you never trained, the decisive ones first, instead of none.
- **The Chess.com import says when it fails, and survives a renamed account.** A month that fails no longer stops the others, and the error names the month and Chess.com's answer ("não consegui baixar 2026/11 (o Chess.com respondeu 404)"). While the import of your saved username keeps failing, Início says since when and points to the import in Partidas. A new username is tried at once instead of waiting out the hour. Chess.com shows a renamed account's old games under the new name: they are now matched by the game's link (or date, start time, result and moves, for games of 12 plies or more) instead of coming in again. So after a rename, import once the months the failing import missed: only the missing games come in. The job panel says "Terminou com problemas" instead of "Pronto" when something failed.
- The tabs on Aberturas and Diagnóstico no longer have a vertical scrollbar beside them.

## What's new in 0.6.2

- **"Seus erros de partida" explains three moves, each on its own card**: the move you played in the game, the move you tried now when it was another wrong one, and the best move. Each card has one sentence and its own short line to replay on the board (click a move, or use ← →). Until 0.6.1 the feedback explained only the game move, whatever you tried. Playing the game move again is said on the game card; another good move is named on the best card ("Seu lance, ♖c2+, também serve.").
- **A sentence for every move.** The best move: it mates, it takes the attacked piece away, it wins material, it attacks two pieces at once, it stops the opponent's threat, or it attacks a bigger piece ("f4 ataca a dama."). A wrong move: its tactic when there is one, else what it does to the score ("Depois de ♗b5, ele responde f4 e a vantagem passa para ele."); a move that keeps you clearly better is never called lost.
- **Mistakes from older analyses**: when the best line was not stored, it comes from the comparison of your answer or a short search, so the best card is never empty.
- **The move shown as the best always counts, and the game's mistake never does.** Your answer is checked by a quicker search than the game's analysis, and the two could disagree: the best move could be marked "Não foi o melhor lance". Any other move is still judged by that check.
- **Shorter lines on screen**: four half-moves, longer only to a mate, so a trade far down the line no longer looks like the best move losing the queen.
- **"Volta amanhã" at night**: the days of the 1/3/7/21 ladder were counted in UTC, so late in the evening in Brazil a missed position came back in two days instead of tomorrow.

## What's new in 0.6.1

- **A warning instead of the rule of the day.** At the end of the session, the kind of mistake you missed most is said in one line, with the count behind it ("Seus lances estão impulsivos. 3 dos 4 erros de hoje foram assim."), with nothing to accept or edit. The next day the same warning shows on Início and before every game in Jogar, with how often that kind of mistake came up in your games up to it and since. The if-then rule is gone.

## What's new in 0.6.0

- **"Seus erros de partida" starts with the day's session.** AURA picks the most valuable moments of the day's games: the mistake that decided a game, the chance the opponent gave you and you missed, a kind of mistake that came up in two games. At most two come from one game, they are mixed across games, and they are interleaved with the positions due again. 5 new moments and up to 5 returns (3 and 3 on a light day), about 10 minutes. You find the move first; the answer comes straight after, with the moment's kind ("Erro decisivo", "Chance perdida") only then. A wrong answer replays your game move and the reply that punishes it on the board, says why in one sentence (a mate, a piece left loose, a fork, a pin) and shows the best line; a fast decision on a move that decided the game gets a line of its own ("Você pensou 3 s no lance que decidiu a partida"). Each position comes back after 1, 3, 7 and 21 days while you solve it, tomorrow when you miss it, and leaves the queue after three correct answers at 21 days. After the session the mode goes on with older mistakes. The routine step keeps its name and counts the session.
- **Rule of the day.** At the end of the session, the kind of mistake you missed most becomes an if-then rule ("Se ele acabou de mexer, eu pergunto o que esse lance ameaça."), to accept as is, edit or skip. The next day it shows on Início and before every game in Jogar, with how often that kind of mistake came up in your games before and since.
- **Your games arrive on their own.** With your Chess.com username saved, AURA fetches your new games when it opens (at most once an hour; Configurações → "Buscar minhas partidas do Chess.com ao abrir"). Every game gets a quick analysis first (depth 12, seconds) so the session can use it, and the deep one (depth 18) after. "Atualizar agora" no longer waits for the analysis: it pauses it, and the next start goes on where it stopped.
- **Game review.** A graph of your chance of winning, with the moments marked and the seconds you spent on each move underneath; click it to go to that move. Accuracy by phase. "Próximo momento" jumps between the moments of the game. Inaccuracies are folded under "mostrar N imprecisões". A lost game first asks "Onde você acha que perdeu?" (one click on the move list, or skip) before showing the engine's marks, and keeps count of how often you were right.
- **Diagnóstico → Retenção:** how often the positions that come back are solved after 3 and after 7 days, the days with a session this week and how long one takes.

## What's new in 0.5.2

- **One honest judgement.** The game review, Jogar and the coach's "Explicar" now judge a move the same way, with Lichess' real thresholds: losing 5, 10 or 15 points of win chance is an inaccuracy, a mistake or a blunder (before it took 10, 20 and 30, so many inaccuracies passed as good moves). The move you played is searched from the same position as the best one, and a single-line search runs before the three candidate lines, so a short forced mate the old search could miss is found. Reviews analyse at depth 18 (was 12), so imports and re-analysis take longer, and Jogar judges each move at depth 16 with the game's moves behind it. The game accuracy is computed like Lichess'.
- **!! and !.** A brilliant move (!!) is a sacrifice that is also Stockfish's best move; a "lance único" (!) is the only move that holds, every other one losing 10 points of win chance or more. They show in the move list and on the board, and each review has "Seus melhores lances": how many of your moves were exactly Stockfish's, and your !! and ! with their positions.
- **Jogar notices the best move.** When you play Stockfish's move, a note beside the board says so with a small bell: two bells for a lance único, three for a brilliant one. "Aviso de melhor lance" switches it off.
- **Re-analysing old games.** Games analysed before 0.5.2 are marked, and the games list ("Reanalisar as N") and each review ("Reanalisar") analyse them again with the new criteria. Re-analysis no longer fails on a game whose mistakes became training exercises: those mistakes keep their place in your training history, and one the new criteria no longer count is hidden everywhere instead of deleted.
- Move numbers are right in games that start from a position.

## What's new in 0.5.1

- **Jogar: look back at the moves already played**, view only. ← → (and Home / End), the buttons under the board and a click in the move list show earlier positions. The game goes on underneath: the computer still answers, your clock still runs, nothing is undone, and the pieces move only in the live position. A line under the board says what you are looking at and whose turn it is, and "Voltar ao lance atual" (or End) brings you back. While you look back, the evaluation bar and the hint stay off. There is still no takeback.

## What's new in 0.5.0

- **"Atualizar agora"**: the new-version notice (and Configurações → Sobre e atualizações) updates AURA in place. After a one-line confirmation ("O AURA vai fechar, atualizar e abrir de novo; seus dados ficam") it downloads the new version's file for your system from the GitHub Release, with progress and a way to cancel, and checks it against the release's `SHA256SUMS`: a file that does not match is deleted and never run. Then AURA closes, and a small helper waits for it to exit, installs the new version in the same folder (Windows: the installer, silently; Linux: the app folder is swapped for the new one) and opens AURA again. Your data folder is not touched. If an update does not happen, the next start says why. "Baixar" stays as the manual way, and is the only one when AURA runs from source or from the portable zip. 0.4.0 has no button, so 0.5.0 has to be installed by hand once.
- **"Baixar" on Linux** points at the Linux tarball; it offered the Windows installer.
- **Animações** (Configurações → Aparência): "Seguir o sistema" (the default), "Sempre" or "Nunca". With Windows' "Efeitos de animação" off, or the Linux equivalent, the window reports `prefers-reduced-motion`, and AURA dropped every animation and transition, the pieces sliding included, so "Velocidade das peças" did nothing. "Sempre" turns them back on in AURA only. In the reduced mode an animation runs once, so a spinner stands still instead of flickering.
- **Evaluation bar**: right way round with Black at the bottom (it drew Black's advantage on White's side), and its number is readable again. On the analysis board, in the puzzle analysis and in Jogar when you play Black.
- **Installer**: a silent install, the one "Atualizar agora" runs, leaves the desktop shortcut as you left it instead of creating it again.
- **Today's routine** replaces the "Plano do dia" (about 3 h of blocks ticked by hand). Início opens with a short list of concrete steps, in order, that the app counts by itself: up to 5 positions from your own game mistakes (the newest first), 15 puzzles of the training loop, spaced review when something is due, endgame puzzles or your repertoire on alternate days, and 3 games against AURA at the end. A step that cannot be done that day is left out; the steps of a day are fixed when it is first planned, and a light day (offered when fatigue shows) shortens them and leaves 1 game. When a step is done, the training screen says so and links to the next one. The mistakes of today's games come back as the first step tomorrow. About 70 minutes a day.
- **Jogar**: a game against the computer at a level that follows you. Eleven levels from 400 to 2500 (Iniciante to Grande mestre) play weaker by searching less deep, picking among Stockfish's top moves with some randomness and, at the bottom, now and then a random move. The automatic level is your rating against AURA (Glicko-1, from the games you play without help), so each game is about even. Stockfish judges every move you make on the spot: a mistake or a *capivarada* turns the whole screen red for about a second, with just the word on it. It does not stop the game, explain anything or offer a way back: there is no takeback, and the better move is shown only when the game is over (a red frame, "Só a borda", and "Desligado" are options). After a blunder the computer always plays the punishing move, at any level, unless you switch that off. Start from the initial position, 14 openings, your repertoire, the textbook endgames, the position before one of your own mistakes or a FEN; optional clock (only yours runs), hints (first the piece, then the move), draw offers and an evaluation bar. Finished games go to Partidas and are analysed like any other. "Jogar daqui" on the game review and on the analysis board starts a game from the position on screen.
- **Review and analysis boards**: the board stays in view while the explanation scrolls; more arrows (best move, your move, the opponent's threat and the reply that punishes your move, Stockfish's 2nd and 3rd moves), each one switchable; right-click marks squares red and draws arrows that stay; "Próxima partida" and "Anterior" go through your analysed games.
- **Linux**: pieces can be dragged with the mouse again (the Qt window reports touch support, which switched the board to its touch-only backend).
- **Move list**: it scrolls itself to the current move without moving the page (on a phone the page used to jump down to the list at every move).
- **Drawn arrows stay**: arrows drawn with the right mouse button no longer vanish when the engine updates its own (the board library wiped them whenever its arrows changed; the screen's arrows are now drawn separately). Exercises that hold the pieces on purpose (candidate moves, blind calculation, think first) say so under the board instead of the pieces just not moving.
- **Training fix**: answering or asking for the solution before the opponent's move had finished playing sent a negative time, which the server refused ("tempo deve ser no mínimo 0") and left the puzzle stuck.

## What's new in 0.4.0

- **New interface**: minimalist, light and dark themes (follows the system until you choose), the board as the main element, works on desktop and phone. A welcome tour, a one-line purpose on every screen, a "?" next to every metric and chart, empty states that say what to do next, and an in-app guide ("Como treinar com o AURA").
- **Everything in Portuguese**: interface, API error messages, tactical themes, Error DNA, the installer. Chess terms in Portuguese (garfo, cravada, espeto…), with figurine notation by default.
- **"Explicar" coach**, after each puzzle and on each mistake in your games: the idea of the best move, the opponent's threat, the tactical theme, why your move was worse, and the main line commented move by move, always built from Stockfish facts. **Optional AI** (Ollama on your PC, or your own Anthropic/OpenAI-compatible key) only rewrites those facts: its answer is checked and discarded if it mentions a move outside the facts, any evaluation number, or calls a move "best" that Stockfish didn't put first. The source (rules or AI) is always shown. The key stays on your PC (DPAPI on Windows) and the app works 100% without AI.
- **Automatic database migrations** (Alembic) on every start, with a backup first. Databases created by 0.3.0 (which had no migrations) are recognised, checked and upgraded with their progress intact.
- **New-version notice** from GitHub Releases, silent when offline.
- **Chess.com import by username** (public API) with background analysis and a progress line. Your real rating comes from the game headers, by time control.
- **Faster puzzles**: picking a puzzle takes about 1 ms instead of 0.7–1.25 s on a 3-million-puzzle database.
- **Training session survives navigation**: analysing a position and coming back keeps your puzzle and your streak. Board sounds and chess.com-style moves (click or drag, legal-move dots, promotion picker).
- **Security**: the local server refuses other hosts (DNS rebinding) and cross-site writes; path traversal in static files fixed.
- **Download fix**: the puzzle download resumes after a drop and no longer fails with `WinError 5` when antivirus software holds the file for a moment (details in `docs/ROADMAP.md`).

## AURA desktop app (Windows + Linux)

AURA is packaged as a normal desktop program: double-click it, a window opens, and Stockfish ships inside. Your data is kept in `%LOCALAPPDATA%\AURA` on Windows and `~/.local/share/aura` on Linux. On first start a short tour walks you through downloading the puzzles, importing your games and starting the training loop.

| | Build it yourself | Or let GitHub build it |
|---|---|---|
| Windows | `powershell -ExecutionPolicy Bypass -File desktop\build_windows.ps1` creates **`desktop\dist\AURA-Setup-<version>.exe`** (installer) and a portable zip. The version comes from `backend/app/version.py` | Actions → **desktop** → Run workflow → download `AURA-Windows` |
| Linux | `bash desktop/build_linux.sh` creates `desktop/dist/AURA/AURA`, a menu entry "AURA" and an `aura` command | Same workflow → `AURA-Linux` |

**Updating:** from 0.5.0 on, click **Atualizar agora** in the new-version notice (or in Configurações → Sobre e atualizações): AURA downloads the new version, checks it against the release's `SHA256SUMS`, closes, installs it in the same folder and opens again. On Linux it swaps the app folder (`~/.local/opt/aura`, or wherever you unpacked the tarball, if you can write there). The helper's log is `update.log` in the data folder's `update` folder. By hand: run the new `AURA-Setup-<version>.exe` over the old one (close AURA first; the installer asks). If you built AURA from this repository, one command pulls the new code, builds it and swaps the installed app:

| | From the project folder |
|---|---|
| Windows | `powershell -ExecutionPolicy Bypass -File desktop\update_windows.ps1` builds the installer (or reuses one already built for this code), closes AURA and installs the new version over the old one in the same folder (the installer replaces the program's `_internal` folder entirely and never touches your data), then opens it. `-DryRun` only shows what it would do, `-Rebuild` forces a new build, `-NoStart` leaves AURA closed. |
| Linux | `bash desktop/update_linux.sh` builds the app, replaces `~/.local/opt/aura` only if the build succeeded and restarts AURA. `DRY_RUN=1` and `NO_START=1` work as on Windows. |

Either way your data lives in another folder and is migrated automatically on the next start; a copy of the database is saved first in the data folder's `backups` (the 5 newest are kept).

**Uninstalling** removes only AURA's own files, never the whole folder it was installed in. It asks whether to delete your training data too (default: keep).

**Sharing with friends:** send them `AURA-Setup-<version>.exe`. No admin rights are needed, and it can be removed from "Apps & features". Because the app isn't code-signed, Windows SmartScreen shows a warning: they click *Mais informações → Executar assim mesmo*. AURA is GPL-3.0 (see `LICENSE`), so share the source link along with it.

You need Python 3.11+ and Node 18+ for the build only, not to run the app. The window uses Edge WebView2 on Windows (built into Windows 10/11) and Qt WebEngine on Linux. On Ubuntu/Debian, if the window doesn't open, install `sudo apt install libxcb-cursor0`. If the window still fails, AURA opens in your browser instead. For development without packaging, run `python desktop/aura.py`.

**Publishing a version** (for the update notice): bump `backend/app/version.py` and `frontend/package.json`, commit, then push a tag `vX.Y.Z`. Every push to `main` runs the tests on Windows and Linux; the tag also builds both platforms and publishes a GitHub Release with `AURA-Setup-X.Y.Z.exe`, `AURA-linux-x64.tar.gz`, the portable zip and `SHA256SUMS` (the release job refuses a tag that does not match `version.py`). Installed apps see it at their next start, and "Atualizar agora" checks each download against `SHA256SUMS`. The repository must be public (or set `AURA_UPDATE_REPO` to a public one).

## Quick start for development: Windows (PowerShell)

You need **Python 3.11+**, **Node.js 18+**, **Git**, and **Stockfish** for Windows from <https://stockfishchess.org/download/>.

```powershell
git clone https://github.com/vazwinz/chesslab-1800.git
cd chesslab-1800
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
setx STOCKFISH_PATH "C:\Tools\stockfish\stockfish-windows-x86-64-avx2.exe"   # then open a NEW PowerShell window
powershell -ExecutionPolicy Bypass -File scripts\run.ps1                        # http://127.0.0.1:8000
```

Download the puzzles from **Configurações → Puzzles** in the app (about 300 MB; the import takes roughly 15 minutes: about 6,700 puzzles per second were measured on the development machine). From the command line instead:

```powershell
curl.exe -L -o lichess_db_puzzle.csv.zst https://database.lichess.org/lichess_db_puzzle.csv.zst
backend\.venv\Scripts\python.exe backend\scripts\import_puzzles.py lichess_db_puzzle.csv.zst
backend\.venv\Scripts\python.exe backend\scripts\verify_install.py
```

`verify_install.py` checks that Stockfish answers a known mate-in-1, that the database came from a real import (not the test fixture), that a sample of puzzles replays legally, and that Stockfish agrees with a sample of solutions. Re-running the import on a newer dump updates existing puzzles and adds new ones.

For frontend development, `scripts\run.ps1 -Dev` also starts Vite with hot reload on http://localhost:5173.

## Quick start for development: Linux / macOS

```bash
sudo apt install stockfish            # or brew install stockfish, or set STOCKFISH_PATH
bash scripts/setup.sh
bash scripts/run.sh                   # http://127.0.0.1:8000, then Configurações → Puzzles
```

## Using it

The in-app guide (**Como treinar**) is the user manual. In short:

1. **Configurações → Puzzles**: download the Lichess puzzles once.
2. **Partidas**: import your Chess.com games by username (or paste a PGN). Stockfish analyses them in the background and labels each inaccuracy, mistake and *capivarada* (blunder) with an Error DNA category. These games are the main outcome measure, and their headers give your real rating.
3. **Every day, Início → Rotina de hoje**: follow the button. The routine strings the training loop, your own mistakes, review and endgames or openings together and ends with 3 games against AURA. The loop itself measures (20 mixed puzzles), diagnoses your top recurring error, practises 30 exercises built for it, reassesses, and records whether the error became rarer (in your games when there are enough).
4. **Diagnóstico**: the loop, Error DNA, retention, fatigue, pressure, skill profile, prediction (with intervals), what has worked for you, and the science page (validated principles vs experimental features).
5. **Jogar**: play the computer at your level, the routine's last step. Your mistakes turn the screen red on the spot, and every game is analysed like an imported one.
6. Other screens: **Análise** (free board with Stockfish and the coach), **Aberturas** (repertoire drills), **Finais** (textbook endgames against Stockfish), **Rotina do dia** (today's routine, the light day and the calendar of days trained).

## Tests

```bash
cd backend && .venv/bin/python -m pytest -q          # Windows: .venv\Scripts\python.exe -m pytest -q
cd frontend && npx tsc -b                             # type check
```

277 backend tests cover legality, the importer (streaming, validation, incremental updates, the multi-frame file Lichess publishes, resumable download), engine communication (real Stockfish), migrations (a real 0.3.0 database, rollback on failure, a corrupted file, models vs migrations), the desktop launcher (data folder, default and `CHESSLAB_DATA_DIR`; the WebView2 zoom keys; the error dialog), local-only security, the coach (board facts, AI answer validation), Chess.com import (a month that fails, a renamed account, the status Início shows), the update check and "Atualizar agora" (which file fits each system, the SHA-256 check, the helpers' command lines, the Windows helper against a throwaway install folder with dummy programs compiled for the test, the Linux helper against a copy of `sleep`, the whole job through the API with a local stand-in release), playing against the computer (levels, the move judge, the level that follows you, saved games, a game left open when the app closes), the move judgement (Lichess' thresholds and forced mates, !! and !, accuracy, the played move scored from the same root as the best), re-analysis (old criteria flagged, mistakes that became exercises kept or retired), the day's session of "Seus erros de partida" (the kinds of moment, the choice and order, the 1/3/7/21 ladder, the session's size and the order of the positions due, older games when there is no new one, a session rebuilt until you start it, the feedback's three cards and their sentences), the warning of the day, your openings from your games (names, the line you play, the first mistake, training those positions), the quick-then-deep analysis queue and the automatic Chess.com import, today's routine (which steps, counting, the light day, days planned by 0.4.0), persistence across restarts, the API, and every Cognitive Engine module including a full closed-loop cycle. Tests that need Stockfish are skipped when it is missing.

Browser tests (Playwright): start the server with puzzles imported, then `node frontend/e2e/smoke.mjs http://127.0.0.1:8000 <dir>` (light and dark desktop, explanation, analysis and back, every Diagnóstico tab, every screen, phone layout) and `node frontend/e2e/first_run.mjs <url> <dir>` on an empty database (tour and empty states). Both save screenshots.

**Test data:** `backend/tests/fixtures/TEST_ONLY_*` holds puzzles and games that Stockfish generated in the Lichess CSV format, plus a database written by the real 0.3.0 code. It is **not Lichess data** and is only used by tests. The import script refuses to load it.

## Documentation

- [`docs/COGNITIVE_ENGINE.md`](docs/COGNITIVE_ENGINE.md): design, exact rules and thresholds, data model, closed loop
- [`docs/CONFIGURATION.md`](docs/CONFIGURATION.md): environment variables, the coach AI, where data is kept
- [`docs/LICENSING.md`](docs/LICENSING.md): Stockfish, Lichess, python-chess and font attribution, licence obligations
- [`docs/ROADMAP.md`](docs/ROADMAP.md): what is verified, what is not, what is minimal

## Architecture

```
backend/app/
  main.py                          app, local-only middleware, PT-BR error handlers, SPA serving
  config.py, db.py, models.py      settings, engine/session, SQLAlchemy models
  migrate.py, migrations/          Alembic migrations run on start (0.3.0 baseline, backups, one transaction)
  security.py, i18n.py, version.py
  services/   engine.py            Stockfish UCI (one instance per role: train / analysis / background / play)
              importer.py          streaming .csv.zst Lichess importer; import_jobs.py: resumable download
              puzzles.py           indexed selection by equality probes, recent-repeat avoidance, move checking
              trainer.py           exercise orchestration + attempt finalisation (rating, DNA, retention, loop)
              coach.py, tactics.py rule-based "Explicar" from Stockfish facts; coach_ai.py: optional AI + validation
              chesscom.py, game_jobs.py, games.py   Chess.com API import, background analysis queue
              secrets.py, updates.py, prefs.py      API key storage, update check, preferences
              updater.py, update_helpers/          "Atualizar agora": download, SHA-256 check, the detached helper (PowerShell / sh)
              play.py              Jogar: levels, the computer's move, the move judge, your level against it
              routine.py           today's routine: the steps, counted from attempts, drills and games
              rating.py, adaptive.py, openings.py, endgames.py, dashboard.py, explain.py
  cognitive/  profiling.py  error_dna.py  retention.py  interventions.py  loop.py
              attention.py  pressure.py   prediction.py principles.py     stats.py
  routers/    core.py  cognitive.py (/api/cognitive/*)  extras.py (app, prefs, coach, updates)  play.py (/api/play/*)
frontend/src/
  main.tsx                         router (pages load on first visit)
  components/                      Shell, Board, AnalysisBoard, Explain, Tour, Help, RoutinePanel, BlunderAlarm, ArrowToggles, charts, ui
  lib/                             api, prefs (theme), meta (PT names), sound, arrows, routine, trainStore and playStore (session), help texts
  pages/                           Home, Train, Play, Games, Analysis, Openings, Endgames, Routine, Diagnosis, Guide, Settings
desktop/                           launcher (aura.py), PyInstaller spec, NSIS installer, build scripts
```

The Cognitive Engine is an extension module. It reads the same `attempts`, `games` and `game_mistakes` tables the base system writes, and keeps its own state in `concept_memory`, `loop_cycles`, `intervention_assignments` and `intervention_stats`.
