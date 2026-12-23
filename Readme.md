# Medical Analysis Reader — قارئ التحاليل الطبية

تطبيق ويندوز لقراءة تقارير التحاليل الطبية بصوت واضح **محلياً بالكامل بدون إنترنت**. يختار التطبيق اللغة العربية تلقائياً على ويندوز العربي والإنجليزية في غير ذلك، دون زر تبديل لغة أو إصدار تشخيصات طبية.

> **تنبيه طبي:** النتائج المستخرجة والملخصات الصوتية للمساعدة فقط ولا تُغني عن التقييم الطبي المختص.

## المميزات الرئيسية
- **قراءة الملفات محلياً:** يدعم `.pdf` والصور (`.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`, `.bmp`, `.webp`, `.heic`, `.heif`) وملفات `.docx` و`.odt` و`.pptx` و`.xlsx` و`.xlsm` و`.xls` و`.csv` و`.tsv` و`.txt` و`.rtf` و`.html` و`.htm` و`.xml`، مع قراءة ضوئية محلية (**Tesseract OCR** بالعربية والإنجليزية) للصفحات المصوّرة.
- **ترتيب النتائج حسب الأولوية:** يفصل بيانات المريض عن نتائج التحاليل ويرتب النتائج من الحرجة وغير الطبيعية إلى الطبيعية وغير المصنفة.
- **نطق محلي أوفلاين (`MP3`):** يعتمد على **Piper TTS** (العربي `ar_JO-kareem-medium` والإنجليزي `en_US-lessac-medium`) مع ترميز `MP3` عبر `lameenc` (ويرجع إلى `WAV` عند غياب `lameenc` أثناء التشغيل من المصدر).
- **تصدير `Excel`:** يصدّر ملف `.xlsx` بورقتين (النتائج المهمة وبيانات المريض) متوافق مع القراءة من اليمين لليسار في العربية.

## البناء لويندوز (GitHub Actions)
شغّل سير العمل **`Build Medical Analysis Reader for Windows`** في تبويب **Actions**. يتحقق من صياغة بايثون، ويحمّل الأصوات العربية والإنجليزية وبيانات OCR، ويبني التطبيق كمجلد كامل، ويشغّله 30 ثانية كاختبار دخان، ثم يرفع الناتج باسم **`Medical-Analysis-Reader-Windows.zip`**. فكّ الضغط بالكامل قبل تشغيل `MedicalAnalysisReader.exe`.

## التشغيل من المصدر (للمطورين)
استخدم Python 3.11 ثم ثبّت `desktop/requirements.txt` (أصوات Piper وبيانات Tesseract تُحمَّل عبر سير عمل البناء على GitHub Actions وليست مضمّنة في حزمة المصدر):

```powershell
python -m pip install -r desktop/requirements.txt
$env:PYTHONPATH = "desktop"
python -m medical_analysis_reader
```

## English

Windows desktop app for reading common medical lab-report files aloud **100% locally and offline**. It selects **Arabic** on Arabic Windows and **English** otherwise; it does not offer a language switch or provide medical diagnoses.

- **Local reading & OCR:** Supports `.pdf`, common images (including scanned pages via local **Tesseract OCR** `eng+ara`), `.docx`, `.odt`, `.pptx`, `.xlsx/.xlsm/.xls`, `.csv/.tsv`, `.txt`, `.rtf`, `.html/.htm`, and `.xml`.
- **Prioritized results:** Separates patient context from lab rows and orders results by priority (critical, abnormal, within range, unclassified).
- **Offline neural speech (MP3):** Uses **Piper TTS** (`ar_JO-kareem-medium` / `en_US-lessac-medium`) encoded to **MP3** via `lameenc`, falling back to **WAV** if `lameenc` is unavailable from source.
- **Excel export:** Exports structured `.xlsx` workbooks with two sheets (`Key results` and `Patient context`), right-to-left for Arabic.
- **Windows build:** Run **Actions → Build Medical Analysis Reader for Windows**, download and fully extract `Medical-Analysis-Reader-Windows.zip`, then launch `MedicalAnalysisReader.exe`.
