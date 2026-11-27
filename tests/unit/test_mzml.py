"""
Unit tests for the mzML writer and the raw-file materializer.
"""

import hashlib

import numpy as np
import pytest

from lcms_demo.simulation.generators import generate_chromatogram
from lcms_demo.simulation.materialize import materialize
from lcms_demo.simulation.mzml import write_mzml

mzml = pytest.importorskip("pyteomics.mzml")


def test_round_trip(tmp_path):
    """Arrays and retention times read back as written."""
    scans = generate_chromatogram(n_scans=5, seed=7)
    path = write_mzml(scans, tmp_path / "run.mzML", run_id="r", start_time="2026-01-05T09:00:00Z")
    with mzml.read(str(path)) as reader:
        spectra = list(reader)
    assert len(spectra) == 5
    for scan, spectrum in zip(scans, spectra):
        assert spectrum["ms level"] == 1
        np.testing.assert_array_equal(spectrum["m/z array"], scan["mz_array"])
        np.testing.assert_array_equal(spectrum["intensity array"], scan["intensity_array"])
        rt = float(spectrum["scanList"]["scan"][0]["scan start time"]) / 60.0
        assert rt == pytest.approx(scan["retention_time"], rel=1e-15)


def test_materialize_is_deterministic(tmp_path):
    """Two runs produce byte-identical files."""
    digests = []
    for name in ("a", "b"):
        out = tmp_path / name
        materialize(out, n_subjects=1, samples_per_subject=2, scans_per_session=3)
        digests.append({
            str(p.relative_to(out)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(out.rglob("*")) if p.is_file()
        })
    assert digests[0] == digests[1]
    assert "sessions.tsv" in digests[0]
    assert len(digests[0]) == 3
