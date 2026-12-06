# Roundtable

Roundtable helps a group choose a board game using each member’s individual ratings. Players create profiles, rate games they have played, join a shared game night, and mark themselves ready. When everyone is present, the host generates a ranked list of games the group can play.

This is a working local web application with a Python backend and persistent data. It has not been deployed to a cloud service.

## Paper, presentation, and calculation guides

The repository includes the final coursework materials for Nirajan KC and Sadiksha Pradhan:

- [APA paper (PDF)](<docs/paper/Roundtable APA Paper.pdf>) and [editable Word document](<docs/paper/Roundtable APA Paper.docx>).
- [Simple presentation (PowerPoint)](<docs/presentation/Roundtable Simple Presentation.pptx>) and [PDF slides](<docs/presentation/Roundtable Simple Presentation.pdf>).
- [Technical presentation guide](<docs/study-guide/Roundtable Technical Presentation Guide.pdf>).
- [Step-by-step calculation guide](<docs/study-guide/Roundtable Step-by-Step Calculations.pdf>).
- [Reproducible calculations, synthetic data, and figures](docs/academic-evidence/CALCULATIONS.md).

The presentation and calculation guide use Nirajan, Sadiksha, Tim, and Jim for the fictional example. The reproducible generator uses Alex, Maya, Sam, and Lee in the same order; their ratings and calculations are identical. Synthetic results illustrate how the algorithm works and do not establish real-world accuracy.

Personal accounts, ratings, game rooms, passwords, and local database backups are excluded from Git. A fresh clone creates an empty normal database; the separate classroom demo can generate its fictional sample profiles.

## College demonstration, calculations, and graphs

The project has a working user-based collaborative-filtering engine, with saved numerical explanations. Open **Model lab** to see the paper’s constructed rating matrix, Pearson similarities, **4.282499/5** prediction, group ranking, and three scenarios. This read-only lab never inserts demo ratings into personal accounts.

For a complete four-player demonstration, run `python classroom_demo.py` or double-click `Start Classroom Demo.command`. It opens a separate fictional database at `http://127.0.0.1:8767/`. Sign in as **alex_demo** with password **classroom-demo-2026**; game-night code **CLASS4**. The normal database and login are separate. Existing demo edits are preserved.

Use **Show calculation** under a recommended game for the actual saved arithmetic. A profile needs at least two suitable other players; a two-profile database cannot produce a collaborative estimate under this rule. Three ratings unlock readiness but do not guarantee sufficient overlap.

```bash
python explain_scores.py
python -m pip install -r requirements-analysis.txt
python analyze_demo.py --output-dir academic-evidence
```

The export includes five PNG/SVG graph pairs, raw CSV/JSON evidence, and a calculation walkthrough. Simulation results are explicitly synthetic. For genuine data, `evaluate.py --include-predictions` exports per-case errors and coverage without pretending unsupported cases were predicted.

See [CLASSROOM_GUIDE.md](CLASSROOM_GUIDE.md) for the presentation steps and [QA_REPORT.md](QA_REPORT.md) for findings, fixes, and validation. November 21 QA: **72 automated tests passed**, plus complete browser flow and responsive checks.

## Requirements

- Python 3.11 or newer with `venv` and `pip`.
- A modern browser.
- Internet access for the initial dependency installation. The application itself does not require an external API or API key.

## Run locally

On macOS, you can double-click `Start Roundtable.command`. It finds Python 3.11+, creates a local virtual environment, installs dependencies if needed, and starts the server. Manual commands follow.

Open a terminal in this project’s `roundtable` directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8765
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). Keep the terminal running while using the application. Press `Ctrl+C` to stop it. On later starts, activate the virtual environment and run the same Uvicorn command; reinstall dependencies only when they change.

The default server accepts connections from this computer only. If port 8765 is already in use, choose another port in the command and browser URL.

## Try a complete game night

1. Create a profile with a username, display name, password, and profile color.
2. Rate at least three games you have actually played. Ratings use a 1–5 scale. Unrated games remain unknown; they are not treated as dislikes.
3. Create a game night. Set the total number of seats, including the host, and the available time. Optionally limit recommendations to games the group has available or exclude games any member explicitly rated 1 or 2.
4. Share the six-character join code with the other players.
5. Each player signs in to their own profile, joins the game night, and marks themselves ready.
6. When the expected number of players has joined and everyone is ready, the host generates recommendations. This locks membership and saves a shared result snapshot.
7. Review the individual scores and unknowns behind each recommendation. The host can select a game for the group.

Use separate browsers, browser profiles, or private browsing sessions to test different accounts on one computer. Ordinary tabs in the same browser profile share a login cookie. All clients must connect to the **same running server** to share profiles and game nights.

The host can reopen a game night to change members or settings. Reopening clears readiness and marks the previous result stale. Rating and profile changes also mark existing results stale. The host must refresh recommendations before selecting from an outdated result. If a member removes ratings and falls below three, they must add enough genuine ratings before the group can generate again.

## Join from separate devices

For a local demonstration on a trusted private network, stop the server and restart with:

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 8765
```

Other devices on that network can open `http://YOUR-COMPUTER-LAN-IP:8765`, using the host computer’s local network address. `0.0.0.0` is a listening address, not the address to type into a browser. `localhost` and `127.0.0.1` on a friend’s device refer to that device, not the host computer. A firewall may need to allow the local connection.

**The local demonstration uses unencrypted HTTP. Use a trusted network and passwords created only for this prototype. Do not forward this port to the public internet.** A public deployment needs an HTTPS reverse proxy, the secure-cookie setting below, appropriate proxy/host configuration, operational monitoring, and a deployment security review. The included authentication rate limiter runs in one process; it is not a distributed abuse-prevention system.

```bash
export ROUNDTABLE_COOKIE_SECURE=1
```

Enable that setting only when clients access the app through HTTPS. A secure cookie will not work over ordinary HTTP on other devices. Origin checks compare browser origins with the URL visible to the application, so an HTTPS reverse proxy must pass the correct trusted scheme and host.

## Recommendation behavior

The model first uses a player’s explicit rating for a game. For an unrated game, it attempts user-based collaborative filtering using other players’ genuine ratings:

- A neighbor needs at least three games rated in common with the player.
- Similarity is positive Pearson correlation, reduced when overlap is small.
- A prediction needs at least two qualifying neighbors who rated the candidate game; at most twenty neighbors are used.
- Estimates use mean-centered ratings and stay within the 1–5 rating scale.
- Without enough evidence, the player’s score stays **unknown**.

Eligible games must support the group’s player count and fit the time limit. The time filter uses the catalog’s maximum estimated play time. Optional available-game and explicit-dislike filters are applied before ranking.

The default group ranking is:

1. Most members with an explicit or supported estimated score of at least 4/5.
2. Fewest members with an explicit rating of 1 or 2.
3. Greatest number of members with a supported score.
4. Highest mean score among those members.
5. Stable game ID as a final tie-breaker.

Known favorites remain eligible. Unknown members are never counted as fans. Scores are predicted **ratings**, not calibrated probabilities or guarantees that someone will enjoy a game. A small group may have no usable collaborative predictions, especially when ratings do not overlap or everyone gives the same rating. In that case the application still shows supported individual ratings and clearly identifies missing evidence.

There are no seeded user profiles or fabricated community ratings. The catalog contains games, not a pre-trained preference dataset. Recommendation quality must be evaluated on genuine held-out ratings and real group feedback; a working demonstration does not establish accuracy.

See [PROJECT_REPORT.md](PROJECT_REPORT.md) for the academic framing, model description, and evaluation plan. The offline evaluator is [evaluate.py](evaluate.py); use its `--help` output for its supported input and command options.

## Accounts, privacy, and shared data

- Each account has its own username, password, display name, color, and ratings.
- Passwords are stored as salted PBKDF2-HMAC-SHA256 hashes with 600,000 iterations.
- Sessions use random tokens; only their hashes are stored in SQLite. Cookies are HttpOnly, SameSite=Lax, and expire after seven days.
- Mutating browser requests must come from the app’s origin and use JSON. Routes enforce membership and host permissions on the server.
- The host manages the group’s settings, generates results, selects a game, reopens the group, and deletes the group.
- Group members can see one another’s display names, readiness, rating counts, per-candidate scores, and aggregate score calculations in recommendation snapshots. Calculation traces include the member mean and summed neighbor contributions, without neighbor identities or private histories. A member’s complete personal rating history is not exposed as a separate group API.
- Join codes let other signed-in users join an open game night until its seats are filled. Share codes only with intended participants.
- This version does not include email verification, password recovery, account deletion, or an administrator interface.

## Storage and backups

The default database is `data/roundtable.sqlite3` within the project. It stores accounts, password hashes, sessions, ratings, groups, memberships, and recommendation snapshots. SQLite may also create adjacent WAL and shared-memory files while the application runs. The entire `data/` directory is ignored by Git.

To use another database location, set an absolute path before starting the server:

```bash
export ROUNDTABLE_DB="/absolute/path/to/roundtable.sqlite3"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8765
```

For the default database, this creates a consistent backup using SQLite’s backup API:

```bash
python - <<'PY'
from pathlib import Path
import sqlite3

source_path = Path("data/roundtable.sqlite3").resolve()
backup_path = Path("data/backups/roundtable-backup.sqlite3")
backup_path.parent.mkdir(parents=True, exist_ok=True)
if backup_path.exists():
    raise SystemExit("Backup already exists. Choose a new backup filename.")
with sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True) as source:
    with sqlite3.connect(backup_path) as destination:
        source.backup(destination)
print(f"Backup created: {backup_path}")
PY
```

Change `source_path` if using `ROUNDTABLE_DB`. Keep backups private: they contain account and session data. Do not copy only the main `.sqlite3` file while the server is writing; use the backup API or stop the server before copying the complete database files.

**Deleting the database permanently removes all accounts, ratings, game nights, and saved results.** Back it up first and stop the server before resetting data. Deleting a game night through the application removes that group but preserves its members’ accounts and ratings.

## Tests

With the virtual environment activated:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Tests use temporary databases and synthetic fixtures. They cover recommendation behavior, access control, persistence, strict rating validation, readiness, snapshot invalidation, and concurrent joining. Synthetic fixtures verify code behavior; they are not evidence of real-world recommendation quality.

## Project layout

```text
app/main.py             FastAPI routes, authentication, and SQLite persistence
app/recommender.py      Collaborative filtering and group ranking
app/games.json          Curated game catalog
app/static/            Browser interface, styles, and assets
tests/                  Automated tests
evaluate.py             Offline recommendation evaluator
PROJECT_REPORT.md       Academic project report
CATALOG_SOURCES.md      Publisher sources and catalog notes
data/                   Local runtime data, excluded from source control
```

Game metadata and edition details are documented in [CATALOG_SOURCES.md](CATALOG_SOURCES.md). Check those sources when expanding the catalog. Changing candidate games or recommendation behavior also requires updating the appropriate catalog or model version so previous snapshots can be recognized as outdated.

## Verification

See [VERIFICATION.md](VERIFICATION.md) for the automated and browser checks. The source archive excludes databases and fictional QA fixtures.

## See the scoring calculation

Run `python explain_scores.py` to print a complete fictional example using the actual recommendation function. It shows Pearson overlap weights, a missing-rating prediction, and group ranking. It does not read or change your database. See `scoring-example.txt` for the captured output.
