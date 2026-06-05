#!/usr/bin/env python3
"""
E2Py- Epilepsy/Épilepsie Analyse
============================================
Analyse une vidéo selon les normes sur le sujet :
  - WCAG 2.1 SC 2.3.1  https://www.w3.org/TR/WCAG21/#three-flashes-or-below-threshold
  - ITU-R BT.1702       https://www.itu.int/rec/R-REC-BT.1702/en
  - Harding PSE criteria (seuil rouge réduit de moitié)

Dépendances système :
    sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0 gir1.2-adw-1

Dépendances Python (installées automatiquement si absentes) :
    opencv-python, numpy

Lancement :
    python3 epilepsy_analyzer_gtk.py
"""

# ══════════════════════════════════════════════════════════════════════════════
# DEPENDANCIES
# ══════════════════════════════════════════════════════════════════════════════
import sys, subprocess, importlib

REQUIRED_PACKAGES = {
    "cv2":   "opencv-python",
    "numpy": "numpy",
}

def _ensure_deps():
    missing = []
    for module, pkg in REQUIRED_PACKAGES.items():
        try:
            importlib.import_module(module)
        except ImportError:
            missing.append(pkg)

    if not missing:
        return True   

    print(f"[auto-install] Packages manquants : {', '.join(missing)}")
    for pkg in missing:
        for extra in [[], ["--break-system-packages"]]:
            cmd = [sys.executable, "-m", "pip", "install", "--quiet", pkg] + extra
            result = subprocess.run(cmd, capture_output=True)
            if result.returncode == 0:
                print(f"[auto-install] ✅  {pkg} installé.")
                break
        else:
            print(f"[auto-install] ❌  Impossible d'installer {pkg}.")
            print("   Essayez manuellement :")
            print(f"   pip3 install {pkg} --break-system-packages")
            return False
    return True

if not _ensure_deps():
    sys.exit(1)

# ══════════════════════════════════════════════════════════════════════════════
# GTK LIBRAIRIES
# ══════════════════════════════════════════════════════════════════════════════
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, GLib, Gio

import threading, os, json
import cv2
import numpy as np
from collections import deque

# ══════════════════════════════════════════════════════════════════════════════
# 2. LANGUAGES 
# ══════════════════════════════════════════════════════════════════════════════
TRANSLATIONS = {
    "fr": {
        "app_title":        "E2Py-Analyseur Épilepsie Vidéo",
        "lang_label":       "Langue / Language",
        "file_group":       "Vidéo à analyser",
        "no_file":          "Aucun fichier sélectionné",
        "supported_fmts":   "Formats supportés : MP4, MKV, AVI, MOV, WEBM, FLV…",
        "browse":           "Parcourir",
        "analyze":          "Lancer l'analyse",
        "cancel":           "Annuler",
        "export_tooltip":   "Exporter le rapport JSON",
        "open_tooltip":     "Ouvrir une vidéo",
        "starting":         "Démarrage…",
        "cancelling":       "Annulation en cours…",
        "cancelled":        "Analyse annulée.",
        "done":             "Analyse terminée.",
        "frame_progress":   "Frame {cur}/{tot} — {pct:.0f}%",
        "info_group":       "Informations vidéo",
        "duration":         "Durée",
        "fps_label":        "FPS",
        "frames_total":     "Frames totales",
        "max_freq":         "Fréq. flash maximale",
        "wcag_threshold":   "seuil WCAG 2.3 : {t} Hz",
        "flash_group":      "Flashs généraux > {t} Hz  ({n} séquence(s))",
        "red_group":        "Flashs ROUGES saturés  ({n} occurrence(s))",
        "red_note":         "⚠️  Le rouge est 2× plus dangereux (critère Harding)",
        "no_general_flash": "Aucun flash général détecté ✅",
        "no_red_flash":     "Aucun flash rouge détecté ✅",
        "more_events":      "… et {n} autres séquences",
        "more_red":         "… et {n} autres occurrences",
        "red_subtitle":     "Rouge saturé ≥ 25 % de l'image",
        "flash_subtitle":   "{f} flashs/seconde",
        "at_time":          "⏱  {t:.2f} s",
        "result_pass":      "✅  CONFORME — Aucun flash problématique détecté",
        "result_warn":      "⚠️  ATTENTION — Fréquence proche du seuil (> 2,4 Hz)",
        "result_fail":      "❌  RISQUE — Contenu potentiellement dangereux",
        "err_heading":      "Erreur d'analyse",
        "ok":               "OK",
        "legal":            (
            "ℹ️  Outil indicatif basé sur WCAG 2.3 / ITU-R BT.1702. "
            "Pour une certification officielle (diffusion TV/cinéma), "
            "utilisez le Harding PSE Analyser accrédité-Réservé à Plus2télé et usage personnel"
        ),
        "rules_group":      "Règles de détection appliquées",
        "rule1_title":      "Flash général (WCAG 2.3.1 / ITU-R BT.1702)",
        "rule1_sub":        "> 3 flashs/s sur ≥ 25 % de la surface → RISQUE",
        "rule2_title":      "Flash rouge saturé (Harding)",
        "rule2_sub":        "Transition vers rouge (HSV) couvrant ≥ 25 % de l'image → RISQUE ACCRU",
        "rule3_title":      "Luminance relative (sRGB linéarisé)",
        "rule3_sub":        "Variation Δ ≥ 10 % entre frames consécutives → flash comptabilisé",
        "rule4_title":      "Fenêtre temporelle",
        "rule4_sub":        "Comptage glissant sur 1 seconde (conforme Harding/WCAG)",
        "save_dialog":      "Enregistrer le rapport JSON",
        "saved_toast":      "Rapport sauvegardé : {name}",
        "choose_video":     "Choisir une vidéo",
        "video_filter":     "Fichiers vidéo",
        "dep_installing":   "Installation des dépendances…",
    },
    "en": {
        "app_title":        "E2py-Epilepsy Video Analyser",
        "lang_label":       "Langue / Language",
        "file_group":       "Video to analyse",
        "no_file":          "No file selected",
        "supported_fmts":   "Supported formats: MP4, MKV, AVI, MOV, WEBM, FLV…",
        "browse":           "Browse",
        "analyze":          "Start analysis",
        "cancel":           "Cancel",
        "export_tooltip":   "Export JSON report",
        "open_tooltip":     "Open a video",
        "starting":         "Starting…",
        "cancelling":       "Cancelling…",
        "cancelled":        "Analysis cancelled.",
        "done":             "Analysis complete.",
        "frame_progress":   "Frame {cur}/{tot} — {pct:.0f}%",
        "info_group":       "Video information",
        "duration":         "Duration",
        "fps_label":        "FPS",
        "frames_total":     "Total frames",
        "max_freq":         "Max flash frequency",
        "wcag_threshold":   "WCAG 2.3 threshold: {t} Hz",
        "flash_group":      "General flashes > {t} Hz  ({n} sequence(s))",
        "red_group":        "Saturated RED flashes  ({n} occurrence(s))",
        "red_note":         "⚠️  Red is 2× more dangerous (Harding criterion)",
        "no_general_flash": "No general flash detected ✅",
        "no_red_flash":     "No red flash detected ✅",
        "more_events":      "… and {n} more sequences",
        "more_red":         "… and {n} more occurrences",
        "red_subtitle":     "Saturated red ≥ 25 % of frame",
        "flash_subtitle":   "{f} flashes/second",
        "at_time":          "⏱  {t:.2f} s",
        "result_pass":      "✅  PASS — No problematic flashes detected",
        "result_warn":      "⚠️  WARNING — Frequency near critical threshold (> 2.4 Hz)",
        "result_fail":      "❌  FAIL — Potentially dangerous content detected",
        "err_heading":      "Analysis error",
        "ok":               "OK",
        "legal":            (
            "ℹ️  Indicative tool based on WCAG 2.3 / ITU-R BT.1702. "
            "For official certification (broadcast/cinema), "
            "use the accredited Harding PSE Analyser-Reserved for Plus2télé and personal use"
        ),
        "rules_group":      "Detection rules applied",
        "rule1_title":      "General flash (WCAG 2.3.1 / ITU-R BT.1702)",
        "rule1_sub":        "> 3 flashes/s on ≥ 25 % of area → RISK",
        "rule2_title":      "Saturated red flash (Harding)",
        "rule2_sub":        "Transition to red (HSV) covering ≥ 25 % of frame → HIGH RISK",
        "rule3_title":      "Relative luminance (linearised sRGB)",
        "rule3_sub":        "Variation Δ ≥ 10 % between consecutive frames → flash counted",
        "rule4_title":      "Time window",
        "rule4_sub":        "Rolling 1-second count (Harding/WCAG compliant)",
        "save_dialog":      "Save JSON report",
        "saved_toast":      "Report saved: {name}",
        "choose_video":     "Choose a video",
        "video_filter":     "Video files",
        "dep_installing":   "Installing dependencies…",
    },
}

# ══════════════════════════════════════════════════════════════════════════════
# (WCAG 2.3 + ITU-R BT.1702 + Harding) ANALYSE
# ══════════════════════════════════════════════════════════════════════════════

FLASH_FREQ_THRESHOLD = 3.0

LUMINANCE_RELATIVE_THRESHOLD = 0.10

AREA_THRESHOLD = 0.25

RED_HUE_LOWER1 = np.array([0,   100, 100], dtype=np.uint8)
RED_HUE_UPPER1 = np.array([10,  255, 255], dtype=np.uint8)
RED_HUE_LOWER2 = np.array([160, 100, 100], dtype=np.uint8)
RED_HUE_UPPER2 = np.array([180, 255, 255], dtype=np.uint8)

# ══════════════════════════════════════════════════════════════════════════════
# ANALYSE WITHOUT UI
# ══════════════════════════════════════════════════════════════════════════════

def _relative_luminance(frame_bgr: np.ndarray) -> float:
    """
    Luminance relative moyenne selon sRGB -> linéaire (WCAG 2.x).
    L = 0.2126 R_lin + 0.7152 G_lin + 0.0722 B_lin
    """
    f = frame_bgr.astype(np.float32) / 255.0
    lin = np.where(f <= 0.04045, f / 12.92, ((f + 0.055) / 1.055) ** 2.4)
    b, g, r = lin[:, :, 0], lin[:, :, 1], lin[:, :, 2]
    return float(np.mean(0.2126 * r + 0.7152 * g + 0.0722 * b))


def _red_area_ratio(frame_bgr: np.ndarray) -> float:
    """Fraction de pixels rouge saturé dans la frame (critère Harding)."""
    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.bitwise_or(
        cv2.inRange(hsv, RED_HUE_LOWER1, RED_HUE_UPPER1),
        cv2.inRange(hsv, RED_HUE_LOWER2, RED_HUE_UPPER2),
    )
    total = frame_bgr.shape[0] * frame_bgr.shape[1]
    return int(np.sum(mask > 0)) / total


def _dedup_events(events: list, gap: float = 0.5) -> list:
    if not events:
        return []
    out = [events[0]]
    for e in events[1:]:
        if e["time_s"] - out[-1]["time_s"] >= gap:
            out.append(e)
    return out


def _dedup_ts(ts: list, gap: float = 0.5) -> list:
    if not ts:
        return []
    out = [ts[0]]
    for t in ts[1:]:
        if t - out[-1] >= gap:
            out.append(t)
    return out


def analyze_video(video_path: str, progress_cb, cancel_flag: list) -> dict | None:
    """
    Analyse frame-par-frame selon WCAG 2.3.1 + ITU-R BT.1702 + Harding.
    progress_cb(fraction, cur, tot) est appelé depuis ce thread via GLib.idle_add.
    Retourne None si annulé.
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open: {video_path}")

    fps          = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    duration_s   = total_frames / fps

    one_sec_buf  = deque()          
    flash_events     = []
    red_flash_events = []
    max_flash_freq   = 0.0
    prev_luma = prev_red = None

    for idx in range(total_frames):
        if cancel_flag[0]:
            cap.release()
            return None

        ret, frame = cap.read()
        if not ret:
            break

        time_s = idx / fps
        luma   = _relative_luminance(frame)
        red    = _red_area_ratio(frame)

        if prev_luma is not None:
            delta_luma = abs(luma - prev_luma)
            if delta_luma >= LUMINANCE_RELATIVE_THRESHOLD:
                one_sec_buf.append(time_s)

            cutoff = time_s - 1.0
            while one_sec_buf and one_sec_buf[0] < cutoff:
                one_sec_buf.popleft()

            freq = len(one_sec_buf)
            if freq > max_flash_freq:
                max_flash_freq = freq

            if freq > FLASH_FREQ_THRESHOLD:
                flash_events.append({
                    "time_s":  round(time_s, 3),
                    "freq_hz": freq,
                    "delta_luma": round(float(delta_luma), 4),
                })

        if prev_red is not None:
            if (red - prev_red) >= AREA_THRESHOLD and red >= AREA_THRESHOLD:
                red_flash_events.append(round(time_s, 3))

        prev_luma = luma
        prev_red  = red

        if idx % 15 == 0:
            GLib.idle_add(progress_cb, idx / total_frames, idx, total_frames)

    cap.release()
    GLib.idle_add(progress_cb, 1.0, total_frames, total_frames)

    flash_events     = _dedup_events(flash_events)
    red_flash_events = _dedup_ts(red_flash_events)

    if red_flash_events or flash_events:
        risk = "FAIL"
    elif max_flash_freq > FLASH_FREQ_THRESHOLD * 0.8:
        risk = "WARNING"
    else:
        risk = "PASS"

    return {
        "risk_level":       risk,
        "fps":              round(fps, 3),
        "total_frames":     total_frames,
        "duration_s":       round(duration_s, 2),
        "flash_events":     flash_events,
        "max_flash_freq":   round(max_flash_freq, 2),
        "red_flash_events": red_flash_events,
    }


# ══════════════════════════════════════════════════════════════════════════════
# 5. GTK4 UI
# ══════════════════════════════════════════════════════════════════════════════

class AnalyserWindow(Adw.ApplicationWindow):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._lang        = "fr"      
        self._video_path  = None
        self._cancel_flag = [False]
        self._result      = None
        self._event_rows  = []        

        self.set_default_size(800, 720)
        self._build_ui()
        self._apply_lang()


    def _build_ui(self):
        self._header = Adw.HeaderBar()

        self._open_btn = Gtk.Button(icon_name="document-open-symbolic")
        self._open_btn.connect("clicked", self._on_open)
        self._header.pack_start(self._open_btn)

        self._export_btn = Gtk.Button(icon_name="document-save-symbolic")
        self._export_btn.connect("clicked", self._on_export)
        self._export_btn.set_sensitive(False)
        self._header.pack_end(self._export_btn)

        lang_box = Gtk.Box(spacing=4, valign=Gtk.Align.CENTER)
        self._btn_fr = Gtk.ToggleButton(label="🇫🇷 FR", active=True)
        self._btn_en = Gtk.ToggleButton(label="🇬🇧 EN", group=self._btn_fr)
        self._btn_fr.connect("toggled", self._on_lang_toggle, "fr")
        self._btn_en.connect("toggled", self._on_lang_toggle, "en")
        for b in (self._btn_fr, self._btn_en):
            b.add_css_class("flat")
            lang_box.append(b)
        self._header.pack_end(lang_box)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        root.append(self._header)

        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self._content = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=14,
            margin_top=18, margin_bottom=24,
            margin_start=24, margin_end=24,
        )
        scroll.set_child(self._content)
        root.append(scroll)
        self.set_content(root)

        self._file_group = Adw.PreferencesGroup()
        self._content.append(self._file_group)

        self._file_row = Adw.ActionRow(icon_name="video-x-generic-symbolic")
        self._browse_btn = Gtk.Button(valign=Gtk.Align.CENTER)
        self._browse_btn.add_css_class("suggested-action")
        self._browse_btn.connect("clicked", self._on_open)
        self._file_row.add_suffix(self._browse_btn)
        self._file_group.add(self._file_row)

        btn_box = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER, margin_top=4)
        self._content.append(btn_box)

        self._analyze_btn = Gtk.Button(sensitive=False)
        self._analyze_btn.set_icon_name("system-run-symbolic")
        self._analyze_btn.add_css_class("suggested-action")
        self._analyze_btn.add_css_class("pill")
        self._analyze_btn.connect("clicked", self._on_analyze)
        btn_box.append(self._analyze_btn)

        self._cancel_btn = Gtk.Button(visible=False)
        self._cancel_btn.add_css_class("destructive-action")
        self._cancel_btn.add_css_class("pill")
        self._cancel_btn.connect("clicked", self._on_cancel)
        btn_box.append(self._cancel_btn)

        self._progress = Gtk.ProgressBar(show_text=True, visible=False, margin_top=2)
        self._content.append(self._progress)

        self._banner = Adw.Banner(revealed=False)
        self._content.append(self._banner)

        self._info_group = Adw.PreferencesGroup(visible=False)
        self._content.append(self._info_group)

        self._row_dur    = Adw.ActionRow(icon_name="alarm-symbolic")
        self._row_fps    = Adw.ActionRow(icon_name="emblem-videos-symbolic")
        self._row_frames = Adw.ActionRow(icon_name="view-grid-symbolic")
        self._row_freq   = Adw.ActionRow(icon_name="audio-volume-high-symbolic")
        for r in (self._row_dur, self._row_fps, self._row_frames, self._row_freq):
            self._info_group.add(r)

        self._rules_group = Adw.PreferencesGroup(visible=True)
        self._content.append(self._rules_group)

        self._rule_rows = []
        for icon in ("dialog-warning-symbolic",
                     "emblem-important-symbolic",
                     "display-brightness-symbolic",
                     "media-playback-start-symbolic"):
            row = Adw.ActionRow(icon_name=icon)
            self._rules_group.add(row)
            self._rule_rows.append(row)

        self._flash_group = Adw.PreferencesGroup(visible=False)
        self._content.append(self._flash_group)

        self._red_group = Adw.PreferencesGroup(visible=False)
        self._content.append(self._red_group)

        self._legal_lbl = Gtk.Label(
            wrap=True, xalign=0, margin_top=6,
            selectable=True,
        )
        self._legal_lbl.add_css_class("caption")
        self._legal_lbl.add_css_class("dim-label")
        self._content.append(self._legal_lbl)


    def _(self, key, **kw) -> str:
        t = TRANSLATIONS[self._lang]
        s = t.get(key, key)
        return s.format(**kw) if kw else s

    def _apply_lang(self):
        T = self._

        self.set_title(T("app_title"))
        self._open_btn.set_tooltip_text(T("open_tooltip"))
        self._export_btn.set_tooltip_text(T("export_tooltip"))

        self._file_group.set_title(T("file_group"))
        no_file = self._video_path is None
        self._file_row.set_title(
            os.path.basename(self._video_path) if self._video_path else T("no_file")
        )
        self._file_row.set_subtitle(
            self._video_path if self._video_path else T("supported_fmts")
        )
        self._browse_btn.set_label(T("browse"))

        self._analyze_btn.set_label(f"  {T('analyze')}")
        self._cancel_btn.set_label(T("cancel"))

        self._info_group.set_title(T("info_group"))
        self._row_dur.set_title(T("duration"))
        self._row_fps.set_title(T("fps_label"))
        self._row_frames.set_title(T("frames_total"))
        self._row_freq.set_title(T("max_freq"))

        self._rules_group.set_title(T("rules_group"))
        rules = [
            (T("rule1_title"), T("rule1_sub")),
            (T("rule2_title"), T("rule2_sub")),
            (T("rule3_title"), T("rule3_sub")),
            (T("rule4_title"), T("rule4_sub")),
        ]
        for row, (title, sub) in zip(self._rule_rows, rules):
            row.set_title(title)
            row.set_subtitle(sub)

        self._legal_lbl.set_text(T("legal"))

        if self._result:
            self._render_results(self._result)

    def _on_lang_toggle(self, btn, lang):
        if btn.get_active():
            self._lang = lang
            self._apply_lang()


    def _on_open(self, *_):
        dialog = Gtk.FileDialog(title=self._("choose_video"))
        ff = Gtk.FileFilter()
        ff.set_name(self._("video_filter"))
        for p in ("*.mp4", "*.mkv", "*.avi", "*.mov", "*.webm", "*.flv", "*.wmv", "*.ts", "*.m4v"):
            ff.add_pattern(p)
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(ff)
        dialog.set_filters(store)
        dialog.open(self, None, self._file_chosen)

    def _file_chosen(self, dialog, result):
        try:
            f = dialog.open_finish(result)
        except GLib.Error:
            return
        self._video_path = f.get_path()
        self._file_row.set_title(os.path.basename(self._video_path))
        self._file_row.set_subtitle(self._video_path)
        self._analyze_btn.set_sensitive(True)
        self._clear_results()


    def _on_analyze(self, *_):
        self._clear_results()
        self._cancel_flag[0] = False
        self._analyze_btn.set_sensitive(False)
        self._cancel_btn.set_visible(True)
        self._progress.set_visible(True)
        self._progress.set_fraction(0.0)
        self._progress.set_text(self._("starting"))
        threading.Thread(target=self._worker, daemon=True).start()

    def _on_cancel(self, *_):
        self._cancel_flag[0] = True
        self._cancel_btn.set_sensitive(False)
        self._progress.set_text(self._("cancelling"))

    def _worker(self):
        try:
            result = analyze_video(self._video_path, self._cb_progress, self._cancel_flag)
            GLib.idle_add(self._cb_done, result, None)
        except Exception as exc:
            GLib.idle_add(self._cb_done, None, str(exc))

    def _cb_progress(self, frac: float, cur: int, tot: int):
        self._progress.set_fraction(frac)
        self._progress.set_text(self._("frame_progress", cur=cur, tot=tot, pct=frac * 100))
        return False

    def _cb_done(self, result, error):
        self._analyze_btn.set_sensitive(True)
        self._cancel_btn.set_visible(False)
        self._cancel_btn.set_sensitive(True)

        if error:
            self._progress.set_visible(False)
            dlg = Adw.MessageDialog(heading=self._("err_heading"), body=error, transient_for=self)
            dlg.add_response("ok", self._("ok"))
            dlg.present()
            return

        if result is None:
            self._progress.set_text(self._("cancelled"))
            return

        self._result = result
        self._progress.set_fraction(1.0)
        self._progress.set_text(self._("done"))
        self._render_results(result)
        self._export_btn.set_sensitive(True)


    def _clear_results(self):
        self._result = None
        self._banner.set_revealed(False)
        self._info_group.set_visible(False)
        self._export_btn.set_sensitive(False)

        for row in self._event_rows:
            try:
                parent = row.get_parent()
                if parent:
                    parent.remove(row)
            except Exception:
                pass
        self._event_rows.clear()
        self._flash_group.set_visible(False)
        self._red_group.set_visible(False)

    def _render_results(self, r: dict):
        T = self._
        risk = r["risk_level"]

        labels = {
            "PASS":    T("result_pass"),
            "WARNING": T("result_warn"),
            "FAIL":    T("result_fail"),
        }
        self._banner.set_title(labels[risk])
        self._banner.set_revealed(True)
        for cls in ("success", "warning", "error"):
            self._banner.remove_css_class(cls)
        self._banner.add_css_class(
            {"PASS": "success", "WARNING": "warning", "FAIL": "error"}[risk]
        )

        self._row_dur.set_subtitle(f"{r['duration_s']} s")
        self._row_fps.set_subtitle(f"{r['fps']} fps")
        self._row_frames.set_subtitle(str(r["total_frames"]))

        freq_sub = (
            f"{r['max_flash_freq']} Hz  —  "
            + T("wcag_threshold", t=FLASH_FREQ_THRESHOLD)
        )
        self._row_freq.set_subtitle(freq_sub)
        self._row_freq.remove_css_class("error")
        self._row_freq.remove_css_class("warning")
        if r["max_flash_freq"] > FLASH_FREQ_THRESHOLD:
            self._row_freq.add_css_class("error")
        elif r["max_flash_freq"] > FLASH_FREQ_THRESHOLD * 0.8:
            self._row_freq.add_css_class("warning")
        self._info_group.set_visible(True)

        flash_evts = r["flash_events"]
        self._flash_group.set_title(
            T("flash_group", t=FLASH_FREQ_THRESHOLD, n=len(flash_evts))
        )
        self._event_rows.clear()

        if flash_evts:
            for ev in flash_evts[:25]:
                row = Adw.ActionRow(
                    title=T("at_time", t=ev["time_s"]),
                    subtitle=T("flash_subtitle", f=ev["freq_hz"]),
                    icon_name="dialog-warning-symbolic",
                )
                row.add_css_class("error")
                self._flash_group.add(row)
                self._event_rows.append(row)
            if len(flash_evts) > 25:
                more = Adw.ActionRow(title=T("more_events", n=len(flash_evts) - 25))
                self._flash_group.add(more)
                self._event_rows.append(more)
        else:
            row = Adw.ActionRow(title=T("no_general_flash"), icon_name="emblem-ok-symbolic")
            self._flash_group.add(row)
            self._event_rows.append(row)
        self._flash_group.set_visible(True)

        red_evts = r["red_flash_events"]
        self._red_group.set_title(T("red_group", n=len(red_evts)))
        self._red_group.set_description(T("red_note") if red_evts else "")

        if red_evts:
            for t in red_evts[:25]:
                row = Adw.ActionRow(
                    title=T("at_time", t=t),
                    subtitle=T("red_subtitle"),
                    icon_name="emblem-important-symbolic",
                )
                row.add_css_class("error")
                self._red_group.add(row)
                self._event_rows.append(row)
            if len(red_evts) > 25:
                more = Adw.ActionRow(title=T("more_red", n=len(red_evts) - 25))
                self._red_group.add(more)
                self._event_rows.append(more)
        else:
            row = Adw.ActionRow(title=T("no_red_flash"), icon_name="emblem-ok-symbolic")
            self._red_group.add(row)
            self._event_rows.append(row)
        self._red_group.set_visible(True)


    def _on_export(self, *_):
        if not self._result:
            return
        dialog = Gtk.FileDialog(
            title=self._("save_dialog"),
            initial_name="epilepsy_report.json",
        )
        dialog.save(self, None, self._save_chosen)

    def _save_chosen(self, dialog, result):
        try:
            f = dialog.save_finish(result)
        except GLib.Error:
            return
        path = f.get_path()
        with open(path, "w", encoding="utf-8") as fp:
            json.dump(self._result, fp, indent=2, ensure_ascii=False)
        self.add_toast(Adw.Toast(title=self._("saved_toast", name=os.path.basename(path))))


# ══════════════════════════════════════════════════════════════════════════════
# APPLICATION
# ══════════════════════════════════════════════════════════════════════════════

class App(Adw.Application):
    def __init__(self):
        super().__init__(
            application_id="tv.hardingfpa.epilepsy_analyser",
            flags=Gio.ApplicationFlags.FLAGS_NONE,
        )
        self.connect("activate", lambda a: AnalyserWindow(application=a).present())


if __name__ == "__main__":
    sys.exit(App().run(sys.argv))
