"""
Benchmark subset selection: pick a compact, representative set of formulae.

Methods:
  - stratified: proportional sampling across families (and optionally logics)
  - diversity: maximise performance-signature diversity (clustering)
  - statistical: stratified + hard/easy coverage by timeout difficulty
  - random: baseline uniform random sample of formula keys

Author: Iqbal Hussain Syed
Copyright (c) 2026 Iqbal Hussain Syed
MSc Computer Science (COMP702), University of Liverpool
"""

from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

from .analytics import add_logical_formula_columns


def _ensure_ids(df: pd.DataFrame) -> pd.DataFrame:
    """Ensure conceptual formula IDs exist (≈200 on full suite, not per-logic 1600)."""
    if "logical_formula_id" not in df.columns:
        return add_logical_formula_columns(df)
    return df


def _id_col() -> str:
    return "logical_formula_id"


def _formula_feature_matrix(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Build a formula × prover feature matrix.
    Features per prover: mean time (timeouts → large sentinel), timeout rate.
    Indexed by conceptual logical_formula_id.
    """
    work = _ensure_ids(df)
    col = _id_col()

    max_t = work.loc[~work["is_timeout"], "execution_time"].max()
    if pd.isna(max_t) or max_t <= 0:
        max_t = 100.0
    sentinel = float(max_t) * 1.5

    work = work.copy()
    work["time_fill"] = work["execution_time"].fillna(sentinel)
    work.loc[work["is_timeout"], "time_fill"] = sentinel

    pivot_time = work.pivot_table(
        index=col,
        columns="prover_label",
        values="time_fill",
        aggfunc="mean",
    )
    pivot_to = work.pivot_table(
        index=col,
        columns="prover_label",
        values="is_timeout",
        aggfunc="mean",
    )
    pivot_to = pivot_to.add_suffix("_to")
    features = pd.concat([pivot_time, pivot_to], axis=1).fillna(sentinel)

    meta = (
        work.groupby(col)
        .agg(
            family_short=("family_short", "first"),
            sat_status=("sat_status", "first"),
            timeout_rate=("is_timeout", "mean"),
            median_time=("execution_time", "median"),
        )
        .reindex(features.index)
    )
    return features, meta


def select_random(df: pd.DataFrame, target_size: int, seed: int = 42) -> list[str]:
    work = _ensure_ids(df)
    col = _id_col()
    keys = work[col].dropna().unique().tolist()
    if len(keys) <= target_size:
        return sorted(keys)
    rng = np.random.default_rng(seed)
    chosen = rng.choice(keys, size=target_size, replace=False)
    return sorted(chosen.tolist())


def select_stratified(df: pd.DataFrame, target_size: int, seed: int = 42) -> list[str]:
    """Proportional sample across family_short."""
    work = _ensure_ids(df)
    col = _id_col()
    meta = (
        work.groupby(col)
        .agg(family_short=("family_short", "first"))
        .reset_index()
    )
    if len(meta) <= target_size:
        return sorted(meta[col].tolist())

    rng = np.random.default_rng(seed)
    groups = meta.groupby("family_short")
    sizes = groups.size()
    alloc = (sizes / sizes.sum() * target_size).round().astype(int).clip(lower=1)
    while alloc.sum() > target_size:
        alloc.loc[alloc.idxmax()] -= 1
    while alloc.sum() < target_size:
        alloc.loc[alloc.idxmax()] += 1

    chosen: list[str] = []
    for fam, n in alloc.items():
        members = groups.get_group(fam)[col].tolist()
        n = min(n, len(members))
        pick = rng.choice(members, size=n, replace=False)
        chosen.extend(pick.tolist())

    chosen = list(dict.fromkeys(chosen))
    if len(chosen) > target_size:
        chosen = list(rng.choice(chosen, size=target_size, replace=False))
    if len(chosen) < target_size:
        remaining = [k for k in meta[col] if k not in chosen]
        need = target_size - len(chosen)
        if remaining:
            extra = rng.choice(remaining, size=min(need, len(remaining)), replace=False)
            chosen.extend(extra.tolist())
    return sorted(chosen)


def select_statistical(df: pd.DataFrame, target_size: int, seed: int = 42) -> list[str]:
    """
    Stratified by family, then within each family cover easy / medium / hard
    bands by timeout rate across provers.
    """
    work = _ensure_ids(df)
    col = _id_col()
    features, meta = _formula_feature_matrix(work)
    if len(meta) <= target_size:
        return sorted(meta.index.tolist())

    meta = meta.copy()
    meta["difficulty"] = pd.cut(
        meta["timeout_rate"].fillna(0),
        bins=[-0.01, 0.05, 0.5, 1.01],
        labels=["easy", "medium", "hard"],
    )
    meta = meta.reset_index()

    rng = np.random.default_rng(seed)
    fam_sizes = meta.groupby("family_short").size()
    fam_alloc = (fam_sizes / fam_sizes.sum() * target_size).round().astype(int).clip(lower=1)
    while fam_alloc.sum() > target_size:
        fam_alloc.loc[fam_alloc.idxmax()] -= 1
    while fam_alloc.sum() < target_size:
        fam_alloc.loc[fam_alloc.idxmax()] += 1

    chosen: list[str] = []
    for fam, n in fam_alloc.items():
        sub = meta[meta["family_short"] == fam]
        bands = sub.groupby("difficulty", observed=False)
        band_sizes = bands.size()
        if band_sizes.sum() == 0:
            continue
        band_alloc = (band_sizes / band_sizes.sum() * n).round().astype(int)
        if band_alloc.sum() == 0:
            band_alloc.iloc[0] = n
        while band_alloc.sum() > n:
            if band_alloc.max() > 0:
                band_alloc.loc[band_alloc.idxmax()] -= 1
        while band_alloc.sum() < n:
            band_alloc.loc[band_alloc.idxmax()] += 1

        for band, bn in band_alloc.items():
            members = (
                bands.get_group(band)[col].tolist()
                if band in bands.groups and bn > 0
                else []
            )
            if not members:
                continue
            bn = min(int(bn), len(members))
            pick = rng.choice(members, size=bn, replace=False)
            chosen.extend(pick.tolist())

    chosen = list(dict.fromkeys(chosen))
    if len(chosen) < target_size:
        remaining = [k for k in meta[col] if k not in set(chosen)]
        need = target_size - len(chosen)
        if remaining:
            extra = rng.choice(remaining, size=min(need, len(remaining)), replace=False)
            chosen.extend(extra.tolist())
    if len(chosen) > target_size:
        chosen = list(rng.choice(chosen, size=target_size, replace=False))
    return sorted(chosen)


def select_diversity(df: pd.DataFrame, target_size: int, seed: int = 42) -> list[str]:
    """
    Cluster formulae by performance signature; pick medoids from each cluster
    to maximise diversity of prover behaviour.
    """
    work = _ensure_ids(df)
    features, meta = _formula_feature_matrix(work)
    if len(features) <= target_size:
        return sorted(features.index.tolist())

    n_clusters = min(target_size, len(features))
    scaler = StandardScaler()
    X = scaler.fit_transform(features.values)
    kmeans = KMeans(n_clusters=n_clusters, random_state=seed, n_init=10)
    labels = kmeans.fit_predict(X)

    chosen: list[str] = []
    keys = features.index.to_numpy()
    for c in range(n_clusters):
        idx = np.where(labels == c)[0]
        if len(idx) == 0:
            continue
        center = kmeans.cluster_centers_[c]
        dists = np.linalg.norm(X[idx] - center, axis=1)
        medoid_i = idx[int(np.argmin(dists))]
        chosen.append(str(keys[medoid_i]))

    chosen = list(dict.fromkeys(chosen))
    if len(chosen) < target_size:
        extra = select_stratified(work, target_size, seed=seed)
        for k in extra:
            if k not in chosen:
                chosen.append(k)
            if len(chosen) >= target_size:
                break
    return sorted(chosen[:target_size])


METHODS = {
    "Statistical Selection": select_statistical,
    "Stratified by Family": select_stratified,
    "Diversity (Clustering)": select_diversity,
    "Random Baseline": select_random,
}


def run_selection(
    df: pd.DataFrame,
    method: str,
    target_size: int,
    seed: int = 42,
) -> dict:
    """
    Run a selection method and compute preservation metrics vs full set.
    Keys are conceptual logical_formula_id values.
    """
    work = _ensure_ids(df)
    col = _id_col()

    if work.empty:
        return {
            "selected_keys": [],
            "target_size": target_size,
            "actual_size": 0,
            "preserved_variance": 0.0,
            "timeout_pattern_preserved": 0.0,
            "ranking_correlation": 0.0,
            "subset_df": work,
            "method": method,
        }

    fn = METHODS.get(method, select_statistical)
    keys = fn(work, target_size=target_size, seed=seed)
    subset = work[work[col].isin(keys)].copy()

    metrics = evaluate_preservation(work, subset)
    metrics.update(
        {
            "selected_keys": keys,
            "target_size": target_size,
            "actual_size": len(keys),
            "subset_df": subset,
            "method": method,
        }
    )
    return metrics


def evaluate_preservation(full: pd.DataFrame, subset: pd.DataFrame) -> dict:
    """
    Compare subset vs full on:
      - variance of (log) execution times
      - timeout rate pattern (per-prover)
      - ranking correlation of provers by median time
    """

    def prover_timeout_rates(d: pd.DataFrame) -> pd.Series:
        return d.groupby("prover_label")["is_timeout"].mean()

    def prover_median_times(d: pd.DataFrame) -> pd.Series:
        solved = d[~d["is_timeout"]]
        if solved.empty:
            return pd.Series(dtype=float)
        return solved.groupby("prover_label")["execution_time"].median()

    full_to = prover_timeout_rates(full)
    sub_to = prover_timeout_rates(subset)
    common = full_to.index.intersection(sub_to.index)

    if len(common) >= 2:
        corr = float(np.corrcoef(full_to[common], sub_to[common])[0, 1])
        if np.isnan(corr):
            corr = 0.0
        denom = np.abs(full_to[common]).sum() + 1e-9
        l1 = np.abs(full_to[common] - sub_to[common]).sum()
        to_preserve = float(max(0.0, 1.0 - l1 / denom) * 100.0)
    elif len(common) == 1:
        corr = 1.0
        to_preserve = 100.0 - abs(float(full_to[common[0]] - sub_to[common[0]])) * 100.0
        to_preserve = float(max(0.0, min(100.0, to_preserve)))
    else:
        corr = 0.0
        to_preserve = 0.0

    def log_std(d: pd.DataFrame) -> float:
        t = d.loc[~d["is_timeout"], "execution_time"].dropna()
        if len(t) < 2:
            return 0.0
        return float(np.std(np.log1p(t)))

    full_std = log_std(full)
    sub_std = log_std(subset)
    if full_std > 1e-12:
        ratio = min(sub_std / full_std, full_std / max(sub_std, 1e-12))
        var_preserve = float(ratio * 100.0)
    else:
        var_preserve = 100.0 if sub_std < 1e-12 else 50.0

    full_med = prover_median_times(full)
    sub_med = prover_median_times(subset)
    common_m = full_med.index.intersection(sub_med.index)
    if len(common_m) >= 2:
        rank_corr = float(full_med[common_m].corr(sub_med[common_m], method="spearman"))
        if np.isnan(rank_corr):
            rank_corr = 0.0
    else:
        rank_corr = 0.0

    full_rate = float(full["is_timeout"].mean()) if len(full) else 0.0
    sub_rate = float(subset["is_timeout"].mean()) if len(subset) else 0.0
    rate_sim = float(max(0.0, 1.0 - abs(full_rate - sub_rate)) * 100.0)
    to_preserve = 0.5 * to_preserve + 0.5 * rate_sim

    return {
        "preserved_variance": round(var_preserve, 1),
        "timeout_pattern_preserved": round(to_preserve, 1),
        "ranking_correlation": round(rank_corr, 3),
        "full_timeout_rate": round(full_rate * 100.0, 2),
        "subset_timeout_rate": round(sub_rate * 100.0, 2),
        "timeout_rate_corr": round(corr, 3),
    }
