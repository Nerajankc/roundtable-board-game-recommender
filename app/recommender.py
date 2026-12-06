"""Deterministic group recommendations from real, explicit member ratings.

Scores are ratings on a five-point scale, not probabilities. An unsupported
prediction stays unknown instead of borrowing an invented preference.
"""

from __future__ import annotations

from math import sqrt
from typing import Any


CATALOG_VERSION = "2026-11-17-v1"
MODEL_VERSION = "user-pearson-majority-2026-11-21-v2"
MIN_OVERLAP = 3
MIN_NEIGHBORS = 2
MAX_NEIGHBORS = 20
SIMILARITY_SHRINKAGE = 5


def _ratings(person: dict[str, Any], game_ids: set[str]) -> dict[str, int]:
    """Ignore missing/invalid observations; zero never means an unrated game."""
    return {
        game_id: rating
        for game_id, rating in person.get("ratings", {}).items()
        if game_id in game_ids and type(rating) is int and 1 <= rating <= 5
    }


def _mean(ratings: dict[str, int]) -> float:
    return sum(ratings.values()) / len(ratings) if ratings else 0.0


def similarity_details(left: dict[str, int], right: dict[str, int]) -> dict[str, Any]:
    """Explain Pearson similarity for two validated integer rating vectors.

    This helper exposes shared item IDs for a deliberate teaching example.
    The application must not return it for private community profiles. Shared
    group snapshots use only the aggregate prediction explanation below.
    """
    shared = sorted(left.keys() & right.keys())
    overlap = len(shared)
    # Equivalent Pearson formula using integer sums. Computing centered
    # floating-point products can turn an exact zero correlation into a tiny
    # positive number; two such unrelated users must not become neighbors.
    left_values = [left[game] for game in shared]
    right_values = [right[game] for game in shared]
    left_sum, right_sum = sum(left_values), sum(right_values)
    covariance = (
        overlap * sum(a * b for a, b in zip(left_values, right_values))
        - left_sum * right_sum
    )
    left_variance = (
        overlap * sum(value * value for value in left_values) - left_sum * left_sum
    )
    right_variance = (
        overlap * sum(value * value for value in right_values) - right_sum * right_sum
    )
    scaled_denominator = sqrt(left_variance * right_variance)
    correlation = (
        max(-1.0, min(1.0, covariance / scaled_denominator))
        if scaled_denominator else None
    )
    if overlap < MIN_OVERLAP:
        reason = "insufficient_overlap"
    elif correlation is None:
        reason = "constant_shared_ratings"
    elif correlation <= 0:
        reason = "non_positive_correlation"
    else:
        reason = "positive_similarity"
    weight = (
        correlation * overlap / (overlap + SIMILARITY_SHRINKAGE)
        if reason == "positive_similarity" else 0.0
    )
    return {
        "overlap": overlap,
        "shared_game_ids": shared,
        "left_shared_mean": left_sum / overlap if overlap else None,
        "right_shared_mean": right_sum / overlap if overlap else None,
        "centered_product_sum": covariance / overlap if overlap else None,
        "left_squared_sum": left_variance / overlap if overlap else None,
        "right_squared_sum": right_variance / overlap if overlap else None,
        "denominator": scaled_denominator / overlap if overlap else None,
        "pearson": correlation,
        "weight": weight,
        "reason": reason,
    }


def _similarity(left: dict[str, int], right: dict[str, int]) -> float:
    """Positive, overlap-shrunk Pearson correlation on co-rated games only."""
    return similarity_details(left, right)["weight"]


def recommend(
    games: list[dict[str, Any]],
    members: list[dict[str, Any]],
    community: list[dict[str, Any]],
    constraints: dict[str, Any],
    *,
    include_explanations: bool = False,
) -> dict[str, Any]:
    """Rank eligible games by supported fans, dislikes, coverage, then mean.

    Explicit ratings override collaborative estimates. Each candidate may use
    up to twenty positive neighbors with three shared ratings, and a prediction
    requires two distinct neighbors. Unknown members never count as fans.
    Optional explanations expose aggregate arithmetic without neighbor names,
    identifiers, individual ratings, or rating histories.
    """
    game_ids = {game["id"] for game in games}
    member_ratings = [_ratings(member, game_ids) for member in members]

    # A repeated community entry must not manufacture a second neighbor.
    people = {}
    for person in community:
        if person["id"] not in people:
            ratings = _ratings(person, game_ids)
            people[person["id"]] = (person, ratings, _mean(ratings))

    # Similarities depend on users, not candidate games; compute them once.
    neighborhoods = []
    for member, ratings in zip(members, member_ratings):
        neighbors = []
        for person, other_ratings, other_mean in people.values():
            if person["id"] == member["id"]:
                continue
            weight = _similarity(ratings, other_ratings)
            if weight > 0:
                neighbors.append((weight, str(person["id"]), other_ratings, other_mean))
        neighbors.sort(key=lambda neighbor: (-neighbor[0], neighbor[1]))
        neighborhoods.append(neighbors)

    player_count = len(members)
    max_minutes = constraints.get("max_minutes", 90)
    owned_only = constraints.get("owned_only", False)
    available = set(constraints.get("available_game_ids", []))
    avoid_dislikes = constraints.get("avoid_dislikes", False)
    recommendations = []

    for game in games:
        game_id = game["id"]
        if not game["min_players"] <= player_count <= game["max_players"]:
            continue
        if game["max_minutes"] > max_minutes:
            continue
        if owned_only and game_id not in available:
            continue
        if avoid_dislikes and any(
            game_id in ratings and ratings[game_id] <= 2 for ratings in member_ratings
        ):
            continue

        scores = []
        known_fans = estimated_fans = dislikes = 0
        for index, member in enumerate(members):
            ratings = member_ratings[index]
            score = None
            source = "unknown"
            neighbor_count = 0
            qualifying_count = 0
            total_weight = weighted_deviation = prediction = clamped = None
            user_mean = _mean(ratings) if ratings else None
            if game_id in ratings:
                score = float(ratings[game_id])
                source = "rated"
                known_fans += score >= 4
                dislikes += score <= 2
            else:
                eligible_neighbors = [
                    neighbor
                    for neighbor in neighborhoods[index]
                    if game_id in neighbor[2]
                ]
                qualifying_count = len(eligible_neighbors)
                neighbors = eligible_neighbors[:MAX_NEIGHBORS]
                if len(neighbors) >= MIN_NEIGHBORS:
                    total_weight = sum(neighbor[0] for neighbor in neighbors)
                    weighted_deviation = sum(
                        weight * (other_ratings[game_id] - other_mean)
                        for weight, _, other_ratings, other_mean in neighbors
                    )
                    prediction = user_mean + weighted_deviation / total_weight
                    clamped = min(5.0, max(1.0, prediction))
                    score = round(clamped, 6)
                    source = "collaborative"
                    neighbor_count = len(neighbors)
                    estimated_fans += score >= 4
            member_score = {
                "id": member["id"],
                "display_name": member["display_name"],
                "color": member["color"],
                "score": score,
                "source": source,
                "neighbor_count": neighbor_count,
            }
            if include_explanations:
                member_score["explanation"] = {
                    "source": source,
                    "reason": {
                        "rated": "explicit_rating",
                        "collaborative": "supported_collaborative_prediction",
                        "unknown": "insufficient_neighbors",
                    }[source],
                    "user_mean": user_mean,
                    "user_rating_count": len(ratings),
                    "qualifying_neighbor_count": qualifying_count,
                    "used_neighbor_count": neighbor_count,
                    "weight_sum": total_weight,
                    "weighted_deviation_sum": weighted_deviation,
                    "raw_prediction": prediction,
                    "clamped_prediction": clamped,
                    "final_score": score,
                    "min_overlap": MIN_OVERLAP,
                    "min_neighbors": MIN_NEIGHBORS,
                    "max_neighbors": MAX_NEIGHBORS,
                    "shrinkage": SIMILARITY_SHRINKAGE,
                }
            scores.append(member_score)

        supported = [member["score"] for member in scores if member["score"] is not None]
        coverage = len(supported)
        recommendations.append(
            {
                "game_id": game_id,
                "fan_count": known_fans + estimated_fans,
                "known_fan_count": known_fans,
                "estimated_fan_count": estimated_fans,
                "dislike_count": dislikes,
                "coverage": coverage,
                "unknown_count": player_count - coverage,
                "mean_score": round(sum(supported) / coverage, 6) if coverage else None,
                "members": scores,
                "preliminary": coverage < player_count,
            }
        )

    recommendations.sort(
        key=lambda candidate: (
            -candidate["fan_count"],
            candidate["dislike_count"],
            -candidate["coverage"],
            -(candidate["mean_score"] or 0.0),
            candidate["game_id"],
        )
    )
    return {
        "catalog_version": CATALOG_VERSION,
        "model_version": MODEL_VERSION,
        "eligible_count": len(recommendations),
        "recommendations": recommendations,
        "method": "majority",
    }
