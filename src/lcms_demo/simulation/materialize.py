"""
Materialize the demo dataset as raw mzML files.

Writes the sessions that ``acquire_demo_data`` simulates as instrument files,
one mzML file per session, plus ``sessions.tsv``, which lists each file with
the metadata that goes into Subject, Sample and Session. The output is
deterministic: the same arguments always produce byte-identical files.

    python -m lcms_demo.simulation.materialize OUT_DIR

``acquire_raw_sessions`` then registers the files, and the Imported tables
read them instead of simulating.
"""

import argparse
import csv
from datetime import datetime, timedelta
from pathlib import Path

from lcms_demo.simulation.generators import generate_chromatogram
from lcms_demo.simulation.mzml import write_mzml

SESSIONS_FILE = "sessions.tsv"
COLUMNS = [
    "subject_id",
    "sample_id",
    "sample_type",
    "session_idx",
    "session_datetime",
    "instrument_id",
    "method_id",
    "raw_file",
    "n_scans",
    "seed",
]
SAMPLE_TYPES = ["plasma", "liver", "urine"]
BASE_DATETIME = datetime(2026, 1, 5, 9, 0, 0)


def demo_sessions(
    n_subjects: int = 3,
    samples_per_subject: int = 2,
    scans_per_session: int = 50,
    seed: int = 42,
) -> list[dict]:
    """The sessions of ``acquire_demo_data``, with the same seeds and fixed timestamps."""
    rows = []
    for subj_idx in range(n_subjects):
        subject_id = f"SUBJ_{subj_idx + 1:03d}"
        for sample_idx in range(samples_per_subject):
            sample_id = f"SAMPLE_{sample_idx + 1:03d}"
            session_dt = BASE_DATETIME + timedelta(days=subj_idx, hours=sample_idx)
            rows.append({
                "subject_id": subject_id,
                "sample_id": sample_id,
                "sample_type": SAMPLE_TYPES[sample_idx % len(SAMPLE_TYPES)],
                "session_idx": 1,
                "session_datetime": session_dt.isoformat(sep=" "),
                "instrument_id": "QTOF_01",
                "method_id": "POS_METAB",
                "raw_file": f"{subject_id}/{sample_id}/session_1.mzML",
                "n_scans": scans_per_session,
                "seed": seed + subj_idx * 100 + sample_idx,
            })
    return rows


def materialize(out_dir: str | Path, **kwargs) -> list[dict]:
    """Write the demo sessions as mzML files and ``sessions.tsv`` under ``out_dir``."""
    out_dir = Path(out_dir)
    rows = demo_sessions(**kwargs)
    for row in rows:
        scans = generate_chromatogram(n_scans=row["n_scans"], seed=row["seed"])
        run_id = f"{row['subject_id']}_{row['sample_id']}_{row['session_idx']}"
        start = row["session_datetime"].replace(" ", "T") + "Z"
        write_mzml(scans, out_dir / row["raw_file"], run_id=run_id, start_time=start)
    with open(out_dir / SESSIONS_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("out_dir")
    parser.add_argument("--subjects", type=int, default=3)
    parser.add_argument("--samples-per-subject", type=int, default=2)
    parser.add_argument("--scans", type=int, default=50)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)
    rows = materialize(
        args.out_dir,
        n_subjects=args.subjects,
        samples_per_subject=args.samples_per_subject,
        scans_per_session=args.scans,
        seed=args.seed,
    )
    print(f"wrote {len(rows)} sessions to {args.out_dir}")


if __name__ == "__main__":
    main()
