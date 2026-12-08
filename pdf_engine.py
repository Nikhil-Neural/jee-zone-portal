import io
import re
from datetime import datetime
from fpdf import FPDF
import pdfplumber


def _safe_text(val) -> str:
    """PDF core fonts (Helvetica) ke liye text ko safe Latin-1 mein clean karta hai."""
    if val is None:
        return ""
    text = " ".join(str(val).replace("₹", "Rs.").split())
    return text.encode("latin-1", "replace").decode("latin-1")


def _fmt_date(date_str: str | None) -> str:
    """'2026-04-05' ko '05-04-2026' Indian format mein dikhata hai."""
    if not date_str:
        return ""
    try:
        return datetime.strptime(str(date_str)[:10], "%Y-%m-%d").strftime("%d-%m-%Y")
    except Exception:
        return _safe_text(date_str)


def _fmt_amt(val: int | float) -> str:
    val_int = int(val or 0)
    return str(val_int) if val_int > 0 else ""


def _draw_wrapped_header(pdf: FPDF, headers: list[tuple[str, float]], row_h: float, font_size: int = 7):
    """Multi-line table headers ko exact alignment aur border ke saath draw karta hai."""
    start_x = pdf.get_x()
    start_y = pdf.get_y()
    pdf.set_font("Helvetica", "B", font_size)

    curr_x = start_x
    for title, width in headers:
        pdf.rect(curr_x, start_y, width, row_h)
        lines = title.split("\n")
        line_h = 3.2
        total_text_h = len(lines) * line_h
        text_y = start_y + (row_h - total_text_h) / 2

        for idx, line in enumerate(lines):
            pdf.set_xy(curr_x + 0.5, text_y + idx * line_h)
            pdf.cell(width - 1, line_h, _safe_text(line), border=0, align="C")

        curr_x += width

    pdf.set_xy(start_x, start_y + row_h)


# =========================================================
# 1. PINK FEE RECEIPT PDF GENERATOR (JEE ZONE FORMAT)
# =========================================================
def generate_receipt_pdf(receipt: dict) -> bytes:
    """
    JEE ZONE Pink Fee Receipt (A5 Portrait):
    Arrangement aur Bus Fare hataya gaya, Material Charge (Yearly) aur Manual Arrears joda gaya.
    """
    pdf = FPDF(orientation="P", unit="mm", format="A5")
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()

    # Soft pink receipt paper background
    pdf.set_fill_color(253, 232, 240)
    pdf.rect(0, 0, 148, 210, style="F")

    pdf.set_draw_color(55, 25, 40)
    pdf.set_text_color(45, 20, 35)
    pdf.set_line_width(0.45)
    pdf.rect(7, 7, 134, 196)

    # Top row: RECEIPT badge + Mobile numbers
    pdf.set_xy(54, 11)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(40, 7, "RECEIPT", border=1, align="C")

    pdf.set_xy(96, 10)
    pdf.set_font("Helvetica", "B", 8)
    pdf.cell(42, 4, "Mob.- 9905648726", align="R")
    pdf.set_xy(96, 14.5)
    pdf.cell(42, 4, "7488264947", align="R")

    # Main School Heading
    pdf.set_xy(10, 21)
    pdf.set_font("Helvetica", "B", 24)
    pdf.cell(128, 10, "JEE ZONE", align="C")

    pdf.set_xy(10, 32)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(128, 6, "Junior Competition Batches", align="C")

    # Address dark strip
    pdf.set_xy(11, 39.5)
    pdf.set_fill_color(55, 25, 40)
    pdf.set_text_color(255, 245, 250)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.cell(
        126,
        6.5,
        "Musadpur, Chhoti Pahari Road, Bihar Sharif (Nalanda)",
        border=0,
        align="C",
        fill=True,
    )

    pdf.set_text_color(45, 20, 35)

    # Sl. No. & Date
    pdf.set_xy(11, 51)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(16, 7, "Sl. No.")
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(48, 7, _safe_text(receipt.get("receipt_no", "")))

    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(14, 7, "Date :", align="R")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(48, 7, _fmt_date(receipt.get("paid_date")), border="B", align="C")

    # Student Name
    pdf.set_xy(11, 61)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(18, 7, "Name :")
    pdf.set_font("Helvetica", "B", 10.5)
    name_line = _safe_text(receipt.get("student_name", ""))
    if receipt.get("father_name"):
        name_line += f"  (S/o, D/o {_safe_text(receipt['father_name'])})"
    pdf.cell(108, 7, name_line, border="B")

    # Class, Roll No., Month
    pdf.set_xy(11, 71)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(13, 7, "Class:")
    pdf.set_font("Helvetica", "", 9.5)
    pdf.cell(33, 7, _safe_text(receipt.get("class_name", "")), border="B", align="C")

    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(17, 7, " Roll No.:")
    pdf.set_font("Helvetica", "", 9.5)
    pdf.cell(13, 7, _safe_text(receipt.get("roll_no", "")), border="B", align="C")

    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(14, 7, " Month:")
    pdf.set_font("Helvetica", "", 8.5)
    pdf.cell(36, 7, _safe_text(receipt.get("month_display", "")), border="B", align="C")

    # Fee Table Header
    table_x = 11
    table_y = 84
    col_w = [14, 74, 26, 12]

    pdf.set_xy(table_x, table_y)
    pdf.set_fill_color(55, 25, 40)
    pdf.set_text_color(255, 245, 250)
    pdf.set_font("Helvetica", "B", 9.5)
    for w, h_text in zip(col_w, ["No.", "Fee Description", "Rs.", "P."]):
        pdf.cell(w, 8, h_text, border=1, align="C", fill=True)

    # Fee Rows (No Arrangement, No Bus Fare)
    pdf.set_text_color(45, 20, 35)
    pdf.set_font("Helvetica", "", 10)
    arr_val = int(receipt.get("arrears_fee", 0))
    disc_val = int(receipt.get("discount", 0))

    fee_rows = [
        ("1.", "Admission Fee", receipt.get("admission_fee", 0)),
        ("2.", "Tuition Fee", receipt.get("tuition_fee", 0)),
        ("3.", "Miscellaneous Charge", receipt.get("misc_fee", 0)),
        ("4.", "Material Charge (Yearly)", receipt.get("material_fee", 0)),
        ("5.", "Arrears (if any)" if arr_val > 0 else "", arr_val),
        ("6.", "Discount (Adjusted)" if disc_val > 0 else "", f"-{disc_val}" if disc_val > 0 else ""),
    ]

    curr_y = table_y + 8
    row_h = 11
    for no_lbl, desc, amt in fee_rows:
        pdf.set_xy(table_x, curr_y)
        amt_str = amt if isinstance(amt, str) else _fmt_amt(amt)
        paise_str = "00" if amt_str and not amt_str.startswith("-") else ""

        pdf.cell(col_w[0], row_h, no_lbl, border="LR", align="C")
        pdf.cell(col_w[1], row_h, f"  {_safe_text(desc)}", border="LR", align="L")
        pdf.cell(col_w[2], row_h, f"{amt_str}  ", border="LR", align="R")
        pdf.cell(col_w[3], row_h, paise_str, border="LR", align="C")
        curr_y += row_h

    # Total Received Row
    pdf.set_xy(table_x, curr_y)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(col_w[0] + col_w[1], 10, "TOTAL RECEIVED -   ", border="TB", align="R")
    pdf.cell(col_w[2], 10, f"Rs. {int(receipt.get('total', 0))}  ", border="TB", align="R")
    pdf.cell(col_w[3], 10, "00", border="TB", align="C")

    # Payment Mode, Partial Balance Note & Remarks
    curr_y += 13
    pdf.set_xy(11, curr_y)
    pdf.set_font("Helvetica", "", 8.5)
    mode_str = f"Payment Mode: {_safe_text(receipt.get('payment_mode', 'Cash'))}"
    if int(receipt.get("balance", 0)) > 0:
        mode_str += f"  |  Receipt Balance: Rs. {int(receipt['balance'])}"
    if receipt.get("remarks"):
        mode_str += f"  |  Remarks: {_safe_text(receipt['remarks'])}"
    pdf.cell(126, 6, mode_str, align="L")

    # Signature Line
    pdf.set_xy(88, 186)
    pdf.set_font("Helvetica", "BI", 10)
    pdf.cell(48, 7, "Signature", border="T", align="C")

    return bytes(pdf.output())


# =========================================================
# 2. YELLOW BILL BOOK PDF GENERATOR (APRIL - MARCH LEDGER)
# =========================================================
def generate_bill_book_pdf(
    student: dict,
    ledger: list[dict],
    session_start_year: int,
    till_due: int | None = None,
) -> bytes:
    """
    Yellow Bill Book (A4 Portrait) exact 11-column April-March ledger:
    - Col 5: Bus/Rickshaw Fare (khaali — parent to driver)
    - Col 6: Material Charge (Yearly)
    - Col 7: Arrears if any (manual only)
    """
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()

    pdf.set_fill_color(255, 250, 205)
    pdf.rect(0, 0, 210, 297, style="F")

    pdf.set_draw_color(40, 40, 20)
    pdf.set_text_color(25, 25, 15)
    pdf.set_line_width(0.35)

    margin_x = 8
    usable_w = 194

    # Top Header
    pdf.set_xy(margin_x + 4, 10)
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(40, 8, f"No. {_safe_text(student.get('bill_book_no') or '-')}", align="L")

    pdf.set_xy(margin_x, 9)
    pdf.set_font("Helvetica", "B", 20)
    pdf.cell(usable_w, 9, "BILL BOOK", align="C")

    # Parent & Phone Line (clean spacing)
    pdf.set_xy(margin_x, 21)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(63, 6, "Parent's/Guardian's Name & Address:")
    pdf.set_font("Helvetica", "", 9.5)
    parent_addr = f"Shri {_safe_text(student.get('father_name', ''))}"
    if student.get("address"):
        parent_addr += f", {_safe_text(student['address'])}"
    pdf.cell(79, 6, parent_addr, border="B")

    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(18, 6, " Phone:", align="R")
    pdf.set_font("Helvetica", "", 9.5)
    pdf.cell(34, 6, _safe_text(student.get("phone_call", "")), border="B", align="C")

    # Top Student Info Box
    pdf.set_xy(margin_x, 31)
    info_headers = [
        ("No. & Date\nof Admission", 32),
        ("Student's Name", 42),
        ("Class", 26),
        ("Roll\nNo.", 12),
        ("Rate /\nMonth", 18),
        ("Plan", 16),
        ("Ref.\n(Super/Infra)", 24),
        ("Remarks", 24),
    ]
    _draw_wrapped_header(pdf, info_headers, row_h=9, font_size=7.5)

    adm_text = " / ".join(
        p for p in [_safe_text(student.get("admission_no")), _fmt_date(student.get("admission_date"))] if p
    )
    rate_str = str(int(student.get("monthly_tuition_fee", 0)))
    ref_str = " / ".join(
        p for p in [_safe_text(student.get("ref_super")), _safe_text(student.get("ref_infra"))] if p
    )

    row_vals = [
        (adm_text, 32, "C"),
        (_safe_text(student.get("name", "")), 42, "L"),
        (_safe_text(student.get("class_name", "")), 26, "C"),
        (_safe_text(student.get("roll_no", "")), 12, "C"),
        (rate_str, 18, "C"),
        (_safe_text(student.get("payment_plan", "")), 16, "C"),
        (ref_str, 24, "C"),
        (_safe_text(student.get("remarks", "")), 24, "L"),
    ]

    pdf.set_font("Helvetica", "B", 6.8)
    pdf.set_x(margin_x)
    for text_val, w, align in row_vals:
        display = f" {text_val}" if align == "L" and text_val else text_val
        pdf.cell(w, 8.5, display[:28], border=1, align=align)
    pdf.ln(8.5)

    # Year Heading
    pdf.set_xy(margin_x, 52)
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(
        usable_w,
        8,
        f"SESSION YEAR {session_start_year} - {str(session_start_year + 1)[-2:]}",
        align="C",
    )

    # Main 11-Column Ledger Table
    pdf.set_xy(margin_x, 62)
    ledger_headers = [
        ("Month", 20),
        ("Admission\nCharge", 15),
        ("Miscell.\nCharge", 15),
        ("Tuition\nFee", 15),
        ("Bus/Rick.\nFare", 16),
        ("Material\nCharge", 15),
        ("Arrears\nif any", 15),
        ("Total Due\nfor Month", 16),
        ("Amount\nCollected", 16),
        ("Balance", 15),
        ("Receipt No. & Date", 36),
    ]
    _draw_wrapped_header(pdf, ledger_headers, row_h=11, font_size=7)

    pdf.set_font("Helvetica", "B", 7.5)
    pdf.set_x(margin_x)
    for idx, (_, w) in enumerate(ledger_headers, start=1):
        pdf.cell(w, 5.5, str(idx), border=1, align="C")
    pdf.ln(5.5)

    col_widths = [w for _, w in ledger_headers]
    month_row_h = 15.5

    for row in ledger:
        pdf.set_x(margin_x)
        is_blank_month = row.get("status") in ("N/A", "Upcoming")

        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(col_widths[0], month_row_h, f" {_safe_text(row['month_name'])}", border=1, align="L")

        pdf.set_font("Helvetica", "", 8)
        if is_blank_month:
            for w in col_widths[1:]:
                pdf.cell(w, month_row_h, "", border=1, align="C")
        else:
            numeric_vals = [
                _fmt_amt(row.get("admission_charge")),
                _fmt_amt(row.get("misc_charge")),
                _fmt_amt(row.get("tuition_fee")),
                "",  # Col 5: Bus/Rickshaw Fare hamesha khaali (Parent to Driver)
                _fmt_amt(row.get("material_charge")),
                _fmt_amt(row.get("arrears")),
                _fmt_amt(row.get("total_due")),
                _fmt_amt(row.get("amount_collected")),
                str(int(row.get("balance", 0))) if row.get("total_due", 0) > 0 else "",
            ]
            for val_str, w in zip(numeric_vals, col_widths[1:10]):
                pdf.cell(w, month_row_h, val_str, border=1, align="C")

            rec_x = pdf.get_x()
            rec_y = pdf.get_y()
            pdf.rect(rec_x, rec_y, col_widths[10], month_row_h)
            rec_txt = _safe_text(row.get("receipt_info", ""))
            if rec_txt:
                pdf.set_font("Helvetica", "", 6.8)
                pdf.set_xy(rec_x + 1, rec_y + 2)
                pdf.multi_cell(col_widths[10] - 2, 3.3, rec_txt[:65], border=0, align="L")
            pdf.set_xy(rec_x + col_widths[10], rec_y)

        pdf.ln(month_row_h)

    # Bottom Footer Totals
    active_rows = [r for r in ledger if r.get("status") not in ("N/A", "Upcoming")]
    total_collected = sum(int(r.get("amount_collected", 0)) for r in active_rows)
    if till_due is None:
        total_billed = sum(int(r.get("total_due", 0)) for r in active_rows)
        till_due = max(0, total_billed - total_collected)

    pdf.set_xy(margin_x, 272)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(
        usable_w,
        7,
        f"Total Collected (Session): Rs. {total_collected}     |     Till Due (Ab tak ka): Rs. {till_due}",
        border=1,
        align="C",
    )

    pdf.set_xy(margin_x, 282)
    pdf.set_font("Helvetica", "I", 7.5)
    pdf.cell(usable_w, 5, "JEE ZONE / Samarpann Concept School - Digital Bill Book", align="R")

    return bytes(pdf.output())


# =========================================================
# 3. ZERO-HALLUCINATION RESULT PDF PARSER (WEEKLY / MONTHLY)
# =========================================================
def _suggest_class_from_text(text: str) -> str | None:
    """PDF header (jaise 'Class:- S - A 2') se exact Class dropdown option guess karta hai."""
    m = re.search(r"Class\s*[:-]+\s*([^\n]+)", text, flags=re.IGNORECASE)
    if not m:
        return None

    raw = re.sub(r"\s+", " ", m.group(1)).strip().upper()
    compact = re.sub(r"[^A-Z0-9]", "", raw)

    mapping = {
        "MILITARY": "Military",
        "SA1": "Senior - A (1st)",
        "SENIORA1": "Senior - A (1st)",
        "SENIORA1ST": "Senior - A (1st)",
        "SA2": "Senior - A (2nd)",
        "SENIORA2": "Senior - A (2nd)",
        "SENIORA2ND": "Senior - A (2nd)",
        "SB": "Senior - B",
        "SENIORB": "Senior - B",
        "SC": "Senior - C",
        "SENIORC": "Senior - C",
        "JA": "Junior - A",
        "JUNIORA": "Junior - A",
        "JB": "Junior - B",
        "JUNIORB": "Junior - B",
        "JC": "Junior - C",
        "JUNIORC": "Junior - C",
    }
    return mapping.get(compact)


def _detect_date_from_text(text: str) -> str | None:
    """PDF header se Indian date (DD/MM/YYYY) nikaal kar YYYY-MM-DD deta hai."""
    m = re.search(r"\b(\d{1,2})[/\-](\d{1,2})[/\-](20\d{2})\b", text)
    if not m:
        return None
    day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        return datetime(year, month, day).strftime("%Y-%m-%d")
    except ValueError:
        return None


def parse_result_pdf(file_source) -> dict:
    """
    pdfplumber se Weekly/Monthly result PDF ke saare pages se exact
    Roll No, PDF Name, Total Marks aur Rank extract karta hai.
    Page 1 aur Page 2 ke alag column counts ko bina error handle karta hai.
    """
    if isinstance(file_source, (bytes, bytearray)):
        source = io.BytesIO(file_source)
    else:
        source = file_source

    detected_date = None
    detected_class = None
    rows_by_roll: dict[int, dict] = {}

    with pdfplumber.open(source) as pdf:
        for page_idx, page in enumerate(pdf.pages):
            if page_idx == 0:
                first_text = page.extract_text() or ""
                detected_date = _detect_date_from_text(first_text)
                detected_class = _suggest_class_from_text(first_text)

            tables = page.extract_tables() or []
            for table in tables:
                for raw_row in table:
                    if not raw_row:
                        continue

                    non_empty = [
                        " ".join(str(cell).split())
                        for cell in raw_row
                        if cell is not None and " ".join(str(cell).split())
                    ]

                    # Kam se kam Roll No, Name, Rank (ya Total + Rank) hona chahiye
                    if len(non_empty) < 3:
                        continue

                    # Column 0 must be numeric Roll No (header rows skip ho jayengi)
                    if not re.fullmatch(r"\d+", non_empty[0]):
                        continue

                    rank_cell = non_empty[-1]
                    rank_match = re.fullmatch(r"(\d+)(?:st|nd|rd|th)?", rank_cell, flags=re.IGNORECASE)
                    if not rank_match:
                        continue

                    roll_no = int(non_empty[0])
                    raw_name = non_empty[1]
                    rank_num = int(rank_match.group(1))
                    rank_label = rank_cell

                    # Second-to-last non-empty cell hamesha Total Marks hota hai
                    total_marks = 0
                    if len(non_empty) >= 4 and re.fullmatch(r"\d+", non_empty[-2]):
                        total_marks = int(non_empty[-2])

                    rows_by_roll[roll_no] = {
                        "roll_no": roll_no,
                        "raw_pdf_name": raw_name,
                        "total_marks": total_marks,
                        "rank_num": rank_num,
                        "rank_label": rank_label,
                    }

    # Rank aur Roll ke clean order mein sort karo
    extracted_rows = sorted(
        rows_by_roll.values(),
        key=lambda r: (r["rank_num"], r["roll_no"]),
    )

    return {
        "detected_date": detected_date,
        "detected_class": detected_class,
        "rows": extracted_rows,
    }


def match_parsed_results(
    parsed_rows: list[dict],
    class_students: list[dict],
    class_name: str,
    test_type: str,
    test_date: str,
) -> tuple[list[dict], list[dict]]:
    """
    PDF se aaye rows ko selected Class ke active students se ROLL NO ke basis par match karta hai.
    Returns:
      1. preview_rows: UI verification table dikhane ke liye
      2. ready_to_save: Supabase test_results table mein upsert karne ke liye
    """
    student_by_roll = {int(s["roll_no"]): s for s in class_students}

    preview_rows = []
    ready_to_save = []

    for r in parsed_rows:
        roll = int(r["roll_no"])
        matched = student_by_roll.get(roll)

        if matched:
            preview_rows.append(
                {
                    "Roll No": roll,
                    "PDF Name": r["raw_pdf_name"],
                    "Match": "✅ Matched",
                    "Database Student": f"{matched['name']} (Father: {matched['father_name']})",
                    "Total Marks": r["total_marks"],
                    "Rank": r["rank_label"],
                }
            )
            ready_to_save.append(
                {
                    "student_id": matched["id"],
                    "test_type": test_type,
                    "test_date": test_date,
                    "class_name": class_name,
                    "roll_no": roll,
                    "total_marks": int(r["total_marks"]),
                    "rank_num": int(r["rank_num"]),
                    "rank_label": r["rank_label"],
                    "raw_pdf_name": r["raw_pdf_name"],
                }
            )
        else:
            preview_rows.append(
                {
                    "Roll No": roll,
                    "PDF Name": r["raw_pdf_name"],
                    "Match": "❌ DB Mein Nahi Mila",
                    "Database Student": "-",
                    "Total Marks": r["total_marks"],
                    "Rank": r["rank_label"],
                }
            )

    return preview_rows, ready_to_save