import io
import json
import html
from datetime import date, datetime
import pandas as pd
import streamlit as st

from auth import require_login, logout_button
from db import (
    SchoolDB,
    CLASS_LIST,
    PAYMENT_PLANS,
    PAYMENT_MODES,
    BLOOD_GROUPS,
    MATERIAL_BOOKS,
    MATERIAL_ASSIGNMENTS,
    ALL_MATERIAL_ITEMS,
)
from pdf_engine import (
    generate_receipt_pdf,
    generate_bill_book_pdf,
    parse_result_pdf,
    match_parsed_results,
)

# =========================================================
# PAGE CONFIG & CLEAN BOXED UI STYLES
# =========================================================
st.set_page_config(
    page_title="JEE ZONE / School Portal",
    page_icon="🏫",
    layout="centered",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    .profile-shell {
        border: 1px solid rgba(148, 163, 184, 0.35);
        border-radius: 14px;
        overflow: hidden;
        background: rgba(148, 163, 184, 0.04);
        margin-top: 8px;
        margin-bottom: 14px;
    }
    .profile-banner {
        padding: 16px 18px;
        background: linear-gradient(135deg, rgba(37, 99, 235, 0.22), rgba(15, 23, 42, 0.25));
        border-bottom: 1px solid rgba(148, 163, 184, 0.28);
    }
    .profile-name {
        font-size: 1.32rem;
        font-weight: 800;
        margin-bottom: 8px;
        letter-spacing: 0.2px;
    }
    .pill-row {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
    }
    .info-pill {
        display: inline-block;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 0.82rem;
        font-weight: 600;
        background: rgba(148, 163, 184, 0.16);
        border: 1px solid rgba(148, 163, 184, 0.32);
    }
    .section-box {
        padding: 14px 16px;
        border-bottom: 1px solid rgba(148, 163, 184, 0.22);
    }
    .section-box:last-child {
        border-bottom: none;
    }
    .section-title {
        font-size: 0.78rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.8px;
        opacity: 0.75;
        margin-bottom: 10px;
    }
    .status-stack {
        display: grid;
        grid-template-columns: 1fr;
        gap: 9px;
    }
    .status-card {
        padding: 11px 14px;
        border-radius: 10px;
        border: 1px solid rgba(148, 163, 184, 0.28);
        border-left-width: 5px;
        font-size: 0.9rem;
        line-height: 1.45;
    }
    .status-green {
        background: rgba(22, 163, 74, 0.14);
        border-left-color: #22c55e;
    }
    .status-red {
        background: rgba(220, 38, 38, 0.14);
        border-left-color: #ef4444;
    }
    .status-blue {
        background: rgba(37, 99, 235, 0.14);
        border-left-color: #3b82f6;
    }
    .status-sub {
        font-size: 0.82rem;
        opacity: 0.9;
        margin-top: 4px;
    }
    .contact-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
        gap: 10px;
    }
    .contact-btn {
        display: block;
        text-decoration: none !important;
        padding: 11px 14px;
        border-radius: 10px;
        border: 1px solid rgba(148, 163, 184, 0.32);
        background: rgba(148, 163, 184, 0.08);
        color: inherit !important;
        font-weight: 700;
        text-align: center;
    }
    .contact-btn:hover {
        border-color: #3b82f6;
        background: rgba(59, 130, 246, 0.15);
    }
    .contact-label {
        display: block;
        font-size: 0.74rem;
        font-weight: 500;
        opacity: 0.72;
        margin-bottom: 2px;
    }
    .detail-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
        gap: 10px;
    }
    .detail-cell {
        padding: 9px 12px;
        border-radius: 9px;
        border: 1px solid rgba(148, 163, 184, 0.25);
        background: rgba(148, 163, 184, 0.06);
    }
    .detail-label {
        font-size: 0.73rem;
        opacity: 0.7;
        margin-bottom: 3px;
    }
    .detail-val {
        font-size: 0.94rem;
        font-weight: 700;
        word-break: break-word;
    }
    .empty-search-box {
        padding: 20px 16px;
        border-radius: 12px;
        border: 1px dashed rgba(148, 163, 184, 0.45);
        text-align: center;
        opacity: 0.85;
        margin-top: 10px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

if not require_login():
    st.stop()


@st.cache_resource
def get_db() -> SchoolDB:
    return SchoolDB()


def _esc(val) -> str:
    if val is None or str(val).strip() == "":
        return "-"
    return html.escape(str(val).strip())


def _render_html(raw_html: str):
    """Blank lines aur extra spaces hatakar HTML render karta hai taaki Markdown use code block na banaye."""
    cleaned = "\n".join(line.strip() for line in raw_html.splitlines() if line.strip())
    st.markdown(cleaned, unsafe_allow_html=True)


def _parse_iso_date(val: str | None) -> date | None:
    if not val:
        return None
    try:
        return datetime.strptime(str(val)[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def _fmt_indian_date(val: str | None) -> str:
    d = _parse_iso_date(val)
    return d.strftime("%d-%m-%Y") if d else "-"


# =========================================================
# REUSABLE UI: ZERO-DEFAULT SEARCH + DIRECT MATCH (NO EXTRA DROPDOWN)
# =========================================================
def select_student_ui(
    db: SchoolDB,
    key_prefix: str,
    show_showcase: bool = True,
) -> dict | None:
    """
    Default pe koi student nahi khulega.
    User Class + Roll No ya Naam daalega tabhi student khulega.
    Exact 1 match pe seedha result dikhega (koi extra dropdown nahi).
    """
    f1, f2, f3 = st.columns([2, 1, 2])
    sel_class = f1.selectbox(
        "Class",
        options=["-- Class Chunein --"] + CLASS_LIST,
        index=0,
        key=f"{key_prefix}_cls",
    )
    roll_q = f2.text_input(
        "Roll No",
        placeholder="e.g. 7",
        key=f"{key_prefix}_roll",
    ).strip()
    name_q = f3.text_input(
        "Student Name",
        placeholder="Naam / Phone...",
        key=f"{key_prefix}_name",
    ).strip()

    class_picked = sel_class != "-- Class Chunein --"

    # Case 1: User ne abhi kuch search nahi kiya
    if not class_picked and not roll_q and not name_q:
        st.markdown(
            """
            <div class="empty-search-box">
                🔍 <b>Student Search Karein</b><br/>
                <span style="font-size:0.86rem;">Record dekhne ke liye upar <b>Class + Roll No</b> ya <b>Student Name</b> daalein.</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return None

    # Case 2: Sirf Class select ki hai, Roll ya Name abhi nahi daala
    if class_picked and not roll_q and not name_q:
        cls_count = len(db.filter_students(class_name=sel_class, active_only=True))
        st.markdown(
            f"""
            <div class="empty-search-box">
                📂 <b>{_esc(sel_class)}</b> ({cls_count} active students)<br/>
                <span style="font-size:0.86rem;">Ab <b>Roll No</b> ya <b>Student Name</b> type karein.</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return None

    matched = db.filter_students(
        class_name=sel_class if class_picked else "All Classes",
        roll_no=roll_q,
        name_query=name_q,
        active_only=True,
    )

    if not matched:
        st.warning("Is Class / Roll No / Naam se koi active student nahi mila.")
        return None

    # Case 3: Exact 1 match -> Seedha open (zero extra click!)
    if len(matched) == 1:
        student = matched[0]
    else:
        # Case 4: Sirf naam ya bina class ke roll pe >1 match aaye toh tap karke choose karein
        st.caption(f"{len(matched)} students mile — sahi student par tap karein (ya Class + Roll No dono bharein):")
        student_map = {
            f"{s['name']} | Roll {s['roll_no']} | {s['class_name']} | Father: {s['father_name']}": s
            for s in matched
        }
        chosen_label = st.radio(
            "Matching Students",
            options=list(student_map.keys()),
            index=None,
            label_visibility="collapsed",
            key=f"{key_prefix}_multi_pick",
        )
        if not chosen_label:
            return None
        student = student_map[chosen_label]

    if show_showcase:
        st.markdown(
            f"""
            <div class="profile-shell">
                <div class="profile-banner" style="border-bottom:none;">
                    <div class="profile-name">🎓 {_esc(student['name'])}</div>
                    <div class="pill-row">
                        <span class="info-pill">Roll No: {_esc(student['roll_no'])}</span>
                        <span class="info-pill">Class: {_esc(student['class_name'])}</span>
                        <span class="info-pill">Father: {_esc(student['father_name'])}</span>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    return student


# =========================================================
# REUSABLE UI: TAB 4 (WEEKLY) & TAB 5 (MONTHLY) RESULTS
# =========================================================
def render_results_tab(db: SchoolDB, test_type: str, key_prefix: str):
    st.subheader(f"🏆 {test_type} Top-10 & Progress Tracker")

    mode = st.radio(
        "Kya Karna Hai?",
        options=["🔍 Student Record Dekhein", f"📤 {test_type} Result PDF Upload Karein"],
        horizontal=True,
        key=f"{key_prefix}_mode",
    )

    st.divider()

    if mode.startswith("🔍"):
        student = select_student_ui(db, f"{key_prefix}_lookup", show_showcase=True)
        if not student:
            return

        summary = db.get_student_test_summary(student["id"], test_type)

        with st.container(border=True):
            m1, m2, m3 = st.columns(3)
            m1.metric(f"{test_type} Top-10", f"{summary['top10_count']} Baar")
            m2.metric("Best Rank", summary["best_rank_label"])
            m3.metric("Total Tests", summary["total_tests"])

        if summary["records"]:
            st.markdown(f"#### 📜 {test_type} Test History")
            df = pd.DataFrame(summary["records"])[
                ["test_date", "class_name", "total_marks", "rank_label", "rank_num"]
            ].copy()
            df["Top 10?"] = df.apply(
                lambda r: "✅ Yes" if (int(r["total_marks"]) > 0 and int(r["rank_num"]) <= 10) else "No",
                axis=1,
            )
            df["test_date"] = df["test_date"].apply(_fmt_indian_date)
            df = df[["test_date", "class_name", "total_marks", "rank_label", "Top 10?"]]
            df.columns = ["Test Date", "Class", "Total Marks", "Rank", "Top 10?"]
            st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            st.info(f"{student['name']} ka abhi tak koi {test_type} test record upload nahi hua hai.")

    else:
        st.caption(
            f"School ka {test_type} result PDF upload karein. System pure Python (pdfplumber) se "
            "Class + Roll No match karke pehle preview dikhayega — confirm karne par hi save hoga."
        )

        uploaded_pdf = st.file_uploader(
            f"{test_type} Result PDF Chunein",
            type=["pdf"],
            key=f"{key_prefix}_uploader",
        )

        if not uploaded_pdf:
            chk_cls = st.selectbox(
                "Check karein is class ke kaunse dates already uploaded hain:",
                options=CLASS_LIST,
                key=f"{key_prefix}_chk_cls",
            )
            existing_dates = db.get_uploaded_test_dates(chk_cls, test_type)
            if existing_dates:
                st.caption("Already uploaded dates: " + ", ".join(_fmt_indian_date(d) for d in existing_dates[:10]))
            else:
                st.caption(f"{chk_cls} ka abhi tak koi {test_type} PDF upload nahi hua hai.")
            return

        try:
            parsed = parse_result_pdf(uploaded_pdf.getvalue())
        except Exception as e:
            st.error(f"PDF read karne mein error aaya: {e}")
            return

        if not parsed["rows"]:
            st.error("Is PDF mein valid Roll No / Rank table nahi mila. Check karein ki yeh digital table PDF hai (photo scan nahi).")
            return

        default_cls_idx = (
            CLASS_LIST.index(parsed["detected_class"])
            if parsed["detected_class"] in CLASS_LIST
            else 0
        )
        default_dt = _parse_iso_date(parsed["detected_date"]) or date.today()

        c1, c2 = st.columns(2)
        confirm_class = c1.selectbox(
            "Class Confirm Karein *",
            options=CLASS_LIST,
            index=default_cls_idx,
            key=f"{key_prefix}_up_cls_{uploaded_pdf.name}",
        )
        confirm_date = c2.date_input(
            "Test Date Confirm Karein *",
            value=default_dt,
            key=f"{key_prefix}_up_dt_{uploaded_pdf.name}",
        )

        class_students = db.filter_students(class_name=confirm_class, active_only=True)
        preview_rows, ready_to_save = match_parsed_results(
            parsed_rows=parsed["rows"],
            class_students=class_students,
            class_name=confirm_class,
            test_type=test_type,
            test_date=confirm_date.isoformat(),
        )

        total_extracted = len(preview_rows)
        matched_count = len(ready_to_save)
        unmatched_count = total_extracted - matched_count

        with st.container(border=True):
            s1, s2, s3 = st.columns(3)
            s1.metric("PDF Mein Students", total_extracted)
            s2.metric("✅ DB Se Matched", matched_count)
            s3.metric("❌ DB Mein Nahi Mile", unmatched_count)

        st.dataframe(pd.DataFrame(preview_rows), use_container_width=True, hide_index=True)

        if unmatched_count > 0:
            st.warning(
                f"{unmatched_count} Roll No database ({confirm_class}) mein nahi mile — "
                "sirf matched students ka result save hoga. Baaki bacho ko Tab 6 (Admission) mein add karne ke baad same PDF dobara upload kar sakte hain."
            )

        if matched_count > 0:
            if st.button(
                f"💾 Confirm & Save {matched_count} Matched Results",
                type="primary",
                use_container_width=True,
                key=f"{key_prefix}_save_btn",
            ):
                try:
                    saved_n = db.save_test_results(ready_to_save)
                    st.session_state["flash_msg"] = (
                        f"{confirm_class} ({_fmt_indian_date(confirm_date.isoformat())}) ke "
                        f"{saved_n} {test_type} results save ho gaye!"
                    )
                    st.rerun()
                except Exception as e:
                    st.error(f"Save fail hua: {e}")


# =========================================================
# MAIN APP HEADER (CLEAN — NO TOP ACTIVE MONTH DROPDOWN)
# =========================================================
db = get_db()
session_year = db.get_academic_session_year()
academic_months = db.get_academic_months(session_year)
curr_month = date.today().strftime("%Y-%m")
default_m_idx = academic_months.index(curr_month) if curr_month in academic_months else 0

st.sidebar.title("🏫 School Portal")
st.sidebar.caption(f"Staff: **{st.session_state.get('logged_in_user', 'admin')}**")
logout_button()
st.sidebar.divider()
st.sidebar.markdown("#### 🛡️ Data Backup")
if st.sidebar.button("📦 Backup File Taiyaar Karein", use_container_width=True):
    try:
        students_raw = db.client.table("students").select("*").order("id").execute().data
        fees_raw = db.client.table("fee_payments").select("*").order("id").execute().data
        tests_raw = db.client.table("test_results").select("*").order("id").execute().data

        def _to_clean_df(rows):
            if not rows:
                return pd.DataFrame([{"Info": "No records yet"}])
            df = pd.DataFrame(rows)
            for col in df.columns:
                df[col] = df[col].apply(
                    lambda x: json.dumps(x) if isinstance(x, (dict, list)) else x
                )
            return df

        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            _to_clean_df(students_raw).to_excel(writer, sheet_name="Students", index=False)
            _to_clean_df(fees_raw).to_excel(writer, sheet_name="Fee_Payments", index=False)
            _to_clean_df(tests_raw).to_excel(writer, sheet_name="Test_Results", index=False)

        st.session_state["backup_xlsx"] = buf.getvalue()
        st.session_state["backup_name"] = f"JEE_ZONE_Backup_{date.today().isoformat()}.xlsx"
    except Exception as e:
        st.sidebar.error(f"Backup error: {e}")

if "backup_xlsx" in st.session_state:
    st.sidebar.download_button(
        label="📥 Download Excel Backup",
        data=st.session_state["backup_xlsx"],
        file_name=st.session_state["backup_name"],
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
        use_container_width=True,
    )

h1, h2 = st.columns([3, 1])
h1.markdown("### 🏫 JEE ZONE / School Portal")
if h2.button("🔄 Refresh", use_container_width=True):
    st.rerun()

if "flash_msg" in st.session_state:
    st.success(st.session_state.pop("flash_msg"))

# =========================================================
# 6 MAIN TABS (COMPACT NAMES SO ALL 6 FIT CLEANLY)
# =========================================================
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(
    [
        "1. Details",
        "2. Material",
        "3. Fees & Bill",
        "4. Weekly",
        "5. Monthly",
        "6. Admission",
    ]
)

# =========================================================
# TAB 1: STUDENT DETAILS (PROPER BOXED CARD DESIGN)
# =========================================================
with tab1:
    student = select_student_ui(db, "t1", show_showcase=False)
    if student:
        payments = db.get_student_payments(student["id"])
        fee_summary = db.get_student_till_due_summary(student, payments, session_year)
        mat_info = db.get_study_material_summary(student)
        live_age = db.calculate_age(student.get("dob"))

        # Fee status HTML block (Till Due — Ab tak ka)
        fee_status = fee_summary["status"]
        till_due_amt = fee_summary["till_due"]
        plan_txt = _esc(student["payment_plan"])

        if fee_status == "Paid":
            fee_cls = "status-green"
            fee_head = "✅ Fees (Till Due — Ab tak ka): PAID (₹0 Baki)"
            fee_sub = f"Payment Cycle: <b>{plan_txt}</b> | Total Collected: ₹{fee_summary['total_collected']}"
        elif fee_status == "Partial":
            fee_cls = "status-red"
            fee_head = f"⚠️ Fees (Till Due — Ab tak ka): PARTIAL — Baki ₹{till_due_amt}"
            fee_sub = f"Payment Cycle: <b>{plan_txt}</b> — Jama karne ke liye <b>Tab 3 (Fees & Bill)</b> mein jayein."
        else:
            fee_cls = "status-red"
            fee_head = f"❌ Fees (Till Due — Ab tak ka): PENDING — Baki ₹{till_due_amt}"
            fee_sub = f"Payment Cycle: <b>{plan_txt}</b> — Jama karne ke liye <b>Tab 3 (Fees & Bill)</b> mein jayein."

        # Study Material HTML block (Green sirf jab 8/8 complete ho)
        if mat_info["is_complete"]:
            mat_cls = "status-green"
            mat_head = f"✅ Study Material: COMPLETE ({mat_info['done_count']}/{mat_info['total_count']})"
            mat_sub = f"Last Updated: {_fmt_indian_date(student.get('material_updated_at'))}"
        else:
            mat_cls = "status-red"
            missing_str = _esc(", ".join(mat_info["missing_labels"]))
            mat_head = f"❌ Study Material: INCOMPLETE ({mat_info['done_count']}/{mat_info['total_count']})"
            mat_sub = f"Baki: {missing_str} — Update karne ke liye <b>Tab 2 (Material)</b> mein jayein."

        # Vehicle HTML block (Parent to Driver — school fee mein shamil nahi)
        if student["uses_vehicle"]:
            veh_head = "🚌 School Vehicle: YES"
            veh_sub = "Fare: Parent to Driver (School fee se alag)"
        else:
            veh_head = "🚶 School Vehicle: NO"
            veh_sub = "Self Transport"

        call_num = _esc(student["phone_call"])
        wa_num = _esc(student.get("phone_whatsapp") or student["phone_call"])

        # Complete Boxed Master Student Card (Priority Order — Saare 16 Points)
        _render_html(
            f"""
            <div class="profile-shell">
                <div class="profile-banner">
                    <div class="profile-name">🎓 {_esc(student['name'])}</div>
                    <div class="pill-row">
                        <span class="info-pill">Roll No: {_esc(student['roll_no'])}</span>
                        <span class="info-pill">Class: {_esc(student['class_name'])}</span>
                        <span class="info-pill">Father: {_esc(student['father_name'])}</span>
                        <span class="info-pill">Bill Book: #{_esc(student.get('bill_book_no'))}</span>
                    </div>
                </div>

                <div class="section-box">
                    <div class="section-title">Live Status & Alerts</div>
                    <div class="status-stack">
                        <div class="status-card {fee_cls}">
                            <div><b>{fee_head}</b></div>
                            <div class="status-sub">{fee_sub}</div>
                        </div>
                        <div class="status-card {mat_cls}">
                            <div><b>{mat_head}</b></div>
                            <div class="status-sub">{mat_sub}</div>
                        </div>
                        <div class="status-card status-blue">
                            <div><b>{veh_head}</b></div>
                            <div class="status-sub">{veh_sub}</div>
                        </div>
                    </div>
                </div>

                <div class="section-box">
                    <div class="section-title">Direct Contact (Tap to Call / WhatsApp)</div>
                    <div class="contact-grid">
                        <a class="contact-btn" href="tel:{call_num}">
                            <span class="contact-label">Phone (Call)</span>
                            📞 {call_num}
                        </a>
                        <a class="contact-btn" href="https://wa.me/91{wa_num}" target="_blank">
                            <span class="contact-label">WhatsApp</span>
                            💬 {wa_num}
                        </a>
                    </div>
                </div>

                <div class="section-box">
                    <div class="section-title">School Identity</div>
                    <div class="detail-grid">
                        <div class="detail-cell">
                            <div class="detail-label">Class</div>
                            <div class="detail-val">{_esc(student['class_name'])}</div>
                        </div>
                        <div class="detail-cell">
                            <div class="detail-label">Roll No.</div>
                            <div class="detail-val">{_esc(student['roll_no'])}</div>
                        </div>
                        <div class="detail-cell">
                            <div class="detail-label">Father's Name</div>
                            <div class="detail-val">{_esc(student['father_name'])}</div>
                        </div>
                        <div class="detail-cell">
                            <div class="detail-label">Mother's Name</div>
                            <div class="detail-val">{_esc(student.get('mother_name'))}</div>
                        </div>
                        <div class="detail-cell">
                            <div class="detail-label">Date of Admission</div>
                            <div class="detail-val">{_fmt_indian_date(student.get('admission_date'))}</div>
                        </div>
                        <div class="detail-cell">
                            <div class="detail-label">Payment Cycle</div>
                            <div class="detail-val">{plan_txt}</div>
                        </div>
                    </div>
                </div>

                <div class="section-box">
                    <div class="section-title">Personal & Medical Details</div>
                    <div class="detail-grid">
                        <div class="detail-cell">
                            <div class="detail-label">Date of Birth</div>
                            <div class="detail-val">{_fmt_indian_date(student.get('dob'))}</div>
                        </div>
                        <div class="detail-cell">
                            <div class="detail-label">Age</div>
                            <div class="detail-val">{f'{live_age} yrs' if live_age is not None else '-'}</div>
                        </div>
                        <div class="detail-cell">
                            <div class="detail-label">Blood Group</div>
                            <div class="detail-val">{_esc(student.get('blood_group'))}</div>
                        </div>
                        <div class="detail-cell">
                            <div class="detail-label">Address</div>
                            <div class="detail-val">{_esc(student.get('address'))}</div>
                        </div>
                    </div>
                </div>

                <div class="section-box">
                    <div class="section-title">Official / Govt Records</div>
                    <div class="detail-grid">
                        <div class="detail-cell">
                            <div class="detail-label">APAAR ID No.</div>
                            <div class="detail-val">{_esc(student.get('apaar_id'))}</div>
                        </div>
                        <div class="detail-cell">
                            <div class="detail-label">Aadhaar No.</div>
                            <div class="detail-val">{_esc(student.get('aadhaar_no'))}</div>
                        </div>
                        <div class="detail-cell">
                            <div class="detail-label">Caste</div>
                            <div class="detail-val">{_esc(student.get('caste'))}</div>
                        </div>
                    </div>
                </div>
            </div>
            """
        )


# =========================================================
# TAB 2: STUDY MATERIAL CHECKLIST (7 BOOKS + 1 ASSIGNMENT = 8)
# =========================================================
with tab2:
    student = select_student_ui(db, "t2", show_showcase=True)
    if student:
        mat_info = db.get_study_material_summary(student)
        current_items = mat_info["items"]
        total_items = mat_info["total_count"]
        sid = student["id"]

        if mat_info["is_complete"]:
            st.success(f"✅ Poora Study Material Complete Hai ({mat_info['done_count']}/{total_items}) — Tab 1 mein GREEN dikh raha hai.")
        else:
            st.error(f"❌ Study Material Adhoora Hai ({mat_info['done_count']}/{total_items}) — Tab 1 mein RED dikh raha hai.")

        q1, q2 = st.columns(2)
        if q1.button(f"✅ Mark All {total_items} Given", type="primary", use_container_width=True, key=f"mat_all_{sid}"):
            all_true = {k: True for k in ALL_MATERIAL_ITEMS}
            db.update_study_material(sid, all_true)
            for k in ALL_MATERIAL_ITEMS:
                st.session_state.pop(f"chk_mat_{sid}_{k}", None)
            st.session_state["flash_msg"] = f"{student['name']} ka poora Study Material ({total_items}/{total_items}) Complete mark ho gaya!"
            st.rerun()

        if q2.button("🔄 Clear All", use_container_width=True, key=f"mat_none_{sid}"):
            all_false = {k: False for k in ALL_MATERIAL_ITEMS}
            db.update_study_material(sid, all_false)
            for k in ALL_MATERIAL_ITEMS:
                st.session_state.pop(f"chk_mat_{sid}_{k}", None)
            st.session_state["flash_msg"] = f"{student['name']} ka Study Material reset ho gaya."
            st.rerun()

        updated_map = {}

        with st.container(border=True):
            st.markdown("#### 📚 Section 1: Books (7 Items)")
            b_col1, b_col2 = st.columns(2)
            for idx, (k, label) in enumerate(MATERIAL_BOOKS.items()):
                target_col = b_col1 if idx % 2 == 0 else b_col2
                updated_map[k] = target_col.checkbox(
                    label,
                    value=current_items[k],
                    key=f"chk_mat_{sid}_{k}",
                )

        with st.container(border=True):
            st.markdown("#### 📝 Section 2: Assignment")
            for k, label in MATERIAL_ASSIGNMENTS.items():
                updated_map[k] = st.checkbox(
                    label,
                    value=current_items[k],
                    key=f"chk_mat_{sid}_{k}",
                )

        if st.button("💾 Save Study Material Status", type="primary", use_container_width=True, key=f"save_mat_{sid}"):
            db.update_study_material(sid, updated_map)
            done_now = sum(1 for v in updated_map.values() if v)
            st.session_state["flash_msg"] = (
                f"{student['name']} ka Study Material save ho gaya ({done_now}/{total_items})!"
            )
            st.rerun()


# =========================================================
# TAB 3: FEES, PINK RECEIPT PDF & YELLOW BILL BOOK PDF
# =========================================================
with tab3:
    student = select_student_ui(db, "t3", show_showcase=True)
    if student:
        sid = student["id"]
        payments = db.get_student_payments(sid)
        fee_summary = db.get_student_till_due_summary(student, payments, session_year)
        ledger = fee_summary["ledger"]

        with st.container(border=True):
            fm1, fm2, fm3 = st.columns(3)
            fm1.metric("Bill Book No.", student.get("bill_book_no") or "-", f"Plan: {student['payment_plan']}")
            fm2.metric("Till Due (Ab tak ka)", f"₹{fee_summary['till_due']}", fee_summary["status"])
            fm3.metric("Total Paid (Session)", f"₹{fee_summary['total_collected']}", f"Billed: ₹{fee_summary['total_billed']}")

        ledger_map = {r["month_code"]: r for r in ledger}
        pending_months = [r["month_code"] for r in ledger if r["status"] in ("Pending", "Partial")]
        default_pay_months = pending_months if pending_months else [curr_month]
        w_ver = f"{sid}_{len(payments)}_{fee_summary['till_due']}"

        with st.container(border=True):
            st.markdown("#### 💰 Fees Jama Karein (Auto-Updates Bill Book & Receipt)")

            auto_clear_pending = st.checkbox(
                "Purane pending mahine automatic clear karein (Sabse purane mahine se pehle katega)",
                value=True,
                key=f"t3_auto_{w_ver}",
            )

            pay_months = st.multiselect(
                "Kin Mahino Ki Fees Jama Ho Rahi Hai? (Pending mahine khud selected hain):",
                options=academic_months,
                default=default_pay_months,
                format_func=db.format_month_label,
                key=f"t3_months_{w_ver}",
            )

            r1, r2, r3 = st.columns(3)
            manual_sl_no = r1.text_input(
                "Receipt Sl. No. *",
                placeholder="e.g. 5002",
                key=f"t3_sl_{w_ver}",
            )
            pay_date = r2.date_input(
                "Payment Date",
                value=date.today(),
                key=f"t3_dt_{w_ver}",
            )
            pay_mode = r3.selectbox(
                "Mode",
                options=PAYMENT_MODES,
                key=f"t3_mode_{w_ver}",
            )

            # Exact remaining tuition due (partial months ka sirf baki balance jodega)
            default_tuit_total = 0
            for m in pay_months:
                row_m = ledger_map.get(m)
                if row_m and row_m["status"] in ("Pending", "Partial"):
                    default_tuit_total += int(row_m["balance"])
                elif not row_m or row_m["status"] == "Upcoming":
                    default_tuit_total += int(student["monthly_tuition_fee"])

            tuit_total = st.number_input(
                f"Tuition Fee — Total ({len(pay_months)} mahine ka ₹) [Har mahine mein khud bat jayega]",
                min_value=0,
                value=default_tuit_total,
                step=100,
                key=f"t3_tuit_{w_ver}_{len(pay_months)}_{default_tuit_total}",
            )

            e1, e2, e3 = st.columns(3)
            adm_fee = e1.number_input("Admission Fee (One-time ₹)", min_value=0, value=0, step=50, key=f"t3_adm_{w_ver}")
            misc_fee = e2.number_input("Miscellaneous (One-time ₹)", min_value=0, value=0, step=50, key=f"t3_misc_{w_ver}")
            mat_fee = e3.number_input("Material Charge (Yearly ₹)", min_value=0, value=0, step=100, key=f"t3_mat_{w_ver}")

            a1, a2 = st.columns(2)
            manual_arrears = a1.number_input(
                "Arrears if any (Manual Purana Due ₹)",
                min_value=0,
                value=0,
                step=50,
                key=f"t3_arr_{w_ver}",
            )
            disc_amt = a2.number_input("Discount (₹)", min_value=0, value=0, step=50, key=f"t3_disc_{w_ver}")

            calc_total = max(0, tuit_total + adm_fee + misc_fee + mat_fee + manual_arrears - disc_amt)

            p1, p2 = st.columns([1, 2])
            amount_collected = p1.number_input(
                "Amount Collected (Parent Ne Diya ₹) *",
                min_value=0,
                value=calc_total,
                step=50,
                key=f"t3_coll_{w_ver}_{calc_total}",
            )
            fee_remarks = p2.text_input("Remarks (Optional)", placeholder="e.g. Pending Clear / Instalment", key=f"t3_rem_{w_ver}")

            rem_bal = max(0, calc_total - amount_collected)
            st.info(
                f"🧾 **Billed:** `₹{calc_total}` | **Received:** `₹{amount_collected}` | **Baki:** `₹{rem_bal}`"
            )

            if st.button("💾 Save Payment & Update Bill Book", type="primary", use_container_width=True, key=f"t3_save_{w_ver}"):
                try:
                    saved_rows = db.record_fee_payment(
                        student_id=sid,
                        receipt_no=manual_sl_no,
                        months=pay_months,
                        tuition_fee_total=tuit_total,
                        admission_fee=adm_fee,
                        misc_fee=misc_fee,
                        material_fee=mat_fee,
                        arrears_fee=manual_arrears,
                        discount=disc_amt,
                        amount_collected=amount_collected,
                        auto_clear_pending=auto_clear_pending,
                        payment_mode=pay_mode,
                        paid_date=pay_date.isoformat(),
                        remarks=fee_remarks,
                    )
                    st.session_state["last_receipt_no"] = manual_sl_no.strip()
                    cleared_m = ", ".join(db.format_month_label(r["month_code"]) for r in saved_rows)
                    st.session_state["flash_msg"] = (
                        f"Payment save ho gayi! Receipt #{manual_sl_no.strip()} | "
                        f"Received ₹{amount_collected} | Updated Months: {cleared_m}"
                    )
                    st.rerun()
                except Exception as e:
                    st.error(f"Payment save nahi hui: {e}")

        # --- INSTANT PDF DOWNLOADS ---
        with st.container(border=True):
            st.markdown("#### 📥 Instant PDF Downloads")
            pdf_col1, pdf_col2 = st.columns(2)

            bill_book_bytes = generate_bill_book_pdf(
                student,
                ledger,
                session_year,
                till_due=fee_summary["till_due"],
            )
            bb_filename = f"BillBook_{student.get('bill_book_no') or sid}_{student['name'].replace(' ', '_')}.pdf"
            pdf_col1.download_button(
                label="📒 Download Yellow Bill Book PDF",
                data=bill_book_bytes,
                file_name=bb_filename,
                mime="application/pdf",
                type="primary",
                use_container_width=True,
                key=f"dl_bb_{sid}",
            )

            unique_receipts = list(dict.fromkeys(str(p["receipt_no"]) for p in reversed(payments)))
            if unique_receipts:
                last_rec = st.session_state.get("last_receipt_no")
                rec_idx = unique_receipts.index(last_rec) if last_rec in unique_receipts else 0
                chosen_rec = pdf_col2.selectbox(
                    "Receipt Sl. No. Chunein:",
                    options=unique_receipts,
                    index=rec_idx,
                    key=f"sel_rec_{sid}",
                )
                rec_summary = db.get_receipt_summary(chosen_rec, student, payments)
                if rec_summary:
                    rec_bytes = generate_receipt_pdf(rec_summary)
                    pdf_col2.download_button(
                        label=f"🧾 Download Pink Receipt (#{chosen_rec})",
                        data=rec_bytes,
                        file_name=f"Receipt_{chosen_rec}_{student['name'].replace(' ', '_')}.pdf",
                        mime="application/pdf",
                        use_container_width=True,
                        key=f"dl_rec_{sid}_{chosen_rec}",
                    )
            else:
                pdf_col2.info("Abhi tak koi receipt save nahi hui hai.")

        with st.expander(f"📊 Live Bill Book Table Dekhein ({session_year}-{str(session_year + 1)[-2:]})"):
            bb_df = pd.DataFrame(ledger)[
                [
                    "month_name",
                    "admission_charge",
                    "misc_charge",
                    "tuition_fee",
                    "material_charge",
                    "arrears",
                    "total_due",
                    "amount_collected",
                    "balance",
                    "receipt_info",
                    "status",
                ]
            ]
            bb_df.columns = [
                "Month",
                "Adm",
                "Misc",
                "Tuition",
                "Material",
                "Arrears",
                "Total Due",
                "Paid",
                "Balance",
                "Receipt",
                "Status",
            ]
            st.dataframe(bb_df, use_container_width=True, hide_index=True)

        if unique_receipts:
            with st.expander("🗑️ Galat Fee Receipt Hatayein (Undo)"):
                del_rec = st.selectbox(
                    "Kaunsi Receipt Delete Karni Hai?",
                    options=unique_receipts,
                    key=f"del_sel_{sid}",
                )
                confirm_del = st.checkbox(
                    f"Haan, Receipt #{del_rec} ko delete karna hai",
                    key=f"del_chk_{sid}",
                )
                if st.button("🗑️ Delete Receipt", disabled=not confirm_del, key=f"del_btn_{sid}"):
                    db.delete_receipt(del_rec)
                    st.session_state["flash_msg"] = f"Receipt #{del_rec} delete ho gayi."
                    st.rerun()


# =========================================================
# TAB 4: WEEKLY TOP 10 & PROGRESS
# =========================================================
with tab4:
    render_results_tab(db, test_type="Weekly", key_prefix="t4")


# =========================================================
# TAB 5: MONTHLY TOP 10 & PROGRESS
# =========================================================
with tab5:
    render_results_tab(db, test_type="Monthly", key_prefix="t5")


# =========================================================
# TAB 6: NEW ADMISSION (+ EDIT / MARK INACTIVE)
# =========================================================
with tab6:
    st.subheader("📝 Student Admission & Management")

    t6_mode = st.radio(
        "Action Chunein:",
        options=["➕ Naya Student Admission", "✏️ Existing Student Edit / Inactive"],
        horizontal=True,
        key="t6_mode",
    )

    st.divider()

    if t6_mode.startswith("➕"):
        suggested_bb = db.get_next_bill_book_no()

        with st.form("new_admission_form", clear_on_submit=True):
            st.markdown("##### 1. School & Bill Book Identity")
            a1, a2, a3 = st.columns(3)
            name = a1.text_input("Student Full Name *")
            class_name = a2.selectbox("Class *", options=CLASS_LIST)
            roll_no = a3.number_input("Roll No. *", min_value=1, value=1, step=1)

            b1, b2, b3 = st.columns(3)
            bill_book_no = b1.text_input("Bill Book No.", value=suggested_bb)
            admission_no = b2.text_input("Admission No.", placeholder="e.g. ADM-2026-05")
            admission_date = b3.date_input("Date of Admission", value=date.today())

            st.markdown("##### 2. Parents & Contact")
            p1, p2 = st.columns(2)
            father_name = p1.text_input("Father's Name *")
            mother_name = p2.text_input("Mother's Name")

            c1, c2 = st.columns(2)
            phone_call = c1.text_input("Phone (Call) No. (10 digits) *")
            phone_whatsapp = c2.text_input("WhatsApp No. (Khali = same as Call)")
            address = st.text_input("Address", placeholder="Village / Mohalla, Bihar Sharif")

            st.markdown("##### 3. Personal & Official Records")
            d1, d2, d3 = st.columns(3)
            dob = d1.date_input(
                "D.O.B (Age khud calculate hogi)",
                value=None,
                min_value=date(1995, 1, 1),
                max_value=date.today(),
            )
            blood_group = d2.selectbox("Blood Group", options=BLOOD_GROUPS)
            caste = d3.text_input("Caste", placeholder="General / OBC / SC / ST")

            g1, g2 = st.columns(2)
            aadhaar_no = g1.text_input("Aadhaar No. (12 digits)")
            apaar_id = g2.text_input("APAAR ID No.")

            st.markdown("##### 4. Fee Plan & School Vehicle")
            f1, f2 = st.columns(2)
            payment_plan = f1.selectbox("Payment Cycle", options=PAYMENT_PLANS)
            monthly_tuition = f2.number_input("Monthly Tuition Fee (₹) *", min_value=0, value=1000, step=50)

            v1, v2, v3 = st.columns(3)
            uses_vehicle = v1.checkbox("School Vehicle Use Karta Hai?")
            monthly_vehicle = v2.number_input("Monthly Vehicle Fee (₹)", min_value=0, value=0, step=50)
            vehicle_start = v3.selectbox("Vehicle Start Month", options=academic_months, index=default_m_idx)

            st.markdown("##### 5. Bill Book Extra (Optional)")
            r1, r2, r3 = st.columns(3)
            ref_super = r1.text_input("Ref. Super")
            ref_infra = r2.text_input("Ref. Infra")
            remarks = r3.text_input("Remarks")

            submitted = st.form_submit_button("✅ Save New Admission", type="primary", use_container_width=True)
            if submitted:
                try:
                    created = db.add_student(
                        name=name,
                        class_name=class_name,
                        roll_no=roll_no,
                        father_name=father_name,
                        mother_name=mother_name,
                        phone_call=phone_call,
                        phone_whatsapp=phone_whatsapp,
                        address=address,
                        dob=dob.isoformat() if dob else None,
                        blood_group=blood_group,
                        caste=caste,
                        aadhaar_no=aadhaar_no,
                        apaar_id=apaar_id,
                        bill_book_no=bill_book_no,
                        admission_no=admission_no,
                        admission_date=admission_date.isoformat(),
                        payment_plan=payment_plan,
                        monthly_tuition_fee=monthly_tuition,
                        uses_vehicle=uses_vehicle,
                        monthly_vehicle_fee=monthly_vehicle,
                        vehicle_start_month=vehicle_start if uses_vehicle else None,
                        ref_super=ref_super,
                        ref_infra=ref_infra,
                        remarks=remarks,
                    )
                    st.session_state["flash_msg"] = (
                        f"New Admission Save Ho Gaya! {created['name']} ({created['class_name']}, "
                        f"Roll {created['roll_no']}, Bill Book #{created.get('bill_book_no') or '-'})"
                    )
                    st.rerun()
                except Exception as e:
                    st.error(f"Admission save nahi hua: {e}")

    else:
        student = select_student_ui(db, "t6_edit", show_showcase=True)
        if student:
            sid = student["id"]
            with st.form(f"edit_form_{sid}"):
                e1, e2, e3 = st.columns(3)
                ed_name = e1.text_input("Student Full Name *", value=student["name"])
                ed_cls_idx = CLASS_LIST.index(student["class_name"]) if student["class_name"] in CLASS_LIST else 0
                ed_class = e2.selectbox("Class *", options=CLASS_LIST, index=ed_cls_idx)
                ed_roll = e3.number_input("Roll No. *", min_value=1, value=int(student["roll_no"]), step=1)

                b1, b2, b3 = st.columns(3)
                ed_bb = b1.text_input("Bill Book No.", value=student.get("bill_book_no") or "")
                ed_adm_no = b2.text_input("Admission No.", value=student.get("admission_no") or "")
                ed_adm_dt = b3.date_input(
                    "Date of Admission",
                    value=_parse_iso_date(student.get("admission_date")) or date.today(),
                )

                p1, p2 = st.columns(2)
                ed_father = p1.text_input("Father's Name *", value=student["father_name"])
                ed_mother = p2.text_input("Mother's Name", value=student.get("mother_name") or "")

                c1, c2 = st.columns(2)
                ed_call = c1.text_input("Phone (Call) *", value=student["phone_call"])
                ed_wa = c2.text_input("WhatsApp No.", value=student.get("phone_whatsapp") or "")
                ed_addr = st.text_input("Address", value=student.get("address") or "")

                d1, d2, d3 = st.columns(3)
                ed_dob = d1.date_input(
                    "D.O.B",
                    value=_parse_iso_date(student.get("dob")),
                    min_value=date(1995, 1, 1),
                    max_value=date.today(),
                )
                bg_val = student.get("blood_group") or ""
                bg_idx = BLOOD_GROUPS.index(bg_val) if bg_val in BLOOD_GROUPS else 0
                ed_bg = d2.selectbox("Blood Group", options=BLOOD_GROUPS, index=bg_idx)
                ed_caste = d3.text_input("Caste", value=student.get("caste") or "")

                g1, g2 = st.columns(2)
                ed_aadhaar = g1.text_input("Aadhaar No.", value=student.get("aadhaar_no") or "")
                ed_apaar = g2.text_input("APAAR ID", value=student.get("apaar_id") or "")

                f1, f2 = st.columns(2)
                plan_idx = PAYMENT_PLANS.index(student["payment_plan"]) if student["payment_plan"] in PAYMENT_PLANS else 0
                ed_plan = f1.selectbox("Payment Cycle", options=PAYMENT_PLANS, index=plan_idx)
                ed_tuition = f2.number_input("Monthly Tuition (₹)", min_value=0, value=int(student["monthly_tuition_fee"]), step=50)

                v1, v2, v3 = st.columns(3)
                ed_uses_v = v1.checkbox("School Vehicle?", value=bool(student["uses_vehicle"]))
                ed_v_fee = v2.number_input("Monthly Vehicle Fee (₹)", min_value=0, value=int(student["monthly_vehicle_fee"]), step=50)
                curr_v_start = student.get("vehicle_start_month")
                vs_idx = academic_months.index(curr_v_start) if curr_v_start in academic_months else default_m_idx
                ed_v_start = v3.selectbox("Vehicle Start Month", options=academic_months, index=vs_idx)

                r1, r2, r3 = st.columns(3)
                ed_ref_s = r1.text_input("Ref. Super", value=student.get("ref_super") or "")
                ed_ref_i = r2.text_input("Ref. Infra", value=student.get("ref_infra") or "")
                ed_rem = r3.text_input("Remarks", value=student.get("remarks") or "")

                if st.form_submit_button("💾 Save Updated Details", type="primary", use_container_width=True):
                    try:
                        db.update_student(
                            student_id=sid,
                            name=ed_name,
                            class_name=ed_class,
                            roll_no=ed_roll,
                            father_name=ed_father,
                            mother_name=ed_mother,
                            phone_call=ed_call,
                            phone_whatsapp=ed_wa,
                            address=ed_addr,
                            dob=ed_dob.isoformat() if ed_dob else None,
                            blood_group=ed_bg,
                            caste=ed_caste,
                            aadhaar_no=ed_aadhaar,
                            apaar_id=ed_apaar,
                            bill_book_no=ed_bb,
                            admission_no=ed_adm_no,
                            admission_date=ed_adm_dt.isoformat(),
                            payment_plan=ed_plan,
                            monthly_tuition_fee=ed_tuition,
                            uses_vehicle=ed_uses_v,
                            monthly_vehicle_fee=ed_v_fee,
                            vehicle_start_month=ed_v_start if ed_uses_v else None,
                            ref_super=ed_ref_s,
                            ref_infra=ed_ref_i,
                            remarks=ed_rem,
                        )
                        st.session_state["flash_msg"] = f"{ed_name} ki details update ho gayi!"
                        st.rerun()
                    except Exception as e:
                        st.error(f"Update fail hua: {e}")

            with st.expander("🚫 Student Left School (Mark Inactive)"):
                st.caption("Student ko Inactive mark karne se uska naam active list se hat jayega, lekin purani fees aur test records safe rahenge.")
                chk_inactive = st.checkbox(f"Confirm: {student['name']} ko Inactive mark karna hai", key=f"t6_inact_chk_{sid}")
                if st.button("🚫 Mark Inactive", disabled=not chk_inactive, key=f"t6_inact_btn_{sid}"):
                    db.deactivate_student(sid)
                    st.session_state["flash_msg"] = f"{student['name']} ko Inactive mark kar diya gaya."
                    st.rerun()