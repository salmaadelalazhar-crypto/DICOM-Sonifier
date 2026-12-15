# CT Scan Sonifier - Clinical Audio Assistant

A dedicated desktop application designed to assist visually impaired physicians and radiologists in exploring CT (Computed Tomography) scans through scientific tissue sonification and screen-reader accessibility.

**CT only:** the app accepts Computed Tomography scans only. MRI, X-ray, ultrasound, secondary captures and any other modality are refused. Inside a ZIP archive, only the CT images are extracted and shown; every non-CT file is ignored.

The app automatically extracts anatomical metadata (Lung, Brain, Abdomen, Bone) and maps tissue density via calibrated Hounsfield Units (HU) into harmonic acoustic signatures.

## Key Features
- **CT-Only Verification:** Every file is checked through its DICOM Modality (`CT`) and SOP Class UID (CT Image, Enhanced CT, Legacy Converted Enhanced CT) before it is opened.
- **Mixed ZIP Archives:** CT slices are extracted and sorted by scan position; non-CT images in the same archive are ignored and their count is announced.
- **Multi-frame CT:** Enhanced (multi-frame) CT files are supported, with per-frame Hounsfield calibration.
- **Zero Manual Configuration:** Acoustic profiles and tissue mappings are fully automated and medically calibrated.
- **100% Offline Local Speech:** Announcements run locally via `pyttsx3` (Windows SAPI5) without any external internet connection or cloud APIs.
- **High-Fidelity Audio:** Multi-harmonic additive synthesis and Hann window smoothing exported at 48 kHz / 24-bit WAV.
- **Adaptive Interface:** Automatically hides navigation buttons until a CT scan is loaded, and switches language based on the operating system (Arabic / English).

## Keyboard Shortcuts
- **Open CT Scan:** `Ctrl + O` (CT .dcm file or .zip containing CT slices)
- **Play / Pause:** `Space`
- **Previous / Next Row:** `Up Arrow` / `Down Arrow`
- **Previous / Next Point:** `Left Arrow` / `Right Arrow`
- **Replay Current Row:** `R`
- **Where Am I? (Current Status):** `W`
- **Previous / Next Slice:** `Page Up` / `Page Down`
- **Export Audio (WAV):** `Ctrl + S`
- **Cancel Export:** `Escape`

## Installation & Running Locally
```bash
pip install -r requirements.txt
python main.py
```
