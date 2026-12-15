"""CT-Only Scientific DICOM Sonifier and Tissue-Aware Tone Engine.

Accepts Computed Tomography (CT) scans only. Any other modality (MRI, X-ray,
ultrasound, secondary captures, dose screenshots, reports...) is rejected for
single files and silently ignored inside ZIP archives.

Converts CT pixel data to calibrated Hounsfield Units (HU) and generates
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

# DICOM SOP Class UIDs that hold real CT images in Hounsfield Units.
CT_SOP_CLASSES = {
    "1.2.840.10008.5.1.4.1.1.2",    # CT Image Storage
    "1.2.840.10008.5.1.4.1.1.2.1",  # Enhanced CT Image Storage (multi-frame)
    "1.2.840.10008.5.1.4.1.1.2.2",  # Legacy Converted Enhanced CT Image Storage
}

# Fixed Clinical CT Anatomy Sound Profiles (Locked and Unmodifiable)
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


# ---------- CT Verification ----------
def _sop_class(ds):
    """Return the SOP Class UID from the dataset or its file meta header."""
    uid = str(getattr(ds, "SOPClassUID", "") or "").strip()
    if not uid:
        file_meta = getattr(ds, "file_meta", None)
        uid = str(getattr(file_meta, "MediaStorageSOPClassUID", "") or "").strip()
    return uid


def is_ct(ds):
    """True only when the DICOM dataset is a genuine CT image.

    Rules:
    - If Modality is present it must be "CT" (MR, CR, DX, US, OT... are rejected).
    - If a SOP Class UID is present it must be a CT image class, so CT dose
      screenshots and secondary captures labelled "CT" are also rejected.
    - At least one of the two must positively identify the file as CT.
    """
    modality = str(getattr(ds, "Modality", "") or "").strip().upper()
    sop = _sop_class(ds)
    if modality and modality != "CT":
        return False
    if sop and sop not in CT_SOP_CLASSES:
        return False
    return modality == "CT" or sop in CT_SOP_CLASSES


def _has_image(ds):
    """True when the dataset describes an image (has Rows and Columns)."""
    try:
        int(ds.Rows), int(ds.Columns)
        return True
    except Exception:
        return False


# ---------- Anatomy and Tissue Identification ----------
def detect_anatomy(ds):
    """Determine fixed anatomical region of the CT scan automatically from DICOM tags."""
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
    """Categorize physical tissue from calibrated CT Hounsfield Units (HU)."""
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


# ---------- CT Loading and Rescaling ----------
def _transform_from_group(group):
    """Read (slope, intercept) from a functional group item, or None."""
    try:
        item = group.PixelValueTransformationSequence[0]
        return float(item.RescaleSlope), float(item.RescaleIntercept)
    except Exception:
        return None


def _rescale_params(ds, n_frames):
    """Per-frame (slope, intercept) arrays, supporting classic and Enhanced CT."""
    slope = getattr(ds, "RescaleSlope", None)
    inter = getattr(ds, "RescaleIntercept", None)
    if slope is not None or inter is not None:
        s = float(slope if slope not in (None, "") else 1)
        i = float(inter if inter not in (None, "") else 0)
        return np.full(n_frames, s, np.float32), np.full(n_frames, i, np.float32)

    default = (1.0, 0.0)
    shared = getattr(ds, "SharedFunctionalGroupsSequence", None)
    if shared:
        default = _transform_from_group(shared[0]) or default

    slopes = np.full(n_frames, default[0], np.float32)
    inters = np.full(n_frames, default[1], np.float32)
    per_frame = getattr(ds, "PerFrameFunctionalGroupsSequence", None)
    if per_frame:
        for k, group in enumerate(per_frame):
            if k >= n_frames:
                break
            found = _transform_from_group(group)
            if found:
                slopes[k], inters[k] = found
    return slopes, inters


def load_dicom(path_or_buf):
    """Read a CT DICOM file/buffer and calibrate pixels to true Hounsfield Units.

    Raises LoadError("not_ct") when the file is DICOM but not a CT scan.
    Single-frame and multi-frame (Enhanced CT) files are both supported.
    """
    ds = pydicom.dcmread(path_or_buf, force=True)
    if not is_ct(ds):
        raise LoadError("not_ct")

    arr = ds.pixel_array.astype(np.float32)
    spp = int(getattr(ds, "SamplesPerPixel", 1) or 1)
    if spp > 1:
        arr = arr[..., :3].mean(axis=-1)
    if arr.ndim == 2:
        arr = arr[None, ...]

    slopes, inters = _rescale_params(ds, arr.shape[0])
    arr = arr * slopes[:, None, None] + inters[:, None, None]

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
    """Sort CT slices along the scan direction."""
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
    """Pick the CT series inside a ZIP archive.

    Returns (entries, skipped, skipped_non_ct):
    - entries: the ZIP members of the largest CT series, sorted by scan position.
    - skipped: every member that was not used (non-DICOM, non-CT, other series).
    - skipped_non_ct: how many of them were DICOM images that are not CT.
    """
    infos = [i for i in zf.infolist() if not i.is_dir()]
    if len(infos) > MAX_ZIP_ENTRIES or sum(i.file_size for i in infos) > MAX_ZIP_BYTES:
        raise LoadError("zip_too_big")
    groups = {}
    skipped = 0
    skipped_non_ct = 0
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
        if not is_ct(ds):
            skipped += 1
            skipped_non_ct += 1
            continue
        frames = int(getattr(ds, "NumberOfFrames", 1) or 1)
        group = (str(getattr(ds, "SeriesInstanceUID", "")), rows, cols)
        groups.setdefault(group, []).append((_position_key(ds, _natural(info.filename)), info, frames))
    if not groups:
        raise LoadError("zip_no_ct" if skipped_non_ct else "zip_empty")
    best = max(groups.values(), key=lambda g: sum(fr for _, _, fr in g))
    skipped += sum(len(g) for g in groups.values()) - len(best)
    best.sort(key=lambda x: x[0])
    return [info for _, info, _ in best], skipped, skipped_non_ct


def load_zip(path, progress=None, cancel=None):
    """Load the CT slices of a ZIP archive into a single calibrated volume.

    Non-CT images inside the archive are ignored.
    """
    import zipfile
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise LoadError("zip_bad")
    with zf:
        entries, skipped, skipped_non_ct = _zip_dicom_entries(zf)
        slices = []
        anatomy = "UNKNOWN"
        error = None
        for i, info in enumerate(entries):
            if cancel is not None and cancel.is_set():
                return None, 0, {}
            try:
                arr, meta = load_dicom(io.BytesIO(zf.read(info)))
                slices.extend(arr)
                if anatomy == "UNKNOWN" and meta.get("anatomy") != "UNKNOWN":
                    anatomy = meta["anatomy"]
            except LoadError as e:
                if e.key == "not_ct":
                    skipped_non_ct += 1
                error = error or e
                skipped += 1
            except Exception as e:
                error = error or e
                skipped += 1
            if progress:
                progress(i + 1, len(entries))
    if not slices:
        raise error or LoadError("zip_no_ct")
    vol = np.stack(slices).astype(np.float32)
    meta = {
        "anatomy": anatomy,
        "modality": "CT",
        "rows": vol.shape[1],
        "cols": vol.shape[2],
        "slices": vol.shape[0],
        "skipped_non_ct": skipped_non_ct,
    }
    return vol, skipped, meta


def load_file(path, progress=None, cancel=None):
    """Open a .zip (CT series) or a single CT DICOM file. Returns (vol, skipped, meta).

    Raises LoadError("not_dicom") for non-DICOM files and LoadError("not_ct")
    for DICOM files of any modality other than CT.
    """
    import zipfile
    lower = path.lower()
    if lower.endswith(".zip") or (not lower.endswith((".dcm", ".dicom")) and zipfile.is_zipfile(path)):
        return load_zip(path, progress, cancel)

    # Check the header first so non-CT files are refused before decoding pixels.
    try:
        header = pydicom.dcmread(path, stop_before_pixels=True, force=True)
    except Exception:
        raise LoadError("not_dicom")
    if not _has_image(header):
        raise LoadError("not_dicom")
    if not is_ct(header):
        raise LoadError("not_ct")

    arr, meta = load_dicom(path)
    meta["slices"] = arr.shape[0]
    meta["skipped_non_ct"] = 0
    return arr, 0, meta


# ---------- Scientific Medical Sound Synthesis ----------
def row_to_audio(row, anatomy="UNKNOWN"):
    """Synthesize audio for one CT image row using fixed anatomical resonance."""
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
    """Stream CT slice rows to a 48 kHz / 24-bit WAV without loading all audio in RAM."""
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
