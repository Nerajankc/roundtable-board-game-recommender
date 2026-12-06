# Roundtable: Reproducible Calculations and Figures

Synthetic teaching data only. Not evidence of real-world recommendation accuracy.

This export calls the same `recommend()` function used by the application. It never reads or changes the app database. All profiles and ratings below are constructed teaching examples.

## Reproduce

```bash
python -m pip install -r requirements-analysis.txt
python analyze_demo.py --output-dir academic-evidence
```

Model version: `user-pearson-majority-2026-11-21-v2`. Catalog version: `2026-11-17-v1`.

## 1. Ratings and missing data

| Player | Game A | Game B | Game C | Game D | Game E |
| --- | --- | --- | --- | --- | --- |
| Alex | 1 | 3 | 3 | 5 | Unknown |
| Maya | 1 | 4 | 3 | 4 | 5 |
| Sam | 2 | 4 | 4 | 5 | 5 |
| Lee | 5 | 3 | 3 | 1 | 1 |

The matrix has 19 explicit ratings. Alex has not rated E. Unknown is not zero. Only B–E are available tonight; A remains useful as learning evidence. Ratings use a 1–5 scale.

## 2. Pearson similarity

For shared games only, center each player's ratings around that player's shared-game mean:

`r(u,v) = Σ[(r_ui − mean_shared_u)(r_vi − mean_shared_v)] / sqrt(Σ(r_ui − mean_shared_u)² × Σ(r_vi − mean_shared_v)²)`

The implementation uses the algebraically equivalent integer covariance formula to avoid rounding an exact zero correlation into a tiny positive similarity. It then uses `weight = r × n/(n + 5)`, requiring at least three shared ratings and positive correlation.

| Neighbor | Shared n | Shared mean | Centered products | Alex squares | Neighbor squares | Pearson r | Weight |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Maya | 4 | 3.000000 | 6.000000 | 8.000000 | 6.000000 | 0.866025 | 0.384900 |
| Sam | 4 | 3.750000 | 6.000000 | 8.000000 | 4.750000 | 0.973329 | 0.432590 |
| Lee | 4 | 3.000000 | -8.000000 | 8.000000 | 8.000000 | -1.000000 | 0.000000 |

Alex's shared mean is 3. Maya's centered ratings are (−2, 1, 0, 1); Alex's are (−2, 0, 0, 2). Their dot product is 6, with squared sums 8 and 6: `r = 6/sqrt(48) = 0.866025...`. Lee's negative correlation is excluded as a neighbor, but Lee remains a group member.

## 3. Estimate Alex's rating for E

Prediction uses each player's mean across all their observed ratings, not just their shared games:

`prediction = target_mean + Σ[weight × (neighbor_target_rating − neighbor_overall_mean)] / Σweight`

| Neighbor | E rating | Overall mean | Weight | Weighted deviation | Eligible |
| --- | --- | --- | --- | --- | --- |
| Maya | 5 | 3.400000 | 0.384900179460 | 0.615840287136 | True |
| Sam | 5 | 4.000000 | 0.432590456349 | 0.432590456349 | True |
| Lee | 1 | 2.600000 | 0.000000000000 | unknown | False |

- Alex's observed-rating mean: **3.000000**.
- Sum of neighbor weights: **0.817490635808**.
- Sum of weighted deviations: **1.048430743484**.
- Raw prediction: **3.000000000000 + 1.048430743484 / 0.817490635808 = 4.282498780488**.
- Clamped prediction: **4.282498780488**. The allowed range is 1–5.
- Returned score, rounded to six decimal places: **4.282499/5**.

Two qualifying neighbors are required; at most 20 are used. An explicit rating overrides an estimate. A predicted rating is not a probability of enjoyment.

## 4. Combine individual scores

Rank order: most strong matches (supported score ≥4), then fewest explicit dislikes (1–2), then greatest coverage, then highest supported mean, then game ID.

| Rank | Game | Known fans | Estimated fans | Dislikes | Supported | Mean |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | E | 2 | 1 | 1 | 4/4 | 3.820625 |
| 2 | D | 3 | 0 | 1 | 4/4 | 3.750000 |
| 3 | B | 2 | 0 | 0 | 4/4 | 3.500000 |
| 4 | C | 1 | 0 | 0 | 4/4 | 3.250000 |

E has member scores 4.282499, 5, 5, and 1. Its mean is `(4.282499 + 5 + 5 + 1)/4 = 3.82062475`, returned as 3.820625. E and D tie on fans, dislikes, and coverage; E wins on mean. This majority-first rule does not guarantee every member likes the winner.

## 5. Edge-case scenarios

### one_neighbor

Sam's rating for E is removed, leaving only Maya as a usable neighbor for Alex on E.

Alex's E score: **unknown**; source: `unknown`. Ranked available games: **D, B, C, E**.

### avoid_dislikes

The group's explicit-dislike filter removes games rated 1 or 2 by any member.

Alex's E score: **4.282499**; source: `collaborative`. Ranked available games: **B, C**.

## 6. Synthetic holdout evaluation

These numbers evaluate a seeded artificial dataset. They validate the evaluation pipeline and its arithmetic, not real-world performance. The generator deliberately includes four stable taste families, a favorable structure that real users may not follow. No settings or seeds are selected to improve this result.

Generation seed: **20261121**. Split seed: **42**. Users: **24**. Items: **20**.

Input ratings: **335**. Training ratings: **277**. Held-out ratings: **58**. Requested test fraction: **20%**. Achieved fraction can differ for small profiles.

All held-out ratings are removed before similarities, user means, and item-mean baselines are calculated. Unknown cases remain in the coverage denominator. MAE uses only supported predictions; paired MAE uses the same test cases for both models.

`MAE = sum(abs(predicted_rating − held_out_rating)) / number_of_supported_predictions`

`Coverage = number_of_supported_predictions / number_of_held_out_ratings`

| Model | Supported / held out | Coverage | Absolute-error sum | MAE on own supported cases |
| --- | --- | --- | --- | --- |
| Collaborative filtering | 56/58 | 0.965517 | 36.619529000000 | 0.653920 |
| Item-mean baseline | 58/58 | 1.000000 | 85.291308399203 | 1.470540 |

Paired case count: **56**. Paired CF absolute-error sum: **36.619529000000**; paired CF MAE: **0.653920**. Paired baseline absolute-error sum: **80.541308399203**; paired baseline MAE: **1.438238**.

Every case, target value, prediction, neighbor count, and absolute error is in `evaluation-cases.csv`. `teaching-report.json` also contains all source ratings, scenario results, model settings, and split settings.

## 7. Figures

### Synthetic walkthrough: 19 ratings and one unknown

![Gray cell is missing data, not a zero rating. Game E is estimated for Alex.](01-ratings-heatmap.png)

Gray cell is missing data, not a zero rating. Game E is estimated for Alex.

### Synthetic walkthrough: two neighbors agree with Alex

![Weights = correlation × shared count / (shared count + 5). Negative correlation is excluded.](02-pearson-similarities.png)

Weights = correlation × shared count / (shared count + 5). Negative correlation is excluded.

### Synthetic walkthrough: ranking separates known and estimated fans

![Order comes from the actual ranking rule. E beats D on mean after their earlier criteria tie.](03-group-strong-matches.png)

Order comes from the actual ranking rule. E beats D on mean after their earlier criteria tie.

### Synthetic holdout: compare error and prediction coverage together

![Generation seed 20261121; split seed 42. Test ratings excluded from all training calculations.](04-evaluation-error-and-coverage.png)

Generation seed 20261121; split seed 42. Test ratings excluded from all training calculations.

### Synthetic holdout: predicted ratings versus hidden test ratings

![Points may overlap; no jitter is added. Unsupported predictions are omitted and counted in coverage.](05-predicted-vs-held-out.png)

Points may overlap; no jitter is added. Unsupported predictions are omitted and counted in coverage.

## What this proves and what remains

The project performs user-based collaborative filtering, uses actual score computations, combines scores into a group ranking, handles missing evidence, and supports reproducible holdout evaluation. The examples and tests do not establish accuracy for real players, ranking quality, or group satisfaction. A real study must collect genuine ratings and feedback, compare baselines, report coverage alongside error, and test satisfaction after play.

## Background sources

- [Resnick et al. (1994): GroupLens collaborative filtering](https://doi.org/10.1145/192844.192905)
- [Herlocker et al. (2004): Recommender evaluation](https://doi.org/10.1145/963770.963772)
