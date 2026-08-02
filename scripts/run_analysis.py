"""Reproducible Poisson analysis for the 2026 World Cup report.

The script builds a regulation-time all-team dataset, performs rolling-origin
validation, freezes pre-tournament estimates, evaluates twelve World Cup group
matches, runs deterministic group simulations, and writes CSV/LaTeX/figure
artifacts under generated/.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "world-cup-poisson-matplotlib"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
import numpy as np
import pandas as pd


START_DATE = pd.Timestamp("2022-06-11")
CUTOFF_DATE = pd.Timestamp("2026-06-10")
PREDICTION_DATE = pd.Timestamp("2026-06-11")
VALIDATION_START = pd.Timestamp("2025-01-01")
HALF_LIVES = (180, 365, 730)
MIN_PRIOR_MATCHES = 10
TAIL_TOLERANCE = 1e-8
SIMULATIONS = 50_000
RANDOM_SEED = 401026
SOURCE_COMMIT = "65d212aac5deec5157071dcf6e9b05fce0223c84"
TARGET_TEAMS = (
    "Netherlands", "Japan", "Sweden", "Tunisia",
    "Portugal", "Colombia", "Uzbekistan", "Congo DR",
)
NAME_MAP = {"DR Congo": "Congo DR"}

WORLD_CUP_FIXTURES = (
    ("F", "Netherlands", "Japan", 2, 2),
    ("F", "Sweden", "Tunisia", 5, 1),
    ("F", "Netherlands", "Sweden", 5, 1),
    ("F", "Tunisia", "Japan", 0, 4),
    ("F", "Tunisia", "Netherlands", 1, 3),
    ("F", "Japan", "Sweden", 1, 1),
    ("K", "Portugal", "Congo DR", 1, 1),
    ("K", "Uzbekistan", "Colombia", 1, 3),
    ("K", "Portugal", "Uzbekistan", 5, 0),
    ("K", "Colombia", "Congo DR", 1, 0),
    ("K", "Congo DR", "Uzbekistan", 3, 1),
    ("K", "Colombia", "Portugal", 0, 0),
)
GROUP_TEAMS = {
    "F": ("Netherlands", "Japan", "Sweden", "Tunisia"),
    "K": ("Portugal", "Colombia", "Congo DR", "Uzbekistan"),
}
ACTUAL_ORDER = {
    "F": ("Netherlands", "Japan", "Sweden", "Tunisia"),
    "K": ("Colombia", "Portugal", "Congo DR", "Uzbekistan"),
}
MODELS = ("M1", "M2", "M3", "M4")

PALETTE = {
    "blue_main": "#0F4D92", "blue_secondary": "#3775BA",
    "green_3": "#8BCF8B", "red_strong": "#B64342",
    "neutral": "#CFCECE", "teal": "#42949E", "violet": "#9A4D8E",
}


@dataclass(frozen=True)
class RatePair:
    home: float
    away: float


def canonical(value: str) -> str:
    return NAME_MAP.get(value, value)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def bool_series(values: pd.Series) -> pd.Series:
    return values.astype(str).str.lower().map({"true": True, "false": False})


def build_all_team_data(root: Path) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    raw = root / "data" / "raw"
    processed = root / "data" / "processed"
    results = pd.read_csv(raw / "results.csv")
    results["date"] = pd.to_datetime(results["date"])
    results["source_row"] = np.arange(len(results), dtype=int) + 2
    results = results.loc[results["date"].between(START_DATE, CUTOFF_DATE)].copy()
    alias_audit = []
    for alias, normalized in NAME_MAP.items():
        occurrences = int(
            (results["home_team"] == alias).sum()
            + (results["away_team"] == alias).sum()
        )
        alias_audit.append({
            "source_alias": alias,
            "canonical_name": normalized,
            "occurrences_in_estimation_window": occurrences,
            "remaining_after_normalization": 0,
        })
    for col in ("home_team", "away_team"):
        results[col] = results[col].map(canonical)
    results["neutral"] = bool_series(results["neutral"])

    review = pd.read_csv(processed / "extra_time_review.csv")
    for col in ("home_team", "away_team"):
        review[col] = review[col].map(canonical)
    review_lookup = {
        (row.date, row.home_team, row.away_team): row
        for row in review.itertuples(index=False)
    }

    shootouts = pd.read_csv(raw / "shootouts.csv")
    shootouts = shootouts.loc[
        (shootouts["date"] >= START_DATE.strftime("%Y-%m-%d"))
        & (shootouts["date"] <= CUTOFF_DATE.strftime("%Y-%m-%d"))
    ].copy()
    for col in ("home_team", "away_team"):
        shootouts[col] = shootouts[col].map(canonical)
    shootout_keys = set(map(tuple, shootouts[["date", "home_team", "away_team"]].to_numpy()))

    goals = pd.read_csv(raw / "goalscorers.csv")
    goals = goals.loc[
        (goals["date"] >= START_DATE.strftime("%Y-%m-%d"))
        & (goals["date"] <= CUTOFF_DATE.strftime("%Y-%m-%d"))
    ].copy()
    for col in ("home_team", "away_team", "team"):
        goals[col] = goals[col].map(canonical)
    goal_counts = goals.groupby(["date", "home_team", "away_team", "team"]).size().to_dict()
    late_counts = (
        goals.loc[goals["minute"] > 90]
        .groupby(["date", "home_team", "away_team", "team"])
        .size().to_dict()
    )
    late_match_keys = {
        (date, home, away) for date, home, away, _team in late_counts
    }

    kept: list[dict] = []
    excluded: list[dict] = []
    corrected_late = 0
    reviewed = 0
    for row in results.itertuples(index=False):
        date_string = row.date.strftime("%Y-%m-%d")
        key = (date_string, row.home_team, row.away_team)
        source_home = int(row.home_score)
        source_away = int(row.away_score)
        home90, away90 = source_home, source_away
        score_basis = "source_score_assumed_90_minutes"
        excluded_reason = ""

        if key in review_lookup:
            spec = review_lookup[key]
            home90 = int(spec.score_90_home)
            away90 = int(spec.score_90_away)
            score_basis = "officially_verified_90_minutes"
            reviewed += 1
        elif key in late_match_keys:
            home90 -= int(late_counts.get((*key, row.home_team), 0))
            away90 -= int(late_counts.get((*key, row.away_team), 0))
            score_basis = "goal_events_after_90_removed"
            corrected_late += 1
        elif key in shootout_keys and source_home + source_away > 0:
            event_home = int(goal_counts.get((*key, row.home_team), 0))
            event_away = int(goal_counts.get((*key, row.away_team), 0))
            if event_home != source_home or event_away != source_away:
                excluded_reason = "shootout_nonzero_score_with_incomplete_goal_events"

        if home90 < 0 or away90 < 0:
            excluded_reason = "negative_score_after_extra_time_adjustment"
        if excluded_reason:
            excluded.append({
                "source_row": row.source_row, "date": date_string,
                "home_team": row.home_team, "away_team": row.away_team,
                "source_home_score": source_home, "source_away_score": source_away,
                "tournament": row.tournament, "reason": excluded_reason,
            })
            continue

        kept.append({
            "source_row": int(row.source_row), "date": date_string,
            "home_team": row.home_team, "away_team": row.away_team,
            "home_score": home90, "away_score": away90,
            "source_home_score": source_home, "source_away_score": source_away,
            "tournament": row.tournament, "city": row.city, "country": row.country,
            "neutral": bool(row.neutral), "score_basis": score_basis,
            "score_adjusted_to_90": home90 != source_home or away90 != source_away,
        })

    matches = pd.DataFrame(kept).sort_values(["date", "source_row"]).reset_index(drop=True)
    retained_names = set(matches["home_team"]) | set(matches["away_team"])
    for entry in alias_audit:
        entry["remaining_after_normalization"] = int(entry["source_alias"] in retained_names)
    records: list[dict] = []
    for match in matches.itertuples(index=False):
        records.append({
            "source_row": match.source_row, "date": match.date,
            "team": match.home_team, "opponent": match.away_team,
            "gf": match.home_score, "ga": match.away_score,
            "venue_role": "neutral" if match.neutral else "home",
            "neutral": match.neutral, "tournament": match.tournament,
            "score_basis": match.score_basis,
        })
        records.append({
            "source_row": match.source_row, "date": match.date,
            "team": match.away_team, "opponent": match.home_team,
            "gf": match.away_score, "ga": match.home_score,
            "venue_role": "neutral" if match.neutral else "away",
            "neutral": match.neutral, "tournament": match.tournament,
            "score_basis": match.score_basis,
        })
    team_records = pd.DataFrame(records)
    audit = {
        "source_commit": SOURCE_COMMIT,
        "window_start": START_DATE.strftime("%Y-%m-%d"),
        "window_end": CUTOFF_DATE.strftime("%Y-%m-%d"),
        "source_matches_in_window": int(len(results)),
        "included_matches": int(len(matches)),
        "included_team_records": int(len(team_records)),
        "teams": int(team_records["team"].nunique()),
        "review_overrides": reviewed,
        "matches_with_recorded_post_90_goals": len(late_match_keys),
        "late_event_corrections_without_review_override": corrected_late,
        "excluded_unresolved_matches": len(excluded),
        "excluded_rows": excluded,
        "duplicate_match_keys": int(matches.duplicated(["date", "home_team", "away_team"]).sum()),
        "negative_scores": int(((matches["home_score"] < 0) | (matches["away_score"] < 0)).sum()),
        "world_cup_2026_leakage": int(
            ((matches["tournament"] == "FIFA World Cup") & (pd.to_datetime(matches["date"]) >= PREDICTION_DATE)).sum()
        ),
        "name_alias_audit": alias_audit,
        "unresolved_configured_aliases": int(sum(row["remaining_after_normalization"] for row in alias_audit)),
    }
    return matches, team_records, audit


def fit_parameters(records: pd.DataFrame, prediction_date: pd.Timestamp, half_life: int | None) -> pd.DataFrame:
    dates = pd.to_datetime(records["date"])
    lower = prediction_date - pd.DateOffset(years=4)
    sample = records.loc[(dates < prediction_date) & (dates >= lower)].copy()
    sample_dates = pd.to_datetime(sample["date"])
    if half_life is None:
        sample["weight"] = 1.0
    else:
        days = (prediction_date - sample_dates).dt.days.astype(float)
        sample["weight"] = np.power(2.0, -days / float(half_life))
    sample["wgf"] = sample["weight"] * sample["gf"]
    sample["wga"] = sample["weight"] * sample["ga"]
    grouped = sample.groupby("team", sort=False).agg(
        matches=("gf", "size"), weight=("weight", "sum"),
        gf_sum=("wgf", "sum"), ga_sum=("wga", "sum"),
    )
    grouped["mean_gf"] = grouped["gf_sum"] / grouped["weight"]
    grouped["mean_ga"] = grouped["ga_sum"] / grouped["weight"]
    mu = float(sample["wgf"].sum() / sample["weight"].sum())
    grouped["mu"] = mu
    grouped["attack"] = grouped["mean_gf"] / mu
    grouped["defense"] = grouped["mean_ga"] / mu
    return grouped


def rates_for(model: str, home: str, away: str, unweighted: pd.DataFrame, weighted: pd.DataFrame) -> RatePair:
    params = weighted if model in ("M2", "M4") else unweighted
    if home not in params.index or away not in params.index:
        raise KeyError(f"Missing parameters for {home} or {away}")
    if model in ("M1", "M2"):
        return RatePair(float(params.at[home, "mean_gf"]), float(params.at[away, "mean_gf"]))
    mu = float(params["mu"].iloc[0])
    return RatePair(
        mu * float(params.at[home, "attack"]) * float(params.at[away, "defense"]),
        mu * float(params.at[away, "attack"]) * float(params.at[home, "defense"]),
    )


def poisson_vector(rate: float, tolerance: float = TAIL_TOLERANCE) -> np.ndarray:
    if rate < 0:
        raise ValueError("Poisson rate cannot be negative")
    values = [math.exp(-rate)]
    total = values[0]
    k = 0
    while 1.0 - total > tolerance:
        k += 1
        values.append(values[-1] * rate / k)
        total += values[-1]
        if k > 100:
            raise RuntimeError("Poisson truncation did not converge")
    return np.asarray(values, dtype=float)


def score_distribution(rates: RatePair) -> dict:
    ph = poisson_vector(rates.home)
    pa = poisson_vector(rates.away)
    matrix = np.outer(ph, pa)
    p_home = float(np.tril(matrix, -1).sum())
    p_draw = float(np.trace(matrix))
    p_away = float(np.triu(matrix, 1).sum())
    norm = p_home + p_draw + p_away
    p_home, p_draw, p_away = p_home / norm, p_draw / norm, p_away / norm
    mode = np.unravel_index(int(np.argmax(matrix)), matrix.shape)
    return {
        "p_home_win": p_home, "p_draw": p_draw, "p_away_win": p_away,
        "modal_home": int(mode[0]), "modal_away": int(mode[1]),
        "tail_home": float(1.0 - ph.sum()), "tail_away": float(1.0 - pa.sum()),
        "matrix": matrix,
    }


def exact_log_probability(rate: float, goals: int) -> float:
    if rate == 0:
        return 0.0 if goals == 0 else -math.inf
    return -rate + goals * math.log(rate) - math.lgamma(goals + 1)


def prediction_row(model: str, rates: RatePair, observed_home: int, observed_away: int) -> dict:
    dist = score_distribution(rates)
    actual = "H" if observed_home > observed_away else "A" if observed_home < observed_away else "D"
    probabilities = {
        "H": dist["p_home_win"], "D": dist["p_draw"], "A": dist["p_away_win"],
    }
    brier = sum((probabilities[key] - float(key == actual)) ** 2 for key in ("H", "D", "A"))
    log_score = -(exact_log_probability(rates.home, observed_home) + exact_log_probability(rates.away, observed_away))
    predicted = max(("H", "D", "A"), key=lambda key: probabilities[key])
    return {
        "model": model, "lambda_home": rates.home, "lambda_away": rates.away,
        "p_home_win": dist["p_home_win"], "p_draw": dist["p_draw"], "p_away_win": dist["p_away_win"],
        "modal_home": dist["modal_home"], "modal_away": dist["modal_away"],
        "observed_home": observed_home, "observed_away": observed_away,
        "actual_outcome": actual, "predicted_outcome": predicted,
        "brier": brier, "log_score": log_score,
        "goal_mae": (abs(rates.home - observed_home) + abs(rates.away - observed_away)) / 2.0,
        "correct_outcome": int(predicted == actual),
        "probability_sum": sum(probabilities.values()),
        "tail_home": dist["tail_home"], "tail_away": dist["tail_away"],
    }


def summarize_metrics(frame: pd.DataFrame, group_columns: list[str]) -> pd.DataFrame:
    return (
        frame.groupby(group_columns, as_index=False)
        .agg(
            matches=("brier", "size"), brier=("brier", "mean"),
            log_score=("log_score", "mean"), goal_mae=("goal_mae", "mean"),
            accuracy=("correct_outcome", "mean"),
        )
    )


def rolling_validation(matches: pd.DataFrame, records: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, int]:
    dates = pd.to_datetime(matches["date"])
    validation_matches = matches.loc[
        dates.between(VALIDATION_START, CUTOFF_DATE)
        & (matches["home_team"].isin(TARGET_TEAMS) | matches["away_team"].isin(TARGET_TEAMS))
    ].copy()
    rows: list[dict] = []
    exclusions: list[dict] = []
    for match in validation_matches.itertuples(index=False):
        prediction_date = pd.Timestamp(match.date)
        unweighted = fit_parameters(records, prediction_date, None)
        if (
            match.home_team not in unweighted.index or match.away_team not in unweighted.index
            or int(unweighted.at[match.home_team, "matches"]) < MIN_PRIOR_MATCHES
            or int(unweighted.at[match.away_team, "matches"]) < MIN_PRIOR_MATCHES
        ):
            exclusions.append({
                "date": match.date, "home_team": match.home_team, "away_team": match.away_team,
                "reason": "one_or_both_teams_below_minimum_prior_matches",
            })
            continue
        for half_life in HALF_LIVES:
            weighted = fit_parameters(records, prediction_date, half_life)
            for model in MODELS:
                rates = rates_for(model, match.home_team, match.away_team, unweighted, weighted)
                output = prediction_row(model, rates, int(match.home_score), int(match.away_score))
                output.update({
                    "date": match.date, "home_team": match.home_team, "away_team": match.away_team,
                    "tournament": match.tournament, "half_life": half_life,
                    "prior_home_matches": int(unweighted.at[match.home_team, "matches"]),
                    "prior_away_matches": int(unweighted.at[match.away_team, "matches"]),
                    "latest_training_date_allowed": (prediction_date - pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
                })
                rows.append(output)
    all_predictions = pd.DataFrame(rows)
    weighted_rows = all_predictions.loc[all_predictions["model"].isin(["M2", "M4"])]
    grid = summarize_metrics(weighted_rows, ["half_life", "model"])
    objective = (
        grid.groupby("half_life", as_index=False)["log_score"].mean()
        .rename(columns={"log_score": "selection_log_score"})
        .sort_values(["selection_log_score", "half_life"], ascending=[True, False])
    )
    selected_half_life = int(objective.iloc[0]["half_life"])
    grid = grid.merge(objective, on="half_life", how="left")
    selected = all_predictions.loc[
        (all_predictions["half_life"] == selected_half_life)
    ].copy()
    metrics = summarize_metrics(selected, ["model"])
    exclusions_frame = pd.DataFrame(exclusions)
    return selected, grid, metrics, selected_half_life, exclusions_frame


def final_parameters(records: pd.DataFrame, selected_half_life: int) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    unweighted = fit_parameters(records, PREDICTION_DATE, None)
    weighted = fit_parameters(records, PREDICTION_DATE, selected_half_life)
    rows = []
    for team in TARGET_TEAMS:
        rows.append({
            "team": team, "matches": int(unweighted.at[team, "matches"]),
            "lambda_m1": float(unweighted.at[team, "mean_gf"]),
            "lambda_m2": float(weighted.at[team, "mean_gf"]),
            "attack_m3": float(unweighted.at[team, "attack"]),
            "defense_m3": float(unweighted.at[team, "defense"]),
            "attack_m4": float(weighted.at[team, "attack"]),
            "defense_m4": float(weighted.at[team, "defense"]),
        })
    return pd.DataFrame(rows), unweighted, weighted


def world_cup_predictions(unweighted: pd.DataFrame, weighted: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    rows: list[dict] = []
    for match_index, (group, home, away, score_home, score_away) in enumerate(WORLD_CUP_FIXTURES, start=1):
        for model in MODELS:
            rates = rates_for(model, home, away, unweighted, weighted)
            output = prediction_row(model, rates, score_home, score_away)
            output.update({"match_index": match_index, "group": group, "home_team": home, "away_team": away})
            rows.append(output)
    predictions = pd.DataFrame(rows)
    overall = summarize_metrics(predictions, ["model"])
    group_metrics = summarize_metrics(predictions, ["group", "model"])
    return predictions, overall, group_metrics


def add_match_to_table(table: dict[str, dict[str, int]], home: str, away: str, hg: int, ag: int) -> None:
    table[home]["gf"] += hg
    table[home]["ga"] += ag
    table[away]["gf"] += ag
    table[away]["ga"] += hg
    if hg > ag:
        table[home]["pts"] += 3
    elif hg < ag:
        table[away]["pts"] += 3
    else:
        table[home]["pts"] += 1
        table[away]["pts"] += 1


def resolve_overall(
    teams: list[str],
    overall_table: dict[str, dict[str, int]],
    rng: np.random.Generator,
) -> tuple[list[str], bool]:
    """Apply overall goal difference/goals, then approximate unavailable criteria."""
    keys = {
        team: (
            overall_table[team]["gf"] - overall_table[team]["ga"],
            overall_table[team]["gf"],
        )
        for team in teams
    }
    result: list[str] = []
    fallback = False
    for key in sorted(set(keys.values()), reverse=True):
        subgroup = [team for team in teams if keys[team] == key]
        if len(subgroup) == 1:
            result.extend(subgroup)
        else:
            result.extend(list(rng.permutation(subgroup)))
            fallback = True
    return result, fallback


def resolve_h2h(
    teams: list[str],
    scores: dict[tuple[str, str], tuple[int, int]],
    overall_table: dict[str, dict[str, int]],
    rng: np.random.Generator,
) -> tuple[list[str], bool]:
    """Apply FIFA head-to-head criteria, recursively reapplying to residual subsets."""
    table = {team: {"pts": 0, "gf": 0, "ga": 0} for team in teams}
    for (home, away), (hg, ag) in scores.items():
        if home in table and away in table:
            add_match_to_table(table, home, away, hg, ag)
    keys = {team: (table[team]["pts"], table[team]["gf"] - table[team]["ga"], table[team]["gf"]) for team in teams}
    distinct = sorted(set(keys.values()), reverse=True)
    if len(distinct) == 1:
        return resolve_overall(teams, overall_table, rng)
    result: list[str] = []
    fallback = False
    for key in distinct:
        subgroup = [team for team in teams if keys[team] == key]
        if len(subgroup) == 1:
            result.extend(subgroup)
        else:
            resolved, used = resolve_h2h(subgroup, scores, overall_table, rng)
            result.extend(resolved)
            fallback = fallback or used
    return result, fallback


def rank_group(teams: Iterable[str], scores: dict[tuple[str, str], tuple[int, int]], rng: np.random.Generator) -> tuple[list[str], dict[str, dict[str, int]], bool]:
    teams = list(teams)
    table = {team: {"pts": 0, "gf": 0, "ga": 0} for team in teams}
    for (home, away), (hg, ag) in scores.items():
        add_match_to_table(table, home, away, hg, ag)
    points = {team: table[team]["pts"] for team in teams}
    result: list[str] = []
    fallback = False
    for key in sorted(set(points.values()), reverse=True):
        tied = [team for team in teams if points[team] == key]
        if len(tied) == 1:
            result.extend(tied)
        else:
            resolved, used = resolve_h2h(tied, scores, table, rng)
            result.extend(resolved)
            fallback = fallback or used
    return result, table, fallback


def simulate_groups(predictions: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    summary_rows: list[dict] = []
    group_rows: list[dict] = []
    seeds = np.random.SeedSequence(RANDOM_SEED).spawn(len(MODELS) * len(GROUP_TEAMS))
    seed_index = 0
    for model in MODELS:
        for group, teams in GROUP_TEAMS.items():
            rng = np.random.default_rng(seeds[seed_index])
            seed_index += 1
            subset = predictions.loc[(predictions["model"] == model) & (predictions["group"] == group)].sort_values("match_index")
            position_counts = {team: np.zeros(4, dtype=int) for team in teams}
            point_totals = {team: 0 for team in teams}
            exact_order = 0
            fallback_count = 0
            standings_permutations_valid = True
            rate_rows = list(subset.itertuples(index=False))
            home_draws = [rng.poisson(row.lambda_home, SIMULATIONS) for row in rate_rows]
            away_draws = [rng.poisson(row.lambda_away, SIMULATIONS) for row in rate_rows]
            for simulation in range(SIMULATIONS):
                scores: dict[tuple[str, str], tuple[int, int]] = {}
                for index, row in enumerate(rate_rows):
                    scores[(row.home_team, row.away_team)] = (int(home_draws[index][simulation]), int(away_draws[index][simulation]))
                order, table, fallback = rank_group(teams, scores, rng)
                standings_permutations_valid = standings_permutations_valid and (
                    len(order) == len(teams) and set(order) == set(teams)
                )
                fallback_count += int(fallback)
                exact_order += int(tuple(order) == ACTUAL_ORDER[group])
                for position, team in enumerate(order):
                    position_counts[team][position] += 1
                for team in teams:
                    point_totals[team] += table[team]["pts"]
            for team in teams:
                probs = position_counts[team] / SIMULATIONS
                summary_rows.append({
                    "model": model, "group": group, "team": team,
                    "expected_points": point_totals[team] / SIMULATIONS,
                    "p_first": probs[0], "p_second": probs[1], "p_third": probs[2], "p_fourth": probs[3],
                    "p_top_two": probs[0] + probs[1],
                })
            group_rows.append({
                "model": model, "group": group, "simulations": SIMULATIONS,
                "seed": RANDOM_SEED, "exact_actual_order_probability": exact_order / SIMULATIONS,
                "residual_random_tie_probability": fallback_count / SIMULATIONS,
                "all_standings_are_permutations": standings_permutations_valid,
            })
    return pd.DataFrame(summary_rows), pd.DataFrame(group_rows)


def descriptive_statistics(root: Path) -> pd.DataFrame:
    records = pd.read_csv(root / "data" / "processed" / "selected_team_records_90min.csv")
    records["neutral"] = bool_series(records["neutral"])
    rows = []
    for team in TARGET_TEAMS:
        sample = records.loc[records["team"] == team]
        rows.append({
            "team": team, "matches": len(sample), "mean_gf": sample["gf"].mean(),
            "var_gf": sample["gf"].var(ddof=1), "mean_ga": sample["ga"].mean(),
            "var_ga": sample["ga"].var(ddof=1), "neutral_share": sample["neutral"].mean(),
            "home_share": (sample["venue_role"] == "home").mean(),
            "away_share": (sample["venue_role"] == "away").mean(),
            "gf_variance_mean_ratio": sample["gf"].var(ddof=1) / sample["gf"].mean(),
        })
    return pd.DataFrame(rows)


def latex_escape(text: str) -> str:
    return str(text).replace("&", r"\&").replace("%", r"\%").replace("_", r"\_")


def write_lines(path: Path, lines: Iterable[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_tabular(path: Path, column_spec: str, header: str, rows: Iterable[str]) -> None:
    write_lines(path, [
        f"\\begin{{tabular}}{{{column_spec}}}", "\\toprule", f"{header}\\\\", "\\midrule",
        *list(rows), "\\bottomrule", "\\end{tabular}",
    ])


def write_longtable(
    path: Path, column_spec: str, header: str, rows: Iterable[str],
    caption: str | None = None, label: str | None = None,
) -> None:
    caption_lines = []
    if caption is not None:
        caption_lines.append(f"\\caption{{{caption}}}"
                             + (f"\\label{{{label}}}" if label is not None else "")
                             + "\\\\")
    write_lines(path, [
        f"\\begin{{longtable}}{{{column_spec}}}", *caption_lines,
        "\\toprule", f"{header}\\\\", "\\midrule",
        "\\endfirsthead", "\\toprule", f"{header}\\\\", "\\midrule", "\\endhead",
        *list(rows), "\\bottomrule", "\\end{longtable}",
    ])


def generate_latex(
    out: Path, descriptive: pd.DataFrame, validation: pd.DataFrame,
    half_life_grid: pd.DataFrame,
    parameters: pd.DataFrame, predictions: pd.DataFrame, overall: pd.DataFrame,
    group_metrics: pd.DataFrame, simulation: pd.DataFrame, simulation_groups: pd.DataFrame,
    selected_half_life: int, unweighted: pd.DataFrame, weighted: pd.DataFrame, audit: dict,
) -> None:
    tex = out / "latex"
    write_tabular(tex / "descriptive_table.tex", "lrrrrr", "Team & Matches & Mean GF & Var. GF & Mean GA & Var. GA", (
        f"{row.team} & {int(row.matches)} & {row.mean_gf:.3f} & {row.var_gf:.3f} & {row.mean_ga:.3f} & {row.var_ga:.3f}\\\\"
        for row in descriptive.itertuples(index=False)
    ))
    order = {model: index for index, model in enumerate(MODELS)}
    validation = validation.assign(_order=validation["model"].map(order)).sort_values("_order")
    write_tabular(tex / "validation_table.tex", "lrrrr", "Model & Brier score & Log score & Goal MAE & Accuracy", (
        f"\\{ {'M1':'modelone','M2':'modeltwo','M3':'modelthree','M4':'modelfour'}[row.model] }{{}} & {row.brier:.3f} & {row.log_score:.3f} & {row.goal_mae:.3f} & {row.accuracy:.3f}\\\\"
        for row in validation.itertuples(index=False)
    ))
    half_life_pivot = half_life_grid.pivot(index="half_life", columns="model", values="log_score")
    half_life_objective = (
        half_life_grid[["half_life", "selection_log_score"]]
        .drop_duplicates()
        .set_index("half_life")["selection_log_score"]
    )
    write_tabular(
        tex / "half_life_selection_table.tex",
        "rrrr",
        r"Half-life (days) & \modeltwo{} log score & \modelfour{} log score & Selection mean",
        (
            f"{half_life} & {half_life_pivot.at[half_life, 'M2']:.5f} & "
            f"{half_life_pivot.at[half_life, 'M4']:.5f} & {half_life_objective.at[half_life]:.5f}\\\\"
            for half_life in HALF_LIVES
        ),
    )
    write_tabular(tex / "team_parameter_table.tex", "lrrrrrr", "Team & $\\lambda^{(1)}$ & $\\lambda^{(2)}$ & $A$ & $D$ & $A^{(w)}$ & $D^{(w)}$", (
        f"{row.team} & {row.lambda_m1:.3f} & {row.lambda_m2:.3f} & {row.attack_m3:.3f} & {row.defense_m3:.3f} & {row.attack_m4:.3f} & {row.defense_m4:.3f}\\\\"
        for row in parameters.itertuples(index=False)
    ))
    m4 = predictions.loc[predictions["model"] == "M4"].sort_values("match_index")
    write_tabular(tex / "prediction_m4_table.tex", "lrrrrrrc", "Match & $\\lambda_A$ & $\\lambda_B$ & $p_W$ & $p_D$ & $p_L$ & Modal score & Actual", (
        f"{row.home_team}--{row.away_team} & {row.lambda_home:.3f} & {row.lambda_away:.3f} & {row.p_home_win:.3f} & {row.p_draw:.3f} & {row.p_away_win:.3f} & {int(row.modal_home)}--{int(row.modal_away)} & {int(row.observed_home)}--{int(row.observed_away)}\\\\"
        for row in m4.itertuples(index=False)
    ))
    overall = overall.assign(_order=overall["model"].map(order)).sort_values("_order")
    write_tabular(tex / "worldcup_performance_table.tex", "lrrrr", "Model & Brier score & Log score & Goal MAE & Accuracy", (
        f"\\{ {'M1':'modelone','M2':'modeltwo','M3':'modelthree','M4':'modelfour'}[row.model] }{{}} & {row.brier:.3f} & {row.log_score:.3f} & {row.goal_mae:.3f} & {row.accuracy:.3f}\\\\"
        for row in overall.itertuples(index=False)
    ))
    group_pivot = group_metrics.pivot(index="model", columns="group", values=["brier", "log_score"])
    group_header = " & \\multicolumn{2}{c}{Group F} & \\multicolumn{2}{c}{Group K}\\\\\n\\cmidrule(lr){2-3}\\cmidrule(lr){4-5}\nModel & Brier & Log & Brier & Log"
    write_tabular(tex / "group_performance_table.tex", "lrrrr", group_header, (
        f"\\{ {'M1':'modelone','M2':'modeltwo','M3':'modelthree','M4':'modelfour'}[model] }{{}} & {group_pivot.loc[model,('brier','F')]:.3f} & {group_pivot.loc[model,('log_score','F')]:.3f} & {group_pivot.loc[model,('brier','K')]:.3f} & {group_pivot.loc[model,('log_score','K')]:.3f}\\\\"
        for model in MODELS
    ))
    actual_position = {group: {team: i + 1 for i, team in enumerate(ordering)} for group, ordering in ACTUAL_ORDER.items()}
    for group in ("F", "K"):
        subset = simulation.loc[(simulation["model"] == "M4") & (simulation["group"] == group)]
        write_tabular(tex / f"simulation_{group.lower()}_table.tex", "lrrrrrrr", "Team & Exp. pts & $\\Pr(1\\mathrm{st})$ & $\\Pr(2\\mathrm{nd})$ & $\\Pr(3\\mathrm{rd})$ & $\\Pr(4\\mathrm{th})$ & $\\Pr(\\mathrm{top\\ 2})$ & Actual", (
            f"{row.team} & {row.expected_points:.3f} & {row.p_first:.3f} & {row.p_second:.3f} & {row.p_third:.3f} & {row.p_fourth:.3f} & {row.p_top_two:.3f} & {actual_position[group][row.team]}\\\\"
            for row in subset.itertuples(index=False)
        ))
    simulation_comparison = simulation_groups.pivot(
        index="model", columns="group",
        values=["exact_actual_order_probability", "residual_random_tie_probability"],
    )
    write_tabular(
        tex / "simulation_model_comparison.tex",
        "lrrrr",
        "Model & Exact order F & Exact order K & Residual fallback F & Residual fallback K",
        (
            f"\\{ {'M1':'modelone','M2':'modeltwo','M3':'modelthree','M4':'modelfour'}[model] }{{}} & "
            f"{simulation_comparison.loc[model, ('exact_actual_order_probability', 'F')]:.4f} & "
            f"{simulation_comparison.loc[model, ('exact_actual_order_probability', 'K')]:.4f} & "
            f"{simulation_comparison.loc[model, ('residual_random_tie_probability', 'F')]:.4f} & "
            f"{simulation_comparison.loc[model, ('residual_random_tie_probability', 'K')]:.4f}\\\\"
            for model in MODELS
        ),
    )
    write_longtable(tex / "full_prediction_table.tex", "llcrrrrrccr", "Group & Match & Model & $\\lambda_A$ & $\\lambda_B$ & $p_W$ & $p_D$ & $p_L$ & Mode & Score & Neg. log score", (
        f"{row.group} & {row.home_team}--{row.away_team} & \\{ {'M1':'modelone','M2':'modeltwo','M3':'modelthree','M4':'modelfour'}[row.model] }{{}} & {row.lambda_home:.3f} & {row.lambda_away:.3f} & {row.p_home_win:.3f} & {row.p_draw:.3f} & {row.p_away_win:.3f} & {int(row.modal_home)}--{int(row.modal_away)} & {int(row.observed_home)}--{int(row.observed_away)} & {row.log_score:.3f}\\\\"
        for row in predictions.sort_values(["group", "match_index", "model"]).itertuples(index=False)
    ), caption="Complete model-by-match World Cup prediction output.", label="tab:full-match-output")
    best_validation = validation.sort_values("log_score").iloc[0]
    best_worldcup_brier = overall.sort_values("brier").iloc[0]
    best_worldcup_log = overall.sort_values("log_score").iloc[0]
    sim_m4 = simulation_groups.loc[simulation_groups["model"] == "M4"].set_index("group")
    selected_objective = float(half_life_objective.at[selected_half_life])
    mu_unweighted = float(unweighted["mu"].iloc[0])
    mu_weighted = float(weighted["mu"].iloc[0])
    best_exact_f = simulation_groups.loc[
        simulation_groups["group"] == "F"
    ].sort_values("exact_actual_order_probability", ascending=False).iloc[0]
    best_exact_k = simulation_groups.loc[
        simulation_groups["group"] == "K"
    ].sort_values("exact_actual_order_probability", ascending=False).iloc[0]

    def m4_match(home: str, away: str) -> pd.Series:
        return predictions.loc[
            (predictions["model"] == "M4")
            & (predictions["home_team"] == home)
            & (predictions["away_team"] == away)
        ].iloc[0]

    sweden_tunisia = m4_match("Sweden", "Tunisia")
    portugal_uzbekistan = m4_match("Portugal", "Uzbekistan")
    japan_sweden = m4_match("Japan", "Sweden")
    portugal_congo = m4_match("Portugal", "Congo DR")
    macros = [
        f"\\newcommand{{\\SelectedHalfLife}}{{{selected_half_life}}}",
        f"\\newcommand{{\\SelectedHalfLifeObjective}}{{{selected_objective:.5f}}}",
        f"\\newcommand{{\\OverallMeanUnweighted}}{{{mu_unweighted:.5f}}}",
        f"\\newcommand{{\\OverallMeanWeighted}}{{{mu_weighted:.5f}}}",
        f"\\newcommand{{\\ValidationMatches}}{{{int(validation['matches'].iloc[0])}}}",
        f"\\newcommand{{\\AllTeamMatches}}{{{audit['included_matches']}}}",
        f"\\newcommand{{\\AllTeamRecords}}{{{audit['included_team_records']}}}",
        f"\\newcommand{{\\AllTeamCount}}{{{audit['teams']}}}",
        f"\\newcommand{{\\ExcludedUnresolved}}{{{audit['excluded_unresolved_matches']}}}",
        f"\\newcommand{{\\BestValidationModel}}{{\\{ {'M1':'modelone','M2':'modeltwo','M3':'modelthree','M4':'modelfour'}[best_validation.model] }{{}}}}",
        f"\\newcommand{{\\BestValidationLog}}{{{best_validation.log_score:.3f}}}",
        f"\\newcommand{{\\BestWorldCupBrierModel}}{{\\{ {'M1':'modelone','M2':'modeltwo','M3':'modelthree','M4':'modelfour'}[best_worldcup_brier.model] }{{}}}}",
        f"\\newcommand{{\\BestWorldCupBrier}}{{{best_worldcup_brier.brier:.3f}}}",
        f"\\newcommand{{\\BestWorldCupLogModel}}{{\\{ {'M1':'modelone','M2':'modeltwo','M3':'modelthree','M4':'modelfour'}[best_worldcup_log.model] }{{}}}}",
        f"\\newcommand{{\\BestWorldCupLog}}{{{best_worldcup_log.log_score:.3f}}}",
        f"\\newcommand{{\\MFourExactF}}{{{sim_m4.at['F','exact_actual_order_probability']:.3f}}}",
        f"\\newcommand{{\\MFourExactK}}{{{sim_m4.at['K','exact_actual_order_probability']:.3f}}}",
        f"\\newcommand{{\\MFourFallbackF}}{{{sim_m4.at['F','residual_random_tie_probability']:.3f}}}",
        f"\\newcommand{{\\MFourFallbackK}}{{{sim_m4.at['K','residual_random_tie_probability']:.3f}}}",
        f"\\newcommand{{\\BestExactOrderFModel}}{{\\{ {'M1':'modelone','M2':'modeltwo','M3':'modelthree','M4':'modelfour'}[best_exact_f.model] }{{}}}}",
        f"\\newcommand{{\\BestExactOrderFProbability}}{{{best_exact_f.exact_actual_order_probability:.4f}}}",
        f"\\newcommand{{\\BestExactOrderKModel}}{{\\{ {'M1':'modelone','M2':'modeltwo','M3':'modelthree','M4':'modelfour'}[best_exact_k.model] }{{}}}}",
        f"\\newcommand{{\\BestExactOrderKProbability}}{{{best_exact_k.exact_actual_order_probability:.4f}}}",
        f"\\newcommand{{\\SwedenTunisiaLambdaHome}}{{{sweden_tunisia.lambda_home:.3f}}}",
        f"\\newcommand{{\\SwedenTunisiaLambdaAway}}{{{sweden_tunisia.lambda_away:.3f}}}",
        f"\\newcommand{{\\SwedenTunisiaOutcomeProbability}}{{{sweden_tunisia.p_home_win:.3f}}}",
        f"\\newcommand{{\\SwedenTunisiaNegLog}}{{{sweden_tunisia.log_score:.3f}}}",
        f"\\newcommand{{\\SwedenTunisiaExpectedTotal}}{{{sweden_tunisia.lambda_home + sweden_tunisia.lambda_away:.3f}}}",
        f"\\newcommand{{\\PortugalUzbekistanLambdaHome}}{{{portugal_uzbekistan.lambda_home:.3f}}}",
        f"\\newcommand{{\\PortugalUzbekistanLambdaAway}}{{{portugal_uzbekistan.lambda_away:.3f}}}",
        f"\\newcommand{{\\PortugalUzbekistanOutcomeProbability}}{{{portugal_uzbekistan.p_home_win:.3f}}}",
        f"\\newcommand{{\\PortugalUzbekistanNegLog}}{{{portugal_uzbekistan.log_score:.3f}}}",
        f"\\newcommand{{\\PortugalUzbekistanExpectedTotal}}{{{portugal_uzbekistan.lambda_home + portugal_uzbekistan.lambda_away:.3f}}}",
        f"\\newcommand{{\\JapanSwedenLambdaHome}}{{{japan_sweden.lambda_home:.3f}}}",
        f"\\newcommand{{\\JapanSwedenLambdaAway}}{{{japan_sweden.lambda_away:.3f}}}",
        f"\\newcommand{{\\JapanSwedenHomeWinProbability}}{{{japan_sweden.p_home_win:.3f}}}",
        f"\\newcommand{{\\JapanSwedenDrawProbability}}{{{japan_sweden.p_draw:.3f}}}",
        f"\\newcommand{{\\JapanSwedenNegLog}}{{{japan_sweden.log_score:.3f}}}",
        f"\\newcommand{{\\PortugalCongoLambdaHome}}{{{portugal_congo.lambda_home:.3f}}}",
        f"\\newcommand{{\\PortugalCongoLambdaAway}}{{{portugal_congo.lambda_away:.3f}}}",
        f"\\newcommand{{\\PortugalCongoDrawProbability}}{{{portugal_congo.p_draw:.3f}}}",
        f"\\newcommand{{\\PortugalCongoNegLog}}{{{portugal_congo.log_score:.3f}}}",
    ]
    write_lines(tex / "report_numbers.tex", macros)


def apply_publication_style() -> None:
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "font.size": 11, "axes.linewidth": 1.5,
        "axes.spines.right": False, "axes.spines.top": False,
        "legend.frameon": False, "pdf.fonttype": 42, "ps.fonttype": 42,
        "svg.fonttype": "none",
    })


def save_figure(fig: plt.Figure, base: Path) -> None:
    base.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout(pad=1.2)
    fig.savefig(base.with_suffix(".png"), dpi=300, bbox_inches="tight", facecolor="white")
    fig.savefig(base.with_suffix(".pdf"), bbox_inches="tight", facecolor="white")
    plt.close(fig)


def generate_figures(out: Path, predictions: pd.DataFrame, simulation: pd.DataFrame) -> None:
    apply_publication_style()
    figures = out / "figures"
    match = predictions.loc[
        (predictions["model"] == "M4")
        & (predictions["home_team"] == "Netherlands")
        & (predictions["away_team"] == "Japan")
    ].iloc[0]
    ph = poisson_vector(float(match.lambda_home))[:7]
    pa = poisson_vector(float(match.lambda_away))[:7]
    matrix = np.outer(ph, pa) * 100.0
    cmap = LinearSegmentedColormap.from_list("report_blue", ["#F5F8FC", PALETTE["blue_secondary"], PALETTE["blue_main"]])
    fig, ax = plt.subplots(figsize=(6.2, 5.2))
    image = ax.imshow(matrix, origin="lower", cmap=cmap, aspect="equal")
    ax.set_xticks(range(7), labels=range(7))
    ax.set_yticks(range(7), labels=range(7))
    ax.set_xlabel("Japan goals")
    ax.set_ylabel("Netherlands goals")
    ax.set_title(f"M4 scoreline probabilities ($\\lambda_N$={match.lambda_home:.2f}, $\\lambda_J$={match.lambda_away:.2f})")
    for i in range(7):
        for j in range(7):
            value = matrix[i, j]
            color = "white" if value > matrix.max() * 0.55 else "#272727"
            ax.text(j, i, f"{value:.1f}", ha="center", va="center", fontsize=8, color=color)
    cbar = fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
    cbar.set_label("Probability (%)")
    save_figure(fig, figures / "scoreline_heatmap")

    m4 = simulation.loc[simulation["model"] == "M4"]
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.4), sharey=True)
    colors = [PALETTE["blue_main"], PALETTE["green_3"], PALETTE["red_strong"], PALETTE["neutral"]]
    hatches = ["", "//", "\\\\", ".."]
    for ax, group in zip(axes, ("F", "K")):
        subset = m4.loc[m4["group"] == group].set_index("team").loc[list(GROUP_TEAMS[group])]
        x = np.arange(len(subset))
        width = 0.19
        for position, (color, hatch) in enumerate(zip(colors, hatches), start=1):
            values = subset[f"p_{['first','second','third','fourth'][position-1]}"].to_numpy()
            ax.bar(x + (position - 2.5) * width, values, width, label=f"{position}{'st' if position==1 else 'nd' if position==2 else 'rd' if position==3 else 'th'}", color=color, edgecolor="black", linewidth=0.8, hatch=hatch)
        ax.set_xticks(x, subset.index, rotation=18, ha="right")
        ax.set_title(f"Group {group}")
        ax.set_ylim(0, 1)
        ax.set_ylabel("Final-position probability" if group == "F" else "")
        ax.grid(axis="y", color="#E5E5E5", linewidth=0.7)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=4, bbox_to_anchor=(0.5, 1.03))
    save_figure(fig, figures / "position_probabilities")


def validate_outputs(
    matches: pd.DataFrame, records: pd.DataFrame, validation_predictions: pd.DataFrame,
    half_life_grid: pd.DataFrame, selected_half_life: int,
    predictions: pd.DataFrame, simulation: pd.DataFrame, simulation_groups: pd.DataFrame,
    simulation_reproducible: bool, audit: dict,
) -> dict:
    position_columns = ["p_first", "p_second", "p_third", "p_fourth"]
    position_totals = simulation.groupby(["model", "group"])[position_columns].sum()
    objective = (
        half_life_grid[["half_life", "selection_log_score"]]
        .drop_duplicates()
        .sort_values(["selection_log_score", "half_life"], ascending=[True, False])
    )
    checks = {
        "duplicate_match_keys_zero": not matches.duplicated(["date", "home_team", "away_team"]).any(),
        "negative_scores_zero": bool((matches[["home_score", "away_score"]] >= 0).all().all()),
        "world_cup_leakage_zero": audit["world_cup_2026_leakage"] == 0,
        "two_records_per_match": len(records) == 2 * len(matches),
        "validation_min_history": bool((validation_predictions[["prior_home_matches", "prior_away_matches"]] >= MIN_PRIOR_MATCHES).all().all()),
        "validation_strict_past": bool((pd.to_datetime(validation_predictions["latest_training_date_allowed"]) < pd.to_datetime(validation_predictions["date"])).all()),
        "validation_probability_sums": bool(np.allclose(validation_predictions["probability_sum"], 1.0, atol=1e-12)),
        "worldcup_probability_sums": bool(np.allclose(predictions["probability_sum"], 1.0, atol=1e-12)),
        "tail_tolerance": bool((validation_predictions[["tail_home", "tail_away"]].abs() < TAIL_TOLERANCE + 1e-12).all().all() and (predictions[["tail_home", "tail_away"]].abs() < TAIL_TOLERANCE + 1e-12).all().all()),
        "worldcup_prediction_rows_48": len(predictions) == 48,
        "configured_aliases_resolved": audit["unresolved_configured_aliases"] == 0,
        "selected_half_life_is_objective_minimizer": int(objective.iloc[0]["half_life"]) == selected_half_life,
        "simulation_team_position_sums": bool(np.allclose(simulation[position_columns].sum(axis=1), 1.0, atol=1e-12)),
        "simulation_position_team_sums": bool(np.allclose(position_totals.to_numpy(), 1.0, atol=1e-12)),
        "simulation_top_two_identity": bool(np.allclose(simulation["p_top_two"], simulation["p_first"] + simulation["p_second"], atol=1e-12)),
        "simulated_standings_are_permutations": bool(simulation_groups["all_standings_are_permutations"].all()),
        "simulation_reproducible_seed_401026": simulation_reproducible,
    }
    failed = [key for key, passed in checks.items() if not passed]
    if failed:
        raise AssertionError(f"Output validation failed: {failed}")
    return checks


def run(root: Path) -> None:
    out = root / "generated"
    out.mkdir(parents=True, exist_ok=True)
    for generated_directory in (out / "latex", out / "figures"):
        if generated_directory.exists():
            shutil.rmtree(generated_directory)
    for generated_file in out.glob("*.csv"):
        generated_file.unlink()
    manifest_path = out / "analysis_manifest.json"
    if manifest_path.exists():
        manifest_path.unlink()
    matches, records, audit = build_all_team_data(root)
    descriptive = descriptive_statistics(root)
    validation_predictions, half_life_grid, validation_metrics, selected_half_life, exclusions = rolling_validation(matches, records)
    parameters, unweighted, weighted = final_parameters(records, selected_half_life)
    overall_parameters = pd.DataFrame([{
        "prediction_date": PREDICTION_DATE.strftime("%Y-%m-%d"),
        "selected_half_life_days": selected_half_life,
        "mu_unweighted": float(unweighted["mu"].iloc[0]),
        "mu_weighted": float(weighted["mu"].iloc[0]),
    }])
    predictions, worldcup_metrics, group_metrics = world_cup_predictions(unweighted, weighted)
    simulation, simulation_groups = simulate_groups(predictions)
    replay_simulation, replay_groups = simulate_groups(predictions)
    simulation_reproducible = simulation.equals(replay_simulation) and simulation_groups.equals(replay_groups)
    checks = validate_outputs(
        matches, records, validation_predictions, half_life_grid, selected_half_life,
        predictions, simulation, simulation_groups, simulation_reproducible, audit,
    )

    csv_outputs = {
        "all_team_matches_90min.csv": matches,
        "all_team_records_90min.csv": records,
        "descriptive_statistics.csv": descriptive,
        "validation_predictions.csv": validation_predictions,
        "validation_half_life_grid.csv": half_life_grid,
        "validation_metrics.csv": validation_metrics,
        "validation_exclusions.csv": exclusions,
        "team_parameters.csv": parameters,
        "overall_parameters.csv": overall_parameters,
        "worldcup_predictions.csv": predictions,
        "worldcup_metrics.csv": worldcup_metrics,
        "group_metrics.csv": group_metrics,
        "simulation_summary.csv": simulation,
        "simulation_group_summary.csv": simulation_groups,
        "name_alias_audit.csv": pd.DataFrame(audit["name_alias_audit"]),
    }
    for name, frame in csv_outputs.items():
        frame.to_csv(out / name, index=False, encoding="utf-8-sig")

    generate_latex(
        out, descriptive, validation_metrics, half_life_grid, parameters, predictions,
        worldcup_metrics, group_metrics, simulation, simulation_groups,
        selected_half_life, unweighted, weighted, audit,
    )
    generate_figures(out, predictions, simulation)
    audit["selected_half_life"] = selected_half_life
    audit["validation_matches"] = int(validation_metrics["matches"].iloc[0])
    audit["validation_exclusions"] = int(len(exclusions))
    audit["simulations_per_model_group"] = SIMULATIONS
    audit["random_seed"] = RANDOM_SEED
    audit["checks"] = checks
    audit["outputs"] = {name: sha256(out / name) for name in csv_outputs}
    manifest_path.write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({
        "included_matches": len(matches), "team_records": len(records),
        "validation_matches": int(validation_metrics["matches"].iloc[0]),
        "selected_half_life": selected_half_life,
        "worldcup_predictions": len(predictions),
        "simulation_rows": len(simulation), "checks": checks,
    }, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    run(args.root.resolve())


if __name__ == "__main__":
    main()
