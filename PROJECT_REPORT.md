# Roundtable: A Group Game Recommender Using Collaborative Filtering

## Project purpose and connection to the assignment

Roundtable helps people choose a game for a shared session. Each person creates
a profile and rates games from 1 to 5. People join a group, indicate readiness,
and receive game recommendations based on their individual ratings and, when
enough shared evidence exists, ratings from similar users.

The project addresses all five parts of the supplied question:

| Question component | Project demonstration |
| --- | --- |
| What is a recommender system? | Rank eligible games for a particular group using its members' preferences. |
| How does it differ from customer/product clustering? | Compute similarities between users to estimate preferences; do not merely assign users or games to clusters. |
| How does it differ from classification or predictive modeling? | Produce a personalized ranked decision aid; use rating prediction as one component of that task. |
| Outline one collaborative filtering method and explain why it works. | Implement user-based, mean-centered Pearson nearest-neighbor collaborative filtering. |
| Discuss practical limitations. | Expose unknown scores, sparse overlap, cold start, disagreement, and limits of offline validation. |

The algorithm description below reflects `app/recommender.py`, including its
current constants, eligibility filters, evidence rules, and sorting order.

## 1. What a recommender system does

A recommender system selects or orders items according to their expected
relevance to a particular user or group. Its output depends on who receives
the recommendations, which items are available, and the intended objective.

In Roundtable, users are people, items are games, and interactions are explicit
1–5 ratings. The objective is to favor games that more group members are
expected to enjoy, subject to group size, available time, and optional
availability and dislike constraints. Existing favorites remain eligible:
choosing a game together can legitimately include games already played.

The application produces estimates of ratings, not calibrated probabilities
that someone will enjoy a game. A score of 4.5 is on the five-point rating
scale; it does not mean a 90% chance of enjoyment.

## 2. Difference from customer or product clustering

Customer clustering groups users with similar characteristics or behaviors.
Product clustering groups items with similar attributes or interaction
patterns. A cluster assignment describes structure in the data, but it does
not by itself specify the best item for a particular person or group.

Roundtable does not assign permanent clusters. It compares each member with
individual users who share rated games, estimates missing ratings from suitable
neighbors, and ranks games for the current group. Changing the group can change
the recommended order even when the catalog is unchanged.

Clustering and recommendation are not mutually exclusive. A different design
could use clusters to find candidate neighbors or candidate items. Clustering
would then support the recommendation task; it would not replace its final
preference estimation, constraints, and ranking decisions.

## 3. Difference from classification and predictive modeling

Classification predicts a discrete label, such as “likes this game” versus
“does not like this game.” Regression predicts a numerical value, such as a
rating. Recommendation is the broader task of choosing or ranking items for
an intended recipient.

These categories overlap. Recommender systems can use classifiers, regression
models, or other predictive methods internally. Roundtable predicts missing
ratings and uses a fixed threshold of 4 to count expected fans. It does not
train a separate binary classifier.

The complete recommendation requires more than a rating prediction: it applies
game eligibility constraints, preserves explicit ratings, handles unsupported
predictions, combines evidence across group members, and orders candidates.
Consequently, low rating prediction error alone would not establish that the
group ranking produces satisfying game nights.

## 4. Implemented collaborative filtering method

### Observations and means

Let `r(u,i)` be user `u`'s observed rating for game `i`. Missing ratings are
unobserved values, not zero and not evidence of dislike. Only integer ratings
from 1 through 5 for registered game IDs are used by the recommender; Boolean
values are not accepted as integer observations.

Let `I(u,v)` be the games rated by both users `u` and `v`. A pair must share at
least three games before similarity is considered.

### Similarity

Pearson correlation is computed using the two users' means over their shared
games:

```text
mu_shared(u,v) = mean of r(u,j), for j in I(u,v)

pearson(u,v) =
  sum[(r(u,j) - mu_shared(u,v)) * (r(v,j) - mu_shared(v,u))]
  -----------------------------------------------------------------
  sqrt(sum[(r(u,j) - mu_shared(u,v))²]
       * sum[(r(v,j) - mu_shared(v,u))²])
```

All sums in this expression are over `I(u,v)`. A zero denominator means the
correlation is undefined; that pair is excluded. Zero and negative correlations
are also excluded in this implementation.

Positive correlation is reduced when it rests on limited overlap:

```text
n = number of shared rated games
weight(u,v) = pearson(u,v) * n / (n + 5)
```

This shrinkage makes a correlation based on three shared games weaker than an
equal correlation supported by more games. It is a heuristic, not a statistical
confidence guarantee.

### Target-specific neighbors and prediction

For candidate game `i`, choose at most 20 highest-weight neighbors who actually
rated `i`. Tied weights are ordered by user ID for reproducibility. A user never
serves as their own neighbor; duplicate community entries cannot supply extra
neighbors. At least two distinct qualifying neighbors are required.

Let `mean(u)` be user `u`'s mean over all their valid observed catalog ratings,
not merely the overlap used in the Pearson calculation. Then:

```text
predicted_rating(u,i) =
  clamp(
    mean(u) + sum[weight(u,v) * (r(v,i) - mean(v))]
              / sum[weight(u,v)],
    1, 5
  )
```

The sums are over the selected neighbors who rated `i`. The implementation
rounds the clamped prediction to six decimal places. Mean centering accounts
for differences in how generously users tend to rate games.

An explicit rating always overrides a prediction. If there are fewer than two
qualifying neighbors, the result stays `null` with source `unknown`. The system
does not substitute a fabricated personalized score. Each member's candidate
score identifies its source as `rated`, `collaborative`, or `unknown`.

### Why the method can work

The working assumption is that people who have agreed on several games may
also agree on games only one of them has tried. Shared interaction patterns can
capture preferences that are difficult to describe with catalog tags alone.
Pearson correlation focuses on relative preferences; mean-centered prediction
helps when one person generally awards higher ratings than another.

This assumption is useful only when there is enough meaningful overlap, the
ratings reflect actual preferences, and those preferences transfer to the
candidate game and current setting. Correlation does not establish causation,
and past agreement does not guarantee future agreement.

## Group eligibility and exact ranking

A game is eligible only when:

1. The group member count is within the game's supported player range.
2. The game's maximum listed duration does not exceed the selected time limit.
3. If “owned only” is enabled, its ID is in the available-games selection.
4. If dislike avoidance is enabled, no group member explicitly rated it 1 or 2.

A low predicted rating is not treated as an explicit dislike for the hard
filter. Each eligible game receives these group statistics:

- **Known fans:** members who explicitly rated it at least 4.
- **Estimated fans:** members with a supported predicted rating of at least 4.
- **Fans:** known fans plus estimated fans. Unknown members never count.
- **Dislikes:** members who explicitly rated it 1 or 2.
- **Coverage:** members with an explicit or supported predicted rating.
- **Unknowns:** group size minus coverage.
- **Mean score:** mean among covered members only; `null` when coverage is zero.

Candidates are sorted lexicographically, in this exact priority order:

1. More fans.
2. Fewer explicit dislikes.
3. Greater member coverage.
4. Higher mean score among covered members.
5. Game ID ascending, as a deterministic tie breaker.

This means an additional fan takes precedence over a dislike unless dislike
avoidance is enabled. The algorithm prioritizes majority appeal; it does not
guarantee that every member is satisfied or that minority preferences are
protected. Unknowns are neither fans nor dislikes. A result is marked
preliminary whenever at least one member's score is unknown. With no usable
evidence, eligible starter picks are ordered by game ID, not by invented
compatibility or popularity.

Simple averaging alone would not express this objective. For example,
`[5, 5, 2]` and `[4, 4, 4]` both average 4. The first has two fans and one
explicit dislike; the second has three fans and no explicit dislikes.
Roundtable places the second first. Coverage also prevents a mean based on
one known rating from silently appearing equivalent to a mean covering the
whole group, although the majority-first ordering still has tradeoffs.

## 5. Practical limitations

- **Cold start and sparsity:** new users and new games may have too little
  interaction history. Having three ratings is necessary for possible overlap,
  but does not guarantee three shared games or two useful neighbors.
- **Limited or unstable overlap:** even positive correlation can be accidental
  in small samples. Shrinkage reduces influence without proving reliability.
- **Constant rating patterns:** Pearson correlation cannot distinguish taste
  when a user's shared ratings have no variation.
- **Popularity and selection bias:** familiar games attract more ratings and
  therefore more prediction opportunities. Unrated games are not random missing
  observations, and this implementation does not correct exposure bias.
- **Context and changing preferences:** mood, group dynamics, accessibility
  needs, teaching effort, and changing tastes are not modeled by rating
  correlations. Catalog eligibility covers only the implemented constraints.
- **Group fairness:** majority preference can dominate. Optional explicit
  dislike avoidance is useful, but is not a general fairness solution.
- **Uncertainty:** supported predictions can still be wrong. Neighbor count and
  overlap are evidence descriptors, not calibrated probabilities.
- **Scale:** a direct user-neighbor comparison becomes expensive for large
  communities. This prototype favors clarity over large-scale retrieval.
- **Data integrity and privacy:** inaccurate ratings or fabricated accounts can
  distort neighborhoods. Real pilots need informed participation and an
  appropriate way to handle the preference data shared within groups.

## Evaluation: implemented tooling versus evidence still needed

The recommender has 20 unit-test cases covering implementation behavior,
including exact scoring examples, missing data, self exclusion, neighbor
requirements, filters, ranking, and clamping. These tests establish checks on
code behavior; they do not establish empirical recommendation accuracy.
Synthetic examples, test fixtures, and demo interactions are not substitutes
for measurements on real user ratings or real group decisions.

`evaluate.py` provides reproducible offline evaluation on ratings supplied by
the person running it. The input is a JSON list of member objects:

```json
[
  {
    "id": "participant-01",
    "display_name": "Participant 01",
    "ratings": {
      "azul": 5,
      "codenames": 4,
      "splendor": 2,
      "ticket-to-ride": 3
    }
  }
]
```

This is a format example, not collected data or an evaluation result. Use
unique nonempty string IDs, actual game IDs, and integer ratings 1–5. Omit
unrated games. `display_name` and `color` are optional; passwords and session
details are not required. The evaluator can handle any game IDs in the input,
so all real training ratings remain available for similarity calculations.

From the project directory, run:

```bash
python evaluate.py ratings.json --test-fraction 0.2 --seed 42
```

For each user with at least four ratings, the evaluator randomly holds out
`max(1, floor(rating_count * test_fraction))` ratings, capped to retain at least
three training ratings. Users with fewer than four ratings remain training-only.
The achieved fraction can differ from the requested fraction for small profiles.
Input ordering does not change the split when the seed is unchanged.

Every held-out rating is removed globally before any means, similarities, or
predictions are computed. A held-out value is unavailable even when its owner
could be a neighbor for another test user. The evaluator calls the actual
recommender with neutral eligibility metadata so the test measures individual
rating prediction independently of party size or session duration. Item IDs
are used to identify candidates; held-out rating values are never supplied to
the model.

Two models are compared:

- **Collaborative model:** the implemented user-neighbor predictor. Unsupported
  estimates remain unknown.
- **Game-mean baseline:** the average of each game's training ratings, without
  personalization. It also abstains when the game has no training observations.

The JSON report includes:

- **Coverage:** supported predictions divided by all held-out observations.
- **MAE:** mean absolute error on observations for which that model produced
  a prediction. Lower values indicate smaller rating errors on that subset.
- **Paired MAE:** both models' errors restricted to the same observations where
  both produced a prediction, making the error comparison more interpretable.
- Counts of training ratings, held-out ratings, tested users, and users who
  remained training-only.

MAE is `null` when there are no supported predictions. Coverage is `null` when
there are no held-out observations, and zero when test observations exist but
the model cannot predict any. Reporting both coverage and error avoids making
a model that predicts only a few easy cases appear universally accurate.

The random holdout tests reconstruction of existing ratings, not future behavior.
It does not measure ranking quality, calibrated enjoyment probability, or group
satisfaction. A later study should use real participants, report sample sizes
and uncertainty, consider time-based splits when timestamps exist, and measure
how groups respond to the recommended games. Hyperparameter choices should be
tuned using separate validation data rather than repeatedly selecting the best
result on the final test set.

**Current evidence boundary:** no empirical accuracy, improvement over the
baseline, or group-satisfaction result is claimed. Real rating data and an
appropriately designed group pilot remain necessary.
