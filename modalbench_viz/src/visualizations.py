"""
Plotly chart builders for ModalBench Viz.

Author: Iqbal Hussain Syed
Copyright (c) 2026 Iqbal Hussain Syed
MSc Data Science and Artificial Intelligence (COMP702 dissertation), University of Liverpool
"""

from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from .analytics import (
    count_problem_instances,
    median_time_by_logic,
    median_time_by_prover,
    performance_profile,
    runtime_heatmap_matrix,
    timeout_rate_by_prover,
)


# Palette aligned with mockup (blue / green / orange / purple)
PALETTE = [
    "#3B82F6",  # blue
    "#10B981",  # green
    "#F59E0B",  # amber
    "#8B5CF6",  # purple
    "#EF4444",  # red
    "#06B6D4",  # cyan
    "#EC4899",  # pink
    "#84CC16",  # lime
]

# Fixed colour per prover configuration, so a prover has the same colour in every chart
PROVER_COLORS = {
    "CEGARBox (Ax_mlple)": "#3B82F6",
    "CEGARBox (Def_mlple)": "#10B981",
    "KSP (Ax_mlple, cord_mlple)": "#F59E0B",
    "KSP (Def_mlple)": "#8B5CF6",
    "KSP (cord_mlple)": "#EF4444",
    "KSP (cord_ple_ires)": "#06B6D4",
    "Spartacus (Ax_mlple)": "#EC4899",
    "Spartacus (Def_mlple)": "#84CC16",
}


def prover_color(label: str) -> str:
    """Colour for a prover label; unknown labels get a stable colour from PALETTE."""
    if label in PROVER_COLORS:
        return PROVER_COLORS[label]
    return PALETTE[sum(map(ord, str(label))) % len(PALETTE)]

LAYOUT_DEFAULTS = dict(
    paper_bgcolor="#ffffff",
    plot_bgcolor="#ffffff",
    font=dict(family="Inter, Segoe UI, sans-serif", size=13, color="#0f172a"),
    title_font=dict(color="#0f172a", size=15),
    margin=dict(l=40, r=20, t=50, b=40),
)


def chart_median_time_by_prover(df: pd.DataFrame) -> go.Figure:
    data = median_time_by_prover(df)
    if data.empty:
        return _empty_fig("Median Execution Time by Prover")

    fig = go.Figure(
        go.Bar(
            x=data["median_time"],
            y=data["prover_label"],
            orientation="h",
            marker=dict(
                color=[prover_color(l) for l in data["prover_label"]],
                cornerradius=6,
            ),
            text=[f"{t:.2f}s" for t in data["median_time"]],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="<b>%{y}</b><br>Median: %{x:.3f}s<extra></extra>",
        )
    )
    fig.update_layout(
        title="Median Execution Time by Prover (log scale)",
        xaxis_title="Median time (s)",
        yaxis_title="",
        xaxis_type="log",
        height=360,
        showlegend=False,
        **LAYOUT_DEFAULTS,
    )
    fig.update_layout(margin=dict(l=40, r=60, t=50, b=40))
    fig.update_xaxes(
        gridcolor="#e2e8f0",
        tickvals=[0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100],
    )
    fig.update_yaxes(gridcolor="#e2e8f0")
    return fig


def chart_timeout_rate_bars(df: pd.DataFrame) -> go.Figure:
    """
    Timeout rate by prover as a *bar chart* (preferred over a pie/donut so
    rates for Spartacus vs KSP etc. are easy to compare).
    """
    data = timeout_rate_by_prover(df)
    if data.empty:
        return _empty_fig("Timeout Rate by Prover")

    data = data.sort_values("timeout_rate", ascending=True)
    fig = go.Figure(
        go.Bar(
            x=data["timeout_rate"],
            y=data["prover_label"],
            orientation="h",
            marker=dict(
                color=[prover_color(l) for l in data["prover_label"]],
                cornerradius=6,
            ),
            text=[f"{r:.1f}%" for r in data["timeout_rate"]],
            textposition="outside",
            customdata=np.stack(
                [data["timeouts"].astype(int), data["total"].astype(int)], axis=-1
            ),
            hovertemplate=(
                "<b>%{y}</b><br>Timeout rate: %{x:.1f}%"
                "<br>Timeouts: %{customdata[0]} / %{customdata[1]} runs"
                "<extra></extra>"
            ),
        )
    )
    fig.update_layout(
        title="Timeout Rate by Prover",
        xaxis_title="Timeout rate (%)",
        yaxis_title="",
        height=360,
        showlegend=False,
        xaxis=dict(range=[0, max(100.0, float(data["timeout_rate"].max()) * 1.15)]),
        **LAYOUT_DEFAULTS,
    )
    fig.update_xaxes(gridcolor="#e2e8f0")
    fig.update_yaxes(gridcolor="#e2e8f0")
    return fig


# Backwards-compatible alias (old donut name)
def chart_timeout_donut(df: pd.DataFrame) -> go.Figure:
    return chart_timeout_rate_bars(df)


def chart_runtime_heatmap(
    df: pd.DataFrame,
    logic: Optional[str] = None,
) -> go.Figure:
    """
    Runtime heatmap in the style used in the automated-reasoning literature:

    - Each *row* is one individual formula (problem instance)
    - Each *column* is one prover / configuration
    - Colour = wall-clock time in seconds (timeouts mapped to the cutoff)

    This is *not* a timeout-rate block over 100 formulae at once.
    """
    pivot, t_cut, row_families = runtime_heatmap_matrix(df, logic=logic)
    if pivot.empty:
        return _empty_fig("Runtime Heatmap (Formula × Prover)")

    n_rows = len(pivot)
    y_labels = [f"{i+1}" for i in range(n_rows)]
    full_labels = list(pivot.index.astype(str))

    # One tick per benchmark family, placed at the middle of its block of rows
    fam_ticks, fam_text, fam_boundaries = [], [], []
    if row_families:
        start = 0
        for i in range(1, n_rows + 1):
            if i == n_rows or row_families[i] != row_families[start]:
                fam_ticks.append((start + i - 1) / 2)
                fam_text.append(row_families[start])
                if i < n_rows:
                    fam_boundaries.append(i - 0.5)
                start = i

    z = pivot.values.astype(float)
    # Log-friendly display: plot log10(time) but show seconds in hover
    z_plot = np.log10(np.clip(z, 1e-4, None))

    fig = go.Figure(
        go.Heatmap(
            z=z_plot,
            x=list(pivot.columns),
            y=y_labels,
            customdata=np.stack(
                [
                    np.tile(np.array(full_labels).reshape(-1, 1), (1, z.shape[1])),
                    z,
                ],
                axis=-1,
            ),
            colorscale="YlOrRd",
            colorbar=dict(title="log₁₀(s)"),
            hovertemplate=(
                "Formula: %{customdata[0]}<br>"
                "Prover: %{x}<br>"
                "Time: %{customdata[1]:.3f}s"
                f"<br>(timeouts shown as {t_cut:.0f}s)"
                "<extra></extra>"
            ),
        )
    )
    title_logic = f" — logic {logic}" if logic else ""
    fig.update_layout(
        title=f"Runtime Heatmap (individual formulae × provers){title_logic}",
        xaxis_title="Prover",
        yaxis_title=f"Formula index (1…{n_rows}; hover for id)",
        height=min(900, max(420, 12 * n_rows + 120)),
        **LAYOUT_DEFAULTS,
    )
    # Label the y-axis by benchmark family instead of row number
    if fam_ticks:
        fig.update_yaxes(
            tickmode="array",
            tickvals=fam_ticks,
            ticktext=fam_text,
            tickfont=dict(size=10),
        )
        fig.update_layout(yaxis_title="Benchmark family")
        for b in fam_boundaries:
            fig.add_hline(y=b, line=dict(color="white", width=1))
    elif n_rows > 40:
        fig.update_yaxes(showticklabels=False)
    return fig


def chart_timeout_heatmap(df: pd.DataFrame) -> go.Figure:
    """Deprecated aggregate view — kept only if needed; prefer runtime heatmap."""
    return chart_runtime_heatmap(df)


def chart_box_times(df: pd.DataFrame) -> go.Figure:
    """Box plot of *successful* runtimes only (timeouts excluded)."""
    solved = df[~df["is_timeout"]].copy()
    if solved.empty:
        return _empty_fig("Execution Time Distribution")

    fig = px.box(
        solved,
        x="prover_label",
        y="execution_time",
        color="prover_label",
        color_discrete_map={l: prover_color(l) for l in solved["prover_label"].unique()},
        log_y=True,
        points="outliers",
    )
    fig.update_layout(
        title="Execution Time Distribution by Prover (solved runs only, log scale)",
        xaxis_title="Prover",
        yaxis_title="Time (s)",
        showlegend=False,
        height=420,
        **LAYOUT_DEFAULTS,
    )
    # Ensure axis is driven by actual solved times, not timeout sentinel
    ymin = max(solved["execution_time"].min() * 0.5, 1e-3)
    ymax = solved["execution_time"].max() * 1.2
    fig.update_yaxes(type="log", range=[np.log10(ymin), np.log10(ymax)])
    return fig


def chart_cactus(df: pd.DataFrame) -> go.Figure:
    """
    Cactus plot (literature orientation):

      horizontal axis = number of problems solved
      vertical axis   = time (s)

    Problem instances are unique (logic + conceptual formula) so the solved
    count stays within the suite bound (≈ 3000 on the full collection).
    """
    profile = performance_profile(df)
    if profile.empty:
        return _empty_fig("Performance Profile (Cactus)")

    n_problems = count_problem_instances(df)
    fig = go.Figure()
    for i, (label, group) in enumerate(profile.groupby("prover_label")):
        g = group.sort_values("solved_count")
        fig.add_trace(
            go.Scatter(
                x=g["solved_count"],
                y=g["time"],
                mode="lines",
                name=label,
                line=dict(width=2.5, color=prover_color(label)),
                hovertemplate=(
                    "<b>%{fullData.name}</b><br>"
                    "Problems solved: %{x}<br>"
                    "Time: %{y:.3f}s"
                    "<extra></extra>"
                ),
            )
        )
    # Cap x-axis slightly above suite size so 4000-scale axes disappear
    x_max = max(n_problems, int(profile["solved_count"].max()) if len(profile) else 0)
    x_max = min(max(x_max, 1), 3000) if n_problems <= 3000 else x_max

    fig.update_layout(
        title="Cactus Plot (performance profile)",
        xaxis_title="Problems solved",
        yaxis_title="Time (s)",
        yaxis_type="log",
        height=480,
        legend=dict(orientation="h", yanchor="top", y=-0.22, x=0),
        xaxis=dict(range=[0, x_max * 1.02 if x_max else 1]),
        **LAYOUT_DEFAULTS,
    )
    fig.update_xaxes(gridcolor="#e2e8f0")
    fig.update_yaxes(gridcolor="#e2e8f0", dtick=1)
    return fig


def chart_median_by_logic(df: pd.DataFrame) -> go.Figure:
    """
    Median solving time by modal logic, pooling all provers and all successful
    runs (clearly labelled — not “best prover only”).
    """
    data = median_time_by_logic(df)
    if data.empty:
        return _empty_fig("Median Time by Logic")

    fig = px.bar(
        data,
        x="logic",
        y="median_time",
        color="logic",
        color_discrete_sequence=PALETTE,
        text_auto=".2f",
        hover_data={"n": True, "median_time": ":.3f"},
    )
    fig.update_layout(
        title="Median Solving Time by Logic (all provers pooled, solved runs only)",
        xaxis_title="Logic",
        yaxis_title="Median time (s)",
        showlegend=False,
        height=360,
        **LAYOUT_DEFAULTS,
    )
    return fig


def chart_family_timeouts(df: pd.DataFrame) -> go.Figure:
    if df.empty:
        return _empty_fig("Timeouts by Family")
    g = (
        df.groupby("family_short")
        .agg(total=("is_timeout", "count"), timeouts=("is_timeout", "sum"))
        .reset_index()
    )
    g["rate"] = g["timeouts"] / g["total"] * 100
    g = g.sort_values("rate", ascending=True)

    fig = go.Figure(
        go.Bar(
            x=g["rate"],
            y=g["family_short"],
            orientation="h",
            marker=dict(color="#F59E0B", cornerradius=4),
            hovertemplate="<b>%{y}</b><br>Timeout rate: %{x:.1f}%<extra></extra>",
        )
    )
    fig.update_layout(
        title="Timeout Rate by Benchmark Family",
        xaxis_title="Timeout rate (%)",
        yaxis_title="",
        height=360,
        **LAYOUT_DEFAULTS,
    )
    return fig


def _empty_fig(title: str) -> go.Figure:
    fig = go.Figure()
    fig.update_layout(
        title=title,
        height=300,
        annotations=[
            dict(
                text="No data for current filters",
                xref="paper",
                yref="paper",
                x=0.5,
                y=0.5,
                showarrow=False,
                font=dict(size=14, color="#94a3b8"),
            )
        ],
        **LAYOUT_DEFAULTS,
    )
    return fig
