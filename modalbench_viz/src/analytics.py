"""
Query helpers and statistical aggregations over stored measurements.

Author: Iqbal Hussain Syed
Copyright (c) 2026 Iqbal Hussain Syed
MSc Computer Science (COMP702), University of Liverpool
"""

from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from .database import (
    BenchmarkFamily,
    Configuration,
    Formula,
    Logic,
    Measurement,
    Prover,
    SourceFile,
)


def add_logical_formula_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Attach conceptual formula identities used for KPIs and subset selection.

    Supervisor guidance (benchmark suite design):
      - Satisfiable: the same ~100 formulae are reused across logics → count as 100
      - Unsatisfiable: ~100 base formulae (even if specialised per logic) → count as 100
      - Formulae analysed KPI should therefore report ~200, not per-logic copies (~1600)

    We identify a conceptual formula by (sat_status, family_short, formula_id),
    e.g. Sat|poly_n|0001 or Unsat|branch_p|0003 — independent of which modal logic
    the measurement was run under.
    """
    if df.empty:
        df = df.copy()
        df["logical_formula_id"] = pd.Series(dtype=str)
        df["formulae_display_id"] = pd.Series(dtype=str)
        return df

    out = df.copy()
    fam = out["family_short"].astype(str).str.lower()
    fid = out["formula_id"].astype(str)
    sat = out["sat_status"].fillna("Unknown").astype(str)
    out["formulae_display_id"] = fam + "_" + fid
    # Include sat/unsat so the two suites never collapse into one key
    out["logical_formula_id"] = sat + "|" + fam + "_" + fid
    return out


def count_conceptual_formulae(df: pd.DataFrame) -> int:
    """Number of conceptual formulae (target ~200 on full Syed_Data)."""
    if df.empty:
        return 0
    if "logical_formula_id" not in df.columns:
        df = add_logical_formula_columns(df)
    return int(df["logical_formula_id"].nunique())


def measurements_to_dataframe(session: Session) -> pd.DataFrame:
    """Load all measurements joined with dimension tables into a DataFrame."""
    stmt = (
        select(
            Measurement.id.label("measurement_id"),
            Measurement.execution_time,
            Measurement.is_timeout,
            Measurement.sat_status,
            Logic.name.label("logic"),
            Prover.name.label("prover"),
            Configuration.name.label("configuration"),
            SourceFile.reduction.label("reduction"),
            BenchmarkFamily.name.label("family"),
            BenchmarkFamily.short_name.label("family_short"),
            Formula.formula_id,
            Formula.formula_key,
            Formula.formula_path,
        )
        .join(Logic, Measurement.logic_id == Logic.id)
        .join(Prover, Measurement.prover_id == Prover.id)
        .join(Configuration, Measurement.configuration_id == Configuration.id)
        .join(Formula, Measurement.formula_id == Formula.id)
        .join(BenchmarkFamily, Formula.family_id == BenchmarkFamily.id)
        .join(SourceFile, Measurement.source_file_id == SourceFile.id)
    )
    rows = session.execute(stmt).mappings().all()
    if not rows:
        return pd.DataFrame(
            columns=[
                "measurement_id",
                "execution_time",
                "is_timeout",
                "sat_status",
                "logic",
                "prover",
                "configuration",
                "reduction",
                "family",
                "family_short",
                "formula_id",
                "formula_key",
                "formula_path",
                "prover_config",
                "prover_label",
                "logical_formula_id",
                "formulae_display_id",
            ]
        )
    df = pd.DataFrame(rows)
    df["prover_config"] = df["prover"] + " (" + df["configuration"] + ")"
    # Clean display names for KSP configs
    df["prover_label"] = df.apply(_prover_label, axis=1)
    df = add_logical_formula_columns(df)
    return df


# Short reduction labels (supervisor's naming scheme)
_REDUCTION_SHORT = {
    "def-2023-04-12_mlple": "Def_mlple",
    "ksp-2023-04-12-simp_mlple+ax": "Ax_mlple",
    "ksp-simp_mlple+ax": "Ax_mlple",
}


def _prover_label(row) -> str:
    """
    Display label identifying one (reduction, prover, configuration) condition.
    The reduction applied before the prover is part of the experimental
    condition, so runs of the same prover under different reductions are
    kept distinct.
    """
    prover = str(row["prover"])
    cfg = str(row.get("configuration") or "")
    red_raw = str(row.get("reduction") or "none").lower()
    red = _REDUCTION_SHORT.get(red_raw)

    if prover == "KSP":
        if "cord_ple_ires" in cfg:
            cfg_short = "cord_ple_ires"
        elif "cord_mlple" in cfg:
            cfg_short = "cord_mlple"
        else:
            cfg_short = cfg[:20] or "default"

        if red == "Def_mlple":
            return "KSP (Def_mlple)"
        if red == "Ax_mlple":
            return f"KSP (Ax_mlple, {cfg_short})"
        return f"KSP ({cfg_short})"

    base = "Spartacus" if prover == "Spartacus" else prover
    return f"{base} ({red})" if red else base


def filter_dataframe(
    df: pd.DataFrame,
    logics: Optional[list[str]] = None,
    provers: Optional[list[str]] = None,
    prover_labels: Optional[list[str]] = None,
    families: Optional[list[str]] = None,
    sat_status: Optional[list[str]] = None,
) -> pd.DataFrame:
    """Apply multi-select filters."""
    out = df
    if logics:
        out = out[out["logic"].isin(logics)]
    if provers:
        out = out[out["prover"].isin(provers)]
    if prover_labels:
        out = out[out["prover_label"].isin(prover_labels)]
    if families:
        # Match short or full family name
        out = out[
            out["family_short"].isin(families) | out["family"].isin(families)
        ]
    if sat_status:
        out = out[out["sat_status"].isin(sat_status)]
    return out.copy()


def summary_stats(df: pd.DataFrame) -> dict:
    """KPI cards for the dashboard."""
    if df.empty:
        return {
            "total_benchmarks": 0,
            "timeout_rate": 0.0,
            "active_provers": 0,
            "formulae_analysed": 0,
            "formulae_sat": 0,
            "formulae_unsat": 0,
            "median_time": None,
            "solved": 0,
            "timeouts": 0,
        }
    work = df if "logical_formula_id" in df.columns else add_logical_formula_columns(df)
    total = len(work)
    timeouts = int(work["is_timeout"].sum())
    solved = total - timeouts
    solved_times = work.loc[~work["is_timeout"], "execution_time"]

    # Conceptual formula count (≈100 Sat + ≈100 Unsat = ≈200 on full suite)
    n_formulae = count_conceptual_formulae(work)
    n_sat = int(
        work.loc[work["sat_status"] == "Sat", "logical_formula_id"].nunique()
    )
    n_unsat = int(
        work.loc[work["sat_status"] == "Unsat", "logical_formula_id"].nunique()
    )

    return {
        "total_benchmarks": total,
        "timeout_rate": (timeouts / total * 100.0) if total else 0.0,
        "active_provers": int(work["prover_label"].nunique()),
        "formulae_analysed": n_formulae,
        "formulae_sat": n_sat,
        "formulae_unsat": n_unsat,
        "median_time": float(solved_times.median()) if len(solved_times) else None,
        "solved": solved,
        "timeouts": timeouts,
    }


def median_time_by_prover(df: pd.DataFrame) -> pd.DataFrame:
    """Median execution time (solved only) per prover label."""
    solved = df[~df["is_timeout"]]
    if solved.empty:
        return pd.DataFrame(columns=["prover_label", "median_time", "count"])
    g = (
        solved.groupby("prover_label", as_index=False)["execution_time"]
        .agg(median_time="median", count="count")
        .sort_values("median_time", ascending=False)
    )
    return g


def timeout_rate_by_prover(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=["prover_label", "timeout_rate", "timeouts", "total"])
    g = df.groupby("prover_label").agg(
        total=("is_timeout", "count"),
        timeouts=("is_timeout", "sum"),
    )
    g["timeout_rate"] = g["timeouts"] / g["total"] * 100.0
    return g.reset_index().sort_values("timeout_rate", ascending=False)


def add_problem_instance_id(df: pd.DataFrame) -> pd.DataFrame:
    """
    One benchmark *problem* = one (logic, conceptual formula) pair.

    Full suite upper bound ≈ 15 logics × 200 formulae = 3000 problems
    (not raw measurement rows, which can exceed this when multiple
    configurations / reductions exist for the same prover family).
    """
    work = df if "logical_formula_id" in df.columns else add_logical_formula_columns(df)
    out = work.copy()
    out["problem_instance_id"] = (
        out["logic"].astype(str) + "|" + out["logical_formula_id"].astype(str)
    )
    out["problem_label"] = (
        out["logic"].astype(str)
        + " · "
        + out["sat_status"].fillna("").astype(str)
        + " · "
        + out["formulae_display_id"].astype(str)
    )
    return out


def timeout_heatmap(df: pd.DataFrame) -> pd.DataFrame:
    """Legacy pivot: logic × prover_label → timeout rate % (aggregate view)."""
    if df.empty:
        return pd.DataFrame()
    g = df.groupby(["logic", "prover_label"]).agg(
        total=("is_timeout", "count"),
        timeouts=("is_timeout", "sum"),
    )
    g["rate"] = g["timeouts"] / g["total"] * 100.0
    pivot = g["rate"].unstack(fill_value=0.0)
    return pivot


def runtime_heatmap_matrix(
    df: pd.DataFrame,
    logic: Optional[str] = None,
    timeout_seconds: Optional[float] = None,
) -> tuple[pd.DataFrame, float]:
    """
    Literature-style runtime heatmap: each *cell* is one individual formula
    under one prover (not an aggregate of 100 formulae).

    Rows  = individual problem instances (logic · sat/unsat · formula)
    Cols  = prover labels
    Values = execution time in seconds; timeouts use timeout_seconds (or
             inferred cutoff) so they appear as the slowest / hardest cases.

    Returns (pivot DataFrame, timeout_seconds used).
    """
    if df.empty:
        return pd.DataFrame(), 100.0

    work = add_problem_instance_id(df)
    if logic:
        work = work[work["logic"] == logic]
    if work.empty:
        return pd.DataFrame(), 100.0

    # Infer timeout cutoff from data (common wall-clock limit ~100s)
    solved = work.loc[~work["is_timeout"], "execution_time"].dropna()
    if timeout_seconds is None:
        if len(solved):
            timeout_seconds = max(100.0, float(solved.max()) * 1.05)
        else:
            timeout_seconds = 100.0

    # One value per (problem, prover): keep the first / mean of duplicates
    work = work.copy()
    work["time_for_heat"] = work["execution_time"]
    work.loc[work["is_timeout"], "time_for_heat"] = float(timeout_seconds)

    # Prefer min time if duplicate rows exist for same problem+prover
    agg = (
        work.groupby(["problem_label", "prover_label"], as_index=False)["time_for_heat"]
        .min()
    )
    pivot = agg.pivot(
        index="problem_label", columns="prover_label", values="time_for_heat"
    )
    # Sort by family first so each family forms a contiguous block of rows
    order = (
        work.groupby("problem_label")["family_short"]
        .first()
        .reindex(pivot.index)
        .fillna("")
    )
    pivot = pivot.loc[order.sort_values(kind="stable").index]

    # Family of each row, in the same order as the pivot
    row_families = (
        work.groupby("problem_label")["family_short"]
        .first()
        .reindex(pivot.index)
        .fillna("")
        .tolist()
    )
    return pivot, float(timeout_seconds), row_families


def median_time_by_logic(df: pd.DataFrame) -> pd.DataFrame:
    """
    Median solving time by logic, pooling *all provers* and *all successful
    runs* for that logic. Label clearly in the UI.
    """
    solved = df[~df["is_timeout"]]
    if solved.empty:
        return pd.DataFrame(columns=["logic", "median_time", "n"])
    g = (
        solved.groupby("logic", as_index=False)["execution_time"]
        .agg(median_time="median", n="count")
        .sort_values("median_time", ascending=False)
    )
    return g


def performance_profile(df: pd.DataFrame, max_time: Optional[float] = None) -> pd.DataFrame:
    """
    Cactus / performance-profile data (literature orientation):

    For each prover, take *unique problem instances* (logic + conceptual formula),
    keep the best (minimum) successful runtime, sort times ascending, then:

      solved_count = 1, 2, 3, …   (horizontal axis in the plot)
      time         = runtime of the k-th solved problem (vertical axis)

    Deduplication prevents double-counting the same formula under multiple
    reductions, so the number of problems solved stays within the suite bound
    (≈ 15 × 200 = 3000 on the full collection for one configuration).
    """
    if df.empty:
        return pd.DataFrame(columns=["prover_label", "time", "solved_count"])

    work = add_problem_instance_id(df)
    records = []

    for label, group in work.groupby("prover_label"):
        # Best successful time per unique problem; timeouts ignored for cactus
        solved = group.loc[~group["is_timeout"]].copy()
        if solved.empty:
            records.append({"prover_label": label, "time": 0.0, "solved_count": 0})
            continue
        best = (
            solved.groupby("problem_instance_id")["execution_time"]
            .min()
            .dropna()
            .sort_values()
        )
        if best.empty:
            records.append({"prover_label": label, "time": 0.0, "solved_count": 0})
            continue
        for i, t in enumerate(best.to_list(), start=1):
            records.append(
                {
                    "prover_label": label,
                    "time": float(t),
                    "solved_count": i,
                }
            )
        if max_time is not None and float(best.iloc[-1]) < max_time:
            records.append(
                {
                    "prover_label": label,
                    "time": float(max_time),
                    "solved_count": int(len(best)),
                }
            )
    return pd.DataFrame(records)


def count_problem_instances(df: pd.DataFrame) -> int:
    """Unique (logic, conceptual formula) problems in the filtered frame."""
    if df.empty:
        return 0
    work = add_problem_instance_id(df)
    return int(work["problem_instance_id"].nunique())


def sample_results_table(df: pd.DataFrame, n: int = 50) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()
    work = df if "logical_formula_id" in df.columns else add_logical_formula_columns(df)
    out = work[
        [
            "family_short",
            "formula_id",
            "logic",
            "prover_label",
            "execution_time",
            "is_timeout",
            "sat_status",
            "formulae_display_id",
        ]
    ].copy()
    out["Formula ID"] = out["formulae_display_id"]
    out["timeout"] = out["is_timeout"].map({True: "Yes", False: "No"})
    out["time_s"] = out.apply(
        lambda r: "TIMEOUT"
        if r["is_timeout"]
        else (
            f"{r['execution_time']:.3f}" if pd.notna(r["execution_time"]) else "—"
        ),
        axis=1,
    )
    return out.head(n)[
        ["Formula ID", "family_short", "logic", "prover_label", "time_s", "timeout", "sat_status"]
    ].rename(
        columns={
            "family_short": "Family",
            "logic": "Logic",
            "prover_label": "Prover",
            "time_s": "Time (s)",
            "timeout": "Timeout",
            "sat_status": "Sat/Unsat",
        }
    )


def distinct_values(df: pd.DataFrame) -> dict:
    if df.empty:
        return {
            "logics": [],
            "provers": [],
            "prover_labels": [],
            "families": [],
            "sat_statuses": [],
        }
    return {
        "logics": sorted(df["logic"].dropna().unique().tolist()),
        "provers": sorted(df["prover"].dropna().unique().tolist()),
        "prover_labels": sorted(df["prover_label"].dropna().unique().tolist()),
        "families": sorted(df["family_short"].dropna().unique().tolist()),
        "sat_statuses": sorted(df["sat_status"].dropna().unique().tolist()),
    }
