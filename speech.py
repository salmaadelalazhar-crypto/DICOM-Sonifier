"""Local Offline Spoken Announcements for Medical Ultrasound/CT/MRI Sonifier.

Strictly offline text-to-speech using local operating system voices (pyttsx3).
No network calls, zero external dependencies, 100% HIPAA/clinical privacy.

All speech runs on ONE background thread, so the Tkinter UI never freezes.
A new announcement immediately interrupts the previous one so rapid keyboard
navigation always announces the latest anatomical location/slice/value.
"""
import queue
import threading


class Speaker:
    def __init__(self, lang="ar", on_error=None, on_notice=None, rate=190):
        """Pure local offline speech synthesizer."""
        self.lang = lang
        self.on_error = on_error
        self.on_notice = on_notice
        self.rate = rate
        self.q = queue.Queue()
        self.voice_id = None
        self.failures = 0
        self.disabled = False
        threading.Thread(target=self._worker, daemon=True).start()

    def say(self, text, on_done=None):
        """Queue text to be spoken offline.
        
        on_done runs on the speech thread when finished or skipped.
        """
        if not text:
            if on_done:
                on_done()
            return
        self.q.put((text, on_done))

    # ----- Speech background thread -----
    def _worker(self):
        self._prepare_com()
        while True:
            items = [self.q.get()]
            # Skip older pending announcements so screen readers hear the current point
            while True:
                try:
                    items.append(self.q.get_nowait())
                except queue.Empty:
                    break
            for _, cb in items[:-1]:
                self._call(cb)
            text, cb = items[-1]
            self._speak(text)
            self._call(cb)

    @staticmethod
    def _call(cb):
        if cb:
            try:
                cb()
            except Exception:
                pass

    def _speak(self, text):
        if self.disabled or not text:
            return
        try:
            self._windows_say(text)
            self.failures = 0
        except Exception as e:
            self.failures += 1
            if self.failures >= 3:
                self.disabled = True
            if self.on_error:
                self._call(lambda: self.on_error(e))

    @staticmethod
    def _prepare_com():
        """Initialize Windows COM apartment for safe multi-threaded TTS."""
        try:
            import comtypes
            comtypes.CoInitialize()
        except Exception:
            try:
                import pythoncom
                pythoncom.CoInitialize()
            except Exception:
                pass

    def _pick_voice(self, eng):
        """Auto-detect matching local Arabic or English OS voice."""
        try:
            voices = eng.getProperty("voices") or []
        except Exception:
            return ""

        # Priority search for matching language
        for v in voices:
            info = f"{getattr(v, 'name', '')} {getattr(v, 'languages', '')} {getattr(v, 'id', '')}".lower()
            if self.lang == "ar":
                if any(k in info for k in ("arab", "ar-", "ar_", "naayf", "hoda", "salma", "maged")):
                    return v.id
            else:
                if any(k in info for k in ("english", "en-", "en_", "zira", "david", "mark", "george")):
                    return v.id

        # Fallback to default voice if preferred language voice not explicitly named
        return voices[0].id if voices else ""

    def _windows_say(self, text):
        """Execute local synthesis synchronously on the background speech thread."""
        import pyttsx3
        eng = pyttsx3.init()
        if self.voice_id is None:
            self.voice_id = self._pick_voice(eng)
        if self.voice_id:
            try:
                eng.setProperty("voice", self.voice_id)
            except Exception:
                pass
        try:
            eng.setProperty("rate", self.rate)
        except Exception:
            pass
        eng.say(text)
        eng.runAndWait()
        eng.stop()
        del eng
