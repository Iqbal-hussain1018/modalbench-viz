"""
ModalBench Viz – Streamlit dashboard entry point.

Run locally:
    pip install -r requirements.txt
    streamlit run app.py

Author: Iqbal Hussain Syed
Copyright (c) 2026 Iqbal Hussain Syed
MSc Data Science and Artificial Intelligence (COMP702 dissertation), University of Liverpool
Supervisor: Ullrich Hustadt
"""

from __future__ import annotations

import io
import os
import sys
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

# Ensure package imports work when launched via `streamlit run app.py`
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.analytics import (
    count_conceptual_formulae,
    distinct_values,
    filter_dataframe,
    measurements_to_dataframe,
    sample_results_table,
    summary_stats,
)
from src.database import clear_all_data, count_measurements, get_session_factory, init_db
from src.ingest import ingest_directory, ingest_paths
from src.subset_selection import METHODS, run_selection
from src.visualizations import (
    chart_box_times,
    chart_cactus,
    chart_family_timeouts,
    chart_median_by_logic,
    chart_median_time_by_prover,
    chart_runtime_heatmap,
    chart_timeout_rate_bars,
)

# ---------------------------------------------------------------------------
# Page config & styling
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="ModalBench Viz",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

    /* Force light, high-contrast theme (fixes text blending into background) */
    html, body, [class*="css"], .stApp, [data-testid="stAppViewContainer"],
    [data-testid="stHeader"], .main, .block-container {
        font-family: 'Inter', 'Segoe UI', sans-serif !important;
        color: #0f172a !important;
    }
    .stApp, [data-testid="stAppViewContainer"] {
        background-color: #eef2f7 !important;
    }
    .block-container {
        padding-top: 1.2rem !important;
        background-color: transparent !important;
    }

    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}

    /* Streamlit text elements — always dark on light */
    .stMarkdown, .stMarkdown p, .stMarkdown li, .stMarkdown span,
    .stCaption, label, .stSelectbox label, .stMultiSelect label,
    [data-testid="stWidgetLabel"] p, [data-testid="stMarkdownContainer"] p,
    [data-testid="stMarkdownContainer"] h1,
    [data-testid="stMarkdownContainer"] h2,
    [data-testid="stMarkdownContainer"] h3,
    [data-testid="stMarkdownContainer"] h4 {
        color: #0f172a !important;
    }
    h1, h2, h3, h4, h5 {
        color: #0f172a !important;
    }

    /* Header bar (white text on blue is intentional) */
    .mbv-header {
        background: linear-gradient(90deg, #1e3a8a 0%, #1d4ed8 100%);
        color: #ffffff !important;
        padding: 0.9rem 1.5rem;
        border-radius: 12px;
        margin-bottom: 1.1rem;
        box-shadow: 0 4px 14px rgba(30, 58, 138, 0.28);
        border: 1px solid #1e40af;
    }
    .mbv-header h1 {
        font-size: 1.4rem;
        font-weight: 700;
        margin: 0;
        color: #ffffff !important;
        letter-spacing: -0.02em;
    }
    .mbv-header span, .mbv-header p {
        font-size: 0.88rem;
        color: #e0e7ff !important;
        opacity: 1 !important;
    }

    /* KPI cards — solid white, dark text, strong border */
    .kpi-card {
        background: #ffffff !important;
        border-radius: 12px;
        padding: 1.05rem 1.2rem;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.08);
        border: 1px solid #cbd5e1;
        min-height: 110px;
    }
    .kpi-label {
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.05em;
        color: #475569 !important;
        text-transform: uppercase;
        margin-bottom: 0.4rem;
    }
    .kpi-value {
        font-size: 1.7rem;
        font-weight: 800;
        color: #0f172a !important;
        line-height: 1.15;
    }
    .kpi-value.accent-orange { color: #c2410c !important; }
    .kpi-value.accent-blue { color: #1d4ed8 !important; }
    .kpi-value.accent-green { color: #047857 !important; }
    .kpi-sub {
        font-size: 0.78rem;
        color: #64748b !important;
        margin-top: 0.3rem;
        font-weight: 500;
    }

    /* Bordered panels: white surface + readable headings */
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background: #ffffff !important;
        border-radius: 12px !important;
        border: 1px solid #cbd5e1 !important;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.06);
        padding: 0.35rem 0.25rem;
    }
    div[data-testid="stVerticalBlockBorderWrapper"] h1,
    div[data-testid="stVerticalBlockBorderWrapper"] h2,
    div[data-testid="stVerticalBlockBorderWrapper"] h3,
    div[data-testid="stVerticalBlockBorderWrapper"] h4,
    div[data-testid="stVerticalBlockBorderWrapper"] p,
    div[data-testid="stVerticalBlockBorderWrapper"] span,
    div[data-testid="stVerticalBlockBorderWrapper"] label {
        color: #0f172a !important;
    }

    /* Dataframes / tables */
    [data-testid="stDataFrame"],
    [data-testid="stDataFrame"] * {
        color: #0f172a !important;
    }
    [data-testid="stDataFrame"] {
        background: #ffffff !important;
        border: 1px solid #cbd5e1;
        border-radius: 8px;
    }

    /* Sidebar */
    section[data-testid="stSidebar"] {
        background: #ffffff !important;
        border-right: 1px solid #cbd5e1;
    }
    section[data-testid="stSidebar"] * {
        color: #0f172a !important;
    }
    section[data-testid="stSidebar"] h2 {
        font-size: 0.85rem !important;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #334155 !important;
        font-weight: 700 !important;
    }
    section[data-testid="stSidebar"] .stButton > button {
        border: 1px solid #94a3b8;
        color: #0f172a !important;
        background: #f8fafc !important;
    }
    section[data-testid="stSidebar"] .stButton > button:hover {
        border-color: #1d4ed8;
        color: #1d4ed8 !important;
    }

    .subtitle {
        color: #334155 !important;
        font-size: 0.95rem;
        margin-top: -0.35rem;
        margin-bottom: 0.85rem;
        font-weight: 500;
    }
    .subtitle b {
        color: #0f172a !important;
    }

    /* Tabs */
    button[data-baseweb="tab"] {
        color: #334155 !important;
        font-weight: 600 !important;
    }
    button[data-baseweb="tab"][aria-selected="true"] {
        color: #1d4ed8 !important;
    }

    /* Preservation chips */
    .preserve-chip {
        display: inline-block;
        background: #d1fae5 !important;
        color: #065f46 !important;
        border: 1px solid #6ee7b7;
        border-radius: 999px;
        padding: 0.3rem 0.8rem;
        font-size: 0.85rem;
        font-weight: 700;
        margin-right: 0.5rem;
        margin-top: 0.4rem;
    }

    /* Primary buttons */
    .stButton > button[kind="primary"],
    button[data-testid="baseButton-primary"] {
        background-color: #1d4ed8 !important;
        color: #ffffff !important;
        border: 1px solid #1e40af !important;
        font-weight: 600 !important;
    }

    /* Captions */
    [data-testid="stCaptionContainer"], .stCaption {
        color: #475569 !important;
    }

    /* Plotly chart titles inherit better contrast */
    .js-plotly-plot .gtitle {
        fill: #0f172a !important;
    }
</style>
"""

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Session / data loading
# ---------------------------------------------------------------------------

DEFAULT_DATA_DIR = ROOT.parent / "Syed_Data"
DB_PATH = ROOT / "db" / "modalbench.db"

# Data tools (upload, import, reload, clear) change the database, so they are hidden
# in the public app. To show them locally, start the app with MODALBENCH_ADMIN=1.
SHOW_ADMIN_TOOLS = os.environ.get("MODALBENCH_ADMIN") == "1"


@st.cache_resource
def _session_factory():
    init_db(DB_PATH)
    return get_session_factory(DB_PATH)


def get_session():
    return _session_factory()()


@st.cache_data(show_spinner=False)
def load_dataframe(_db_mtime: float) -> pd.DataFrame:
    """Cache DF keyed by DB file mtime so reloads pick up new data."""
    Session = _session_factory()
    with Session() as session:
        return measurements_to_dataframe(session)


def db_mtime() -> float:
    if DB_PATH.exists():
        return DB_PATH.stat().st_mtime
    return 0.0


def ensure_data_loaded() -> pd.DataFrame:
    """Load from DB; if empty and default dataset exists, auto-ingest."""
    Session = _session_factory()
    with Session() as session:
        n = count_measurements(session)
    if n == 0 and DEFAULT_DATA_DIR.is_dir():
        with st.spinner(f"First run: importing benchmarks from {DEFAULT_DATA_DIR} …"):
            with Session() as session:
                summary = ingest_directory(session, DEFAULT_DATA_DIR)
            st.success(
                f"Imported {summary['files_processed']} files "
                f"({summary['measurements_added']:,} measurements)."
            )
            st.cache_data.clear()
    return load_dataframe(db_mtime())


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

st.markdown(
    """
    <div class="mbv-header">
        <h1>📊 ModalBench Viz</h1>
        <span>Iqbal Hussain Syed &nbsp;|&nbsp; Modal Logic Theorem Prover Benchmark Analysis</span>
    </div>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Sidebar: data management + filters
# ---------------------------------------------------------------------------

with st.sidebar:
    if SHOW_ADMIN_TOOLS:
        st.markdown("## Data")
        uploaded = st.file_uploader(
            "Upload CSV Files",
            type=["csv"],
            accept_multiple_files=True,
            help="Semicolon-delimited benchmark result files",
        )
        col_a, col_b = st.columns(2)
        with col_a:
            do_upload = st.button("Import upload", width="stretch")
        with col_b:
            do_reload = st.button("Reload dataset", width="stretch")

        if st.button("Import Syed_Data folder", width="stretch"):
            if DEFAULT_DATA_DIR.is_dir():
                Session = _session_factory()
                with Session() as session:
                    with st.spinner("Importing…"):
                        summary = ingest_directory(session, DEFAULT_DATA_DIR)
                st.cache_data.clear()
                st.success(
                    f"{summary['files_processed']} new files, "
                    f"{summary['measurements_added']:,} rows "
                    f"({summary['files_skipped']} skipped)."
                )
                st.rerun()
            else:
                st.error(f"Folder not found: {DEFAULT_DATA_DIR}")

        if do_upload and uploaded:
            Session = _session_factory()
            tmp_paths = []
            with tempfile.TemporaryDirectory() as tmp:
                for f in uploaded:
                    p = Path(tmp) / f.name
                    p.write_bytes(f.getvalue())
                    tmp_paths.append(p)
                with Session() as session:
                    summary = ingest_paths(session, tmp_paths)
            st.cache_data.clear()
            st.success(
                f"Imported {summary['files_processed']} files "
                f"({summary['measurements_added']:,} measurements)."
            )
            st.rerun()

        if do_reload:
            st.cache_data.clear()
            st.rerun()

        if st.button("Clear database", width="stretch"):
            Session = _session_factory()
            with Session() as session:
                clear_all_data(session)
            st.cache_data.clear()
            st.warning("Database cleared.")
            st.rerun()

        st.divider()
    st.markdown("## Filters")
    
    # Load data (may auto-import)
df_all = ensure_data_loaded()
options = distinct_values(df_all)

with st.sidebar:
    sel_logics = st.multiselect(
        "Logic",
        options=options["logics"],
        default=options["logics"],
    )
    sel_provers = st.multiselect(
        "Prover / Configuration",
        options=options["prover_labels"],
        default=options["prover_labels"],
    )
    sel_families = st.multiselect(
        "Benchmark Family",
        options=options["families"],
        default=options["families"],
    )
    sel_sat = st.multiselect(
        "Satisfiability",
        options=options["sat_statuses"],
        default=options["sat_statuses"],
    )
    if st.button("Reset All Filters", width="stretch"):
        st.rerun()

# Apply filters
df = filter_dataframe(
    df_all,
    logics=sel_logics or None,
    prover_labels=sel_provers or None,
    families=sel_families or None,
    sat_status=sel_sat or None,
)
stats = summary_stats(df)

# ---------------------------------------------------------------------------
# Main: title + export
# ---------------------------------------------------------------------------

top_l, top_r = st.columns([3, 1])
with top_l:
    st.markdown("## Dashboard")
    st.markdown(
        f'<p class="subtitle">Modal Logic Theorem Prover Benchmark Analysis · '
        f'<b>{stats["total_benchmarks"]:,}</b> measurements loaded</p>',
        unsafe_allow_html=True,
    )
with top_r:
    if not df.empty:
        csv_buf = df.to_csv(index=False).encode("utf-8")
        st.download_button(
            "⬇ Export Results",
            data=csv_buf,
            file_name="modalbench_filtered.csv",
            mime="text/csv",
            width="stretch",
        )

# ---------------------------------------------------------------------------
# KPI cards
# ---------------------------------------------------------------------------

k1, k2, k3, k4 = st.columns(4)
with k1:
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">Total Benchmarks</div>
            <div class="kpi-value accent-blue">{stats['total_benchmarks']:,}</div>
            <div class="kpi-sub">filtered measurements</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with k2:
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">Timeout Rate</div>
            <div class="kpi-value accent-orange">{stats['timeout_rate']:.0f}%</div>
            <div class="kpi-sub">{stats['timeouts']:,} timeouts · {stats['solved']:,} solved</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with k3:
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">Active Provers</div>
            <div class="kpi-value">{stats['active_provers']}</div>
            <div class="kpi-sub">distinct prover configs</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with k4:
    med = f"{stats['median_time']:.3f}s" if stats["median_time"] is not None else "—"
    sat_n = stats.get("formulae_sat", 0)
    unsat_n = stats.get("formulae_unsat", 0)
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">Formulae Analysed</div>
            <div class="kpi-value accent-green">{stats['formulae_analysed']:,}</div>
            <div class="kpi-sub">{sat_n} sat + {unsat_n} unsat · median (solved): {med}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.write("")  # spacing

if df.empty:
    st.info(
        "No measurements match the current filters. "
        "Use **Reset All Filters** in the sidebar to see all results."
    )
    st.stop()

# ---------------------------------------------------------------------------
# Charts row 1: median bar + timeout rate bars (not pie/donut)
# ---------------------------------------------------------------------------

c1, c2 = st.columns(2)
with c1:
    with st.container(border=True):
        st.plotly_chart(
            chart_median_time_by_prover(df),
            width="stretch",
            config={"displayModeBar": False},
        )
with c2:
    with st.container(border=True):
        st.plotly_chart(
            chart_timeout_rate_bars(df),
            width="stretch",
            config={"displayModeBar": False},
        )
        st.caption(
            "Share of runs per prover that hit the time limit without a result."
        )

# ---------------------------------------------------------------------------
# Sample results + subset selection
# ---------------------------------------------------------------------------

t1, t2 = st.columns([1.4, 1])
with t1:
    with st.container(border=True):
        st.markdown("#### Sample Formula Results")
        st.caption(f"Showing up to 50 of {len(df):,} filtered rows")
        st.dataframe(
            sample_results_table(df, n=50),
            width="stretch",
            hide_index=True,
            height=320,
        )

with t2:
    with st.container(border=True):
        st.markdown("#### Benchmark Subset Selection")
        method = st.selectbox(
            "Selection Method",
            options=list(METHODS.keys()),
            index=0,
        )
        n_logical = max(5, count_conceptual_formulae(df))
        target = st.number_input(
            "Target Size",
            min_value=5,
            max_value=n_logical,
            value=min(100, n_logical),
            step=5,
            help="Conceptual formulae (≈100 sat + ≈100 unsat on the full suite), not per-logic copies.",
        )
        run_btn = st.button("Run Selection", type="primary", width="stretch")

        if "subset_result" not in st.session_state:
            st.session_state["subset_result"] = None

        if run_btn:
            with st.spinner("Selecting representative formulae…"):
                result = run_selection(df, method=method, target_size=int(target))
                # Drop non-serialisable DF for session; keep keys + metrics
                st.session_state["subset_result"] = {
                    k: v for k, v in result.items() if k != "subset_df"
                }
                st.session_state["subset_keys"] = result["selected_keys"]
                id_col = (
                    "logical_formula_id"
                    if "logical_formula_id" in df.columns
                    else "formula_key"
                )
                st.session_state["subset_export"] = (
                    df[df[id_col].isin(result["selected_keys"])].copy()
                )

        res = st.session_state.get("subset_result")
        if res:
            st.markdown(
                f"""
                <span class="preserve-chip">Preserved Spread: {res['preserved_variance']}%</span>
                <span class="preserve-chip">Timeout Pattern: {res['timeout_pattern_preserved']}%</span>
                """,
                unsafe_allow_html=True,
            )
            st.caption(
                f"Selected **{res['actual_size']}** formulae · "
                f"Ranking correlation: **{res['ranking_correlation']}** · "
                f"Method: {res['method']}"
            )
            if st.session_state.get("subset_export") is not None:
                export_df = st.session_state["subset_export"]
                keys_csv = "\n".join(st.session_state.get("subset_keys", []))
                st.download_button(
                    "Download subset measurements (CSV)",
                    data=export_df.to_csv(index=False).encode("utf-8"),
                    file_name="benchmark_subset_measurements.csv",
                    mime="text/csv",
                    width="stretch",
                )
                st.download_button(
                    "Download formula keys",
                    data=keys_csv.encode("utf-8"),
                    file_name="benchmark_subset_keys.txt",
                    mime="text/plain",
                    width="stretch",
                )

# ---------------------------------------------------------------------------
# More visualisations
# ---------------------------------------------------------------------------

st.markdown("### Detailed Visualisations")
tab1, tab2, tab3, tab4, tab5 = st.tabs(
    [
        "Runtime Heatmap",
        "Box Plot",
        "Cactus Profile",
        "By Logic / Family",
        "Compare Provers",
    ]
)

with tab1:
    st.markdown(
                "**Runtime heatmap:** each cell is **one formula × one prover**. "
        "Colour shows wall-clock time (seconds, log scale). Timeouts are drawn at the time cutoff."
    )
    logic_opts = sorted(df["logic"].dropna().unique().tolist())
    # Prefer a single logic so each of ~200 formulae is readable (full suite ≈ 3000 rows)
    heat_logic = st.selectbox(
        "Logic for heatmap (one logic ≈ 200 individual formulae)",
        options=logic_opts,
        index=0 if logic_opts else 0,
        key="heatmap_logic",
    )
    st.plotly_chart(
        chart_runtime_heatmap(df, logic=heat_logic),
        width="stretch",
        config={"displayModeBar": False},
    )
    st.caption(
        "Hover a cell to see formula id, prover, and exact time. "
        "Filter the sidebar to change which provers appear as columns."
    )

with tab2:
    st.plotly_chart(
        chart_box_times(df),
        width="stretch",
        config={"displayModeBar": False},
    )
    st.caption(
        "Box plot of **solved** runs only (timeouts excluded)."
    )

with tab3:
    st.plotly_chart(
        chart_cactus(df),
        width="stretch",
        config={"displayModeBar": False},
    )
    st.caption(
        "Cactus plot: **horizontal = problems solved**, **vertical = time (s)**. "
        "Each problem is a unique (logic, formula) pair, up to 15 × 200 = 3,000 per prover. "
        "Curves further right and lower are better."
    )

with tab4:
    f1, f2 = st.columns(2)
    with f1:
        st.plotly_chart(
            chart_median_by_logic(df),
            width="stretch",
            config={"displayModeBar": False},
        )
        st.caption(
            "Median over **all provers and all successful runs** for each logic "
            "(not best-prover-only)."
        )
    with f2:
        st.plotly_chart(
            chart_family_timeouts(df),
            width="stretch",
            config={"displayModeBar": False},
        )

with tab5:
    st.markdown("#### Side-by-side prover comparison")
    labels = options["prover_labels"]
    pick = st.multiselect(
        "Select provers to compare",
        options=labels,
        default=labels[: min(3, len(labels))],
        key="compare_provers",
    )
    if pick:
        cmp = df[df["prover_label"].isin(pick)]
        rows = []
        for lab in pick:
            g = cmp[cmp["prover_label"] == lab]
            solved = g[~g["is_timeout"]]
            rows.append(
                {
                    "Prover": lab,
                    "Total runs": len(g),
                    "Solved": len(solved),
                    "Timeouts": int(g["is_timeout"].sum()),
                    "Timeout %": round(g["is_timeout"].mean() * 100, 1) if len(g) else 0,
                    "Median time (s)": round(solved["execution_time"].median(), 4)
                    if len(solved)
                    else None,
                }
            )
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
        cc1, cc2 = st.columns(2)
        with cc1:
            st.plotly_chart(
                chart_median_time_by_prover(cmp),
                width="stretch",
                config={"displayModeBar": False},
            )
        with cc2:
            st.plotly_chart(
                chart_cactus(cmp),
                width="stretch",
                config={"displayModeBar": False},
            )
    else:
        st.info("Select at least one prover to compare.")

# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------

st.divider()
st.caption(
    "ModalBench Viz · MSc Data Science and AI dissertation · University of Liverpool · "
    "Supervisor: Prof. Ullrich Hustadt · Built by Iqbal Hussain Syed"
)
