import os
import sys
import threading

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sonify  # noqa: E402


def test_streamed_export_matches_joined_rows(tmp_path):
    import soundfile as sf
    img = np.random.default_rng(0).uniform(-1000, 3000, (6, 40)).astype(np.float32)
    path = str(tmp_path / "out.flac")
    assert sonify.export_slice_flac(path, img, anatomy="LUNG")
    data, sr = sf.read(path, dtype="float32")
    expected = np.concatenate([sonify.row_to_audio(r, anatomy="LUNG") for r in img])
    info = sf.info(path)
    assert sr == 48000 and info.format == "FLAC" and info.subtype == "PCM_16"
    assert data.shape == expected.shape and np.abs(data - expected).max() < 1e-4


def test_cancelled_export_leaves_no_file(tmp_path):
    cancel = threading.Event()
    cancel.set()
    path = str(tmp_path / "out.flac")
    assert sonify.export_slice_flac(path, np.zeros((4, 10)), cancel=cancel) is False
    assert os.listdir(tmp_path) == []


def test_estimate_512_slice():
    seconds, size = sonify.estimate_export(512, 512)
    old_seconds = 512 * 512 * 0.014
    assert 0 < seconds < old_seconds and size > 0


def _phantom(n=512):
    rng = np.random.default_rng(1)
    y, x = np.mgrid[:n, :n] / n - 0.5
    img = np.full((n, n), -1000.0)
    body = (x / 0.42) ** 2 + (y / 0.33) ** 2 < 1
    img[body] = 45
    for cx in (-0.17, 0.17):
        img[((x - cx) / 0.14) ** 2 + (y / 0.22) ** 2 < 1] = -850
    img += rng.normal(0, 18, img.shape) * body
    return img.astype(np.float32)


def test_full_512_slice_lasts_minutes_not_an_hour():
    seconds = sonify.slice_duration(_phantom(), "LUNG")
    assert seconds < 512 * sonify.ROW_MAX_SECONDS + 1
    assert seconds < 8 * 60


def test_uniform_row_is_one_short_tone():
    row = np.full(512, -1000.0)
    starts, lengths, _ = sonify.row_segments(row, "LUNG")
    assert len(starts) == 1 and lengths[0] == 512
    assert sonify.row_duration(row, "LUNG") <= sonify.TONE_MAX_MS / 1000 + 1e-6


def test_single_pixel_calcification_is_kept():
    row = np.full(200, 40.0)
    row[100] = 900.0  # one dense pixel inside soft tissue
    _, lengths, hu = sonify.row_segments(row, "ABDOMEN")
    assert len(lengths) == 3 and hu[1] == 900.0 and lengths[1] == 1


def test_scanner_noise_does_not_fragment_soft_tissue():
    row = 45 + np.random.default_rng(2).normal(0, 6, 300)
    _, lengths, _ = sonify.row_segments(row, "UNKNOWN")
    assert len(lengths) <= 5


def test_tissue_boundaries_always_start_new_tone():
    row = np.concatenate([np.full(50, -1000.0), np.full(50, -90.0), np.full(50, 60.0), np.full(50, 800.0)])
    _, lengths, hu = sonify.row_segments(row, "UNKNOWN")
    assert list(lengths) == [50, 50, 50, 50]
    assert [sonify.classify_tissue(h) for h in hu] == [
        "tissue_air", "tissue_fat", "tissue_soft", "tissue_dense_bone"]


def test_vectorised_tissue_matches_classify_tissue():
    hu = np.linspace(-1200, 2000, 3201)
    names = ["tissue_air", "tissue_lung", "tissue_fat", "tissue_fluid",
             "tissue_soft", "tissue_spongy_bone", "tissue_dense_bone"]
    assert [names[c] for c in sonify._tissue_codes(hu)] == [sonify.classify_tissue(h) for h in hu]


def test_audio_is_finite_and_never_clips():
    for anatomy in sonify.ANATOMY_PROFILES:
        a = sonify.row_to_audio(np.random.default_rng(3).uniform(-3000, 4000, 512), anatomy)
        assert np.isfinite(a).all() and np.abs(a).max() <= 1.0


def test_nan_and_empty_rows_are_safe():
    assert sonify.row_to_audio(np.array([]), "LUNG").size == 0
    assert np.isfinite(sonify.row_to_audio(np.array([np.nan, 0.0, np.nan]), "LUNG")).all()


def test_flac_is_much_smaller_than_old_wav(tmp_path):
    img = _phantom(256)
    path = str(tmp_path / "s.flac")
    sonify.export_slice_flac(path, img, "LUNG")
    old_wav_bytes = 256 * 256 * int(48000 * 0.014) * 3
    assert os.path.getsize(path) < old_wav_bytes / 20


def _write_slice(path, z, inst, uid, value, modality="CT"):
    from pydicom.dataset import FileDataset, FileMetaDataset
    from pydicom.uid import ExplicitVRLittleEndian, generate_uid
    meta = FileMetaDataset()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.2"
    meta.MediaStorageSOPInstanceUID = generate_uid()
    ds = FileDataset(path, {}, file_meta=meta, preamble=b"\0" * 128)
    ds.SeriesInstanceUID = uid
    if modality is not None:
        ds.Modality = modality
    ds.InstanceNumber = inst
    ds.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
    ds.ImagePositionPatient = [0, 0, z]
    ds.Rows, ds.Columns = 4, 5
    ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
    ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 16, 16, 15, 0
    ds.PixelData = np.full((4, 5), value, np.uint16).tobytes()
    ds.save_as(path, enforce_file_format=True)


def _zip(path, files):
    import zipfile
    with zipfile.ZipFile(path, "w") as z:
        for name, src in files:
            if src is None:
                z.writestr(name, "hello")
            else:
                z.write(src, name)


def test_zip_slices_are_sorted_by_scan_position(tmp_path):
    uid = "1.2.3.4"
    _write_slice(str(tmp_path / "b.dcm"), 10.0, 3, uid, 30)
    _write_slice(str(tmp_path / "a.dcm"), 0.0, 1, uid, 10)
    _write_slice(str(tmp_path / "c.dcm"), 5.0, 2, uid, 20)
    zp = str(tmp_path / "scan.zip")
    _zip(zp, [("scan/IM3", str(tmp_path / "b.dcm")), ("scan/x1.dcm", str(tmp_path / "a.dcm")),
              ("scan/x2.dcm", str(tmp_path / "c.dcm")), ("scan/notes.txt", None),
              ("__MACOSX/scan/._x1.dcm", None)])
    vol, skipped, meta = sonify.load_file(zp)
    assert vol.shape == (3, 4, 5)
    assert [float(vol[i, 0, 0]) for i in range(3)] == [10, 20, 30]
    assert skipped == 1


def test_zip_without_dicom_gives_clear_message(tmp_path):
    zp = str(tmp_path / "x.zip")
    _zip(zp, [("a.txt", None)])
    try:
        sonify.load_file(zp)
        assert False
    except sonify.LoadError as e:
        assert e.key == "zip_empty"


def test_text_file_is_not_dicom(tmp_path):
    p = tmp_path / "notes.dcm"
    p.write_text("hello")
    try:
        sonify.load_file(str(p))
        assert False
    except sonify.LoadError as e:
        assert e.key == "not_dicom"


def test_whole_study_export_is_gone():
    assert not hasattr(sonify, "export_study_flac")
    assert not hasattr(sonify, "study_duration")


def test_dominant_tissue_ignores_surrounding_air():
    row = np.concatenate([np.full(400, -1000.0), np.full(100, 50.0)])
    assert sonify.dominant_tissue(row) == "tissue_soft"
    assert sonify.dominant_tissue(np.full(10, -1000.0)) == "tissue_air"


def _load_error(path):
    try:
        sonify.load_file(path)
    except sonify.LoadError as e:
        return e
    raise AssertionError("no LoadError")


def test_single_mri_file_is_refused(tmp_path):
    p = str(tmp_path / "mr.dcm")
    _write_slice(p, 0.0, 1, "1.2", 10, modality="MR")
    e = _load_error(p)
    assert e.key == "not_ct" and e.params == {"modality": "MR"}


def test_file_without_modality_is_refused(tmp_path):
    p = str(tmp_path / "x.dcm")
    _write_slice(p, 0.0, 1, "1.2", 10, modality=None)
    e = _load_error(p)
    assert e.key == "not_ct" and e.params == {"modality": "?"}


def test_single_ct_file_loads(tmp_path):
    p = str(tmp_path / "ct.dcm")
    _write_slice(p, 0.0, 1, "1.2", 10)
    vol, _, meta = sonify.load_file(p)
    assert vol.shape == (1, 4, 5) and meta["modality"] == "CT"


def test_zip_of_xrays_is_refused(tmp_path):
    _write_slice(str(tmp_path / "a.dcm"), 0.0, 1, "9", 10, modality="CR")
    zp = str(tmp_path / "x.zip")
    _zip(zp, [("a.dcm", str(tmp_path / "a.dcm"))])
    e = _load_error(zp)
    assert e.key == "not_ct" and e.params["modality"] == "CR"


def test_zip_with_ct_and_mri_keeps_only_ct(tmp_path):
    _write_slice(str(tmp_path / "ct1.dcm"), 0.0, 1, "1", 10)
    _write_slice(str(tmp_path / "ct2.dcm"), 5.0, 2, "1", 20)
    for i in range(3):
        _write_slice(str(tmp_path / f"mr{i}.dcm"), float(i), i, "2", 99, modality="MR")
    zp = str(tmp_path / "mix.zip")
    _zip(zp, [(n, str(tmp_path / n)) for n in ("ct1.dcm", "ct2.dcm", "mr0.dcm", "mr1.dcm", "mr2.dcm")])
    vol, skipped, _ = sonify.load_file(zp)
    assert vol.shape[0] == 2 and skipped == 3
    assert [float(vol[i, 0, 0]) for i in range(2)] == [10, 20]


def test_too_big_zip_names_the_limit(tmp_path, monkeypatch):
    import i18n
    monkeypatch.setattr(sonify, "MAX_ZIP_ENTRIES", 1)
    zp = str(tmp_path / "big.zip")
    _zip(zp, [("a.txt", None), ("b.txt", None)])
    e = _load_error(zp)
    assert e.key == "zip_too_big"
    i18n.set_language("en")
    assert "1 files" in i18n.t(e.key, **e.params) and "8 GB" in i18n.t(e.key, **e.params)
    i18n.set_language("ar")
    assert "8 جيجابايت" in i18n.t(e.key, **e.params)
