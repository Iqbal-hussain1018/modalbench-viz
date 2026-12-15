# ModalBench Viz

**Analysing and Visualising Benchmarks (Extension of Basic Modal Logic)**

Interactive research dashboard for modal-logic theorem prover benchmark data  
(MSc Computer Science COMP702 · University of Liverpool · Iqbal Hussain Syed).

---

## What it does

1. **Ingest** semicolon-delimited CSV result files from provers (CEGARBox, Spartacus, KSP, …).
2. **Parse** logic, prover, configuration, family, and formula IDs from filenames and paths.
3. **Store** measurements in a local **SQLite** database.
4. **Filter, compare, and visualise** performance (timeouts, times, cactus plots, heatmaps).
5. **Select** a compact representative subset of formulae for cheaper future benchmarking.

---

## Requirements

- **Python 3.10+** (3.11 recommended)
- Windows / macOS / Linux

---

## Quick start (any PC)

Open a terminal in this folder (`modalbench_viz`):

```bash
# 1. Create a virtual environment (recommended)
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. (Optional) Pre-load the Syed_Data folder sitting next to this project
python load_data.py

# 4. Launch the dashboard
streamlit run app.py
```

The browser opens at **http://localhost:8501**.

On first launch, if the database is empty and `../Syed_Data` exists, the app **auto-imports** all CSVs.

---

## Project layout

```
modalbench_viz/
├── app.py                 # Streamlit dashboard (main entry)
├── load_data.py           # CLI bulk import
├── requirements.txt
├── README.md
├── db/
│   └── modalbench.db      # Created automatically
├── exports/               # Optional export folder
└── src/
    ├── parser.py          # Filename + path metadata extraction
    ├── database.py        # SQLAlchemy models + SQLite
    ├── ingest.py          # CSV → database pipeline
    ├── analytics.py       # Filters, aggregates, tables
    ├── subset_selection.py# Representative formula selection
    └── visualizations.py  # Plotly charts
```

Expected data location (default):

```
Iqbal/
├── Syed_Data/             # ~240 CSV benchmark files
└── modalbench_viz/        # this project
```

---

## Using the dashboard

| Area | Actions |
|------|---------|
| **Sidebar → Data** | Upload CSVs, import `Syed_Data`, clear DB |
| **Sidebar → Filters** | Logic, prover/config, benchmark family, Sat/Unsat |
| **KPI cards** | Totals, timeout rate, active provers, formulae count |
| **Charts** | Median time bars, timeout donut, heatmap, box/violin, cactus |
| **Subset selection** | Choose method + target size (e.g. 100), run, export keys |
| **Export** | Download filtered measurements as CSV |

### Subset selection methods

| Method | Idea |
|--------|------|
| Statistical Selection | Stratify by family + easy/medium/hard difficulty |
| Stratified by Family | Proportional sample per benchmark family |
| Diversity (Clustering) | K-means on prover performance signatures |
| Random Baseline | Uniform random formula keys |

Preservation metrics report how well variance, timeout patterns, and prover rankings match the full set.

---

## CSV format expected

**Filename** (metadata):

```text
K45.Unsat4.45_trans_euc1_euc2.Def-2023-04-12_mlple.CEGARBox.AMD.csv
```

**Rows** (semicolon-separated, no required header):

```text
samples4/k45_branch_p/k45_branch_p.0001....;0.072
samples4/k45_branch_p/k45_branch_p.0003....;TIMEOUT
```

---

## Tech stack

| Component | Technology |
|-----------|------------|
| Language | Python 3.10+ |
| Dashboard | Streamlit |
| Data | pandas |
| Database | SQLite + SQLAlchemy |
| Charts | Plotly |
| Paths / parsing | pathlib + re |
| Subset clustering | scikit-learn |

---

## Dissertation mapping

| Aim | Support in software |
|-----|---------------------|
| Aim 1 – ModalBench Viz | Full dashboard: ingest, DB, filter, compare, visualise, export |
| Aim 2 – Subset selection | Four methods + preservation metrics + export of keys/measurements |

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| `streamlit` not found | Activate venv; `pip install -r requirements.txt` |
| Empty dashboard | Click **Import Syed_Data folder** or run `python load_data.py` |
| Wrong data folder | `python load_data.py --data-dir "C:\path\to\csvs" --clear` |
| Port in use | `streamlit run app.py --server.port 8502` |

---

## Licence / academic use

Developed for an MSc dissertation at the University of Liverpool.  
Benchmark data provided by the project supervisor for research use.
