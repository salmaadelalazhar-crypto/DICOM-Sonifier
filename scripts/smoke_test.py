"""Run the built exe for 30 seconds; pass if it is still alive (did not crash/close)."""
import subprocess
import sys
import time

DEFAULT_EXE = r"dist\CT Scan Sonifier\CT Scan Sonifier.exe"
DURATION_SECONDS = 30

exe = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_EXE
proc = subprocess.Popen([exe])

for _ in range(DURATION_SECONDS):
    time.sleep(1)
    if proc.poll() is not None:
        print(f"FAIL: app exited early with code {proc.returncode}")
        sys.exit(1)

print(f"PASS: app ran for {DURATION_SECONDS} seconds without closing")
proc.kill()
proc.wait()
sys.exit(0)
