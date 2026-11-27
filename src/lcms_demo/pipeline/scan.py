"""
Scan schema for LC-MS pipeline.

Tables named after the processes in the workflow:
- Acquisition: importing scan data from raw files
- MassAnalysis: extracting full spectral arrays
- PeakDetection: detecting peaks in spectra
"""

import functools
import os
from pathlib import Path

import datajoint as dj
import numpy as np

from lcms_demo.pipeline import session
from lcms_demo.pipeline._prefix import DB_PREFIX

schema = dj.Schema(DB_PREFIX + "scan")


def _parse_simulated_path(raw_data_path: str) -> tuple[int, int] | None:
    """Parse simulation parameters from path. Returns (seed, n_scans) or None."""
    if raw_data_path.startswith("simulate://"):
        parts = raw_data_path.replace("simulate://", "").split("/")
        return int(parts[0]), int(parts[1])
    return None


def _resolve_raw_path(raw_data_path: str) -> str:
    """Resolve a raw file path. Relative paths are taken from LCMS_RAW_ROOT."""
    if os.path.isabs(raw_data_path):
        return raw_data_path
    root = os.environ.get("LCMS_RAW_ROOT")
    if not root:
        raise RuntimeError(
            f"raw_data_path {raw_data_path!r} is relative and LCMS_RAW_ROOT is not set"
        )
    return str(Path(root) / raw_data_path)


@functools.lru_cache(maxsize=1)
def _psi_ms_vocabulary():
    """Load the PSI-MS vocabulary once per process, from the copy bundled with psims.

    Left to itself, pyteomics loads it for every file it opens and, with network
    access, downloads it each time: about a second per file.
    """
    from psims.controlled_vocabulary.controlled_vocabulary import load_psims, obo_cache

    obo_cache.use_remote = False
    return load_psims()


def _read_mzml(raw_data_path: str):
    """Open a raw mzML file for iteration over its spectra."""
    from pyteomics import mzml

    return mzml.read(_resolve_raw_path(raw_data_path), cv=_psi_ms_vocabulary())


@schema
class Acquisition(dj.Imported):
    definition = """
    # LC-MS data acquisition from raw file
    -> session.Session
    ---
    n_scans : int32  # total number of scans
    """

    class Scan(dj.Part):
        definition = """
        # Individual scan from the acquisition
        -> master
        scan_number : int32
        ---
        retention_time : float64  # minutes
        ms_level : int32  # 1=MS1, 2=MS2
        total_ion_current : float64
        base_peak_mz : float64
        base_peak_intensity : float64
        """

    def make(self, key):
        raw_data_path = (session.Session & key).fetch1("raw_data_path")
        sim_params = _parse_simulated_path(raw_data_path)

        if sim_params:
            self._make_simulated(key, *sim_params)
        else:
            self._make_from_mzml(key, raw_data_path)

    def _make_simulated(self, key, seed: int, n_scans: int):
        from lcms_demo.simulation.generators import generate_chromatogram

        scans_data = generate_chromatogram(n_scans=n_scans, seed=seed)

        scan_entries = []
        for scan_number, scan_data in enumerate(scans_data, start=1):
            scan_entries.append({
                **key,
                "scan_number": scan_number,
                "retention_time": scan_data["retention_time"],
                "ms_level": 1,
                "total_ion_current": scan_data["total_ion_current"],
                "base_peak_mz": scan_data["base_peak_mz"],
                "base_peak_intensity": scan_data["base_peak_intensity"],
            })

        self.insert1({**key, "n_scans": len(scan_entries)})
        self.Scan.insert(scan_entries)

    def _make_from_mzml(self, key, raw_data_path: str):
        scan_entries = []
        with _read_mzml(raw_data_path) as reader:
            for scan_number, spectrum in enumerate(reader, start=1):
                rt_seconds = spectrum["scanList"]["scan"][0]["scan start time"]
                retention_time = float(rt_seconds) / 60.0
                ms_level = int(spectrum["ms level"])

                mz_array = spectrum["m/z array"]
                intensity_array = spectrum["intensity array"]

                total_ion_current = float(np.sum(intensity_array))

                if len(intensity_array) > 0:
                    base_peak_idx = np.argmax(intensity_array)
                    base_peak_mz = float(mz_array[base_peak_idx])
                    base_peak_intensity = float(intensity_array[base_peak_idx])
                else:
                    base_peak_mz = 0.0
                    base_peak_intensity = 0.0

                scan_entries.append({
                    **key,
                    "scan_number": scan_number,
                    "retention_time": retention_time,
                    "ms_level": ms_level,
                    "total_ion_current": total_ion_current,
                    "base_peak_mz": base_peak_mz,
                    "base_peak_intensity": base_peak_intensity,
                })

        self.insert1({**key, "n_scans": len(scan_entries)})
        self.Scan.insert(scan_entries)


@schema
class MassAnalysis(dj.Imported):
    definition = """
    # Mass spectral data extraction
    -> Acquisition
    """

    class Spectrum(dj.Part):
        definition = """
        # Full mass spectrum for one scan
        -> master
        -> Acquisition.Scan
        ---
        mz_array : <blob>  # m/z values
        intensity_array : <blob>  # intensity values
        """

    def make(self, key):
        raw_data_path = (session.Session & key).fetch1("raw_data_path")
        sim_params = _parse_simulated_path(raw_data_path)

        if sim_params:
            self._make_simulated(key, *sim_params)
        else:
            self._make_from_mzml(key, raw_data_path)

    def _make_simulated(self, key, seed: int, n_scans: int):
        from lcms_demo.simulation.generators import generate_chromatogram

        scans_data = generate_chromatogram(n_scans=n_scans, seed=seed)

        spectrum_entries = []
        for scan_number, scan_data in enumerate(scans_data, start=1):
            spectrum_entries.append({
                **key,
                "scan_number": scan_number,
                "mz_array": scan_data["mz_array"],
                "intensity_array": scan_data["intensity_array"],
            })

        self.insert1(key)
        self.Spectrum.insert(spectrum_entries)

    def _make_from_mzml(self, key, raw_data_path: str):
        spectrum_entries = []
        with _read_mzml(raw_data_path) as reader:
            for scan_number, spectrum in enumerate(reader, start=1):
                mz_array = np.array(spectrum["m/z array"], dtype=np.float32)
                intensity_array = np.array(spectrum["intensity array"], dtype=np.float32)

                spectrum_entries.append({
                    **key,
                    "scan_number": scan_number,
                    "mz_array": mz_array,
                    "intensity_array": intensity_array,
                })

        self.insert1(key)
        self.Spectrum.insert(spectrum_entries)


@schema
class PeakDetectionParams(dj.Lookup):
    definition = """
    # Parameters for peak detection algorithm
    peak_params_id : int16
    ---
    height_factor : float64  # SNR threshold for peak height (multiplier of noise)
    prominence_factor : float64  # SNR threshold for prominence (multiplier of noise)
    min_distance : int32  # minimum distance between peaks (in samples)
    peak_params_desc : varchar(255)
    """
    contents = [
        (0, 3.0, 2.0, 3, "Default: height=3x, prominence=2x noise"),
        (1, 2.0, 1.5, 2, "Sensitive: lower thresholds, more peaks"),
        (2, 5.0, 3.0, 5, "Stringent: higher thresholds, fewer peaks"),
    ]


@schema
class PeakDetection(dj.Computed):
    definition = """
    # Peak detection in mass spectra
    -> MassAnalysis
    -> PeakDetectionParams
    ---
    total_peaks : int32  # total peaks across all scans
    """

    class Peak(dj.Part):
        definition = """
        # Individual detected peak
        -> master
        -> MassAnalysis.Spectrum
        peak_idx : int32
        ---
        mz : float64
        intensity : float64
        snr : float64  # signal-to-noise ratio
        """

    def make(self, key):
        from scipy.signal import find_peaks
        from scipy.stats import median_abs_deviation

        # Fetch parameters
        params = (PeakDetectionParams & key).fetch1()
        height_factor = params["height_factor"]
        prominence_factor = params["prominence_factor"]
        min_distance = params["min_distance"]

        spectra = (MassAnalysis.Spectrum & key).fetch(as_dict=True)

        peak_entries = []
        for spectrum in spectra:
            mz_array = spectrum["mz_array"]
            intensity_array = spectrum["intensity_array"]

            noise_level = 1.4826 * median_abs_deviation(intensity_array)
            if noise_level == 0:
                noise_level = 1.0

            peak_indices, _ = find_peaks(
                intensity_array,
                height=height_factor * noise_level,
                prominence=prominence_factor * noise_level,
                distance=min_distance,
            )

            for idx, peak_idx in enumerate(peak_indices):
                peak_mz = float(mz_array[peak_idx])
                peak_intensity = float(intensity_array[peak_idx])
                snr = peak_intensity / noise_level

                peak_entries.append({
                    **key,
                    "scan_number": spectrum["scan_number"],
                    "peak_idx": idx,
                    "mz": peak_mz,
                    "intensity": peak_intensity,
                    "snr": float(snr),
                })

        self.insert1({**key, "total_peaks": len(peak_entries)})
        if peak_entries:
            self.Peak.insert(peak_entries)
