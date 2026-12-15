# -*- coding: utf-8 -*-
"""CT Scan Sonifier - Accessible Desktop App for Physicians.

Accepts Computed Tomography (CT) scans only: single CT DICOM files,
multi-frame (Enhanced) CT files, or ZIP archives from which only the CT
images are extracted; every other modality is refused or ignored.

Keyboard-driven, row-by-row scientific acoustic inspection.
Zero manual audio parameters; sound resonance is strictly fixed by anatomy
and calibrated tissue Hounsfield Units (HU).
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
import sonify
from speech import Speaker


class App:
    def __init__(self, root):
        self.root = root
        root.title(t("app_title"))
        root.geometry("680x580")
        root.minsize(580, 480)

        self.vol = None
        self.meta = {}
        self.anatomy = "UNKNOWN"
        self.modality = "CT"
        self.slice = 0
        self.row = 0
        self.col = 0

        self.playing = False
        self.play_id = 0
        self.nav_id = 0
        self.sd = None
        self.loading = False
        self.export_cancel = None

        # Thread-safe UI update queue
        self.ui_q = queue.Queue()

        self.speaker = Speaker(
            i18n.CURRENT_LANG,
            on_error=lambda e: self.post(self.status.set, str(e)),
            on_notice=lambda e: self.post(self.status.set, str(e)),
        )

        anchor = "e" if i18n.CURRENT_LANG == "ar" else "w"
        side = "right" if i18n.CURRENT_LANG == "ar" else "left"

        # Main Status Label
        self.status = tk.StringVar(value=t("status_idle"))
        self.status_label = tk.Label(
            root,
            textvariable=self.status,
            font=("Segoe UI", 13, "bold"),
            wraplength=640,
            justify=side,
            anchor=anchor,
            pady=8,
        )
        self.status_label.pack(fill="x", padx=14, pady=(12, 6))

        # Open File Button (Always visible)
        self.top_frame = ttk.Frame(root)
        self.top_frame.pack(fill="x", padx=14, pady=4)
        self.open_btn = ttk.Button(
            self.top_frame,
            text=t("open_button"),
            command=self.open_file,
        )
        self.open_btn.pack(fill="x", ipady=4)

        # Navigation and playback frame (Hidden until a CT scan is loaded)
        self.nav_frame = ttk.Frame(root)
        self._build_nav_controls(self.nav_frame)

        # Help & shortcuts guide (Always visible at bottom)
        self.help_frame = ttk.LabelFrame(root, text=t("app_title"))
        self.help_frame.pack(fill="x", padx=14, pady=(10, 8), side="bottom")

        help_text = (
            "• مسافة (Space): تشغيل / إيقاف مؤقت\n"
            "• سهم لأعلى: الصف السابق | سهم لأسفل: الصف التالي\n"
            "• السهم الأيسر: النقطة السابقة | السهم الأيمن: النقطة التالية\n"
            "• حرف R: إعادة الصف الحالي | حرف W: أين أنا؟ (فحص النسيج)\n"
            "• Page Up: الشريحة السابقة | Page Down: الشريحة التالية\n"
            "• Ctrl+O: فتح أشعة مقطعية جديدة | Ctrl+S: تصدير WAV"
            if i18n.CURRENT_LANG == "ar"
            else "• Space: Play / Pause\n"
            "• Up Arrow: Previous Row | Down Arrow: Next Row\n"
            "• Left Arrow: Previous Point | Right Arrow: Next Point\n"
            "• Key R: Replay Row | Key W: Where Am I? (Tissue Info)\n"
            "• Page Up: Previous Slice | Page Down: Next Slice\n"
            "• Ctrl+O: Open CT Scan | Ctrl+S: Export WAV"
        )
        ttk.Label(
            self.help_frame,
            text=help_text,
            justify=side,
            anchor=anchor,
            font=("Segoe UI", 10),
            padding=8,
        ).pack(fill="x")

        # Configure keyboard accessibility:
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

    def _build_nav_controls(self, parent):
        """Construct navigation and playback buttons (State-aware, shown after load)."""
        controls = [
            ("btn_play", self.toggle_play),
            ("btn_prev_row", lambda: self.move_row(-1)),
            ("btn_next_row", lambda: self.move_row(1)),
            ("btn_replay_row", self.play_row_once),
            ("btn_prev_point", lambda: self.move_point(-1)),
            ("btn_next_point", lambda: self.move_point(1)),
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
        ks = (event.keysym or "").lower()

        # Direct explicit arrow and key matching for guaranteed responsiveness
        if ctrl and ks in ("o",):
            self.open_file()
            return "break"
        if ctrl and ks in ("s",):
            self.export()
            return "break"
        if ks in ("space",):
            self.toggle_play()
            return "break"
        if ks in ("up", "kp_up"):
            self.move_row(-1)
            return "break"
        if ks in ("down", "kp_down"):
            self.move_row(1)
            return "break"
        if ks in ("left", "kp_left"):
            self.move_point(-1)
            return "break"
        if ks in ("right", "kp_right"):
            self.move_point(1)
            return "break"
        if ks in ("prior", "kp_prior", "page_up"):
            self.change_slice(-1)
            return "break"
        if ks in ("next", "kp_next", "page_down"):
            self.change_slice(1)
            return "break"
        if ks in ("escape",):
            self.cancel()
            return "break"

        # Letters R and W (case-insensitive)
        char = (event.char or "").lower()
        if char == "r" or ks == "r":
            self.play_row_once()
            return "break"
        if char == "w" or ks == "w":
            self.announce_where()
            return "break"

        return None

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
            title=t("open_title"),
            filetypes=[
                (t("filetype_ct_all"), "*.dcm *.dicom *.zip"),
                (t("filetype_ct_dicom"), "*.dcm *.dicom"),
                (t("filetype_zip"), "*.zip"),
                (t("filetype_any"), "*.*"),
            ],
        )
        if path:
            self.load(path)

    def load(self, path):
        self.stop(update=False)
        self.loading = True
        self.status.set(t("loading_progress", current=1, total=1))
        self.speaker.say(t("loading_progress", current=1, total=1))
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
            self.post(self._load_failed, t(e.key))
        except Exception as e:
            self.post(self._load_failed, str(e))

    def _loaded(self, path, vol, skipped, meta):
        self.loading = False
        self.vol = vol
        self.meta = meta
        self.anatomy = meta.get("anatomy", "UNKNOWN")
        self.modality = "CT"

        # Initial slice and coordinates
        self.slice = vol.shape[0] // 2 if vol.shape[0] > 1 else 0
        self.row = 0
        self.col = vol.shape[2] // 2 if vol.ndim > 2 else 0

        # Reveal navigation controls now that a CT scan is loaded
        if not self.nav_frame.winfo_ismapped():
            self.nav_frame.pack(fill="x", padx=14, pady=6)

        anatomy_name = t(f"anatomy_{self.anatomy.lower()}")
        msg = t(
            "status_ready",
            slice=self.slice + 1,
            total_slices=vol.shape[0],
            row=self.row + 1,
            total_rows=vol.shape[1],
            anatomy=anatomy_name,
            modality=self.modality,
        )
        # Tell the physician when non-CT images inside a ZIP were ignored
        ignored = int(meta.get("skipped_non_ct", 0) or 0)
        if ignored > 0:
            msg = f"{msg} {t('skipped_non_ct', count=ignored)}"
        self.status.set(msg)
        self.speaker.say(msg)

    def _load_failed(self, msg):
        self.loading = False
        if self.vol is None:
            self.status.set(t("status_idle"))
        self.speaker.say(msg)
        messagebox.showerror(t("error_title"), msg)

    # ---------- Navigation and Tissue Inspection ----------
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
        my_nav = self.nav_id

        anatomy_name = t(f"anatomy_{self.anatomy.lower()}")
        self.status.set(
            t(
                "status_playing" if was else "status_ready",
                slice=self.slice + 1,
                total_slices=self.vol.shape[0],
                row=self.row + 1,
                total_rows=self.vol.shape[1],
                anatomy=anatomy_name,
                modality=self.modality,
            )
        )

        def resume():
            if my_nav != self.nav_id or self.vol is None:
                return
            if was:
                self.start()
            else:
                self.play_row_once()

        resume()

    def move_point(self, d):
        """Move column inspection point (Left/Right Arrows) and announce tissue."""
        if self.vol is None or self.vol.ndim < 3:
            return
        total_cols = self.vol.shape[2]
        self.col = int(np.clip(self.col + d, 0, total_cols - 1))

        hu = float(self.vol[self.slice, self.row, self.col])
        tissue_key = sonify.classify_tissue(hu)
        tissue_text = t(tissue_key)

        msg = t("point_speech", col=self.col + 1, tissue=tissue_text, hu=int(round(hu)))
        self.status.set(
            f"{t('anatomy_' + self.anatomy.lower())} | "
            f"Row {self.row + 1}/{self.vol.shape[1]}, Col {self.col + 1}/{total_cols}: {tissue_text} ({int(round(hu))} HU)"
        )
        self.speaker.say(msg)

    def change_slice(self, d):
        if self.vol is None:
            return
        new_slice = int(np.clip(self.slice + d, 0, self.vol.shape[0] - 1))
        if new_slice == self.slice:
            return
        self.slice = new_slice
        was = self.playing
        self.stop(update=False)

        spoken = t(
            "slice_changed_speech",
            slice=self.slice + 1,
            total_slices=self.vol.shape[0],
            row=self.row + 1,
            total_rows=self.vol.shape[1],
        )
        anatomy_name = t(f"anatomy_{self.anatomy.lower()}")
        self.status.set(
            t(
                "status_ready",
                slice=self.slice + 1,
                total_slices=self.vol.shape[0],
                row=self.row + 1,
                total_rows=self.vol.shape[1],
                anatomy=anatomy_name,
                modality=self.modality,
            )
        )
        self.speaker.say(spoken, on_done=lambda: self.post(self.start if was else self.play_row_once))

    def announce_where(self):
        """Announce exact location, calibrated CT tissue density and anatomical region (Key W)."""
        if self.vol is None:
            return
        total_slices = self.vol.shape[0]
        total_rows = self.vol.shape[1]
        total_cols = self.vol.shape[2] if self.vol.ndim > 2 else 1
        safe_col = min(self.col, total_cols - 1)

        hu = float(self.vol[self.slice, self.row, safe_col])
        tissue_key = sonify.classify_tissue(hu)
        tissue_text = t(tissue_key)
        anatomy_name = t(f"anatomy_{self.anatomy.lower()}")

        text = t(
            "where_speech",
            slice=self.slice + 1,
            total_slices=total_slices,
            row=self.row + 1,
            total_rows=total_rows,
            col=safe_col + 1,
            total_cols=total_cols,
            tissue=tissue_text,
            hu=int(round(hu)),
            anatomy=anatomy_name,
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
            sd.stop()
            audio = sonify.row_to_audio(self.vol[self.slice, self.row], anatomy=self.anatomy)
            sd.play(audio, sonify.SAMPLE_RATE)
        except Exception as e:
            self.status.set(str(e))

    def toggle_play(self):
        if self.vol is None:
            return
        self.nav_id += 1
        if self.playing:
            self.stop()
        else:
            self.start()

    def start(self):
        sd = self.audio_mod()
        if sd is None:
            return
        self.playing = True
        self.play_id += 1
        my_id = self.play_id
        threading.Thread(target=self._loop, args=(my_id,), daemon=True).start()

    def _loop(self, my_id):
        sd = self.sd
        while self.playing and my_id == self.play_id:
            self.post(
                self.status.set,
                t(
                    "status_playing",
                    row=self.row + 1,
                    total_rows=self.vol.shape[1],
                    slice=self.slice + 1,
                    total_slices=self.vol.shape[0],
                ),
            )
            try:
                audio = sonify.row_to_audio(self.vol[self.slice, self.row], anatomy=self.anatomy)
                sd.play(audio, sonify.SAMPLE_RATE)
                sd.wait()
            except Exception as e:
                self.post(self.status.set, str(e))
                self.playing = False
                return

            if not self.playing or my_id != self.play_id:
                return

            if self.row >= self.vol.shape[1] - 1:
                self.playing = False
                anatomy_name = t(f"anatomy_{self.anatomy.lower()}")
                self.post(
                    self.status.set,
                    t(
                        "status_ready",
                        slice=self.slice + 1,
                        total_slices=self.vol.shape[0],
                        row=self.row + 1,
                        total_rows=self.vol.shape[1],
                        anatomy=anatomy_name,
                        modality=self.modality,
                    ),
                )
                return
            self.row += 1

    def stop(self, update=True):
        self.playing = False
        self.play_id += 1
        if self.sd is not None:
            try:
                self.sd.stop()
            except Exception:
                pass
        if update and self.vol is not None:
            self.status.set(
                t(
                    "status_paused",
                    row=self.row + 1,
                    total_rows=self.vol.shape[1],
                )
            )

    # ---------- Export WAV Audio ----------
    def export(self):
        if self.vol is None or self.export_cancel is not None or self.loading:
            return
        path = filedialog.asksaveasfilename(
            title=t("export_title"),
            defaultextension=".wav",
            filetypes=[(t("export_filter"), "*.wav")],
        )
        if not path:
            return

        slice_image = self.vol[self.slice]
        self.export_cancel = threading.Event()
        self.status.set(t("export_progress", current=0, total=slice_image.shape[0]))
        self.speaker.say(t("export_progress", current=0, total=slice_image.shape[0]))

        threading.Thread(
            target=self._export_worker,
            args=(path, slice_image, self.export_cancel),
            daemon=True,
        ).start()

    def _export_worker(self, path, slice_image, cancel):
        last_pct = [0]

        def progress(done, total):
            pct = int(done * 100 // total)
            if pct // 25 > last_pct[0] // 25 and pct < 100:
                self.speaker.say(t("export_progress", current=done, total=total))
            last_pct[0] = pct
            self.post(self.status.set, t("export_progress", current=done, total=total))

        try:
            ok = sonify.export_slice_wav(
                path,
                slice_image,
                anatomy=self.anatomy,
                progress=progress,
                cancel=cancel,
            )
            self.post(self._export_done, path, ok, None)
        except Exception as e:
            self.post(self._export_done, path, False, e)

    def _export_done(self, path, ok, error):
        self.export_cancel = None
        if error is not None:
            messagebox.showerror(t("error_title"), str(error))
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
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
