"""Try the local spoken voice: python try_voice.py
Tests the offline Windows built-in voice (pyttsx3 / SAPI5) in Arabic and English,
and prints the result. 100% offline with zero internet dependency."""
import threading
import time

from speech import Speaker

TESTS = [
    ("ar", "مرحبًا، هذا اختبار الصوت المحلي. الشريحة 1 من 10. الصف 5 من 64."),
    ("en", "Hello, this is a local voice test. Slice 1 of 10. Row 5 of 64."),
]


def run():
    for lang, text in TESTS:
        done = threading.Event()
        problems = []
        sp = Speaker(lang=lang, on_error=problems.append, on_notice=problems.append)
        t0 = time.time()
        sp.say(text, on_done=done.set)
        done.wait(15)
        result = "OK (Offline pyttsx3)" if not problems else f"FAILED: {problems[0]}"
        print(f"[{lang}]: {result} ({time.time() - t0:.2f}s)")


if __name__ == "__main__":
    print("Testing offline local speech (pyttsx3 / SAPI5)...")
    run()
