# Roundtable classroom demonstration

## What to say first

“Roundtable is a group recommender system. It uses user-based collaborative filtering to estimate missing game ratings, then combines individual scores to rank games for a group. It uses Pearson similarity between rating histories, not only a popularity list.”

This is a memory-based method. It learns from the current rating matrix when recommendations are generated; it does not require a separate neural-network training job. The method follows the neighborhood approach introduced by [Resnick et al. (1994)](https://doi.org/10.1145/192844.192905). The project’s overlap, neighbor-count, and shrinkage settings are design choices.

## 1. Show the application flow

Start the separate fictional classroom database:

```bash
python classroom_demo.py
```

On macOS, you can also double-click `Start Classroom Demo.command`. Open `http://127.0.0.1:8767/`.

- Username: `alex_demo`
- Password: `classroom-demo-2026`
- Group code: `CLASS4`
- Other fictional accounts: `maya_demo`, `sam_demo`, `lee_demo`, using the same demo password.

These credentials belong only to the local fictional demonstration. This launcher uses a separate database and login cookie. It does not replace your normal profiles. Later launches preserve changes made to the demo.

Open **Game nights → Classroom demo**. On a fresh demo, Alex needs to click **I’m ready**; the other three profiles are already ready. Click **Everyone’s here. Find our game**. If results already exist, use **Refresh recommendations** while all members remain ready.

Expected unchanged-fixture ranking:

1. Dixit
2. Azul
3. Codenames
4. Ticket to Ride

Open **Show calculation** under Dixit. Alex’s score is **4.282499/5**, marked **Estimated**, using two similar players. The other three scores are their explicit ratings. Select Dixit and reload to show persistence.

If you need to demonstrate joining, use separate browser profiles or private windows for the fictional accounts. Open the group as Alex and reopen the table before changing membership. Reopening clears readiness; every member must mark ready again. Users in ordinary tabs share a session.

## 2. Explain the calculation

The paper and Model lab use abstract game labels. The classroom app maps them as follows:

| Paper label | Classroom game |
| --- | --- |
| A | CATAN |
| B | Codenames |
| C | Ticket to Ride |
| D | Azul |
| E | Dixit |

All four profiles have the same constructed ratings shown in the paper. CATAN is excluded from tonight’s shelf but remains part of the learning data.

Alex’s ratings for A–D are **1, 3, 3, 5**, with mean **3**. Alex and Maya have Pearson similarity **0.866025404**; Alex and Sam have **0.973328527**. Lee has **−1**, so Lee does not help estimate Alex’s preference.

With four shared ratings, the weights are:

```text
Maya: 0.866025404 × 4/(4 + 5) = 0.384900179
Sam:  0.973328527 × 4/(4 + 5) = 0.432590456
```

Maya’s overall rating mean is **3.4**; Sam’s is **4**. Both rated Dixit **5**.

```text
Alex’s estimated rating
= 3 + [0.384900179 × (5 − 3.4) + 0.432590456 × (5 − 4)]
      / (0.384900179 + 0.432590456)
≈ 4.282499 / 5
```

The engine uses full precision; the printed intermediate values are rounded. This is not an 85.65% probability of enjoyment.

Dixit has two known fans plus Alex as one estimated fan. Azul also has three fans. Both have one known dislike and complete score coverage, so Dixit wins on mean score: **3.820625** versus **3.750000**. Majority preference does not guarantee every member enjoys the choice.

Run the terminal explanation:

```bash
python explain_scores.py
```

## 3. Show the graphs and counterexamples

Open **Model lab**, available even before signing in. Its data are clearly labeled as constructed and never inserted into normal profiles.

- Inspect the rating matrix, Pearson graph, neighbor table, prediction equation, and group-ranking graph.
- Change the scenario to **Remove Sam’s E rating**. Alex’s estimate becomes **Unknown** because only one suitable neighbor remains.
- Change to **Avoid strong dislikes**. Games E and D disappear; B becomes first.
- Show the evaluation section and expand the hidden-rating table. Every error can be checked against the underlying prediction.
- Use **Download data & calculations** to export all numerical evidence as JSON.

Export figures and CSV files for your report:

```bash
python -m pip install -r requirements-analysis.txt
python analyze_demo.py --output-dir academic-evidence
```

This produces five figure pairs in PNG and SVG: rating heatmap, Pearson similarities, known/estimated fan counts, paired MAE with coverage, and predicted-versus-held-out ratings. `CALCULATIONS.md` contains the full walkthrough. CSVs and JSON contain the numbers behind the graphs.

## 4. Describe evaluation honestly

The separate simulation has **24 fictional users, 20 abstract items, and 335 observed ratings**. It deliberately includes four stable taste families, which favors collaborative filtering. It is a demonstration of the evaluation pipeline, not evidence from a user study.

The fixed split removes **58 ratings** globally before any prediction, leaving **277 training ratings**. Requested test fraction is 20%; the achieved fraction is 17.31% because counts are rounded per user.

| Measure | Collaborative filtering | Game-mean baseline |
| --- | ---: | ---: |
| Supported predictions | 56/58 | 58/58 |
| Coverage | 96.55% | 100% |
| MAE on the same 56 cases | 0.653920 | 1.438238 |

**Coverage is not accuracy.** MAE measures average absolute rating error, in rating points. Lower is better. Paired MAE compares the same supported cases; coverage includes all test cases. Rating error alone does not measure group satisfaction, as discussed by [Herlocker et al. (2004)](https://doi.org/10.1145/963770.963772).

For a real evaluation, collect genuine ratings with permission and run:

```bash
python evaluate.py ratings.json --test-fraction 0.2 --seed 42 --include-predictions
```

Input format:

```json
[
  {"id": "person_1", "ratings": {"azul": 5, "codenames": 4}},
  {"id": "person_2", "ratings": {"azul": 3, "codenames": 5}}
]
```

The small snippet only demonstrates the format; it is too sparse for a useful evaluation. Missing ratings should be omitted. Do not replace missing values with zero.

## 5. Answer the assignment questions

- **Recommendation:** ranks games for a particular group using individual preferences.
- **Clustering:** groups similar users or products; it does not by itself choose tonight’s game. Roundtable compares neighbors without assigning fixed clusters.
- **Classification/prediction:** classification assigns a label, while regression predicts a number. Recommendation is the broader selection task; this project predicts ratings and then ranks games.
- **Collaborative filtering:** uses similarity between rating histories and weighted, mean-centered neighbor ratings to estimate missing preferences.
- **Why it can work:** past agreement may indicate shared taste; centering accounts for generous and strict raters.
- **Limits:** cold start, sparse overlap, constant ratings, popularity bias, changing preferences, minority dissatisfaction, and larger-scale computation.

A profile needs two other suitable raters to receive a collaborative estimate for a game. A two-profile database cannot meet that rule. Three ratings per person unlock readiness but do not guarantee sufficient overlap or similarity. Unknown scores are the correct result when evidence is missing.
