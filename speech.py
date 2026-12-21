"""Local Offline Spoken Announcements for CT Scan Sonifier.

Pure local offline speech via pyttsx3 and system SAPI5 voices.
External network calls and online TTS libraries (like gTTS) are forbidden.
All speech runs on a dedicated background thread so the UI never freezes.
A newer announcement clears out pending older ones so navigating fast
always reads the current slice and row.
"""
import queue
import threading


class Speaker:
    def __init__(self, lang="ar", on_error=None, on_notice=None, rate=170):
        self.lang = "ar" if lang and lang.startswith("ar") else "en"
        self.on_error = on_error
        self.on_notice = on_notice
        self.rate = rate
        self.q = queue.Queue()
        self.voice_id = None
        self.failures = 0
        self.disabled = False
        self._voice_searched = False
        threading.Thread(target=self._worker, daemon=True).start()

    def stop(self):
        """Clear all pending announcements from the queue."""
        while True:
            try:
                self.q.get_nowait()
            except queue.Empty:
                break

    def say(self, text, on_done=None):
        """Queue text to be spoken offline.

        on_done is called on the speech thread when speech completes or is replaced.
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
            err = e
            self.failures += 1
            if self.failures >= 3:
                self.disabled = True
            if self.on_error:
                self._call(lambda err=err: self.on_error(err))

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
        if self._voice_searched:
            return self.voice_id
        self._voice_searched = True
        try:
            voices = eng.getProperty("voices") or []
        except Exception:
            voices = []

        wanted = "arabic" if self.lang == "ar" else "english"
        fallback = None
        for v in voices:
            name = (getattr(v, "name", "") or "").lower()
            vid = getattr(v, "id", "") or ""
            langs = [str(x).lower() for x in getattr(v, "languages", []) or []]
            if wanted in name or any(wanted in x or x.lstrip("\x05").startswith(self.lang) for x in langs):
                self.voice_id = vid
                return vid
            if fallback is None and vid:
                fallback = vid
        self.voice_id = fallback
        if self.lang == "ar" and self.on_notice:
            msg = "No Arabic voice installed"
            try:
                from i18n import t
                msg = t("no_arabic_voice")
            except Exception:
                pass
            self._call(lambda: self.on_notice(msg))
        return self.voice_id

    def _windows_say(self, text):
        """Speak text locally through pyttsx3."""
        import pyttsx3
        eng = pyttsx3.init()
        vid = self._pick_voice(eng)
        if vid:
            try:
                eng.setProperty("voice", vid)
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
