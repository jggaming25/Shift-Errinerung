# -*- coding: utf-8 -*-
"""Shift Errinerung - Windows Desktop Edition.

Erinnerungen an FDL- und TF-Dienste, lokale Speicherung,
.automatische Updates ueber GitHub Releases und eigene
Benachrichtigungen, die auch bei aktivem "Nicht stoeren" erscheinen.
"""

import os, sys, json, uuid, threading, time, queue, subprocess, urllib.request, shutil
from pathlib import Path
from datetime import datetime, date, timedelta
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

APP_NAME = "Shift Errinerung"
VERSION = "2.1.0"
GITHUB_REPO = "jggaming25/Shift-Errinerung"
UPDATE_ASSET = "Shift-Errinerung-Setup.exe"

APP_DIR = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "ShiftErrinerung"
DATA_FILE = APP_DIR / "shifts.json"
CONFIG_FILE = APP_DIR / "config.json"
APP_DIR.mkdir(parents=True, exist_ok=True)

# ----------------------------------------------------------------------------
# Farbwelt
# ----------------------------------------------------------------------------
C_BG = "#07111f"
C_HEADER = "#0b1a2c"
C_SURFACE = "#101f33"
C_SURFACE2 = "#14273e"
C_BORDER = "#1d3a57"
C_ACCENT = "#20c5d8"
C_ACCENT2 = "#0f8fae"
C_TEXT = "#eaf3ff"
C_MUTED = "#8aa6c4"
C_DIM = "#6b86a3"
C_OK = "#25c6a2"
C_WARN = "#e6a84b"
C_PURPLE = "#8b82ee"
C_DANGER = "#e6685f"

_MUTEX_HANDLE = None


# ----------------------------------------------------------------------------
# Hilfsfunktionen
# ----------------------------------------------------------------------------
def resource_path(name):
    root = getattr(sys, "_MEIPASS", Path(__file__).parent)
    return Path(root) / name


def is_frozen():
    return bool(getattr(sys, "frozen", False))


def mix(c1, c2, amount):
    """Lineare Farbmischung zwischen zwei #rrggbb-Farben."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(
        max(0, min(255, int(a[i] + (b[i] - a[i]) * amount))) for i in range(3)
    )


def load_data():
    try:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_data(items):
    DATA_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def default_config():
    return {"auto_update": True, "sound": True, "autostart": False}


def load_config():
    cfg = default_config()
    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            cfg.update({k: v for k, v in data.items() if k in cfg})
    except Exception:
        pass
    return cfg


def save_config(cfg):
    try:
        CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def parse_dt(item, key):
    start = datetime.strptime(item["date"] + " " + item["start"], "%Y-%m-%d %H:%M")
    value = datetime.strptime(item["date"] + " " + item[key], "%Y-%m-%d %H:%M")
    if key == "end" and value <= start:
        value += timedelta(days=1)
    return value


def valid_item(x):
    if x.get("type") not in ("FDL", "TF"):
        raise ValueError("Typ muss FDL oder TF sein.")
    date.fromisoformat(x["date"])
    s, e = parse_dt(x, "start"), parse_dt(x, "end")
    if e <= s:
        raise ValueError("Endzeit muss nach der Startzeit liegen.")
    if not x.get("title", "").strip():
        raise ValueError("Bitte einen Titel eingeben.")
    return x


def version_tuple(value):
    parts = []
    for chunk in str(value).lstrip("vV").split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def acquire_single_instance():
    """Verhindert doppelte Erinnerungen durch mehrere laufende Instanzen."""
    global _MUTEX_HANDLE
    if os.name != "nt":
        return True
    try:
        import ctypes
        _MUTEX_HANDLE = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\ShiftErrinerungSingleInstance")
        return ctypes.windll.kernel32.GetLastError() != 183
    except Exception:
        return True


def play_notification_sound():
    if os.name != "nt":
        return
    try:
        import winsound
        winsound.PlaySound("SystemNotification", winsound.SND_ALIAS | winsound.SND_ASYNC)
    except Exception:
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception:
            pass


def autostart_command():
    if is_frozen():
        return f'"{sys.executable}"'
    return f'"{sys.executable}" "{Path(__file__).resolve()}"'


def set_autostart(enabled):
    if os.name != "nt":
        return False
    import winreg
    run_key = r"Software\Microsoft\Windows\CurrentVersion\Run"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, run_key, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, "ShiftErrinerung", 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(key, "ShiftErrinerung")
            except FileNotFoundError:
                pass
    return True


def autostart_enabled():
    if os.name != "nt":
        return False
    import winreg
    run_key = r"Software\Microsoft\Windows\CurrentVersion\Run"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, run_key, 0, winreg.KEY_READ) as key:
            value, _ = winreg.QueryValueEx(key, "ShiftErrinerung")
            return bool(value)
    except Exception:
        return False


def enable_dpi_awareness():
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            import ctypes
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


# ----------------------------------------------------------------------------
# Ladebildschirm
# ----------------------------------------------------------------------------
class SplashScreen:
    W, H = 680, 440
    DURATION = 2400

    def __init__(self, root, on_done):
        self.root = root
        self.on_done = on_done
        self.done = False
        self._start = time.time()

        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.configure(bg=C_BORDER)
        try:
            self.win.attributes("-alpha", 0.0)
        except Exception:
            pass

        sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        x = (sw - self.W) // 2
        y = (sh - self.H) // 2
        self.win.geometry(f"{self.W}x{self.H}+{x}+{y}")

        self.canvas = tk.Canvas(self.win, width=self.W - 2, height=self.H - 2,
                                bg=C_BG, highlightthickness=0)
        self.canvas.pack(padx=1, pady=1)

        self._draw_background()
        self._draw_logo()
        self._draw_text()
        self._draw_progress()

        self.win.update_idletasks()
        self.win.lift()
        self._fade_in(0.0)
        self.win.after(40, self._animate)

    def _draw_background(self):
        c = self.canvas
        w, h = self.W - 2, self.H - 2
        # Sanfter Verlauf von Dunkelblau zu Petrol.
        for row in range(h):
            t = row / max(1, h - 1)
            c.create_line(0, row, w, row, fill=mix(C_BG, "#0a2233", t * 0.85), width=1)
        # Dezentes Raster.
        grid = mix(C_BG, C_ACCENT, 0.05)
        for gx in range(0, w, 48):
            c.create_line(gx, 0, gx, h, fill=grid)
        for gy in range(0, h, 48):
            c.create_line(0, gy, w, gy, fill=grid)
        # Leuchten hinter dem Logo.
        for i in range(22, 0, -1):
            radius = 48 + i * 5
            color = mix(C_BG, C_ACCENT, 0.008 * (23 - i))
            c.create_oval(w // 2 - radius, 126 - radius, w // 2 + radius, 126 + radius,
                          outline="", fill=color)
        # Akzentstreifen oben.
        c.create_rectangle(0, 0, w, 3, fill=C_ACCENT, outline="")

    def _draw_logo(self):
        w = self.W - 2
        try:
            from PIL import Image, ImageTk
            img = Image.open(resource_path("logo.png")).convert("RGBA")
            img.thumbnail((150, 150))
            self.logo_img = ImageTk.PhotoImage(img)
            self.canvas.create_image(w // 2, 126, image=self.logo_img)
        except Exception:
            self.canvas.create_oval(w // 2 - 60, 66, w // 2 + 60, 186,
                                    outline=C_ACCENT, width=2)
            self.canvas.create_text(w // 2, 126, text="SE", fill=C_TEXT,
                                    font=("Segoe UI", 34, "bold"))

    def _draw_text(self):
        w = self.W - 2
        self.canvas.create_text(w // 2, 232, text="SHIFT ERRINERUNG", fill=C_TEXT,
                                font=("Segoe UI", 23, "bold"))
        self.canvas.create_text(w // 2, 264,
                                text="Deine Dienste im Blick. Keine Erinnerung verpassen.",
                                fill=C_MUTED, font=("Segoe UI", 10))
        self.canvas.create_text(w // 2, 290, text="DESKTOP EDITION", fill=C_ACCENT,
                                font=("Segoe UI", 8, "bold"))

    def _draw_progress(self):
        w = self.W - 2
        left, right = 84, w - 84
        top = 330
        self.bar_left, self.bar_right = left, right
        self.canvas.create_rectangle(left, top, right, top + 6,
                                     fill=mix(C_BG, C_ACCENT, 0.18), outline="")
        self.progress_fill = self.canvas.create_rectangle(left, top, left + 1, top + 6,
                                                          fill=C_ACCENT, outline="")
        self.progress_glow = self.canvas.create_rectangle(left, top, left + 1, top + 6,
                                                          fill=mix(C_ACCENT, "#ffffff", 0.55),
                                                          outline="")
        self.status_id = self.canvas.create_text(left, top + 28, anchor="w", text="Starte …",
                                                 fill=C_MUTED, font=("Segoe UI", 9))
        self.canvas.create_text(right, top + 28, anchor="e", text="VERSION " + VERSION,
                                fill=C_DIM, font=("Segoe UI", 9))

    def _fade_in(self, alpha):
        if alpha >= 1.0:
            try:
                self.win.attributes("-alpha", 1.0)
            except Exception:
                pass
            return
        try:
            self.win.attributes("-alpha", alpha)
        except Exception:
            return
        self.win.after(18, lambda: self._fade_in(alpha + 0.08))

    def _animate(self):
        if self.done:
            return
        elapsed = (time.time() - self._start) * 1000.0
        p = min(1.0, elapsed / self.DURATION)
        eased = 1 - (1 - p) ** 3
        width = max(1, int((self.bar_right - self.bar_left) * eased))
        self.canvas.coords(self.progress_fill, self.bar_left, 330,
                           self.bar_left + width, 336)
        glow_width = max(1, min(width, 46))
        self.canvas.coords(self.progress_glow,
                           self.bar_left + width - glow_width, 330,
                           self.bar_left + width, 336)
        if p < 0.25:
            text = "Dienste werden geladen …"
        elif p < 0.55:
            text = "Oberfläche wird vorbereitet …"
        elif p < 0.8:
            text = "Erinnerungen werden aktiviert …"
        elif p < 1.0:
            text = "Suche nach Updates …"
        else:
            text = "Bereit."
        self.canvas.itemconfig(self.status_id, text=text)
        if p >= 1.0:
            self.win.after(220, lambda: self._fade_out(1.0))
        else:
            self.win.after(30, self._animate)

    def _fade_out(self, alpha):
        if alpha <= 0.0:
            self._finish()
            return
        try:
            self.win.attributes("-alpha", alpha)
        except Exception:
            self._finish()
            return
        self.win.after(20, lambda: self._fade_out(alpha - 0.09))

    def _finish(self):
        if self.done:
            return
        self.done = True
        try:
            self.win.destroy()
        except Exception:
            pass
        try:
            self.on_done()
        except Exception:
            pass


# ----------------------------------------------------------------------------
# Benachrichtigung, die auch bei "Nicht stoeren" erscheint
# ----------------------------------------------------------------------------
class NotificationPopup:
    """Eigenes, immer sichtbares Fenster statt Windows-Toast.

    Windows-Toasts werden vom Fokusassistenten / "Nicht stoeren" unterdrueckt.
    Ein Topmost-Fenster der App wird davon nicht beeinflusst.
    """

    active = []
    MAX_ACTIVE = 4

    def __init__(self, master, title, message, accent=C_ACCENT, timeout=15000, on_open=None):
        while len(NotificationPopup.active) >= NotificationPopup.MAX_ACTIVE:
            NotificationPopup.active[0].close()

        self.master = master
        self.on_open = on_open
        self._closed = False
        self._timer = None

        self.win = tk.Toplevel(master)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.configure(bg=C_BORDER)
        try:
            self.win.attributes("-topmost", True)
            self.win.attributes("-alpha", 0.0)
        except Exception:
            pass

        border = tk.Frame(self.win, bg=C_BORDER)
        border.pack(fill="both", expand=True, padx=1, pady=1)
        body = tk.Frame(border, bg=C_SURFACE)
        body.pack(fill="both", expand=True)

        accent_bar = tk.Canvas(body, width=6, bg=C_SURFACE, highlightthickness=0)
        accent_bar.pack(side="left", fill="y")
        accent_bar.create_rectangle(0, 0, 6, 400, fill=accent, outline="")

        content = tk.Frame(body, bg=C_SURFACE)
        content.pack(side="left", fill="both", expand=True, padx=16, pady=13)

        header = tk.Frame(content, bg=C_SURFACE)
        header.pack(fill="x")
        dot = tk.Canvas(header, width=10, height=10, bg=C_SURFACE, highlightthickness=0)
        dot.pack(side="left", padx=(0, 8))
        dot.create_oval(1, 1, 9, 9, fill=accent, outline="")
        title_lbl = tk.Label(header, text=title, bg=C_SURFACE, fg=C_TEXT,
                             font=("Segoe UI", 10, "bold"), anchor="w")
        title_lbl.pack(side="left", fill="x", expand=True)
        close_lbl = tk.Label(header, text="×", bg=C_SURFACE, fg=C_DIM,
                             font=("Segoe UI", 13, "bold"), cursor="hand2")
        close_lbl.pack(side="right", padx=(10, 0))

        msg_lbl = tk.Label(content, text=message, bg=C_SURFACE, fg="#cfe0f2",
                           font=("Segoe UI", 9), justify="left", anchor="w",
                           wraplength=360)
        msg_lbl.pack(fill="x", pady=(8, 4))

        foot = tk.Frame(content, bg=C_SURFACE)
        foot.pack(fill="x", pady=(2, 0))
        tk.Label(foot, text=APP_NAME, bg=C_SURFACE, fg=C_DIM,
                 font=("Segoe UI", 8)).pack(side="left")
        tk.Label(foot, text=datetime.now().strftime("%H:%M"), bg=C_SURFACE,
                 fg=C_DIM, font=("Segoe UI", 8)).pack(side="right")

        self.win.update_idletasks()
        width = min(470, max(400, self.win.winfo_reqwidth()))
        height = max(118, self.win.winfo_reqheight())

        for widget in (border, body, content, header, title_lbl, msg_lbl, foot, accent_bar):
            widget.bind("<Button-1>", self._open)
        close_lbl.bind("<Button-1>", lambda e: (self.close(), "break")[1])

        self.win.bind("<Enter>", self._pause)
        self.win.bind("<Leave>", self._resume)

        sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        offset = sum(p.height + 10 for p in NotificationPopup.active)
        self.final_y = max(20, sh - 74 - height - offset)
        self.start_y = sh + 10
        self.x = sw - width - 24
        self.width, self.height = width, height

        self.win.geometry(f"{width}x{height}+{self.x}+{self.start_y}")
        self.win.deiconify()
        self.win.lift()
        NotificationPopup.active.append(self)

        self._slide(0)
        self._timer = self.win.after(timeout, self.close)

    def _slide(self, step):
        if self._closed:
            return
        steps = 14
        if step > steps:
            self.win.geometry(f"{self.width}x{self.height}+{self.x}+{self.final_y}")
            try:
                self.win.attributes("-alpha", 0.97)
            except Exception:
                pass
            return
        t = step / steps
        eased = 1 - (1 - t) ** 2
        y = int(self.start_y + (self.final_y - self.start_y) * eased)
        self.win.geometry(f"{self.width}x{self.height}+{self.x}+{y}")
        try:
            self.win.attributes("-alpha", 0.97 * t)
        except Exception:
            pass
        self.win.after(16, lambda: self._slide(step + 1))

    def _pause(self, _=None):
        if self._timer:
            try:
                self.win.after_cancel(self._timer)
            except Exception:
                pass
            self._timer = None

    def _resume(self, _=None):
        self._pause()
        if not self._closed:
            self._timer = self.win.after(4000, self.close)

    def _open(self, _=None):
        self.close()
        if self.on_open:
            try:
                self.on_open()
            except Exception:
                pass

    def close(self):
        if self._closed:
            return
        self._closed = True
        self._pause()
        try:
            self.win.destroy()
        except Exception:
            pass
        if self in NotificationPopup.active:
            NotificationPopup.active.remove(self)


# ----------------------------------------------------------------------------
# Hauptanwendung
# ----------------------------------------------------------------------------
class ShiftApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("1120x730")
        self.root.minsize(900, 620)
        self.root.configure(bg=C_BG)
        self.root.withdraw()

        self.splash = None
        self.items = load_data()
        self.config = load_config()
        self.events = queue.Queue()
        self.notified = set()
        self.running = True
        self.lock = threading.RLock()
        self._timers = set()

        self._style()
        self._build()
        self.refresh()

        self._after(300, self.process_events)
        threading.Thread(target=self.notification_loop, daemon=True).start()
        self._after(5000, self._auto_update_tick)

    def _after(self, delay, func):
        """after()-Wrapper, damit beim Beenden alle Timer sauber abgemeldet werden."""
        holder = [None]

        def run():
            self._timers.discard(holder[0])
            try:
                func()
            except Exception:
                pass

        holder[0] = self.root.after(delay, run)
        self._timers.add(holder[0])
        return holder[0]

    # -- Fenster ------------------------------------------------------------
    def show(self):
        self.root.deiconify()
        self.root.lift()
        try:
            self.root.focus_force()
        except Exception:
            pass
        try:
            self.root.attributes("-alpha", 0.0)
            self._fade_window(0.0)
        except Exception:
            pass

    def _fade_window(self, alpha):
        if alpha >= 1.0:
            try:
                self.root.attributes("-alpha", 1.0)
            except Exception:
                pass
            return
        try:
            self.root.attributes("-alpha", alpha)
        except Exception:
            return
        self._after(18, lambda: self._fade_window(alpha + 0.1))

    def close(self):
        self.running = False
        for popup in list(NotificationPopup.active):
            popup.close()
        for timer in list(self._timers):
            try:
                self.root.after_cancel(timer)
            except Exception:
                pass
        self._timers.clear()
        try:
            self.root.quit()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass

    # -- Style --------------------------------------------------------------
    def _style(self):
        st = ttk.Style()
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure("Treeview", background=C_SURFACE, foreground=C_TEXT,
                     fieldbackground=C_SURFACE, rowheight=38, borderwidth=0,
                     font=("Segoe UI", 10))
        st.configure("Treeview.Heading", background="#1a2b45", foreground="#9fc8e8",
                     font=("Segoe UI", 9, "bold"), relief="flat", padding=(10, 10))
        st.map("Treeview", background=[("selected", "#145b82")],
               foreground=[("selected", "#ffffff")])
        st.configure("TCombobox", fieldbackground="#172943", background="#172943",
                     foreground="#ffffff")
        st.configure("TNotebook", background=C_BG, borderwidth=0)
        st.configure("TNotebook.Tab", background="#14243a", foreground="#a9bfd8",
                     padding=(20, 12), font=("Segoe UI", 9, "bold"))
        st.map("TNotebook.Tab", background=[("selected", "#087eaa")],
               foreground=[("selected", "white")])

    def label(self, parent, text, **kw):
        return tk.Label(parent, text=text, bg=kw.pop("bg", C_SURFACE),
                        fg=kw.pop("fg", "#dce7f5"),
                        font=kw.pop("font", ("Segoe UI", 10)), **kw)

    def button(self, parent, text, cmd, primary=False):
        return tk.Button(parent, text=text, command=cmd,
                         bg=C_ACCENT2 if primary else "#1c3b58", fg="white",
                         activebackground="#20a9c7", activeforeground="white",
                         relief="flat", bd=0, padx=15, pady=9,
                         font=("Segoe UI", 9, "bold"), cursor="hand2")

    def checkbox(self, parent, text, variable, command=None):
        return tk.Checkbutton(parent, text=text, variable=variable, command=command,
                              bg=C_SURFACE, fg="#cfe0f2", activebackground=C_SURFACE,
                              activeforeground=C_TEXT, selectcolor="#0b1a2c",
                              font=("Segoe UI", 9), anchor="w", bd=0,
                              highlightthickness=0, cursor="hand2")

    # -- Aufbau -------------------------------------------------------------
    def _build(self):
        top = tk.Frame(self.root, bg=C_HEADER, height=100)
        top.pack(fill="x")
        top.pack_propagate(False)

        self.header_canvas = tk.Canvas(top, height=4, bg=C_HEADER, highlightthickness=0)
        self.header_canvas.pack(side="bottom", fill="x")
        self.header_bar = self.header_canvas.create_rectangle(0, 0, 180, 4,
                                                              fill=C_ACCENT, outline="")
        try:
            from PIL import Image, ImageTk
            im = Image.open(resource_path("logo.png")).convert("RGBA")
            im.thumbnail((72, 72))
            self.logo_img = ImageTk.PhotoImage(im)
            tk.Label(top, image=self.logo_img, bg=C_HEADER).pack(
                side="left", padx=(20, 14), pady=10)
        except Exception:
            pass

        title = tk.Frame(top, bg=C_HEADER)
        title.pack(side="left", pady=18)
        self.label(title, "SHIFT ERRINERUNG", font=("Segoe UI", 19, "bold"),
                   bg=C_HEADER, fg="#f4f8ff").pack(anchor="w")
        self.label(title, "Deine Dienste im Blick. Keine Erinnerung verpassen.",
                   font=("Segoe UI", 9), bg=C_HEADER, fg=C_MUTED).pack(anchor="w")

        right = tk.Frame(top, bg=C_HEADER)
        right.pack(side="right", padx=22)
        self.label(right, "DESKTOP EDITION", bg=C_HEADER, fg="#55c8d7",
                   font=("Segoe UI", 8, "bold")).pack(anchor="e")
        self.version_label = self.label(right, "VERSION " + VERSION, bg=C_HEADER,
                                        fg=C_MUTED, font=("Segoe UI", 9))
        self.version_label.pack(anchor="e", pady=(4, 0))

        self.nb = ttk.Notebook(self.root)
        self.nb.pack(fill="both", expand=True, padx=20, pady=18)
        self.dashboard = tk.Frame(self.nb, bg=C_BG)
        self.manage = tk.Frame(self.nb, bg=C_BG)
        self.help = tk.Frame(self.nb, bg=C_BG)
        self.nb.add(self.dashboard, text="  ÜBERSICHT  ")
        self.nb.add(self.manage, text="  DIENSTE  ")
        self.nb.add(self.help, text="  EINSTELLUNGEN & HILFE  ")
        self._dashboard()
        self._manage()
        self._help()
        self.animate_header()

    def animate_header(self):
        if not self.root.winfo_exists():
            return
        width = max(self.root.winfo_width(), 900)
        self._bar_x = (getattr(self, "_bar_x", 0) + 18) % (width + 220)
        self.header_canvas.coords(self.header_bar, self._bar_x - 180, 0, self._bar_x, 4)
        self._after(35, self.animate_header)

    def _dashboard(self):
        hero = tk.Frame(self.dashboard, bg="#10243a", highlightthickness=1,
                        highlightbackground="#1d3d59")
        hero.pack(fill="x", pady=(2, 16))
        left = tk.Frame(hero, bg="#10243a")
        left.pack(side="left", fill="both", expand=True, padx=22, pady=18)
        self.label(left, "DEIN DIENSTPLAN", font=("Segoe UI", 9, "bold"),
                   bg="#10243a", fg="#4ec9d8").pack(anchor="w")
        self.label(left, "Alles bereit?", font=("Segoe UI", 21, "bold"),
                   bg="#10243a", fg="#f4f8ff").pack(anchor="w", pady=(4, 2))
        self.next_label = self.label(left, "Lade deine Dienste oder importiere eine .ser-Datei.",
                                     font=("Segoe UI", 10), bg="#10243a", fg="#9bb2cc")
        self.next_label.pack(anchor="w")
        status = tk.Frame(hero, bg="#10243a")
        status.pack(side="right", padx=26, pady=18)
        self.status_dot = tk.Canvas(status, width=18, height=18, bg="#10243a",
                                    highlightthickness=0)
        self.status_dot.pack(side="left", padx=(0, 8))
        self.status_circle = self.status_dot.create_oval(3, 3, 15, 15, fill=C_OK, outline="")
        self.label(status, "ERINNERUNGEN AKTIV", font=("Segoe UI", 8, "bold"),
                   bg="#10243a", fg="#b5d3e6").pack(side="left")
        self.pulse_on = True
        self.animate_status()

        cards = tk.Frame(self.dashboard, bg=C_BG)
        cards.pack(fill="x", pady=(0, 18))
        self.card_total = self._card(cards, "ALLE DIENSTE", "0", "#19a8c7")
        self.card_fdl = self._card(cards, "STELLWERKE · FDL", "0", C_WARN)
        self.card_tf = self._card(cards, "FAHRTEN · TF", "0", C_PURPLE)

        self.label(self.dashboard, "KOMMENDE DIENSTE", font=("Segoe UI", 10, "bold"),
                   bg=C_BG, fg=C_MUTED).pack(anchor="w", pady=(0, 8))
        cols = ("date", "time", "kind", "title", "place")
        self.tree = ttk.Treeview(self.dashboard, columns=cols, show="headings", height=11)
        for c, t, w in [("date", "DATUM", 110), ("time", "ZEIT", 140), ("kind", "ART", 90),
                        ("title", "DIENST", 350), ("place", "ORT / STRECKE", 260)]:
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w")
        self.tree.pack(fill="both", expand=True)
        self.label(self.dashboard,
                   "Erster Dienst des Tages: 30 Min. vorher · weitere Starts und alle Enden: 20 Min. vorher.\n"
                   "Benachrichtigungen erscheinen auch bei aktivem Windows-Modus „Nicht stören“.",
                   bg=C_BG, fg=C_DIM, font=("Segoe UI", 9), justify="left").pack(anchor="w", pady=12)

    def animate_status(self):
        if not self.root.winfo_exists():
            return
        self.pulse_on = not self.pulse_on
        color = C_OK if self.pulse_on else "#167e78"
        self.status_dot.itemconfig(self.status_circle, fill=color)
        self._after(850, self.animate_status)

    def _card(self, parent, name, value, accent):
        f = tk.Frame(parent, bg=C_SURFACE2, padx=18, pady=13,
                     highlightthickness=1, highlightbackground="#1c3854")
        f.pack(side="left", fill="x", expand=True, padx=(0, 10))
        tk.Frame(f, bg=accent, height=3).pack(fill="x", pady=(0, 10))
        self.label(f, name, bg=C_SURFACE2, fg="#91abc6",
                   font=("Segoe UI", 8, "bold")).pack(anchor="w")
        v = self.label(f, value, bg=C_SURFACE2, fg="#f4f8ff",
                       font=("Segoe UI", 24, "bold"))
        v.pack(anchor="w", pady=(3, 0))
        return v

    def _manage(self):
        bar = tk.Frame(self.manage, bg=C_BG)
        bar.pack(fill="x", pady=(2, 12))
        self.label(bar, "Dienste eintragen", font=("Segoe UI", 18, "bold"),
                   bg=C_BG, fg="white").pack(side="left")
        self.button(bar, "＋ Neuer Dienst", self.add_dialog, True).pack(side="right", padx=4)
        self.button(bar, ".ser importieren", self.import_ser).pack(side="right", padx=4)
        self.button(bar, ".ser exportieren", self.export_ser).pack(side="right", padx=4)
        cols = ("date", "kind", "title", "start", "end", "details")
        self.manage_tree = ttk.Treeview(self.manage, columns=cols, show="headings", height=15)
        for c, t, w in [("date", "Datum", 105), ("kind", "Art", 70), ("title", "Titel", 270),
                        ("start", "Beginn", 85), ("end", "Ende", 85),
                        ("details", "Ort / Strecke", 260)]:
            self.manage_tree.heading(c, text=t)
            self.manage_tree.column(c, width=w, anchor="w")
        self.manage_tree.pack(fill="both", expand=True)
        actions = tk.Frame(self.manage, bg=C_BG)
        actions.pack(fill="x", pady=12)
        self.button(actions, "Bearbeiten", self.edit_selected).pack(side="left", padx=(0, 8))
        self.button(actions, "Löschen", self.delete_selected).pack(side="left")

    def _help(self):
        wrap = tk.Frame(self.help, bg=C_BG)
        wrap.pack(fill="both", expand=True, padx=4, pady=4)
        self.label(wrap, "Einstellungen & Hilfe", font=("Segoe UI", 19, "bold"),
                   bg=C_BG, fg="white").pack(anchor="w", pady=(0, 10))

        card = tk.Frame(wrap, bg=C_SURFACE, padx=18, pady=14,
                        highlightthickness=1, highlightbackground=C_BORDER)
        card.pack(fill="x", pady=(0, 12))

        self.auto_var = tk.BooleanVar(value=bool(self.config.get("auto_update", True)))
        self.sound_var = tk.BooleanVar(value=bool(self.config.get("sound", True)))
        self.autostart_var = tk.BooleanVar(value=autostart_enabled()
                                           if is_frozen() else bool(self.config.get("autostart", False)))

        self.checkbox(card, "Updates automatisch prüfen, herunterladen und installieren",
                      self.auto_var, self._save_settings).pack(anchor="w", pady=2)
        self.checkbox(card, "Ton bei Erinnerungen abspielen",
                      self.sound_var, self._save_settings).pack(anchor="w", pady=2)
        self.checkbox(card, "Shift Errinerung mit Windows starten",
                      self.autostart_var, self._toggle_autostart).pack(anchor="w", pady=2)

        buttons = tk.Frame(card, bg=C_SURFACE)
        buttons.pack(fill="x", pady=(10, 0))
        self.button(buttons, "Jetzt nach Updates suchen",
                    lambda: self.check_update(manual=True)).pack(side="left", padx=(0, 8))
        self.button(buttons, "Benachrichtigung testen", self.test_notification).pack(side="left")

        txt = tk.Text(wrap, bg=C_SURFACE2, fg="#dce7f5", insertbackground="white",
                      relief="flat", wrap="word", font=("Segoe UI", 10), padx=16, pady=14)
        txt.pack(fill="both", expand=True)
        helptext = """ERINNERUNGEN
• Die früheste Aufgabe eines Tages löst eine Erinnerung 30 Minuten vor Beginn aus.
• Jeder weitere Dienstbeginn löst eine Erinnerung 20 Minuten vorher aus.
• Für jedes Dienstende gibt es eine Erinnerung 20 Minuten vorher.
• Bei gleichzeitig beginnenden Aufgaben werden die Hinweise zusammengefasst.

BENACHRICHTIGUNGEN BEI „NICHT STÖREN“
Windows-Toasts werden vom Fokusassistenten („Nicht stören“) unterdrückt.
Damit Erinnerungen trotzdem ankommen, zeigt Shift Errinerung eine eigene,
immer sichtbare Benachrichtigung oben rechts an. Diese ist unabhängig von den
Windows-Benachrichtigungseinstellungen. Mit „Benachrichtigung testen“ kannst du
es direkt prüfen – auch bei aktivem „Nicht stören“.

AUTOMATISCHE UPDATES
Beim Start und danach regelmäßig prüft die App GitHub Releases.
Ist eine neuere Version verfügbar, wird der Installer im Hintergrund geladen und
automatisch installiert; anschließend startet die App neu. Die Option oben kann
jederzeit deaktiviert werden.

FDL ODER TF?
• FDL = Stellwerksdienst. Trage Stellwerk/Bahnhof als Ort ein.
• TF = Fahrt. Trage Duty und Strecke ein.
• Titel ist frei wählbar, z. B. „Stellwerk BHBF“ oder „Duty 35 – OZ → AK“.

EIGENES .SER-FORMAT – VERSION 1
Eine .ser-Datei ist UTF-8-JSON. Die obersten Felder heißen:
  format: "shift-errinerung"
  version: 1
  shifts: Liste von Diensten

Jeder Dienst benötigt:
  date: "YYYY-MM-DD"
  type: "FDL" oder "TF"
  title: "Anzeigetitel"
  start: "HH:MM"
  end: "HH:MM"

Optionale Felder:
  id, location, route, notes

WICHTIG
• Liegt die Endzeit vor oder gleich der Startzeit, wird sie als Ende am Folgetag
  behandelt (z. B. 18:00–00:00).
• Importierte Dateien werden vor dem Speichern geprüft.
• Deine Einträge bleiben lokal auf diesem PC.
"""
        txt.insert("1.0", helptext)
        txt.configure(state="disabled")

    # -- Einstellungen ------------------------------------------------------
    def _save_settings(self):
        self.config["auto_update"] = bool(self.auto_var.get())
        self.config["sound"] = bool(self.sound_var.get())
        save_config(self.config)

    def _toggle_autostart(self):
        enabled = bool(self.autostart_var.get())
        try:
            set_autostart(enabled)
            self.config["autostart"] = enabled
            save_config(self.config)
        except Exception as exc:
            self.autostart_var.set(not enabled)
            messagebox.showerror("Autostart", f"Autostart konnte nicht geändert werden:\n{exc}")

    def test_notification(self):
        play_notification_sound() if self.config.get("sound", True) else None
        self.show_notification("Test-Erinnerung",
                               "Benachrichtigungen funktionieren – auch bei aktivem "
                               "Windows-Modus „Nicht stören“.",
                               C_OK)

    def show_notification(self, title, message, accent=C_ACCENT, timeout=15000):
        try:
            NotificationPopup(self.root, title, message, accent=accent,
                              timeout=timeout, on_open=self.show)
        except Exception:
            try:
                self.root.bell()
            except Exception:
                pass

    def notify(self, title, message, accent=C_ACCENT):
        """Thread-sicher: wird im Hauptthread als eigenes Fenster angezeigt."""
        self.events.put(("notify", title, message, accent))

    # -- Daten --------------------------------------------------------------
    def refresh(self):
        for tree in (self.tree, self.manage_tree):
            for i in tree.get_children():
                tree.delete(i)
        with self.lock:
            items = [dict(x) for x in self.items]
        sorted_items = sorted(items, key=lambda x: (x["date"], x["start"]))
        for x in sorted_items:
            detail = x.get("location") or x.get("route") or ""
            self.tree.insert("", "end", values=(x["date"], x["start"] + " – " + x["end"],
                                                x["type"], x["title"], detail))
            self.manage_tree.insert("", "end", iid=x["id"],
                                    values=(x["date"], x["type"], x["title"],
                                            x["start"], x["end"], detail))
        self.card_total.config(text=str(len(items)))
        self.card_fdl.config(text=str(sum(x["type"] == "FDL" for x in items)))
        self.card_tf.config(text=str(sum(x["type"] == "TF" for x in items)))

        now = datetime.now()
        upcoming = []
        for x in items:
            try:
                dt = parse_dt(x, "start")
                if dt >= now:
                    upcoming.append((dt, x))
            except Exception:
                pass
        if upcoming:
            dt, x = min(upcoming, key=lambda pair: pair[0])
            delta = dt - now
            if delta.total_seconds() < 3600:
                remaining = f"in {max(1, int(delta.total_seconds() // 60))} Min."
            elif delta.days:
                remaining = f"in {delta.days} Tag(en)"
            else:
                remaining = f"heute in {int(delta.total_seconds() // 3600)} Std."
            self.next_label.config(
                text=f"Nächster Dienst: {x['title']} · {dt.strftime('%d.%m.%Y %H:%M')} ({remaining})"
            )
        else:
            self.next_label.config(
                text="Noch keine kommenden Dienste. Lege einen Dienst an oder importiere eine .ser-Datei."
            )

    def add_dialog(self, item=None):
        win = tk.Toplevel(self.root)
        win.title("Dienst bearbeiten" if item else "Neuer Dienst")
        win.configure(bg="#10243a")
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()
        fields = {}
        values = {"type": (item or {}).get("type", "FDL"),
                  "date": (item or {}).get("date", date.today().isoformat()),
                  "title": (item or {}).get("title", ""),
                  "start": (item or {}).get("start", "18:00"),
                  "end": (item or {}).get("end", "20:00"),
                  "location": (item or {}).get("location", ""),
                  "route": (item or {}).get("route", ""),
                  "notes": (item or {}).get("notes", "")}
        rows = [("Art", "type"), ("Datum (JJJJ-MM-TT)", "date"), ("Titel", "title"),
                ("Start (HH:MM)", "start"), ("Ende (HH:MM)", "end"),
                ("Stellwerk / Ort", "location"), ("Strecke / Duty", "route"),
                ("Notiz", "notes")]
        for n, (label, key) in enumerate(rows):
            self.label(win, label, bg="#10243a").grid(row=n, column=0, sticky="w",
                                                      padx=16, pady=7)
            if key == "type":
                v = ttk.Combobox(win, values=["FDL", "TF"], state="readonly", width=32)
                v.set(values[key])
            else:
                v = tk.Entry(win, width=35, bg="#1b304a", fg="white",
                             insertbackground="white", relief="flat")
                v.insert(0, values[key])
            v.grid(row=n, column=1, padx=16, pady=7)
            fields[key] = v

        def get(k):
            return fields[k].get().strip()

        def save():
            x = {k: get(k) for k in values if k in fields}
            x["id"] = (item or {}).get("id", str(uuid.uuid4()))
            try:
                valid_item(x)
            except Exception as e:
                messagebox.showerror("Eingabe prüfen", str(e), parent=win)
                return
            with self.lock:
                if item:
                    self.items = [x if a["id"] == item["id"] else a for a in self.items]
                else:
                    self.items.append(x)
                save_data(self.items)
            self.refresh()
            win.destroy()

        self.button(win, "Speichern", save, True).grid(row=len(rows), column=1,
                                                       sticky="e", padx=16, pady=14)

    def selected(self):
        sel = self.manage_tree.selection()
        if not sel:
            messagebox.showinfo("Auswahl", "Bitte zuerst einen Dienst auswählen.")
            return None
        return next((x for x in self.items if x["id"] == sel[0]), None)

    def edit_selected(self):
        x = self.selected()
        if x:
            self.add_dialog(x.copy())

    def delete_selected(self):
        x = self.selected()
        if x and messagebox.askyesno("Löschen", f"„{x['title']}“ wirklich löschen?"):
            with self.lock:
                self.items = [a for a in self.items if a["id"] != x["id"]]
                save_data(self.items)
            self.refresh()

    def import_ser(self):
        path = filedialog.askopenfilename(filetypes=[("Shift Errinerung", "*.ser"),
                                                     ("JSON", "*.json")])
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if data.get("format") != "shift-errinerung" or data.get("version") != 1:
                raise ValueError("Unbekanntes Format oder nicht unterstützte Version.")
            incoming = []
            for raw in data.get("shifts", []):
                x = {k: raw.get(k, "") for k in
                     ("date", "type", "title", "start", "end", "location", "route", "notes")}
                x["id"] = str(uuid.uuid4())
                valid_item(x)
                incoming.append(x)
            if not incoming:
                raise ValueError("Die Datei enthält keine Dienste.")
            with self.lock:
                self.items.extend(incoming)
                save_data(self.items)
            self.refresh()
            messagebox.showinfo("Import erfolgreich", f"{len(incoming)} Dienst(e) importiert.")
        except Exception as e:
            messagebox.showerror("Import fehlgeschlagen", str(e))

    def export_ser(self):
        if not self.items:
            messagebox.showinfo("Export", "Es gibt noch keine Dienste.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".ser",
                                            filetypes=[("Shift Errinerung", "*.ser")],
                                            initialfile="Schichtplan.ser")
        if not path:
            return
        data = {"format": "shift-errinerung", "version": 1, "shifts": self.items}
        Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        messagebox.showinfo("Export", f"Datei gespeichert:\n{path}")

    # -- Erinnerungen -------------------------------------------------------
    def notification_loop(self):
        while self.running:
            try:
                with self.lock:
                    items = [dict(x) for x in self.items]
                now = datetime.now()
                grouped = {}
                starts_by_day = {}
                for x in items:
                    try:
                        starts_by_day.setdefault(x["date"], []).append(parse_dt(x, "start"))
                    except Exception:
                        pass
                for x in items:
                    try:
                        start = parse_dt(x, "start")
                        end = parse_dt(x, "end")
                    except Exception:
                        continue
                    first = min(starts_by_day.get(x["date"], [start])) == start
                    candidates = [(start - timedelta(minutes=30 if first else 20),
                                   "begin", x, 30 if first else 20),
                                  (end - timedelta(minutes=20), "end", x, 20)]
                    for when, kind, item, minutes in candidates:
                        key = f'{item["id"]}:{kind}:{when.isoformat()}'
                        delta = (when - now).total_seconds()
                        if key not in self.notified and -120 <= delta <= 15:
                            bucket = when.replace(second=0, microsecond=0)
                            grouped.setdefault(bucket, []).append((kind, item, key, minutes))
                for when, events in grouped.items():
                    lines = []
                    for kind, x, key, minutes in events:
                        action = "Beginnt" if kind == "begin" else "Endet"
                        detail = x.get("location") or x.get("route") or ""
                        line = f'{action} in {minutes} Min.: {x["title"]}'
                        if detail:
                            line += f' ({detail})'
                        lines.append(line)
                        self.notified.add(key)
                    self.notify("Dienst-Erinnerung", "\n".join(lines), C_ACCENT)
                if len(self.notified) > 400:
                    self.notified = set(list(self.notified)[-200:])
                time.sleep(8)
            except Exception:
                time.sleep(8)

    def process_events(self):
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                try:
                    if kind == "notify":
                        _, title, message, accent = event
                        if self.config.get("sound", True):
                            play_notification_sound()
                        self.show_notification(title, message, accent)
                    elif kind == "update_found":
                        _, latest, url = event
                        self._handle_update_found(latest, url)
                    elif kind == "update_ready":
                        _, path, latest = event
                        self._handle_update_ready(path, latest)
                    elif kind == "update_error":
                        _, msg = event
                        self.show_notification("Update fehlgeschlagen", msg, C_DANGER)
                    elif kind == "update_info":
                        _, msg = event
                        self.show_notification("Updates", msg, C_OK)
                except Exception:
                    pass
        except queue.Empty:
            pass
        if self.running:
            self._after(300, self.process_events)

    # -- Updates ------------------------------------------------------------
    def _auto_update_tick(self):
        if self.config.get("auto_update", True):
            self.check_update(manual=False)
        if self.running:
            self._after(30 * 60 * 1000, self._auto_update_tick)

    def check_update(self, manual=False):
        if not GITHUB_REPO or "/" not in GITHUB_REPO:
            if manual:
                self.notify("Updates", "Es ist kein GitHub-Repository hinterlegt.", C_WARN)
            return
        if not is_frozen():
            if manual:
                self.notify("Updates",
                            "Die Update-Prüfung ist nur in der installierten Version aktiv.",
                            C_WARN)
            return

        def worker():
            try:
                req = urllib.request.Request(
                    f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
                    headers={"User-Agent": f"{APP_NAME}/{VERSION}",
                             "Accept": "application/vnd.github+json"})
                with urllib.request.urlopen(req, timeout=8) as response:
                    release = json.loads(response.read().decode("utf-8"))
                latest = str(release.get("tag_name", "")).lstrip("vV")
                if not latest or version_tuple(latest) <= version_tuple(VERSION):
                    if manual:
                        self.events.put(("update_info",
                                         f"Du verwendest bereits die neueste Version ({VERSION})."))
                    return
                asset = next((a for a in release.get("assets", [])
                              if a.get("name") == UPDATE_ASSET), None)
                if not asset:
                    if manual:
                        self.events.put(("update_info",
                                         f"Version {latest} ist verfügbar, aber der Installer "
                                         "fehlt im Release."))
                    return
                self.events.put(("update_found", latest, asset["browser_download_url"]))
            except Exception as exc:
                if manual:
                    self.events.put(("update_info", f"Update-Prüfung nicht möglich: {exc}"))

        threading.Thread(target=worker, daemon=True).start()

    def _handle_update_found(self, latest, url):
        automatic = self.config.get("auto_update", True)
        if not automatic:
            if not messagebox.askyesno("Update verfügbar",
                                       f"Version {latest} ist verfügbar. Jetzt herunterladen?"):
                return
        self.show_notification("Update verfügbar",
                               f"Version {latest} wird im Hintergrund geladen …", C_ACCENT)
        threading.Thread(target=self._download_update, args=(latest, url),
                         daemon=True).start()

    def _download_update(self, latest, url):
        try:
            target = APP_DIR / f"update-{latest}.exe"
            req = urllib.request.Request(url, headers={"User-Agent": f"{APP_NAME}/{VERSION}"})
            with urllib.request.urlopen(req, timeout=60) as response, open(target, "wb") as fh:
                shutil.copyfileobj(response, fh)
            self.events.put(("update_ready", str(target), latest))
        except Exception as exc:
            self.events.put(("update_error", f"Download fehlgeschlagen: {exc}"))

    def _handle_update_ready(self, path, latest):
        automatic = self.config.get("auto_update", True)
        if not automatic:
            if not messagebox.askyesno("Update bereit",
                                       f"Version {latest} ist heruntergeladen. "
                                       "Jetzt installieren und neu starten?"):
                return
        self.show_notification("Update wird installiert",
                               f"Version {latest} wird jetzt installiert. "
                               "Die App startet anschließend neu.", C_OK)
        self._after(1500, lambda: self._run_installer(path))

    def _run_installer(self, path):
        try:
            subprocess.Popen([str(path), "/VERYSILENT", "/SUPPRESSMSGBOXES",
                              "/NORESTART", "/CLOSEAPPLICATIONS", "/FORCECLOSEAPPLICATIONS"])
            self._after(800, self.close)
        except Exception as exc:
            self.show_notification("Update fehlgeschlagen", str(exc), C_DANGER)


# ----------------------------------------------------------------------------
def main():
    enable_dpi_awareness()
    if not acquire_single_instance():
        try:
            root = tk.Tk()
            root.withdraw()
            messagebox.showinfo(APP_NAME, "Shift Errinerung läuft bereits.")
            root.destroy()
        except Exception:
            pass
        return
    root = tk.Tk()
    root.withdraw()
    try:
        root.iconbitmap(str(resource_path("app.ico")))
    except Exception:
        pass
    app = ShiftApp(root)
    app.splash = SplashScreen(root, app.show)
    root.protocol("WM_DELETE_WINDOW", app.close)
    root.mainloop()


if __name__ == "__main__":
    main()
