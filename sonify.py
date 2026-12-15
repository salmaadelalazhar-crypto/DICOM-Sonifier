"""Scientific Medical DICOM Sonifier and Tissue-Aware Tone Engine.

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
import scipy.signal as signal

SAMPLE_RATE = 48000

# Fixed Clinical Anatomy Sound Profiles (Locked and Unmodifiable)
ANATOMY_PROFILES = {
    "LUNG": {
        "fmin": 45.0,
        "fmax": 2800.0,
        "tone_ms": 14.0,
        "step": 1,
        "harmonics": (1.0, 0.25, 0.08),
        "vmin": -1000.0,
        "vmax": 300.0,
        "label_key": "anatomy_lung",
    },
    "BRAIN": {
        "fmin": 85.0,
        "fmax": 5400.0,
        "tone_ms": 12.0,
        "step": 1,
        "harmonics": (1.0, 0.40, 0.15),
        "vmin": -100.0,
        "vmax": 120.0,
        "label_key": "anatomy_brain",
    },
    "ABDOMEN": {
        "fmin": 55.0,
        "fmax": 3600.0,
        "tone_ms": 15.0,
        "step": 1,
        "harmonics": (1.0, 0.35, 0.10),
        "vmin": -200.0,
        "vmax": 400.0,
        "label_key": "anatomy_abdomen",
    },
    "BONE": {
        "fmin": 95.0,
        "fmax": 6800.0,
        "tone_ms": 10.0,
        "step": 1,
        "harmonics": (1.0, 0.50, 0.25),
        "vmin": -100.0,
        "vmax": 2000.0,
        "label_key": "anatomy_bone",
    },
    "UNKNOWN": {
        "fmin": 60.0,
        "fmax": 4200.0,
        "tone_ms": 14.0,
        "step": 1,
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

    def __init__(self, key):
        super().__init__(key)
        self.key = key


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


# ---------- DICOM Loading and Rescaling ----------
def load_dicom(path_or_buf):
    """Read a DICOM file/buffer and calibrate pixels to true Hounsfield Units."""
    ds = pydicom.dcmread(path_or_buf, force=True)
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
        "modality": str(getattr(ds, "Modality", "") or "CT").upper(),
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
        raise LoadError("zip_too_big")
    groups = {}
    skipped = 0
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
        frames = int(getattr(ds, "NumberOfFrames", 1) or 1)
        group = (str(getattr(ds, "SeriesInstanceUID", "")), rows, cols)
        groups.setdefault(group, []).append((_position_key(ds, _natural(info.filename)), info, frames))
    if not groups:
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


# ---------- Scientific Medical Sound Synthesis ----------
def row_to_audio(row, anatomy="UNKNOWN"):
    """Synthesize audio for one image row using fixed anatomical resonance."""
    prof = ANATOMY_PROFILES.get(anatomy, ANATOMY_PROFILES["UNKNOWN"])
    fmin = prof["fmin"]
    fmax = prof["fmax"]
    tone_ms = prof["tone_ms"]
    step = prof["step"]
    harmonics = prof["harmonics"]
    vmin = prof["vmin"]
    vmax = prof["vmax"]

    vals = np.asarray(row, dtype=np.float64)[::max(1, int(step))]
    # Normalize calibrated HU values into [0.0, 1.0] range
    norm = np.clip((vals - vmin) / max(vmax - vmin, 1e-9), 0.0, 1.0)
    freqs = fmin * (fmax / fmin) ** norm

    samples_per_tone = max(1, int(SAMPLE_RATE * tone_ms / 1000.0))
    f_inst = np.repeat(freqs, samples_per_tone)

    # Smooth micro-transitions (2 ms) to prevent pop/click noise
    k = max(1, int(SAMPLE_RATE * 0.002))
    if k > 1 and f_inst.size > k:
        f_inst = np.convolve(f_inst, np.ones(k) / k, mode="same")

    phase = 2.0 * np.pi * np.cumsum(f_inst) / SAMPLE_RATE

    # Layered multi-harmonic synthesis based on anatomical tissue structure
    h1, h2, h3 = harmonics
    sig = h1 * np.sin(phase) + h2 * np.sin(2.0 * phase) + h3 * np.sin(3.0 * phase)

    # Equal-loudness compensation curve (softens piercing high notes)
    amp = 0.55 / (1.0 + (f_inst / 5500.0) ** 2) ** 0.25
    sig *= amp

    # Smooth Hann window ramp at ends
    fade = min(int(SAMPLE_RATE * 0.004), sig.size // 2)
    if fade > 0:
        ramp = np.linspace(0.0, 1.0, fade)
        sig[:fade] *= ramp
        sig[-fade:] *= ramp[::-1]

    return sig.astype(np.float32)


def estimate_export(rows, cols, anatomy="UNKNOWN"):
    """Calculate (seconds, bytes) for full-slice 24-bit WAV export."""
    prof = ANATOMY_PROFILES.get(anatomy, ANATOMY_PROFILES["UNKNOWN"])
    tone_ms = prof["tone_ms"]
    step = prof["step"]
    n = max(1, int(SAMPLE_RATE * tone_ms / 1000.0))
    per_row = len(range(0, cols, max(1, int(step)))) * n
    total_samples = rows * per_row
    return total_samples / SAMPLE_RATE, total_samples * 3 + 44


def save_wav(path, audio):
    """Save 24-bit broadcast-grade WAV file."""
    import soundfile as sf
    sf.write(path, audio, SAMPLE_RATE, subtype="PCM_24")


def export_slice_wav(path, image, anatomy="UNKNOWN", progress=None, cancel=None):
    """Stream slice rows to a 48 kHz / 24-bit WAV without loading all audio in RAM."""
    import soundfile as sf
    tmp = path + ".part"
    rows = image.shape[0]
    try:
        with sf.SoundFile(tmp, "w", SAMPLE_RATE, 1, subtype="PCM_24", format="WAV") as f:
            for r in range(rows):
                if cancel is not None and cancel.is_set():
                    break
                f.write(row_to_audio(image[r], anatomy=anatomy))
                if progress:
                    progress(r + 1, rows)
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
