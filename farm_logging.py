"""
================================================================================
START OF BATCH 2 OF 5: farm_logging.py
PROJECT:      Kandara Layer Farm - Poultry Management & Profit & Loss System
DESCRIPTION:  Daily multi-cage collection + broken egg logging, sales/credit/
              home use, customer debt settlement, feeds/expenses (with mandatory
              'Other' reason), medications, instant financial pulse, and batch
              record deletion.
================================================================================
"""

import datetime as dt
from farm_storage import (
    format_date_display,
    format_trays,
    get_connection,
    get_stock_eggs,
    parse_date,
    prompt_int,
    prompt_float,
    prompt_trays_and_eggs,
    save_config,
)

# ------------------------------------------------------------------------------
# HELPER: INSTANT FINANCIAL PULSE (DAILY CASH + 7-DAY RUNNING PROFIT & LOSS)
# ------------------------------------------------------------------------------
def print_live_financial_pulse(ref_date: str) -> None:
    """Display clean aligned daily cash & 7-day running Profit & Loss after any transaction."""
    end_d = dt.date.fromisoformat(ref_date)
    start_d = end_d - dt.timedelta(days=6)

    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        "SELECT COALESCE(SUM(total_sale), 0), COALESCE(SUM(paid), 0) FROM sales WHERE sale_date = ?",
        (ref_date,),
    )
    day_billed, day_cash = cur.fetchone()

    cur.execute(
        "SELECT COALESCE(SUM(total_sale), 0) FROM sales WHERE sale_date BETWEEN ? AND ?",
        (start_d.isoformat(), ref_date),
    )
    wk_sales = cur.fetchone()[0]

    cur.execute(
        "SELECT COALESCE(SUM(amount_kes), 0) FROM expenses WHERE exp_date BETWEEN ? AND ?",
        (start_d.isoformat(), ref_date),
    )
    wk_exp = cur.fetchone()[0]

    cur.execute("SELECT COALESCE(SUM(balance_due), 0) FROM sales WHERE balance_due > 0")
    all_credit = cur.fetchone()[0]
    conn.close()

    wk_pl = wk_sales - wk_exp
    tag = "NET PROFIT" if wk_pl >= 0 else "NET LOSS"

    print("\n+" + "-" * 70 + "+")
    print(f"| DAILY & WEEKLY FINANCIAL PULSE  |  Date: {format_date_display(ref_date):<27} |")
    print("+" + "-" * 70 + "+")
    print(f"  Today's Billed Sales        : KES {day_billed:>12,.2f}")
    print(f"  Today's Cash Collected      : KES {day_cash:>12,.2f}")
    print(f"  7-Day Running Profit & Loss : KES {wk_pl:>12,.2f}  [{tag}]")
    print(f"  Unpaid Customer Balances    : KES {all_credit:>12,.2f}")
    print("+" + "-" * 70 + "+")

# ------------------------------------------------------------------------------
# SECTION 1: DAILY EGG COLLECTION & MORTALITY (MULTI-CAGE + BROKEN EGGS)
# ------------------------------------------------------------------------------
def log_collection(cfg: dict) -> None:
    """Record daily Old Cage + New Cage good eggs, broken eggs, and mortality."""
    print("\n--- LOG DAILY EGG COLLECTION & MORTALITY ---")
    log_date = parse_date("Collection Date")
    ept = cfg["eggs_per_tray"]

    print("\n[1] Old Cage / Main House (Good Saleable Eggs):")
    old_eggs = prompt_trays_and_eggs("Old Cage", ept)

    print("\n[2] New Cage (Good Saleable Eggs — press Enter twice if combined above):")
    new_eggs = prompt_trays_and_eggs("New Cage", ept)

    saleable_eggs = old_eggs + new_eggs

    old_cage_broken = prompt_int("\n[3] Old Cage Broken / Cracked Eggs today (Enter for 0): ", default=0, min_val=0)
    new_cage_broken = prompt_int("[4] New Cage Broken / Cracked Eggs today (Enter for 0): ", default=0, min_val=0)

    broken_eggs = old_cage_broken + new_cage_broken

    mortality = prompt_int("Bird Mortality today (Enter for 0): ", default=0, min_val=0)

    notes = input("Optional Notes (e.g., feed change, shell quality): ").strip()

    if mortality > 0:
        cfg["active_birds"] = max(0, cfg["active_birds"] - mortality)
        save_config(cfg)

    birds = cfg["active_birds"]
    total_laid = saleable_eggs + broken_eggs
    prod_pct = round((total_laid / birds) * 100, 1) if birds > 0 else 0.0

    conn = get_connection()
    conn.execute(
        """INSERT INTO collections
           (log_date, old_cage_eggs, new_cage_eggs, eggs_collected,
            old_cage_broken, new_cage_broken, broken_eggs,
            mortality, active_birds, production_pct, notes)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            log_date,
            old_eggs,
            new_eggs,
            saleable_eggs,
            old_cage_broken,
            new_cage_broken,
            broken_eggs,
            mortality,
            birds,
            prod_pct,
            notes,
        ),
    )
    conn.commit()
    conn.close()

    print("\n" + "-" * 66)
    print(f"Saved Collection ({format_date_display(log_date)}):")
    print(f"  Old Cage (Good) : {format_trays(old_eggs, ept)}")
    print(f"  New Cage (Good) : {format_trays(new_eggs, ept)}")
    print(f"  Saleable Added  : {format_trays(saleable_eggs, ept)}")
    print(f"  Broken (Old/New): {old_cage_broken} old + {new_cage_broken} new = {broken_eggs} total")
    print(f"  Hen-Day Prod %  : {prod_pct}% ({total_laid} laid / {birds} birds)")
    if mortality > 0:
        print(f"  Mortality       : {mortality} bird(s) | Active Birds Now: {birds}")
    print("-" * 66)

# ------------------------------------------------------------------------------
# SECTION 2: EGG SALES, CREDIT & HOME CONSUMPTION
# ------------------------------------------------------------------------------
def log_sale(cfg: dict) -> None:
    """Record cash sales, customer credit orders, or home consumption."""
    ept = cfg["eggs_per_tray"]
    stock_eggs = get_stock_eggs()
    print("\n--- LOG EGG SALE / CREDIT / HOME USE ---")
    print(f"Available Saleable Stock: {format_trays(stock_eggs, ept)}")

    sale_date = parse_date("Sale Date")
    buyer = input("Buyer Name (or type HOME for household use): ").strip() or "Walk-in Cash"
    eggs_sold = prompt_trays_and_eggs("Sold/Taken", ept)
    if eggs_sold <= 0:
        raise ValueError("Eggs sold/taken must be greater than zero.")

    if buyer.upper() == "HOME":
        price = 0.0
        total_sale = 0.0
        paid = 0.0
        balance = 0.0
        method = "Home Use"
    else:
        default_p = cfg["default_tray_price_kes"]
        price = prompt_float(f"Price per Tray in KES [Enter for {default_p:.0f}]: ", default=default_p, min_val=0.01)
        total_sale = round((eggs_sold / ept) * price, 2)
        print(f"Calculated Total Bill: KES {total_sale:,.2f}")
        paid = prompt_float(f"Amount Paid Now in KES [Enter for {total_sale:.2f}]: ", default=total_sale, min_val=0.0)
        balance = round(max(0.0, total_sale - paid), 2)
        method = (
            input("Payment Method [M-Pesa / Cash / Credit] (Enter for M-Pesa): ").strip()
            or ("Credit" if balance > 0 else "M-Pesa")
        )

    conn = get_connection()
    conn.execute(
        """INSERT INTO sales
           (sale_date, buyer, eggs_sold, unit_price_per_tray, total_sale, paid, balance_due, payment_method)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (sale_date, buyer, eggs_sold, price, total_sale, paid, balance, method),
    )
    conn.commit()
    conn.close()

    print(
        f"Saved Sale ({format_date_display(sale_date)}): {buyer} | {format_trays(eggs_sold, ept)} | "
        f"Paid: KES {paid:,.2f} | Balance Due: KES {balance:,.2f}"
    )
    print_live_financial_pulse(sale_date)
# ------------------------------------------------------------------------------
# SECTION 3: CUSTOMER DEBT SETTLEMENT
# ------------------------------------------------------------------------------
def settle_credit(cfg: dict) -> None:
    """List customers with unpaid balances, record payment, and show pulse."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, sale_date, buyer, eggs_sold, total_sale, paid, balance_due
        FROM sales WHERE balance_due > 0
        ORDER BY sale_date ASC
    """)
    unpaid = cur.fetchall()

    if not unpaid:
        print("\nNo unpaid customer balances.")
        conn.close()
        return

    count_word = "balance" if len(unpaid) == 1 else "balances"
    print(f"\n--- UNPAID CUSTOMER BALANCES ({len(unpaid)} {count_word}) ---")
    ept = cfg["eggs_per_tray"]
    for row in unpaid:
        print(
            f"ID #{row[0]} | {format_date_display(row[1])} | {row[2]} | "
            f"{format_trays(row[3], ept)} | Due: KES {row[6]:,.2f}"
        )

    sale_id = prompt_int("\nEnter Sale ID to record payment: ", min_val=1)
    amount = prompt_float("Amount received in KES: ", min_val=0.01)

    cur.execute("SELECT sale_date, paid, balance_due FROM sales WHERE id = ?", (sale_id,))
    res = cur.fetchone()
    if res:
        orig_date, old_paid, old_bal = res
        new_paid = round(old_paid + amount, 2)
        new_bal = round(max(0.0, old_bal - amount), 2)
        cur.execute(
            "UPDATE sales SET paid = ?, balance_due = ? WHERE id = ?",
            (new_paid, new_bal, sale_id),
        )
        conn.commit()
        conn.close()
        print(f"Updated ID #{sale_id} | New Balance Due: KES {new_bal:,.2f}")
        print_live_financial_pulse(orig_date)
    else:
        print("Sale ID not found.")
        conn.close()

# ------------------------------------------------------------------------------
# SECTION 4: FEED PURCHASES & OPERATING EXPENSES
# ------------------------------------------------------------------------------
def log_expense() -> None:
    """Record feed costs or operating expenses with mandatory reason for 'Other'."""
    print("\n--- LOG FEED OR FARM EXPENSE ---")
    exp_date = parse_date("Date")
    print("  Categories: Feeds | Medication | Labor | Other")
    category = input("Category [default: Other]: ").strip() or "Other"

    if category.lower() == "other":
        reason = ""
        while not reason:
            reason = input(
                "Specify exact expense reason (e.g., Fuel, Empty Trays, Sawdust): "
            ).strip()
            if not reason:
                print("Reason is required when selecting 'Other' so it appears clearly in reports.")
        category = f"Other: {reason}"
        note = input("Extra details / Supplier note (optional): ").strip() or reason
    elif category.lower() in ("f", "feed", "feeds") or "feed" in category.lower():
        category = "Feeds"
        feed_type = input("Feed Type / Brand (e.g., Layers Mash): ").strip() or "Layers Mash"
        bags = prompt_int("Number of Bags: ", min_val=1)
        price_per_bag = prompt_float("Price per Bag in KES (e.g., 4000): ", min_val=0.01)
        amount = round(bags * price_per_bag, 2)
        note = f"{feed_type} ({bags} bag(s) @ KES {price_per_bag:,.2f}/bag)"
        print(f"Calculated Total Feed Cost: KES {amount:,.2f}")
    else:
        note = input("Details / Supplier note: ").strip()
        amount = prompt_float("Total Cost in KES: ", min_val=0.01)

    conn = get_connection()
    conn.execute(
        """INSERT INTO expenses
           (exp_date, category, supplier_or_note, amount_kes)
           VALUES (?, ?, ?, ?)""",
        (exp_date, category, note, amount),
    )
    conn.commit()
    conn.close()
    print(f"Saved Expense ({format_date_display(exp_date)}): {category} - KES {amount:,.2f}")
    print_live_financial_pulse(exp_date)

# ------------------------------------------------------------------------------
# SECTION 5: MEDICATIONS, VACCINES & SUPPLEMENT SCHEDULES
# ------------------------------------------------------------------------------
def log_medication() -> None:
    """Log flock treatments, vitamins, dewormers, and follow-up dates."""
    print("\n--- LOG MEDICATION / SUPPLEMENT ---")
    med_date = parse_date("Treatment Date")
    desc = input("Medication / Supplement Name (e.g., Dewormer, Vitamins): ").strip()
    dosage = input("Dosage / Administration (e.g., 1ml per 2L water): ").strip()
    days = prompt_int("Duration in Days (Enter for 0): ", default=0, min_val=0)

    next_raw = input("Next Due Date [DD/MM/YYYY, Enter if none]: ").strip()
    next_date = ""
    if next_raw:
        if "/" in next_raw:
            d_s, m_s, y_s = next_raw.split("/")
            next_date = dt.date(int(y_s), int(m_s), int(d_s)).isoformat()
        else:
            next_date = dt.date.fromisoformat(next_raw).isoformat()

    comments = input("Notes / Vet Observations: ").strip()

    conn = get_connection()
    conn.execute(
        """INSERT INTO medications
           (med_date, description, dosage, dosage_days, next_dosage_date, comments)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (med_date, desc, dosage, days, next_date, comments),
    )
    conn.commit()
    conn.close()
    disp_next = format_date_display(next_date) if next_date else "N/A"
    print(f"Saved Medication ({format_date_display(med_date)}): {desc} (Next due: {disp_next})")

# ------------------------------------------------------------------------------
# SECTION 6: VIEW & DELETE WRONG ENTRIES (SUPPORTS SINGLE, LIST & RANGES)
# ------------------------------------------------------------------------------
def manage_records(cfg: dict) -> None:
    """View recent entries in any ledger table and delete single IDs, lists, or ranges."""
    tables = {
        "1": (
            "collections",
            "SELECT id, log_date, eggs_collected, broken_eggs, mortality, production_pct FROM collections ORDER BY id DESC LIMIT 25",
        ),
        "2": (
            "sales",
            "SELECT id, sale_date, buyer, eggs_sold, total_sale, paid, balance_due FROM sales ORDER BY id DESC LIMIT 25",
        ),
        "3": (
            "expenses",
            "SELECT id, exp_date, category, supplier_or_note, amount_kes FROM expenses ORDER BY id DESC LIMIT 25",
        ),
        "4": (
            "medications",
            "SELECT id, med_date, description, dosage, next_dosage_date FROM medications ORDER BY id DESC LIMIT 25",
        ),
    }

    print("\n--- VIEW / DELETE RECORDS ---")
    print("  1. Egg Collections")
    print("  2. Egg Sales & Credit")
    print("  3. Feeds & Expenses")
    print("  4. Medications & Schedules")
    pick = input("Choose table (1-4, or Enter to cancel): ").strip()
    if pick not in tables:
        return

    table_name, query = tables[pick]
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(query)
    rows = cur.fetchall()

    if not rows:
        print(f"\nNo records found in '{table_name}'.")
        conn.close()
        return

    ept = cfg["eggs_per_tray"]
    print(f"\n--- RECENT {table_name.upper()} RECORDS ---")
    for r in rows:
        disp_date = format_date_display(r[1])
        if table_name == "collections":
            print(
                f"ID #{r[0]} | {disp_date} | Good: {format_trays(r[2], ept)} | "
                f"Broken: {r[3]} | Mort: {r[4]} | Prod: {r[5]}%"
            )
        elif table_name == "sales":
            print(
                f"ID #{r[0]} | {disp_date} | {r[2]} | {format_trays(r[3], ept)} | "
                f"Bill: KES {r[4]:,.2f} | Paid: KES {r[5]:,.2f} | Due: KES {r[6]:,.2f}"
            )
        elif table_name == "expenses":
            print(f"ID #{r[0]} | {disp_date} | {r[2]} ({r[3]}) | KES {r[4]:,.2f}")
        elif table_name == "medications":
            next_disp = format_date_display(r[4]) if r[4] else "N/A"
            print(f"ID #{r[0]} | {disp_date} | {r[2]} | {r[3]} | Next: {next_disp}")

    del_raw = input(
        "\nEnter ID(s) to DELETE (e.g. 5 or 2,3,4 or 2-10, Enter to cancel): "
    ).strip()
    if not del_raw:
        conn.close()
        return

    ids_to_delete: list[int] = []
    for part in del_raw.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start_s, end_s = part.split("-", 1)
            ids_to_delete.extend(range(int(start_s.strip()), int(end_s.strip()) + 1))
        else:
            ids_to_delete.append(int(part))

    ids_to_delete = sorted(set(ids_to_delete))
    if not ids_to_delete:
        conn.close()
        return

    confirm = (
        input(
            f"Confirm permanent deletion of ID(s) {ids_to_delete} from '{table_name}'? [y/N]: "
        )
        .strip()
        .lower()
    )
    if confirm != "y":
        print("Deletion cancelled.")
        conn.close()
        return

    restored_birds = 0
    for record_id in ids_to_delete:
        if table_name == "collections":
            cur.execute("SELECT mortality FROM collections WHERE id = ?", (record_id,))
            row = cur.fetchone()
            if row and row[0] > 0:
                restored_birds += row[0]
        cur.execute(f"DELETE FROM {table_name} WHERE id = ?", (record_id,))

    if restored_birds > 0:
        cfg["active_birds"] += restored_birds
        save_config(cfg)
        print(
            f"Restored {restored_birds} bird(s) back to active count (Now: {cfg['active_birds']})."
        )

    conn.commit()
    conn.close()
    print(f"Deleted ID(s) {ids_to_delete} from '{table_name}'.")

"""
================================================================================
END OF BATCH 2 OF 5: farm_logging.py
================================================================================
"""
