# DICOM Sonifier - Clinical Audio Assistant

A dedicated desktop application designed to assist visually impaired physicians and radiologists in exploring DICOM scans (CT, MRI, X-ray) through scientific tissue sonification and screen-reader accessibility.

The app automatically extracts anatomical metadata (Lung, Brain, Abdomen, Bone) and maps tissue density via calibrated Hounsfield Units (HU) into harmonic acoustic signatures.

## Key Features
- **Zero Manual Configuration:** Acoustic profiles and tissue mappings are fully automated and medically calibrated.
- **100% Offline Local Speech:** Announcements run locally via `pyttsx3` (Windows SAPI5) without any external internet connection or cloud APIs.
- **High-Fidelity Audio:** Multi-harmonic additive synthesis and Hann window smoothing exported at 48 kHz / 24-bit WAV.
- **Adaptive Interface:** Automatically hides navigation buttons until a scan is loaded, and switches language based on the operating system (Arabic / English).

## Keyboard Shortcuts
- **Open Scan:** `Ctrl + O` (.dcm or .zip containing slices)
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
