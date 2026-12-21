"""Both languages carry the same keys and the same {placeholders}."""
import os
import string
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import i18n  # noqa: E402
import sonify  # noqa: E402


def _fields(s):
    return {f for _, f, _, _ in string.Formatter().parse(s) if f}


def test_same_keys_in_both_languages():
    assert set(i18n.STRINGS["ar"]) == set(i18n.STRINGS["en"])


def test_same_placeholders_in_both_languages():
    for k, v in i18n.STRINGS["en"].items():
        assert _fields(v) == _fields(i18n.STRINGS["ar"][k]), k


def test_every_anatomy_and_tissue_has_a_label():
    for lang in ("ar", "en"):
        for prof in sonify.ANATOMY_PROFILES.values():
            assert prof["label_key"] in i18n.STRINGS[lang]
        for name in ("air", "lung", "fat", "fluid", "soft", "spongy_bone", "dense_bone"):
            assert "tissue_" + name in i18n.STRINGS[lang]


def test_load_error_keys_exist():
    for key in ("not_dicom", "not_ct", "zip_empty", "zip_bad", "zip_password", "zip_too_big"):
        assert key in i18n.STRINGS["ar"] and key in i18n.STRINGS["en"]


def test_t_formats_and_falls_back():
    i18n.set_language("en")
    assert i18n.t("status_paused", row=3, total_rows=9) == "Sonification paused at Row 3/9."
    assert i18n.t("missing_key") == "missing_key"
    assert i18n.t("status_paused", row=1) == i18n.STRINGS["en"]["status_paused"]


def test_point_navigation_text_is_gone():
    for lang in ("ar", "en"):
        for key in ("btn_prev_point", "btn_next_point", "point_speech", "status_point"):
            assert key not in i18n.STRINGS[lang]


def test_no_wav_left_in_interface():
    for lang in ("ar", "en"):
        for v in i18n.STRINGS[lang].values():
            assert "WAV" not in v and ".wav" not in v


def test_whole_study_text_is_gone():
    for lang in ("ar", "en"):
        for key in ("section_study", "btn_play_study", "export_study_button", "study_info",
                    "status_playing_study", "study_done", "export_study_title"):
            assert key not in i18n.STRINGS[lang]


def test_app_name_is_english_in_both_languages():
    for lang in ("ar", "en"):
        assert i18n.STRINGS[lang]["app_title"] == "CT Scan Sonifier"
        assert "DICOM Sonifier" not in " ".join(i18n.STRINGS[lang].values())


def test_not_ct_message_in_both_languages():
    i18n.set_language("ar")
    assert "MR" in i18n.t("not_ct", modality="MR") and "المقطعية" in i18n.t("not_ct", modality="MR")
    i18n.set_language("en")
    assert i18n.t("not_ct", modality="MR").startswith("This file is not a CT scan (type: MR)")


def test_titles_are_ct_specific_not_general_imaging():
    banned_en = ("Medical Notice", "Medical Audio", "medical scan", "Medical study", "General Calibrated")
    banned_ar = ("تنبيه طبي", "الصوتي الطبي", "الفحص الطبي", "فحص طبي عام")
    for v in i18n.STRINGS["en"].values():
        assert not any(b.lower() in v.lower() for b in banned_en), v
    for v in i18n.STRINGS["ar"].values():
        assert not any(b in v for b in banned_ar), v
    assert "CT" in i18n.STRINGS["en"]["error_title"]
    assert "المقطعية" in i18n.STRINGS["ar"]["error_title"]
    assert "المقطعية" in i18n.STRINGS["ar"]["export_title"]
    assert "CT" in i18n.STRINGS["en"]["export_title"]
