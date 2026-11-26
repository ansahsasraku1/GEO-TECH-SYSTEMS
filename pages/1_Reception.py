# Placeholder: Reception page
import re

import pandas as pd
import streamlit as st

import config
from reminders import render_due_overview, render_due_reminders_page, render_send_sms_page
from mailer import render_compose_email_page
from utils import auth, storage
from ui_components import render_tile_grid

user = auth.require_role(
    config.ROLE_RECEPTIONIST,
    config.ROLE_ADMIN,
    config.ROLE_NATIONAL_SERVICE,
)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------- Small helpers ----------
def norm_phone(p: str) -> str:
    return re.sub(r"[\s\-\(\)\+]", "", p or "")


def norm_serial(s: str) -> str:
    return re.sub(r"\s+", "", s or "").upper()


def flash(message: str, kind: str = "success") -> None:
    st.session_state["_flash"] = (kind, message)


def show_flash() -> None:
    item = st.session_state.pop("_flash", None)
    if item:
        getattr(st, item[0])(item[1])


def form_no(name: str) -> int:
    """Each successful save bumps this number, which gives the next form fresh empty fields."""
    return st.session_state.get(name, 0)


def bump(name: str) -> None:
    st.session_state[name] = st.session_state.get(name, 0) + 1


# ---------- Load data ----------
try:
    customers = storage.read_table("customers")
    instruments = storage.read_table("instruments")
    jobs = storage.read_table("jobs")
except storage.StorageError as e:
    st.error(str(e))
    st.stop()

if user["role"] == config.ROLE_NATIONAL_SERVICE:
    st.title("Reception — read only")
    st.caption("You can view operational records here, but cannot create or change them.")
    customer_tab, instrument_tab, jobs_tab, services_tab = st.tabs(
        ["Customers", "Instruments", "Recent jobs", "Due services"]
    )
    with customer_tab:
        st.subheader("Customers")
        if customers.empty:
            st.info("No customers yet.")
        else:
            st.dataframe(
                customers[["customer_id", "name", "phone", "email", "company"]],
                alt="Customer records and contact details",
                hide_index=True,
            )
    with instrument_tab:
        st.subheader("Registered instruments")
        if instruments.empty:
            st.info("No instruments yet.")
        else:
            instrument_view = instruments.merge(
                customers[["customer_id", "name", "phone", "company"]],
                on="customer_id",
                how="left",
            )
            st.dataframe(
                instrument_view[
                    [
                        "serial_number", "instrument_type", "name", "phone",
                        "company", "created_at",
                    ]
                ],
                alt="Registered instruments and their customer contacts",
                hide_index=True,
            )
    with jobs_tab:
        st.subheader("Recent jobs")
        if jobs.empty:
            st.info("No jobs logged yet.")
        else:
            customer_details = customers[
                ["customer_id", "name", "phone", "company"]
            ].rename(columns={"name": "customer"})
            recent = jobs.merge(customer_details, on="customer_id", how="left")
            recent = recent.sort_values("logged_at", ascending=False).head(100)
            st.dataframe(
                recent[
                    [
                        "job_id", "customer", "phone", "company", "serial_number",
                        "reason_type", "description", "status", "logged_at", "logged_by",
                    ]
                ],
                alt="Recent jobs with customer contacts and current status",
                hide_index=True,
            )
    with services_tab:
        render_due_overview()
    st.stop()

cust_labels = {}
for _, r in customers.iterrows():
    parts = [r["name"], r["phone"]]
    if r["company"]:
        parts.append(r["company"])
    cust_labels[r["customer_id"]] = " · ".join(parts)
cust_ids = list(cust_labels.keys())

# ---------- Page ----------
st.title("Reception")
show_flash()

active_section = render_tile_grid(
    [
        {
            "key": "customers",
            "label": "Customers",
            "description": "Register and review customer records.",
        },
        {
            "key": "instruments",
            "label": "Instruments",
            "description": "Register equipment for a customer.",
        },
        {
            "key": "visit",
            "label": "Log a Visit",
            "description": "Record an instrument service or repair visit.",
        },
        {
            "key": "reminders",
            "label": "Service Reminders",
            "description": "Send service reminders and SMS messages.",
        },
    ],
    state_key="reception_section",
    columns=4,
)

# ======================= CUSTOMERS =======================
if active_section == "customers":
    st.subheader("New customer")
    n = form_no("n_cust")
    with st.form(f"new_customer_{n}"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Full name *", key=f"cust_name_{n}")
        phone = c2.text_input("Phone *", key=f"cust_phone_{n}")
        email = c1.text_input("Email", key=f"cust_email_{n}")
        company = c2.text_input("Company", key=f"cust_company_{n}")
        save_customer = st.form_submit_button("Save customer", type="primary")

    if save_customer:
        name, phone, email, company = name.strip(), phone.strip(), email.strip(), company.strip()
        errors = []
        if not name:
            errors.append("Name is required.")
        if not phone:
            errors.append("Phone is required.")
        elif not (norm_phone(phone).isdigit() and len(norm_phone(phone)) >= 7):
            errors.append("Phone should contain digits only (you may use +, spaces or dashes).")
        else:
            same = customers[customers["phone"].map(norm_phone) == norm_phone(phone)]
            if not same.empty:
                errors.append(f"A customer with this phone already exists: {same.iloc[0]['name']}.")
        if email and not EMAIL_RE.match(email):
            errors.append("That email address does not look right.")

        if errors:
            for msg in errors:
                st.error(msg)
        else:
            try:
                saved = storage.append_row("customers", {
                    "name": name, "phone": phone, "email": email, "company": company,
                })
                bump("n_cust")
                flash(f"Customer {saved['name']} saved ({saved['customer_id']}).")
                st.rerun()
            except storage.StorageError as e:
                st.error(str(e))

    st.divider()
    st.subheader("All customers")
    if customers.empty:
        st.info("No customers yet.")
    else:
        q = st.text_input("Search (name, phone, company, email)", key="cust_search")
        view = customers
        if q.strip():
            needle = q.strip().lower()
            mask = view[["name", "phone", "email", "company"]].apply(
                lambda col: col.str.lower().str.contains(needle, regex=False)
            ).any(axis=1)
            view = view[mask]
        counts = instruments.groupby("customer_id").size()
        view = view.assign(instruments=view["customer_id"].map(counts).fillna(0).astype(int))
        st.dataframe(
            view[["customer_id", "name", "phone", "email", "company", "instruments"]],
            hide_index=True,
        )

        st.divider()
        st.subheader("Edit customer details")
        selected_customer_id = st.selectbox(
            "Customer to edit",
            cust_ids,
            format_func=lambda cid: cust_labels[cid],
            key="edit_customer_id",
        )
        selected_customer = customers[
            customers["customer_id"] == selected_customer_id
        ].iloc[0]
        edit_n = form_no("n_edit_customer")
        with st.form(f"edit_customer_{selected_customer_id}_{edit_n}"):
            edit_name = st.text_input(
                "Full name *",
                value=selected_customer["name"],
                key=f"edit_customer_name_{selected_customer_id}_{edit_n}",
            )
            edit_phone = st.text_input(
                "Phone *",
                value=selected_customer["phone"],
                key=f"edit_customer_phone_{selected_customer_id}_{edit_n}",
            )
            edit_email = st.text_input(
                "Email",
                value=selected_customer["email"],
                key=f"edit_customer_email_{selected_customer_id}_{edit_n}",
            )
            edit_company = st.text_input(
                "Company",
                value=selected_customer["company"],
                key=f"edit_customer_company_{selected_customer_id}_{edit_n}",
            )
            save_customer_changes = st.form_submit_button(
                "Save customer changes",
                type="primary",
            )

        if save_customer_changes:
            edit_name = edit_name.strip()
            edit_phone = edit_phone.strip()
            edit_email = edit_email.strip()
            edit_company = edit_company.strip()
            errors = []
            if not edit_name:
                errors.append("Name is required.")
            if not edit_phone:
                errors.append("Phone is required.")
            elif not (norm_phone(edit_phone).isdigit() and len(norm_phone(edit_phone)) >= 7):
                errors.append("Phone should contain digits only (you may use +, spaces or dashes).")
            else:
                same = customers[
                    (customers["phone"].map(norm_phone) == norm_phone(edit_phone))
                    & (customers["customer_id"] != selected_customer_id)
                ]
                if not same.empty:
                    errors.append(f"That phone number belongs to {same.iloc[0]['name']}.")
            if edit_email and not EMAIL_RE.match(edit_email):
                errors.append("That email address does not look right.")

            if errors:
                for msg in errors:
                    st.error(msg)
            else:
                try:
                    updated = storage.update_row(
                        "customers",
                        selected_customer_id,
                        {
                            "name": edit_name,
                            "phone": edit_phone,
                            "email": edit_email,
                            "company": edit_company,
                        },
                    )
                    if not updated:
                        st.error("That customer record no longer exists. Reload the page and try again.")
                    else:
                        bump("n_edit_customer")
                        flash(f"Customer details saved for {edit_name}.")
                        st.rerun()
                except storage.StorageError as e:
                    st.error(str(e))
# ======================= INSTRUMENTS =======================
if active_section == "instruments":
    st.subheader("Add an instrument to a customer")
    if not cust_ids:
        st.info("Create a customer first.")
    else:
        cid = st.selectbox(
            "Customer", cust_ids, index=None, placeholder="Select a customer",
            format_func=lambda c: cust_labels[c], key="inst_customer",
        )
        if cid:
            mine = instruments[instruments["customer_id"] == cid]
            if mine.empty:
                st.caption("This customer has no instruments yet.")
            else:
                st.dataframe(
                    mine[["serial_number", "instrument_type", "created_at"]], hide_index=True
                )

            n = form_no("n_inst")
            with st.form(f"new_instrument_{n}"):
                serial = st.text_input("Serial number *", key=f"inst_serial_{n}")
                itype = st.text_input(
                    "Instrument type * (e.g. Total Station, Auto Level, GPS)", key=f"inst_type_{n}"
                )
                save_instrument = st.form_submit_button("Add instrument", type="primary")

            if save_instrument:
                serial, itype = serial.strip(), itype.strip()
                errors = []
                if not serial:
                    errors.append("Serial number is required.")
                if not itype:
                    errors.append("Instrument type is required.")
                if serial:
                    dup = instruments[instruments["serial_number"].map(norm_serial) == norm_serial(serial)]
                    if not dup.empty:
                        owner = cust_labels.get(dup.iloc[0]["customer_id"], "another customer")
                        errors.append(f"Serial number {serial} is already registered to {owner}.")
                if errors:
                    for msg in errors:
                        st.error(msg)
                else:
                    try:
                        storage.append_row("instruments", {
                            "customer_id": cid, "serial_number": serial, "instrument_type": itype,
                        })
                        bump("n_inst")
                        flash(f"Instrument {serial} ({itype}) added.")
                        st.rerun()
                    except storage.StorageError as e:
                        st.error(str(e))

# ======================= LOG A VISIT =======================
if active_section == "visit":
    st.subheader("Log a visit")
    if not cust_ids:
        st.info("Create a customer and add an instrument first.")
    else:
        cid = st.selectbox(
            "Customer", cust_ids, index=None, placeholder="Select a customer",
            format_func=lambda c: cust_labels[c], key="visit_customer",
        )
        if cid:
            mine = instruments[instruments["customer_id"] == cid]
            if mine.empty:
                st.warning("This customer has no instruments yet. Add one in the Instruments tab first.")
            else:
                inst_labels = {
                    r["instrument_id"]: f"{r['serial_number']} · {r['instrument_type']}"
                    for _, r in mine.iterrows()
                }
                iid = st.selectbox(
                    "Instrument", list(inst_labels), format_func=lambda i: inst_labels[i],
                    key=f"visit_instrument_{cid}",
                )

                n = form_no("n_job")
                with st.form(f"new_job_{n}"):
                    reason = st.selectbox("Reason for visit", config.REASON_TYPES, key=f"job_reason_{n}")
                    desc = st.text_area(
                        "Description (required for Repair: describe what is broken)",
                        key=f"job_desc_{n}",
                    )
                    save_job = st.form_submit_button("Save job", type="primary")

                if save_job:
                    desc = desc.strip()
                    serial = mine.set_index("instrument_id").loc[iid, "serial_number"]
                    open_jobs = jobs[(jobs["instrument_id"] == iid) & (jobs["status"] != config.STATUS_FINISHED)]
                    if not open_jobs.empty:
                        st.error(
                            f"{serial} already has an open job ({open_jobs.iloc[0]['job_id']}, "
                            f"{open_jobs.iloc[0]['status']})."
                        )
                    elif reason == "Repair" and not desc:
                        st.error("Please describe what is broken.")
                    else:
                        try:
                            stamp = storage.now_str()
                            job = storage.append_job_with_status(
                                {
                                    "customer_id": cid,
                                    "instrument_id": iid,
                                    "serial_number": serial,
                                    "reason_type": reason,
                                    "description": desc,
                                    "status": config.STATUS_AWAITING,
                                    "logged_by": user["username"],
                                    "logged_at": stamp,
                                },
                                {
                                    "serial_number": serial,
                                    "old_status": "",
                                    "new_status": config.STATUS_AWAITING,
                                    "changed_by": user["username"],
                                    "changed_at": stamp,
                                },
                            )
                            bump("n_job")
                            flash(f"Job {job['job_id']} saved for {serial}. It will show on the Workshop dashboard.")
                            st.rerun()
                        except storage.StorageError as e:
                            st.error(str(e))

    st.divider()
    st.subheader("Recent jobs")
    if jobs.empty:
        st.info("No jobs logged yet.")
    else:
        names = customers[["customer_id", "name"]].rename(columns={"name": "customer"})
        recent = jobs.merge(names, on="customer_id", how="left")
        recent = recent.sort_values("logged_at", ascending=False).head(20)
        st.dataframe(
            recent[["job_id", "customer", "serial_number", "reason_type", "status", "logged_at", "logged_by"]],
            hide_index=True,
        )

# ======================= SERVICE REMINDERS =======================
if active_section == "reminders":
    render_due_reminders_page(
        sent_by=user["full_name"],
        sender_role="Reception",
        allow_sms=True,
    )
    st.divider()
    render_send_sms_page(sent_by=user["full_name"])
    st.divider()
    render_compose_email_page(user)