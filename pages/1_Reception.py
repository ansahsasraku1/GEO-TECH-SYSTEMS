import re

import pandas as pd
import streamlit as st

import config
from reminders import (log_send, normalize_gh_phone, render_due_overview,
                       render_due_reminders_page, render_send_sms_page, send_sms)
from mailer import render_compose_email_page, send_company_email
from utils import auth, documents, notify, storage
from ui_components import render_tile_grid
import docs_ui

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

# Contacting customers in the company's name is Reception's job (config.CUSTOMER_MESSAGE_ROLES).
may_message = config.can_message_customers(user["role"])
# Finished in the workshop but not yet handed back to the customer.
ready_jobs = jobs[(jobs["status"] == config.STATUS_FINISHED) & (jobs["collected_at"] == "")]
messaging_tiles = [
    {
        "key": "ready",
        "label": f"Ready for collection ({len(ready_jobs)})" if len(ready_jobs) else "Ready for collection",
        "description": "Finished instruments waiting to be handed back.",
    },
    {
        "key": "reminders",
        "label": "Service Reminders",
        "description": "Remind customers when an instrument is due for service.",
    },
    {
        "key": "sms",
        "label": "Send SMS",
        "description": "Write your own text message to one or more customers.",
    },
] if may_message else []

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
            "description": "Fill a job card for one or more instruments and print it.",
        },
        {
            "key": "waybill",
            "label": "Waybill",
            "description": "Write and print a waybill for goods going out.",
        },
        {
            "key": "archive",
            "label": "Archive",
            "description": "Find and reprint job cards, waybills and repair estimates.",
        },
        *messaging_tiles,
    ],
    state_key="reception_section",
    columns=3,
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
        address = st.text_input("Address", key=f"cust_address_{n}", placeholder="e.g. Amasaman")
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
                    "address": address.strip(),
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
                    mine[["brand", "model", "instrument_type", "serial_number", "created_at"]].rename(
                        columns={"brand": "Make / brand", "model": "Model", "instrument_type": "Type",
                                 "serial_number": "Serial number", "created_at": "Registered"}),
                    hide_index=True,
                )

            n = form_no("n_inst")
            with st.form(f"new_instrument_{n}"):
                c1, c2 = st.columns(2)
                brand = c1.text_input("Make / brand *", placeholder="e.g. Topcon, Sokkia, Leica",
                                      key=f"inst_brand_{n}")
                model = c2.text_input("Model", placeholder="e.g. AT-B4A", key=f"inst_model_{n}")
                itype = c1.selectbox("Instrument type *", config.INSTRUMENT_TYPES, key=f"inst_type_{n}")
                other_type = c1.text_input("If Other, type name", key=f"inst_type_other_{n}")
                serial = c2.text_input("Serial number *", key=f"inst_serial_{n}")
                save_instrument = st.form_submit_button("Add instrument", type="primary")

            if save_instrument:
                if itype == "Other":
                    itype = other_type
                serial, itype, brand, model = serial.strip(), itype.strip(), brand.strip(), model.strip()
                errors = []
                if not brand:
                    errors.append("Make / brand is required.")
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
                            "brand": brand, "model": model,
                        })
                        bump("n_inst")
                        flash(f"Instrument {brand} {model} {itype} · {serial} added.".replace("  ", " "))
                        st.rerun()
                    except storage.StorageError as e:
                        st.error(str(e))

# ======================= LOG A VISIT (JOB CARD) =======================
if active_section == "visit":
    docs_ui.render_job_card_builder(user, customers, instruments, jobs)
    st.divider()
    st.subheader("Recent jobs")
    if jobs.empty:
        st.info("No jobs logged yet.")
    else:
        names = customers[["customer_id", "name"]].rename(columns={"name": "customer"})
        recent = jobs.merge(names, on="customer_id", how="left")
        recent = recent.sort_values("logged_at", ascending=False).head(20)
        st.dataframe(
            recent[["job_id", "card_id", "customer", "serial_number", "reason_type", "status", "logged_at",
                    "logged_by"]],
            hide_index=True,
        )

# ======================= WAYBILL / ARCHIVE =======================
if active_section == "waybill":
    docs_ui.render_waybill_builder(user, customers)

if active_section == "archive":
    docs_ui.render_archive(user)

# ======================= READY FOR COLLECTION =======================
def _ready_message(cust: dict, inst: dict, job: dict) -> str:
    return (f"Dear {cust.get('name') or 'Customer'}, the work on your {documents.instrument_label(inst)} "
            f"(S/N {job['serial_number']}) is done and it is ready for collection from "
            f"{config.COMPANY_NAME.rstrip('.')}.")


def _mark_notified(job_id: str) -> None:
    storage.update_row("jobs", job_id, {"email_sent_at": storage.now_str()})


if active_section == "ready" and may_message:
    st.subheader("Ready for collection")
    st.caption("Instruments the Workshop has finished. The customer is told automatically when the work "
               f"is done. If they do not come, you can remind them {notify.REMIND_AFTER_HOURS} hours after the "
               f"last message (up to {notify.MAX_COLLECTION_REMINDERS} reminders), then please call. "
               "Press Handed over when they collect it — a waybill made from the job card does this too.")
    cust_map = customers.set_index("customer_id").to_dict("index")
    inst_map = instruments.set_index("instrument_id").to_dict("index")
    if ready_jobs.empty:
        st.success("Nothing waiting for collection.", icon=":material/task_alt:")
    old_cut = (storage.now() - pd.Timedelta(days=60)).strftime("%Y-%m-%d")
    old = ready_jobs[(ready_jobs["finished_at"] != "") & (ready_jobs["finished_at"] < old_cut)]
    if len(old):
        with st.container(border=True):
            st.markdown(f"**{len(old)} job(s) finished more than 60 days ago** are still listed. "
                        "They were probably collected before this list existed.")
            if st.button(f"Mark those {len(old)} as handed over", key="ready_old_done",
                         icon=":material/inventory:"):
                for jid in old["job_id"]:
                    documents.mark_collected(jid, user)
                flash(f"{len(old)} older job(s) marked as handed over.")
                st.rerun()
    auto_log = storage.read_table("auto_messages")

    def _when(dt) -> str:
        return dt.strftime("%a %d %b, %I:%M %p").replace(" 0", " ") if dt else ""

    # Longest waiting first, so Reception follows those up first.
    for job in ready_jobs.sort_values("finished_at").to_dict("records"):
        cust = cust_map.get(job["customer_id"], {})
        inst = inst_map.get(job["instrument_id"], {})
        item = documents.instrument_label(inst)
        info = notify.collection_status(job, auto_log)
        with st.container(border=True, key=f"ready_{job['job_id']}"):
            left, right = st.columns([3, 2.4], vertical_alignment="center")
            with left:
                waiting = info["waiting_days"]
                wait_txt = ("Finished today" if waiting == 0 else "Finished yesterday" if waiting == 1 else
                            f"Waiting {waiting} day{'s' if waiting != 1 else ''}" if waiting is not None else "")
                st.markdown(f"**{job['job_id']} · {item} · S/N {job['serial_number']}**"
                            + (f" &nbsp; :orange-badge[{wait_txt}]" if waiting and waiting >= 2
                               else f" &nbsp; :gray-badge[{wait_txt}]" if wait_txt else ""))
                st.write(" · ".join(x for x in (cust.get("name", ""), cust.get("phone", ""),
                                                 (cust.get("email") or "").strip(), cust.get("company", "")) if x))
                if info["told"]:
                    count = info["messages"]
                    st.markdown(f":green-badge[:material/mark_chat_read: {info['last_label']} · "
                                f"{_when(info['last_at'])}]"
                                + (f" &nbsp; :blue-badge[{count} messages so far]" if count > 1 else "")
                                + (f" &nbsp; :violet-badge[Called {info['calls']}×]" if info["calls"] else ""))
                    if info["must_call"]:
                        st.markdown(":red[**Please call the customer** — they have had "
                                    f"{notify.MAX_COLLECTION_REMINDERS} reminders already.]")
                    elif not info["can_remind"] and info["next_reminder_at"]:
                        st.caption(f"You can remind again from {_when(info['next_reminder_at'])}.")
                else:
                    reason = f" ({info['auto_failed']})" if info["auto_failed"] else ""
                    st.markdown(f":red-badge[:material/error: Customer not told yet]")
                    if reason:
                        st.caption(f"The automatic message did not go out{reason}.")
                st.caption(f"Finished {job['finished_at'] or '—'} by {job['finished_by'] or 'workshop'}"
                           + (f" · next service {job['next_service_date']}" if job.get("next_service_date") else ""))
            with right:
                b1, b2, b3 = st.columns(3)
                has_contact = bool(normalize_gh_phone(cust.get("phone", "")) or (cust.get("email") or "").strip())
                if not info["told"]:
                    clicked = b1.button("Tell customer", key=f"ready_tell_{job['job_id']}", type="primary",
                                        icon=":material/sms:", width="stretch", disabled=not has_contact,
                                        help="Sends the 'work done, ready for collection' text and email."
                                        if has_contact else "No mobile number or email on file — call them.")
                    action = notify.tell_ready
                else:
                    tip = ("Sends a reminder text and email." if info["can_remind"] else
                           "Maximum reminders sent — please call." if info["must_call"] else
                           f"Available from {_when(info['next_reminder_at'])}.")
                    clicked = b1.button("Remind", key=f"ready_remind_{job['job_id']}", icon=":material/notifications:",
                                        width="stretch", disabled=not (info["can_remind"] and has_contact), help=tip)
                    action = notify.send_collection_reminder
                if clicked:
                    ok, result = action(job["job_id"], user)
                    if ok:
                        flash(f"{job['job_id']}: {result}")
                        st.rerun()
                    st.error(result)
                if b2.button("Mark called", key=f"ready_call_{job['job_id']}", icon=":material/call:",
                             width="stretch", help="Record that you phoned the customer."):
                    notify.mark_called(job["job_id"], user)
                    flash(f"{job['job_id']}: call recorded.")
                    st.rerun()
                if b3.button("Handed over", key=f"ready_done_{job['job_id']}", type="primary",
                             icon=":material/handshake:", width="stretch",
                             help="The customer has collected the instrument."):
                    documents.mark_collected(job["job_id"], user)
                    flash(f"{job['job_id']}: handed over to the customer.")
                    st.rerun()

# ======================= SERVICE REMINDERS =======================
if active_section == "reminders" and may_message:
    render_due_reminders_page(
        sent_by=user["full_name"],
        sender_role="Reception",
        allow_sms=True,
    )
    st.divider()
    render_compose_email_page(user)

# ======================= CUSTOM SMS =======================
if active_section == "sms" and may_message:
    render_send_sms_page(sent_by=user["full_name"])