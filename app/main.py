"""FastAPI application with persistent accounts, ratings, and shared game nights."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import uuid
from collections import defaultdict, deque
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, field_validator

from .recommender import CATALOG_VERSION, MODEL_VERSION


APP_DIR = Path(__file__).resolve().parent
PROJECT_DIR = APP_DIR.parent
COLORS = {"#D87252", "#47685B", "#C29148", "#6E6AA5", "#4C7D92", "#B55A75"}
COOKIE_NAME = "rt_session"
SESSION_SECONDS = 7 * 24 * 60 * 60
PASSWORD_ITERATIONS = 600_000
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterInput(StrictModel):
    username: str = Field(min_length=3, max_length=30)
    display_name: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=8, max_length=128)
    color: str = "#D87252"

    @field_validator("username")
    @classmethod
    def username_valid(cls, value: str) -> str:
        value = value.strip().lower()
        if not re.fullmatch(r"[a-z0-9_]{3,30}", value, flags=re.ASCII):
            raise ValueError("Username must be 3–30 letters, numbers, or underscores.")
        return value

    @field_validator("display_name")
    @classmethod
    def name_valid(cls, value: str) -> str:
        value = value.strip()
        if not value or any(ord(char) < 32 for char in value):
            raise ValueError("Enter a display name without control characters.")
        return value

    @field_validator("color")
    @classmethod
    def color_valid(cls, value: str) -> str:
        value = value.upper()
        if value not in COLORS:
            raise ValueError("Choose one of the profile colors.")
        return value


class LoginInput(StrictModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=128)


class ProfileInput(StrictModel):
    display_name: str = Field(min_length=1, max_length=40)
    color: str

    _name = field_validator("display_name")(RegisterInput.name_valid.__func__)
    _color = field_validator("color")(RegisterInput.color_valid.__func__)


class RatingInput(StrictModel):
    rating: Optional[StrictInt] = Field(ge=1, le=5)


class GroupCreateInput(StrictModel):
    name: str = Field(min_length=1, max_length=60)
    expected_members: StrictInt = Field(default=4, ge=2, le=12)
    max_minutes: StrictInt = Field(default=90, ge=10, le=360)
    avoid_dislikes: StrictBool = False
    owned_only: StrictBool = False
    available_game_ids: list[str] = Field(default_factory=list, max_length=500)

    @field_validator("name")
    @classmethod
    def name_valid(cls, value: str) -> str:
        value = value.strip()
        if not value or any(ord(char) < 32 for char in value):
            raise ValueError("Enter a game-night name without control characters.")
        return value


class GroupPatchInput(StrictModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=60)
    expected_members: Optional[StrictInt] = Field(default=None, ge=2, le=12)
    max_minutes: Optional[StrictInt] = Field(default=None, ge=10, le=360)
    avoid_dislikes: Optional[StrictBool] = None
    owned_only: Optional[StrictBool] = None
    available_game_ids: Optional[list[str]] = Field(default=None, max_length=500)

    @field_validator("name")
    @classmethod
    def name_valid(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        return GroupCreateInput.name_valid(value)


class JoinInput(StrictModel):
    code: str = Field(min_length=1, max_length=30)


class ReadyInput(StrictModel):
    ready: StrictBool


class SelectInput(StrictModel):
    game_id: str = Field(min_length=1, max_length=100)


def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), PASSWORD_ITERATIONS)
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${salt}${digest.hex()}"


def password_matches(password: str, stored: str) -> bool:
    try:
        method, iterations, salt, digest = stored.split("$")
        if method != "pbkdf2_sha256":
            return False
        result = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
        return hmac.compare_digest(result.hex(), digest)
    except (ValueError, TypeError):
        return False


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    color TEXT NOT NULL,
    ratings_version INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
CREATE TABLE IF NOT EXISTS ratings (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    game_id TEXT NOT NULL,
    rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
    PRIMARY KEY(user_id, game_id)
);
CREATE TABLE IF NOT EXISTS game_groups (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    host_id TEXT NOT NULL REFERENCES users(id),
    expected_members INTEGER NOT NULL CHECK(expected_members BETWEEN 2 AND 12),
    max_minutes INTEGER NOT NULL CHECK(max_minutes BETWEEN 10 AND 360),
    avoid_dislikes INTEGER NOT NULL DEFAULT 0,
    owned_only INTEGER NOT NULL DEFAULT 0,
    available_game_ids TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'locked')),
    version INTEGER NOT NULL DEFAULT 0,
    results_json TEXT,
    results_revision INTEGER,
    results_group_version INTEGER,
    selected_game_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS memberships (
    group_code TEXT NOT NULL REFERENCES game_groups(code) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ready INTEGER NOT NULL DEFAULT 0,
    joined_at TEXT NOT NULL,
    PRIMARY KEY(group_code, user_id)
);
CREATE INDEX IF NOT EXISTS membership_user ON memberships(user_id);
CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value INTEGER NOT NULL);
INSERT OR IGNORE INTO metadata(key,value) VALUES ('revision',0);
"""


def create_app(db_path: Optional[str | Path] = None, *, cookie_name: str = COOKIE_NAME) -> FastAPI:
    database = Path(db_path or os.environ.get("ROUNDTABLE_DB", str(PROJECT_DIR / "data" / "roundtable.sqlite3")))
    database.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connection(write: bool = False):
        db = sqlite3.connect(str(database), timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA busy_timeout = 15000")
        try:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    with sqlite3.connect(str(database), timeout=15) as init_db:
        init_db.execute("PRAGMA journal_mode = WAL")
        init_db.execute("PRAGMA foreign_keys = ON")
        init_db.executescript(SCHEMA)

    app = FastAPI(title="Roundtable", version="1.0.0", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.db_path = database
    attempts: dict[str, deque[float]] = defaultdict(deque)
    attempts_lock = threading.Lock()
    secure_cookie = os.environ.get("ROUNDTABLE_COOKIE_SECURE") == "1"

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        errors = exc.errors()
        error = errors[0] if errors else {"msg": "Invalid request."}
        location = ".".join(str(part) for part in error.get("loc", ()) if part != "body")
        message = error.get("msg", "Invalid request.").removeprefix("Value error, ")
        return JSONResponse(status_code=422, content={"detail": f"{location}: {message}" if location else message})

    @app.middleware("http")
    async def request_guard(request: Request, call_next):
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            origin = request.headers.get("origin")
            if origin:
                parsed = urlsplit(origin)
                expected = urlsplit(str(request.url))
                if parsed.scheme != expected.scheme or parsed.netloc != expected.netloc or parsed.path not in {"", "/"}:
                    return JSONResponse(status_code=403, content={"detail": "Requests must come from this app."})
            if request.method in {"POST", "PUT", "PATCH"}:
                if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
                    return JSONResponse(status_code=415, content={"detail": "Send a JSON request body."})
            try:
                length = int(request.headers.get("content-length", "0"))
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "Invalid request length."})
            if length > 65_536:
                return JSONResponse(status_code=413, content={"detail": "Request is too large."})
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self'; font-src 'self'; "
            "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def catalog() -> list[dict]:
        return json.loads((APP_DIR / "games.json").read_text(encoding="utf-8"))

    def rating_map(db: sqlite3.Connection, user_id: str) -> dict:
        current_game_ids = {game["id"] for game in catalog()}
        return {
            row["game_id"]: row["rating"]
            for row in db.execute("SELECT game_id,rating FROM ratings WHERE user_id=?", (user_id,))
            if row["game_id"] in current_game_ids
        }

    def public_user(db: sqlite3.Connection, user: sqlite3.Row) -> dict:
        return {key: user[key] for key in ("id", "username", "display_name", "color", "ratings_version")} | {"ratings": rating_map(db, user["id"])}

    def user_for_request(db: sqlite3.Connection, request: Request, required: bool = True) -> Optional[sqlite3.Row]:
        token = request.cookies.get(cookie_name, "")
        if not 20 <= len(token) <= 200:
            user = None
        else:
            token_hash = hashlib.sha256(token.encode()).hexdigest()
            user = db.execute(
                "SELECT users.* FROM sessions JOIN users ON users.id=sessions.user_id WHERE token_hash=? AND expires_at>?",
                (token_hash, time.time()),
            ).fetchone()
        if user is None and required:
            raise HTTPException(401, "Sign in to continue.")
        return user

    def add_session(db: sqlite3.Connection, response: Response, user_id: str):
        token = secrets.token_urlsafe(32)
        db.execute("DELETE FROM sessions WHERE expires_at<=?", (time.time(),))
        db.execute("INSERT INTO sessions(token_hash,user_id,expires_at) VALUES(?,?,?)", (hashlib.sha256(token.encode()).hexdigest(), user_id, time.time() + SESSION_SECONDS))
        response.set_cookie(cookie_name, token, max_age=SESSION_SECONDS, httponly=True, secure=secure_cookie, samesite="lax", path="/")

    def revoke_current(db: sqlite3.Connection, request: Request):
        token = request.cookies.get(cookie_name, "")
        if token:
            db.execute("DELETE FROM sessions WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),))

    def limit_auth(request: Request):
        address = request.client.host if request.client else "unknown"
        current = time.monotonic()
        with attempts_lock:
            if len(attempts) > 10_000:
                for key in list(attempts):
                    if not attempts[key] or attempts[key][-1] < current - 900:
                        del attempts[key]
            history = attempts[address]
            while history and history[0] < current - 900:
                history.popleft()
            if len(history) >= 30:
                raise HTTPException(429, "Too many sign-in attempts. Try again in 15 minutes.", headers={"Retry-After": "900"})
            history.append(current)

    def bump_revision(db: sqlite3.Connection):
        db.execute("UPDATE metadata SET value=value+1 WHERE key='revision'")

    def normalize_code(code: str) -> str:
        return code.strip().upper()

    def group_for_user(db: sqlite3.Connection, code: str, user_id: str, host: bool = False) -> sqlite3.Row:
        group = db.execute("SELECT * FROM game_groups WHERE code=?", (normalize_code(code),)).fetchone()
        if group is None:
            raise HTTPException(404, "Game night not found.")
        if db.execute("SELECT 1 FROM memberships WHERE group_code=? AND user_id=?", (group["code"], user_id)).fetchone() is None:
            raise HTTPException(403, "Join this game night to view it.")
        if host and group["host_id"] != user_id:
            raise HTTPException(403, "Only the host can do that.")
        return group

    def require_open(group: sqlite3.Row):
        if group["status"] != "open":
            raise HTTPException(409, "This game night is locked. Ask the host to reopen it.")

    def touch_group(db: sqlite3.Connection, code: str):
        db.execute("UPDATE game_groups SET version=version+1,selected_game_id=NULL,updated_at=? WHERE code=?", (now_iso(), code))

    def group_payload(db: sqlite3.Connection, code: str) -> dict:
        group = db.execute("SELECT * FROM game_groups WHERE code=?", (code,)).fetchone()
        output = {key: group[key] for key in ("code", "name", "host_id", "status", "expected_members", "max_minutes", "selected_game_id")}
        output.update(avoid_dislikes=bool(group["avoid_dislikes"]), owned_only=bool(group["owned_only"]), available_game_ids=json.loads(group["available_game_ids"]))
        members = db.execute(
            "SELECT u.id,u.display_name,u.color,m.ready "
            "FROM memberships m JOIN users u ON u.id=m.user_id WHERE m.group_code=? ORDER BY m.joined_at,u.id",
            (code,),
        ).fetchall()
        output["members"] = [
            dict(row) | {"ready": bool(row["ready"]), "rated_count": len(rating_map(db, row["id"]))}
            for row in members
        ]
        output["results"] = None
        if group["results_json"]:
            results = json.loads(group["results_json"])
            revision = db.execute("SELECT value FROM metadata WHERE key='revision'").fetchone()[0]
            results["stale"] = (
                group["results_revision"] != revision
                or group["results_group_version"] != group["version"]
                or results.get("catalog_version") != CATALOG_VERSION
                or results.get("model_version") != MODEL_VERSION
                or group["status"] != "locked"
            )
            output["results"] = results
        return output

    def validate_game_ids(ids: list[str]) -> list[str]:
        known = {game["id"] for game in catalog()}
        if any(game_id not in known for game_id in ids):
            raise HTTPException(422, "Choose games from the game library.")
        return list(dict.fromkeys(ids))

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/api/session")
    def session(request: Request):
        with connection() as db:
            user = user_for_request(db, request, required=False)
            return {"user": public_user(db, user) if user else None}

    @app.post("/api/auth/register", status_code=201)
    def register(body: RegisterInput, request: Request, response: Response):
        limit_auth(request)
        hashed = hash_password(body.password)
        with connection(write=True) as db:
            if db.execute("SELECT 1 FROM users WHERE username=?", (body.username,)).fetchone():
                raise HTTPException(409, "That username is already taken.")
            user_id = uuid.uuid4().hex
            db.execute("INSERT INTO users(id,username,display_name,password_hash,color,created_at) VALUES(?,?,?,?,?,?)", (user_id, body.username, body.display_name, hashed, body.color, now_iso()))
            revoke_current(db, request)
            add_session(db, response, user_id)
            user = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
            return {"user": public_user(db, user)}

    @app.post("/api/auth/login")
    def login(body: LoginInput, request: Request, response: Response):
        limit_auth(request)
        with connection() as db:
            user = db.execute("SELECT * FROM users WHERE username=?", (body.username.strip().lower(),)).fetchone()
        if user is None:
            hash_password(body.password, "0" * 32)
            raise HTTPException(401, "Username or password is incorrect.")
        if not password_matches(body.password, user["password_hash"]):
            raise HTTPException(401, "Username or password is incorrect.")
        with connection(write=True) as db:
            revoke_current(db, request)
            add_session(db, response, user["id"])
            return {"user": public_user(db, user)}

    @app.post("/api/auth/logout")
    def logout(request: Request, response: Response):
        with connection(write=True) as db:
            revoke_current(db, request)
        response.delete_cookie(cookie_name, path="/", httponly=True, secure=secure_cookie, samesite="lax")
        return {"ok": True}

    @app.patch("/api/profile")
    def update_profile(body: ProfileInput, request: Request):
        with connection(write=True) as db:
            user = user_for_request(db, request)
            if user["display_name"] != body.display_name or user["color"] != body.color:
                db.execute("UPDATE users SET display_name=?,color=?,ratings_version=ratings_version+1 WHERE id=?", (body.display_name, body.color, user["id"]))
                bump_revision(db)
            updated = db.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
            return {"user": public_user(db, updated)}

    @app.get("/api/games")
    def games():
        return {"games": catalog(), "catalog_version": CATALOG_VERSION}

    @app.get("/api/model-lab")
    def model_lab():
        """Read-only teaching example; never loads or changes personal data."""
        from .teaching import build_teaching_report

        return build_teaching_report()

    @app.put("/api/ratings/{game_id}")
    def rate_game(game_id: str, body: RatingInput, request: Request):
        with connection(write=True) as db:
            user = user_for_request(db, request)
            if game_id not in {game["id"] for game in catalog()}:
                raise HTTPException(404, "Game not found.")
            existing = db.execute("SELECT rating FROM ratings WHERE user_id=? AND game_id=?", (user["id"], game_id)).fetchone()
            old_value = existing[0] if existing else None
            if old_value != body.rating:
                if body.rating is None:
                    db.execute("DELETE FROM ratings WHERE user_id=? AND game_id=?", (user["id"], game_id))
                else:
                    db.execute("INSERT INTO ratings(user_id,game_id,rating) VALUES(?,?,?) ON CONFLICT(user_id,game_id) DO UPDATE SET rating=excluded.rating", (user["id"], game_id, body.rating))
                db.execute("UPDATE users SET ratings_version=ratings_version+1 WHERE id=?", (user["id"],))
                bump_revision(db)
            updated = db.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
            return {"user": public_user(db, updated)}

    @app.get("/api/groups")
    def list_groups(request: Request):
        with connection() as db:
            user = user_for_request(db, request)
            rows = db.execute(
                "SELECT g.code,g.name,g.host_id,g.status,g.expected_members,g.selected_game_id,"
                "(SELECT COUNT(*) FROM memberships WHERE group_code=g.code) member_count "
                "FROM game_groups g JOIN memberships m ON m.group_code=g.code WHERE m.user_id=? ORDER BY g.updated_at DESC,g.code",
                (user["id"],),
            ).fetchall()
            return {"groups": [dict(row) for row in rows]}

    @app.post("/api/groups", status_code=201)
    def create_group(body: GroupCreateInput, request: Request):
        available = validate_game_ids(body.available_game_ids)
        with connection(write=True) as db:
            user = user_for_request(db, request)
            if db.execute("SELECT COUNT(*) FROM game_groups WHERE host_id=?", (user["id"],)).fetchone()[0] >= 30:
                raise HTTPException(409, "You have 30 game nights. Delete an old one before creating another.")
            while True:
                code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
                if not db.execute("SELECT 1 FROM game_groups WHERE code=?", (code,)).fetchone():
                    break
            created = now_iso()
            db.execute(
                "INSERT INTO game_groups(code,name,host_id,expected_members,max_minutes,avoid_dislikes,owned_only,available_game_ids,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (code, body.name, user["id"], body.expected_members, body.max_minutes, int(body.avoid_dislikes), int(body.owned_only), json.dumps(available), created, created),
            )
            db.execute("INSERT INTO memberships(group_code,user_id,joined_at) VALUES(?,?,?)", (code, user["id"], created))
            return {"group": group_payload(db, code)}

    @app.post("/api/groups/join")
    def join_group(body: JoinInput, request: Request):
        code = normalize_code(body.code)
        with connection(write=True) as db:
            user = user_for_request(db, request)
            group = db.execute("SELECT * FROM game_groups WHERE code=?", (code,)).fetchone()
            if group is None:
                raise HTTPException(404, "No game night matches that code.")
            if db.execute("SELECT 1 FROM memberships WHERE group_code=? AND user_id=?", (code, user["id"])).fetchone():
                return {"group": group_payload(db, code)}
            require_open(group)
            count = db.execute("SELECT COUNT(*) FROM memberships WHERE group_code=?", (code,)).fetchone()[0]
            if count >= group["expected_members"]:
                raise HTTPException(409, "This game night is full. Ask the host to add a seat.")
            db.execute("INSERT INTO memberships(group_code,user_id,joined_at) VALUES(?,?,?)", (code, user["id"], now_iso()))
            touch_group(db, code)
            return {"group": group_payload(db, code)}

    @app.get("/api/groups/{code}")
    def get_group(code: str, request: Request):
        with connection() as db:
            user = user_for_request(db, request)
            group = group_for_user(db, code, user["id"])
            return {"group": group_payload(db, group["code"])}

    @app.patch("/api/groups/{code}")
    def update_group(code: str, body: GroupPatchInput, request: Request):
        changes = body.model_dump(exclude_unset=True)
        if any(value is None for value in changes.values()):
            raise HTTPException(422, "Group settings cannot be null.")
        if "available_game_ids" in changes:
            changes["available_game_ids"] = json.dumps(validate_game_ids(changes["available_game_ids"]))
        for key in ("avoid_dislikes", "owned_only"):
            if key in changes:
                changes[key] = int(changes[key])
        with connection(write=True) as db:
            user = user_for_request(db, request)
            group = group_for_user(db, code, user["id"], host=True)
            require_open(group)
            if "expected_members" in changes:
                count = db.execute("SELECT COUNT(*) FROM memberships WHERE group_code=?", (group["code"],)).fetchone()[0]
                if changes["expected_members"] < count:
                    raise HTTPException(409, "Seats cannot be fewer than members already here.")
            if changes:
                # Column names originate only from the fixed, validated Pydantic model.
                assignments = ",".join(f"{key}=?" for key in changes)
                db.execute(f"UPDATE game_groups SET {assignments} WHERE code=?", (*changes.values(), group["code"]))
                touch_group(db, group["code"])
            return {"group": group_payload(db, group["code"])}

    @app.post("/api/groups/{code}/ready")
    def set_ready(code: str, body: ReadyInput, request: Request):
        with connection(write=True) as db:
            user = user_for_request(db, request)
            group = group_for_user(db, code, user["id"])
            require_open(group)
            if body.ready and len(rating_map(db, user["id"])) < 3:
                raise HTTPException(409, "Rate at least 3 games before marking yourself ready.")
            current = db.execute("SELECT ready FROM memberships WHERE group_code=? AND user_id=?", (group["code"], user["id"])).fetchone()[0]
            if bool(current) != body.ready:
                db.execute("UPDATE memberships SET ready=? WHERE group_code=? AND user_id=?", (int(body.ready), group["code"], user["id"]))
                touch_group(db, group["code"])
            return {"group": group_payload(db, group["code"])}

    @app.post("/api/groups/{code}/generate")
    def generate(code: str, request: Request):
        from .recommender import recommend

        with connection(write=True) as db:
            user = user_for_request(db, request)
            group = group_for_user(db, code, user["id"], host=True)
            memberships = db.execute("SELECT user_id,ready FROM memberships WHERE group_code=? ORDER BY joined_at,user_id", (group["code"],)).fetchall()
            if len(memberships) != group["expected_members"]:
                raise HTTPException(409, "Wait for everyone to join, or update the number of seats.")
            if not all(row["ready"] for row in memberships):
                raise HTTPException(409, "Everyone must mark themselves ready first.")
            members_by_id = {row["user_id"] for row in memberships}
            current_catalog = catalog()
            current_game_ids = {game["id"] for game in current_catalog}
            all_users = db.execute("SELECT id,display_name,color FROM users ORDER BY id").fetchall()
            all_ratings = defaultdict(dict)
            for row in db.execute("SELECT user_id,game_id,rating FROM ratings"):
                if row["game_id"] in current_game_ids:
                    all_ratings[row["user_id"]][row["game_id"]] = row["rating"]
            community = [dict(row) | {"ratings": all_ratings[row["id"]]} for row in all_users]
            members_index = {entry["id"]: entry for entry in community if entry["id"] in members_by_id}
            members = [members_index[row["user_id"]] for row in memberships]
            if any(len(member["ratings"]) < 3 for member in members):
                raise HTTPException(409, "Every member needs at least 3 current ratings.")
            constraints = {"max_minutes": group["max_minutes"], "avoid_dislikes": bool(group["avoid_dislikes"]), "owned_only": bool(group["owned_only"]), "available_game_ids": json.loads(group["available_game_ids"])}
            results = recommend(current_catalog, members, community, constraints, include_explanations=True)
            results["generated_at"] = now_iso()
            revision = db.execute("SELECT value FROM metadata WHERE key='revision'").fetchone()[0]
            db.execute(
                "UPDATE game_groups SET status='locked',version=version+1,results_json=?,results_revision=?,results_group_version=version+1,selected_game_id=NULL,updated_at=? WHERE code=?",
                (json.dumps(results, allow_nan=False), revision, now_iso(), group["code"]),
            )
            return {"group": group_payload(db, group["code"])}

    @app.post("/api/groups/{code}/reopen")
    def reopen(code: str, request: Request):
        with connection(write=True) as db:
            user = user_for_request(db, request)
            group = group_for_user(db, code, user["id"], host=True)
            db.execute("UPDATE game_groups SET status='open' WHERE code=?", (group["code"],))
            db.execute("UPDATE memberships SET ready=0 WHERE group_code=?", (group["code"],))
            touch_group(db, group["code"])
            return {"group": group_payload(db, group["code"])}

    @app.post("/api/groups/{code}/leave")
    def leave(code: str, request: Request):
        with connection(write=True) as db:
            user = user_for_request(db, request)
            group = group_for_user(db, code, user["id"])
            require_open(group)
            if group["host_id"] == user["id"]:
                raise HTTPException(409, "The host cannot leave. Delete the game night instead.")
            db.execute("DELETE FROM memberships WHERE group_code=? AND user_id=?", (group["code"], user["id"]))
            touch_group(db, group["code"])
            return {"ok": True}

    @app.delete("/api/groups/{code}")
    def delete_group(code: str, request: Request):
        with connection(write=True) as db:
            user = user_for_request(db, request)
            group = group_for_user(db, code, user["id"], host=True)
            db.execute("DELETE FROM game_groups WHERE code=?", (group["code"],))
            return {"ok": True}

    @app.post("/api/groups/{code}/select")
    def select_game(code: str, body: SelectInput, request: Request):
        with connection(write=True) as db:
            user = user_for_request(db, request)
            group = group_for_user(db, code, user["id"], host=True)
            payload = group_payload(db, group["code"])
            results = payload["results"]
            if results is None or results["stale"] or group["status"] != "locked":
                raise HTTPException(409, "Refresh recommendations before picking a game.")
            if body.game_id not in {row["game_id"] for row in results["recommendations"]}:
                raise HTTPException(422, "Pick a game from these recommendations.")
            db.execute("UPDATE game_groups SET selected_game_id=?,updated_at=? WHERE code=?", (body.game_id, now_iso(), group["code"]))
            return {"group": group_payload(db, group["code"])}

    static_dir = APP_DIR / "static"
    if static_dir.is_dir():
        app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/")
    def index():
        path = static_dir / "index.html"
        if not path.exists():
            return JSONResponse(status_code=503, content={"detail": "Frontend is being prepared."})
        return FileResponse(path, headers={"Cache-Control": "no-cache"})

    return app


app = create_app()
