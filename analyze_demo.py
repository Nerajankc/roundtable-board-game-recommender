"""Export reproducible teaching calculations and figures from the real engine.

Install: python -m pip install -r requirements-analysis.txt
Run: python analyze_demo.py --output-dir academic-evidence

All exported ratings and evaluation cases are synthetic. No application
database is read or modified. These figures demonstrate the implementation;
they do not measure real-player accuracy or group satisfaction.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path
from typing import Any


DISCLAIMER = "Synthetic teaching data only. Not evidence of real-world recommendation accuracy."
BLUE = "#326BA8"
ORANGE = "#C76B2B"
INK = "#233443"


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def number(value: Any, digits: int = 6) -> str:
    return "unknown" if value is None else f"{value:.{digits}f}"


def table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines += ["| " + " | ".join(str(value) for value in row) + " |" for row in rows]
    return "\n".join(lines)


def export_tables(report: dict[str, Any], output: Path) -> None:
    (output / "teaching-report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )
    rating_rows, neighbor_rows, rank_rows, prediction_rows = [], [], [], []
    for scenario_name, scenario in report["scenarios"].items():
        for person in scenario["people"]:
            rating_rows.append({"scenario": scenario_name, "player": person["display_name"],
                                **{key: person["ratings"].get(key) for key in "ABCDE"}})
        for neighbor in scenario["neighbors"]:
            neighbor_rows.append({"scenario": scenario_name, **neighbor,
                                  "shared_game_ids": ";".join(neighbor["shared_game_ids"])})
        for rank, row in enumerate(scenario["result"]["recommendations"], 1):
            rank_rows.append({"scenario": scenario_name, "rank": rank, **row})
        prediction_rows.append({"scenario": scenario_name, "player": "Alex", "game_id": "E",
                                **scenario["target"]["explanation"]})
    write_csv(output / "walkthrough-ratings.csv", rating_rows, ["scenario", "player", *"ABCDE"])
    write_csv(output / "neighbor-calculations.csv", neighbor_rows, [
        "scenario", "name", "overlap", "shared_game_ids", "left_shared_mean", "right_shared_mean",
        "centered_product_sum", "left_squared_sum", "right_squared_sum", "denominator", "pearson",
        "weight", "reason", "rating", "overall_mean", "candidate_eligible", "weighted_deviation",
    ])
    write_csv(output / "group-ranking.csv", rank_rows, [
        "scenario", "rank", "game_id", "fan_count", "known_fan_count", "estimated_fan_count",
        "dislike_count", "coverage", "unknown_count", "mean_score", "preliminary",
    ])
    write_csv(output / "prediction-calculations.csv", prediction_rows, [
        "scenario", "player", "game_id", "source", "reason", "user_mean", "user_rating_count",
        "qualifying_neighbor_count", "used_neighbor_count", "weight_sum", "weighted_deviation_sum",
        "raw_prediction", "clamped_prediction", "final_score", "min_overlap", "min_neighbors",
        "max_neighbors", "shrinkage",
    ])
    cases = report["evaluation"]["predictions"]
    write_csv(output / "evaluation-cases.csv", cases, [
        "user_id", "game_id", "actual_rating", "collaborative_score", "collaborative_source",
        "neighbor_count", "item_mean_score", "collaborative_absolute_error", "item_mean_absolute_error",
    ])
    simulation_rows = [
        {"user_id": person["id"], "game_id": game_id, "rating": rating}
        for person in report["simulation"]["ratings"]
        for game_id, rating in sorted(person["ratings"].items())
    ]
    write_csv(output / "simulation-ratings.csv", simulation_rows, ["user_id", "game_id", "rating"])


def make_figures(report: dict[str, Any], output: Path) -> list[dict[str, str]]:
    # Must be set before Matplotlib imports, including on another machine.
    os.environ["MPLCONFIGDIR"] = str(output / ".cache")
    os.environ["XDG_CACHE_HOME"] = str(output / ".cache")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.ticker import PercentFormatter

    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 11, "axes.titlesize": 14,
        "axes.labelsize": 11, "xtick.labelsize": 10, "ytick.labelsize": 11,
        "legend.fontsize": 10, "figure.dpi": 140, "savefig.dpi": 180,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.edgecolor": "#ABB5BD", "text.color": INK, "axes.labelcolor": INK,
        "svg.hashsalt": report["evaluation"]["model"]["model_version"],
    })
    figures = []

    def save(fig, filename: str, title: str, explanation: str, *, bottom: float = .105) -> None:
        fig.suptitle(title, fontsize=16, weight="bold", x=.5, y=.97)
        fig.text(.5, .045, explanation, ha="center", va="bottom", fontsize=10)
        fig.text(.5, .015, DISCLAIMER, ha="center", va="bottom", fontsize=10, color="#4F5E69")
        fig.tight_layout(rect=(.02, bottom, .98, .91))
        for extension in ("png", "svg"):
            metadata = {"Title": title, "Description": DISCLAIMER + " " + explanation}
            if extension == "svg":
                metadata["Date"] = None
            fig.savefig(output / f"{filename}.{extension}", metadata=metadata, facecolor="white")
        figures.append({"file": filename, "title": title, "description": explanation})
        plt.close(fig)

    demo = report["scenarios"]["standard"]
    people = demo["people"]
    data = np.array([[person["ratings"].get(game, np.nan) for game in "ABCDE"] for person in people])
    fig, ax = plt.subplots(figsize=(10, 6))
    cmap = plt.get_cmap("Blues").copy()
    cmap.set_bad("#E4E7EB")
    heatmap = ax.imshow(np.ma.masked_invalid(data), cmap=cmap, vmin=1, vmax=5, aspect="auto")
    ax.set_xticks(range(5), [f"Game {game}" for game in "ABCDE"])
    ax.set_yticks(range(len(people)), [person["display_name"] for person in people])
    ax.set_xlabel("Game")
    ax.set_ylabel("Fictional player")
    for row in range(data.shape[0]):
        for column in range(data.shape[1]):
            value = data[row, column]
            ax.text(column, row, "Unknown" if np.isnan(value) else f"{value:.0f}",
                    ha="center", va="center", color="white" if value >= 4 else INK, fontsize=13)
    colorbar = fig.colorbar(heatmap, ax=ax, ticks=[1, 2, 3, 4, 5], fraction=.045, pad=.04)
    colorbar.set_label("Explicit rating (1–5)")
    save(fig, "01-ratings-heatmap", "Synthetic walkthrough: 19 ratings and one unknown",
         "Gray cell is missing data, not a zero rating. Game E is estimated for Alex.")

    neighbors = demo["neighbors"]
    fig, ax = plt.subplots(figsize=(10, 5.6))
    for i, neighbor in enumerate(neighbors):
        pearson = neighbor["pearson"]
        eligible = neighbor["candidate_eligible"]
        if pearson is None:
            ax.text(0, i, "Undefined", ha="center", va="center")
            continue
        ax.barh(i, pearson, color=BLUE if eligible else ORANGE, hatch=None if eligible else "//",
                height=.55, edgecolor="white")
        ax.text(pearson - .035 if pearson > 0 else pearson + .035, i,
                f"{pearson:.6f}", ha="right" if pearson > 0 else "left", va="center", color="white", weight="bold")
    ax.set_yticks(range(len(neighbors)), [n["name"] + (" (excluded)" if not n["candidate_eligible"] else "") for n in neighbors])
    ax.invert_yaxis()
    ax.axvline(0, color="#44535F", linewidth=1)
    ax.set_xlim(-1, 1)
    ax.set_xticks([-1, -.5, 0, .5, 1])
    ax.set_xlabel("Pearson correlation with Alex (−1 to +1)")
    save(fig, "02-pearson-similarities", "Synthetic walkthrough: two neighbors agree with Alex",
         "Weights = correlation × shared count / (shared count + 5). Negative correlation is excluded.")

    ranking = demo["result"]["recommendations"]
    fig, ax = plt.subplots(figsize=(10, 5.8))
    positions = np.arange(len(ranking))
    known = np.array([row["known_fan_count"] for row in ranking])
    estimated = np.array([row["estimated_fan_count"] for row in ranking])
    ax.barh(positions, known, color=BLUE, label="Known strong matches", height=.58)
    ax.barh(positions, estimated, left=known, color=ORANGE, hatch="//", edgecolor="white",
            label="Estimated strong matches", height=.58)
    for y, row in enumerate(ranking):
        total = row["fan_count"]
        ax.text(total - .08 if total == len(people) else total + .06, y, f"{total}/{len(people)}",
                va="center", ha="right" if total == len(people) else "left", weight="bold")
    ax.set_yticks(positions, [f"{rank}. Game {row['game_id']}" for rank, row in enumerate(ranking, 1)])
    ax.invert_yaxis()
    ax.set_xlim(0, len(people))
    ax.set_xticks(range(len(people) + 1))
    ax.set_xlabel("Group members with supported scores ≥ 4/5")
    ax.legend(loc="lower right", frameon=False)
    save(fig, "03-group-strong-matches", "Synthetic walkthrough: ranking separates known and estimated fans",
         "Order comes from the actual ranking rule. E beats D on mean after their earlier criteria tie.")

    evaluation = report["evaluation"]
    paired = evaluation["paired_comparison"]
    total = evaluation["held_out_rating_count"]
    fig, axes = plt.subplots(1, 2, figsize=(12, 6))
    labels = ["Collaborative\nfiltering", "Item-mean\nbaseline"]
    mae = [paired["collaborative_mae"], paired["item_mean_mae"]]
    coverage = [evaluation["collaborative"]["coverage"], evaluation["item_mean_baseline"]["coverage"]]
    for ax, values, title in [(axes[0], mae, f"Paired MAE: same {paired['rating_count']} test cases"),
                              (axes[1], coverage, f"Coverage: all {total} held-out ratings")]:
        bars = ax.bar(labels, [v if v is not None else 0 for v in values], color=[BLUE, ORANGE], width=.6)
        bars[1].set_hatch("//")
        bars[1].set_edgecolor("white")
        ax.set_title(title, pad=14)
        ax.grid(axis="y", alpha=.18)
        ax.set_axisbelow(True)
        for bar, value in zip(bars, values):
            label = "Not available" if value is None else (f"{value:.3f}" if ax is axes[0] else f"{value:.1%}")
            ax.text(bar.get_x() + bar.get_width()/2, (value or 0) + (.08 if ax is axes[0] else .025),
                    label, ha="center", va="bottom", weight="bold")
    axes[0].set_ylim(0, 4)
    axes[0].set_ylabel("Mean absolute error (rating points; lower is better)")
    axes[1].set_ylim(0, 1.12)
    axes[1].set_yticks([0, .25, .5, .75, 1])
    axes[1].yaxis.set_major_formatter(PercentFormatter(1))
    axes[1].set_ylabel("Supported predictions / all held-out ratings")
    save(fig, "04-evaluation-error-and-coverage", "Synthetic holdout: compare error and prediction coverage together",
         f"Generation seed {report['simulation']['generation_seed']}; split seed {report['simulation']['split_seed']}. Test ratings excluded from all training calculations.")

    cases = evaluation["predictions"]
    fig, axes = plt.subplots(1, 2, figsize=(12, 6.5), sharex=True, sharey=True)
    for ax, field, label, color, marker in [
        (axes[0], "collaborative_score", "Collaborative filtering", BLUE, "o"),
        (axes[1], "item_mean_score", "Item-mean baseline", ORANGE, "s"),
    ]:
        supported = [row for row in cases if row[field] is not None]
        ax.scatter([row["actual_rating"] for row in supported], [row[field] for row in supported],
                   color=color, marker=marker, alpha=.48, s=30, edgecolor="none")
        ax.plot([1, 5], [1, 5], "--", color="#485660", linewidth=1.4, label="Perfect prediction")
        ax.set_title(f"{label}\n{len(supported)}/{total} predictions")
        ax.set_xlim(.85, 5.15)
        ax.set_ylim(.85, 5.15)
        ax.set_xticks([1, 2, 3, 4, 5])
        ax.set_yticks([1, 2, 3, 4, 5])
        ax.set_aspect("equal", adjustable="box")
        ax.set_xlabel("Held-out synthetic rating")
        ax.set_ylabel("Predicted rating")
        ax.grid(alpha=.15)
        ax.legend(loc="upper left", frameon=False)
    save(fig, "05-predicted-vs-held-out", "Synthetic holdout: predicted ratings versus hidden test ratings",
         "Points may overlap; no jitter is added. Unsupported predictions are omitted and counted in coverage.", bottom=.14)
    (output / "figure-descriptions.json").write_text(json.dumps(figures, indent=2) + "\n", encoding="utf-8")
    return figures


def export_walkthrough(report: dict[str, Any], output: Path, figures: list[dict[str, str]]) -> None:
    demo = report["scenarios"]["standard"]
    trace = demo["target"]["explanation"]
    evaluation = report["evaluation"]
    cases = evaluation["predictions"]
    cf_errors = [row["collaborative_absolute_error"] for row in cases if row["collaborative_absolute_error"] is not None]
    baseline_errors = [row["item_mean_absolute_error"] for row in cases if row["item_mean_absolute_error"] is not None]
    paired_cases = [row for row in cases if row["collaborative_score"] is not None and row["item_mean_score"] is not None]
    paired_cf_sum = sum(row["collaborative_absolute_error"] for row in paired_cases)
    paired_baseline_sum = sum(row["item_mean_absolute_error"] for row in paired_cases)
    cf, baseline = evaluation["collaborative"], evaluation["item_mean_baseline"]
    lines = [
        "# Roundtable: Reproducible Calculations and Figures", "", DISCLAIMER, "",
        "This export calls the same `recommend()` function used by the application. It never reads or changes the app database. All profiles and ratings below are constructed teaching examples.", "",
        "## Reproduce", "", "```bash", "python -m pip install -r requirements-analysis.txt",
        "python analyze_demo.py --output-dir academic-evidence", "```", "",
        f"Model version: `{demo['result']['model_version']}`. Catalog version: `{demo['result']['catalog_version']}`.", "",
        "## 1. Ratings and missing data", "",
        table(["Player", *[f"Game {g}" for g in "ABCDE"]], [
            [person["display_name"], *[person["ratings"].get(g, "Unknown") for g in "ABCDE"]]
            for person in demo["people"]]), "",
        "The matrix has 19 explicit ratings. Alex has not rated E. Unknown is not zero. Only B–E are available tonight; A remains useful as learning evidence. Ratings use a 1–5 scale.", "",
        "## 2. Pearson similarity", "",
        "For shared games only, center each player's ratings around that player's shared-game mean:", "",
        "`r(u,v) = Σ[(r_ui − mean_shared_u)(r_vi − mean_shared_v)] / sqrt(Σ(r_ui − mean_shared_u)² × Σ(r_vi − mean_shared_v)²)`", "",
        "The implementation uses the algebraically equivalent integer covariance formula to avoid rounding an exact zero correlation into a tiny positive similarity. It then uses `weight = r × n/(n + 5)`, requiring at least three shared ratings and positive correlation.", "",
        table(["Neighbor", "Shared n", "Shared mean", "Centered products", "Alex squares", "Neighbor squares", "Pearson r", "Weight"], [
            [n["name"], n["overlap"], number(n["right_shared_mean"]), number(n["centered_product_sum"]),
             number(n["left_squared_sum"]), number(n["right_squared_sum"]), number(n["pearson"]), number(n["weight"])]
            for n in demo["neighbors"]]), "",
        "Alex's shared mean is 3. Maya's centered ratings are (−2, 1, 0, 1); Alex's are (−2, 0, 0, 2). Their dot product is 6, with squared sums 8 and 6: `r = 6/sqrt(48) = 0.866025...`. Lee's negative correlation is excluded as a neighbor, but Lee remains a group member.", "",
        "## 3. Estimate Alex's rating for E", "",
        "Prediction uses each player's mean across all their observed ratings, not just their shared games:", "",
        "`prediction = target_mean + Σ[weight × (neighbor_target_rating − neighbor_overall_mean)] / Σweight`", "",
        table(["Neighbor", "E rating", "Overall mean", "Weight", "Weighted deviation", "Eligible"], [
            [n["name"], n["rating"] if n["rating"] is not None else "Unknown", number(n["overall_mean"]),
             number(n["weight"], 12), number(n["weighted_deviation"], 12), str(n["candidate_eligible"])]
            for n in demo["neighbors"]]), "",
        f"- Alex's observed-rating mean: **{number(trace['user_mean'])}**.",
        f"- Sum of neighbor weights: **{number(trace['weight_sum'], 12)}**.",
        f"- Sum of weighted deviations: **{number(trace['weighted_deviation_sum'], 12)}**.",
        f"- Raw prediction: **{number(trace['user_mean'], 12)} + {number(trace['weighted_deviation_sum'], 12)} / {number(trace['weight_sum'], 12)} = {number(trace['raw_prediction'], 12)}**.",
        f"- Clamped prediction: **{number(trace['clamped_prediction'], 12)}**. The allowed range is 1–5.",
        f"- Returned score, rounded to six decimal places: **{number(trace['final_score'])}/5**.", "",
        "Two qualifying neighbors are required; at most 20 are used. An explicit rating overrides an estimate. A predicted rating is not a probability of enjoyment.", "",
        "## 4. Combine individual scores", "",
        "Rank order: most strong matches (supported score ≥4), then fewest explicit dislikes (1–2), then greatest coverage, then highest supported mean, then game ID.", "",
        table(["Rank", "Game", "Known fans", "Estimated fans", "Dislikes", "Supported", "Mean"], [
            [i, row["game_id"], row["known_fan_count"], row["estimated_fan_count"], row["dislike_count"],
             f"{row['coverage']}/4", number(row["mean_score"])]
            for i, row in enumerate(demo["result"]["recommendations"], 1)]), "",
        "E has member scores 4.282499, 5, 5, and 1. Its mean is `(4.282499 + 5 + 5 + 1)/4 = 3.82062475`, returned as 3.820625. E and D tie on fans, dislikes, and coverage; E wins on mean. This majority-first rule does not guarantee every member likes the winner.", "",
        "## 5. Edge-case scenarios", "",
    ]
    for name, description in [
        ("one_neighbor", "Sam's rating for E is removed, leaving only Maya as a usable neighbor for Alex on E."),
        ("avoid_dislikes", "The group's explicit-dislike filter removes games rated 1 or 2 by any member."),
    ]:
        scenario = report["scenarios"][name]
        result = scenario["result"]["recommendations"]
        lines += [f"### {name}", "", description, "",
                  f"Alex's E score: **{number(scenario['target']['score'])}**; source: `{scenario['target']['source']}`. Ranked available games: **{', '.join(row['game_id'] for row in result) or 'none'}**.", ""]
    lines += [
        "## 6. Synthetic holdout evaluation", "",
        "These numbers evaluate a seeded artificial dataset. They validate the evaluation pipeline and its arithmetic, not real-world performance. The generator deliberately includes four stable taste families, a favorable structure that real users may not follow. No settings or seeds are selected to improve this result.", "",
        f"Generation seed: **{report['simulation']['generation_seed']}**. Split seed: **{report['simulation']['split_seed']}**. Users: **{report['simulation']['user_count']}**. Items: **{report['simulation']['item_count']}**.", "",
        f"Input ratings: **{evaluation['split']['input_rating_count']}**. Training ratings: **{evaluation['training_rating_count']}**. Held-out ratings: **{evaluation['held_out_rating_count']}**. Requested test fraction: **{evaluation['split']['requested_test_fraction']:.0%}**. Achieved fraction can differ for small profiles.", "",
        "All held-out ratings are removed before similarities, user means, and item-mean baselines are calculated. Unknown cases remain in the coverage denominator. MAE uses only supported predictions; paired MAE uses the same test cases for both models.", "",
        "`MAE = sum(abs(predicted_rating − held_out_rating)) / number_of_supported_predictions`", "",
        "`Coverage = number_of_supported_predictions / number_of_held_out_ratings`", "",
        table(["Model", "Supported / held out", "Coverage", "Absolute-error sum", "MAE on own supported cases"], [
            ["Collaborative filtering", f"{cf['prediction_count']}/{evaluation['held_out_rating_count']}", number(cf["coverage"]), number(sum(cf_errors), 12), number(cf["mae"])],
            ["Item-mean baseline", f"{baseline['prediction_count']}/{evaluation['held_out_rating_count']}", number(baseline["coverage"]), number(sum(baseline_errors), 12), number(baseline["mae"])],
        ]), "",
        f"Paired case count: **{len(paired_cases)}**. Paired CF absolute-error sum: **{number(paired_cf_sum, 12)}**; paired CF MAE: **{number(evaluation['paired_comparison']['collaborative_mae'])}**. Paired baseline absolute-error sum: **{number(paired_baseline_sum, 12)}**; paired baseline MAE: **{number(evaluation['paired_comparison']['item_mean_mae'])}**.", "",
        "Every case, target value, prediction, neighbor count, and absolute error is in `evaluation-cases.csv`. `teaching-report.json` also contains all source ratings, scenario results, model settings, and split settings.", "",
        "## 7. Figures", "",
    ]
    for fig in figures:
        lines += [f"### {fig['title']}", "", f"![{fig['description']}]({fig['file']}.png)", "", fig["description"], ""]
    lines += [
        "## What this proves and what remains", "",
        "The project performs user-based collaborative filtering, uses actual score computations, combines scores into a group ranking, handles missing evidence, and supports reproducible holdout evaluation. The examples and tests do not establish accuracy for real players, ranking quality, or group satisfaction. A real study must collect genuine ratings and feedback, compare baselines, report coverage alongside error, and test satisfaction after play.", "",
        "## Background sources", "",
    ]
    for reference in report["references"]:
        lines.append(f"- [{reference['label']}]({reference['url']})")
    (output / "CALCULATIONS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output-dir", type=Path, default=Path("academic-evidence"), help="Output folder (default: academic-evidence)")
    args = parser.parse_args()
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    from app.teaching import build_teaching_report
    report = build_teaching_report()
    export_tables(report, output)
    figures = make_figures(report, output)
    export_walkthrough(report, output, figures)
    print(f"Exported synthetic calculations, CSV/JSON data, and {len(figures)} PNG/SVG figure pairs to {output}")
    print(DISCLAIMER)


if __name__ == "__main__":
    main()
