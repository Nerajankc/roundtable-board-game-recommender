"""Offline rating holdout evaluation for Roundtable's actual recommender.

Input JSON is a list of users, for example:
[{"id": "alice", "ratings": {"azul": 5, "codenames": 4}}]
Optional display_name and color fields are accepted. Ratings must be integers
from 1 through 5. Each user ID must be unique. Omit unrated games entirely.

Run: python evaluate.py ratings.json --test-fraction 0.2 --seed 42 --include-predictions
The JSON report contains coverage and MAE, not invented accuracy percentages.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any

from app.recommender import (
    CATALOG_VERSION,
    MAX_NEIGHBORS,
    MIN_NEIGHBORS,
    MIN_OVERLAP,
    MODEL_VERSION,
    SIMILARITY_SHRINKAGE,
    recommend,
)


MIN_TRAIN_RATINGS = 3


def _rating(value: Any) -> int:
    if type(value) is not int or not 1 <= value <= 5:
        raise ValueError("Ratings must be integers from 1 through 5; omit unrated games.")
    return value


def _identifier(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a nonempty string.")
    return value


def _users(records: Any) -> list[dict[str, Any]]:
    if not isinstance(records, list):
        raise ValueError("Input JSON must be a list of user objects.")
    users = []
    seen = set()
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Each user must be an object containing id and ratings.")
        user_id = _identifier(record.get("id"), "User id")
        if user_id in seen:
            raise ValueError(f"Duplicate user id: {user_id}")
        seen.add(user_id)
        ratings = record.get("ratings")
        if not isinstance(ratings, dict):
            raise ValueError(f"User {user_id} must have a ratings object.")
        validated = {
            _identifier(game_id, "Game id"): _rating(value)
            for game_id, value in ratings.items()
        }
        users.append(
            {
                "id": user_id,
                "display_name": record.get("display_name") or user_id,
                "color": record.get("color") or "#47685B",
                "ratings": dict(sorted(validated.items())),
            }
        )
    return sorted(users, key=lambda user: user["id"])


def split_ratings(
    users: list[dict[str, Any]], test_fraction: float = 0.2, seed: int = 42
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Hold out real ratings while retaining three observations per tested user.

    Users with fewer than four ratings remain training-only. Every test rating
    is removed before any prediction is made, including when its user is a
    potential neighbor of another test user.
    """
    if isinstance(test_fraction, bool) or not isinstance(test_fraction, (int, float)):
        raise ValueError("test_fraction must be a number strictly between 0 and 1.")
    if not 0 < test_fraction < 1:
        raise ValueError("test_fraction must be strictly between 0 and 1.")
    if type(seed) is not int:
        raise ValueError("seed must be an integer.")
    training = _users(users)
    rng = random.Random(seed)
    held_out = []
    for user in training:
        game_ids = sorted(user["ratings"])
        if len(game_ids) <= MIN_TRAIN_RATINGS:
            continue
        count = min(
            len(game_ids) - MIN_TRAIN_RATINGS,
            max(1, int(len(game_ids) * test_fraction)),
        )
        for game_id in sorted(rng.sample(game_ids, count)):
            held_out.append(
                {
                    "user_id": user["id"],
                    "game_id": game_id,
                    "rating": user["ratings"].pop(game_id),
                }
            )
    return training, held_out


def _metrics(errors: list[float], total: int) -> dict[str, Any]:
    return {
        "prediction_count": len(errors),
        "coverage": len(errors) / total if total else None,
        "mae": sum(errors) / len(errors) if errors else None,
    }


def evaluate_split(
    training_users: list[dict[str, Any]], held_out: list[dict[str, Any]],
    *, include_predictions: bool = False,
) -> dict[str, Any]:
    """Evaluate a pre-split dataset, rejecting user-item overlap with training."""
    if not isinstance(held_out, list):
        raise ValueError("Held-out ratings must be a list of rating objects.")
    if type(include_predictions) is not bool:
        raise ValueError("include_predictions must be a boolean.")
    training = _users(training_users)
    by_id = {user["id"]: user for user in training}
    tests = []
    seen = set()
    for entry in held_out:
        if not isinstance(entry, dict):
            raise ValueError("Each held-out rating must be an object.")
        user_id = _identifier(entry.get("user_id"), "Held-out user id")
        game_id = _identifier(entry.get("game_id"), "Held-out game id")
        rating = _rating(entry.get("rating"))
        if user_id not in by_id:
            raise ValueError(f"Held-out user is absent from training profiles: {user_id}")
        pair = (user_id, game_id)
        if pair in seen:
            raise ValueError("Duplicate held-out user/game pair.")
        seen.add(pair)
        if game_id in by_id[user_id]["ratings"]:
            raise ValueError("Data leakage: held-out user/game pair is still in training.")
        tests.append({"user_id": user_id, "game_id": game_id, "rating": rating})
    tests.sort(key=lambda entry: (entry["user_id"], entry["game_id"]))

    item_ratings: dict[str, list[int]] = {}
    for user in training:
        for game_id, rating in user["ratings"].items():
            item_ratings.setdefault(game_id, []).append(rating)
    item_means = {
        game_id: sum(ratings) / len(ratings)
        for game_id, ratings in item_ratings.items()
    }

    # Evaluate rating prediction independently of party size and session length.
    # Item identities define candidates; held-out rating values never enter the
    # model or these neutral eligibility fields. All training items remain in
    # the registry so user means and shared-rating comparisons remain intact.
    game_ids = set(item_ratings) | {entry["game_id"] for entry in tests}
    games = [
        {"id": game_id, "min_players": 1, "max_players": 1, "max_minutes": 1}
        for game_id in sorted(game_ids)
    ]
    predictions = {}
    for user_id in sorted({entry["user_id"] for entry in tests}):
        result = recommend(
            games,
            [by_id[user_id]],
            training,
            {"max_minutes": 360, "owned_only": False, "avoid_dislikes": False},
        )
        predictions[user_id] = {
            candidate["game_id"]: candidate["members"][0]
            for candidate in result["recommendations"]
        }

    cf_errors = []
    baseline_errors = []
    paired_cf_errors = []
    paired_baseline_errors = []
    case_records = []
    for entry in tests:
        estimate = predictions[entry["user_id"]][entry["game_id"]]
        if estimate["source"] == "rated":
            raise RuntimeError("Held-out observation leaked into the recommender.")
        cf_score = estimate["score"] if estimate["source"] == "collaborative" else None
        baseline_score = item_means.get(entry["game_id"])
        actual = entry["rating"]
        if cf_score is not None:
            cf_errors.append(abs(cf_score - actual))
        if baseline_score is not None:
            baseline_errors.append(abs(baseline_score - actual))
        if cf_score is not None and baseline_score is not None:
            paired_cf_errors.append(abs(cf_score - actual))
            paired_baseline_errors.append(abs(baseline_score - actual))
        if include_predictions:
            case_records.append({
                "user_id": entry["user_id"],
                "game_id": entry["game_id"],
                "actual_rating": actual,
                "collaborative_score": cf_score,
                "collaborative_source": estimate["source"],
                "neighbor_count": estimate["neighbor_count"],
                "item_mean_score": baseline_score,
                "collaborative_absolute_error": abs(cf_score - actual) if cf_score is not None else None,
                "item_mean_absolute_error": abs(baseline_score - actual) if baseline_score is not None else None,
            })

    total = len(tests)
    report = {
        "model": {
            "algorithm": "user_based_mean_centered_pearson",
            "model_version": MODEL_VERSION,
            "catalog_version": CATALOG_VERSION,
            "minimum_shared_ratings": MIN_OVERLAP,
            "minimum_neighbors": MIN_NEIGHBORS,
            "maximum_neighbors": MAX_NEIGHBORS,
            "similarity_shrinkage": SIMILARITY_SHRINKAGE,
        },
        "training_user_count": len(training),
        "training_rating_count": sum(len(user["ratings"]) for user in training),
        "held_out_rating_count": total,
        "tested_user_count": len({entry["user_id"] for entry in tests}),
        "collaborative": _metrics(cf_errors, total),
        "item_mean_baseline": _metrics(baseline_errors, total),
        "paired_comparison": {
            "rating_count": len(paired_cf_errors),
            "collaborative_mae": sum(paired_cf_errors) / len(paired_cf_errors) if paired_cf_errors else None,
            "item_mean_mae": sum(paired_baseline_errors) / len(paired_baseline_errors) if paired_baseline_errors else None,
        },
        "notes": [
            "MAE is reported only where a model produced a supported prediction; lower is better.",
            "Coverage is supported predictions divided by all held-out ratings; null means no test ratings.",
            "The item-mean baseline uses training ratings only and abstains on unseen items.",
            "Paired MAE compares models on the same supported held-out observations.",
            "This evaluates individual rating prediction, not group satisfaction or ranking quality.",
        ],
    }
    if include_predictions:
        report["predictions"] = case_records
    return report


def evaluate_ratings(
    users: list[dict[str, Any]], test_fraction: float = 0.2, seed: int = 42,
    *, include_predictions: bool = False,
) -> dict[str, Any]:
    training, held_out = split_ratings(users, test_fraction, seed)
    result = evaluate_split(training, held_out, include_predictions=include_predictions)
    tested = {entry["user_id"] for entry in held_out}
    result["split"] = {
        "method": "random_per_user_rating_holdout",
        "requested_test_fraction": test_fraction,
        "seed": seed,
        "minimum_training_ratings_per_tested_user": MIN_TRAIN_RATINGS,
        "training_only_user_count": sum(user["id"] not in tested for user in training),
        "input_rating_count": result["training_rating_count"] + result["held_out_rating_count"],
    }
    total = result["split"]["input_rating_count"]
    result["split"]["achieved_test_fraction"] = len(held_out) / total if total else None
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ratings_json", type=Path, help="JSON list of users and their real 1–5 ratings")
    parser.add_argument("--test-fraction", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--include-predictions", action="store_true",
        help="Include each held-out case and its scores/errors for reproducible calculations and graphs",
    )
    args = parser.parse_args()
    try:
        users = json.loads(args.ratings_json.read_text(encoding="utf-8"))
        result = evaluate_ratings(
            users, args.test_fraction, args.seed,
            include_predictions=args.include_predictions,
        )
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
