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
import datetime as dt

def build_weekly_ledger_xml(cur, ept: int) -> str:
    """Client Simple Weekly Ledger: Collections first, then Sold & Expenses section at the bottom of each week."""
    events = []
    cur.execute("SELECT log_date, eggs_collected + broken_eggs FROM collections ORDER BY log_date ASC, id ASC")
    for d, total_eggs in cur.fetchall():
        events.append((d, 1, "Egg collected", int(total_eggs), 0, 0.0, 0.0, 0.0, 0.0, "", 0.0))

    cur.execute("SELECT sale_date, buyer, eggs_sold, unit_price_per_tray, total_sale, paid, balance_due, payment_method FROM sales WHERE COALESCE(payment_method, '') != 'Home Use' ORDER BY sale_date ASC, id ASC")
    for d, buyer, e, prc, tot, paid, bal, meth in cur.fetchall():
        tx = "Home Use" if meth == "Home Use" else "Sold"
        events.append((d, 2, tx, 0.0, round(e / ept, 2), float(prc), float(tot), float(paid), float(bal), buyer, 0.0))

    cur.execute("SELECT exp_date, category, COALESCE(supplier_or_note, ''), amount_kes FROM expenses ORDER BY exp_date ASC, id ASC")
    for d, cat, note, amt in cur.fetchall():
        lbl = f"Expense: {cat}" + (f" ({note})" if note else "")
        events.append((d, 3, lbl, 0, 0, 0.0, 0.0, 0.0, 0.0, "", float(amt)))

    events.sort(key=lambda x: (x[0], x[1]))
    headers = [
        "Date", "Transaction Type", "Quantity Collected", "Quantity Sold",
        "Balance in Stock", "Unit Price", "Total Sale", "Paid",
        "Balance (Cash)", "Buyer", "Expenses", "Profit", "Formula Used"
    ]
    col_widths = (14, 28, 18, 15, 17, 13, 15, 14, 15, 22, 15, 15, 42)
    cols_xml = "".join(f'<Column ss:AutoFitWidth="0" ss:Width="{w * 6}"/>' for w in col_widths)

    if not events:
        hdr = "".join(f'<Cell ss:StyleID="sHeader"><Data ss:Type="String">{escape(h)}</Data></Cell>' for h in headers)
        return f'<Worksheet ss:Name="Weekly_Ledger"><Table>{cols_xml}<Row>{hdr}</Row></Table></Worksheet>'

    first_d = dt.date.fromisoformat(events[0][0])
    weeks = {}
    for ev in events:
        wk = ((dt.date.fromisoformat(ev[0]) - first_d).days // 7) + 1
        weeks.setdefault(wk, []).append(ev)

    rows_xml = []
    cur_row = 0
    stk = 0.0
    prev_total_row = None

    def make_event_row(ev, row_offset):
        nonlocal stk
        d, _, tx, qc, qs, prc, tot, paid, bal, buy, exp = ev
        qc_trays = round(qc / ept, 2)
        qs_trays = round(qs / ept, 2)
        stk = round(stk + qc_trays - qs_trays, 2)
        sf = "=RC[-2]-RC[-1]" if row_offset is None else f"=R[-{row_offset}]C+RC[-2]-RC[-1]"
        qcf = f' ss:Formula="={qc}/{ept}"' if qc > 0 else ""
        qsf = f' ss:Formula="={qs}/{ept}"' if qs > 0 else ""
        tf = ' ss:Formula="=RC[-3]*RC[-1]"' if qs > 0 else ""
        bf = ' ss:Formula="=RC[-2]-RC[-1]"' if qs > 0 else ""
        return (
            f'<Row><Cell><Data ss:Type="String">{escape(format_date_display(d))}</Data></Cell>'
            f'<Cell><Data ss:Type="String">{escape(tx)}</Data></Cell>'
            f'<Cell ss:StyleID="sDec"{qcf}><Data ss:Type="Number">{qc_trays:.2f}</Data></Cell>'
            f'<Cell ss:StyleID="sDec"{qsf}><Data ss:Type="Number">{qs_trays:.2f}</Data></Cell>'
            f'<Cell ss:StyleID="sDec" ss:Formula="{sf}"><Data ss:Type="Number">{stk:.2f}</Data></Cell>'
            f'<Cell ss:StyleID="sCurr"><Data ss:Type="Number">{prc:.2f}</Data></Cell>'
            f'<Cell ss:StyleID="sCurr"{tf}><Data ss:Type="Number">{tot:.2f}</Data></Cell>'
            f'<Cell ss:StyleID="sCurr"><Data ss:Type="Number">{paid:.2f}</Data></Cell>'
            f'<Cell ss:StyleID="sCurr"{bf}><Data ss:Type="Number">{bal:.2f}</Data></Cell>'
            f'<Cell><Data ss:Type="String">{escape(buy)}</Data></Cell>'
            f'<Cell ss:StyleID="sCurr"><Data ss:Type="Number">{exp:.2f}</Data></Cell>'
            f'<Cell><Data ss:Type="String">-</Data></Cell><Cell><Data ss:Type="String">{"Stock = Prev + Collected - Sold; Sale = Qty * Price" if qs > 0 else "Stock = Prev + Collected - Sold"}</Data></Cell></Row>'
        )

    for wk in sorted(weeks):
        # 1. Week banner + column headers
        rows_xml.append(f'<Row><Cell ss:StyleID="sWeek"><Data ss:Type="String">WEEK {wk}</Data></Cell>' + '<Cell ss:StyleID="sWeek"/>' * 12 + '</Row>')
        cur_row += 1
        rows_xml.append('<Row>' + ''.join(f'<Cell ss:StyleID="sHeader"><Data ss:Type="String">{escape(h)}</Data></Cell>' for h in headers) + '</Row>')
        cur_row += 1

        evs = weeks[wk]
        coll_evs = [e for e in evs if e[1] == 1]
        out_evs = [e for e in evs if e[1] != 1]

        first_data_row = cur_row + 1
        offset_to_prev = None if prev_total_row is None else (cur_row + 1 - prev_total_row)

        # 2. All Collections for the week first
        for ev in coll_evs:
            rows_xml.append(make_event_row(ev, offset_to_prev))
            cur_row += 1
            offset_to_prev = 1

        # 3. Sold & Expenses section at the bottom after the week's collections
        if out_evs:
            for ev in out_evs:
                rows_xml.append(make_event_row(ev, offset_to_prev))
                cur_row += 1
                offset_to_prev = 1

        last_data_row = cur_row
        w_c = round(sum(e[3] for e in evs) / ept, 2)
        w_s = round(sum(e[4] for e in evs) / ept, 2)
        w_tot = sum(e[6] for e in evs)
        w_p = sum(e[7] for e in evs)
        w_bal = sum(e[8] for e in evs)
        w_e = sum(e[10] for e in evs)

        # 4. Weekly Total row with exact R1C1 SUM ranges
        rows_xml.append(
            f'<Row><Cell ss:StyleID="sTotal"><Data ss:Type="String">WEEK {wk} TOTAL</Data></Cell><Cell ss:StyleID="sTotal"/>'
            f'<Cell ss:StyleID="sTotalDec" ss:Formula="=SUM(R[-{last_data_row - first_data_row + 1}]C:R[-1]C)"><Data ss:Type="Number">{w_c:.2f}</Data></Cell>'
            f'<Cell ss:StyleID="sTotalDec" ss:Formula="=SUM(R[-{last_data_row - first_data_row + 1}]C:R[-1]C)"><Data ss:Type="Number">{w_s:.2f}</Data></Cell>'
            f'<Cell ss:StyleID="sTotalDec" ss:Formula="=R[-1]C"><Data ss:Type="Number">{stk:.2f}</Data></Cell>'
            f'<Cell ss:StyleID="sTotal"/>'
            f'<Cell ss:StyleID="sTotalCurr" ss:Formula="=SUM(R[-{last_data_row - first_data_row + 1}]C:R[-1]C)"><Data ss:Type="Number">{w_tot:.2f}</Data></Cell>'
            f'<Cell ss:StyleID="sTotalCurr" ss:Formula="=SUM(R[-{last_data_row - first_data_row + 1}]C:R[-1]C)"><Data ss:Type="Number">{w_p:.2f}</Data></Cell>'
            f'<Cell ss:StyleID="sTotalCurr" ss:Formula="=SUM(R[-{last_data_row - first_data_row + 1}]C:R[-1]C)"><Data ss:Type="Number">{w_bal:.2f}</Data></Cell>'
            f'<Cell ss:StyleID="sTotal"/>'
            f'<Cell ss:StyleID="sTotalCurr" ss:Formula="=SUM(R[-{last_data_row - first_data_row + 1}]C:R[-1]C)"><Data ss:Type="Number">{w_e:.2f}</Data></Cell>'
            f'<Cell ss:StyleID="sTotalCurr" ss:Formula="=RC[-5]-RC[-1]"><Data ss:Type="Number">{w_tot - w_e:.2f}</Data></Cell><Cell ss:StyleID="sTotal"><Data ss:Type="String">Cols = SUM(Week); Profit = Total Sale - Expenses</Data></Cell></Row>'
        )
        cur_row += 1
        prev_total_row = cur_row

        rows_xml.append("<Row/>")
        cur_row += 1

    return f'<Worksheet ss:Name="Weekly_Ledger"><Table>{cols_xml}{"".join(rows_xml)}</Table></Worksheet>'

def export_native_excel(cfg: dict) -> None:
    """Export all active farm ledgers and Profit & Loss summary into its own folder."""
    ept = cfg["eggs_per_tray"]
    excel_path = get_excel_output_path(cfg)
    conn = get_connection()
    cur = conn.cursor()
    simple_sheet_xml = build_weekly_ledger_xml(cur, ept)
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

    n_col = max(len(col_rows) + 1, 2)
    n_sal = max(len(sales_rows) + 1, 2)
    n_exp = max(len(exp_rows) + 1, 2)

    s_rows = [
        f'<Row><Cell ss:StyleID="sHeader"><Data ss:Type="String">Farm Metric</Data></Cell><Cell ss:StyleID="sHeader"><Data ss:Type="String">Current Value (Live Formula)</Data></Cell></Row>',
        f'<Row><Cell><Data ss:Type="String">Farm Name</Data></Cell><Cell><Data ss:Type="String">{escape(cfg["farm_name"])}</Data></Cell></Row>',
        f'<Row><Cell><Data ss:Type="String">Active Layer Birds</Data></Cell><Cell ss:StyleID="sInt"><Data ss:Type="Number">{int(cfg["active_birds"])}</Data></Cell></Row>',
        f'<Row><Cell><Data ss:Type="String">Total Saleable Eggs Collected</Data></Cell><Cell ss:StyleID="sInt" ss:Formula="=SUM(Egg_Collections!R2C5:R{n_col}C5)"><Data ss:Type="Number">{tot_good}</Data></Cell></Row>',
        f'<Row><Cell><Data ss:Type="String">Broken Eggs - Old Cage</Data></Cell><Cell ss:StyleID="sInt" ss:Formula="=SUM(Egg_Collections!R2C6:R{n_col}C6)"><Data ss:Type="Number">{tot_old_broken}</Data></Cell></Row>',
        f'<Row><Cell><Data ss:Type="String">Broken Eggs - New Cage</Data></Cell><Cell ss:StyleID="sInt" ss:Formula="=SUM(Egg_Collections!R2C7:R{n_col}C7)"><Data ss:Type="Number">{tot_new_broken}</Data></Cell></Row>',
        f'<Row><Cell><Data ss:Type="String">Total Broken Eggs Recorded</Data></Cell><Cell ss:StyleID="sInt" ss:Formula="=R[-2]C+R[-1]C"><Data ss:Type="Number">{tot_broken}</Data></Cell></Row>',
        f'<Row><Cell ss:StyleID="sTotal"><Data ss:Type="String">Gross Eggs Laid (Whole + Broken)</Data></Cell><Cell ss:StyleID="sTotal" ss:Formula="=R[-4]C+R[-1]C"><Data ss:Type="Number">{tot_good + tot_broken}</Data></Cell></Row>',
        f'<Row><Cell><Data ss:Type="String">Total Eggs Sold / Settled</Data></Cell><Cell ss:StyleID="sInt" ss:Formula="=SUM(Egg_Sales_and_Credit!R2C4:R{n_sal}C4)"><Data ss:Type="Number">{tot_sold}</Data></Cell></Row>',
        f'<Row><Cell><Data ss:Type="String">Current Stock on Hand (Eggs)</Data></Cell><Cell ss:StyleID="sInt" ss:Formula="=R[-6]C-R[-1]C"><Data ss:Type="Number">{stock_now}</Data></Cell></Row>',
        f'<Row><Cell><Data ss:Type="String">Current Stock on Hand (Trays)</Data></Cell><Cell ss:StyleID="sDec" ss:Formula="=R[-1]C/{ept}"><Data ss:Type="Number">{stock_now / ept:.2f}</Data></Cell></Row>',
        f'<Row><Cell><Data ss:Type="String">Total Billed Sales (KES)</Data></Cell><Cell ss:StyleID="sCurr" ss:Formula="=SUM(Egg_Sales_and_Credit!R2C6:R{n_sal}C6)"><Data ss:Type="Number">{tot_rev:.2f}</Data></Cell></Row>',
        f'<Row><Cell><Data ss:Type="String">Total Cash Collected (KES)</Data></Cell><Cell ss:StyleID="sCurr" ss:Formula="=SUM(Egg_Sales_and_Credit!R2C7:R{n_sal}C7)"><Data ss:Type="Number">{tot_cash:.2f}</Data></Cell></Row>',
        f'<Row><Cell><Data ss:Type="String">Unpaid Customer Balances (KES)</Data></Cell><Cell ss:StyleID="sCurr" ss:Formula="=R[-2]C-R[-1]C"><Data ss:Type="Number">{tot_cred:.2f}</Data></Cell></Row>',
        f'<Row><Cell><Data ss:Type="String">Total Feeds &amp; Expenses (KES)</Data></Cell><Cell ss:StyleID="sCurr" ss:Formula="=SUM(Feeds_and_Expenses!R2C4:R{n_exp}C4)"><Data ss:Type="Number">{tot_exp:.2f}</Data></Cell></Row>',
        f'<Row><Cell ss:StyleID="sTotal"><Data ss:Type="String">Overall Net Profit / Loss (KES)</Data></Cell><Cell ss:StyleID="sTotalCurr" ss:Formula="=R[-4]C-R[-1]C"><Data ss:Type="Number">{net_pl:.2f}</Data></Cell></Row>',
    ]
    sheets_xml.append(f'<Worksheet ss:Name="Profit_and_Loss_Summary"><Table><Column ss:AutoFitWidth="0" ss:Width="240"/><Column ss:AutoFitWidth="0" ss:Width="150"/>{"".join(s_rows)}</Table></Worksheet>')

    styles_block = """ <Styles>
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
  <Style ss:ID="sWeek">
   <Font ss:FontName="Calibri" ss:Size="11" ss:Bold="1"/>
   <Interior ss:Color="#D9E1F2" ss:Pattern="Solid"/>
  </Style>
  <Style ss:ID="sSubHeader">
   <Font ss:FontName="Calibri" ss:Size="10" ss:Bold="1" ss:Color="#1F4E78"/>
   <Interior ss:Color="#D9E1F2" ss:Pattern="Solid"/>
  </Style>
  <Style ss:ID="sTotal"><Borders><Border ss:Position="Top" ss:LineStyle="Continuous" ss:Weight="1" ss:Color="#8EA9DB"/><Border ss:Position="Bottom" ss:LineStyle="Double" ss:Weight="3" ss:Color="#1F4E78"/></Borders>
   <Font ss:FontName="Calibri" ss:Size="11" ss:Bold="1"/>
   <Interior ss:Color="#F2F2F2" ss:Pattern="Solid"/>
  </Style>
  <Style ss:ID="sTotalDec">
   <Font ss:FontName="Calibri" ss:Size="11" ss:Bold="1"/>
   <Interior ss:Color="#F2F2F2" ss:Pattern="Solid"/>
   <NumberFormat ss:Format="0.00"/>
  </Style>
  <Style ss:ID="sTotalCurr">
   <Font ss:FontName="Calibri" ss:Size="11" ss:Bold="1"/>
   <Interior ss:Color="#F2F2F2" ss:Pattern="Solid"/>
   <NumberFormat ss:Format="#,##0.00"/>
  </Style>
 </Styles>"""

    def wrap_wb(body_xml: str) -> str:
        return (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<?mso-application progid="Excel.Sheet"?>\n'
            '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"\n'
            ' xmlns:o="urn:schemas-microsoft-com:office:office"\n'
            ' xmlns:x="urn:schemas-microsoft-com:office:excel"\n'
            ' xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">\n'
            f'{styles_block}\n{body_xml}\n</Workbook>'
        )

    base_str = str(excel_path)
    simple_path = base_str.replace(".xls", "_Simple_Weekly_Ledger.xls") if base_str.endswith(".xls") else base_str + "_Simple_Weekly_Ledger.xls"
    detailed_path = base_str.replace(".xls", "_Detailed_Ledger.xls") if base_str.endswith(".xls") else base_str + "_Detailed_Ledger.xls"

    for out_file, content_xml in ((simple_path, wrap_wb(simple_sheet_xml)), (detailed_path, wrap_wb("".join(sheets_xml)))):
        while True:
            try:
                with open(out_file, "w", encoding="utf-8") as f:
                    f.write(content_xml)
                break
            except PermissionError:
                retry = input(
                    f"\nFile '{out_file}' is currently open in Excel. Close it and press Enter to retry (or type 'cancel'): "
                ).strip()
                if retry.lower() in ("cancel", "q"):
                    print("Excel export cancelled.")
                    return

    print(f"\nExported TWO Excel workbooks successfully:")
    print(f"  1. Client Simple Weekly Ledger : {simple_path}")
    print(f"  2. Detailed 5-Tab Ledger       : {detailed_path}")
