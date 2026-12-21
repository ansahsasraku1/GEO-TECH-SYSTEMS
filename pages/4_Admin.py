import io
import re

import pandas as pd
import streamlit as st
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

import admin_panels
import config
from reminders import normalize_gh_phone
from utils import super_admin, activity, auth, storage, ui

me = auth.require_role(config.ROLE_ADMIN)

USERNAME_RE = re.compile(r"^[a-z0-9._-]{3,30}$")
TABLE_TITLES = {
    "users": "Users",
    "customers": "Customers",
    "instruments": "Instruments",
    "jobs": "Jobs",
    "status_log": "Status Log",
    "expected_visits": "Expected Visits",
    "attendance": "Attendance",
    "overtime": "Overtime",
    "overtime_staff": "Overtime Staff",
    "attendance_corrections": "Attendance Corrections",
    "activity_log": "Activity Log",
    "messages": "Staff Messages",
    "message_reads": "Message Reads",
}
EXCEL_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# ---------- helpers ----------
def counter(name: str) -> int:
    """Each successful save bumps this, which gives the next form fresh fields."""
    return st.session_state.get(name, 0)


def bump(name: str) -> None:
    st.session_state[name] = st.session_state.get(name, 0) + 1


def active_admin_count(df: pd.DataFrame, exclude_id: str = "") -> int:
    admins = df[(df["role"] == config.ROLE_ADMIN) & (df["active"].str.lower() == "yes")]
    return int((admins["user_id"] != exclude_id).sum())


def build_excel(tables: list) -> bytes:
    buf = io.BytesIO()
    fill = PatternFill("solid", fgColor=config.PRIMARY_COLOR.lstrip("#"))
    font = Font(bold=True, color="FFFFFF")
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for t in tables:
            df = storage.read_table(t)
            if t == "users":
                df = df.drop(columns=["pin"])           # PINs are never exported
            sheet = TABLE_TITLES.get(t, t)[:31]
            df.to_excel(writer, sheet_name=sheet, index=False)
            ws = writer.sheets[sheet]
            ws.freeze_panes = "A2"
            for i, col in enumerate(df.columns, start=1):
                longest = max([len(str(col))] + [len(str(v)) for v in df[col].tolist()])
                ws.column_dimensions[get_column_letter(i)].width = min(longest + 2, 50)
            for cell in ws[1]:
                cell.fill = fill
                cell.font = font
    return buf.getvalue()


# ---------- load ----------
try:
    users = storage.read_table("users")
except storage.StorageError as e:
    st.error(str(e))
    st.stop()

st.title("Admin")
ui.show_flash()

_pending = admin_panels.pending_count()
(tab_users, tab_hours, tab_ot, tab_att, tab_corr, tab_log, tab_data, tab_export) = st.tabs([
    ":material/group: Users",
    ":material/schedule: Working hours",
    ":material/more_time: Overtime",
    ":material/fact_check: Attendance report",
    f":material/edit_note: Corrections{f' ({_pending} pending)' if _pending else ''}",
    ":material/history: Activity log",
    ":material/table_view: View all data",
    ":material/download: Export to Excel",
])

with tab_hours:
    admin_panels.render_work_hours_settings(me)

with tab_ot:
    admin_panels.render_overtime_admin(me)

with tab_att:
    admin_panels.render_attendance_report(me, key="adm_attrep")

with tab_corr:
    admin_panels.render_correction_request(me)

with tab_log:
    admin_panels.render_activity_log(me)

# ======================= USERS =======================
with tab_users:
    st.subheader("Staff accounts")
    st.caption("Staff PINs are stored as salted hashes and cannot be viewed.")
    cols = ["user_id", "username", "full_name", "role", "department", "phone"]
    cols.extend(["active", "created_at"])
    st.dataframe(users[cols], hide_index=True)

    st.divider()
    left, right = st.columns(2)

    # ---------- create ----------
    with left:
        st.subheader("Create a user")
        k = counter("n_new_user")
        with st.form(f"new_user_{k}"):
            full_name = st.text_input("Full name *", key=f"nu_name_{k}")
            username = st.text_input("Username * (letters, numbers, . _ -)", key=f"nu_user_{k}")
            role = st.selectbox("Role *", config.ROLES, key=f"nu_role_{k}")
            department = st.selectbox(
                "Department *",
                ["Select a department", *config.DEPARTMENTS],
                key=f"nu_department_{k}",
            )
            phone = st.text_input(
                "Registered phone number * (Ghana)",
                placeholder="024 123 4567",
                key=f"nu_phone_{k}",
            )
            st.caption(f"The person is texted the app link, their username and the starting PIN "
                       f"{config.DEFAULT_PIN}. They choose their own PIN when they first log in.")
            create = st.form_submit_button("Create user", type="primary", icon=":material/person_add:")

        if create:
            full_name = full_name.strip()
            username = username.strip().lower()
            phone = normalize_gh_phone(phone)
            errors = []
            if not full_name:
                errors.append("Full name is required.")
            if not USERNAME_RE.match(username):
                errors.append("Username must be 3 to 30 characters: letters, numbers, . _ -")
            elif (users["username"].str.lower() == username).any():
                errors.append(f"The username '{username}' is already taken.")
            if department not in config.DEPARTMENTS:
                errors.append("Select a department.")
            if not phone:
                errors.append("Enter a valid Ghanaian phone number for SMS verification.")
            if errors:
                for msg in errors:
                    st.error(msg)
            else:
                try:
                    saved = storage.append_row("users", {
                        "username": username, "full_name": full_name, "role": role,
                        "department": department, "phone": phone,
                        "pin": storage.pin_for_storage(config.DEFAULT_PIN), "active": "Yes",
                        "pin_must_change": "Yes",
                    })
                    bump("n_new_user")
                    sent, detail = auth.send_account_sms(phone, full_name, username)
                    created = (f"User {saved['full_name']} ({saved['username']}) created as "
                               f"{saved['role']} in {saved['department']}.")
                    if sent:
                        ui.flash(f"{created} Their login details were texted to {phone}.")
                    else:
                        ui.flash(f"{created} The text to {phone} did not go out ({detail}). Tell them: "
                                 f"username {username}, PIN {config.DEFAULT_PIN}, at {config.APP_URL}.",
                                 "warning")
                    st.rerun()
                except storage.StorageError as e:
                    st.error(str(e))

    # ---------- edit / deactivate ----------
    with right:
        st.subheader("Edit or deactivate a user")
        labels = {}
        for index, r in users.iterrows():
            tag = "" if r["active"].lower() == "yes" else " · INACTIVE"
            department = r["department"] or config.DEPARTMENT_UNASSIGNED
            labels[index] = (
                f"{r['full_name']} ({r['username']}) · {r['user_id']} · "
                f"{r['role']} · {department}{tag}"
            )
        row_index = st.selectbox(
            "Select user",
            list(labels),
            format_func=lambda index: labels[index],
            key="adm_edit_user",
        )
        row = users.loc[row_index]
        if super_admin.is_protected(row):
            with st.container(border=True):
                st.markdown(f"**{row['full_name']}** ({row['username']}) · {row['role']}")
                st.caption("This is the owner's super admin account. It can be seen here but not "
                           "changed by anyone in the app. It opens with a private quiz, never a PIN.")
        else:
            uid = row["user_id"]
            account_username = row["username"]
            is_me = uid == me["user_id"] and account_username == me["username"]
            e = counter("n_edit_user")

            with st.form(f"edit_user_{uid}_{e}"):
                name = st.text_input("Full name", value=row["full_name"], key=f"eu_name_{uid}_{e}")
                uname = st.text_input("Username", value=row["username"], key=f"eu_user_{uid}_{e}")
                role_index = config.ROLES.index(row["role"]) if row["role"] in config.ROLES else 0
                new_role = st.selectbox("Role", config.ROLES, index=role_index, key=f"eu_role_{uid}_{e}")
                department_options = [
                    config.DEPARTMENT_UNASSIGNED,
                    *config.DEPARTMENTS,
                ]
                saved_department = row["department"] or config.DEPARTMENT_UNASSIGNED
                department_index = (
                    department_options.index(saved_department)
                    if saved_department in department_options else 0
                )
                new_department = st.selectbox(
                    "Department",
                    department_options,
                    index=department_index,
                    key=f"eu_department_{uid}_{e}",
                )
                new_phone = st.text_input(
                    "Registered phone number (Ghana)",
                    value=row["phone"],
                    placeholder="024 123 4567",
                    key=f"eu_phone_{uid}_{e}",
                )
                reset_pin = st.checkbox(
                    f"Reset PIN to {config.DEFAULT_PIN} and text the login details",
                    key=f"eu_pin_{uid}_{e}",
                    help="For someone who forgot their PIN. They choose a new one when they log in.",
                )
                is_active = st.checkbox(
                    "Account active", value=row["active"].lower() == "yes", key=f"eu_active_{uid}_{e}"
                )
                save = st.form_submit_button("Save changes", type="primary", icon=":material/save:")
            if is_me:
                st.caption("This is your own account: you cannot deactivate it or remove your Administrator role.")

            if save:
                name = name.strip()
                uname = uname.strip().lower()
                raw_phone = new_phone.strip()
                normalized_phone = normalize_gh_phone(raw_phone) if raw_phone else ""
                errors = []
                if not name:
                    errors.append("Full name is required.")
                if not USERNAME_RE.match(uname):
                    errors.append("Username must be 3 to 30 characters: letters, numbers, . _ -")
                else:
                    clash = users[(users["username"].str.lower() == uname) & (users["user_id"] != uid)]
                    if not clash.empty:
                        errors.append(f"The username '{uname}' is already taken.")
                if raw_phone and not normalized_phone:
                    errors.append("Enter a valid Ghanaian phone number.")
                if is_me and (new_role != config.ROLE_ADMIN or not is_active):
                    errors.append("You cannot deactivate yourself or remove your own Administrator role.")
                remains_admin = new_role == config.ROLE_ADMIN and is_active
                if not remains_admin and active_admin_count(users, exclude_id=uid) == 0:
                    errors.append("There must always be at least one active Administrator.")

                if errors:
                    for msg in errors:
                        st.error(msg)
                else:
                    updates = {
                        "full_name": name, "username": uname, "role": new_role,
                        "department": (
                            "" if new_department == config.DEPARTMENT_UNASSIGNED
                            else new_department
                        ),
                        "active": "Yes" if is_active else "No",
                    }
                    if reset_pin:
                        updates["pin"] = storage.pin_for_storage(config.DEFAULT_PIN)
                        updates["pin_must_change"] = "Yes"
                    if normalized_phone:
                        updates["phone"] = normalized_phone
                    try:
                        if not storage.update_user_account(uid, account_username, updates):
                            raise storage.StorageError("The selected user account could not be found.")
                        if is_me:
                            st.session_state[auth.SESSION_KEY].update(
                                {"full_name": name, "username": uname}
                            )
                        bump("n_edit_user")
                        note = ""
                        if reset_pin:
                            sent, detail = auth.send_account_sms(normalized_phone or row["phone"], name,
                                                                 uname, reset=True)
                            note = (" The new login details were texted to them." if sent else
                                    f" The text did not go out ({detail}); tell them their PIN is "
                                    f"{config.DEFAULT_PIN}.")
                        ui.flash(f"Saved changes for {name}.{note}", "success" if not note or "texted" in note
                                 else "warning")
                        st.rerun()
                    except storage.StorageError as ex:
                        st.error(str(ex))

# ======================= VIEW ALL DATA =======================
with tab_data:
    table = st.selectbox(
        "Table", list(storage.TABLES), format_func=lambda t: TABLE_TITLES.get(t, t), key="adm_table"
    )
    try:
        df = storage.read_table(table)
    except storage.StorageError as e:
        st.error(str(e))
        st.stop()
    if table == "users":
        df = df.drop(columns=["pin"])
    q = st.text_input("Search in this table", key="adm_search")
    if q.strip() and not df.empty:
        needle = q.strip().lower()
        mask = df.apply(lambda col: col.astype(str).str.lower().str.contains(needle, regex=False)).any(axis=1)
        df = df[mask]
    st.caption(f"{len(df)} row(s)")
    if df.empty:
        st.info("Nothing to show.")
    else:
        st.dataframe(df, hide_index=True)

# ======================= EXPORT =======================
with tab_export:
    st.subheader("Export to Excel")
    st.write("Download your data as one Excel file with one sheet per table. PINs are never included.")
    chosen = st.multiselect(
        "Tables to include", list(storage.TABLES), default=list(storage.TABLES),
        format_func=lambda t: TABLE_TITLES.get(t, t), key="adm_export_tables",
    )
    if st.button("Prepare Excel file", type="primary", disabled=not chosen, icon=":material/table:"):
        try:
            slug = re.sub(r"[^A-Za-z0-9]+", "_", config.COMPANY_NAME).strip("_") or "company"
            st.session_state["adm_export"] = (
                build_excel(chosen),
                f"{slug}_data_{storage.today_str()}.xlsx",
                storage.now_str(),
            )
            activity.record("Reports & exports", "Exported data to Excel",
                            ", ".join(TABLE_TITLES.get(t, t) for t in chosen))
        except storage.StorageError as e:
            st.error(str(e))
    ready = st.session_state.get("adm_export")
    if ready:
        st.download_button("Download Excel file", data=ready[0], file_name=ready[1], mime=EXCEL_MIME,
                           type="primary", icon=":material/download:")
        st.caption(f"Prepared at {ready[2]}. Press 'Prepare Excel file' again to get the latest data.")