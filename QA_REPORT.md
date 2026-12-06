# Recommendation QA report

Audit date: November 21, 2026.

## Verdict

Roundtable implements a genuine user-based collaborative-filtering recommender. Its Python engine estimates unrated user–game preferences using positive Pearson similarity, overlap weighting, mean-centered neighbor deviations, and a minimum evidence rule. The group layer filters feasible games and ranks them using supported preferences. A neural-network training job is not required for this memory-based method.

The intended classroom flow was verified through both HTTP tests and the browser. This supports using the project as a working college demonstration. It does not establish real-player recommendation accuracy or group satisfaction.

## Bugs found and fixed

| Finding | Consequence | Fix and verification |
| --- | --- | --- |
| Floating-point cancellation could turn exact-zero Pearson correlation into a tiny positive value. | Two unrelated users could incorrectly support a prediction. | Calculate covariance from exact integer sums before division. Regression test requires zero weight and an unknown prediction for the failing vectors. |
| Model and catalog versions were not separately tracked in saved results. | An old snapshot could appear current after recommendation logic changed. | Share version constants and record/check `model_version`; missing or older model versions make a snapshot stale. |
| Ratings for retired catalog items counted toward readiness. | A profile could satisfy the three-rating rule without three current games. | Filter profile, lobby, and readiness counts to the current catalog. Recheck on generation. |
| Separate local demo and normal app would share a cookie name across ports. | Signing into the demo could replace the normal app’s session cookie. | Configurable cookie name; classroom demo uses `rt_classroom_session`. Browser verification proved both sessions coexist. |
| Malformed evaluation input could raise an unhelpful exception. | Invalid held-out datasets failed without a clear validation message. | Explicit type validation and regression tests. |

The global rating revision already invalidated snapshots when a nonmember neighbor changed a rating. That behavior was retained and checked. Snapshot generation and group membership changes already used serialized database transactions.

## Evidence that collaborative filtering is active

1. An HTTP test creates four profiles with the paper’s data, saves ratings, joins a group, marks readiness, and generates results. Alex’s unknown Dixit rating is **4.282499**, source **collaborative**, supported by **two neighbors**.
2. The saved trace reconstructs the result: `3 + 1.048430743484 / 0.817490635808 = 4.282498780488`, rounded to six decimals. It is stored with the snapshot and survives restart.
3. A personalization test predicts **4.5** and **1.5** for the same game for opposite tastes, while the game’s community mean is **3**. This verifies that predictions depend on the target profile.
4. Removing one suitable neighbor makes the unsupported score **unknown**. Repeated copies of one neighbor cannot satisfy the two-neighbor requirement. Self-ratings cannot be used as a neighbor.
5. Explicit ratings override predictions. Constant/negative/zero-correlation histories cannot manufacture support. Predictions are clipped to 1–5, and the 20-neighbor limit is deterministic.
6. The application renders the returned engine scores and saved trace. Its graphs do not recompute a different recommendation formula in JavaScript.

## Validation results

**72 automated Python tests passed:** 29 recommender, 15 API, 21 evaluator, and 7 classroom-demo tests. Two upstream Starlette/httpx deprecation warnings remain; they are not test failures.

Browser checks passed:

- Registration, six ratings, filters, empty states, game-night creation, four-player readiness, generation, selection, and reload persistence.
- 57 responsive layout checks spanning 320–1440px and landscape, with no horizontal overflow in those checks.
- Public Model lab at six widths; all three scenarios, 58 visible held-out records, JSON download, and graph bounds.
- Classroom login with a simultaneous normal QA session; separate cookies preserved both logins.
- Exact **4.282499** result in the browser, readable calculation dialog, expected ranking, saved selection, and mobile/desktop layouts.
- No browser page errors in the tested flows.

The normal database contained two profiles, 20 ratings, and one group when audited. Those observations were not used in the constructed demonstration or exported figures. Two profiles cannot provide two other neighbors for either player, so that database cannot yet demonstrate collaborative prediction under the project’s evidence rule. The separate four-profile classroom fixture resolves the demonstration need without inventing ratings for normal accounts.

## New reviewable evidence

- **Show calculation** on every recommended game: known/estimated/unknown source, user mean, weight sum, weighted-deviation sum, raw and final score, and support counts. Neighbor identities and private histories are not disclosed.
- **Model lab:** read-only constructed example, Pearson graph, full arithmetic, group graph, missing-support scenario, dislike-filter scenario, and held-out evaluation.
- `explain_scores.py`: terminal walkthrough using the same paper matrix and engine.
- `analyze_demo.py`: five PNG/SVG graphs, six CSV files, JSON, and calculation notes generated from actual outputs.
- `classroom_demo.py`: separate marked database, separate cookie, idempotent seeding, and refusal to overwrite normal or unrelated data.
- `CLASSROOM_GUIDE.md`: steps, credentials, calculations, and answers to the assignment questions.

## Evaluation and remaining limits

A fixed synthetic simulation contains 24 profiles, 20 abstract games, and 335 ratings. It intentionally has four stable taste families, which favors collaborative filtering. All 58 held-out observations are removed globally before any similarity, mean, or baseline is computed. There are 277 training observations.

| Measure | Collaborative filtering | Game-mean baseline |
| --- | ---: | ---: |
| Supported test predictions | 56/58 | 58/58 |
| Coverage | 96.55% | 100% |
| MAE on the same 56 cases | 0.653920 | 1.438238 |

These are measured simulation results, not results from real users. **96.55% is coverage, not accuracy.** Requested holdout is 20%; actual is 17.31% because of per-profile rounding. The export includes every hidden value, prediction, and absolute error, allowing independent metric reconstruction.

For genuine empirical conclusions, collect real ratings with permission, evaluate on held-out data without tuning on the test labels, and collect group satisfaction after play. Sparse data, changing tastes, popularity bias, minority dissatisfaction, and scale remain practical limits. The prototype and this QA are local; this report does not claim production hosting or every physical browser/device has been tested.

## Academic grounding

The implemented neighborhood approach is consistent with the collaborative-filtering concept described by [Resnick et al. (1994)](https://doi.org/10.1145/192844.192905). Reporting coverage alongside error and distinguishing rating prediction from user satisfaction follow the evaluation concerns described by [Herlocker et al. (2004)](https://doi.org/10.1145/963770.963772). The exact group ranking and support thresholds are explicit project choices.
