# 1 / System and formulas

**Roundtable: technical presentation guide**  
Nirajan KC & Sadiksha Pradhan | Simple-English study notes

> **Start with this:** "Roundtable predicts missing individual game ratings using user-based collaborative filtering. It combines actual ratings and supported predictions to recommend games for a group."

## What happens inside the app?

1. **Collect ratings.** People rate games from 1 to 5. SQLite stores users, ratings, rooms and results. Think of ratings as a matrix: rows are people and columns are games. Empty means unknown, not zero or dislike.
2. **Prepare the room.** Members join with a code. Everyone expected must join, mark ready and have at least three current ratings. The host sets time, seats and optional availability/dislike restrictions.
3. **Run Python.** The HTML/CSS/JavaScript frontend requests results from the FastAPI backend. Python reads ratings from the whole app community. Similar users outside the room can help predict.
4. **Predict and rank.** Filter games by room restrictions. Keep actual ratings; estimate missing ones only with enough evidence. Combine member scores using page 2's ranking rule.
5. **Show results.** The backend returns structured data (JSON) for browser charts. Saved results include calculations; relevant changes mark results stale and require regeneration.

## The algorithm: user-based collaborative filtering

**Core assumption:** People who agreed on earlier games may agree again. A **neighbor** is a user with similar rating patterns. People's ratings, not game descriptions, drive the predictions.

**1. Pearson correlation compares taste.** On games both people rated, subtract each person's shared-game average. Call the centered values **a** and **b**. **Σ** means "add across shared games."

> **Similarity = Σ(a × b) / √[Σ(a²) × Σ(b²)]**

Pearson compares above-average and below-average preferences, helping account for strict and generous raters. +1 means matching patterns; 0 means no linear agreement; -1 means opposite patterns. Require **at least 3 shared games** and **positive** correlation. Constant shared ratings make correlation undefined; exclude that pair.

**2. Reduce the influence of small overlaps.** Let **n** be the number of shared games.

> **Neighbor weight = similarity × n / (n + 5)**

More shared evidence gives less reduction. The setting 5 is not proven optimal. Choose the strongest **up to 20** eligible neighbors who rated the target game. Require **at least 2 distinct neighbors**; otherwise return unknown. A user cannot be their own neighbor.

**3. Estimate the missing rating.** **μu** is the target user's average; **μv** is a neighbor's average, now over **all their observed catalog ratings**. Here Σ adds across selected neighbors.

> **Prediction = μu + Σ[weight × (neighbor's game rating - μv)] / Σweight**

Subtract μv to measure enthusiasm above the neighbor's usual level. Stronger matches get more weight. Divide by total weight, then add μu to use the target user's scale. **min(5, max(1, prediction))** limits the answer to 1-5. Actual ratings always override predictions.

<!-- PAGEBREAK -->

# 2 / Worked example and group ranking

**Fictional teaching data.** Predict Alex's E rating. A-E establish taste; only B-E are available. Mean = observed rating sum / observed rating count.

| Person | A | B | C | D | E | Overall mean |
| --- | --- | --- | --- | --- | --- | --- |
| Alex | 1 | 3 | 3 | 5 | Unknown | 3.0 |
| Maya | 1 | 4 | 3 | 4 | 5 | 3.4 |
| Sam | 2 | 4 | 4 | 5 | 5 | 4.0 |
| Lee | 5 | 3 | 3 | 1 | 1 | 2.6 |

## A. Find people with a similar taste

Alex and Maya share A-D; both shared means are 3. Centered ratings: Alex **[-2, 0, 0, 2]**; Maya **[-2, 1, 0, 1]**. Multiply matching positions and add: 4 + 0 + 0 + 2 = **6**. Squared sums are **8** and **6**.

> **Pearson(Alex, Maya) = 6 / √(8 × 6) = 0.866025**  
> **Maya's weight = 0.866025 × 4 / (4 + 5) = 0.384900**

| Neighbor | Shared-game mean | Pearson | Weight | E rating - overall mean |
| --- | --- | --- | --- | --- |
| Maya | 3.00 | 0.866025 | 0.384900 | 5 - 3.4 = 1.6 |
| Sam | 3.75 | 0.973329 | 0.432590 | 5 - 4.0 = 1.0 |
| Lee | 3.00 | -1.000000 | 0 | Excluded as neighbor |

Lee's opposite taste excludes him as Alex's neighbor, **not as a group member**. Note Maya's two means: **3.0 for Pearson; 3.4 for prediction**.

## B. Calculate Alex's missing score

> **Prediction ≈ 3 + [0.384900 × 1.6 + 0.432590 × 1.0] / (0.384900 + 0.432590)**  
> **= 3 + 1.048431 / 0.817491 ≈ 4.28 out of 5**

Full precision gives **4.282499**, rounded; clipping changes nothing. Why not 5? Transfer each neighbor's enthusiasm above their usual level, then add Alex's average. Both overlaps equal 4 here, so the common shrinkage factor cancels; it matters when overlaps differ.

## C. Turn individual scores into a group recommendation

**Fans = count of members with a known or predicted score ≥4.** Rank by **most fans → fewest actual dislikes (1-2) → most supported scores → highest supported mean → game ID**. Later rules only break ties; this is not one blended score.

| Game | Known + estimated fans | Actual dislikes | Supported | Mean / 5 |
| --- | --- | --- | --- | --- |
| E | 2 + 1 = 3 | 1 | 4/4 | 3.820625 |
| D | 3 + 0 = 3 | 1 | 4/4 | 3.750000 |
| B | 2 + 0 = 2 | 0 | 4/4 | 3.500000 |
| C | 1 + 0 = 1 | 0 | 4/4 | 3.250000 |

E's mean: **(4.282499 + 5 + 5 + 1) / 4 = 3.820625**, rounded. E wins the mean tie-break. "Avoid dislikes" removes E and D (Lee's 1-star ratings); B wins.

**Chart:** Blue = actual rating ≥4. Brown/orange stripes = supported prediction ≥4 for an unrated game. Unknowns count neither as fans nor in averages. **3/4 fans counts members, not 75% confidence.**

<!-- PAGEBREAK -->

# 3 / Evidence and questions to expect

## What the evaluation proves

The **synthetic test** used **24 users, 20 games, 335 ratings**. It hid 58 ratings and calculated from the remaining 277. Removing test ratings before all similarities, means and baselines prevents seeing the answers. The requested split was 20%; per-user rounding gave about 17.3%.

> **MAE = Σ|predicted rating - actual rating| / number of predicted test cases**  
> **Coverage = predicted test cases / all test cases × 100%**

**MAE** is mean absolute error in rating points; lower is better. On the **same 56 cases**, CF scored **0.654** versus **1.438** for the baseline: each game's training-data average. Predicting 4.2 for an actual 5 has error 0.8. MAE is easy to interpret; RMSE penalizes large errors more but is not reported here.

**Coverage = 56/58 × 100 = 96.55%.** Two cases lacked evidence. This is prediction availability, not accuracy. Synthetic taste groups favor CF. Results demonstrate calculations, not real-player accuracy or group satisfaction.

## Likely questions, with answers you can say aloud

**1. Prediction or recommendation?** Both. Prediction estimates a missing individual rating. Recommendation filters and orders games for the group. A recommender can contain a predictive model.

**2. Different from clustering or classification?** Clustering forms similar groups; classification predicts categories. We predict numeric ratings, then use a fixed ≥4 rule to count fans. There is no separately trained classifier. People join rooms themselves; rooms are not learned clusters.

**3. Where is training?** This is memory-based CF. Stored ratings are its examples; it computes neighbors when needed. It does not learn neural-network weights or require a separate fit() step.

**4. Why Pearson instead of cosine?** Pearson centers shared ratings to account for strict and generous raters. Raw cosine compares vector directions without that centering. Cosine is an alternative, not implemented here.

**5. Why 3, 2, 20, 5 and 4?** Three shared games and two neighbors require evidence; 20 caps contributions; 5 controls shrinkage; 4 defines a fan. These design choices are not tuned or proven optimal.

**6. What if a user or game is new?** Insufficient overlap or neighbors leaves scores unknown: the cold-start problem. Three ratings allow participation but do not guarantee predictions.

**7. Why ignore negative neighbors?** This design uses positive agreement as evidence. Another design could use opposite tastes. The excluded neighbor's own group rating still counts.

**8. Does 4.28/5 mean an 85.6% chance of enjoyment?** No. It estimates a rating, not a calibrated probability. Likewise, 96.55% coverage is not accuracy.

**9. Can the winner disappoint someone?** Yes; majority ranking can overlook a minority. The optional filter removes games with any member's actual 1-2 rating. Predicted dislikes do not activate it.

**10. How can you prove it works?** Show the Python trace or Model Lab. Remove Sam's E rating in the teaching example: Alex has one eligible neighbor for E, so his E score becomes unknown. App and export call the same recommend() function.

**11. Limits and improvements?** Sparse ratings, changing tastes, dishonest ratings and minority dissatisfaction. Next: real-user data, settings tuned on separate validation data, method comparisons and satisfaction measured after play.

**Code to point to:** app/main.py: API/SQLite; app/recommender.py: similarities, predictions, ranking; evaluate.py: holdout tests. Evidence: academic-evidence/CALCULATIONS.md and teaching-report.json. Calculations reproduced November 30, 2026.
