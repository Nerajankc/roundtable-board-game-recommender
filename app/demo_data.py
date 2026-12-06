"""Fixed synthetic data for demonstrating the evaluation pipeline.

These are generated preferences, not ratings collected from real people. The
generator intentionally contains four taste families, which is a favorable
assumption for collaborative filtering. Its measured errors cannot establish
real-world recommendation quality. Generation rules and seeds were selected
before measuring the outcome; they are not tuned to improve the report.
"""

from __future__ import annotations

import random


GENERATION_SEED = 20261121
SPLIT_SEED = 42


def synthetic_users():
    """Return 24 fictional profiles over 20 abstract items, with missing values.

    Item family cycles through 0–3. Each player prefers their own family (5),
    likes the next family (4), is less interested in the third (2), and dislikes
    the fourth (1). A seeded personal rating tendency and independent item
    noise each take values -1, 0, or 1. Scores are clipped to the 1–5 scale.
    Each rating is observed independently with probability 0.7. Missing values
    are omitted entirely. No minimum-overlap rule is imposed on the data.
    """
    rng = random.Random(GENERATION_SEED)
    users = []
    base_scores = (5, 4, 2, 1)
    for index in range(24):
        preferred_family = index % 4
        tendency = rng.choices((-1, 0, 1), weights=(1, 6, 1))[0]
        ratings = {}
        for item in range(20):
            family_offset = (item % 4 - preferred_family) % 4
            noise = rng.choices((-1, 0, 1), weights=(1, 6, 1))[0]
            observed = rng.random() < 0.7
            if observed:
                ratings[f"synthetic-game-{item + 1:02d}"] = max(
                    1, min(5, base_scores[family_offset] + tendency + noise)
                )
        users.append({
            "id": f"synthetic-player-{index + 1:02d}",
            "display_name": f"Fictional player {index + 1}",
            "color": "#47685B",
            "ratings": ratings,
        })
    return users
