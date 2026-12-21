"""Bilingual (Arabic / English) strings and system locale detection.

Auto-selects interface language based on the user's OS locale, with full
support for explicit directional arrow naming, CT (Hounsfield) tissue terminology,
and complete removal of legacy manual tuning labels.
"""
import ctypes
import locale
import os
import sys

STRINGS = {
    "ar": {
        # النافذة والعناوين الرئيسية
        "app_title": "CT Scan Sonifier",
        "open_button": "فتح ملف أشعة مقطعية أو ملف مضغوط (Ctrl+O)",
        "export_button": "تنزيل صوت الشريحة الحالية FLAC (Ctrl+S)",
        "status_idle": "لا يوجد ملف فحص مفتوح حالياً. اضغط (Ctrl+O) لاختيار فحص أشعة مقطعية (CT).",
        "welcome_speech": "مرحباً بك في CT Scan Sonifier، مساعد الأشعة المقطعية الصوتي للأطباء. لا يوجد ملف فحص مفتوح حالياً. اضغط كنترول مع حرف O لفتح فحص جديد.",

        # أزرار التنقل والتحكم بعد فتح الملف (مع ذكر الأسهم صراحة)
        "btn_play": "تشغيل / إيقاف الشريحة الحالية (مسافة)",
        "btn_prev_row": "الصف السابق (سهم لأعلى)",
        "btn_next_row": "الصف التالي (سهم لأسفل)",
        "btn_replay_row": "إعادة الصف الحالي (حرف R)",
        "btn_prev_slice": "الشريحة السابقة (Page Up)",
        "btn_next_slice": "الشريحة التالية (Page Down)",
        "btn_where_am_i": "أين أنا؟ (حرف W)",
        "section_slice": "الشريحة الحالية",

        # شريط الحالة والإعلانات الصوتية
        "status_ready": "فحص الأشعة المقطعية جاهز: الشريحة {slice}/{total_slices}، الصف {row}/{total_rows}. العضو: {anatomy} ({modality}).",
        "status_playing": "جارٍ الاستماع: الصف {row}/{total_rows}، الشريحة {slice}/{total_slices}.",
        "status_paused": "تم إيقاف الاستماع مؤقتاً عند الصف {row}/{total_rows}.",
        "where_speech": "الشريحة {slice} من {total_slices}، الصف {row} من {total_rows}. النسيج الغالب في الصف: {tissue}. العضو: {anatomy}.",
        "slice_changed_speech": "الشريحة {slice} من {total_slices}. الصف {row} من {total_rows}.",

        # التصنيفات التشريحية التلقائية
        "anatomy_lung": "الرئتان والصدر",
        "anatomy_brain": "الدماغ والرأس والأذن الداخلية",
        "anatomy_abdomen": "البطن والأحشاء",
        "anatomy_bone": "العظام والعمود الفقري",
        "anatomy_unknown": "أشعة مقطعية لمنطقة غير محددة (معايرة بوحدات هونسفيلد)",

        # تصنيفات الأنسجة الطبية بوحدات هونسفيلد (HU)
        "tissue_air": "هواء وفراغ",
        "tissue_lung": "نسيج رئوي",
        "tissue_fat": "دهون",
        "tissue_fluid": "سوائل وماء",
        "tissue_soft": "عضلات وأنسجة رخوة",
        "tissue_spongy_bone": "عظام إسفنجية",
        "tissue_dense_bone": "عظام صلبة وكثيفة",

        # رسائل الحفظ والتحميل والخطأ
        "export_title": "حفظ صوت شريحة الأشعة المقطعية",
        "export_filter": "ملفات فلاك الصوتية (*.flac)",
        "export_progress": "جارٍ تصدير الشريحة بالكامل إلى ملف FLAC ({current}/{total})...",
        "export_success": "تم تصدير صوت شريحة الأشعة المقطعية بنجاح: {path}",
        "export_canceled": "تم إلغاء تصدير الملف الصوتي.",
        "loading_progress": "جارٍ قراءة شرائح الأشعة المقطعية ({current}/{total})...",
        "loading_done": "تم تحميل فحص الأشعة المقطعية بنجاح.",
        "loading_start": "جارٍ فتح فحص الأشعة المقطعية...",
        "export_failed": "تعذّر حفظ صوت الشريحة: {error}",

        # أخطاء الملفات
        "not_dicom": "الملف المحدد ليس ملف أشعة مقطعية DICOM صالحاً.",
        "zip_empty": "الملف المضغوط لا يحتوي على أي شرائح أشعة مقطعية (CT) صالحة.",
        "zip_bad": "الملف المضغوط تالف أو غير قابل للقراءة.",
        "zip_password": "الملف المضغوط محمي بكلمة مرور ولا يمكن فتحه.",
        "zip_too_big": "الملف المضغوط كبير جداً: الحد الأقصى {max_files} ملف و{max_gb} جيجابايت بعد فك الضغط.",
        "not_ct": "هذا الملف ليس أشعة مقطعية (نوعه: {modality}). التطبيق يقبل الأشعة المقطعية CT فقط.",
        "error_title": "تنبيه الأشعة المقطعية",
        "no_arabic_voice": "لا يوجد صوت عربي مثبت في ويندوز، سيتم استخدام صوت آخر. ثبّت الصوت العربي من إعدادات الوقت واللغة.",
    },
    "en": {
        # Window & Header
        "app_title": "CT Scan Sonifier",
        "open_button": "Open CT DICOM File or ZIP (Ctrl+O)",
        "export_button": "Download Current Slice FLAC (Ctrl+S)",
        "status_idle": "No CT scan loaded. Press (Ctrl+O) to open a CT study.",
        "welcome_speech": "Welcome to CT Scan Sonifier, the CT scan sound assistant for physicians. No CT scan loaded. Press Control O to open a CT study.",

        # Navigation & Controls (Explicit Arrow Naming)
        "btn_play": "Play / Pause Current Slice (Space)",
        "btn_prev_row": "Previous Row (Up Arrow)",
        "btn_next_row": "Next Row (Down Arrow)",
        "btn_replay_row": "Replay Row (Key R)",
        "btn_prev_slice": "Previous Slice (Page Up)",
        "btn_next_slice": "Next Slice (Page Down)",
        "btn_where_am_i": "Where Am I? (Key W)",
        "section_slice": "Current Slice",

        # Status & Speech
        "status_ready": "CT Study Ready: Slice {slice}/{total_slices}, Row {row}/{total_rows}. Anatomy: {anatomy} ({modality}).",
        "status_playing": "Sonifying: Row {row}/{total_rows}, Slice {slice}/{total_slices}.",
        "status_paused": "Sonification paused at Row {row}/{total_rows}.",
        "where_speech": "Slice {slice} of {total_slices}, Row {row} of {total_rows}. Main tissue in this row: {tissue}. Anatomy: {anatomy}.",
        "slice_changed_speech": "Slice {slice} of {total_slices}. Row {row} of {total_rows}.",

        # Anatomical Classifications
        "anatomy_lung": "Lungs and Thorax",
        "anatomy_brain": "Brain, Head and Inner Ear",
        "anatomy_abdomen": "Abdomen and Viscera",
        "anatomy_bone": "Bones and Spine",
        "anatomy_unknown": "CT Scan, Unspecified Region (HU Calibrated)",

        # Tissue Classification (HU)
        "tissue_air": "Air and Cavity",
        "tissue_lung": "Lung Parenchyma",
        "tissue_fat": "Adipose Tissue",
        "tissue_fluid": "Fluids and Water",
        "tissue_soft": "Muscle and Soft Tissue",
        "tissue_spongy_bone": "Cancellous Bone",
        "tissue_dense_bone": "Cortical Dense Bone",

        # Export & Progress
        "export_title": "Save CT Slice Audio",
        "export_filter": "FLAC Audio Files (*.flac)",
        "export_progress": "Exporting CT slice to FLAC ({current}/{total})...",
        "export_success": "CT slice audio exported successfully: {path}",
        "export_canceled": "Export cancelled.",
        "loading_progress": "Reading CT slices ({current}/{total})...",
        "loading_done": "CT study loaded successfully.",
        "loading_start": "Opening CT scan...",
        "export_failed": "Could not save the slice audio: {error}",

        # Errors
        "not_dicom": "Selected file is not a valid CT DICOM file.",
        "zip_empty": "ZIP archive does not contain any valid CT slices.",
        "zip_bad": "Corrupt or unreadable ZIP archive.",
        "zip_password": "Password-protected archives are not supported.",
        "zip_too_big": "The ZIP file is too large: the limit is {max_files} files and {max_gb} GB after unpacking.",
        "not_ct": "This file is not a CT scan (type: {modality}). The app accepts CT scans only.",
        "error_title": "CT Scan Notice",
        "no_arabic_voice": "No Arabic Windows voice is installed; another voice will be used. Install the Arabic voice from Time & Language settings.",
    },
}


def detect_system_language():
    """Detect whether OS language is Arabic or English."""
    langs = []

    # Windows API detection
    if sys.platform == "win32":
        try:
            kernel32 = ctypes.windll.kernel32
            uilang = kernel32.GetUserDefaultUILanguage()
            primary = uilang & 0x3FF
            if primary == 0x01:  # Arabic primary language code
                return "ar"
            return "en"
        except Exception:
            pass

    # Environment variables fallback
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        val = os.environ.get(var)
        if val:
            langs.append(val)

    # locale.getdefaultlocale() is deprecated since Python 3.11
    try:
        loc = locale.getlocale()[0]
        if loc:
            langs.append(loc)
    except Exception:
        pass

    for entry in langs:
        clean = entry.lower()
        if clean.startswith("ar") or "arabic" in clean:
            return "ar"

    return "en"


CURRENT_LANG = detect_system_language()


def set_language(lang):
    """Explicitly switch language code ('ar' or 'en')."""
    global CURRENT_LANG
    if lang in STRINGS:
        CURRENT_LANG = lang


def t(key, **kwargs):
    """Translate string key for the active language with optional format variables."""
    catalog = STRINGS.get(CURRENT_LANG, STRINGS["en"])
    pattern = catalog.get(key, STRINGS["en"].get(key, key))
    if kwargs:
        try:
            return pattern.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return pattern
    return pattern
