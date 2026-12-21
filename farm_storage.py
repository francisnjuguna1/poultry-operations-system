"""
================================================================================
START OF BATCH 1 OF 5: farm_storage.py
PROJECT:      Multi-Farm Poultry Management & Profit & Loss System
DESCRIPTION:  Handles dynamic multi-farm folder switching, JSON configuration,
              SQLite database schema & migrations, DD/MM/YYYY date parsing,
              exact integer egg/tray math, and live stock queries.
================================================================================
"""

import datetime as dt
import json
import os
import re
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FARMS_DIR = os.path.join(BASE_DIR, "farms")

# Active farm paths (updated dynamically when a farm is selected)
ACTIVE_FARM_DIR = os.path.join(FARMS_DIR, "triple_a_chicken_farm")
DB_FILE = os.path.join(ACTIVE_FARM_DIR, "farm_ledger.db")
CONFIG_FILE = os.path.join(ACTIVE_FARM_DIR, "farm_config.json")

DEFAULT_CONFIG = {
    "farm_name": "Triple A Chicken Farm",
    "active_birds": 820,
    "eggs_per_tray": 30,
    "default_tray_price_kes": 430.0,
    "target_production_pct": 75.0,
}

# ------------------------------------------------------------------------------
# SECTION 1: MULTI-FARM DIRECTORY & CONFIGURATION MANAGEMENT
# ------------------------------------------------------------------------------
def slugify_farm_name(name: str) -> str:
    """Convert a farm display name into a clean lowercase folder slug."""
    clean = re.sub(r"[^a-zA-Z0-9]+", "_", name.strip().lower()).strip("_")
    return clean or "default_farm"

def set_active_farm(farm_folder: str) -> dict:
    """Point DB_FILE and CONFIG_FILE to the selected farm sub-folder."""
    global ACTIVE_FARM_DIR, DB_FILE, CONFIG_FILE
    ACTIVE_FARM_DIR = os.path.join(FARMS_DIR, farm_folder)
    os.makedirs(ACTIVE_FARM_DIR, exist_ok=True)
    DB_FILE = os.path.join(ACTIVE_FARM_DIR, "farm_ledger.db")
    CONFIG_FILE = os.path.join(ACTIVE_FARM_DIR, "farm_config.json")
    init_db()
    return load_config()

def list_farms() -> list[tuple[str, str]]:
    """Return sorted list of (folder_name, display_farm_name) inside farms/."""
    os.makedirs(FARMS_DIR, exist_ok=True)
    farms = []
    for entry in sorted(os.listdir(FARMS_DIR)):
        full = os.path.join(FARMS_DIR, entry)
        if os.path.isdir(full):
            cfg_p = os.path.join(full, "farm_config.json")
            disp = entry.replace("_", " ").title()
            if os.path.exists(cfg_p):
                with open(cfg_p, "r", encoding="utf-8") as f:
                    disp = json.load(f).get("farm_name", disp)
            farms.append((entry, disp))
    return farms

def get_excel_output_path(cfg: dict) -> str:
    """Return clean per-farm Excel path inside the active farm folder."""
    safe_title = re.sub(r"[^a-zA-Z0-9]+", "_", cfg["farm_name"].strip()).strip("_")
    return os.path.join(ACTIVE_FARM_DIR, f"{safe_title}_Report.xls")

def load_config() -> dict:
    """Load active farm configuration from JSON, creating defaults if missing."""
    if not os.path.exists(CONFIG_FILE):
        save_config(DEFAULT_CONFIG)
        return DEFAULT_CONFIG.copy()
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    for k, v in DEFAULT_CONFIG.items():
        cfg.setdefault(k, v)
    return cfg

def save_config(cfg: dict) -> None:
    """Persist updated farm configuration to JSON."""
    os.makedirs(ACTIVE_FARM_DIR, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)

# ------------------------------------------------------------------------------
# SECTION 2: SQLITE DATABASE INITIALIZATION (MULTI-CAGE & BROKEN EGGS)
# ------------------------------------------------------------------------------
def get_connection() -> sqlite3.Connection:
    """Return an active SQLite connection to the active farm ledger."""
    return sqlite3.connect(DB_FILE)

def init_db() -> None:
    """Create core ledger tables and safely add multi-cage/broken columns if missing."""
    os.makedirs(ACTIVE_FARM_DIR, exist_ok=True)
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS collections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            log_date TEXT NOT NULL,
            old_cage_eggs INTEGER NOT NULL DEFAULT 0,
            new_cage_eggs INTEGER NOT NULL DEFAULT 0,
            eggs_collected INTEGER NOT NULL,
            old_cage_broken INTEGER NOT NULL DEFAULT 0,
            new_cage_broken INTEGER NOT NULL DEFAULT 0,
            broken_eggs INTEGER NOT NULL DEFAULT 0,
            mortality INTEGER NOT NULL DEFAULT 0,
            active_birds INTEGER NOT NULL,
            production_pct REAL NOT NULL,
            flock_status TEXT NOT NULL DEFAULT 'Normal',
            notes TEXT
        )
    """)

    cur.execute("PRAGMA table_info(collections)")
    existing_cols = {row[1] for row in cur.fetchall()}
    if "flock_status" not in existing_cols:
        cur.execute("ALTER TABLE collections ADD COLUMN flock_status TEXT NOT NULL DEFAULT 'Normal'")
    for col_name in ("old_cage_eggs", "new_cage_eggs", "old_cage_broken", "new_cage_broken", "broken_eggs"):
        if col_name not in existing_cols:
            cur.execute(f"ALTER TABLE collections ADD COLUMN {col_name} INTEGER NOT NULL DEFAULT 0")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sale_date TEXT NOT NULL,
            buyer TEXT NOT NULL,
            eggs_sold INTEGER NOT NULL,
            unit_price_per_tray REAL NOT NULL,
            total_sale REAL NOT NULL,
            paid REAL NOT NULL,
            balance_due REAL NOT NULL,
            overpayment_credit REAL NOT NULL DEFAULT 0,
            payment_method TEXT NOT NULL
        )
    """)

    cur.execute("PRAGMA table_info(sales)")
    if "overpayment_credit" not in {row[1] for row in cur.fetchall()}:
        cur.execute("ALTER TABLE sales ADD COLUMN overpayment_credit REAL NOT NULL DEFAULT 0")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exp_date TEXT NOT NULL,
            category TEXT NOT NULL,
            supplier_or_note TEXT,
            amount_kes REAL NOT NULL,
            paid_kes REAL NOT NULL DEFAULT 0,
            balance_due REAL NOT NULL DEFAULT 0
        )
    """)

    cur.execute("PRAGMA table_info(expenses)")
    exp_cols = {row[1] for row in cur.fetchall()}
    if "paid_kes" not in exp_cols:
        cur.execute("ALTER TABLE expenses ADD COLUMN paid_kes REAL NOT NULL DEFAULT 0")
        cur.execute("UPDATE expenses SET paid_kes = amount_kes")
    if "balance_due" not in exp_cols:
        cur.execute("ALTER TABLE expenses ADD COLUMN balance_due REAL NOT NULL DEFAULT 0")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS medications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            med_date TEXT NOT NULL,
            description TEXT NOT NULL,
            dosage TEXT,
            dosage_days INTEGER DEFAULT 0,
            next_dosage_date TEXT,
            comments TEXT
        )
    """)

    conn.commit()
    conn.close()

# ------------------------------------------------------------------------------
# SECTION 3: EXACT INTEGER EGG & TRAY MATH HELPERS
# ------------------------------------------------------------------------------
def format_trays(total_eggs: int, eggs_per_tray: int = 30) -> str:
    """Display exact trays + loose eggs alongside exact egg count."""
    sign = "-" if total_eggs < 0 else ""
    abs_eggs = abs(total_eggs)
    trays = abs_eggs // eggs_per_tray
    loose = abs_eggs % eggs_per_tray
    tray_word = "tray" if trays == 1 else "trays"
    egg_word = "egg" if loose == 1 else "eggs"
    return f"{sign}{trays} {tray_word} + {loose} {egg_word} ({total_eggs:,} eggs)"

def get_stock_eggs() -> int:
    """Return exact current physical saleable egg inventory on hand."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT COALESCE(SUM(eggs_collected), 0) FROM collections")
    collected = cur.fetchone()[0]
    cur.execute("SELECT COALESCE(SUM(eggs_sold), 0) FROM sales")
    sold = cur.fetchone()[0]
    conn.close()
    return int(collected - sold)

# ------------------------------------------------------------------------------
# SECTION 4: DATE PARSING (DD/MM/YYYY) & DAY-OF-WEEK DISPLAY
# ------------------------------------------------------------------------------
def format_date_display(iso_date: str) -> str:
    """Convert internal YYYY-MM-DD string into 'Wed 18/11/2026' display format."""
    if not iso_date:
        return ""
    d = dt.date.fromisoformat(iso_date)
    return d.strftime("%a %d/%m/%Y")

def parse_date(prompt_text: str) -> str:
    """Accept DD/MM/YYYY (or YYYY-MM-DD fallback), returning YYYY-MM-DD for SQLite."""
    today = dt.date.today()
    today_disp = today.strftime("%d/%m/%Y")
    raw = input(f"{prompt_text} [DD/MM/YYYY, Enter for {today_disp}]: ").strip()
    if not raw:
        return today.isoformat()
    if "/" in raw:
        day_s, month_s, year_s = raw.split("/")
        return dt.date(int(year_s), int(month_s), int(day_s)).isoformat()
    return dt.date.fromisoformat(raw).isoformat()

# ------------------------------------------------------------------------------
# SECTION 5: TRAYS + LOOSE EGGS INPUT HELPER (WITH AUTO-CONVERSION)
# ------------------------------------------------------------------------------
def prompt_trays_and_eggs(label: str, eggs_per_tray: int = 30) -> int:
    """Prompt for Full Trays + Loose Eggs, auto-converting 30+ loose eggs into trays."""
    trays_str = input(f"{label} - Full trays (Enter for 0): ").strip()
    loose_str = input(f"{label} - Loose eggs (Enter for 0): ").strip()

    trays = int(trays_str) if trays_str else 0
    loose = int(loose_str) if loose_str else 0

    if trays < 0 or loose < 0:
        raise ValueError("Trays and loose eggs cannot be negative.")

    total_eggs = (trays * eggs_per_tray) + loose
    if loose >= eggs_per_tray:
        print(f"  -> Auto-converted {loose} loose eggs: Total = {format_trays(total_eggs, eggs_per_tray)}")

    return total_eggs

prompt_egg_quantity = prompt_trays_and_eggs

"""
================================================================================
END OF BATCH 1 OF 5: farm_storage.py
================================================================================
"""


def prompt_int(prompt_text: str, default: int | None = None, min_val: int = 0) -> int:
    """Safely prompt for an integer, re-prompting on typos instead of crashing."""
    while True:
        raw = input(prompt_text).strip()
        if raw.lower() in ("cancel", "exit", "q"):
            raise ValueError("Operation cancelled by user.")
        if not raw and default is not None:
            return default
        try:
            val = int(raw)
            if val < min_val:
                print(f"  Invalid input: enter a whole number >= {min_val} (or type 'cancel').")
                continue
            return val
        except ValueError:
            print("  Invalid input: enter digits only (e.g., 5) or type 'cancel'.")


def prompt_float(prompt_text: str, default: float | None = None, min_val: float = 0.0) -> float:
    """Safely prompt for a decimal/currency amount, re-prompting on typos."""
    while True:
        raw = input(prompt_text).strip().replace(",", "")
        if raw.lower() in ("cancel", "exit", "q"):
            raise ValueError("Operation cancelled by user.")
        if not raw and default is not None:
            return default
        try:
            val = float(raw)
            if val < min_val:
                print(f"  Invalid input: enter an amount >= {min_val} (or type 'cancel').")
                continue
            return val
        except ValueError:
            print("  Invalid input: enter numbers only (e.g., 44000) or type 'cancel'.")
