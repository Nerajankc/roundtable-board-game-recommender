"""Behavioral checks for evidence handling, eligibility, and group ranking."""

from copy import deepcopy

import pytest

from app.recommender import CATALOG_VERSION, MODEL_VERSION, _similarity, recommend, similarity_details


def game(game_id, *, min_players=1, max_players=12, max_minutes=60):
    return {
        "id": game_id,
        "min_players": min_players,
        "max_players": max_players,
        "max_minutes": max_minutes,
    }


def person(user_id, ratings=None):
    return {
        "id": user_id,
        "display_name": user_id.title(),
        "color": "#112233",
        "ratings": ratings or {},
    }


def candidates(result):
    return {candidate["game_id"]: candidate for candidate in result["recommendations"]}


def test_no_observations_stay_unknown_and_return_stable_starter_picks():
    users = [person("first"), person("second")]
    result = recommend([game("b"), game("a")], users, users, {})
    assert result["catalog_version"] == CATALOG_VERSION
    assert result["model_version"] == MODEL_VERSION
    assert result["method"] == "majority"
    assert result["eligible_count"] == 2
    assert [row["game_id"] for row in result["recommendations"]] == ["a", "b"]
    for row in result["recommendations"]:
        assert row["fan_count"] == row["coverage"] == row["dislike_count"] == 0
        assert row["unknown_count"] == 2
        assert row["mean_score"] is None
        assert row["preliminary"] is True
        assert all(member["score"] is None for member in row["members"])
        assert all(member["source"] == "unknown" for member in row["members"])
        assert all(member["neighbor_count"] == 0 for member in row["members"])


def test_explicit_ratings_override_predictions_and_known_games_remain_eligible():
    games = [game(key) for key in "abcd"]
    user = person("user", {"a": 1, "b": 2, "c": 3, "d": 2})
    others = [person(f"other{i}", {"a": 1, "b": 2, "c": 3, "d": 5}) for i in range(2)]
    row = candidates(recommend(games, [user], [user, *others], {}))["d"]
    assert row["members"][0]["score"] == 2.0
    assert row["members"][0]["source"] == "rated"
    assert row["members"][0]["neighbor_count"] == 0
    assert row["dislike_count"] == 1
    assert row["fan_count"] == 0
    assert row["preliminary"] is False


def test_supported_mean_centered_cf_and_fan_breakdown():
    games = [game(key) for key in "abcd"]
    user = person("user", {"a": 1, "b": 3, "c": 5})
    known = person("known", {"d": 4})
    others = [person(f"other{i}", {"a": 1, "b": 3, "c": 5, "d": 5}) for i in range(2)]
    row = candidates(recommend(games, [user, known], [user, known, *others], {}))["d"]
    # User mean=3; each neighbor mean=3.5; target residual=1.5.
    assert row["members"][0] == {
        "id": "user", "display_name": "User", "color": "#112233",
        "score": 4.5, "source": "collaborative", "neighbor_count": 2,
    }
    assert row["known_fan_count"] == 1
    assert row["estimated_fan_count"] == 1
    assert row["fan_count"] == 2
    assert row["coverage"] == 2
    assert row["unknown_count"] == 0
    assert row["mean_score"] == 4.25
    assert row["preliminary"] is False


def test_cf_weights_correlations_by_shared_rating_count():
    games = [game(key) for key in "abcde"]
    user = person("user", {"a": 1, "b": 3, "c": 5, "e": 5})
    short = person("short", {"a": 1, "b": 3, "c": 5, "d": 5})
    long = person("long", {"a": 1, "b": 3, "c": 5, "e": 5, "d": 1})
    member = candidates(recommend(games, [user], [short, long], {}))["d"]["members"][0]
    # Both correlations equal 1. Weights differ: 3/8 versus 4/9.
    # 3.5 + ((3/8 * 1.5) + (4/9 * -2)) / (3/8 + 4/9) = 183/59.
    assert member["score"] == pytest.approx(183 / 59, abs=1e-6)
    assert member["neighbor_count"] == 2


@pytest.mark.parametrize("other_ratings", [
    {"a": 1, "b": 3, "d": 5},  # Only two co-rated games.
    {"a": 3, "b": 3, "c": 3, "d": 5},  # Undefined Pearson correlation.
    {"a": 5, "b": 3, "c": 1, "d": 5},  # Negative correlation.
    {"a": 1, "b": 5, "c": 1, "d": 5},  # Zero correlation.
])
def test_unsupported_neighbors_do_not_create_fans(other_ratings):
    games = [game(key) for key in "abcd"]
    user = person("user", {"a": 1, "b": 3, "c": 5})
    others = [person(f"other{i}", other_ratings) for i in range(3)]
    row = candidates(recommend(games, [user], others, {}))["d"]
    assert row["members"][0]["source"] == "unknown"
    assert row["members"][0]["score"] is None
    assert row["fan_count"] == 0


def test_one_neighbor_is_insufficient_and_duplicate_entries_do_not_count_twice():
    games = [game(key) for key in "abcd"]
    user = person("user", {"a": 1, "b": 3, "c": 5})
    other = person("other", {"a": 1, "b": 3, "c": 5, "d": 5})
    for community in ([other], [other, deepcopy(other)]):
        row = candidates(recommend(games, [user], community, {}))["d"]
        assert row["coverage"] == row["fan_count"] == 0


def test_exactly_uncorrelated_ratings_cannot_become_tiny_positive_neighbors():
    # Centered float products previously gave a positive ~9e-18 weight even
    # though 5*sum(x*y)-sum(x)*sum(y) is exactly zero. Normalizing two such
    # weights manufactured a seemingly supported prediction of 2.633333/5.
    games = [game(key) for key in "abcdef"]
    user = person("user", dict(zip("abcde", [1, 1, 1, 1, 5])))
    unrelated = dict(zip("abcdef", [1, 5, 5, 5, 4, 5]))
    assert _similarity(user["ratings"], unrelated) == 0.0
    others = [person(f"unrelated{i}", unrelated) for i in range(2)]
    member = candidates(recommend(games, [user], others, {}))["f"]["members"][0]
    assert member["source"] == "unknown"
    assert member["score"] is None
    assert member["neighbor_count"] == 0


def test_community_copy_of_self_cannot_be_a_neighbor():
    games = [game(key) for key in "abcd"]
    user = person("user", {"a": 1, "b": 3, "c": 5})
    other = person("other", {"a": 1, "b": 3, "c": 5, "d": 5})
    stale_self = person("user", {"a": 1, "b": 3, "c": 5, "d": 5})
    row = candidates(recommend(games, [user], [stale_self, other], {}))["d"]
    assert row["members"][0]["source"] == "unknown"


def test_invalid_or_missing_ratings_are_not_observations():
    games = [game(key) for key in "abcdefg"]
    user = person("user", {"a": None, "b": 0, "c": True, "d": "5", "e": 6, "f": 4.0, "g": 4})
    rows = candidates(recommend(games, [user], [user], {}))
    for key in "abcdef":
        assert rows[key]["members"][0]["score"] is None
        assert rows[key]["fan_count"] == rows[key]["dislike_count"] == 0
    assert rows["g"]["known_fan_count"] == 1


def test_player_count_and_maximum_duration_are_hard_constraints():
    games = [
        game("fits", min_players=2, max_players=2, max_minutes=90),
        game("too-few-seats", max_players=1),
        game("too-many-required", min_players=3),
        game("too-long", max_minutes=91),
    ]
    users = [person("one"), person("two")]
    result = recommend(games, users, users, {"max_minutes": 90})
    assert result["eligible_count"] == 1
    assert list(candidates(result)) == ["fits"]


def test_owned_and_explicit_dislike_filters_are_independent():
    games = [game(key) for key in "abc"]
    users = [person("one", {"a": 2, "b": 4}), person("two", {"a": 5})]
    constraints = {"owned_only": True, "available_game_ids": ["a", "b"]}
    assert set(candidates(recommend(games, users, users, constraints))) == {"a", "b"}
    constraints["avoid_dislikes"] = True
    assert list(candidates(recommend(games, users, users, constraints))) == ["b"]
    constraints["available_game_ids"] = []
    assert recommend(games, users, users, constraints)["eligible_count"] == 0
    assert recommend(games, users, users, {"owned_only": False, "available_game_ids": []})["eligible_count"] == 3


def test_estimated_dislike_is_not_an_explicit_dislike_or_hard_veto():
    games = [game(key) for key in "abcd"]
    user = person("user", {"a": 1, "b": 3, "c": 5})
    others = [person(f"other{i}", {"a": 1, "b": 3, "c": 5, "d": 1}) for i in range(2)]
    row = candidates(recommend(games, [user], others, {"avoid_dislikes": True}))["d"]
    assert row["members"][0]["score"] == 1.5
    assert row["dislike_count"] == 0
    assert row["coverage"] == 1


def test_rank_prioritizes_fans_then_dislikes_then_coverage_then_mean_then_id():
    game_ids = ["most-fans", "no-dislike", "dislike", "covered", "higher-mean", "tie-a", "tie-b", "unknown"]
    games = [game(key) for key in reversed(game_ids)]
    users = [
        person("one", {"most-fans": 4, "no-dislike": 4, "dislike": 5, "covered": 3, "higher-mean": 3, "tie-a": 2, "tie-b": 2}),
        person("two", {"most-fans": 4, "dislike": 1, "covered": 3}),
        person("three", {"most-fans": 1}),
    ]
    result = recommend(games, users, [], {})
    assert [row["game_id"] for row in result["recommendations"]] == [
        "most-fans", "no-dislike", "dislike", "covered", "higher-mean", "unknown", "tie-a", "tie-b",
    ]


def test_neighbor_limit_and_tie_breaking_are_deterministic():
    games = [game(key) for key in "abcd"]
    user = person("user", {"a": 1, "b": 3, "c": 5})
    others = [person(f"neighbor{i:02d}", {"a": 1, "b": 3, "c": 5, "d": 5 if i < 20 else 1}) for i in range(21)]
    first = recommend(games, [user], others, {})
    second = recommend(list(reversed(games)), [user], list(reversed(others)), {})
    assert first == second
    member = candidates(first)["d"]["members"][0]
    assert member["neighbor_count"] == 20
    assert member["score"] == 4.5


def test_target_raters_selected_before_twenty_neighbor_limit():
    games = [game(key) for key in "abcd"]
    user = person("user", {"a": 1, "b": 3, "c": 5})
    others = [person(f"a{i:02d}", {"a": 1, "b": 3, "c": 5}) for i in range(20)]
    others += [person(f"z{i}", {"a": 1, "b": 3, "c": 5, "d": 5}) for i in range(2)]
    member = candidates(recommend(games, [user], others, {}))["d"]["members"][0]
    assert member["source"] == "collaborative"
    assert member["neighbor_count"] == 2


@pytest.mark.parametrize("mirror, expected", [(False, 5.0), (True, 1.0)])
def test_predictions_are_clamped_to_rating_scale(mirror, expected):
    games = [game(key) for key in "abcdefg"]
    user = person("user", {"a": 3, "b": 4, "c": 5, "e": 5, "f": 5, "g": 5})
    others = [person(f"other{i}", {"a": 1, "b": 2, "c": 3, "d": 5}) for i in range(2)]
    if mirror:
        for profile in [user, *others]:
            profile["ratings"] = {key: 6 - value for key, value in profile["ratings"].items()}
    member = candidates(recommend(games, [user], others, {}))["d"]["members"][0]
    assert member["score"] == expected


def test_api_exposes_evidence_not_probability_and_does_not_mutate_inputs():
    games = [game("a")]
    users = [person("one", {"a": 5}), person("two")]
    constraints = {"owned_only": False, "available_game_ids": ["a"]}
    original = deepcopy((games, users, constraints))
    result = recommend(games, users, users, constraints)
    assert (games, users, constraints) == original
    row = result["recommendations"][0]
    assert set(row) == {
        "game_id", "fan_count", "known_fan_count", "estimated_fan_count", "dislike_count",
        "coverage", "unknown_count", "mean_score", "members", "preliminary",
    }
    assert row["fan_count"] == 1
    assert row["unknown_count"] == 1


def test_similarity_trace_reconstructs_paper_example_and_preserves_zero():
    alex = {"a": 1, "b": 3, "c": 3, "d": 5}
    maya = {"a": 1, "b": 4, "c": 3, "d": 4, "e": 5}
    details = similarity_details(alex, maya)
    assert details["shared_game_ids"] == ["a", "b", "c", "d"]
    assert details["overlap"] == 4
    assert details["left_shared_mean"] == details["right_shared_mean"] == 3
    assert details["centered_product_sum"] == 6
    assert details["left_squared_sum"] == 8
    assert details["right_squared_sum"] == 6
    assert details["denominator"] == pytest.approx(48 ** 0.5)
    assert details["pearson"] == pytest.approx(6 / 48 ** 0.5)
    assert details["weight"] == pytest.approx(details["pearson"] * 4 / 9)
    assert details["weight"] == _similarity(alex, maya)
    assert details["reason"] == "positive_similarity"
    unrelated = similarity_details(dict(zip("abcde", [1, 1, 1, 1, 5])), dict(zip("abcde", [1, 5, 5, 5, 4])))
    assert unrelated["pearson"] == unrelated["centered_product_sum"] == unrelated["weight"] == 0
    assert unrelated["reason"] == "non_positive_correlation"


def test_similarity_trace_distinguishes_missing_constant_and_negative_evidence():
    assert similarity_details({}, {})["reason"] == "insufficient_overlap"
    assert similarity_details({}, {})["pearson"] is None
    assert similarity_details({"a": 1, "b": 2}, {"a": 1, "b": 2})["reason"] == "insufficient_overlap"
    assert similarity_details({"a": 3, "b": 3, "c": 3}, {"a": 1, "b": 2, "c": 3})["reason"] == "constant_shared_ratings"
    negative = similarity_details({"a": 1, "b": 3, "c": 5}, {"a": 5, "b": 3, "c": 1})
    assert negative["pearson"] == -1
    assert negative["weight"] == 0


def test_prediction_trace_reconstructs_exact_score_without_private_neighbor_details():
    games = [game(key) for key in "abcde"]
    alex = person("alex", {"a": 1, "b": 3, "c": 3, "d": 5})
    maya = person("private-maya", {"a": 1, "b": 4, "c": 3, "d": 4, "e": 5})
    sam = person("private-sam", {"a": 2, "b": 4, "c": 4, "d": 5, "e": 5})
    community = [alex, maya, sam]
    ordinary = recommend(games, [alex], community, {})
    explained = recommend(games, [alex], community, {}, include_explanations=True)
    score = candidates(explained)["e"]["members"][0]
    trace = score["explanation"]
    assert score["score"] == 4.282499
    assert trace["qualifying_neighbor_count"] == trace["used_neighbor_count"] == 2
    reconstructed = trace["user_mean"] + trace["weighted_deviation_sum"] / trace["weight_sum"]
    assert trace["raw_prediction"] == reconstructed
    assert trace["clamped_prediction"] == reconstructed
    assert round(reconstructed, 6) == trace["final_score"] == score["score"]
    assert trace["user_mean"] == 3
    assert trace["user_rating_count"] == 4
    assert trace["reason"] == "supported_collaborative_prediction"
    assert set(trace) == {
        "source", "reason", "user_mean", "user_rating_count", "qualifying_neighbor_count",
        "used_neighbor_count", "weight_sum", "weighted_deviation_sum", "raw_prediction",
        "clamped_prediction", "final_score", "min_overlap", "min_neighbors", "max_neighbors", "shrinkage",
    }
    assert "private-maya" not in str(trace) and "private-sam" not in str(trace)
    for candidate in explained["recommendations"]:
        for member in candidate["members"]:
            member.pop("explanation")
    assert explained == ordinary


def test_explanation_respects_explicit_override_and_unsupported_prediction():
    games = [game(key) for key in "abcd"]
    user = person("user", {"a": 1, "b": 3, "c": 5})
    other = person("other", {"a": 1, "b": 3, "c": 5, "d": 5})
    rows = candidates(recommend(games, [user], [other], {}, include_explanations=True))
    explicit = rows["a"]["members"][0]["explanation"]
    assert explicit["source"] == "rated" and explicit["reason"] == "explicit_rating"
    assert explicit["final_score"] == 1
    assert explicit["raw_prediction"] is None and explicit["used_neighbor_count"] == 0
    unknown = rows["d"]["members"][0]["explanation"]
    assert unknown["source"] == "unknown" and unknown["reason"] == "insufficient_neighbors"
    assert unknown["qualifying_neighbor_count"] == 1 and unknown["used_neighbor_count"] == 0
    assert unknown["weight_sum"] is None and unknown["final_score"] is None
    no_ratings = candidates(recommend(games, [person("new")], [], {}, include_explanations=True))["a"]["members"][0]["explanation"]
    assert no_ratings["user_mean"] is None
    assert no_ratings["user_rating_count"] == 0


@pytest.mark.parametrize("mirror, expected", [(False, 5.0), (True, 1.0)])
def test_explanation_keeps_raw_and_clamped_predictions_distinct(mirror, expected):
    games = [game(key) for key in "abcdefg"]
    user = person("user", {"a": 3, "b": 4, "c": 5, "e": 5, "f": 5, "g": 5})
    others = [person(f"other{i}", {"a": 1, "b": 2, "c": 3, "d": 5}) for i in range(2)]
    if mirror:
        for profile in [user, *others]:
            profile["ratings"] = {key: 6 - value for key, value in profile["ratings"].items()}
    trace = candidates(recommend(games, [user], others, {}, include_explanations=True))["d"]["members"][0]["explanation"]
    assert trace["raw_prediction"] < 1 if mirror else trace["raw_prediction"] > 5
    assert trace["clamped_prediction"] == trace["final_score"] == expected


def test_explanation_counts_candidate_neighbors_before_twenty_person_cap():
    games = [game(key) for key in "abcd"]
    user = person("user", {"a": 1, "b": 3, "c": 5})
    others = [person(f"neighbor{i:02d}", {"a": 1, "b": 3, "c": 5, "d": 5}) for i in range(25)]
    trace = candidates(recommend(games, [user], others, {}, include_explanations=True))["d"]["members"][0]["explanation"]
    assert trace["qualifying_neighbor_count"] == 25
    assert trace["used_neighbor_count"] == 20
    assert trace["weight_sum"] == 20 * 3 / 8


def test_same_game_gets_different_cf_scores_for_different_tastes():
    games = [game(key) for key in "abcd"]
    ascending = person("ascending", {"a": 1, "b": 3, "c": 5})
    descending = person("descending", {"a": 5, "b": 3, "c": 1})
    community = [
        person(f"fan{i}", {"a": 1, "b": 3, "c": 5, "d": 5}) for i in range(2)
    ] + [
        person(f"critic{i}", {"a": 5, "b": 3, "c": 1, "d": 1}) for i in range(2)
    ]
    scores = candidates(recommend(games, [ascending, descending], community, {}))["d"]["members"]
    # A popularity-only method would give both users the same item mean of 3.
    assert [score["source"] for score in scores] == ["collaborative", "collaborative"]
    assert [score["score"] for score in scores] == [4.5, 1.5]
