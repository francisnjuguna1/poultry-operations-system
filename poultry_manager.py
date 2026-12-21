"""
================================================================================
MODULE:       poultry_manager.py
PROJECT:      Multi-Farm Poultry Management System5

DESCRIPTION:  Main application entry point, active farm selector, setup wizard,
              and interactive operations menu loop.
================================================================================
"""

import datetime as dt

from farm_excel import export_native_excel
from farm_logging import (
    log_collection,
    log_expense,
    log_medication,
    log_sale,
    manage_records,
    print_live_financial_pulse,
    settle_credit,
    settle_expense,
)
from farm_reports import generate_report
from farm_storage import (
    format_date_display,
    format_trays,
    get_stock_eggs,
    init_db,
    list_farms,
    load_config,
    parse_date,
    save_config,
    set_active_farm,
    slugify_farm_name,
)


def create_new_farm() -> dict | None:
    """Interactive setup wizard for initializing a new isolated farm database."""
    print("\n" + "=" * 68)
    print("  NEW FARM SETUP WIZARD")
    print("=" * 68)

    farm_name = input("Farm Name (e.g., Kandara Layer Farm): ").strip()
    if not farm_name:
        print("Farm name cannot be empty.")
        return None

    owner_name = input("Owner / Manager Name: ").strip() or "Farm Manager"

    while True:
        raw_birds = input("Initial Flock Size (total active birds): ").strip()
        if raw_birds.isdigit() and int(raw_birds) >= 0:
            total_birds = int(raw_birds)
            break
        print("Please enter a valid whole number (0 or more).")

    while True:
        raw_price = input("Default Price per Tray (KES) [Enter for 430]: ").strip()
        if not raw_price:
            default_tray_price = 430.0
            break
        try:
            default_tray_price = float(raw_price)
            if default_tray_price > 0:
                break
        except ValueError:
            pass
        print("Please enter a valid positive number.")

    while True:
        raw_target = input("Target Hen-Day Production % [Enter for 75]: ").strip()
        if not raw_target:
            target_hen_day_pct = 75.0
            break
        try:
            target_hen_day_pct = float(raw_target)
            if 0 < target_hen_day_pct <= 100:
                break
        except ValueError:
            pass
        print("Please enter a percentage between 1 and 100.")

    folder_slug = slugify_farm_name(farm_name)
    cfg = set_active_farm(folder_slug)
    cfg.update(
        {
            "farm_name": farm_name,
            "owner_name": owner_name,
            "active_birds": total_birds,
            "eggs_per_tray": 30,
            "default_tray_price": default_tray_price,
            "target_production_pct": target_hen_day_pct,
        }
    )
    save_config(cfg)
    init_db()
    print(f"\nInitialized isolated database for '{farm_name}' (farms\\{folder_slug}\\).")
    return cfg


def select_farm() -> dict | None:
    """Display active farm selector menu and initialize selected database."""
    while True:
        farms = list_farms()
        print("\n" + "=" * 68)
        print("  MULTI-FARM POULTRY MANAGEMENT SYSTEM  |  SELECT ACTIVE FARM")
        print("=" * 68)
        for idx, (_, display_name) in enumerate(farms, start=1):
            print(f"  {idx}. {display_name}")
        add_idx = len(farms) + 1
        print(f"  {add_idx}. + Add New Farm")
        print("  0. Exit")
        print("-" * 68)

        raw = input(f"Select farm (0-{add_idx}): ").strip()
        if raw == "0":
            return None

        if raw.isdigit():
            choice = int(raw)
            if 1 <= choice <= len(farms):
                folder_slug, _ = farms[choice - 1]
                cfg = set_active_farm(folder_slug)
                init_db()
                return cfg
            if choice == add_idx:
                cfg = create_new_farm()
                if cfg is not None:
                    return cfg

        print("Invalid selection. Please try again.")


def update_farm_settings(cfg: dict) -> dict:
    """Allow updating flock count, default tray price, or target lay percentage."""
    print("\n--- UPDATE FARM SETTINGS (Press Enter to keep current value) ---")
    print(f"Current Farm Name:        {cfg.get('farm_name', 'Farm')}")
    print(f"Current Active Birds:     {cfg.get('active_birds', 0)}")
    print(f"Current Tray Price (KES): {cfg.get('default_tray_price', 430.0)}")
    print(f"Current Target Lay %:     {cfg.get('target_production_pct', 75.0)}%")

    new_name = input("New Farm Name: ").strip()
    if new_name:
        cfg["farm_name"] = new_name

    new_birds = input("New Active Bird Count: ").strip()
    if new_birds.isdigit() and int(new_birds) >= 0:
        cfg["total_birds"] = int(new_birds)

    new_price = input("New Default Tray Price (KES): ").strip()
    if new_price:
        try:
            val = float(new_price)
            if val > 0:
                cfg["default_tray_price"] = val
        except ValueError:
            print("Invalid price ignored.")

    new_target = input("New Target Hen-Day %: ").strip()
    if new_target:
        try:
            val = float(new_target)
            if 0 < val <= 100:
                cfg["target_hen_day_pct"] = val
        except ValueError:
            print("Invalid percentage ignored.")

    save_config(cfg)
    print("Farm settings saved.")
    return load_config()


def run_reports_menu(cfg: dict) -> None:
    """Sub-menu for Daily, Weekly, Monthly, or Custom Profit & Loss reports."""
    today = dt.date.today()
    while True:
        print("\n" + "-" * 68)
        print("  PROFIT & LOSS / PERFORMANCE REPORTS")
        print("-" * 68)
        print("  1. Today's Summary")
        print("  2. Last 7 Days (Weekly Summary)")
        print("  3. Current Month Summary")
        print("  4. Custom Date Range")
        print("  0. Back to Main Menu")
        print("-" * 68)

        choice = input("Select report (0-4): ").strip()
        if choice == "0":
            return
        elif choice == "1":
            iso = today.isoformat()
            generate_report(iso, iso, f"DAILY REPORT ({format_date_display(iso)})", cfg)
        elif choice == "2":
            start = (today - dt.timedelta(days=6)).isoformat()
            end = today.isoformat()
            generate_report(
                start,
                end,
                f"WEEKLY REPORT ({format_date_display(start)} to {format_date_display(end)})",
                cfg,
            )
        elif choice == "3":
            start = today.replace(day=1).isoformat()
            end = today.isoformat()
            generate_report(
                start,
                end,
                f"MONTHLY REPORT ({today.strftime('%B %Y')})",
                cfg,
            )
        elif choice == "4":
            start = parse_date("Start Date (YYYY-MM-DD or DD/MM/YYYY): ")
            end = parse_date("End Date (YYYY-MM-DD or DD/MM/YYYY): ")
            if start > end:
                start, end = end, start
            generate_report(
                start,
                end,
                f"CUSTOM REPORT ({format_date_display(start)} to {format_date_display(end)})",
                cfg,
            )
        else:
            print("Invalid option.")


def main() -> None:
    cfg = select_farm()
    if cfg is None:
        print("Session closed.")
        return

    while True:
        cfg = load_config()
        today_iso = dt.date.today().isoformat()
        stock_eggs = get_stock_eggs()
        eggs_per_tray = int(cfg.get("eggs_per_tray", 30))

        print("\n" + "=" * 68)
        print(f"  {cfg.get('farm_name', 'POULTRY FARM').upper()}  |  Stock: {format_trays(stock_eggs, eggs_per_tray)}")
        print("=" * 68)
        print_live_financial_pulse(today_iso)
        print("-" * 68)
        print("  1. Log Egg Collection & Mortality")
        print("  2. Log Egg Sale (Cash / M-Pesa / Credit)")
        print("  3. Settle Customer Credit / Debt")
        print("  4. Log Farm Expense (Feed / Vet / Labor / Other)")
        print("  5. Settle Unpaid Labor / Supplier Bills")
        print("  6. Log Medication / Vaccination Schedule")
        print("  7. View Profit & Loss Reports (Daily / Weekly / Monthly)")
        print("  8. Export Multi-Sheet Excel Workbook (.xls)")
        print("  9. Edit or Delete Past Records")
        print(" 10. Update Farm Settings (Birds / Price / Target %)")
        print(" 11. Switch Active Farm / Add New Farm")
        print("  0. Exit")
        print("-" * 68)

        choice = input("Select option (0-11): ").strip()
        try:
            if choice == "1":
                log_collection(cfg)
            elif choice == "2":
                log_sale(cfg)
            elif choice == "3":
                settle_credit(cfg)
            elif choice == "4":
                log_expense()
            elif choice == "5":
                settle_expense()
            elif choice == "6":
                log_medication()
            elif choice == "7":
                run_reports_menu(cfg)
            elif choice == "8":
                export_native_excel(cfg)
            elif choice == "9":
                manage_records(cfg)
            elif choice == "10":
                cfg = update_farm_settings(cfg)
            elif choice == "11":
                new_cfg = select_farm()
                if new_cfg is not None:
                    cfg = new_cfg
            elif choice == "0":
                print("Session closed.")
                break
            else:
                print("Invalid option. Enter a number between 0 and 11.")
        except Exception as exc:
            print(f"\nOperation error: {exc}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nSession interrupted by user. Closed safely.")
