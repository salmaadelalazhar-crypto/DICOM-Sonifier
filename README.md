# CT Scan Sonifier

A desktop app that helps visually impaired physicians and radiologists explore **CT scans** by sound, with full keyboard control and spoken announcements.

The app accepts **CT scans only**. Its sounds are built on calibrated Hounsfield Units (HU), which only CT provides. If a DICOM file is MRI, X-ray, ultrasound or any other type, or has no modality tag, the app shows a clear message in Arabic or English and does not open it. In a ZIP archive, non-CT slices are skipped; if no CT slice is left, the same message is shown.

The anatomy (Lung, Brain, Abdomen, Bone) is detected from the DICOM tags, and each tissue density (air, lung, fat, fluid, soft tissue, spongy bone, dense bone) has a fixed, reproducible tone.

## Key features
- **No manual sound settings:** sound profiles and tissue mapping are fixed and calibrated.
- **Shorter listening time:** neighbouring pixels of the same tissue and density are merged into one tone, while every tissue boundary and small dense spot (such as a calcification) keeps its own tone. A typical 512 x 512 slice lasts about 5 minutes instead of about an hour.
- **Small files:** slices are saved as FLAC, 48 kHz, 16-bit mono (about 9 MB for a typical 512 x 512 slice).
- **Offline speech:** announcements run locally via `pyttsx3` (Windows SAPI5), with no internet connection.
- **Arabic and English:** the interface follows the system language. The app name stays in English.
- **One section only:** the screen shows the current slice; the buttons appear after a scan is opened.

## Keyboard shortcuts
- **Open CT scan:** `Ctrl + O` (.dcm, or .zip containing slices)
- **Play / pause current slice:** `Space`
- **Previous / next row:** `Up Arrow` / `Down Arrow`
- **Previous / next slice:** `Page Up` / `Page Down`
- **Replay current row:** `R`
- **Where am I?:** `W`
- **Download current slice (FLAC):** `Ctrl + S`
- **Cancel download:** `Escape`

On Windows, R, W, Ctrl + O and Ctrl + S also work when the keyboard is set to Arabic, because the app reads the physical key.

## Limits
- A ZIP archive can hold up to **10,000 files** and **8 GB after unpacking**. A larger archive shows a message in Arabic or English with these limits.
- A single .dcm file has no size limit.

## Installation and running
```bash
pip install -r requirements.txt
python main.py
```

## Tests
```bash
python -m pytest tests
```

## Building the Windows app
`requirements.txt` includes PyInstaller for the GitHub Actions build. Use `--name "CT Scan Sonifier"` in the build command, and collect the compressed-DICOM decoders and the speech engine, for example:
```bash
pyinstaller --noconfirm --windowed --name "CT Scan Sonifier" \
  --collect-all pylibjpeg --collect-all libjpeg --collect-all openjpeg \
  --hidden-import pyttsx3.drivers.sapi5 main.py
```
