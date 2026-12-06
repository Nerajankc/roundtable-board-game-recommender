# Roundtable: Step-by-Step Calculations

**Goal:** Predict Nirajan's missing rating for Game E, then choose a game for the group. This is fictional teaching data, not evidence of model accuracy. Ratings range from 1 to 5. Games A-E help establish taste; only B-E are available for this example's group selection.

## 1. Start with the ratings people entered

| Player | A | B | C | D | E |
|---|---:|---:|---:|---:|---:|
| Nirajan | 1 | 3 | 3 | 5 | ? |
| Sadiksha | 1 | 4 | 3 | 4 | 5 |
| Tim | 2 | 4 | 4 | 5 | 5 |
| Jim | 5 | 3 | 3 | 1 | 1 |

**Question:** What rating might Nirajan give E? The question mark means he has not rated it. It is missing data, not a zero rating.

## 2. Calculate each person's usual rating

Add the ratings the person provided and divide by their number of rated games. This is the **overall mean**. Ignore missing ratings.

| Player | Calculation | Overall mean |
|---|---|---:|
| Nirajan | (1 + 3 + 3 + 5) / 4 | **3.0** |
| Sadiksha | (1 + 4 + 3 + 4 + 5) / 5 | **3.4** |
| Tim | (2 + 4 + 4 + 5 + 5) / 5 | **4.0** |
| Jim | (5 + 3 + 3 + 1 + 1) / 5 | **2.6** |

**Why?** People use rating scales differently. Tim usually gives higher ratings than Nirajan. These averages help account for that difference when we predict a missing rating.

## 3. Find whose taste matches Nirajan's

Use **Pearson correlation** to compare games that both people rated. Nirajan has rated A-D, so each comparison here uses A-D only. First calculate each person's **shared-game mean**, then subtract it from their shared ratings.

| Player | Shared-game mean | A minus mean | B minus mean | C minus mean | D minus mean |
|---|---:|---:|---:|---:|---:|
| Nirajan | 12 / 4 = 3 | −2 | 0 | 0 | 2 |
| Sadiksha | 12 / 4 = 3 | −2 | 1 | 0 | 1 |
| Tim | 15 / 4 = 3.75 | −1.75 | 0.25 | 0.25 | 1.25 |
| Jim | 12 / 4 = 3 | 2 | 0 | 0 | −2 |

For example, Nirajan's centered A rating is **1 − 3 = −2**.

**Why subtract the mean?** We compare which shared games each person likes above or below their own average, rather than comparing raw ratings alone.

> **Keep the two means separate:** Sadiksha's shared-game mean is **3.0** for Pearson. Her overall mean is **3.4** for the prediction. Shared-game means depend on the pair of people being compared.

<!-- PAGEBREAK -->

# Calculate the Missing Rating

## 3. Continue: calculate Pearson similarity

> **Similarity = Σ(X × Y) / √[ΣX² × ΣY²]**
> X and Y are the centered ratings from page 1. Σ means “add”; ² means “square”; √ means “square root.”

For **Nirajan and Sadiksha**, multiply matching positions and add:

> Σ(X × Y) = (−2 × −2) + (0 × 1) + (0 × 0) + (2 × 1) = **6**
> ΣX² = 4 + 0 + 0 + 4 = **8**; ΣY² = 4 + 1 + 0 + 1 = **6**
> Similarity = 6 / √(8 × 6) ≈ **0.866025**

The denominator normalizes similarity to the range **−1 to +1**. Positive values mean similar patterns; negative values mean opposite patterns.

| Compare with Nirajan | Pearson calculation | Similarity | Neighbor? |
|---|---|---:|---|
| Sadiksha | 6 / √(8 × 6) | 0.866025 | Yes |
| Tim | 6 / √(8 × 4.75) | 0.973329 | Yes |
| Jim | −8 / √(8 × 8) | −1.000000 | No |

Tim's pattern matches Nirajan's more closely. The project uses positive similarities with at least three shared games. **Jim is excluded as Nirajan's prediction neighbor, but remains a group member.**

## 4. Convert similarity into a neighbor weight

> **Weight = Similarity × n / (n + 5)**, where n is the shared-game count.
> Sadiksha: 0.8660254… × 4 / 9 ≈ **0.3849**
> Tim: 0.9733285… × 4 / 9 ≈ **0.4326**

**Why?** Similarity based on fewer shared ratings gets less weight. The 5 controls this reduction; it is a project setting, not a proven best value. Both neighbors share four games here, so the same factor cancels in the weighted average. It changes relative influence when overlap counts differ.

## 5. Predict Nirajan's rating for E

Both neighbors rated E. Calculate how much each liked it above their **overall mean**:

| Neighbor | E rating | Overall mean | Above usual level |
|---|---:|---:|---:|
| Sadiksha | 5 | 3.4 | 5 − 3.4 = **1.6** |
| Tim | 5 | 4.0 | 5 − 4.0 = **1.0** |

> **Prediction = Nirajan's mean + Σ(weight × neighbor deviation) / Σweights**
> Using rounded weights for hand calculation:
> Contributions: 0.3849 × 1.6 = **0.61584**; 0.4326 × 1.0 = **0.4326**
> Sum of contributions = **1.04844**; sum of weights = **0.8175**
> Prediction = 3 + 1.04844 / 0.8175 ≈ 3 + 1.2825 ≈ **4.28 out of 5**

**Why?** Transfer each neighbor's enthusiasm above their usual level, then add Nirajan's baseline. This explains why the prediction is 4.28 instead of directly averaging the neighbors' two 5s.

The app calculates with unrounded weights and returns **4.282499**. The hand result differs slightly before rounding; both display 4.28. Scores are bounded to 1-5, so clipping changes nothing here. **This is an estimated rating, not a probability of enjoyment.**

<!-- PAGEBREAK -->

# Turn Predictions into a Group Choice

## 6. Count how many members are fans of E

A **fan** is a member whose actual rating or supported predicted score is **at least 4 out of 5**. This threshold is the project's rule for a strong match.

| Player | Score for E | Source | Fan? |
|---|---:|---|---|
| Nirajan | 4.282499 | Predicted rating | Yes |
| Sadiksha | 5 | Actual rating | Yes |
| Tim | 5 | Actual rating | Yes |
| Jim | 1 | Actual rating | No |

> **Fans = 2 known fans + 1 estimated fan = 3 out of 4 members**

**Chart meaning:** Sadiksha and Tim appear in the blue known-fan segment. Nirajan appears in the brown/orange striped estimated-fan segment because his game rating was missing and the prediction is at least 4. Jim's actual 1-star rating counts as one dislike.

**Why count fans?** The group wants a game that many members are likely to enjoy. An actual rating takes priority over a prediction. An unsupported unknown score counts neither as a fan nor in the average. **3/4 fans counts people; it does not mean 75% model confidence.**

## 7. Calculate E's group average

Add the supported scores and divide by their count. A supported score is an actual rating or a prediction with enough eligible neighbor evidence.

> Group mean = (4.282499 + 5 + 5 + 1) / 4
> = 15.282499 / 4 = 3.82062475 ≈ **3.820625 out of 5**

**Why?** The average helps break ties between games. Jim stays in the calculation. Excluding him as Nirajan's neighbor does not remove his preference from the group decision.

## 8. Compare games and choose the winner

Games B-E are available in this example. Their results are:

| Game | Fans | Actual dislikes | Supported scores | Group mean |
|---|---:|---:|---:|---:|
| **E** | **3** | 1 | 4/4 | **3.820625** |
| D | 3 | 1 | 4/4 | 3.750000 |
| B | 2 | 0 | 4/4 | 3.500000 |
| C | 1 | 0 | 4/4 | 3.250000 |

**Ranking order:** Most fans → fewest actual dislikes (ratings 1-2) → most supported scores → highest supported mean → game ID. Use each later rule only if the earlier rules tie. This is a sequence of tie-breakers, not one blended score.

For E and D, the first three comparisons tie: three fans, one actual dislike, and four supported scores. E has the higher mean: **3.820625 > 3.750000**, so **E ranks first**.

B has fewer dislikes but only two fans, so it ranks below E and D under the default rule. If **“avoid dislikes”** is enabled, Jim's 1-star ratings remove E and D from consideration. **B then wins.**

