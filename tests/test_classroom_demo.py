"""Safety and end-to-end checks for the deliberately separate classroom demo."""
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import classroom_demo as demo
from app.main import COOKIE_NAME, create_app, password_matches


def dump_database(path):
    with sqlite3.connect(path) as db:
        return list(db.iterdump())


def test_fresh_demo_is_separate_and_generates_expected_live_prediction(tmp_path):
    path = tmp_path / "classroom.sqlite3"
    result = demo.prepare_demo(path)
    assert result == {"database": str(path), "seeded": True, "group_code": "CLASS4"}
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 4
        assert db.execute("SELECT COUNT(*) FROM ratings").fetchone()[0] == 19
        assert db.execute("SELECT COUNT(*) FROM memberships").fetchone()[0] == 4
        assert db.execute("SELECT SUM(ready) FROM memberships").fetchone()[0] == 3
        assert db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0
        assert db.execute("SELECT value FROM metadata WHERE key=?", (demo.DEMO_MARKER,)).fetchone()[0] == 1
        password_hash = db.execute("SELECT password_hash FROM users WHERE username='alex_demo'").fetchone()[0]
        assert password_matches(demo.DEMO_PASSWORD, password_hash)
    with TestClient(create_app(path, cookie_name=demo.DEMO_COOKIE_NAME)) as browser:
        response = browser.post("/api/auth/login", json={"username": "alex_demo", "password": demo.DEMO_PASSWORD})
        assert response.status_code == 200
        user_id = response.json()["user"]["id"]
        assert "dixit" not in response.json()["user"]["ratings"]
        code = result["group_code"]
        assert browser.post(f"/api/groups/{code}/generate", json={}).status_code == 409
        assert browser.post(f"/api/groups/{code}/ready", json={"ready": True}).status_code == 200
        generated = browser.post(f"/api/groups/{code}/generate", json={})
        assert generated.status_code == 200, generated.text
        rows = generated.json()["group"]["results"]["recommendations"]
        assert [row["game_id"] for row in rows] == ["dixit", "azul", "codenames", "ticket-to-ride"]
        alex = next(member for member in rows[0]["members"] if member["id"] == user_id)
        assert alex["source"] == "collaborative"
        assert alex["neighbor_count"] == 2
        assert alex["score"] == pytest.approx(4.282499, abs=1e-6)
        assert alex["explanation"]["final_score"] == alex["score"]


def test_existing_marked_demo_preserves_edits_readiness_and_deleted_group(tmp_path):
    path = tmp_path / "classroom.sqlite3"
    demo.prepare_demo(path)
    with sqlite3.connect(path) as db:
        db.execute("UPDATE users SET display_name='Changed demo name' WHERE username='alex_demo'")
        db.execute("UPDATE ratings SET rating=2 WHERE game_id='catan'")
        db.execute("UPDATE memberships SET ready=0")
    before = dump_database(path)
    result = demo.prepare_demo(path)
    assert result["seeded"] is False
    assert dump_database(path) == before
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("DELETE FROM game_groups")
    before = dump_database(path)
    result = demo.prepare_demo(path)
    assert result["group_code"] is None
    assert result["seeded"] is False
    assert dump_database(path) == before


def test_existing_non_demo_database_is_refused_without_changes(tmp_path):
    path = tmp_path / "personal.sqlite3"
    app = create_app(path)
    with TestClient(app) as browser:
        assert browser.post("/api/auth/register", json={
            "username": "private_user", "display_name": "Private", "password": "private-password-2026"
        }).status_code == 201
    before = dump_database(path)
    with pytest.raises(ValueError, match="existing non-demo"):
        demo.prepare_demo(path)
    assert dump_database(path) == before
    unrelated = tmp_path / "unrelated.sqlite3"
    with sqlite3.connect(unrelated) as db:
        db.execute("CREATE TABLE notes(value TEXT)")
        db.execute("INSERT INTO notes VALUES('preserve me')")
    before = dump_database(unrelated)
    with pytest.raises(ValueError, match="unrecognized"):
        demo.prepare_demo(unrelated)
    assert dump_database(unrelated) == before


def test_normal_database_path_and_alias_are_always_refused(tmp_path, monkeypatch):
    production = tmp_path / "roundtable.sqlite3"
    monkeypatch.setattr(demo, "PRODUCTION_DATABASE", production)
    with pytest.raises(ValueError, match="normal Roundtable database"):
        demo.prepare_demo(production)
    assert not production.exists()
    create_app(production)
    alias = tmp_path / "looks-like-a-demo.sqlite3"
    alias.symlink_to(production)
    before = dump_database(production)
    with pytest.raises(ValueError, match="normal Roundtable database"):
        demo.prepare_demo(alias)
    assert dump_database(production) == before


def test_demo_and_normal_sessions_coexist_in_one_browser_cookie_jar(tmp_path):
    demo_path = tmp_path / "classroom.sqlite3"
    demo.prepare_demo(demo_path)
    with TestClient(create_app(tmp_path / "normal.sqlite3")) as normal, TestClient(
        create_app(demo_path, cookie_name=demo.DEMO_COOKIE_NAME)
    ) as classroom:
        registered = normal.post("/api/auth/register", json={
            "username": "normal_user", "display_name": "Normal", "password": "normal-password-2026"
        }).json()["user"]
        normal_token = normal.cookies.get(COOKIE_NAME)
        classroom.cookies.update(normal.cookies)
        response = classroom.post("/api/auth/login", json={"username": "alex_demo", "password": demo.DEMO_PASSWORD})
        assert response.status_code == 200
        assert classroom.cookies.get(COOKIE_NAME) == normal_token
        assert classroom.cookies.get(demo.DEMO_COOKIE_NAME)
        normal.cookies.update(classroom.cookies)
        assert normal.get("/api/session").json()["user"]["id"] == registered["id"]
        assert classroom.get("/api/session").json()["user"]["username"] == "alex_demo"
        assert classroom.post("/api/auth/logout", json={}).status_code == 200
        assert classroom.cookies.get(COOKIE_NAME) == normal_token
        assert classroom.get("/api/session").json()["user"] is None
        assert normal.get("/api/session").json()["user"]["id"] == registered["id"]


def test_preparing_demo_restores_runtime_database_environment(tmp_path, monkeypatch):
    production = str(tmp_path / "custom-personal.sqlite3")
    monkeypatch.setenv("ROUNDTABLE_DB", production)
    demo.prepare_demo(tmp_path / "classroom.sqlite3")
    import os
    assert os.environ["ROUNDTABLE_DB"] == production
    assert not Path(production).exists()


def test_runtime_configured_normal_database_is_also_protected(tmp_path, monkeypatch):
    production = tmp_path / "custom-normal.sqlite3"
    monkeypatch.setenv("ROUNDTABLE_DB", str(production))
    with pytest.raises(ValueError, match="normal Roundtable database"):
        demo.prepare_demo(production)
    assert not production.exists()
