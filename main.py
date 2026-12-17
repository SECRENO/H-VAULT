
# ============================================================
# H-VAULT
# HTC Hardware & Software Preservation Platform
# Version 0.1.4-indev
#
# New in this version:
# - Archive sorting and record totals
# - Case-insensitive archive search
# - Duplicate-content detection using SHA-256
# - More reliable file-change detection during hashing
# - Separate integrity results for missing, modified and inaccessible files
# - Expanded archive details and verification reports
# - SQLite indexes for common archive sorting operations
# - Improved path handling and input feedback
# - Backward-compatible database initialization
# ============================================================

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


def read_record_id():

    raw_id = input("Enter record ID: ").strip()

    try:
        return int(raw_id)

    except ValueError:
        print("Please enter a valid numeric ID.")
        return None


# ============================================================
# DEVICE CATALOGUE
# ============================================================

def display_devices(rows):

    if not rows:
        print("No devices found.")
        return

    print("\n{:<5} {:<26} {:<20}".format(
        "ID", "MODEL", "SERIES"
    ))

    print("-" * 55)

    for device in rows:

        print("{:<5} {:<26} {:<20}".format(
            device[0],
            device[1][:25],
            device[2][:19]
        ))

        if device[3]:
            print("      Notes:", device[3])

    print("\nRecords shown:", len(rows))


def show_devices():

    print("\n--- HTC DEVICE CATALOGUE ---")

    rows = fetch_all("""
        SELECT id, model, series, notes
        FROM devices
        ORDER BY model COLLATE NOCASE
    """)

    display_devices(rows)


def search_devices():

    print("\n--- DEVICE SEARCH ---")

    keyword = input(
        "Enter model, series or keyword: "
    ).strip()

    if not keyword:
        print("Search cancelled.")
        return

    pattern = "%" + keyword + "%"

    rows = fetch_all("""
        SELECT id, model, series, notes
        FROM devices
        WHERE model LIKE ?
           OR series LIKE ?
           OR notes LIKE ?
        ORDER BY model COLLATE NOCASE
    """, (pattern, pattern, pattern))

    display_devices(rows)


def add_device():

    print("\n--- ADD HTC DEVICE ---")

    model = input("Device model: ").strip()
    series = input("Device series: ").strip()
    notes = input("Notes: ").strip()

    if not model or not series:
        print("Model and series are required.")
        return

    try:

        execute_query("""
            INSERT INTO devices (model, series, notes)
            VALUES (?, ?, ?)
        """, (model, series, notes))

        print("Device added successfully.")

    except sqlite3.IntegrityError:
        print("That device model already exists.")


def edit_device():

    print("\n--- EDIT HTC DEVICE ---")

    device_id = read_record_id()

    if device_id is None:
        return

    device = fetch_one("""
        SELECT id, model, series, notes
        FROM devices
        WHERE id = ?
    """, (device_id,))

    if device is None:
        print("Device not found.")
        return

    print("Press Enter to keep a value unchanged.")

    model = input(
        "Model [{}]: ".format(device[1])
    ).strip() or device[1]

    series = input(
        "Series [{}]: ".format(device[2])
    ).strip() or device[2]

    notes = input(
        "Notes [{}]: ".format(device[3])
    ).strip() or device[3]

    try:

        execute_query("""
            UPDATE devices
            SET model = ?, series = ?, notes = ?
            WHERE id = ?
        """, (model, series, notes, device_id))

        print("Device updated successfully.")

    except sqlite3.IntegrityError:
        print("Another device already uses that model name.")


def delete_device():

    print("\n--- DELETE DEVICE RECORD ---")

    device_id = read_record_id()

    if device_id is None:
        return

    device = fetch_one("""
        SELECT id, model
        FROM devices
        WHERE id = ?
    """, (device_id,))

    if device is None:
        print("Device not found.")
        return

    print("Selected device:", device[1])

    confirmation = input(
        "Type YES to delete this record: "
    ).strip()

    if confirmation == "YES":

        execute_query(
            "DELETE FROM devices WHERE id = ?",
            (device_id,)
        )

        print("Device record deleted.")

    else:
        print("Deletion cancelled.")


# ============================================================
# ARCHIVE MANAGER — FILE HASHING
# ============================================================

def _file_signature(file_stat):
    """Return metadata used to detect changes while a file is being read."""
    return (
        file_stat.st_dev,
        file_stat.st_ino,
        file_stat.st_size,
        getattr(file_stat, "st_mtime_ns", int(file_stat.st_mtime * 1_000_000_000)),
        getattr(file_stat, "st_ctime_ns", int(file_stat.st_ctime * 1_000_000_000)),
    )


def calculate_sha256(file_path):
    """Calculate a SHA-256 checksum without loading the whole file into RAM."""
    hasher = hashlib.sha256()
    with open(file_path, "rb") as archive_file:
        while True:
            chunk = archive_file.read(1024 * 1024)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def calculate_sha256_stable(file_path):
    """Hash an open file and report whether its metadata stayed stable."""
    hasher = hashlib.sha256()

    with open(file_path, "rb") as archive_file:
        before = os.fstat(archive_file.fileno())

        while True:
            chunk = archive_file.read(1024 * 1024)
            if not chunk:
                break
            hasher.update(chunk)

        after = os.fstat(archive_file.fileno())

    # Also detect replacement of the pathname while the original handle
    # was being hashed.
    path_after = os.stat(file_path)
    stable = (
        _file_signature(before) == _file_signature(after)
        and _file_signature(after) == _file_signature(path_after)
    )
    return hasher.hexdigest(), after.st_size, stable


# ============================================================
# ARCHIVE MANAGER — DISPLAY AND SORTING
# ============================================================

ARCHIVE_SORT_OPTIONS = {
    "1": ("filename COLLATE NOCASE ASC", "Filename (A-Z)"),
    "2": ("category COLLATE NOCASE ASC, filename COLLATE NOCASE ASC", "Category"),
    "3": ("file_size DESC, filename COLLATE NOCASE ASC", "File size (largest first)"),
    "4": ("added_at DESC, filename COLLATE NOCASE ASC", "Registration date (newest first)"),
    "5": ("added_at ASC, filename COLLATE NOCASE ASC", "Registration date (oldest first)"),
}


def choose_archive_sort():
    print("\nSort archives by:")
    for number, (_, description) in ARCHIVE_SORT_OPTIONS.items():
        print("{}. {}".format(number, description))

    choice = input("Select sorting (1-5, default 1): ").strip() or "1"
    if choice not in ARCHIVE_SORT_OPTIONS:
        print("Invalid sorting choice. Using Filename (A-Z).")
        choice = "1"

    return ARCHIVE_SORT_OPTIONS[choice]


def display_archives(rows, total_count=None, sort_label=None):
    if not rows:
        print("No matching archive records found.")
        if total_count is not None:
            print("Matching records: 0")
        return

    if sort_label:
        print("Sorted by:", sort_label)

    print("\n{:<5} {:<25} {:<20} {:>12}".format(
        "ID", "FILENAME", "CATEGORY", "SIZE"
    ))
    print("-" * 68)

    for archive in rows:
        print("{:<5} {:<25} {:<20} {:>12}".format(
            archive[0],
            archive[1][:24],
            archive[2][:19],
            format_file_size(archive[3])
        ))
        print("      SHA256:", archive[4][:20] + "...")

    if total_count is None:
        total_count = len(rows)

    print("\nRecords shown: {} / {}".format(len(rows), total_count))


def show_archives():
    print("\n--- REGISTERED ARCHIVES ---")
    order_sql, sort_label = choose_archive_sort()

    rows = fetch_all("""
        SELECT id, filename, category, file_size, sha256
        FROM archives
        ORDER BY """ + order_sql
    )
    total_count = fetch_one("SELECT COUNT(*) FROM archives")[0]
    display_archives(rows, total_count, sort_label)


# ============================================================
# ARCHIVE MANAGER — REGISTER FILE
# ============================================================

def register_archive():
    print("\n--- REGISTER ARCHIVE FILE ---")
    file_path = clean_path(input("Enter the full file path: "))

    if not file_path:
        print("No file path entered.")
        return

    if not os.path.isfile(file_path):
        print("File not found or the path is not a regular file.")
        return

    file_path = os.path.abspath(file_path)
    existing = fetch_one("""
        SELECT id, filename
        FROM archives
        WHERE file_path = ?
    """, (file_path,))

    if existing is not None:
        print("This file is already registered.")
        print("Existing record ID:", existing[0])
        print("Registered filename:", existing[1])
        return

    print("\nAvailable categories:")
    for number, category_name in enumerate(ARCHIVE_CATEGORIES, start=1):
        print("{}. {}".format(number, category_name))

    category_choice = input("\nSelect a category (1-8): ").strip()
    try:
        category_number = int(category_choice)
        if not 1 <= category_number <= len(ARCHIVE_CATEGORIES):
            raise ValueError
        category = ARCHIVE_CATEGORIES[category_number - 1]
    except ValueError:
        print("Invalid category selection. Choose a number from 1 to 8.")
        return

    source_url = input("Original source URL (optional): ").strip()
    notes = input("Additional notes (optional): ").strip()

    try:
        print("\nCalculating SHA-256 checksum...")
        print("Large files are processed in 1 MB chunks to limit memory use.")
        checksum, file_size, stable = calculate_sha256_stable(file_path)

        if not stable:
            print("\nThe file changed or was replaced while hashing.")
            print("Registration cancelled to avoid saving an unreliable checksum.")
            return

        duplicate_rows = fetch_all("""
            SELECT id, filename, file_path, category
            FROM archives
            WHERE sha256 = ?
            ORDER BY id
        """, (checksum,))

        if duplicate_rows:
            print("\nWARNING: IDENTICAL CONTENT ALREADY REGISTERED")
            print("The SHA-256 checksum matches these existing record(s):")
            for duplicate in duplicate_rows:
                print("  ID {} | {} | {}".format(
                    duplicate[0], duplicate[1], duplicate[3]
                ))
                print("       {}".format(duplicate[2]))
            print("This appears to be the same file content at another location.")
            keep_duplicate = input(
                "Register this additional copy anyway? Type YES to continue: "
            ).strip()
            if keep_duplicate != "YES":
                print("Registration cancelled. Existing records were not changed.")
                return

        filename = os.path.basename(file_path)
        print("\n--- FILE INFORMATION ---")
        print("Filename:", filename)
        print("Category:", category)
        print("File path:", file_path)
        print("Size:", format_file_size(file_size))
        print("SHA-256:", checksum)

        confirmation = input("\nType YES to register this file: ").strip()
        if confirmation != "YES":
            print("Registration cancelled.")
            return

        execute_query("""
            INSERT INTO archives (
                file_path, filename, category, source_url,
                file_size, sha256, notes, added_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            file_path,
            filename,
            category,
            source_url,
            file_size,
            checksum,
            notes,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ))

        print("\nArchive registered successfully.")
        print("Record saved. Original file was not moved or modified.")

    except sqlite3.IntegrityError:
        print("This file path is already registered.")
    except (OSError, IOError) as error:
        print("File operation failed:", error)
    except sqlite3.Error as error:
        print("Database operation failed:", error)


# ============================================================
# ARCHIVE MANAGER — SEARCH
# ============================================================

def search_archives():
    print("\n--- ARCHIVE SEARCH ---")
    keyword = input("Enter filename, category or keyword: ").strip()

    if not keyword:
        print("Search cancelled: enter at least one search term.")
        return

    pattern = "%" + keyword + "%"
    order_sql, sort_label = choose_archive_sort()

    rows = fetch_all("""
        SELECT id, filename, category, file_size, sha256
        FROM archives
        WHERE filename LIKE ? COLLATE NOCASE
           OR category LIKE ? COLLATE NOCASE
           OR source_url LIKE ? COLLATE NOCASE
           OR notes LIKE ? COLLATE NOCASE
           OR file_path LIKE ? COLLATE NOCASE
        ORDER BY """ + order_sql,
        (pattern, pattern, pattern, pattern, pattern)
    )

    print("\nSearch term:", keyword)
    display_archives(rows, len(rows), sort_label)


# ============================================================
# ARCHIVE MANAGER — DETAILS
# ============================================================

def archive_details():
    print("\n--- ARCHIVE DETAILS ---")
    archive_id = read_record_id()
    if archive_id is None:
        return

    archive = fetch_one("""
        SELECT id, file_path, filename, category, source_url,
               file_size, sha256, notes, added_at
        FROM archives
        WHERE id = ?
    """, (archive_id,))

    if archive is None:
        print("Archive record not found.")
        return

    print("\nRecord ID:", archive[0])
    print("Filename:", archive[2])
    print("Category:", archive[3])
    print("File path:", archive[1])
    print("Registered size:", format_file_size(archive[5]))
    print("SHA-256:", archive[6])
    print("Source URL:", archive[4] or "Not provided")
    print("Notes:", archive[7] or "None")
    print("Date registered:", archive[8])

    if not os.path.exists(archive[1]):
        print("Local file status: MISSING")
    elif not os.path.isfile(archive[1]):
        print("Local file status: UNAVAILABLE (path is not a regular file)")
    else:
        try:
            current_size = os.path.getsize(archive[1])
            readable = os.access(archive[1], os.R_OK)
            print("Local file status: PRESENT")
            print("Current size:", format_file_size(current_size))
            print("Read access:", "AVAILABLE" if readable else "DENIED")
            if current_size != archive[5]:
                print("Size status: DIFFERENT FROM REGISTERED SIZE")
            else:
                print("Size status: MATCH")
        except OSError as error:
            print("Local file status: ERROR -", error)


# ============================================================
# ARCHIVE MANAGER — VERIFY INTEGRITY
# ============================================================

def verify_archive():
    print("\n--- SHA-256 INTEGRITY VERIFICATION ---")
    archive_id = read_record_id()
    if archive_id is None:
        return

    archive = fetch_one("""
        SELECT id, file_path, filename, file_size, sha256
        FROM archives
        WHERE id = ?
    """, (archive_id,))

    if archive is None:
        print("Archive record not found.")
        return

    file_path = archive[1]
    expected_size = archive[3]
    expected_checksum = archive[4]

    print("File:", archive[2])
    print("Registered size:", format_file_size(expected_size))

    if not os.path.exists(file_path):
        print("\nRESULT: MISSING")
        print("The registered file path cannot be found.")
        return

    if not os.path.isfile(file_path):
        print("\nRESULT: ERROR")
        print("The registered path does not point to a regular file.")
        return

    try:
        print("\nRecalculating SHA-256...")
        current_checksum, current_size, stable = calculate_sha256_stable(file_path)

        if not stable:
            print("\nRESULT: ERROR")
            print("The file changed or was replaced during verification.")
            print("The result is inconclusive; run verification again.")
            return

        size_matches = current_size == expected_size
        checksum_matches = current_checksum == expected_checksum

        print("\nCurrent size:", format_file_size(current_size))
        print("Size comparison:", "MATCH" if size_matches else "DIFFERENT")
        print("\nRegistered SHA-256:")
        print(expected_checksum)
        print("\nCurrent SHA-256:")
        print(current_checksum)
        print("\nChecksum comparison:", "MATCH" if checksum_matches else "DIFFERENT")

        if size_matches and checksum_matches:
            print("\nRESULT: MATCH")
            print("The file matches its registered size and SHA-256 checksum.")
        else:
            print("\nRESULT: MODIFIED")
            if not size_matches:
                print("- File size differs from the registered size.")
            if not checksum_matches:
                print("- SHA-256 differs from the registered checksum.")

    except (OSError, IOError, PermissionError) as error:
        print("\nRESULT: ERROR")
        print("The file could not be read or verified:", error)


# ============================================================
# ARCHIVE MANAGER — REMOVE RECORD
# ============================================================

def remove_archive_record():

    print("\n--- REMOVE ARCHIVE RECORD ---")

    archive_id = read_record_id()

    if archive_id is None:
        return

    archive = fetch_one("""
        SELECT id, filename, file_path
        FROM archives
        WHERE id = ?
    """, (archive_id,))

    if archive is None:
        print("Archive record not found.")
        return

    print("Selected file:", archive[1])
    print("\nWARNING:")
    print("This removes the database record only.")
    print("The actual file will NOT be deleted.")

    confirmation = input(
        "\nType DELETE to remove this record: "
    ).strip()

    if confirmation == "DELETE":

        execute_query(
            "DELETE FROM archives WHERE id = ?",
            (archive_id,)
        )

        print("Archive record removed.")
        print("Original file left untouched.")

    else:
        print("Operation cancelled.")


# ============================================================
# ARCHIVE MANAGER — MAIN MENU
# ============================================================

def archive_manager():

    while True:

        print("\n" + "=" * 52)
        print("                 ARCHIVE MANAGER")
        print("=" * 52)

        print("1. Register an existing file")
        print("2. View registered archives")
        print("3. Search archive records")
        print("4. View archive details")
        print("5. Verify file integrity")
        print("6. Remove an archive record")
        print("7. Return to main menu")

        choice = input(
            "\nSelect an option (1-7): "
        ).strip()

        if choice == "1":
            register_archive()

        elif choice == "2":
            show_archives()

        elif choice == "3":
            search_archives()

        elif choice == "4":
            archive_details()

        elif choice == "5":
            verify_archive()

        elif choice == "6":
            remove_archive_record()

        elif choice == "7":
            break

        else:
            print("Invalid option.")

        input("\nPress Enter to continue...")


# ============================================================
# ABOUT H-VAULT
# ============================================================

def show_about():

    device_count = fetch_one(
        "SELECT COUNT(*) FROM devices"
    )[0]

    archive_count = fetch_one(
        "SELECT COUNT(*) FROM archives"
    )[0]

    print("\n--- ABOUT H-VAULT ---")

    print("Project:", PROJECT_NAME)
    print("Version:", VERSION)

    print("Purpose: HTC hardware and software preservation.")

    print("Database: SQLite")
    print("Device records:", device_count)
    print("Registered archive records:", archive_count)

    print("Database file:", DATABASE_PATH)
    print("Archive folder:", ARCHIVES_DIRECTORY)


# ============================================================
# MAIN APPLICATION
# ============================================================

def show_header():

    print("\n" + "=" * 58)
    print("                       H-VAULT")
    print("       HTC Hardware & Software Preservation Platform")
    print("=" * 58)

    print("Version:", VERSION)


def main():

    try:
        initialize_database()

    except (OSError, sqlite3.Error) as error:

        print("H-VAULT could not initialize.")
        print("Error:", error)
        return

    print("\nDatabase initialized successfully.")

    while True:

        show_header()

        print("\n--- MAIN MENU ---")

        print("1. View HTC device catalogue")
        print("2. Search for an HTC device")
        print("3. Add a new HTC device")
        print("4. Edit an existing device")
        print("5. Delete a device record")
        print("6. Archive Manager")
        print("7. About H-VAULT")
        print("8. Exit")

        choice = input(
            "\nSelect an option (1-8): "
        ).strip()

        if choice == "1":
            show_devices()

        elif choice == "2":
            search_devices()

        elif choice == "3":
            add_device()

        elif choice == "4":
            edit_device()

        elif choice == "5":
            delete_device()

        elif choice == "6":
            archive_manager()

        elif choice == "7":
            show_about()

        elif choice == "8":

            print("\nH-VAULT is closing.")
            print("Your database records have been saved.")
            print("HTC preservation continues!")

            break

        else:
            print("\nInvalid option. Select 1 through 8.")

        input("\nPress Enter to return to the main menu...")


# ============================================================
# PROGRAM ENTRY POINT
# ============================================================

if __name__ == "__main__":

    try:
        main()

    except KeyboardInterrupt:
        print("\n\nH-VAULT stopped by keyboard interruption.")

    except sqlite3.Error as error:
        print("\nH-VAULT encountered a database error.")
        print("Details:", error)
        print("The application stopped to avoid continuing with unreliable database state.")
