"""Check leakage boundaries and abstention accounting, not model accuracy."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

import pytest

from evaluate import evaluate_ratings, evaluate_split, split_ratings


def user(user_id, ratings):
    return {"id": user_id, "ratings": ratings}


def test_held_out_labels_do_not_enter_cf_means_or_game_mean_baseline():
    training = [
        user("target", {"a": 1, "b": 3, "c": 5}),
        user("neighbor1", {"a": 1, "b": 3, "c": 5, "target-game": 5}),
        user("neighbor2", {"a": 1, "b": 3, "c": 5, "target-game": 5}),
    ]
    held_out = [
        {"user_id": "target", "game_id": "target-game", "rating": 1},
        {"user_id": "target", "game_id": "unseen-game", "rating": 3},
    ]
    result = evaluate_split(training, held_out)
    assert result["training_rating_count"] == 11
    assert result["held_out_rating_count"] == 2
    # Training-only CF predicts 4.5; baseline predicts 5. Neither can predict
    # unseen-game. Including the target label would corrupt these exact values.
    assert result["collaborative"] == {"prediction_count": 1, "coverage": 0.5, "mae": 3.5}
    assert result["item_mean_baseline"] == {"prediction_count": 1, "coverage": 0.5, "mae": 4.0}
    assert result["paired_comparison"] == {
        "rating_count": 1, "collaborative_mae": 3.5, "item_mean_mae": 4.0,
    }
    held_out[0]["rating"] = 5
    changed_label = evaluate_split(training, held_out)
    assert changed_label["collaborative"]["mae"] == 0.5
    assert changed_label["item_mean_baseline"]["mae"] == 0.0


def test_other_test_users_holdouts_cannot_be_used_as_neighbor_evidence():
    training = [user(name, {"a": 1, "b": 3, "c": 5}) for name in ("u1", "u2", "u3")]
    held_out = [{"user_id": name, "game_id": "d", "rating": 5} for name in ("u1", "u2", "u3")]
    result = evaluate_split(training, held_out)
    assert result["collaborative"] == {"prediction_count": 0, "coverage": 0.0, "mae": None}
    assert result["item_mean_baseline"] == {"prediction_count": 0, "coverage": 0.0, "mae": None}


def test_split_is_disjoint_reproducible_and_preserves_three_training_ratings():
    users = [
        user("b", {"a": 1, "b": 2, "c": 3, "d": 4, "e": 5, "f": 4}),
        user("a", {"a": 1, "b": 3, "c": 5, "d": 4}),
        user("sparse", {"a": 1, "b": 3, "c": 5}),
    ]
    original = deepcopy(users)
    training, held_out = split_ratings(users, 0.5, 12)
    assert (training, held_out) == split_ratings(list(reversed(users)), 0.5, 12)
    assert users == original
    assert len(held_out) == 4
    by_id = {entry["id"]: entry for entry in training}
    assert all(len(entry["ratings"]) == 3 for entry in training)
    for entry in held_out:
        assert entry["game_id"] not in by_id[entry["user_id"]]["ratings"]
    assert all(entry["user_id"] != "sparse" for entry in held_out)


def test_fewer_than_four_ratings_produces_no_fabricated_metrics():
    result = evaluate_ratings([user("small", {"a": 1, "b": 3, "c": 5})])
    assert result["held_out_rating_count"] == 0
    assert result["collaborative"] == {"prediction_count": 0, "coverage": None, "mae": None}
    assert result["paired_comparison"]["collaborative_mae"] is None
    assert result["split"]["training_only_user_count"] == 1


def test_baseline_coverage_can_exceed_cf_coverage_without_misleading_paired_mae():
    training = [user("target", {"a": 1, "b": 3, "c": 5}), user("only-neighbor", {"d": 4})]
    result = evaluate_split(training, [{"user_id": "target", "game_id": "d", "rating": 5}])
    assert result["collaborative"]["coverage"] == 0.0
    assert result["item_mean_baseline"] == {"prediction_count": 1, "coverage": 1.0, "mae": 1.0}
    assert result["paired_comparison"] == {"rating_count": 0, "collaborative_mae": None, "item_mean_mae": None}


def test_explicit_train_test_overlap_is_rejected():
    with pytest.raises(ValueError, match="Data leakage"):
        evaluate_split([user("u", {"a": 5})], [{"user_id": "u", "game_id": "a", "rating": 5}])


@pytest.mark.parametrize("rating", [True, 0, 6, 4.0, None, "5"])
def test_invalid_ratings_are_rejected_instead_of_silently_evaluated(rating):
    with pytest.raises(ValueError, match="integers from 1 through 5"):
        evaluate_ratings([user("u", {"a": rating})])


def test_duplicate_user_ids_are_rejected():
    with pytest.raises(ValueError, match="Duplicate user"):
        evaluate_ratings([user("u", {}), user("u", {})])


def test_cli_reads_json_and_emits_machine_readable_report(tmp_path):
    input_path = tmp_path / "ratings.json"
    input_path.write_text(json.dumps([user("u", {"a": 1, "b": 3, "c": 5, "d": 4})]))
    completed = subprocess.run(
        [sys.executable, "evaluate.py", str(input_path), "--seed", "7", "--include-predictions"],
        cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, check=True,
    )
    report = json.loads(completed.stdout)
    assert report["held_out_rating_count"] == 1
    assert report["split"]["seed"] == 7
    assert report["collaborative"]["mae"] is None
    assert len(report["predictions"]) == 1
    assert report["predictions"][0]["collaborative_score"] is None


@pytest.mark.parametrize("held_out", [None, {}, (), 7])
def test_malformed_held_out_container_is_rejected_cleanly(held_out):
    with pytest.raises(ValueError, match="Held-out ratings must be a list"):
        evaluate_split([user("u", {})], held_out)


def test_case_records_reproduce_metrics_and_keep_unknown_errors_missing():
    training = [
        user("target", {"a": 1, "b": 3, "c": 5}),
        user("n1", {"a": 1, "b": 3, "c": 5, "d": 5, "e": 1}),
        user("n2", {"a": 1, "b": 3, "c": 5, "d": 4, "e": 2}),
    ]
    held_out = [
        {"user_id": "target", "game_id": "d", "rating": 4},
        {"user_id": "target", "game_id": "e", "rating": 1},
        {"user_id": "target", "game_id": "unseen", "rating": 5},
    ]
    result = evaluate_split(training, held_out, include_predictions=True)
    cases = result["predictions"]
    assert len(cases) == 3
    for model, field in [("collaborative", "collaborative"), ("item_mean_baseline", "item_mean")]:
        errors = [row[field + "_absolute_error"] for row in cases if row[field + "_score"] is not None]
        assert sum(errors) / len(errors) == pytest.approx(result[model]["mae"])
        assert len(errors) / len(cases) == result[model]["coverage"]
        for row in cases:
            if row[field + "_score"] is not None:
                assert row[field + "_absolute_error"] == abs(row[field + "_score"] - row["actual_rating"])
    unknown = next(row for row in cases if row["game_id"] == "unseen")
    assert unknown["collaborative_source"] == "unknown"
    assert unknown["neighbor_count"] == 0
    assert unknown["collaborative_absolute_error"] is None
    assert unknown["item_mean_absolute_error"] is None
    assert all(row["collaborative_source"] != "rated" for row in cases)
    assert "predictions" not in evaluate_split(training, held_out)


def test_changed_test_labels_do_not_change_recorded_predictions_or_neighbor_counts():
    training = [
        user("target", {"a": 1, "b": 3, "c": 5}),
        user("n1", {"a": 1, "b": 3, "c": 5, "d": 5}),
        user("n2", {"a": 1, "b": 3, "c": 5, "d": 5}),
    ]
    first = evaluate_split(training, [{"user_id": "target", "game_id": "d", "rating": 1}], include_predictions=True)
    second = evaluate_split(training, [{"user_id": "target", "game_id": "d", "rating": 5}], include_predictions=True)
    for field in ["collaborative_score", "item_mean_score", "collaborative_source", "neighbor_count"]:
        assert first["predictions"][0][field] == second["predictions"][0][field]
    assert first["predictions"][0]["actual_rating"] != second["predictions"][0]["actual_rating"]


def test_report_exposes_actual_model_settings_and_achieved_split_fraction():
    from app.recommender import MODEL_VERSION, MIN_OVERLAP, MIN_NEIGHBORS
    result = evaluate_ratings([user("u", {"a": 1, "b": 3, "c": 5, "d": 4})])
    assert result["model"]["model_version"] == MODEL_VERSION
    assert result["model"]["minimum_shared_ratings"] == MIN_OVERLAP
    assert result["model"]["minimum_neighbors"] == MIN_NEIGHBORS
    assert result["split"]["requested_test_fraction"] == 0.2
    assert result["split"]["achieved_test_fraction"] == 0.25
    assert evaluate_ratings([])["split"]["achieved_test_fraction"] is None
