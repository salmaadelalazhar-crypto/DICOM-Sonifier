"""Bilingual (Arabic / English) strings and system locale detection.

Auto-selects interface language based on the user's OS locale, with full
support for explicit directional arrow naming, medical tissue terminology,
and complete removal of legacy manual tuning labels.
"""
import ctypes
import locale
import os
import sys

STRINGS = {
    "ar": {
        # النافذة والعناوين الرئيسية
        "app_title": "مساعد الأشعة الصوتي للأطباء",
        "open_button": "فتح ملف أشعة أو ملف مضغوط (Ctrl+O)",
        "export_button": "تصدير ملف صوتي WAV (Ctrl+S)",
        "status_idle": "لا يوجد ملف فحص مفتوح حالياً. اضغط (Ctrl+O) لاختيار فحص DICOM.",
        "welcome_speech": "مرحباً بك في مساعد الأشعة الصوتي للأطباء. لا يوجد ملف فحص مفتوح حالياً. اضغط كنترول مع حرف O لفتح فحص جديد.",

        # أزرار التنقل والتحكم بعد فتح الملف (مع ذكر الأسهم صراحة)
        "btn_play": "تشغيل / إيقاف مؤقت (مسافة)",
        "btn_prev_row": "الصف السابق (سهم لأعلى)",
        "btn_next_row": "الصف التالي (سهم لأسفل)",
        "btn_replay_row": "إعادة الصف الحالي (حرف R)",
        "btn_prev_point": "النقطة السابقة (السهم الأيسر)",
        "btn_next_point": "النقطة التالية (السهم الأيمن)",
        "btn_prev_slice": "الشريحة السابقة (Page Up)",
        "btn_next_slice": "الشريحة التالية (Page Down)",
        "btn_where_am_i": "أين أنا؟ (حرف W)",

        # شريط الحالة والإعلانات الصوتية
        "status_ready": "الفحص جاهز: الشريحة {slice}/{total_slices}، الصف {row}/{total_rows}. العضو: {anatomy} ({modality}).",
        "status_playing": "جارٍ الاستماع: الصف {row}/{total_rows}، الشريحة {slice}/{total_slices}.",
        "status_paused": "تم إيقاف الاستماع مؤقتاً عند الصف {row}/{total_rows}.",
        "where_speech": "الشريحة {slice} من {total_slices}، الصف {row} من {total_rows}، العمود {col} من {total_cols}. النسيج: {tissue}، الكثافة {hu} وحدة هونسفيلد. العضو: {anatomy}.",
        "point_speech": "العمود {col}، النسيج: {tissue}، {hu} هونسفيلد.",
        "slice_changed_speech": "الشريحة {slice} من {total_slices}. الصف {row} من {total_rows}.",

        # التصنيفات التشريحية التلقائية
        "anatomy_lung": "الرئتان والصدر",
        "anatomy_brain": "الدماغ والرأس والأذن الداخلية",
        "anatomy_abdomen": "البطن والأحشاء",
        "anatomy_bone": "العظام والعمود الفقري",
        "anatomy_unknown": "فحص طبي عام (معاير)",

        # تصنيفات الأنسجة الطبية بوحدات هونسفيلد (HU)
        "tissue_air": "هواء وفراغ",
        "tissue_lung": "نسيج رئوي",
        "tissue_fat": "دهون",
        "tissue_fluid": "سوائل وماء",
        "tissue_soft": "عضلات وأنسجة رخوة",
        "tissue_spongy_bone": "عظام إسفنجية",
        "tissue_dense_bone": "عظام صلبة وكثيفة",

        # رسائل الحفظ والتحميل والخطأ
        "export_title": "حفظ المقطع الصوتي الطبي",
        "export_filter": "ملفات واف الصوتية (*.wav)",
        "export_progress": "جارٍ تصدير الشريحة بالكامل إلى ملف WAV ({current}/{total})...",
        "export_success": "تم تصدير الملف الصوتي بنجاح: {path}",
        "export_canceled": "تم إلغاء تصدير الملف الصوتي.",
        "loading_progress": "جارٍ قراءة وفحص الشرائح ({current}/{total})...",
        "loading_done": "تم تحميل الفحص الطبي بنجاح.",

        # أخطاء الملفات
        "not_dicom": "الملف المحدد ليس ملف أشعة DICOM صالحاً.",
        "zip_empty": "الأرشيف المضغوط لا يحتوي على أي شرائح DICOM صالحة.",
        "zip_bad": "الملف المضغوط تالف أو غير قابل للقراءة.",
        "zip_password": "الملف المضغوط محمي بكلمة مرور ولا يمكن فتحه.",
        "zip_too_big": "الأرشيف المضغوط كبير جداً ويتجاوز الحدود الآمنة.",
        "error_title": "تنبيه طبي",
    },
    "en": {
        # Window & Header
        "app_title": "Medical DICOM Sonifier for Physicians",
        "open_button": "Open DICOM File or ZIP (Ctrl+O)",
        "export_button": "Export Slice WAV Audio (Ctrl+S)",
        "status_idle": "No medical scan loaded. Press (Ctrl+O) to open a DICOM study.",
        "welcome_speech": "Welcome to Medical DICOM Sonifier. No scan loaded. Press Control O to open a study.",

        # Navigation & Controls (Explicit Arrow Naming)
        "btn_play": "Play / Pause (Space)",
        "btn_prev_row": "Previous Row (Up Arrow)",
        "btn_next_row": "Next Row (Down Arrow)",
        "btn_replay_row": "Replay Row (Key R)",
        "btn_prev_point": "Previous Point (Left Arrow)",
        "btn_next_point": "Next Point (Right Arrow)",
        "btn_prev_slice": "Previous Slice (Page Up)",
        "btn_next_slice": "Next Slice (Page Down)",
        "btn_where_am_i": "Where Am I? (Key W)",

        # Status & Speech
        "status_ready": "Study Ready: Slice {slice}/{total_slices}, Row {row}/{total_rows}. Anatomy: {anatomy} ({modality}).",
        "status_playing": "Sonifying: Row {row}/{total_rows}, Slice {slice}/{total_slices}.",
        "status_paused": "Sonification paused at Row {row}/{total_rows}.",
        "where_speech": "Slice {slice} of {total_slices}, Row {row} of {total_rows}, Column {col} of {total_cols}. Tissue: {tissue}, Density {hu} Hounsfield Units. Anatomy: {anatomy}.",
        "point_speech": "Column {col}, Tissue: {tissue}, {hu} HU.",
        "slice_changed_speech": "Slice {slice} of {total_slices}. Row {row} of {total_rows}.",

        # Anatomical Classifications
        "anatomy_lung": "Lungs and Thorax",
        "anatomy_brain": "Brain, Head and Inner Ear",
        "anatomy_abdomen": "Abdomen and Viscera",
        "anatomy_bone": "Bones and Spine",
        "anatomy_unknown": "General Calibrated Medical Scan",

        # Tissue Classification (HU)
        "tissue_air": "Air and Cavity",
        "tissue_lung": "Lung Parenchyma",
        "tissue_fat": "Adipose Tissue",
        "tissue_fluid": "Fluids and Water",
        "tissue_soft": "Muscle and Soft Tissue",
        "tissue_spongy_bone": "Cancellous Bone",
        "tissue_dense_bone": "Cortical Dense Bone",

        # Export & Progress
        "export_title": "Save Medical Audio",
        "export_filter": "WAV Audio Files (*.wav)",
        "export_progress": "Exporting calibrated slice to WAV ({current}/{total})...",
        "export_success": "Medical audio exported successfully: {path}",
        "export_canceled": "Export cancelled.",
        "loading_progress": "Parsing DICOM slices ({current}/{total})...",
        "loading_done": "Medical study loaded successfully.",

        # Errors
        "not_dicom": "Selected file is not a valid DICOM medical scan.",
        "zip_empty": "ZIP archive does not contain any valid DICOM slices.",
        "zip_bad": "Corrupt or unreadable ZIP archive.",
        "zip_password": "Password-protected archives are not supported.",
        "zip_too_big": "Archive exceeds safety size limits.",
        "error_title": "Medical Notice",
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

    try:
        loc = locale.getdefaultlocale()[0]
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
    catalog = STRINGS.get(CURRENT_LANG, STRINGS["ar"])
    pattern = catalog.get(key, STRINGS["en"].get(key, key))
    if kwargs:
        try:
            return pattern.format(**kwargs)
        except Exception:
            return pattern
    return pattern
