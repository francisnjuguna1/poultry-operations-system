"""
================================================================================
START OF BATCH 3 OF 5: farm_reports.py
PROJECT:      Kandara Layer Farm - Poultry Management & Profit & Loss System
DESCRIPTION:  Generates Weekly and Monthly Performance & Profit & Loss reports
              with day-of-week DD/MM/YYYY dates, saleable + broken egg metrics,
              expense breakdowns, unpaid customer balances, and reminders.
================================================================================
"""

from farm_storage import format_date_display, format_trays, get_connection, get_stock_eggs

# ------------------------------------------------------------------------------
# SECTION 1: WEEKLY & MONTHLY PERFORMANCE & PROFIT & LOSS REPORT
# ------------------------------------------------------------------------------
def generate_report(start_date: str, end_date: str, title: str, cfg: dict) -> None:
    """Print complete production, broken eggs, sales, expenses, and Profit & Loss."""
    ept = cfg["eggs_per_tray"]
    conn = get_connection()
    cur = conn.cursor()

    # 1. Production & Broken Eggs Metrics
    cur.execute(
        """SELECT COALESCE(SUM(eggs_collected), 0),
                  COALESCE(SUM(old_cage_broken), 0),
                  COALESCE(SUM(new_cage_broken), 0),
                  COALESCE(SUM(broken_eggs), 0),
                  COALESCE(SUM(mortality), 0),
                  COALESCE(AVG(production_pct), 0),
                  COUNT(*)
           FROM collections
           WHERE log_date BETWEEN ? AND ?""",
        (start_date, end_date),
    )
    eggs_good, old_broken, new_broken, eggs_broken, mort, avg_prod, days_logged = cur.fetchone()

    # 2. Sales & Revenue Metrics
    cur.execute(
        """SELECT COALESCE(SUM(eggs_sold), 0),
                  COALESCE(SUM(total_sale), 0),
                  COALESCE(SUM(paid), 0),
                  COALESCE(SUM(balance_due), 0)
           FROM sales
           WHERE sale_date BETWEEN ? AND ? AND payment_method != 'Home Use'""",
        (start_date, end_date),
    )
    eggs_sold, total_rev, cash_in, period_credit = cur.fetchone()

    cur.execute(
        """SELECT COALESCE(SUM(eggs_sold), 0)
           FROM sales
           WHERE sale_date BETWEEN ? AND ? AND payment_method = 'Home Use'""",
        (start_date, end_date),
    )
    home_eggs = cur.fetchone()[0]

    # 3. Expenses by Category
    cur.execute(
        """SELECT category, COALESCE(SUM(amount_kes), 0)
           FROM expenses
           WHERE exp_date BETWEEN ? AND ?
           GROUP BY category
           ORDER BY SUM(amount_kes) DESC""",
        (start_date, end_date),
    )
    exp_rows = cur.fetchall()
    total_exp = sum(r[1] for r in exp_rows)

    # 4. All-Time Unpaid Customer Balances
    cur.execute("SELECT COALESCE(SUM(balance_due), 0) FROM sales WHERE balance_due > 0")
    all_unpaid = cur.fetchone()[0]

    # 5. Medication / Supplement Reminders
    cur.execute(
        """SELECT description, next_dosage_date, COALESCE(comments, '')
           FROM medications
           WHERE next_dosage_date != '' AND next_dosage_date >= ?
           ORDER BY next_dosage_date ASC LIMIT 5""",
        (start_date,),
    )
    meds = cur.fetchall()
    conn.close()

    net_pl = total_rev - total_exp
    status = "NET PROFIT" if net_pl >= 0 else "NET LOSS"
    stock_now = get_stock_eggs()

    print("\n" + "=" * 72)
    print(f"  {title}")
    print(f"  Period: {format_date_display(start_date)}  to  {format_date_display(end_date)}")
    print("=" * 72)

    print("\n[1] PRODUCTION & STOCK")
    print(f"  Days Logged               : {days_logged} day(s)")
    print(f"  Saleable Eggs Collected   : {format_trays(eggs_good, ept)}")
    print(f"  Broken Eggs (Old Cage)    : {format_trays(old_broken, ept)}")
    print(f"  Broken Eggs (New Cage)    : {format_trays(new_broken, ept)}")
    print(f"  Broken / Cracked Total    : {format_trays(eggs_broken, ept)}")
    print(f"  Average Hen-Day Prod %    : {avg_prod:.1f}% (Target: {cfg['target_production_pct']}%)")
    print(f"  Period Mortality          : {mort} bird(s) | Active Flock: {cfg['active_birds']}")
    print(f"  Current Saleable Stock    : {format_trays(stock_now, ept)}")


    print("\n[2] SALES & CASH FLOW")
    print(f"  Eggs Sold (Commercial)    : {format_trays(eggs_sold, ept)}")
    print(f"  Home / Household Use      : {format_trays(home_eggs, ept)}")
    print(f"  Total Billed Sales        : KES {total_rev:>12,.2f}")
    print(f"  Cash Collected            : KES {cash_in:>12,.2f}")
    print(f"  Period Unpaid Balances    : KES {period_credit:>12,.2f}")
    print(f"  Total Unpaid Balances     : KES {all_unpaid:>12,.2f}")

    print("\n[3] FEEDS & OPERATING EXPENSES")
    if exp_rows:
        for cat, amt in exp_rows:
            print(f"  - {cat:<26}: KES {amt:>12,.2f}")
    else:
        print("  - No expenses recorded in this period.")
    print(f"  Total Period Expenses     : KES {total_exp:>12,.2f}")

    print("\n[4] PROFIT & LOSS SUMMARY")
    print(f"  Net Profit / Loss         : KES {net_pl:>12,.2f}  [{status}]")

    if meds:
        print("\n[5] UPCOMING MEDICATION / SUPPLEMENT SCHEDULES")
        for desc, nxt, note in meds:
            print(f"  - {desc} | Due: {format_date_display(nxt)} ({note or 'Scheduled'})")

    print("=" * 72)

"""
================================================================================
END OF BATCH 3 OF 5: farm_reports.py
================================================================================
"""
