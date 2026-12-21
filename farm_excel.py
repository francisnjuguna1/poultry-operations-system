"""
================================================================================
START OF BATCH 4 OF 5: farm_excel.py
PROJECT:      Multi-Farm Poultry Management & Profit & Loss System
DESCRIPTION:  Zero-dependency native SpreadsheetML (.xls) multi-tab workbook
              exporter saving directly into the active farm's sub-folder.
================================================================================
"""

from xml.sax.saxutils import escape
from farm_storage import (
    format_date_display,
    format_trays,
    get_connection,
    get_excel_output_path,
    get_stock_eggs,
)

# ------------------------------------------------------------------------------
# SECTION 1: SPREADSHEETML WORKSHEET BUILDER
# ------------------------------------------------------------------------------
def build_sheet_xml(
    sheet_name: str,
    headers: list,
    rows: list,
    num_cols: set | None = None,
    dec_cols: set | None = None,
    curr_cols: set | None = None,
) -> str:
    """Build a single styled XML worksheet with number, decimal, and KES currency formats."""
    num_cols = num_cols or set()
    dec_cols = dec_cols or set()
    curr_cols = curr_cols or set()

    col_widths = [len(str(h)) + 5 for h in headers]
    for r in rows:
        for idx, val in enumerate(r):
            if idx < len(col_widths):
                col_widths[idx] = max(col_widths[idx], min(len(str(val)) + 5, 42))

    cols_xml = "".join(
        f'<Column ss:AutoFitWidth="0" ss:Width="{w * 6}"/>' for w in col_widths
    )

    header_cells = "".join(
        f'<Cell ss:StyleID="sHeader"><Data ss:Type="String">{escape(str(h))}</Data></Cell>'
        for h in headers
    )
    rows_xml = [f"<Row>{header_cells}</Row>"]

    for r in rows:
        cells = []
        for idx, val in enumerate(r):
            if idx in curr_cols:
                cells.append(
                    f'<Cell ss:StyleID="sCurr"><Data ss:Type="Number">{float(val):.2f}</Data></Cell>'
                )
            elif idx in dec_cols:
                cells.append(
                    f'<Cell ss:StyleID="sDec"><Data ss:Type="Number">{float(val):.2f}</Data></Cell>'
                )
            elif idx in num_cols:
                cells.append(
                    f'<Cell ss:StyleID="sInt"><Data ss:Type="Number">{int(val)}</Data></Cell>'
                )
            else:
                cells.append(
                    f'<Cell><Data ss:Type="String">{escape(str(val))}</Data></Cell>'
                )
        rows_xml.append(f"<Row>{''.join(cells)}</Row>")

    return (
        f'<Worksheet ss:Name="{escape(sheet_name[:31])}">'
        f"<Table>{cols_xml}{''.join(rows_xml)}</Table>"
        f"</Worksheet>"
    )

# ------------------------------------------------------------------------------
# SECTION 2: MULTI-TAB WORKBOOK EXPORT
# ------------------------------------------------------------------------------
def export_native_excel(cfg: dict) -> None:
    """Export all active farm ledgers and Profit & Loss summary into its own folder."""
    ept = cfg["eggs_per_tray"]
    excel_path = get_excel_output_path(cfg)
    conn = get_connection()
    cur = conn.cursor()
    sheets_xml = []

    # --- SHEET 1: EGG COLLECTIONS (OLD CAGE + NEW CAGE + BROKEN EGGS) ---
    cur.execute("""
        SELECT log_date, old_cage_eggs, new_cage_eggs, eggs_collected,
               old_cage_broken, new_cage_broken, broken_eggs,
               mortality, active_birds, production_pct,
               COALESCE(flock_status, 'Normal') || CASE WHEN COALESCE(notes, '') != '' THEN ' | ' || notes ELSE '' END
        FROM collections ORDER BY log_date ASC
    """)
    col_rows = []
    for r in cur.fetchall():
        col_rows.append([
            format_date_display(r[0]),
            format_trays(r[1], ept),
            format_trays(r[2], ept),
            format_trays(r[3], ept),
            r[3],
            r[4],
            r[5],
            r[6],
            r[7],
            r[8],
            r[9],
            r[10],
        ])
    sheets_xml.append(
        build_sheet_xml(
            "Egg_Collections",
            [
                "Date",
                "Old Cage (Good)",
                "New Cage (Good)",
                "Saleable Total",
                "Saleable Eggs",
                "Old Cage Broken",
                "New Cage Broken",
                "Total Broken",
                "Mortality",
                "Active Birds",
                "Hen-Day Prod %",
                "Flock Status & Notes",
            ],
            col_rows,
            num_cols={4, 5, 6, 7, 8, 9},
            dec_cols={10},
        )
    )

    # --- SHEET 2: EGG SALES & CREDIT ---
    cur.execute("""
        SELECT sale_date, buyer, eggs_sold, unit_price_per_tray,
               total_sale, paid, balance_due, payment_method
        FROM sales ORDER BY sale_date ASC
    """)
    sales_rows = []
    for r in cur.fetchall():
        sales_rows.append([
            format_date_display(r[0]),
            r[1],
            format_trays(r[2], ept),
            r[2],
            r[3],
            r[4],
            r[5],
            r[6],
            r[7],
        ])
    sheets_xml.append(
        build_sheet_xml(
            "Egg_Sales_and_Credit",
            [
                "Date",
                "Buyer",
                "Quantity Sold",
                "Exact Eggs",
                "Tray Price (KES)",
                "Total Bill (KES)",
                "Cash Paid (KES)",
                "Balance Due (KES)",
                "Method",
            ],
            sales_rows,
            num_cols={3},
            curr_cols={4, 5, 6, 7},
        )
    )

    # --- SHEET 3: FEEDS & EXPENSES ---
    cur.execute("""
        SELECT exp_date, category, COALESCE(supplier_or_note, ''), amount_kes, paid_kes, balance_due
        FROM expenses ORDER BY exp_date ASC
    """)
    exp_rows = [[format_date_display(r[0]), r[1], r[2], r[3], r[4], r[5]] for r in cur.fetchall()]
    sheets_xml.append(
        build_sheet_xml(
            "Feeds_and_Expenses",
            ["Date", "Category", "Supplier / Details", "Total Bill (KES)", "Paid (KES)", "Balance Due (KES)"],
            exp_rows,
            curr_cols={3, 4, 5},
        )
    )

    # --- SHEET 4: MEDICATIONS & SCHEDULES ---
    cur.execute("""
        SELECT med_date, description, COALESCE(dosage, ''), dosage_days,
               COALESCE(next_dosage_date, ''), COALESCE(comments, '')
        FROM medications ORDER BY med_date ASC
    """)
    med_rows = [
        [
            format_date_display(r[0]),
            r[1],
            r[2],
            r[3],
            format_date_display(r[4]) if r[4] else "",
            r[5],
        ]
        for r in cur.fetchall()
    ]
    sheets_xml.append(
        build_sheet_xml(
            "Medications_Schedule",
            [
                "Date Given",
                "Medication / Supplement",
                "Dosage",
                "Duration (Days)",
                "Next Due Date",
                "Flock Status & Notes",
            ],
            med_rows,
            num_cols={3},
        )
    )

    # --- SHEET 5: EXECUTIVE PROFIT & LOSS SUMMARY ---
    cur.execute("SELECT COALESCE(SUM(eggs_collected), 0) FROM collections")
    tot_good = cur.fetchone()[0]
    cur.execute("SELECT COALESCE(SUM(old_cage_broken), 0), COALESCE(SUM(new_cage_broken), 0), COALESCE(SUM(broken_eggs), 0) FROM collections")
    tot_old_broken, tot_new_broken, tot_broken = cur.fetchone()
    cur.execute("SELECT COALESCE(SUM(eggs_sold), 0) FROM sales")
    tot_sold = cur.fetchone()[0]
    cur.execute(
        "SELECT COALESCE(SUM(total_sale), 0), COALESCE(SUM(paid), 0), COALESCE(SUM(balance_due), 0), COALESCE(SUM(overpayment_credit), 0) FROM sales"
    )
    tot_rev, tot_cash, tot_cred, tot_overpay = cur.fetchone()
    cur.execute("SELECT COALESCE(SUM(amount_kes), 0) FROM expenses")
    tot_exp = cur.fetchone()[0]
    conn.close()

    net_pl = tot_rev - tot_exp
    stock_now = get_stock_eggs()

    summary_rows = [
        ["Farm Name", cfg["farm_name"]],
        ["Active Layer Birds", str(cfg["active_birds"])],
        ["Total Saleable Eggs Collected", format_trays(tot_good, ept)],
        ["Broken Eggs ? Old Cage", format_trays(tot_old_broken, ept)],
        ["Broken Eggs ? New Cage", format_trays(tot_new_broken, ept)],
        ["Broken Eggs ? Old Cage", format_trays(tot_old_broken, ept)],
        ["Broken Eggs ? New Cage", format_trays(tot_new_broken, ept)],
        ["Total Broken Eggs Recorded", format_trays(tot_broken, ept)],
        ["Total Eggs Sold / Used", format_trays(tot_sold, ept)],
        ["Current Stock on Hand", format_trays(stock_now, ept)],
        ["Total Billed Sales (KES)", f"KES {tot_rev:,.2f}"],
        ["Total Cash Collected (KES)", f"KES {tot_cash:,.2f}"],
        ["Unpaid Customer Balances (KES)", f"KES {tot_cred:,.2f}"],
        ["Tagged Customer Overpayments (KES)", f"KES {tot_overpay:,.2f}"],
        ["Total Feeds & Expenses (KES)", f"KES {tot_exp:,.2f}"],
        ["Overall Net Profit / Loss (KES)", f"KES {net_pl:,.2f}"],
    ]
    sheets_xml.append(
        build_sheet_xml(
            "Profit_and_Loss_Summary",
            ["Farm Metric", "Current Value"],
            summary_rows,
        )
    )

    workbook_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<?mso-application progid="Excel.Sheet"?>
<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"
 xmlns:o="urn:schemas-microsoft-com:office:office"
 xmlns:x="urn:schemas-microsoft-com:office:excel"
 xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">
 <Styles>
  <Style ss:ID="Default" ss:Name="Normal">
   <Font ss:FontName="Calibri" ss:Size="11"/>
  </Style>
  <Style ss:ID="sHeader">
   <Font ss:FontName="Calibri" ss:Size="11" ss:Bold="1" ss:Color="#FFFFFF"/>
   <Interior ss:Color="#1F4E78" ss:Pattern="Solid"/>
  </Style>
  <Style ss:ID="sInt">
   <NumberFormat ss:Format="#,##0"/>
  </Style>
  <Style ss:ID="sDec">
   <NumberFormat ss:Format="0.00"/>
  </Style>
  <Style ss:ID="sCurr">
   <NumberFormat ss:Format="#,##0.00"/>
  </Style>
 </Styles>
 {''.join(sheets_xml)}
</Workbook>"""

    while True:
        try:
            with open(excel_path, "w", encoding="utf-8") as f:
                f.write(workbook_xml)
            break
        except PermissionError:
            retry = input(
                f"\nFile '{excel_path}' is currently open in Excel. Close it and press Enter to retry (or type 'cancel'): "
            ).strip()
            if retry.lower() in ("cancel", "q"):
                print("Excel export cancelled.")
                return

    print(f"\nExported multi-tab Excel workbook successfully -> {excel_path}")

"""
================================================================================
END OF BATCH 4 OF 5: farm_excel.py
================================================================================
"""
