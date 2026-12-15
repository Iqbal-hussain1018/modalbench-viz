# ModalBench Viz — Database Schema

**System:** ModalBench Viz  
**Student / Author:** Iqbal Hussain Syed  
**Copyright (c) 2026 Iqbal Hussain Syed**  
**Database:** SQLite (`db/modalbench.db`) via SQLAlchemy  
**Design style:** Normalised relational model (dimension tables + fact table)

## Conceptual formula counting (dashboard KPI)

The database may store many logic-specific formula rows (e.g. `k_branch_p.0001`
and `k45_branch_p.0001`). For the **Formulae Analysed** KPI, the dashboard counts
**conceptual** formulae following supervisor guidance:

- **~100 satisfiable** formulae (same suite reused across logics)
- **~100 unsatisfiable** formulae (base suite; specialisations per logic still
  counted as the same 100 conceptually)

Identity used in the UI: `sat_status | family_short | formula_id`  
→ full suite reports **≈ 200** formulae analysed (not ~1600 per-logic copies).

---

## 1. Entity–Relationship overview

```
┌──────────────┐       ┌──────────────────┐       ┌────────────────────┐
│   logics     │       │     provers      │       │ benchmark_families │
│──────────────│       │──────────────────│       │────────────────────│
│ id  PK       │       │ id  PK           │       │ id  PK             │
│ name  UQ     │       │ name  UQ         │       │ name  UQ           │
└──────┬───────┘       └────────┬─────────┘       │ short_name         │
       │                        │                 └─────────┬──────────┘
       │                        │                           │
       │               ┌────────▼─────────┐        ┌────────▼─────────┐
       │               │ configurations   │        │    formulae      │
       │               │──────────────────│        │──────────────────│
       │               │ id  PK           │        │ id  PK           │
       │               │ prover_id  FK ───┘        │ family_id  FK ───┘
       │               │ name             │        │ formula_id       │
       │               └────────┬─────────┘        │ formula_key      │
       │                        │                  │ formula_path     │
       │                        │                  └────────┬─────────┘
       │                        │                           │
       │               ┌────────▼───────────────────────────▼─────────┐
       │               │              measurements  (FACT)             │
       └──────────────►│───────────────────────────────────────────────│
                       │ id  PK                                        │
                       │ formula_id       FK → formulae                │
                       │ prover_id        FK → provers                 │
                       │ configuration_id FK → configurations          │
                       │ logic_id         FK → logics                  │
                       │ source_file_id   FK → source_files            │
                       │ execution_time   (NULL if timeout)            │
                       │ is_timeout                                    │
                       │ sat_status                                    │
                       └──────────────────────▲────────────────────────┘
                                              │
                       ┌──────────────────────┴────────────────────────┐
                       │              source_files                     │
                       │───────────────────────────────────────────────│
                       │ id  PK                                        │
                       │ filename  UQ                                  │
                       │ axiom_config, reduction, machine, sat_status  │
                       └───────────────────────────────────────────────┘
```

**Design idea:**  
- **Dimension tables** store entities that do not repeat (logic, prover, config, family, formula, source file).  
- **Fact table** `measurements` stores each run result (one row ≈ one formula × one prover-configuration × one logic × one source CSV).

This matches the proposal requirement: *normalised relational database storage* for scalable querying and cross-experiment comparison.

---

## 2. Tables (detailed)

### 2.1 `logics`

Modal logic labels extracted from filenames (e.g. K, K4, S4, S5).

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | INTEGER | **PRIMARY KEY** | Surrogate key |
| `name` | VARCHAR(32) | **UNIQUE**, NOT NULL, INDEXED | e.g. `K`, `K45`, `S5` |

---

### 2.2 `provers`

Theorem provers under evaluation.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | INTEGER | **PRIMARY KEY** | Surrogate key |
| `name` | VARCHAR(64) | **UNIQUE**, NOT NULL, INDEXED | e.g. `CEGARBox`, `Spartacus`, `KSP` |

---

### 2.3 `configurations`

Command-line / strategy configuration of a prover.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | INTEGER | **PRIMARY KEY** | Surrogate key |
| `prover_id` | INTEGER | **FK → provers.id**, NOT NULL | Owning prover |
| `name` | VARCHAR(256) | NOT NULL | e.g. `default`, `KSP-2023-04-12_cord_mlple_K` |

**Unique:** `(prover_id, name)` — same config name may exist for different provers, but not twice for one prover.

---

### 2.4 `benchmark_families`

Benchmark family / class of formulae.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | INTEGER | **PRIMARY KEY** | Surrogate key |
| `name` | VARCHAR(64) | **UNIQUE**, NOT NULL, INDEXED | Full family id from path, e.g. `k45_branch_p` |
| `short_name` | VARCHAR(64) | NOT NULL, INDEXED | Normalised UI label, e.g. `branch_p` |

---

### 2.5 `formulae`

Individual benchmark formulae.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | INTEGER | **PRIMARY KEY** | Surrogate key |
| `family_id` | INTEGER | **FK → benchmark_families.id**, NOT NULL | Family membership |
| `formula_id` | VARCHAR(16) | NOT NULL | Instance number, e.g. `0001` |
| `formula_key` | VARCHAR(64) | NOT NULL, INDEXED | Stable key, e.g. `k45_branch_p_0001` |
| `formula_path` | TEXT | NULL allowed | Original path string from CSV |

**Unique:** `(family_id, formula_id)`.

---

### 2.6 `source_files`

One row per ingested CSV file (provenance + filename metadata).

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | INTEGER | **PRIMARY KEY** | Surrogate key |
| `filename` | VARCHAR(512) | **UNIQUE**, NOT NULL | e.g. `K45.Unsat4....CEGARBox.AMD.csv` |
| `axiom_config` | VARCHAR(256) | NULL allowed | Axiom string from filename |
| `reduction` | VARCHAR(256) | NULL allowed | e.g. definitional reduction tag |
| `machine` | VARCHAR(64) | NULL allowed | e.g. `AMD` |
| `sat_status` | VARCHAR(16) | NULL allowed | `Sat` / `Unsat` / … from filename |

---

### 2.7 `measurements` *(central fact table)*

One performance result for one formula under one prover configuration, logic, and source file.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | INTEGER | **PRIMARY KEY** | Surrogate key |
| `formula_id` | INTEGER | **FK → formulae.id**, NOT NULL, INDEXED | Which formula |
| `prover_id` | INTEGER | **FK → provers.id**, NOT NULL, INDEXED | Which prover |
| `configuration_id` | INTEGER | **FK → configurations.id**, NOT NULL | Which config |
| `logic_id` | INTEGER | **FK → logics.id**, NOT NULL, INDEXED | Which modal logic |
| `source_file_id` | INTEGER | **FK → source_files.id**, NOT NULL | Which CSV |
| `execution_time` | FLOAT | NULL allowed | Seconds; **NULL if timeout** |
| `is_timeout` | BOOLEAN | NOT NULL, default False | `true` when value was `TIMEOUT` |
| `sat_status` | VARCHAR(16) | NULL allowed | `Sat` / `Unsat` for this run |

**Unique:** `(formula_id, prover_id, configuration_id, logic_id, source_file_id)`  
→ prevents duplicate import of the same measurement.

---

## 3. Relationships (cardinality)

| From | To | Cardinality | Meaning |
|------|-----|-------------|---------|
| `provers` | `configurations` | 1 : N | A prover has many configs |
| `benchmark_families` | `formulae` | 1 : N | A family has many formulae |
| `logics` | `measurements` | 1 : N | Many runs per logic |
| `provers` | `measurements` | 1 : N | Many runs per prover |
| `configurations` | `measurements` | 1 : N | Many runs per config |
| `formulae` | `measurements` | 1 : N | Many runs per formula (different provers) |
| `source_files` | `measurements` | 1 : N | One CSV contributes many rows |

---

## 4. Why this schema (for the viva)

1. **Normalisation** — prover name, logic name, etc. stored once; measurements only store foreign keys (less redundancy, consistent updates).  
2. **Metadata separation** — filename-level info lives in `source_files`; path-level formula identity in `formulae` / `benchmark_families`; numeric result in `measurements`.  
3. **Queryable** — easy SQL/pandas joins for “median time by prover”, “timeout rate by logic × prover”, filters in the Streamlit UI.  
4. **Extensible** — new provers, logics, or metrics (e.g. memory) can be added without redesigning the CSV layout.  
5. **Portable** — single SQLite file; no server required for demo or marking.

---

## 5. Example row flow (ingestion)

**CSV file name**  
`K45.Unsat4.45_trans_euc1_euc2.Def-2023-04-12_mlple.CEGARBox.AMD.csv`

**CSV row**  
`samples4/k45_branch_p/k45_branch_p.0001....;0.072`

| Table | Example values written |
|-------|-------------------------|
| `logics` | name = `K45` |
| `provers` | name = `CEGARBox` |
| `configurations` | name = `default`, prover = CEGARBox |
| `benchmark_families` | name = `k45_branch_p`, short_name = `branch_p` |
| `formulae` | formula_id = `0001`, formula_key = `k45_branch_p_0001` |
| `source_files` | filename = full CSV name, sat_status = `Unsat`, machine = `AMD` |
| `measurements` | execution_time = `0.072`, is_timeout = `false`, FKs to all above |

If the second column is `TIMEOUT` → `execution_time = NULL`, `is_timeout = true`.

---

## 6. Typical row counts (after full Syed_Data import)

| Table | Approx. rows |
|-------|----------------|
| `logics` | ~15 |
| `provers` | 3 (CEGARBox, Spartacus, KSP) |
| `configurations` | handful of KSP/Spartacus configs |
| `benchmark_families` | dozens |
| `formulae` | hundreds–thousands of instances |
| `source_files` | **240** |
| `measurements` | **24,000** |

*(Exact dimension counts depend on distinct parsed values.)*

---

## 7. SQL DDL (equivalent)

```sql
CREATE TABLE logics (
    id   INTEGER PRIMARY KEY,
    name VARCHAR(32) NOT NULL UNIQUE
);

CREATE TABLE provers (
    id   INTEGER PRIMARY KEY,
    name VARCHAR(64) NOT NULL UNIQUE
);

CREATE TABLE configurations (
    id        INTEGER PRIMARY KEY,
    prover_id INTEGER NOT NULL REFERENCES provers(id),
    name      VARCHAR(256) NOT NULL,
    UNIQUE (prover_id, name)
);

CREATE TABLE benchmark_families (
    id         INTEGER PRIMARY KEY,
    name       VARCHAR(64) NOT NULL UNIQUE,
    short_name VARCHAR(64) NOT NULL
);

CREATE TABLE formulae (
    id           INTEGER PRIMARY KEY,
    family_id    INTEGER NOT NULL REFERENCES benchmark_families(id),
    formula_id   VARCHAR(16) NOT NULL,
    formula_key  VARCHAR(64) NOT NULL,
    formula_path TEXT,
    UNIQUE (family_id, formula_id)
);

CREATE TABLE source_files (
    id           INTEGER PRIMARY KEY,
    filename     VARCHAR(512) NOT NULL UNIQUE,
    axiom_config VARCHAR(256),
    reduction    VARCHAR(256),
    machine      VARCHAR(64),
    sat_status   VARCHAR(16)
);

CREATE TABLE measurements (
    id                INTEGER PRIMARY KEY,
    formula_id        INTEGER NOT NULL REFERENCES formulae(id),
    prover_id         INTEGER NOT NULL REFERENCES provers(id),
    configuration_id  INTEGER NOT NULL REFERENCES configurations(id),
    logic_id          INTEGER NOT NULL REFERENCES logics(id),
    source_file_id    INTEGER NOT NULL REFERENCES source_files(id),
    execution_time    FLOAT,          -- NULL if timeout
    is_timeout        BOOLEAN NOT NULL DEFAULT 0,
    sat_status        VARCHAR(16),
    UNIQUE (formula_id, prover_id, configuration_id, logic_id, source_file_id)
);
```

---

## 8. Where this lives in the code

| Item | Location |
|------|----------|
| ORM models | `src/database.py` |
| Insert / load pipeline | `src/ingest.py` |
| Physical file | `db/modalbench.db` |

---

*ModalBench Viz · MSc Computer Science (COMP702) · University of Liverpool*
