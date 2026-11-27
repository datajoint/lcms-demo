"""
Write simulated scans as mzML files.

The writer is deterministic: the same scans and run metadata always produce
byte-identical files. It emits a minimal, non-indexed mzML 1.1 document with
uncompressed 32-bit float arrays, which ``Acquisition`` and ``MassAnalysis``
read back through pyteomics.
"""

import base64
from pathlib import Path
from xml.sax.saxutils import quoteattr

import numpy as np


def _cv(accession: str, name: str, value: str = "", unit: tuple[str, str] | None = None) -> str:
    attrs = f'cvRef="MS" accession="{accession}" name="{name}" value={quoteattr(value)}'
    if unit:
        attrs += f' unitCvRef="UO" unitAccession="{unit[0]}" unitName="{unit[1]}"'
    return f"<cvParam {attrs}/>"


def _binary_array(values: np.ndarray, accession: str, name: str) -> str:
    data = np.asarray(values, dtype="<f4").tobytes()
    encoded = base64.b64encode(data).decode("ascii")
    return (
        f'<binaryDataArray encodedLength="{len(encoded)}">'
        f"{_cv('MS:1000521', '32-bit float')}"
        f"{_cv('MS:1000576', 'no compression')}"
        f"{_cv(accession, name)}"
        f"<binary>{encoded}</binary></binaryDataArray>"
    )


def write_mzml(scans: list[dict], path: str | Path, run_id: str, start_time: str) -> Path:
    """
    Write scans from ``generate_chromatogram`` to an mzML file.

    Parameters
    ----------
    scans : list[dict]
        Scan dictionaries with ``retention_time`` (minutes), ``mz_array`` and
        ``intensity_array``.
    path : str or Path
        Output file.
    run_id : str
        The mzML run id.
    start_time : str
        ISO 8601 timestamp recorded as the run's start.
    """
    path = Path(path)
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<mzML xmlns="http://psi.hupo.org/ms/mzml" version="1.1.0">',
        "<cvList count=\"2\">",
        '<cv id="MS" fullName="Proteomics Standards Initiative Mass Spectrometry Ontology" URI="https://raw.githubusercontent.com/HUPO-PSI/psi-ms-CV/master/psi-ms.obo"/>',
        '<cv id="UO" fullName="Unit Ontology" URI="https://raw.githubusercontent.com/bio-ontology-research-group/unit-ontology/master/unit.obo"/>',
        "</cvList>",
        "<fileDescription><fileContent>",
        _cv("MS:1000579", "MS1 spectrum"),
        _cv("MS:1000128", "profile spectrum"),
        "</fileContent></fileDescription>",
        '<softwareList count="1"><software id="lcms_demo" version="simulated">',
        _cv("MS:1000799", "custom unreleased software tool", "lcms_demo simulation"),
        "</software></softwareList>",
        '<instrumentConfigurationList count="1"><instrumentConfiguration id="IC1">',
        _cv("MS:1000031", "instrument model"),
        "</instrumentConfiguration></instrumentConfigurationList>",
        '<dataProcessingList count="1"><dataProcessing id="DP1">',
        '<processingMethod order="1" softwareRef="lcms_demo">',
        _cv("MS:1000544", "Conversion to mzML"),
        "</processingMethod></dataProcessing></dataProcessingList>",
        f'<run id={quoteattr(run_id)} defaultInstrumentConfigurationRef="IC1" startTimeStamp={quoteattr(start_time)}>',
        f'<spectrumList count="{len(scans)}" defaultDataProcessingRef="DP1">',
    ]
    for index, scan in enumerate(scans):
        mz = np.asarray(scan["mz_array"], dtype=np.float32)
        intensity = np.asarray(scan["intensity_array"], dtype=np.float32)
        rt_seconds = float(scan["retention_time"]) * 60.0
        lines += [
            f'<spectrum index="{index}" id="scan={index + 1}" defaultArrayLength="{len(mz)}">',
            _cv("MS:1000511", "ms level", "1"),
            _cv("MS:1000579", "MS1 spectrum"),
            _cv("MS:1000128", "profile spectrum"),
            '<scanList count="1">',
            _cv("MS:1000795", "no combination"),
            "<scan>",
            _cv("MS:1000016", "scan start time", repr(rt_seconds), ("UO:0000010", "second")),
            "</scan></scanList>",
            '<binaryDataArrayList count="2">',
            _binary_array(mz, "MS:1000514", "m/z array"),
            _binary_array(intensity, "MS:1000515", "intensity array"),
            "</binaryDataArrayList></spectrum>",
        ]
    lines += ["</spectrumList></run></mzML>", ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
