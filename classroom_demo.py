"""Run a separate, clearly fictional classroom demonstration.

Run: python classroom_demo.py
The default database is data/classroom-demo.sqlite3, never the normal database.
Only an empty database can be seeded. A marked demo is preserved on later runs.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_DATABASE = PROJECT_DIR / "data" / "classroom-demo.sqlite3"
PRODUCTION_DATABASE = PROJECT_DIR / "data" / "roundtable.sqlite3"
DEMO_MARKER = "classroom_demo_fixture_version"
DEMO_VERSION = 1
DEMO_GROUP_CODE = "CLASS4"
DEMO_PASSWORD = "classroom-demo-2026"
DEMO_COOKIE_NAME = "rt_classroom_session"
APP_TABLES = {"users", "sessions", "ratings", "game_groups", "memberships", "metadata"}
GAME_IDS = ["catan", "codenames", "ticket-to-ride", "azul", "dixit"]
PROFILES = [
    ("alex_demo", "Alex (demo)", "#D87252", [1, 3, 3, 5, None]),
    ("maya_demo", "Maya (demo)", "#47685B", [1, 4, 3, 4, 5]),
    ("sam_demo", "Sam (demo)", "#6E6AA5", [2, 4, 4, 5, 5]),
    ("lee_demo", "Lee (demo)", "#4C7D92", [5, 3, 3, 1, 1]),
]


def _check_path(database: Path) -> Path:
    database = database.expanduser().resolve()
    protected = [PRODUCTION_DATABASE.resolve()]
    if os.environ.get("ROUNDTABLE_DB"):
        protected.append(Path(os.environ["ROUNDTABLE_DB"]).expanduser().resolve())
    for production in protected:
        if database == production or (
            database.exists() and production.exists() and database.samefile(production)
        ):
            raise ValueError("Refusing to use the normal Roundtable database for a classroom demo.")
    if database.exists() and not database.is_file():
        raise ValueError("The classroom database path must be a file.")
    return database


def _database_kind(db: sqlite3.Connection) -> str:
    tables = {row[0] for row in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    )}
    if not tables:
        return "empty"
    if tables != APP_TABLES:
        raise ValueError("Refusing an unrecognized database. Choose a new classroom demo file.")
    marker = db.execute("SELECT value FROM metadata WHERE key=?", (DEMO_MARKER,)).fetchone()
    if marker:
        if marker[0] != DEMO_VERSION:
            raise ValueError("This demo database uses a different fixture version; it will not be reset.")
        return "demo"
    if any(db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone() for table in APP_TABLES - {"metadata"}):
        raise ValueError("Refusing to seed an existing non-demo database. No saved data was changed.")
    metadata = dict(db.execute("SELECT key,value FROM metadata"))
    if metadata not in ({}, {"revision": 0}):
        raise ValueError("Refusing an unmarked database with existing metadata.")
    return "empty"


@contextmanager
def _demo_database_environment(database: Path):
    """Keep app.main's import-time app initialization away from normal data."""
    previous = os.environ.get("ROUNDTABLE_DB")
    os.environ["ROUNDTABLE_DB"] = str(database)
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("ROUNDTABLE_DB", None)
        else:
            os.environ["ROUNDTABLE_DB"] = previous


def prepare_demo(database: Path | str = DEFAULT_DATABASE) -> dict:
    """Seed once, transactionally; preserve a marked demo on all later runs."""
    database = _check_path(Path(database))
    if database.exists() and database.stat().st_size:
        # Inspect existing files read-only before app initialization can write schema.
        try:
            with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
                _database_kind(db)
        except sqlite3.DatabaseError as error:
            raise ValueError("Refusing a file that is not a recognized Roundtable database.") from error
    database.parent.mkdir(parents=True, exist_ok=True)
    with _demo_database_environment(database):
        from app.main import create_app, hash_password, now_iso
        create_app(database, cookie_name=DEMO_COOKIE_NAME)
    with sqlite3.connect(database, timeout=15, isolation_level=None) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        try:
            if _database_kind(db) == "demo":
                group = db.execute("SELECT code FROM game_groups WHERE code=?", (DEMO_GROUP_CODE,)).fetchone()
                db.commit()
                return {"database": str(database), "seeded": False, "group_code": group[0] if group else None}
            catalog = json.loads((PROJECT_DIR / "app" / "games.json").read_text(encoding="utf-8"))
            games = {game["id"]: game for game in catalog}
            if any(game_id not in games for game_id in GAME_IDS):
                raise ValueError("The classroom fixture needs its five catalog games; no seed was written.")
            if any(not games[g]["min_players"] <= 4 <= games[g]["max_players"] or games[g]["max_minutes"] > 90 for g in GAME_IDS[1:]):
                raise ValueError("Classroom candidate games no longer fit four players and 90 minutes.")
            user_ids = []
            for username, name, color, values in PROFILES:
                user_id = uuid.uuid5(uuid.NAMESPACE_URL, "roundtable-classroom/" + username).hex
                user_ids.append(user_id)
                db.execute(
                    "INSERT INTO users(id,username,display_name,password_hash,color,ratings_version,created_at) VALUES(?,?,?,?,?,1,?)",
                    (user_id, username, name, hash_password(DEMO_PASSWORD), color, now_iso()),
                )
                db.executemany(
                    "INSERT INTO ratings(user_id,game_id,rating) VALUES(?,?,?)",
                    [(user_id, game_id, rating) for game_id, rating in zip(GAME_IDS, values) if rating is not None],
                )
            created = now_iso()
            db.execute(
                "INSERT INTO game_groups(code,name,host_id,expected_members,max_minutes,owned_only,available_game_ids,created_at,updated_at) VALUES(?,?,?,4,90,1,?,?,?)",
                (DEMO_GROUP_CODE, "Classroom demo · fictional ratings", user_ids[0], json.dumps(GAME_IDS[1:]), created, created),
            )
            for index, user_id in enumerate(user_ids):
                db.execute(
                    "INSERT INTO memberships(group_code,user_id,ready,joined_at) VALUES(?,?,?,?)",
                    (DEMO_GROUP_CODE, user_id, int(index != 0), now_iso()),
                )
            db.execute("UPDATE metadata SET value=value+1 WHERE key='revision'")
            db.execute("INSERT INTO metadata(key,value) VALUES(?,?)", (DEMO_MARKER, DEMO_VERSION))
            db.commit()
        except Exception:
            db.rollback()
            raise
    return {"database": str(database), "seeded": True, "group_code": DEMO_GROUP_CODE}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", type=Path, default=DEFAULT_DATABASE, help="Separate classroom database file; normal database is refused")
    parser.add_argument("--port", type=int, default=8767, help="Loopback port (default: 8767)")
    parser.add_argument("--seed-only", action="store_true", help="Prepare the separate demo, print instructions, and exit")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535.")
    try:
        result = prepare_demo(args.db)
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.error(str(error))
    print("ROUNDTABLE CLASSROOM DEMO — ALL PROFILES AND RATINGS ARE FICTIONAL", flush=True)
    print("Database:", result["database"], flush=True)
    print("Created a fresh demo." if result["seeded"] else "Existing demo preserved; ratings, readiness, and results were not reset.", flush=True)
    print("Demo logins: alex_demo, maya_demo, sam_demo, lee_demo", flush=True)
    print("Demo password (all four accounts):", DEMO_PASSWORD, flush=True)
    print("Open:", f"http://127.0.0.1:{args.port}/", flush=True)
    if result["group_code"]:
        print("Game-night code:", result["group_code"], flush=True)
    else:
        print("The original demo night was deleted. Create a new night to continue.", flush=True)
    print("First-run flow: sign in as alex_demo, open Game nights, mark ready, then generate.", flush=True)
    print("Unchanged fixture: Dixit estimate for Alex = 4.282499/5 using two positive neighbors.", flush=True)
    print("Ranking: Dixit > Azul > Codenames > Ticket to Ride. CATAN ratings support learning but CATAN is outside the selected shelf.", flush=True)
    print("These examples demonstrate calculations, not real-world prediction accuracy.", flush=True)
    if not args.seed_only:
        import uvicorn
        with _demo_database_environment(Path(result["database"])):
            from app.main import create_app
            application = create_app(result["database"], cookie_name=DEMO_COOKIE_NAME)
        uvicorn.run(application, host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
