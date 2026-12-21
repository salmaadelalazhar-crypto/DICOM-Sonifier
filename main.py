# -*- coding: utf-8 -*-
"""CT Scan Sonifier - Accessible Desktop App for Physicians (CT scans only).

Keyboard-driven, row-by-row scientific acoustic inspection.
Zero manual audio parameters; sound resonance is strictly fixed by anatomy
and calibrated tissue Hounsfield Units (HU).

The window shows the current slice only: listen to it row by row or download
it as one FLAC file.
"""
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np

import i18n
from i18n import t
import keys
import sonify
from speech import Speaker


class App:
    def __init__(self, root):
        self.root = root
        root.title(t("app_title"))
        root.geometry("900x600")
        root.minsize(760, 500)

        self.vol = None
        self.meta = {}
        self.anatomy = "UNKNOWN"
        self.modality = "CT"
        self.slice = 0
        self.row = 0

        self.playing = False
        self.play_id = 0
        self.nav_id = 0
        self.sd = None
        self.loading = False
        self.export_cancel = None
        self.audio_lock = threading.Lock()

        # Thread-safe UI update queue
        self.ui_q = queue.Queue()

        self.speaker = Speaker(
            i18n.CURRENT_LANG,
            on_error=lambda e: self.post(self.status.set, str(e)),
            on_notice=lambda e: self.post(self.status.set, str(e)),
        )

        rtl = i18n.CURRENT_LANG == "ar"
        anchor = "e" if rtl else "w"
        side = "right" if rtl else "left"

        # Main Status Label
        self.status = tk.StringVar(value=t("status_idle"))
        self.status_label = tk.Label(
            root,
            textvariable=self.status,
            font=("Segoe UI", 13, "bold"),
            wraplength=860,
            justify=side,
            anchor=anchor,
            pady=8,
        )
        self.status_label.pack(fill="x", padx=14, pady=(12, 6))

        # Open File Button (Always visible)
        self.top_frame = ttk.Frame(root)
        self.top_frame.pack(fill="x", padx=14, pady=4)
        self.open_btn = ttk.Button(self.top_frame, text=t("open_button"), command=self.open_file)
        self.open_btn.pack(fill="x", ipady=4)

        # Current slice section (hidden until a study is loaded), full width.
        self.nav_frame = ttk.LabelFrame(root, text=t("section_slice"), padding=8)
        self._build_slice_controls(self.nav_frame)

        # Help & shortcuts guide (Always visible at bottom)
        self.help_frame = ttk.LabelFrame(root, text=t("app_title"))
        self.help_frame.pack(fill="x", padx=14, pady=(10, 8), side="bottom")
        help_text = (
            "• مسافة (Space): تشغيل / إيقاف الشريحة الحالية\n"
            "• سهم لأعلى: الصف السابق | سهم لأسفل: الصف التالي\n"
            "• حرف R: إعادة الصف الحالي | حرف W: أين أنا؟\n"
            "• Page Up: الشريحة السابقة | Page Down: الشريحة التالية\n"
            "• Ctrl+O: فتح فحص | Ctrl+S: تنزيل الشريحة | Esc: إلغاء التنزيل"
            if rtl
            else "• Space: Play / Pause Current Slice\n"
            "• Up Arrow: Previous Row | Down Arrow: Next Row\n"
            "• Key R: Replay Row | Key W: Where Am I?\n"
            "• Page Up: Previous Slice | Page Down: Next Slice\n"
            "• Ctrl+O: Open | Ctrl+S: Download Slice | Esc: Cancel Download"
        )
        ttk.Label(self.help_frame, text=help_text, justify=side, anchor=anchor,
                  font=("Segoe UI", 10), padding=8).pack(fill="x")

        # Buttons are activated by Enter. Space is reserved exclusively for play/pause.
        root.unbind_class("TButton", "<Key-space>")
        for seq in ("<Return>", "<KP_Enter>"):
            root.bind_class("TButton", seq, self._press_button)

        root.bind("<KeyPress>", self.on_key)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(30, self._pump)

        # Spoken welcome announcement on launch
        self.root.after(400, lambda: self.speaker.say(t("welcome_speech")))

        if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):
            self.load(sys.argv[1])

    def _build_slice_controls(self, parent):
        controls = [
            ("btn_play", self.toggle_play),
            ("btn_prev_row", lambda: self.move_row(-1)),
            ("btn_next_row", lambda: self.move_row(1)),
            ("btn_replay_row", self.play_row_once),
            ("btn_prev_slice", lambda: self.change_slice(-1)),
            ("btn_next_slice", lambda: self.change_slice(1)),
            ("btn_where_am_i", self.announce_where),
            ("export_button", self.export),
        ]
        for key, cmd in controls:
            ttk.Button(parent, text=t(key), command=cmd).pack(fill="x", pady=2)

    # ---------- keyboard handling ----------
    def _press_button(self, event):
        try:
            self.root.tk.call("ttk::button::activate", str(event.widget))
        except tk.TclError:
            event.widget.invoke()
        return "break"

    def on_key(self, event):
        ctrl = bool(event.state & 0x0004)
        action = keys.action_for(event.keysym, event.char, ctrl=ctrl,
                                 keycode=getattr(event, "keycode", None))
        handler = {
            "open": self.open_file,
            "export": self.export,
            "play": self.toggle_play,
            "row_prev": lambda: self.move_row(-1),
            "row_next": lambda: self.move_row(1),
            "slice_prev": lambda: self.change_slice(-1),
            "slice_next": lambda: self.change_slice(1),
            "cancel": self.cancel,
            "replay": self.play_row_once,
            "where": self.announce_where,
        }.get(action)
        if handler is None:
            return None
        handler()
        return "break"

    # ---------- thread-safe UI updates ----------
    def post(self, fn, *args):
        self.ui_q.put((fn, args))

    def _pump(self):
        try:
            while True:
                fn, args = self.ui_q.get_nowait()
                try:
                    fn(*args)
                except Exception as e:
                    self.status.set(str(e))
        except queue.Empty:
            pass
        try:
            self.root.after(30, self._pump)
        except tk.TclError:
            pass

    # ---------- file loading ----------
    def open_file(self):
        if self.loading or self.export_cancel is not None:
            return
        path = filedialog.askopenfilename(
            filetypes=[
                ("CT DICOM & ZIP", "*.dcm *.dicom *.zip"),
                ("CT DICOM Files", "*.dcm *.dicom"),
                ("ZIP Archives", "*.zip"),
                ("All Files", "*.*"),
            ]
        )
        if path:
            self.load(path)

    def load(self, path):
        self.stop(update=False)
        self.loading = True
        self.status.set(t("loading_start"))
        self.speaker.say(t("loading_start"))
        threading.Thread(target=self._load_worker, args=(path,), daemon=True).start()

    def _load_worker(self, path):
        last_pct = [-1]

        def progress(done, total):
            if total <= 0:
                return
            pct = int(done * 100 // total)
            if pct // 20 != last_pct[0]:
                last_pct[0] = pct // 20
                self.post(self.status.set, t("loading_progress", current=done, total=total))

        try:
            vol, skipped, meta = sonify.load_file(path, progress)
            self.post(self._loaded, path, vol, skipped, meta)
        except sonify.LoadError as e:
            self.post(self._load_failed, t(e.key, **e.params))
        except Exception as e:
            self.post(self._load_failed, str(e))

    def _ready_text(self):
        return t(
            "status_ready",
            slice=self.slice + 1,
            total_slices=self.vol.shape[0],
            row=self.row + 1,
            total_rows=self.vol.shape[1],
            anatomy=t(f"anatomy_{self.anatomy.lower()}"),
            modality=self.modality,
        )

    def _loaded(self, path, vol, skipped, meta):
        self.loading = False
        self.vol = vol
        self.meta = meta
        self.anatomy = meta.get("anatomy", "UNKNOWN")
        self.modality = meta.get("modality", "CT")
        self.slice = vol.shape[0] // 2 if vol.shape[0] > 1 else 0
        self.row = 0

        if not self.nav_frame.winfo_ismapped():
            self.nav_frame.pack(fill="both", expand=True, padx=14, pady=6)

        msg = self._ready_text()
        self.status.set(msg)
        self.speaker.say(msg)

    def _load_failed(self, msg):
        self.loading = False
        if self.vol is None:
            self.status.set(t("status_idle"))
        else:
            self.status.set(self._ready_text())
        self.speaker.say(msg)
        messagebox.showerror(t("error_title"), msg)

    # ---------- Navigation ----------
    def move_row(self, d):
        if self.vol is None:
            return
        new_row = int(np.clip(self.row + d, 0, self.vol.shape[1] - 1))
        if new_row == self.row:
            return
        self.row = new_row
        was = self.playing
        self.stop(update=False)
        self.nav_id += 1
        self.status.set(self._playing_text() if was else self._ready_text())
        if was:
            self.start()
        else:
            self.play_row_once()

    def change_slice(self, d):
        if self.vol is None:
            return
        new_slice = int(np.clip(self.slice + d, 0, self.vol.shape[0] - 1))
        if new_slice == self.slice:
            return
        self.slice = new_slice
        was = self.playing
        self.stop(update=False)
        self.nav_id += 1
        my_nav = self.nav_id

        spoken = t(
            "slice_changed_speech",
            slice=self.slice + 1,
            total_slices=self.vol.shape[0],
            row=self.row + 1,
            total_rows=self.vol.shape[1],
        )
        self.status.set(self._ready_text())

        def resume():
            # Ignore if the user moved, paused or played again meanwhile.
            if my_nav != self.nav_id or self.vol is None or self.playing:
                return
            if was:
                self.start()
            else:
                self.play_row_once()

        self.speaker.say(spoken, on_done=lambda: self.post(resume))

    def announce_where(self):
        """Announce slice, row, main tissue of the row and anatomy (Key W)."""
        if self.vol is None:
            return
        tissue = t(sonify.dominant_tissue(self.vol[self.slice, self.row]))
        text = t(
            "where_speech",
            slice=self.slice + 1,
            total_slices=self.vol.shape[0],
            row=self.row + 1,
            total_rows=self.vol.shape[1],
            tissue=tissue,
            anatomy=t(f"anatomy_{self.anatomy.lower()}"),
        )
        self.status.set(text)
        self.speaker.say(text)

    # ---------- Audio Engine ----------
    def audio_mod(self):
        if self.sd is None:
            try:
                import sounddevice as sd
                self.sd = sd
            except Exception as e:
                self.status.set(str(e))
                return None
        return self.sd

    def play_row_once(self):
        if self.vol is None:
            return
        sd = self.audio_mod()
        if sd is None:
            return
        try:
            audio = sonify.row_to_audio(self.vol[self.slice, self.row], anatomy=self.anatomy)
            with self.audio_lock:
                sd.stop()
                sd.play(audio, sonify.SAMPLE_RATE)
        except Exception as e:
            self.status.set(str(e))

    def toggle_play(self):
        """Space: play / pause the current slice."""
        if self.vol is None:
            return
        self.nav_id += 1
        if self.playing:
            self.stop()
            return
        self.stop(update=False)
        if self.row == self.vol.shape[1] - 1:
            self.row = 0  # finished the slice before: start again from the top
        self.start()

    def start(self):
        sd = self.audio_mod()
        if sd is None:
            return
        self.playing = True
        self.play_id += 1
        my_id = self.play_id
        threading.Thread(target=self._loop, args=(my_id,), daemon=True).start()

    def _playing_text(self):
        return t("status_playing", row=self.row + 1, total_rows=self.vol.shape[1],
                 slice=self.slice + 1, total_slices=self.vol.shape[0])

    def _alive(self, my_id):
        return self.playing and my_id == self.play_id

    def _show_if_alive(self, my_id, text):
        # A queued "listening" update must not overwrite "paused" after Space.
        if self._alive(my_id):
            self.status.set(text)

    def _loop(self, my_id):
        sd = self.sd
        vol = self.vol
        while self._alive(my_id):
            self.post(self._show_if_alive, my_id, self._playing_text())
            try:
                audio = sonify.row_to_audio(vol[self.slice, self.row], anatomy=self.anatomy)
                with self.audio_lock:
                    # A newer play/stop happened while the row was being built.
                    if not self._alive(my_id):
                        return
                    sd.play(audio, sonify.SAMPLE_RATE)
                sd.wait()
            except Exception as e:
                self.post(self.status.set, str(e))
                self.playing = False
                return

            if not self._alive(my_id):
                return

            if self.row < vol.shape[1] - 1:
                self.row += 1
                continue

            # End of slice: stop here.
            self.playing = False
            self.post(lambda: self.status.set(self._ready_text()))
            return

    def stop(self, update=True):
        with self.audio_lock:
            self.playing = False
            self.play_id += 1
            if self.sd is not None:
                try:
                    self.sd.stop()
                except Exception:
                    pass
        if update and self.vol is not None:
            self.status.set(t("status_paused", row=self.row + 1, total_rows=self.vol.shape[1]))

    # ---------- Download FLAC Audio ----------
    def _ask_flac_path(self, title_key, suggested):
        path = filedialog.asksaveasfilename(
            title=t(title_key),
            initialfile=suggested,
            defaultextension=".flac",
            filetypes=[(t("export_filter"), "*.flac")],
        )
        if path and not path.lower().endswith(".flac"):
            path += ".flac"
        return path

    def export(self):
        """Ctrl+S: download the current slice."""
        if self.vol is None or self.export_cancel is not None or self.loading:
            return
        path = self._ask_flac_path("export_title", f"slice_{self.slice + 1:04d}.flac")
        if not path:
            return
        if self.playing:
            self.stop()
        image = self.vol[self.slice]
        rows = image.shape[0]

        def run(progress, cancel):
            return sonify.export_slice_flac(path, image, anatomy=self.anatomy,
                                            progress=progress, cancel=cancel)

        self._run_export(path, run, "export_progress", rows)

    def _run_export(self, path, run, progress_key, total):
        cancel = threading.Event()
        self.export_cancel = cancel
        first = t(progress_key, current=0, total=total)
        self.status.set(first)
        self.speaker.say(first)
        last_pct = [0]

        def progress(done, total):
            if total <= 0:
                return
            pct = int(done * 100 // total)
            if pct // 25 > last_pct[0] // 25 and pct < 100:
                self.speaker.say(t(progress_key, current=done, total=total))
            last_pct[0] = pct
            self.post(self.status.set, t(progress_key, current=done, total=total))

        def worker():
            try:
                ok = run(progress, cancel)
                self.post(self._export_done, path, ok, None)
            except Exception as e:
                self.post(self._export_done, path, False, e)

        threading.Thread(target=worker, name="flac-export", daemon=True).start()

    def _export_done(self, path, ok, error):
        self.export_cancel = None
        if error is not None:
            msg = t("export_failed", error=str(error))
            self.status.set(msg)
            self.speaker.say(msg)
            messagebox.showerror(t("error_title"), msg)
            return
        msg = t("export_success", path=os.path.basename(path)) if ok else t("export_canceled")
        self.status.set(msg)
        self.speaker.say(msg)

    def cancel(self):
        if self.export_cancel is not None:
            self.export_cancel.set()

    def close(self):
        self.cancel()
        self.stop(update=False)
        for th in threading.enumerate():
            if th.name == "flac-export":
                th.join(timeout=2.0)  # let a cancelled export delete its .part file
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
