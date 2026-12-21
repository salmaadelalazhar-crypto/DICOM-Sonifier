"""CT Scan Sonifier - Tissue-Aware Tone Engine (CT scans only).

Converts DICOM pixel data to calibrated Hounsfield Units (HU) and generates
fixed anatomical soundscapes for blind physicians. No manual frequency, speed,
or pitch settings: every anatomical region and tissue density has a fixed,
reproducible acoustic profile.
"""
import io
import os
import re

import numpy as np
import pydicom

SAMPLE_RATE = 48000

# ---------- Fixed time budget (not user adjustable) ----------
# Neighbouring pixels of the same tissue and the same density band are merged
# into ONE tone, so a uniform region (air around the body, a homogeneous organ)
# no longer costs one tone per pixel. Every tissue boundary and every change of
# density band still starts a new tone, so no structure is lost.
DENSITY_LEVELS = 32        # density bands inside each anatomy window
TONE_MIN_MS = 20.0         # shortest tone: long enough to hear its pitch
TONE_PER_PIXEL_MS = 0.5    # wider regions sound a little longer
TONE_MAX_MS = 90.0         # widest region never sounds longer than this
TONE_FLOOR_MS = 8.0        # shortest tone after squeezing a very busy row
ROW_MAX_SECONDS = 0.9      # busiest row is squeezed to about this length
EXPORT_SUBTYPE = "PCM_16"  # 16-bit FLAC: 96 dB range, ample for pure tones

# Fixed Clinical Anatomy Sound Profiles (Locked and Unmodifiable)
ANATOMY_PROFILES = {
    "LUNG": {
        "fmin": 45.0,
        "fmax": 2800.0,
        "harmonics": (1.0, 0.25, 0.08),
        "vmin": -1000.0,
        "vmax": 300.0,
        "label_key": "anatomy_lung",
    },
    "BRAIN": {
        "fmin": 85.0,
        "fmax": 5400.0,
        "harmonics": (1.0, 0.40, 0.15),
        "vmin": -100.0,
        "vmax": 120.0,
        "label_key": "anatomy_brain",
    },
    "ABDOMEN": {
        "fmin": 55.0,
        "fmax": 3600.0,
        "harmonics": (1.0, 0.35, 0.10),
        "vmin": -200.0,
        "vmax": 400.0,
        "label_key": "anatomy_abdomen",
    },
    "BONE": {
        "fmin": 95.0,
        "fmax": 6800.0,
        "harmonics": (1.0, 0.50, 0.25),
        "vmin": -100.0,
        "vmax": 2000.0,
        "label_key": "anatomy_bone",
    },
    "UNKNOWN": {
        "fmin": 60.0,
        "fmax": 4200.0,
        "harmonics": (1.0, 0.30, 0.10),
        "vmin": -1000.0,
        "vmax": 1500.0,
        "label_key": "anatomy_unknown",
    },
}


class LoadError(Exception):
    """A problem with the chosen file, explained in words for the user.

    `key` is a message name in i18n.STRINGS.
    """

    def __init__(self, key, **params):
        super().__init__(key)
        self.key = key
        self.params = params


# ---------- Anatomy and Tissue Identification ----------
def detect_anatomy(ds):
    """Determine fixed anatomical region automatically from DICOM tags."""
    text_fields = [
        str(getattr(ds, "BodyPartExamined", "") or ""),
        str(getattr(ds, "StudyDescription", "") or ""),
        str(getattr(ds, "SeriesDescription", "") or ""),
        str(getattr(ds, "ProtocolName", "") or ""),
    ]
    combined = " ".join(text_fields).upper()

    if any(k in combined for k in ("LUNG", "CHEST", "THORAX", "PULMONARY", "PLEURA")):
        return "LUNG"
    if any(k in combined for k in ("BRAIN", "HEAD", "SKULL", "EAR", "TEMPORAL", "CEREBR", "ORBIT")):
        return "BRAIN"
    if any(k in combined for k in ("ABDOMEN", "PELVIS", "LIVER", "KIDNEY", "GUT", "STOMACH", "SPLEEN")):
        return "ABDOMEN"
    if any(k in combined for k in ("SPINE", "BONE", "EXTREMITY", "ARM", "LEG", "FEMUR", "KNEE", "FOOT")):
        return "BONE"
    return "UNKNOWN"


def classify_tissue(hu):
    """Categorize physical tissue from calibrated Hounsfield Units (HU)."""
    val = float(hu)
    if val < -700:
        return "tissue_air"
    if val < -400:
        return "tissue_lung"
    if val < -30:
        return "tissue_fat"
    if val < 25:
        return "tissue_fluid"
    if val < 150:
        return "tissue_soft"
    if val < 500:
        return "tissue_spongy_bone"
    return "tissue_dense_bone"


# ---------- CT only ----------
def check_ct(ds):
    """Raise LoadError('not_ct') when the DICOM Modality tag says it is not CT.

    The app works only with CT, because its sounds are built on Hounsfield Units.
    """
    modality = str(getattr(ds, "Modality", "") or "").strip().upper()
    if modality != "CT":
        raise LoadError("not_ct", modality=modality or "?")


# ---------- DICOM Loading and Rescaling ----------
def load_dicom(path_or_buf):
    """Read a CT DICOM file/buffer and calibrate pixels to true Hounsfield Units."""
    ds = pydicom.dcmread(path_or_buf, force=True)
    check_ct(ds)
    arr = ds.pixel_array.astype(np.float32)
    slope = float(getattr(ds, "RescaleSlope", 1) or 1)
    inter = float(getattr(ds, "RescaleIntercept", 0) or 0)
    arr = arr * np.float32(slope) + np.float32(inter)

    spp = int(getattr(ds, "SamplesPerPixel", 1) or 1)
    if spp > 1:
        arr = arr[..., :3].mean(axis=-1)
    if arr.ndim == 2:
        arr = arr[None, ...]

    anatomy = detect_anatomy(ds)
    meta = {
        "anatomy": anatomy,
        "modality": "CT",
        "rows": int(ds.Rows),
        "cols": int(ds.Columns),
    }
    return arr.astype(np.float32), meta


# ---------- ZIP Archive Handling ----------
MAX_ZIP_ENTRIES = 10000
MAX_ZIP_BYTES = 8 * 1024 ** 3


def _position_key(ds, fallback):
    """Sort slices along the scan direction."""
    try:
        ori = [float(x) for x in ds.ImageOrientationPatient]
        pos = [float(x) for x in ds.ImagePositionPatient]
        normal = np.cross(ori[:3], ori[3:])
        return (0, float(np.dot(normal, pos)), fallback)
    except Exception:
        pass
    try:
        return (1, float(ds.InstanceNumber), fallback)
    except Exception:
        return (2, 0.0, fallback)


def _natural(name):
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", name)]


def _zip_dicom_entries(zf):
    infos = [i for i in zf.infolist() if not i.is_dir()]
    if len(infos) > MAX_ZIP_ENTRIES or sum(i.file_size for i in infos) > MAX_ZIP_BYTES:
        raise LoadError("zip_too_big", max_files=MAX_ZIP_ENTRIES, max_gb=MAX_ZIP_BYTES // 1024 ** 3)
    groups = {}
    skipped = 0
    other_modality = None
    for info in infos:
        base = os.path.basename(info.filename)
        if info.filename.startswith("__MACOSX/") or base.startswith(".") or not base:
            continue
        if info.flag_bits & 0x1:
            raise LoadError("zip_password")
        try:
            with zf.open(info) as f:
                ds = pydicom.dcmread(f, stop_before_pixels=True, force=True)
            rows, cols = int(ds.Rows), int(ds.Columns)
        except Exception:
            skipped += 1
            continue
        try:
            check_ct(ds)
        except LoadError as e:
            other_modality = other_modality or e.params["modality"]
            skipped += 1
            continue
        frames = int(getattr(ds, "NumberOfFrames", 1) or 1)
        group = (str(getattr(ds, "SeriesInstanceUID", "")), rows, cols)
        groups.setdefault(group, []).append((_position_key(ds, _natural(info.filename)), info, frames))
    if not groups:
        if other_modality is not None:
            raise LoadError("not_ct", modality=other_modality)
        raise LoadError("zip_empty")
    best = max(groups.values(), key=lambda g: sum(fr for _, _, fr in g))
    skipped += sum(len(g) for g in groups.values()) - len(best)
    best.sort(key=lambda x: x[0])
    return [info for _, info, _ in best], skipped


def load_zip(path, progress=None, cancel=None):
    """Load a ZIP archive of DICOM slices into a single calibrated volume."""
    import zipfile
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise LoadError("zip_bad")
    with zf:
        entries, skipped = _zip_dicom_entries(zf)
        slices = []
        anatomy = "UNKNOWN"
        modality = "CT"
        error = None
        for i, info in enumerate(entries):
            if cancel is not None and cancel.is_set():
                return None, 0, {}
            try:
                arr, meta = load_dicom(io.BytesIO(zf.read(info)))
                slices.extend(arr)
                if anatomy == "UNKNOWN" and meta.get("anatomy") != "UNKNOWN":
                    anatomy = meta["anatomy"]
                modality = meta.get("modality", modality)
            except Exception as e:
                error = error or e
                skipped += 1
            if progress:
                progress(i + 1, len(entries))
    if not slices:
        raise error or LoadError("zip_empty")
    vol = np.stack(slices).astype(np.float32)
    meta = {
        "anatomy": anatomy,
        "modality": modality,
        "rows": vol.shape[1],
        "cols": vol.shape[2],
        "slices": vol.shape[0],
    }
    return vol, skipped, meta


def load_file(path, progress=None, cancel=None):
    """Open a .zip (DICOM series) or single .dcm file. Returns (vol, skipped, meta)."""
    import zipfile
    lower = path.lower()
    if lower.endswith(".zip") or (not lower.endswith((".dcm", ".dicom")) and zipfile.is_zipfile(path)):
        return load_zip(path, progress, cancel)
    try:
        arr, meta = load_dicom(path)
        meta["slices"] = arr.shape[0]
        return arr, 0, meta
    except Exception:
        try:
            ds = pydicom.dcmread(path, stop_before_pixels=True, force=True)
            int(ds.Rows), int(ds.Columns)
        except Exception:
            raise LoadError("not_dicom")
        raise


# ---------- CT Tissue Sound Synthesis (Hounsfield Units) ----------
_TISSUE_EDGES = np.array([-700.0, -400.0, -30.0, 25.0, 150.0, 500.0])


def _tissue_codes(hu):
    """Vectorised classify_tissue: 0 = air ... 6 = dense bone."""
    return np.searchsorted(_TISSUE_EDGES, hu, side="right")


def _median3(v):
    if v.size < 3:
        return v.copy()
    p = np.concatenate(([v[0]], v, [v[-1]]))
    return np.median(np.stack((p[:-2], p[1:-1], p[2:])), axis=0)


def row_segments(row, anatomy="UNKNOWN"):
    """Split one image row into tone segments.

    Returns (starts, lengths, mean_hu) where every segment is a run of
    neighbouring pixels with the same tissue class and density band.
    Single-pixel scanner noise is smoothed out, but an isolated pixel that
    jumps two or more tissue classes (a calcification, an air bubble) is kept
    as its own tone.
    """
    prof = ANATOMY_PROFILES.get(anatomy, ANATOMY_PROFILES["UNKNOWN"])
    vals = np.nan_to_num(np.asarray(row, dtype=np.float64).ravel(), nan=prof["vmin"])
    if vals.size == 0:
        e = np.zeros(0)
        return e.astype(int), e.astype(int), e
    med = _median3(vals)
    raw_t = _tissue_codes(vals)
    keep = np.abs(raw_t - _tissue_codes(med)) >= 2
    clean = np.where(keep, vals, med)

    span = max(prof["vmax"] - prof["vmin"], 1e-9)
    norm = np.clip((clean - prof["vmin"]) / span, 0.0, 1.0)
    level = np.minimum((norm * DENSITY_LEVELS).astype(np.int64), DENSITY_LEVELS - 1)
    key = level * 8 + _tissue_codes(clean)

    starts = np.concatenate(([0], np.flatnonzero(np.diff(key)) + 1))
    lengths = np.diff(np.concatenate((starts, [vals.size])))
    mean_hu = np.add.reduceat(vals, starts) / lengths
    return starts, lengths, mean_hu


def _segment_samples(lengths):
    """Samples per segment under the fixed time budget."""
    ms = np.minimum(TONE_MIN_MS + TONE_PER_PIXEL_MS * lengths, TONE_MAX_MS)
    total = ms.sum() / 1000.0
    if total > ROW_MAX_SECONDS:
        ms = np.maximum(ms * (ROW_MAX_SECONDS / total), TONE_FLOOR_MS)
    return np.maximum(1, np.round(SAMPLE_RATE * ms / 1000.0)).astype(np.int64)


def row_duration(row, anatomy="UNKNOWN"):
    """Exact playing time of one row in seconds."""
    _, lengths, _ = row_segments(row, anatomy)
    return float(_segment_samples(lengths).sum()) / SAMPLE_RATE if lengths.size else 0.0


def slice_duration(image, anatomy="UNKNOWN"):
    """Exact playing time of a whole slice in seconds."""
    return sum(row_duration(r, anatomy) for r in np.asarray(image))


def dominant_tissue(row):
    """Most common tissue class in a row, ignoring air when anything else is present."""
    codes = _tissue_codes(np.nan_to_num(np.asarray(row, dtype=np.float64).ravel(), nan=-1000.0))
    counts = np.bincount(codes, minlength=7)
    if counts[1:].sum() > 0:
        counts[0] = 0
    names = ("tissue_air", "tissue_lung", "tissue_fat", "tissue_fluid",
             "tissue_soft", "tissue_spongy_bone", "tissue_dense_bone")
    return names[int(np.argmax(counts))]


def row_to_audio(row, anatomy="UNKNOWN"):
    """Synthesize audio for one image row using fixed anatomical resonance."""
    prof = ANATOMY_PROFILES.get(anatomy, ANATOMY_PROFILES["UNKNOWN"])
    fmin = prof["fmin"]
    fmax = prof["fmax"]
    vmin = prof["vmin"]
    vmax = prof["vmax"]

    _, lengths, mean_hu = row_segments(row, anatomy)
    if lengths.size == 0:
        return np.zeros(0, dtype=np.float32)
    # Normalize calibrated HU values into [0.0, 1.0] range
    norm = np.clip((mean_hu - vmin) / max(vmax - vmin, 1e-9), 0.0, 1.0)
    freqs = fmin * (fmax / fmin) ** norm
    f_inst = np.repeat(freqs, _segment_samples(lengths))

    # Smooth micro-transitions (2 ms) to prevent pop/click noise
    k = max(1, int(SAMPLE_RATE * 0.002))
    if k > 1 and f_inst.size > k:
        pad = np.concatenate((np.full(k // 2, f_inst[0]), f_inst, np.full(k - k // 2 - 1, f_inst[-1])))
        f_inst = np.convolve(pad, np.ones(k) / k, mode="valid")

    phase = 2.0 * np.pi * np.cumsum(f_inst) / SAMPLE_RATE

    # Layered multi-harmonic synthesis based on anatomical tissue structure
    h1, h2, h3 = prof["harmonics"]
    sig = h1 * np.sin(phase) + h2 * np.sin(2.0 * phase) + h3 * np.sin(3.0 * phase)

    # Equal-loudness compensation curve (softens piercing high notes)
    amp = 0.55 / (1.0 + (f_inst / 5500.0) ** 2) ** 0.25
    sig *= amp

    # Smooth ramp at both ends of the row
    fade = min(int(SAMPLE_RATE * 0.004), sig.size // 2)
    if fade > 0:
        ramp = np.linspace(0.0, 1.0, fade)
        sig[:fade] *= ramp
        sig[-fade:] *= ramp[::-1]

    return np.clip(sig, -1.0, 1.0).astype(np.float32)


def estimate_export(rows, cols, anatomy="UNKNOWN"):
    """Upper bound (seconds, bytes) for a full-slice FLAC export.

    The real file is usually shorter because uniform regions merge.
    """
    per_row = min(cols * TONE_MAX_MS / 1000.0,
                  max(ROW_MAX_SECONDS, cols * TONE_FLOOR_MS / 1000.0))
    seconds = rows * per_row
    # 16-bit mono; FLAC typically stores pure tones at well under 60 %.
    return seconds, int(seconds * SAMPLE_RATE * 2 * 0.6) + 8192


def save_flac(path, audio):
    """Save a 48 kHz / 16-bit FLAC file."""
    import soundfile as sf
    sf.write(path, audio, SAMPLE_RATE, subtype=EXPORT_SUBTYPE, format="FLAC")


def _stream_flac(path, write_all, cancel):
    """Write audio to path + '.part' and rename only when finished."""
    import soundfile as sf
    tmp = path + ".part"
    try:
        with sf.SoundFile(tmp, "w", SAMPLE_RATE, 1, subtype=EXPORT_SUBTYPE, format="FLAC") as f:
            write_all(f)
        if cancel is not None and cancel.is_set():
            if os.path.exists(tmp):
                os.remove(tmp)
            return False
        os.replace(tmp, path)
        return True
    except BaseException:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
        raise


def export_slice_flac(path, image, anatomy="UNKNOWN", progress=None, cancel=None):
    """Stream slice rows to a 48 kHz / 16-bit FLAC without loading all audio in RAM."""
    rows = image.shape[0]

    def write_all(f):
        for r in range(rows):
            if cancel is not None and cancel.is_set():
                return
            f.write(row_to_audio(image[r], anatomy=anatomy))
            if progress:
                progress(r + 1, rows)

    return _stream_flac(path, write_all, cancel)

