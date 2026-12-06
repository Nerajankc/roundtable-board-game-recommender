"""Integration checks for real multi-user state and access boundaries."""

import hashlib
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.main import COOKIE_NAME, create_app


@pytest.fixture
def environment(tmp_path):
    path = tmp_path / "roundtable.sqlite3"
    application = create_app(path)
    clients = []

    def client():
        instance = TestClient(application)
        clients.append(instance)
        return instance

    yield application, path, client
    for instance in clients:
        instance.close()


def register(client, username="alice", display_name=None):
    response = client.post("/api/auth/register", json={"username": username, "display_name": display_name or username.title(), "password": "correct-horse-123", "color": "#47685B"})
    assert response.status_code == 201, response.text
    return response.json()["user"]


def rate_three(client, values=(5, 3, 1)):
    games = client.get("/api/games").json()["games"]
    for game, value in zip(games, values):
        response = client.put(f"/api/ratings/{game['id']}", json={"rating": value})
        assert response.status_code == 200, response.text
    return [game["id"] for game in games[:3]]


def make_group(host, expected=2, **settings):
    response = host.post("/api/groups", json={"name": "Friday friends", "expected_members": expected, "max_minutes": 360, **settings})
    assert response.status_code == 201, response.text
    return response.json()["group"]


def ready_group(environment):
    _, _, client = environment
    host, guest = client(), client()
    host_user, guest_user = register(host), register(guest, "bob")
    ids = rate_three(host)
    rate_three(guest, (4, 3, 2))
    group = make_group(host)
    code = group["code"]
    assert guest.post("/api/groups/join", json={"code": code.lower()}).status_code == 200
    for user_client in (host, guest):
        assert user_client.post(f"/api/groups/{code}/ready", json={"ready": True}).status_code == 200
    return host, guest, host_user, guest_user, code, ids


def test_account_sessions_password_storage_and_logout(environment):
    _, path, client = environment
    browser = client()
    assert browser.get("/api/session").json() == {"user": None}
    user = register(browser, "Alice")
    assert user["username"] == "alice"
    assert user["ratings"] == {}
    assert "password_hash" not in user
    cookie = browser.cookies.get(COOKIE_NAME)
    with sqlite3.connect(path) as db:
        stored = db.execute("SELECT password_hash FROM users").fetchone()[0]
        token_hash = db.execute("SELECT token_hash FROM sessions").fetchone()[0]
    assert stored.startswith("pbkdf2_sha256$600000$")
    assert "correct-horse-123" not in stored
    assert token_hash == hashlib.sha256(cookie.encode()).hexdigest()
    assert token_hash != cookie
    assert browser.get("/api/session").json()["user"]["id"] == user["id"]
    assert browser.post("/api/auth/logout", json={}).status_code == 200
    browser.cookies.set(COOKIE_NAME, cookie)
    assert browser.get("/api/session").json() == {"user": None}
    assert browser.get("/api/groups").status_code == 401
    assert browser.post("/api/auth/login", json={"username": "alice", "password": "wrong-password"}).status_code == 401
    login = browser.post("/api/auth/login", json={"username": "ALICE", "password": "correct-horse-123"})
    assert login.status_code == 200
    assert "HttpOnly" in login.headers["set-cookie"]
    assert "SameSite=lax" in login.headers["set-cookie"]


def test_rating_validation_update_removal_and_durable_sessions(environment):
    _, path, client = environment
    browser = client()
    register(browser)
    game_id = browser.get("/api/games").json()["games"][0]["id"]
    for bad_rating in (True, False, 0, 6, 3.5, "4"):
        invalid = browser.put(f"/api/ratings/{game_id}", json={"rating": bad_rating})
        assert invalid.status_code == 422
        assert isinstance(invalid.json()["detail"], str)
    saved = browser.put(f"/api/ratings/{game_id}", json={"rating": 5}).json()["user"]
    assert saved["ratings"] == {game_id: 5}
    version = saved["ratings_version"]
    unchanged = browser.put(f"/api/ratings/{game_id}", json={"rating": 5}).json()["user"]
    assert unchanged["ratings_version"] == version
    restarted = TestClient(create_app(path))
    restarted.cookies.set(COOKIE_NAME, browser.cookies.get(COOKIE_NAME))
    assert restarted.get("/api/session").json()["user"]["ratings"] == {game_id: 5}
    removed = restarted.put(f"/api/ratings/{game_id}", json={"rating": None})
    assert removed.json()["user"]["ratings"] == {}
    assert browser.put("/api/ratings/does-not-exist", json={"rating": 3}).status_code == 404
    restarted.close()


def test_profile_changes_and_duplicate_names(environment):
    _, _, client = environment
    browser = client()
    register(browser)
    duplicate = browser.post("/api/auth/register", json={"username": "ALICE", "display_name": "Another", "password": "test-password-123"})
    assert duplicate.status_code == 409
    assert browser.patch("/api/profile", json={"display_name": "   ", "color": "#47685B"}).status_code == 422
    assert browser.patch("/api/profile", json={"display_name": "Alice", "color": "red"}).status_code == 422
    changed = browser.patch("/api/profile", json={"display_name": " Alice R. ", "color": "#4c7d92"})
    assert changed.status_code == 200
    assert changed.json()["user"]["display_name"] == "Alice R."
    assert changed.json()["user"]["color"] == "#4C7D92"


def test_group_permissions_capacity_and_readiness(environment):
    _, _, client = environment
    host, guest, outsider = client(), client(), client()
    register(host)
    register(guest, "bob")
    register(outsider, "eve")
    group = make_group(host)
    code = group["code"]
    assert len(code) == 6
    assert outsider.get(f"/api/groups/{code}").status_code == 403
    assert outsider.get("/api/groups").json() == {"groups": []}
    assert host.post(f"/api/groups/{code}/ready", json={"ready": True}).status_code == 409
    assert host.post(f"/api/groups/{code}/generate", json={}).status_code == 409
    assert guest.post("/api/groups/join", json={"code": code}).status_code == 200
    assert guest.post("/api/groups/join", json={"code": code}).status_code == 200
    assert outsider.post("/api/groups/join", json={"code": code}).status_code == 409
    assert guest.patch(f"/api/groups/{code}", json={"max_minutes": 60}).status_code == 403
    assert guest.post(f"/api/groups/{code}/generate", json={}).status_code == 403
    assert guest.post(f"/api/groups/{code}/reopen", json={}).status_code == 403
    assert guest.delete(f"/api/groups/{code}").status_code == 403
    assert host.post(f"/api/groups/{code}/leave", json={}).status_code == 409
    rate_three(host)
    rate_three(guest)
    assert host.post(f"/api/groups/{code}/ready", json={"ready": True}).status_code == 200
    assert host.post(f"/api/groups/{code}/generate", json={}).status_code == 409
    assert guest.post(f"/api/groups/{code}/ready", json={"ready": True}).status_code == 200
    generated = host.post(f"/api/groups/{code}/generate", json={})
    assert generated.status_code == 200, generated.text
    payload = generated.json()["group"]
    assert payload["status"] == "locked"
    assert payload["results"]["stale"] is False
    assert all("ratings" not in member for member in payload["members"])
    assert host.patch(f"/api/groups/{code}", json={"max_minutes": 60}).status_code == 409
    assert guest.post(f"/api/groups/{code}/leave", json={}).status_code == 409
    assert guest.post(f"/api/groups/{code}/ready", json={"ready": False}).status_code == 409


def test_group_snapshots_stale_refresh_selection_and_reopen(environment):
    host, guest, _, _, code, ids = ready_group(environment)
    generated = host.post(f"/api/groups/{code}/generate", json={}).json()["group"]
    recommendations = generated["results"]["recommendations"]
    assert recommendations
    game_id = recommendations[0]["game_id"]
    assert guest.post(f"/api/groups/{code}/select", json={"game_id": game_id}).status_code == 403
    chosen = host.post(f"/api/groups/{code}/select", json={"game_id": game_id}).json()["group"]
    assert chosen["selected_game_id"] == game_id
    assert chosen["results"]["stale"] is False
    guest.put(f"/api/ratings/{ids[0]}", json={"rating": 1})
    stale = host.get(f"/api/groups/{code}").json()["group"]["results"]
    assert stale["stale"] is True
    assert stale["recommendations"] == recommendations  # Immutable until explicit refresh.
    assert host.post(f"/api/groups/{code}/select", json={"game_id": game_id}).status_code == 409
    refreshed = host.post(f"/api/groups/{code}/generate", json={}).json()["group"]
    assert refreshed["results"]["stale"] is False
    assert refreshed["selected_game_id"] is None
    reopened = host.post(f"/api/groups/{code}/reopen", json={}).json()["group"]
    assert reopened["status"] == "open"
    assert reopened["results"]["stale"] is True
    assert not any(member["ready"] for member in reopened["members"])
    assert guest.post(f"/api/groups/{code}/leave", json={}).status_code == 200
    assert guest.get(f"/api/groups/{code}").status_code == 403
    assert host.delete(f"/api/groups/{code}").status_code == 200
    assert host.get(f"/api/groups/{code}").status_code == 404
    assert host.get("/api/session").json()["user"]["ratings"]  # Group deletion preserves profile data.


def test_community_rating_changes_invalidate_cf_snapshot(environment):
    host, guest, _, _, code, _ = ready_group(environment)
    assert host.post(f"/api/groups/{code}/generate", json={}).status_code == 200
    _, _, client = environment
    neighbor = client()
    register(neighbor, "neighbor")
    rate_three(neighbor)
    snapshot = guest.get(f"/api/groups/{code}").json()["group"]["results"]
    assert snapshot["stale"] is True


def test_removing_ratings_prevents_refresh_below_minimum(environment):
    host, guest, _, _, code, ids = ready_group(environment)
    assert host.post(f"/api/groups/{code}/generate", json={}).status_code == 200
    guest.put(f"/api/ratings/{ids[0]}", json={"rating": None})
    response = host.post(f"/api/groups/{code}/generate", json={})
    assert response.status_code == 409
    assert "3 current ratings" in response.json()["detail"]


def test_settings_and_no_available_game_results(environment):
    host, guest, _, _, code, _ = ready_group(environment)
    assert host.patch(f"/api/groups/{code}", json={"expected_members": 1}).status_code == 422
    assert host.patch(f"/api/groups/{code}", json={"max_minutes": None}).status_code == 422
    assert host.patch(f"/api/groups/{code}", json={"available_game_ids": ["fake-game"]}).status_code == 422
    assert host.patch(f"/api/groups/{code}", json={"owned_only": True, "available_game_ids": []}).status_code == 200
    generated = host.post(f"/api/groups/{code}/generate", json={})
    assert generated.status_code == 200
    assert generated.json()["group"]["results"]["eligible_count"] == 0
    assert generated.json()["group"]["results"]["recommendations"] == []


def test_concurrent_join_cannot_overfill_group(environment):
    _, _, client = environment
    host, first, second = client(), client(), client()
    register(host)
    register(first, "first")
    register(second, "second")
    code = make_group(host)["code"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda browser: browser.post("/api/groups/join", json={"code": code}), [first, second]))
    assert sorted(response.status_code for response in responses) == [200, 409]
    assert len(host.get(f"/api/groups/{code}").json()["group"]["members"]) == 2


def test_request_origin_content_type_and_cookie_security(environment, monkeypatch, tmp_path):
    _, _, client = environment
    browser = client()
    register(browser)
    assert browser.post("/api/auth/logout", json={}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert browser.post("/api/auth/logout", data="{}").status_code == 415
    assert browser.post("/api/auth/logout", json={}, headers={"Origin": "null"}).status_code == 403
    assert browser.get("/api/session").headers["cache-control"] == "no-store"
    assert "script-src 'self'" in browser.get("/health").headers["content-security-policy"]
    assert browser.post("/api/auth/logout", json={}, headers={"Origin": "http://testserver"}).status_code == 200
    monkeypatch.setenv("ROUNDTABLE_COOKIE_SECURE", "1")
    secure_client = TestClient(create_app(tmp_path / "secure.sqlite3"), base_url="https://testserver")
    response = secure_client.post("/api/auth/register", json={"username": "secure", "display_name": "Secure", "password": "correct-password"})
    assert response.status_code == 201
    assert "Secure" in response.headers["set-cookie"]
    secure_client.close()


def test_authentication_rate_limit(environment, monkeypatch):
    _, _, client = environment
    browser = client()
    monkeypatch.setattr("app.main.hash_password", lambda *args: "unused-dummy-hash")
    for _ in range(30):
        assert browser.post("/api/auth/login", json={"username": "missing", "password": "invalid"}).status_code == 401
    response = browser.post("/api/auth/login", json={"username": "missing", "password": "invalid"})
    assert response.status_code == 429
    assert response.headers["retry-after"] == "900"


def test_api_generates_actual_collaborative_prediction_and_group_ranking(environment):
    """The HTTP path must predict an unrated game, not only sort known ratings."""
    _, path, client = environment
    game_ids = ["catan", "codenames", "ticket-to-ride", "azul", "dixit"]
    fixtures = [
        ("alex_cf", "Alex", [1, 3, 3, 5, None]),
        ("maya_cf", "Maya", [1, 4, 3, 4, 5]),
        ("sam_cf", "Sam", [2, 4, 4, 5, 5]),
        ("lee_cf", "Lee", [5, 3, 3, 1, 1]),
    ]
    browsers = []
    users = []
    for username, name, ratings in fixtures:
        browser = client()
        browsers.append(browser)
        users.append(register(browser, username, name))
        for game_id, rating in zip(game_ids, ratings):
            if rating is not None:
                assert browser.put(f"/api/ratings/{game_id}", json={"rating": rating}).status_code == 200
    host = browsers[0]
    group = make_group(host, expected=4, owned_only=True, available_game_ids=game_ids[1:])
    code = group["code"]
    for browser in browsers[1:]:
        assert browser.post("/api/groups/join", json={"code": code}).status_code == 200
    for browser in browsers:
        assert browser.post(f"/api/groups/{code}/ready", json={"ready": True}).status_code == 200
    generated = host.post(f"/api/groups/{code}/generate", json={})
    assert generated.status_code == 200, generated.text
    results = generated.json()["group"]["results"]
    assert [row["game_id"] for row in results["recommendations"]] == ["dixit", "azul", "codenames", "ticket-to-ride"]
    top = results["recommendations"][0]
    predicted = next(member for member in top["members"] if member["id"] == users[0]["id"])
    assert predicted["source"] == "collaborative"
    assert predicted["neighbor_count"] == 2
    assert predicted["score"] == pytest.approx(4.282499, abs=1e-6)
    trace = predicted["explanation"]
    assert trace["reason"] == "supported_collaborative_prediction"
    assert trace["used_neighbor_count"] == 2
    assert trace["user_mean"] + trace["weighted_deviation_sum"] / trace["weight_sum"] == pytest.approx(trace["raw_prediction"])
    assert trace["final_score"] == predicted["score"]
    assert not ({"neighbors", "ratings", "shared_game_ids", "neighbor_ids", "neighbor_names"} & trace.keys())
    assert (top["known_fan_count"], top["estimated_fan_count"], top["fan_count"]) == (2, 1, 3)
    assert top["dislike_count"] == 1
    assert top["mean_score"] == pytest.approx(3.820625, abs=1e-6)
    assert "dixit" not in host.get("/api/session").json()["user"]["ratings"]
    with TestClient(create_app(path)) as restarted:
        restarted.cookies.set(COOKIE_NAME, host.cookies.get(COOKIE_NAME))
        saved = restarted.get(f"/api/groups/{code}").json()["group"]["results"]
    assert saved == results


def test_retired_catalog_ratings_do_not_count_toward_readiness(environment):
    """Existing databases may retain observations after catalog entries retire."""
    _, path, client = environment
    host, guest = client(), client()
    host_user = register(host, "legacy_host")
    register(guest, "legacy_guest")
    assert host.put("/api/ratings/catan", json={"rating": 4}).status_code == 200
    rate_three(guest)
    with sqlite3.connect(path) as db:
        db.executemany("INSERT INTO ratings(user_id,game_id,rating) VALUES(?,?,?)", [
            (host_user["id"], "retired-game-a", 5),
            (host_user["id"], "retired-game-b", 2),
        ])
    code = make_group(host)["code"]
    assert guest.post("/api/groups/join", json={"code": code}).status_code == 200
    assert guest.post(f"/api/groups/{code}/ready", json={"ready": True}).status_code == 200
    host_profile = host.get("/api/session").json()["user"]
    assert host_profile["ratings"] == {"catan": 4}
    members = host.get(f"/api/groups/{code}").json()["group"]["members"]
    assert next(member for member in members if member["id"] == host_user["id"])["rated_count"] == 1
    assert host.post(f"/api/groups/{code}/ready", json={"ready": True}).status_code == 409
    # A ready flag saved before the catalog changed cannot bypass generation.
    with sqlite3.connect(path) as db:
        db.execute("UPDATE memberships SET ready=1 WHERE group_code=?", (code,))
    response = host.post(f"/api/groups/{code}/generate", json={})
    assert response.status_code == 409
    assert "3 current ratings" in response.json()["detail"]


def test_model_version_change_or_missing_version_requires_refresh(environment):
    import json
    from app.recommender import CATALOG_VERSION, MODEL_VERSION

    host, _, _, _, code, _ = ready_group(environment)
    _, path, _ = environment
    fresh = host.post(f"/api/groups/{code}/generate", json={}).json()["group"]["results"]
    assert fresh["model_version"] == MODEL_VERSION
    assert fresh["catalog_version"] == CATALOG_VERSION
    selected = fresh["recommendations"][0]["game_id"]
    for old_version in (None, "older-model"):
        old = dict(fresh)
        if old_version is None:
            old.pop("model_version")
        else:
            old["model_version"] = old_version
        with sqlite3.connect(path) as db:
            db.execute("UPDATE game_groups SET results_json=? WHERE code=?", (json.dumps(old), code))
        assert host.get(f"/api/groups/{code}").json()["group"]["results"]["stale"] is True
        assert host.post(f"/api/groups/{code}/select", json={"game_id": selected}).status_code == 409
        refreshed = host.post(f"/api/groups/{code}/generate", json={}).json()["group"]["results"]
        assert refreshed["stale"] is False
        assert refreshed["model_version"] == MODEL_VERSION


def test_model_lab_is_public_deterministic_and_does_not_change_personal_data(environment):
    _, path, client = environment
    private, anonymous = client(), client()
    user = register(private, "private_lab_user", "PrivateNameNotForTheLab")
    rate_three(private)
    with sqlite3.connect(path) as db:
        before = list(db.iterdump())
    response = anonymous.get("/api/model-lab")
    assert response.status_code == 200, response.text
    lab = response.json()
    assert lab["data_kind"] == "synthetic_teaching_examples"
    assert "not observations from real players" in lab["disclaimer"]
    assert lab["scenarios"]["standard"]["target"]["score"] == pytest.approx(4.282499, abs=1e-6)
    assert lab["scenarios"]["one_neighbor"]["target"]["score"] is None
    assert lab["scenarios"]["avoid_dislikes"]["result"]["recommendations"][0]["game_id"] == "B"
    assert user["id"] not in response.text
    assert user["display_name"] not in response.text
    assert private.get("/api/model-lab").json() == lab
    with sqlite3.connect(path) as db:
        after = list(db.iterdump())
    assert before == after
