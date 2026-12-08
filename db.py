import os
from datetime import date, datetime
from dotenv import load_dotenv
from supabase import create_client, Client

load_dotenv()

# =========================================================
# FIXED CONSTANTS (School ke exact rules)
# =========================================================
CLASS_LIST = [
    "Military",
    "Senior - A (1st)",
    "Senior - A (2nd)",
    "Senior - B",
    "Senior - C",
    "Junior - A",
    "Junior - B",
    "Junior - C",
]

PAYMENT_PLANS = ["Monthly", "Quarterly", "Yearly"]
PAYMENT_MODES = ["Cash", "UPI", "Bank"]
BLOOD_GROUPS = ["", "A+", "A-", "B+", "B-", "O+", "O-", "AB+", "AB-"]

MATERIAL_BOOKS = {
    "math": "Math",
    "eng_book": "English (Main Book)",
    "eng_translation": "English (Translation Book)",
    "eng_grammar": "English (Grammar Book)",
    "hindi": "Hindi",
    "science": "Science",
    "sst": "SST",
}

MATERIAL_ASSIGNMENTS = {
    "assignment": "Assignment",
}

ALL_MATERIAL_ITEMS = {**MATERIAL_BOOKS, **MATERIAL_ASSIGNMENTS}

MONTH_NAMES = {
    1: "January",
    2: "February",
    3: "March",
    4: "April",
    5: "May",
    6: "June",
    7: "July",
    8: "August",
    9: "September",
    10: "October",
    11: "November",
    12: "December",
}


class SchoolDB:
    """Saare 6 tabs ka database, fee ledger aur test-result logic."""

    def __init__(self):
        url = self._get_config("SUPABASE_URL")
        key = self._get_config("SUPABASE_KEY")

        if not url or not key:
            raise ValueError("SUPABASE_URL ya SUPABASE_KEY .env ya Cloud Secrets mein nahi mili!")

        self.client: Client = create_client(url, key)

    @staticmethod
    def _get_config(key: str) -> str | None:
        val = os.getenv(key)
        if val:
            return val
        try:
            import streamlit as st
            return st.secrets[key]
        except Exception:
            return None

    # =========================================================
    # HELPER FUNCTIONS
    # =========================================================
    @staticmethod
    def clean_phone(phone: str | None, required: bool = True) -> str | None:
        if not phone or not str(phone).strip():
            if required:
                raise ValueError("Phone number khaali nahi ho sakta.")
            return None
        digits = "".join(ch for ch in str(phone) if ch.isdigit())
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        if len(digits) != 10:
            raise ValueError("Phone number exact 10 digits ka hona chahiye.")
        return digits

    @staticmethod
    def calculate_age(dob_str: str | None) -> int | None:
        """D.O.B (YYYY-MM-DD) se live current age calculate karta hai."""
        if not dob_str:
            return None
        try:
            dob = datetime.strptime(str(dob_str)[:10], "%Y-%m-%d").date()
            today = date.today()
            return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        except Exception:
            return None

    @staticmethod
    def get_academic_session_year(ref_date: date | None = None) -> int:
        d = ref_date or date.today()
        return d.year if d.month >= 4 else d.year - 1

    @staticmethod
    def get_academic_months(session_start_year: int | None = None) -> list[str]:
        """April se March tak 12 months (YYYY-MM) deta hai."""
        start_year = session_start_year or SchoolDB.get_academic_session_year()
        months = [f"{start_year}-{m:02d}" for m in range(4, 13)]
        months += [f"{start_year + 1}-{m:02d}" for m in range(1, 4)]
        return months

    @staticmethod
    def format_month_label(month_code: str) -> str:
        """'2026-04' ko 'April 2026' mein badalta hai."""
        try:
            y, m = month_code.split("-")
            return f"{MONTH_NAMES[int(m)]} {y}"
        except Exception:
            return month_code

    @staticmethod
    def get_study_material_summary(student: dict) -> dict:
        """Tab 1 aur Tab 2 ke liye 7-item study material ka live Green/Red status."""
        raw = student.get("study_material") or {}
        normalized = {k: bool(raw.get(k, False)) for k in ALL_MATERIAL_ITEMS}
        done_count = sum(1 for v in normalized.values() if v)
        total_count = len(ALL_MATERIAL_ITEMS)
        missing_labels = [label for k, label in ALL_MATERIAL_ITEMS.items() if not normalized[k]]

        return {
            "items": normalized,
            "done_count": done_count,
            "total_count": total_count,
            "is_complete": done_count == total_count,
            "missing_labels": missing_labels,
        }

    # =========================================================
    # TAB 1 & TAB 6: STUDENTS (Search, Admission, Edit, Inactive)
    # =========================================================
    def get_all_students(self, active_only: bool = True) -> list[dict]:
        query = self.client.table("students").select("*")
        if active_only:
            query = query.eq("is_active", True)
        return query.order("class_name").order("roll_no").execute().data

    def get_student_by_id(self, student_id: int) -> dict | None:
        rows = self.client.table("students").select("*").eq("id", student_id).execute().data
        return rows[0] if rows else None

    def filter_students(
        self,
        class_name: str = "All Classes",
        roll_no: str = "",
        name_query: str = "",
        active_only: bool = True,
    ) -> list[dict]:
        """Saare tabs ke common top filter bar (Class + Roll + Name) ke liye."""
        students = self.get_all_students(active_only=active_only)
        r_q = str(roll_no).strip()
        n_q = str(name_query).strip().lower()

        filtered = []
        for s in students:
            if class_name and class_name != "All Classes" and s["class_name"] != class_name:
                continue
            if r_q and str(s["roll_no"]) != r_q:
                continue
            if n_q:
                haystack = f"{s['name']} {s['father_name']} {s['phone_call']} {s.get('bill_book_no') or ''}".lower()
                if n_q not in haystack:
                    continue
            filtered.append(s)
        return filtered

    def get_next_bill_book_no(self) -> str:
        """Agla available numeric Bill Book No suggest karta hai."""
        rows = self.client.table("students").select("bill_book_no").execute().data
        nums = []
        for r in rows:
            val = str(r.get("bill_book_no") or "").strip()
            if val.isdigit():
                nums.append(int(val))
        return str(max(nums) + 1) if nums else "371"

    def _build_student_payload(
        self,
        name: str,
        class_name: str,
        roll_no: int,
        father_name: str,
        phone_call: str,
        mother_name: str = "",
        phone_whatsapp: str = "",
        address: str = "",
        dob: str | None = None,
        blood_group: str = "",
        caste: str = "",
        aadhaar_no: str = "",
        apaar_id: str = "",
        bill_book_no: str = "",
        admission_no: str = "",
        admission_date: str | None = None,
        payment_plan: str = "Monthly",
        monthly_tuition_fee: int = 0,
        uses_vehicle: bool = False,
        monthly_vehicle_fee: int = 0,
        vehicle_start_month: str | None = None,
        ref_super: str = "",
        ref_infra: str = "",
        remarks: str = "",
    ) -> dict:
        if not name.strip() or not father_name.strip():
            raise ValueError("Student Name aur Father Name bharna zaroori hai.")
        if class_name not in CLASS_LIST:
            raise ValueError("Valid Class select karein.")
        if int(roll_no) <= 0:
            raise ValueError("Roll No 0 se bada hona chahiye.")

        clean_call = self.clean_phone(phone_call, required=True)
        clean_wa = self.clean_phone(phone_whatsapp, required=False) or clean_call

        clean_aadhaar = "".join(ch for ch in str(aadhaar_no or "") if ch.isdigit())
        if clean_aadhaar and len(clean_aadhaar) != 12:
            raise ValueError("Aadhaar No agar bhara hai toh exact 12 digits ka hona chahiye.")

        final_v_fee = int(monthly_vehicle_fee) if uses_vehicle else 0
        final_v_start = (
            vehicle_start_month.strip()
            if (uses_vehicle and vehicle_start_month and vehicle_start_month.strip())
            else None
        )

        return {
            "bill_book_no": bill_book_no.strip() or None,
            "admission_no": admission_no.strip() or None,
            "admission_date": admission_date or date.today().isoformat(),
            "name": name.strip(),
            "class_name": class_name,
            "roll_no": int(roll_no),
            "father_name": father_name.strip(),
            "mother_name": mother_name.strip() or None,
            "phone_call": clean_call,
            "phone_whatsapp": clean_wa,
            "address": address.strip() or None,
            "dob": dob or None,
            "blood_group": blood_group.strip() or None,
            "caste": caste.strip() or None,
            "aadhaar_no": clean_aadhaar or None,
            "apaar_id": apaar_id.strip() or None,
            "payment_plan": payment_plan if payment_plan in PAYMENT_PLANS else "Monthly",
            "monthly_tuition_fee": int(monthly_tuition_fee),
            "uses_vehicle": bool(uses_vehicle),
            "monthly_vehicle_fee": final_v_fee,
            "vehicle_start_month": final_v_start,
            "ref_super": ref_super.strip() or None,
            "ref_infra": ref_infra.strip() or None,
            "remarks": remarks.strip() or None,
        }

    def add_student(self, **kwargs) -> dict:
        payload = self._build_student_payload(**kwargs)
        payload["study_material"] = {k: False for k in ALL_MATERIAL_ITEMS}
        try:
            res = self.client.table("students").insert(payload).execute()
            return res.data[0]
        except Exception as e:
            msg = str(e).lower()
            if "idx_active_class_roll" in msg:
                raise ValueError(
                    f"{payload['class_name']} mein Roll No {payload['roll_no']} pehle se kisi active student ko mila hua hai."
                )
            if "bill_book_no" in msg:
                raise ValueError(
                    f"Bill Book No '{payload['bill_book_no']}' pehle se kisi aur student ke naam pe registered hai."
                )
            raise

    def update_student(self, student_id: int, **kwargs) -> dict:
        payload = self._build_student_payload(**kwargs)
        try:
            res = self.client.table("students").update(payload).eq("id", student_id).execute()
            return res.data[0]
        except Exception as e:
            msg = str(e).lower()
            if "idx_active_class_roll" in msg:
                raise ValueError(
                    f"{payload['class_name']} mein Roll No {payload['roll_no']} pehle se kisi active student ko mila hua hai."
                )
            if "bill_book_no" in msg:
                raise ValueError(
                    f"Bill Book No '{payload['bill_book_no']}' pehle se kisi aur student ke naam pe registered hai."
                )
            raise

    def deactivate_student(self, student_id: int) -> None:
        self.client.table("students").update({"is_active": False}).eq("id", student_id).execute()

    # =========================================================
    # TAB 2: STUDY MATERIAL CHECKLIST
    # =========================================================
    def update_study_material(self, student_id: int, material_dict: dict) -> dict:
        normalized = {k: bool(material_dict.get(k, False)) for k in ALL_MATERIAL_ITEMS}
        payload = {
            "study_material": normalized,
            "material_updated_at": date.today().isoformat(),
        }
        res = self.client.table("students").update(payload).eq("id", student_id).execute()
        return res.data[0]

    # =========================================================
    # TAB 3: FEES, RECEIPTS & YELLOW BILL BOOK LEDGER
    # =========================================================
    # =========================================================
    # TAB 3: FEES, RECEIPTS & YELLOW BILL BOOK LEDGER
    # =========================================================
    def get_student_payments(self, student_id: int) -> list[dict]:
        return (
            self.client.table("fee_payments")
            .select("*")
            .eq("student_id", student_id)
            .order("month_code")
            .order("paid_date")
            .order("id")
            .execute()
            .data
        )

    def receipt_exists(self, receipt_no: str) -> bool:
        rows = (
            self.client.table("fee_payments")
            .select("id")
            .eq("receipt_no", receipt_no.strip())
            .limit(1)
            .execute()
            .data
        )
        return len(rows) > 0

    def record_fee_payment(
        self,
        student_id: int,
        receipt_no: str,
        months: list[str],
        tuition_fee_total: int = 0,
        admission_fee: int = 0,
        misc_fee: int = 0,
        material_fee: int = 0,
        arrears_fee: int = 0,
        discount: int = 0,
        amount_collected: int = 0,
        auto_clear_pending: bool = True,
        payment_mode: str = "Cash",
        paid_date: str | None = None,
        remarks: str = "",
    ) -> list[dict]:
        """
        FIFO Auto-Clear Payment Engine:
        - Agar purane mahine (jaise May-Nov) pending hain aur parent Dec mein
          lump-sum ya partial paisa deta hai, toh sabse purane pending mahine se
          shuru karke automatic sabhi mahino ko Paid/Partial mark karta hai.
        - Ek hi Receipt Sl. No. sabhi cleared mahino ke Bill Book rows pe chadh jata hai.
        """
        clean_rec = str(receipt_no).strip()
        if not clean_rec:
            raise ValueError("Receipt Sl. No. bharna zaroori hai.")
        if self.receipt_exists(clean_rec):
            raise ValueError(f"Receipt Sl. No. '{clean_rec}' pehle se database mein exist karta hai.")
        if int(amount_collected) <= 0:
            raise ValueError("Amount Collected (Parent ne kitna diya) ₹0 se bada hona chahiye.")

        student = self.get_student_by_id(student_id)
        if not student:
            raise ValueError("Student database mein nahi mila.")

        existing_payments = self.get_student_payments(student_id)

        if months:
            y_part, m_part = map(int, min(months).split("-"))
            session_year = y_part if m_part >= 4 else y_part - 1
        else:
            session_year = self.get_academic_session_year()

        ledger = self.build_student_bill_book(student, existing_payments, session_year)
        ledger_map = {r["month_code"]: r for r in ledger}

        pending_codes = (
            [r["month_code"] for r in ledger if r["status"] in ("Pending", "Partial")]
            if auto_clear_pending
            else []
        )

        # Purane pending mahine + user ke selected mahine (chronological order mein)
        target_months = sorted(set(pending_codes) | set(months or []))
        if not target_months:
            raise ValueError("Kam se kam 1 mahina select karna zaroori hai.")

        monthly_rate = int(student.get("monthly_tuition_fee", 0))
        fallback_tuit = int(tuition_fee_total) // len(target_months) if monthly_rate == 0 else 0
        final_date = paid_date or date.today().isoformat()
        remaining_cash = int(amount_collected)
        rows_to_insert = []
        extras_applied = False

        # Step 1: Purane pending se lekar selected mahino tak FIFO allocation
        for m in target_months:
            if remaining_cash <= 0:
                break

            row_info = ledger_map.get(m)
            if row_info and row_info["status"] in ("Pending", "Partial"):
                tuit_need = int(row_info["balance"])
            else:
                tuit_need = monthly_rate if monthly_rate > 0 else fallback_tuit

            adm = int(admission_fee) if not extras_applied else 0
            misc = int(misc_fee) if not extras_applied else 0
            mat = int(material_fee) if not extras_applied else 0
            arr = int(arrears_fee) if not extras_applied else 0
            disc = int(discount) if not extras_applied else 0

            month_need = max(0, adm + misc + mat + arr + tuit_need - disc)
            if month_need == 0 and (adm + misc + mat + arr) == 0:
                continue

            extras_applied = True
            alloc = min(remaining_cash, month_need) if month_need > 0 else remaining_cash
            remaining_cash -= alloc

            rows_to_insert.append(
                {
                    "receipt_no": clean_rec,
                    "student_id": int(student_id),
                    "month_code": m,
                    "admission_fee": adm,
                    "tuition_fee": tuit_need,
                    "misc_fee": misc,
                    "material_fee": mat,
                    "arrears_fee": arr,
                    "arrangement_fee": 0,
                    "vehicle_fee": 0,
                    "discount": disc,
                    "amount_collected": int(alloc),
                    "payment_mode": payment_mode if payment_mode in PAYMENT_MODES else "Cash",
                    "paid_date": final_date,
                    "remarks": remarks.strip() or None,
                }
            )

        # Step 2: Agar saare target mahine clear hone ke baad bhi advance paisa bacha ho
        if remaining_cash > 0 and auto_clear_pending and monthly_rate > 0:
            used_months = {r["month_code"] for r in rows_to_insert}
            for row_info in ledger:
                if remaining_cash <= 0:
                    break
                m = row_info["month_code"]
                if m in used_months or row_info["status"] != "Upcoming":
                    continue
                alloc = min(remaining_cash, monthly_rate)
                remaining_cash -= alloc
                rows_to_insert.append(
                    {
                        "receipt_no": clean_rec,
                        "student_id": int(student_id),
                        "month_code": m,
                        "admission_fee": 0,
                        "tuition_fee": monthly_rate,
                        "misc_fee": 0,
                        "material_fee": 0,
                        "arrears_fee": 0,
                        "arrangement_fee": 0,
                        "vehicle_fee": 0,
                        "discount": 0,
                        "amount_collected": int(alloc),
                        "payment_mode": payment_mode if payment_mode in PAYMENT_MODES else "Cash",
                        "paid_date": final_date,
                        "remarks": remarks.strip() or None,
                    }
                )

        # Step 3: Agar March ke baad bhi koi extra cash bacha ho toh last row mein adjust karo
        if remaining_cash > 0:
            if rows_to_insert:
                rows_to_insert[-1]["amount_collected"] += int(remaining_cash)
            else:
                first_m = target_months[0]
                rows_to_insert.append(
                    {
                        "receipt_no": clean_rec,
                        "student_id": int(student_id),
                        "month_code": first_m,
                        "admission_fee": int(admission_fee),
                        "tuition_fee": int(tuition_fee_total),
                        "misc_fee": int(misc_fee),
                        "material_fee": int(material_fee),
                        "arrears_fee": int(arrears_fee),
                        "arrangement_fee": 0,
                        "vehicle_fee": 0,
                        "discount": int(discount),
                        "amount_collected": int(remaining_cash),
                        "payment_mode": payment_mode if payment_mode in PAYMENT_MODES else "Cash",
                        "paid_date": final_date,
                        "remarks": remarks.strip() or None,
                    }
                )

        res = self.client.table("fee_payments").insert(rows_to_insert).execute()
        return res.data

    def get_receipt_summary(self, receipt_no: str, student: dict, payments: list[dict]) -> dict | None:
        """Pink Receipt PDF ke liye ek Sl. No. ki saari rows jod kar ready dict deta hai."""
        rows = [p for p in payments if str(p["receipt_no"]) == str(receipt_no)]
        if not rows:
            return None

        months = sorted(r["month_code"] for r in rows)
        if len(months) == 1:
            month_display = self.format_month_label(months[0])
        else:
            month_display = f"{self.format_month_label(months[0])} to {self.format_month_label(months[-1])}"

        adm = sum(int(r.get("admission_fee", 0)) for r in rows)
        tuit = sum(int(r.get("tuition_fee", 0)) for r in rows)
        misc = sum(int(r.get("misc_fee", 0)) for r in rows)
        mat = sum(int(r.get("material_fee", 0)) for r in rows)
        arr = sum(int(r.get("arrears_fee", 0)) for r in rows)
        disc = sum(int(r.get("discount", 0)) for r in rows)
        collected = sum(int(r.get("amount_collected", 0)) for r in rows)
        billed = max(0, adm + tuit + misc + mat + arr - disc)

        return {
            "receipt_no": str(receipt_no),
            "paid_date": rows[0]["paid_date"],
            "payment_mode": rows[0]["payment_mode"],
            "student_name": student["name"],
            "class_name": student["class_name"],
            "roll_no": student["roll_no"],
            "father_name": student["father_name"],
            "month_display": month_display,
            "months": months,
            "admission_fee": adm,
            "tuition_fee": tuit,
            "misc_fee": misc,
            "material_fee": mat,
            "arrears_fee": arr,
            "discount": disc,
            "billed_total": billed,
            "total": collected,
            "balance": max(0, billed - collected),
            "remarks": rows[0].get("remarks") or "",
        }

    def delete_receipt(self, receipt_no: str) -> None:
        clean_rec = str(receipt_no).strip()
        if not clean_rec:
            raise ValueError("Receipt number khaali nahi ho sakta.")
        self.client.table("fee_payments").delete().eq("receipt_no", clean_rec).execute()

    def build_student_bill_book(
        self,
        student: dict,
        payments: list[dict],
        session_start_year: int | None = None,
    ) -> list[dict]:
        """
        Yellow Bill Book (April to March) ka exact 11-column ledger banata hai:
        - Col 5 (Bus/Rickshaw Fare) blank rehta hai (Parent to Driver).
        - Col 6 mein Material Charge (Yearly) aata hai.
        - Col 7 (Arrears if any) sirf manual entry dikhata hai (koi auto-forward nahi).
        - Tuition Fee fixed monthly rate rehta hai (collected amount se due nahi badhta).
        """
        months = self.get_academic_months(session_start_year)
        adm_month = str(student.get("admission_date") or months[0])[:7]
        curr_month = date.today().strftime("%Y-%m")

        grouped: dict[str, list[dict]] = {}
        for p in payments:
            grouped.setdefault(p["month_code"], []).append(p)

        ledger = []

        for m in months:
            m_label = MONTH_NAMES[int(m.split("-")[1])]
            m_payments = grouped.get(m, [])
            has_pay = len(m_payments) > 0
            before_adm = m < adm_month
            future_unpaid = (m > curr_month) and (not has_pay)

            if (before_adm and not has_pay) or future_unpaid:
                ledger.append(
                    {
                        "month_code": m,
                        "month_name": m_label,
                        "admission_charge": 0,
                        "misc_charge": 0,
                        "tuition_fee": 0,
                        "vehicle_fare": 0,
                        "material_charge": 0,
                        "arrears": 0,
                        "discount": 0,
                        "total_due": 0,
                        "amount_collected": 0,
                        "balance": 0,
                        "receipt_info": "",
                        "status": "N/A" if before_adm else "Upcoming",
                    }
                )
                continue

            adm_charge = sum(int(p.get("admission_fee", 0)) for p in m_payments)
            misc_charge = sum(int(p.get("misc_fee", 0)) for p in m_payments)
            mat_charge = sum(int(p.get("material_fee", 0)) for p in m_payments)
            manual_arrears = sum(int(p.get("arrears_fee", 0)) for p in m_payments)
            disc_total = sum(int(p.get("discount", 0)) for p in m_payments)
            collected = sum(int(p.get("amount_collected", 0)) for p in m_payments)

            # Fixed monthly tuition rate hi due rahega
            tuition_due = int(student.get("monthly_tuition_fee", 0))

            total_due = max(
                0,
                adm_charge + misc_charge + mat_charge + tuition_due + manual_arrears - disc_total,
            )
            balance = max(0, total_due - collected)

            rec_parts = list(
                dict.fromkeys(f"#{p['receipt_no']} ({p['paid_date']})" for p in m_payments)
            )
            receipt_info = ", ".join(rec_parts)

            if balance == 0:
                status = "Paid"
            elif collected > 0:
                status = "Partial"
            else:
                status = "Pending"

            ledger.append(
                {
                    "month_code": m,
                    "month_name": m_label,
                    "admission_charge": adm_charge,
                    "misc_charge": misc_charge,
                    "tuition_fee": tuition_due,
                    "vehicle_fare": 0,
                    "material_charge": mat_charge,
                    "arrears": manual_arrears,
                    "discount": disc_total,
                    "total_due": total_due,
                    "amount_collected": collected,
                    "balance": balance,
                    "receipt_info": receipt_info,
                    "status": status,
                }
            )

        return ledger

    def get_student_till_due_summary(
        self,
        student: dict,
        payments: list[dict],
        session_start_year: int | None = None,
    ) -> dict:
        """
        Tab 1 aur Tab 3 ke liye 'Till Due (Ab tak ka)' exact net due calculate karta hai.
        Total Billed (active months) - Total Collected = Till Due.
        """
        ledger = self.build_student_bill_book(student, payments, session_start_year)
        active_rows = [r for r in ledger if r["status"] not in ("N/A", "Upcoming")]

        total_billed = sum(int(r["total_due"]) for r in active_rows)
        total_collected = sum(int(r["amount_collected"]) for r in active_rows)
        till_due = max(0, total_billed - total_collected)

        if till_due == 0:
            status = "Paid"
        elif total_collected > 0:
            status = "Partial"
        else:
            status = "Pending"

        return {
            "ledger": ledger,
            "total_billed": total_billed,
            "total_collected": total_collected,
            "till_due": till_due,
            "status": status,
        }

    # =========================================================
    # TAB 4 (WEEKLY) & TAB 5 (MONTHLY): TEST RESULTS
    # =========================================================
    def save_test_results(self, rows: list[dict]) -> int:
        """
        Preview verify hone ke baad poori class ke results save/update karta hai.
        Same (student_id, test_type, test_date) par duplicate banane ki jagah update karega.
        """
        if not rows:
            raise ValueError("Save karne ke liye koi matched student result nahi hai.")
        res = (
            self.client.table("test_results")
            .upsert(rows, on_conflict="student_id,test_type,test_date")
            .execute()
        )
        return len(res.data)

    def get_student_test_summary(self, student_id: int, test_type: str) -> dict:
        """Ek bache ka Weekly ya Monthly Top-10 count, Best Rank aur full history deta hai."""
        rows = (
            self.client.table("test_results")
            .select("*")
            .eq("student_id", student_id)
            .eq("test_type", test_type)
            .order("test_date", desc=True)
            .execute()
            .data
        )

        # Sirf present (total_marks > 0) tests mein Top-10 aur Best Rank gino
        scored = [r for r in rows if int(r.get("total_marks", 0)) > 0]
        top10_rows = [r for r in scored if int(r["rank_num"]) <= 10]

        best_row = min(scored, key=lambda r: int(r["rank_num"])) if scored else None

        return {
            "records": rows,
            "total_tests": len(rows),
            "top10_count": len(top10_rows),
            "best_rank_label": best_row["rank_label"] if best_row else "-",
            "best_rank_date": best_row["test_date"] if best_row else None,
            "latest_record": rows[0] if rows else None,
        }

    def get_uploaded_test_dates(self, class_name: str, test_type: str) -> list[str]:
        rows = (
            self.client.table("test_results")
            .select("test_date")
            .eq("class_name", class_name)
            .eq("test_type", test_type)
            .order("test_date", desc=True)
            .execute()
            .data
        )
        return list(dict.fromkeys(r["test_date"] for r in rows))