# CT Scan Sonifier

تطبيق سطح مكتب لويندوز يساعد الأطباء وأطباء الأشعة المكفوفين وضعاف البصر على استكشاف **الأشعة المقطعية (CT)** بالصوت، مع تحكم كامل بلوحة المفاتيح وإعلانات صوتية محلية.

يقبل التطبيق **ملفات الأشعة المقطعية (CT) فقط** لأن أصواته مبنية على وحدات هونسفيلد المعايرة (`HU`). عند فتح أي نوع آخر (MRI، أشعة سينية، موجات فوق صوتية، أو ملف بلا نوع فحص)، يعرض رسالة واضحة بالعربية أو الإنجليزية ولا يفتحه. وفي أرشيف `ZIP` يتم تخطي الشرائح غير المقطعية تلقائياً، وتظهر نفس الرسالة إذا لم تبقَ أي شريحة `CT`.

يتعرف التطبيق تلقائياً على المنطقة التشريحية (الرئة، الدماغ، البطن، العظام) من وسوم `DICOM`، ويعطي كل كثافة نسيجية (هواء، رئة، دهون، سوائل، أنسجة رخوة، عظم إسفنجي، عظم كثيف) نغمة ثابتة ومتسقة.

## المميزات الرئيسية
- **بدون إعدادات صوت يدوية:** خرائط الأنسجة والنغمات ثابتة ومعايرة.
- **وقت استماع أقصر:** تُدمج البكسلات المتجاورة ذات نفس النسيج والكثافة في نغمة واحدة، مع الحفاظ على كل حدّ نسيجي أو نقطة كثيفة صغيرة (مثل التكلّس). تستغرق شريحة `512 × 512` نحو 5 دقائق تقريباً بدلاً من ساعة.
- **ملفات صوتية صغيرة:** تُحفظ الشرائح بصيغة **FLAC** (`48 kHz`، أحادي، 16-بت — نحو 9 ميجابايت للشريحة).
- **نطق أوفلاين بالكامل:** الإعلانات الصوتية تعمل محلياً عبر `pyttsx3` (`Windows SAPI5`) بدون إنترنت.
- **العربية والإنجليزية تلقائياً:** تتبع لغة الواجهة لغة النظام، مع بقاء اسم التطبيق بالإنجليزية.
- **واجهة مركّزة وبسيطة:** تعرض الشريحة الحالية فقط، وتظهر الأزرار بعد فتح الفحص.

## اختصارات لوحة المفاتيح
- **فتح فحص CT (`.dcm` أو `.zip`):** `Ctrl + O`
- **تشغيل / إيقاف مؤقت للشريحة الحالية:** `Space`
- **الصف السابق / التالي:** `Up Arrow` / `Down Arrow`
- **الشريحة السابقة / التالية:** `Page Up` / `Page Down`
- **إعادة تشغيل الصف الحالي:** `R`
- **أين أنا؟:** `W`
- **تنزيل الشريحة الحالية (`FLAC`):** `Ctrl + S`
- **إلغاء التنزيل:** `Escape`

*(على ويندوز، تعمل `R` و`W` و`Ctrl + O` و`Ctrl + S` حتى عندما تكون لوحة المفاتيح باللغة العربية.)*

## الحدود
- أرشيف **`ZIP`**: حتى **10,000 ملف** و**8 جيجابايت بعد فك الضغط**.
- ملف **`.dcm`** فردي: بدون حد للحجم.

## البناء لويندوز (GitHub Actions)
المستخدم العادي **لا يحتاج** تثبيت Python أو `pip` — شغّل فقط سير العمل **`Build Windows Desktop App`** من تبويب **Actions** على GitHub. يقوم السيرفر بتثبيت المكتبات، وتشغيل الاختبارات (`pytest`)، وبناء البرنامج، وإجراء اختبار دخان 30 ثانية (`scripts/smoke_test.py`)، ثم يرفع الملف التنفيذي الجاهز باسم **`CTScanSonifier-windows`**.

## التشغيل من المصدر (للمطورين فقط)
```bash
pip install -r requirements.txt
python main.py
```

الاختبارات:
```bash
python -m pytest tests
```

أمر البناء الكامل (مطابق لـ GitHub Actions):
```powershell
pyinstaller --noconfirm --windowed --name "CT Scan Sonifier" `
  --collect-all pydicom `
  --collect-all pylibjpeg `
  --collect-all libjpeg `
  --collect-all openjpeg `
  --collect-all sounddevice `
  --collect-all soundfile `
  --hidden-import pyttsx3.drivers `
  --hidden-import pyttsx3.drivers.sapi5 `
  --collect-submodules comtypes `
  --hidden-import pythoncom `
  --hidden-import pywintypes `
  main.py
```

## English

A Windows desktop app that helps visually impaired physicians and radiologists explore **CT scans** by sound, with full keyboard control and offline spoken announcements (`pyttsx3` / Windows SAPI5).

- **CT scans only:** Built on calibrated Hounsfield Units (`HU`). Non-CT files show a clear message and are skipped in `ZIP` archives.
- **Calibrated tissue mapping:** Detects anatomy (Lung, Brain, Abdomen, Bone) and merges neighbouring pixels of matching density so a typical `512 × 512` slice takes ~5 minutes to listen to, saved as compact **FLAC** (`48 kHz`, 16-bit mono, ~9 MB/slice).
- **Automatic Arabic/English:** Follows the Windows display language; the app name remains in English.
- **Keyboard shortcuts:** `Ctrl+O` (open), `Space` (play/pause), `Up/Down` (row), `Page Up/Down` (slice), `R` (replay row), `W` (where am I?), `Ctrl+S` (download FLAC), `Escape` (cancel download). On Windows, `R`, `W`, `Ctrl+O`, and `Ctrl+S` also work with the Arabic keyboard layout.
- **ZIP limits:** Up to **10,000 files** and **8 GB unpacked**; single `.dcm` files have no size limit.
- **Windows build:** Run **Actions → Build Windows Desktop App**. The workflow runs `pytest`, builds `CT Scan Sonifier.exe`, runs a 30-second smoke test (`scripts/smoke_test.py`), and uploads **`CTScanSonifier-windows`**.
