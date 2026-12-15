# ModalBench Viz

An interactive dashboard for analysing and visualising benchmark results of **modal logic theorem provers**, with a research component on selecting a smaller, representative subset of benchmarks.

Built for my MSc Data Science and Artificial Intelligence dissertation at the University of Liverpool (2026), supervised by Prof. Ullrich Hustadt.

![Dashboard overview](screenshots/dashboard.png)

## What it does

- **Loads benchmark results** from around 240 CSV files into a SQLite database: 24,000 prover runs across 8 prover configurations (CEGARBox, KSP, Spartacus), 15 modal logics and 200 formulae
- **Summarises performance** with timeout rates and median solving times per prover
- **Interactive charts** built with Plotly: runtime heatmaps, box plots, cactus plots, analysis by logic and benchmark family, and side-by-side prover comparison
- **Filters** by logic, prover configuration, benchmark family and satisfiability, with CSV export
- **Benchmark subset selection**: four methods (statistical, stratified by family, diversity-based clustering and a random baseline), evaluated on how well the subset keeps the runtime spread, timeout pattern and prover ranking of the full set

## Results highlights

| Method | Subset size | Runtime spread kept | Timeout pattern kept | Rank correlation |
|---|---|---|---|---|
| Statistical | 100 formulae | 99.0% | 99.1% | 0.994 |
| Diversity (clustering) | 20 formulae | 100.0% | 94.5% | 0.922 |
| Random baseline | 20 formulae | 93.2% | 83.7% | 0.97 |

## Screenshots

| Runtime heatmap | Subset selection |
|---|---|
| ![Runtime heatmap](screenshots/heatmap.png) | ![Subset selection](screenshots/subset.png) |

| Cactus plot | By logic and family |
|---|---|
| ![Cactus plot](screenshots/cactus.png) | ![By logic and family](screenshots/logic-family.png) |

## Tech stack

Python · Streamlit · pandas · Plotly · SQLite · SQLAlchemy

## Run it locally

```bash
git clone https://github.com/Iqbal-hussain1018/modalbench-viz.git
cd modalbench-viz
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r modalbench_viz/requirements.txt
cd modalbench_viz
streamlit run app.py
```

On first run the app imports the benchmark files from `Syed_Data/` automatically.

## Project structure

```
modalbench-viz/
├── modalbench_viz/        # Streamlit app
│   ├── app.py             # Dashboard entry point
│   ├── src/               # Parsing, database, analytics, charts, subset selection
│   └── requirements.txt
├── Syed_Data/             # Benchmark result CSV files
└── screenshots/
```

## Data

Benchmark data provided by Prof. Ullrich Hustadt (University of Liverpool) and published here with his permission.

## Author

**Iqbal Hussain Syed** · MSc Data Science and AI, University of Liverpool
