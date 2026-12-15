"""
CSV ingestion pipeline: parse files → store measurements in SQLite.

Author: Iqbal Hussain Syed
Copyright (c) 2026 Iqbal Hussain Syed
MSc Computer Science (COMP702), University of Liverpool
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Callable, Iterable, Optional

from sqlalchemy.orm import Session

from .database import (
    BenchmarkFamily,
    Configuration,
    Formula,
    Logic,
    Measurement,
    Prover,
    SourceFile,
    get_or_create,
)
from .parser import parse_filename, parse_formula_path, parse_time_value


ProgressCallback = Callable[[int, int, str], None]


def _read_csv_rows(path: Path) -> list[tuple[str, str]]:
    """
    Read semicolon-delimited benchmark CSV.
    Files often have no header; each row is: formula_path;time_or_TIMEOUT
    Some files use the first row as a pseudo-header (still data).
    """
    rows: list[tuple[str, str]] = []
    text = path.read_text(encoding="utf-8", errors="replace")
    # Normalise possible odd line endings
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        # Prefer semicolon split
        if ";" in line:
            parts = line.split(";", 1)
        elif "," in line:
            parts = line.split(",", 1)
        else:
            continue
        if len(parts) != 2:
            continue
        formula_path, raw_time = parts[0].strip(), parts[1].strip()
        if not formula_path:
            continue
        rows.append((formula_path, raw_time))
    return rows


def ingest_file(session: Session, path: Path) -> int:
    """
    Ingest a single CSV file. Returns number of measurements stored.
    Skips if the source filename was already ingested.
    """
    path = Path(path)
    meta = parse_filename(path)

    existing = (
        session.query(SourceFile).filter_by(filename=meta.filename).one_or_none()
    )
    if existing:
        return 0

    logic_row, _ = get_or_create(session, Logic, name=meta.logic)
    prover_row, _ = get_or_create(session, Prover, name=meta.prover)
    config_row, _ = get_or_create(
        session,
        Configuration,
        prover_id=prover_row.id,
        name=meta.configuration,
    )
    source, _ = get_or_create(
        session,
        SourceFile,
        filename=meta.filename,
        defaults={
            "axiom_config": meta.axiom_config,
            "reduction": meta.reduction,
            "machine": meta.machine,
            "sat_status": meta.sat_status,
        },
    )

    rows = _read_csv_rows(path)
    count = 0
    for formula_path, raw_time in rows:
        fmeta = parse_formula_path(formula_path)
        time_val, is_timeout = parse_time_value(raw_time)

        family_row, _ = get_or_create(
            session,
            BenchmarkFamily,
            name=fmeta.family,
            defaults={"short_name": fmeta.family_short},
        )
        formula_row, _ = get_or_create(
            session,
            Formula,
            family_id=family_row.id,
            formula_id=fmeta.formula_id,
            defaults={
                "formula_key": fmeta.formula_key,
                "formula_path": fmeta.formula_path,
            },
        )

        sat = fmeta.sat_hint or meta.sat_status
        measurement = Measurement(
            formula_id=formula_row.id,
            prover_id=prover_row.id,
            configuration_id=config_row.id,
            logic_id=logic_row.id,
            source_file_id=source.id,
            execution_time=time_val,
            is_timeout=is_timeout,
            sat_status=sat,
        )
        session.add(measurement)
        count += 1

    session.commit()
    return count


def ingest_paths(
    session: Session,
    paths: Iterable[str | Path],
    progress: Optional[ProgressCallback] = None,
    skip_existing: bool = True,
) -> dict:
    """
    Ingest many CSV files.
    Returns summary dict: files_processed, files_skipped, measurements_added.
    """
    path_list = [Path(p) for p in paths]
    total = len(path_list)
    files_processed = 0
    files_skipped = 0
    measurements_added = 0

    for i, path in enumerate(path_list, start=1):
        if progress:
            progress(i, total, path.name)
        if not path.exists() or path.suffix.lower() != ".csv":
            files_skipped += 1
            continue
        if skip_existing:
            exists = (
                session.query(SourceFile).filter_by(filename=path.name).one_or_none()
            )
            if exists:
                files_skipped += 1
                continue
        try:
            n = ingest_file(session, path)
            if n == 0:
                files_skipped += 1
            else:
                files_processed += 1
                measurements_added += n
        except Exception as exc:  # keep going on bad files
            session.rollback()
            files_skipped += 1
            if progress:
                progress(i, total, f"ERROR {path.name}: {exc}")

    return {
        "files_processed": files_processed,
        "files_skipped": files_skipped,
        "measurements_added": measurements_added,
        "files_total": total,
    }


def ingest_directory(
    session: Session,
    directory: str | Path,
    progress: Optional[ProgressCallback] = None,
) -> dict:
    """Ingest all *.csv files in a directory (non-recursive)."""
    directory = Path(directory)
    paths = sorted(directory.glob("*.csv"))
    return ingest_paths(session, paths, progress=progress)
