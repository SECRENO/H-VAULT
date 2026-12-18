# H-VAULT - HTC Hardware & Software Preservation Platform
# Version 0.1.4-indev (desktop window edition)
# Standard library only. Python 3.8+.

import os
import sqlite3
import hashlib
from datetime import datetime


PROJECT_NAME = "H-VAULT"
VERSION = "0.1.4-indev"

# ------------------------------------------------------------
# PROJECT PATHS
# ------------------------------------------------------------

APP_DIRECTORY = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIRECTORY = os.path.dirname(APP_DIRECTORY)

DATABASE_DIRECTORY = os.path.join(
    PROJECT_DIRECTORY, "database"
)

ARCHIVES_DIRECTORY = os.path.join(
    PROJECT_DIRECTORY, "archives"
)

DATABASE_PATH = os.path.join(
    DATABASE_DIRECTORY, "devices.db"
)


# ------------------------------------------------------------
# STARTER DEVICE DATA
# ------------------------------------------------------------

STARTER_DEVICES = [
    ("HTC One (M7)", "HTC One",
     "HTC One flagship generation."),

    ("HTC One (M8)", "HTC One",
     "Successor to the HTC One M7."),

    ("HTC One (M9)", "HTC One",
     "Successor to the HTC One M8."),

    ("HTC 10", "HTC Flagship",
     "HTC flagship smartphone."),

    ("HTC U11", "HTC U",
     "Member of the HTC U series."),

    ("HTC U12+", "HTC U",
     "Member of the HTC U series."),

    ("HTC Desire 820", "HTC Desire",
     "Member of the HTC Desire family."),

    ("HTC Butterfly S", "HTC Butterfly",
     "Member of the HTC Butterfly family."),

    ("HTC Sensation", "HTC Sensation",
     "Classic HTC Android smartphone.")
]


ARCHIVE_CATEGORIES = [
    "Firmware",
    "Kernel Source",
    "Recovery",
    "Documentation",
    "Driver or Tool",
    "SDK or Sample Code",
    "Nandroid Backup",
    "Other"
]


# ------------------------------------------------------------
# DATABASE CONNECTION
# ------------------------------------------------------------

def get_connection():
    """Open a database connection with a predictable lock timeout."""
    connection = sqlite3.connect(DATABASE_PATH, timeout=15)
    connection.execute("PRAGMA busy_timeout = 15000")
    return connection


def initialize_database():

    os.makedirs(DATABASE_DIRECTORY, exist_ok=True)
    os.makedirs(ARCHIVES_DIRECTORY, exist_ok=True)

    connection = get_connection()

    try:

        # Device catalogue
        connection.execute("""
            CREATE TABLE IF NOT EXISTS devices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                model TEXT NOT NULL COLLATE NOCASE UNIQUE,
                series TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT ''
            )
        """)

        # Archive catalogue
        connection.execute("""
            CREATE TABLE IF NOT EXISTS archives (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_path TEXT NOT NULL COLLATE NOCASE UNIQUE,
                filename TEXT NOT NULL,
                category TEXT NOT NULL,
                source_url TEXT NOT NULL DEFAULT '',
                file_size INTEGER NOT NULL,
                sha256 TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                added_at TEXT NOT NULL
            )
        """)

        # Application settings
        connection.execute("""
            CREATE TABLE IF NOT EXISTS app_settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT NOT NULL
            )
        """)

        # Indexes support common archive sorting operations. These are
        # additive and do not alter existing 0.1.3 archive records.
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_archives_filename
            ON archives(filename COLLATE NOCASE)
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_archives_category
            ON archives(category COLLATE NOCASE)
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_archives_file_size
            ON archives(file_size)
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_archives_added_at
            ON archives(added_at)
        """)

        # Load starter devices only once.
        # This prevents deleted records from being
        # automatically restored on every restart.

        setting = connection.execute("""
            SELECT setting_value
            FROM app_settings
            WHERE setting_key = 'starter_devices_loaded'
        """).fetchone()

        if setting is None:

            count = connection.execute(
                "SELECT COUNT(*) FROM devices"
            ).fetchone()[0]

            if count == 0:
                connection.executemany("""
                    INSERT INTO devices (model, series, notes)
                    VALUES (?, ?, ?)
                """, STARTER_DEVICES)

            connection.execute("""
                INSERT INTO app_settings
                (setting_key, setting_value)
                VALUES ('starter_devices_loaded', '1')
            """)

        connection.commit()

    finally:
        connection.close()


# ------------------------------------------------------------
# DATABASE OPERATIONS
# ------------------------------------------------------------

def fetch_all(sql, parameters=()):

    connection = get_connection()

    try:
        cursor = connection.execute(sql, parameters)
        return cursor.fetchall()

    finally:
        connection.close()


def fetch_one(sql, parameters=()):

    connection = get_connection()

    try:
        cursor = connection.execute(sql, parameters)
        return cursor.fetchone()

    finally:
        connection.close()


def execute_query(sql, parameters=()):

    connection = get_connection()

    try:
        cursor = connection.execute(sql, parameters)
        connection.commit()
        return cursor.lastrowid

    finally:
        connection.close()


# ------------------------------------------------------------
# GENERAL UTILITIES
# ------------------------------------------------------------

def format_file_size(size):

    units = ["B", "KB", "MB", "GB", "TB"]
    size = float(size)

    for unit in units:

        if size < 1024 or unit == "TB":
            return "{:.2f} {}".format(size, unit)

        size = size / 1024

    return str(size) + " B"


def clean_path(path):
    """Normalize pasted paths from Windows Explorer, shells and terminals."""
    path = path.strip()

    # Windows Explorer commonly wraps copied paths in double quotes.
    # Accept single quotes too, and expand home/environment variables.
    if len(path) >= 2 and path[0] == path[-1] and path[0] in ('"', "'"):
        path = path[1:-1]

    path = os.path.expanduser(os.path.expandvars(path))
    return os.path.normpath(path)

def _file_signature(file_stat):
    """Return metadata used to detect changes while a file is being read."""
    return (
        file_stat.st_dev,
        file_stat.st_ino,
        file_stat.st_size,
        getattr(file_stat, "st_mtime_ns", int(file_stat.st_mtime * 1_000_000_000)),
        getattr(file_stat, "st_ctime_ns", int(file_stat.st_ctime * 1_000_000_000)),
    )

import json, queue, threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

THEMES = {
    "light": dict(bg="#f3f6f4", card="#ffffff", fg="#17211b", mute="#5d6b62", side="#0f3d25"),
    "dark": dict(bg="#121714", card="#1c2420", fg="#e8f0ea", mute="#93a398", side="#0a1f13"),
}
GREEN, LIT = "#1f8f4e", "#2fbf6b"
SETTINGS = {"theme": "light", "size": 10, "page": "Devices", "confirm_exit": True}
STATUS_COLORS = {"MATCH": "#1f8f4e", "MODIFIED": "#c77700", "MISSING": "#c0392b", "ERROR": "#8e44ad"}


def hash_file(path, cancel, progress):
    """Return (sha256, size, stable). Raises InterruptedError when cancelled."""
    hasher, done = hashlib.sha256(), 0
    with open(path, "rb") as handle:
        before = os.fstat(handle.fileno())
        while True:
            if cancel.is_set():
                raise InterruptedError("Hashing was cancelled.")
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            hasher.update(chunk)
            done += len(chunk)
            progress(done * 100.0 / max(before.st_size, 1))
        after = os.fstat(handle.fileno())
    latest = os.stat(path)
    stable = (_file_signature(before) == _file_signature(after)
              and (latest.st_size, latest.st_mtime) == (after.st_size, after.st_mtime))
    return hasher.hexdigest(), after.st_size, stable


def verify_row(row, cancel, progress):
    """row = (id, path, filename, size, sha256) -> (status, report)."""
    ident, path, name, size, checksum = row
    head = "#{} {}\n{}\n".format(ident, name, path)
    try:
        if not os.path.exists(path):
            return "MISSING", head + "The original file cannot be located."
        current, length, stable = hash_file(path, cancel, progress)
        if not stable:
            return "ERROR", head + "The file changed while being read. Run again."
        same_size, same_hash = length == size, current == checksum
        report = head + "Size: {} (registered {}, now {})\nSHA-256: {}\nRegistered: {}\nCurrent:    {}".format(
            "same" if same_size else "DIFFERENT", format_file_size(size), format_file_size(length),
            "same" if same_hash else "DIFFERENT", checksum, current)
        return ("MATCH" if same_size and same_hash else "MODIFIED"), report
    except InterruptedError:
        raise
    except OSError as error:
        return "ERROR", head + "Could not read the file: {}".format(error)


class HVault(tk.Tk):
    def __init__(self):
        super().__init__()
        self.settings = dict(SETTINGS)
        saved = fetch_one("SELECT setting_value FROM app_settings WHERE setting_key='gui'")
        if saved:
            try:
                self.settings.update(json.loads(saved[0]))
            except ValueError:
                pass
        self.title("{} {}".format(PROJECT_NAME, VERSION))
        self.geometry("1040x640")
        self.minsize(860, 520)
        self.events, self.cancel, self.busy = queue.Queue(), threading.Event(), False
        self.sort = {}
        self.page = self.settings["page"]
        self.build()
        self.protocol("WM_DELETE_WINDOW", self.quit_app)
        self.bind("<Control-f>", lambda e: self.page != "Settings" and self.search_box.focus_set())
        self.after(80, self.poll)

    # ---------- layout ----------
    def build(self):
        for child in self.winfo_children():
            child.destroy()
        self.c = c = THEMES.get(self.settings["theme"], THEMES["light"])
        size = self.settings["size"]
        self.font = ("Segoe UI", size)
        self.configure(bg=c["bg"])
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Treeview", background=c["card"], fieldbackground=c["card"], foreground=c["fg"],
                        font=self.font, rowheight=size * 3, borderwidth=0)
        style.configure("Treeview.Heading", background=GREEN, foreground="white", font=self.font + ("bold",))
        style.map("Treeview", background=[("selected", LIT)], foreground=[("selected", "black")])
        style.configure("TProgressbar", background=LIT, troughcolor=c["card"])
        side = tk.Frame(self, bg=c["side"], width=210)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Label(side, text=PROJECT_NAME, bg=c["side"], fg="white",
                 font=("Segoe UI", 20, "bold")).pack(pady=(22, 2))
        tk.Label(side, text="HTC preservation", bg=c["side"], fg="#9fd8b5", font=self.font).pack(pady=(0, 18))
        for page in ("Devices", "Browse Firmwares", "Settings"):
            button = self.button(side, page, lambda p=page: self.show(p))
            button.configure(bg=LIT if page == self.page else GREEN, pady=12)
            button.pack(fill="x", padx=14, pady=5)
        main = tk.Frame(self, bg=c["bg"])
        main.pack(side="left", fill="both", expand=True, padx=18, pady=14)
        self.status = tk.Label(main, anchor="w", bg=c["bg"], fg=c["mute"], font=self.font, text="Ready.")
        self.status.pack(side="bottom", fill="x")
        self.bar = ttk.Progressbar(main, maximum=100)
        self.bar.pack(side="bottom", fill="x", pady=6)
        tk.Label(main, text=self.page, anchor="w", bg=c["bg"], fg=c["fg"],
                 font=("Segoe UI", size + 10, "bold")).pack(fill="x")
        self.body = tk.Frame(main, bg=c["bg"])
        self.body.pack(fill="both", expand=True)
        {"Devices": self.devices_page, "Browse Firmwares": self.firmware_page,
         "Settings": self.settings_page}.get(self.page, self.devices_page)()

    def button(self, parent, text, command):
        return tk.Button(parent, text=text, command=command, bg=GREEN, fg="white", activebackground=LIT,
                         activeforeground="black", relief="flat", cursor="hand2", font=self.font, padx=12, pady=5)

    def show(self, page):
        if self.busy:
            return self.say("WARNING: wait for the current task or press Cancel.")
        self.page = page
        self.build()

    def say(self, text):
        self.status.configure(text=text)

    def toolbar(self, actions):
        row = tk.Frame(self.body, bg=self.c["bg"])
        row.pack(fill="x", pady=(8, 0))
        for text, command in actions:
            self.button(row, text, command).pack(side="left", padx=(0, 6))

    def table(self, columns, loader, actions, double):
        self.toolbar(actions)
        self.query = tk.StringVar()
        row = tk.Frame(self.body, bg=self.c["bg"])
        row.pack(fill="x", pady=8)
        tk.Label(row, text="Search", bg=self.c["bg"], fg=self.c["fg"], font=self.font).pack(side="left")
        self.search_box = tk.Entry(row, textvariable=self.query, font=self.font, bg=self.c["card"],
                                   fg=self.c["fg"], insertbackground=self.c["fg"], relief="flat")
        self.search_box.pack(side="left", fill="x", expand=True, padx=8, ipady=4)
        self.count = tk.Label(row, bg=self.c["bg"], fg=self.c["mute"], font=self.font)
        self.count.pack(side="right")
        frame = tk.Frame(self.body, bg=self.c["bg"])
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, columns=columns, show="headings", selectmode="browse")
        scroll = ttk.Scrollbar(frame, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        for index, name in enumerate(columns):
            self.tree.heading(name, text=name, command=lambda i=index: self.sort_by(i))
            self.tree.column(name, width=240 if index == 0 else 130)
        self.loader = loader
        self.query.trace_add("write", lambda *a: self.reload())
        self.tree.bind("<Double-1>", lambda e: self.tree.identify_row(e.y) and double())
        self.reload()

    def sort_by(self, index):
        previous = self.sort.get(self.page)
        self.sort[self.page] = (index, bool(previous and previous[0] == index and not previous[1]))
        self.reload()

    def reload(self):
        records = self.loader()  # (id, visible values, sort keys, searchable text)
        word = self.query.get().strip().casefold()
        found = [r for r in records if word in r[3].casefold()]
        index, reverse = self.sort.get(self.page, (0, False))
        found.sort(key=lambda r: r[2][index], reverse=reverse)
        self.tree.delete(*self.tree.get_children())
        for record in found:
            self.tree.insert("", "end", iid=str(record[0]), values=record[1])
        self.count.configure(text="{} of {}".format(len(found), len(records)))
        if not found:
            self.say("No results. Try a shorter word or clear the search." if records
                     else "Nothing here yet. Use the green Add button.")
        else:
            self.say("Click a column title to sort. Double-click a row to open it.")

    def selected(self):
        picked = self.tree.selection()
        if picked:
            return int(picked[0])
        self.say("WARNING: select a row first.")

    def window(self, title):
        top = tk.Toplevel(self, bg=self.c["bg"], padx=14, pady=14)
        top.title(title)
        top.transient(self)
        top.grab_set()
        return top

    def text_window(self, title, content):
        top = self.window(title)
        text = tk.Text(top, width=82, height=24, wrap="word", font=self.font, bg=self.c["card"],
                       fg=self.c["fg"], relief="flat", padx=12, pady=10)
        text.insert("1.0", content)
        text.configure(state="disabled")
        text.pack(fill="both", expand=True)
        self.button(top, "Close", top.destroy).pack(pady=(10, 0))

    def form(self, title, fields, save):
        """fields = [(label, value, choices or None)]; save(values) closes on True."""
        top = self.window(title)
        variables = []
        for number, (label, value, choices) in enumerate(fields):
            tk.Label(top, text=label, bg=self.c["bg"], fg=self.c["fg"], font=self.font).grid(
                row=number, column=0, sticky="w", pady=4)
            variable = tk.StringVar(value=value)
            if choices:
                widget = ttk.Combobox(top, textvariable=variable, values=choices, state="readonly", width=42)
            else:
                widget = tk.Entry(top, textvariable=variable, width=45, font=self.font)
            widget.grid(row=number, column=1, padx=8)
            variables.append(variable)

        def submit():
            if save([v.get().strip() for v in variables]):
                top.destroy()
        self.button(top, "Save", submit).grid(row=len(fields), column=1, sticky="e", pady=10)

    # ---------- devices ----------
    def devices_page(self):
        def load():
            rows = fetch_all("SELECT id, model, series, notes FROM devices")
            return [(r[0], r[1:], [v.casefold() for v in r[1:]], " ".join(r[1:])) for r in rows]
        self.table(("Model", "Series", "Notes"), load,
                   [("Add device", self.edit_device), ("Edit", lambda: self.open_device()),
                    ("Delete", self.delete_device)], self.open_device)

    def open_device(self):
        ident = self.selected()
        if ident:
            self.edit_device(ident)

    def edit_device(self, ident=None):
        old = fetch_one("SELECT model, series, notes FROM devices WHERE id=?", (ident,)) if ident else ("", "", "")

        def save(values):
            if not values[0] or not values[1]:
                messagebox.showwarning("Warning", "Model and series are required.")
                return False
            try:
                if ident:
                    execute_query("UPDATE devices SET model=?, series=?, notes=? WHERE id=?", values + [ident])
                else:
                    execute_query("INSERT INTO devices (model, series, notes) VALUES (?,?,?)", values)
            except sqlite3.Error as error:
                messagebox.showerror("Error", "Not saved (is the model already listed?)\n{}".format(error))
                return False
            self.reload()
            self.say("SUCCESS: device saved.")
            return True
        self.form("Edit device" if ident else "Add device",
                  [("Model", old[0], None), ("Series", old[1], None), ("Notes", old[2], None)], save)

    def delete_device(self):
        ident = self.selected()
        if ident and messagebox.askyesno("Warning", "Delete this device record?"):
            execute_query("DELETE FROM devices WHERE id=?", (ident,))
            self.reload()

    # ---------- firmware ----------
    def firmware_page(self):
        def load():
            rows = fetch_all("SELECT id, filename, category, file_size, added_at, source_url, notes, "
                             "file_path, sha256 FROM archives")
            return [(r[0], (r[1], r[2], format_file_size(r[3]), r[4]),
                     (r[1].casefold(), r[2].casefold(), r[3], r[4]),
                     " ".join(str(v) for v in r[1:])) for r in rows]
        self.table(("Filename", "Category", "Size", "Registered"), load,
                   [("Add file", self.add_file), ("Details", self.details), ("Verify", self.verify_one),
                    ("Verify all", self.verify_all), ("Export checksums", self.export),
                    ("Remove", self.remove), ("Cancel", self.cancel.set)], self.details)

    def run_task(self, label, work, done):
        if self.busy:
            return self.say("WARNING: another task is running.")
        self.busy = True
        self.cancel.clear()
        self.say(label)

        def worker():
            try:
                result = work(lambda p: self.events.put(("progress", p)))
                self.events.put(("done", lambda: done(result)))
            except Exception as error:
                message = "Stopped: {}".format(error)
                self.events.put(("done", lambda: self.say(message)))
        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        self.after(80, self.poll)  # first, so one failed callback never stops it
        while not self.events.empty():
            kind, value = self.events.get()
            if kind == "progress":
                self.bar["value"] = value
            else:
                self.busy = False
                self.bar["value"] = 0
                value()

    def add_file(self):
        if self.busy:
            return self.say("WARNING: another task is running.")
        path = filedialog.askopenfilename(title="Choose a file to preserve")
        if not path:
            return
        path = os.path.abspath(path)
        if fetch_one("SELECT 1 FROM archives WHERE file_path=?", (path,)):
            return messagebox.showwarning("Warning", "This file path is already registered.")
        self.run_task("Calculating SHA-256...", lambda p: hash_file(path, self.cancel, p),
                      lambda result: self.confirm_file(path, *result))

    def confirm_file(self, path, checksum, size, stable):
        if not stable:
            return messagebox.showerror("Error", "The file changed while hashing. Try again.")
        same = fetch_all("SELECT id, filename, file_path FROM archives WHERE sha256=?", (checksum,))
        note = "".join("\nID {}: {}\n{}".format(*r) for r in same)
        text = "{}\n{}\nSize: {}\nSHA-256: {}".format(os.path.basename(path), path,
                                                      format_file_size(size), checksum)
        if note:
            text += "\n\nWARNING: identical content is already registered:" + note
        if not messagebox.askyesno("Confirm registration", text + "\n\nRegister this file?"):
            return self.say("Registration cancelled.")

        def save(values):
            try:
                execute_query("INSERT INTO archives (file_path, filename, category, source_url, file_size, "
                              "sha256, notes, added_at) VALUES (?,?,?,?,?,?,?,?)",
                              (path, os.path.basename(path), values[0], values[1], size, checksum, values[2],
                               datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
            except sqlite3.Error as error:
                messagebox.showerror("Error", str(error))
                return False
            self.reload()
            self.say("SUCCESS: file registered. The original was not moved or changed.")
            return True
        self.form("File information", [("Category", "Firmware", ARCHIVE_CATEGORIES),
                                       ("Source URL", "", None), ("Notes", "", None)], save)

    def details(self):
        ident = self.selected()
        if not ident:
            return
        r = fetch_one("SELECT filename, category, file_path, file_size, sha256, source_url, notes, added_at "
                      "FROM archives WHERE id=?", (ident,))
        exists = os.path.isfile(r[2])
        access = "DENIED"
        if exists:
            try:
                with open(r[2], "rb") as handle:
                    handle.read(1)
                access = "AVAILABLE"
            except OSError:
                pass
        self.text_window("Archive #{}".format(ident), (
            "FILE\n{}\n{}\n\nCATEGORY\n{}\n\nREGISTERED SIZE\n{}\n\nSHA-256\n{}\n\nSTATUS\nExists: {}\n"
            "Read access: {}\n\nSOURCE\n{}\n\nNOTES\n{}\n\nADDED\n{}").format(
                r[0], r[2], r[1], format_file_size(r[3]), r[4], "YES" if exists else "NO", access,
                r[5] or "Not provided", r[6] or "None", r[7]))

    def verify(self, rows):
        def work(progress):
            results = []
            for number, row in enumerate(rows):
                results.append(verify_row(row, self.cancel,
                                          lambda p: progress((number * 100 + p) / len(rows))))
            return results

        def done(results):
            totals = {s: sum(1 for r in results if r[0] == s) for s in STATUS_COLORS}
            summary = "   ".join("{}: {}".format(k, v) for k, v in totals.items())
            self.say("Verification finished.  " + summary)
            self.text_window("Verification report", summary + "\n\n" + "\n\n".join(
                "RESULT: {}\n{}".format(*r) for r in results))
        self.run_task("Verifying {} file(s)...".format(len(rows)), work, done)

    def verify_one(self):
        ident = self.selected()
        if ident:
            self.verify(fetch_all("SELECT id, file_path, filename, file_size, sha256 FROM archives WHERE id=?",
                                  (ident,)))

    def verify_all(self):
        rows = fetch_all("SELECT id, file_path, filename, file_size, sha256 FROM archives ORDER BY id")
        if rows:
            self.verify(rows)
        else:
            self.say("Nothing to verify yet.")

    def export(self):
        rows = fetch_all("SELECT sha256, filename FROM archives ORDER BY filename")
        if not rows:
            return self.say("Nothing to export yet.")
        target = filedialog.asksaveasfilename(initialfile="SHA256SUMS.txt", defaultextension=".txt")
        if target:
            try:
                with open(target, "w", encoding="utf-8", newline="\n") as handle:
                    handle.writelines("{}  {}\n".format(*r) for r in rows)
                self.say("SUCCESS: {} checksums exported.".format(len(rows)))
            except OSError as error:
                messagebox.showerror("Error", str(error))

    def remove(self):
        ident = self.selected()
        if ident and not self.busy and messagebox.askyesno(
                "Warning", "Remove this record?\nThe actual file will NOT be deleted."):
            execute_query("DELETE FROM archives WHERE id=?", (ident,))
            self.reload()

    # ---------- settings ----------
    def settings_page(self):
        theme = tk.StringVar(value=self.settings["theme"])
        size = tk.IntVar(value=self.settings["size"])
        start = tk.StringVar(value=self.settings["page"])
        confirm = tk.BooleanVar(value=self.settings["confirm_exit"])

        def apply():
            self.settings.update(theme=theme.get(), size=size.get(), page=start.get(), confirm_exit=confirm.get())
            execute_query("INSERT OR REPLACE INTO app_settings VALUES ('gui', ?)", (json.dumps(self.settings),))
            self.build()
            self.say("SUCCESS: settings saved.")

        card = tk.Frame(self.body, bg=self.c["card"], padx=20, pady=16)
        card.pack(fill="x", pady=12)
        for number, (label, variable, choices) in enumerate((
                ("Theme", theme, ("light", "dark")), ("Text size", size, (9, 10, 11, 12)),
                ("Open on startup", start, ("Devices", "Browse Firmwares")))):
            tk.Label(card, text=label, bg=self.c["card"], fg=self.c["fg"], font=self.font).grid(
                row=number, column=0, sticky="w", pady=6)
            ttk.Combobox(card, textvariable=variable, values=choices, state="readonly").grid(
                row=number, column=1, padx=16)
        tk.Checkbutton(card, text="Ask before closing", variable=confirm, bg=self.c["card"], fg=self.c["fg"],
                       selectcolor=self.c["card"], activebackground=self.c["card"], font=self.font).grid(
                           row=3, column=0, columnspan=2, sticky="w")
        self.toolbar([("Save settings", apply), ("Back up database", self.backup), ("About", self.about)])

    def backup(self):
        target = filedialog.asksaveasfilename(initialfile="devices-backup.db", defaultextension=".db")
        if not target:
            return
        if os.path.abspath(target) == os.path.abspath(DATABASE_PATH):
            return messagebox.showwarning("Warning", "Choose a different file from the live database.")
        source, copy = get_connection(), sqlite3.connect(target)
        try:
            source.backup(copy)
            self.say("SUCCESS: database backed up.")
        except sqlite3.Error as error:
            messagebox.showerror("Error", str(error))
        finally:
            source.close()
            copy.close()

    def about(self):
        devices = fetch_one("SELECT COUNT(*) FROM devices")[0]
        files = fetch_one("SELECT COUNT(*) FROM archives")[0]
        self.text_window("About H-VAULT", ABOUT.format(VERSION, devices, files, DATABASE_PATH))

    def quit_app(self):
        if self.settings["confirm_exit"] or self.busy:
            if not messagebox.askyesno("H-VAULT", "Close H-VAULT? Saved records are kept."):
                return
        self.cancel.set()
        self.destroy()


ABOUT = """H-VAULT
HTC Hardware & Software Preservation Platform
Version {0}

WHY IT EXISTS
HTC shaped the early years of Android: metal bodies, BoomSound speakers, HTC Sense, and a community that unlocked, flashed and rebuilt its phones for years past their official life. Much of what made that possible is fragile. Download pages close, file hosts expire, forum links rot, and a firmware package that one person needs to revive a bootlooping phone may survive on only one forgotten hard drive. HTCdev, the home of HTC bootloader unlocking, is scheduled to close on 31 December 2026. H-VAULT exists so that this history is collected, described and kept trustworthy.

WHAT IT DOES
The device catalogue records HTC models and your notes about them. Browse Firmwares keeps a record of firmware, kernel sources, recoveries, documentation, drivers, tools, SDKs and Nandroid backups. Each file gets a SHA-256 fingerprint, so copies are recognized even under another name, and any later change can be detected.

HOW TO READ A REPORT
MATCH means the file equals its registered state. MODIFIED means its size or checksum differs. MISSING means it cannot be found. ERROR means the check could not be completed.

A matching checksum proves a file is unchanged since registration. It does not prove the file is official or safe to flash. Always record where a file came from, check that it fits your exact model and CID, and keep a second copy on another drive.

YOUR DATA
H-VAULT works offline. It never moves, edits or deletes your files; removing a record only removes the record.

Device records: {1}
Registered files: {2}
Database: {3}
"""


if __name__ == "__main__":
    try:
        initialize_database()
        HVault().mainloop()
    except (OSError, sqlite3.Error) as error:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("H-VAULT", "H-VAULT hit a problem and stopped:\n{}".format(error))
