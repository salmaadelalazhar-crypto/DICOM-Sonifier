import os
import sys
import threading

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sonify  # noqa: E402


def test_streamed_export_matches_joined_rows(tmp_path):
    import soundfile as sf
    img = np.random.default_rng(0).uniform(-1000, 3000, (6, 40)).astype(np.float32)
    path = str(tmp_path / "out.wav")
    assert sonify.export_slice_wav(path, img, anatomy="LUNG")
    data, sr = sf.read(path, dtype="float32")
    expected = np.concatenate([sonify.row_to_audio(r, anatomy="LUNG") for r in img])
    info = sf.info(path)
    assert sr == 48000 and info.subtype == "PCM_24"
    assert data.shape == expected.shape and np.abs(data - expected).max() < 1e-4


def test_cancelled_export_leaves_no_file(tmp_path):
    cancel = threading.Event()
    cancel.set()
    path = str(tmp_path / "out.wav")
    assert sonify.export_slice_wav(path, np.zeros((4, 10)), cancel=cancel) is False
    assert os.listdir(tmp_path) == []


def test_estimate_512_slice():
    seconds, size = sonify.estimate_export(512, 512)
    assert seconds > 0 and size > 0


CT_SOP = "1.2.840.10008.5.1.4.1.1.2"
MR_SOP = "1.2.840.10008.5.1.4.1.1.4"


def _write_slice(path, z, inst, uid, value, modality=None, sop=CT_SOP):
    from pydicom.dataset import FileDataset, FileMetaDataset
    from pydicom.uid import ExplicitVRLittleEndian, generate_uid
    meta = FileMetaDataset()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    meta.MediaStorageSOPClassUID = sop
    meta.MediaStorageSOPInstanceUID = generate_uid()
    ds = FileDataset(path, {}, file_meta=meta, preamble=b"\0" * 128)
    ds.SeriesInstanceUID = uid
    if modality:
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


def test_mri_file_is_refused_as_not_ct(tmp_path):
    p = str(tmp_path / "mri.dcm")
    _write_slice(p, 0.0, 1, "9.9", 10, modality="MR", sop=MR_SOP)
    try:
        sonify.load_file(p)
        assert False
    except sonify.LoadError as e:
        assert e.key == "not_ct"


def test_ct_labelled_screenshot_is_refused(tmp_path):
    p = str(tmp_path / "dose.dcm")
    _write_slice(p, 0.0, 1, "9.8", 10, modality="CT", sop="1.2.840.10008.5.1.4.1.1.7")
    try:
        sonify.load_file(p)
        assert False
    except sonify.LoadError as e:
        assert e.key == "not_ct"


def test_single_ct_file_is_accepted(tmp_path):
    p = str(tmp_path / "ct.dcm")
    _write_slice(p, 0.0, 1, "1.1", 40, modality="CT")
    vol, skipped, meta = sonify.load_file(p)
    assert vol.shape == (1, 4, 5)
    assert meta["modality"] == "CT" and meta["skipped_non_ct"] == 0


def test_mixed_zip_keeps_only_ct(tmp_path):
    ct_uid, mr_uid = "1.2.3.4", "5.6.7.8"
    _write_slice(str(tmp_path / "ct1.dcm"), 0.0, 1, ct_uid, 10, modality="CT")
    _write_slice(str(tmp_path / "ct2.dcm"), 5.0, 2, ct_uid, 20, modality="CT")
    for k in range(3):
        _write_slice(str(tmp_path / f"mr{k}.dcm"), float(k), k + 1, mr_uid, 99, modality="MR", sop=MR_SOP)
    zp = str(tmp_path / "mixed.zip")
    _zip(zp, [("ct/1.dcm", str(tmp_path / "ct1.dcm")), ("ct/2.dcm", str(tmp_path / "ct2.dcm"))]
         + [(f"mr/{k}.dcm", str(tmp_path / f"mr{k}.dcm")) for k in range(3)])
    vol, skipped, meta = sonify.load_file(zp)
    assert vol.shape == (2, 4, 5)
    assert [float(vol[i, 0, 0]) for i in range(2)] == [10, 20]
    assert meta["skipped_non_ct"] == 3 and skipped == 3


def test_zip_with_only_mri_gives_no_ct_message(tmp_path):
    _write_slice(str(tmp_path / "mr.dcm"), 0.0, 1, "5.6", 10, modality="MR", sop=MR_SOP)
    zp = str(tmp_path / "mr.zip")
    _zip(zp, [("mr.dcm", str(tmp_path / "mr.dcm"))])
    try:
        sonify.load_file(zp)
        assert False
    except sonify.LoadError as e:
        assert e.key == "zip_no_ct"
