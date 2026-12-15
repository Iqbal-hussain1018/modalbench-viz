"""
CLI helper: (re)build the SQLite database from a folder of CSV files.

Usage:
    python load_data.py
    python load_data.py --data-dir "../Syed_Data"
    python load_data.py --clear

Author: Iqbal Hussain Syed
Copyright (c) 2026 Iqbal Hussain Syed
MSc Computer Science (COMP702), University of Liverpool
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src.database import clear_all_data, count_measurements, get_session_factory, init_db
from src.ingest import ingest_directory


def main() -> int:
    parser = argparse.ArgumentParser(description="Load ModalBench Viz benchmark CSVs into SQLite.")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=ROOT.parent / "Syed_Data",
        help="Directory containing semicolon-delimited CSV files",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=ROOT / "db" / "modalbench.db",
        help="SQLite database path",
    )
    parser.add_argument(
        "--clear",
        action="store_true",
        help="Clear existing data before import",
    )
    args = parser.parse_args()

    if not args.data_dir.is_dir():
        print(f"ERROR: data directory not found: {args.data_dir}")
        return 1

    print(f"Database : {args.db}")
    print(f"Data dir : {args.data_dir}")
    init_db(args.db)
    Session = get_session_factory(args.db)

    with Session() as session:
        if args.clear:
            print("Clearing existing data…")
            clear_all_data(session)

        def progress(i, total, name):
            if i == 1 or i == total or i % 20 == 0:
                print(f"  [{i}/{total}] {name}")

        print("Importing…")
        summary = ingest_directory(session, args.data_dir, progress=progress)
        total = count_measurements(session)

    print()
    print("Done.")
    print(f"  Files processed : {summary['files_processed']}")
    print(f"  Files skipped   : {summary['files_skipped']}")
    print(f"  Rows added      : {summary['measurements_added']}")
    print(f"  Total in DB     : {total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
