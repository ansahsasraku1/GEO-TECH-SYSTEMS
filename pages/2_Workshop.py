import streamlit as st

import config
from reminders import (
    log_send,
    normalize_gh_phone,
    render_due_overview,
    render_due_reminders_page,
    render_set_next_due,
    send_sms,
)
from utils import auth, storage, ui
from estimate import render_estimate_history, render_estimate_page

user = auth.require_role(
    config.ROLE_WORKSHOP,
    config.ROLE_ADMIN,
    config.ROLE_NATIONAL_SERVICE,
)

REFRESH_SECONDS = 10
PENDING_UPDATE_KEY = "pending_workshop_status_update"

# status -> (next status, button label)
NEXT_STEP = {
    config.STATUS_AWAITING: (config.STATUS_QUEUE, "Collect Instrument"),
    config.STATUS_QUEUE: (config.STATUS_STARTED, "Start Work"),
}


def change_status(job_id: str, expected_old: str, new_status: str):
    """Change a job's status and write it to the status log. Returns (ok, message)."""
    stamp = storage.now_str()
    updates = {"status": new_status}
    if new_status == config.STATUS_FINISHED:
        updates["finished_at"] = stamp
        updates["finished_by"] = user["username"]
    if storage.uses_postgres():
        outcome, detail = storage.transition_job_status(
            job_id, expected_old, updates, user["username"]
        )
        if outcome == "missing":
            return False, f"Job {job_id} was not found."
        if outcome == "finished":
            return False, f"{job_id} is already Finished and locked."
        if outcome == "changed":
            return False, f"{job_id} was already changed to '{detail}' by someone else."
    else:
        jobs = storage.read_table("jobs")
        row = jobs[jobs["job_id"] == job_id]
        if row.empty:
            return False, f"Job {job_id} was not found."
        current = row.iloc[0]["status"]
        if current == config.STATUS_FINISHED:
            return False, f"{job_id} is already Finished and locked."
        if current != expected_old:
            return False, f"{job_id} was already changed to '{current}' by someone else."
        storage.update_row("jobs", job_id, updates)
        storage.append_row("status_log", {
            "job_id": job_id,
            "serial_number": row.iloc[0]["serial_number"],
            "old_status": current,
            "new_status": new_status,
            "changed_by": user["username"],
            "changed_at": stamp,
        })
    if new_status == config.STATUS_FINISHED:
        return True, f"{job_id} is Finished and has been returned to Reception."
    return True, f"{job_id}: {expected_old} → {new_status}"


def apply_change(job_id: str, expected_old: str, new_status: str) -> None:
    pending = st.session_state.get(PENDING_UPDATE_KEY)
    try:
        ok, msg = change_status(job_id, expected_old, new_status)
    except storage.StorageError as e:
        ok, msg = False, str(e)
    kind = "success" if ok else "warning"
    if ok and pending and pending.get("job_id") == job_id and pending.get("notify_event"):
        sent, sms_message = notify_customer(
            pending["job"],
            pending["customer"],
            pending["instrument"],
            pending["notify_event"],
        )
        if sent:
            msg = f"{msg} Customer notified by text."
        else:
            msg = f"{msg} Customer text was not sent: {sms_message}"
            kind = "warning"
    ui.flash(msg, kind)
    st.session_state.pop(PENDING_UPDATE_KEY, None)
    st.rerun(scope="fragment")


def notify_customer(job: dict, customer: dict, instrument: dict, event: str) -> tuple[bool, str]:
    customer_name = customer.get("name") or "Customer"
    instrument_type = instrument.get("instrument_type") or "instrument"
    serial = job.get("serial_number", "")
    if event == "collected":
        update = "has been received by our workshop and is now in the service queue. We will update you when work is complete."
    else:
        update = f"is ready for collection from {config.COMPANY_NAME}."

    message = (
        f"Dear {customer_name}, your {instrument_type} (S/N {serial}) {update}"
    )
    phone = normalize_gh_phone(customer.get("phone", ""))
    log_row = {
        "serial_number": serial,
        "_customer": customer_name,
        "_company": customer.get("company", ""),
        "_instrument": instrument_type,
    }

    if not phone:
        log_send("sms", log_row, "", message, f"Workshop - {user['full_name']}", "failed")
        return False, "No valid customer mobile number is on file."

    ok, result = send_sms(phone, message)
    log_send(
        "sms",
        log_row,
        phone,
        message,
        f"Workshop - {user['full_name']}",
        "sent" if ok else "failed",
    )
    return ok, result


def job_card(job: dict, cust_map: dict, inst_map: dict) -> None:
    jid = job["job_id"]
    status = job["status"]
    cust = cust_map.get(job["customer_id"], {})
    inst = inst_map.get(job["instrument_id"], {})

    with st.container(border=True):
        left, right = st.columns([3, 1.4])
        with left:
            st.markdown(f"**{jid} · {job['serial_number']}** — {inst.get('instrument_type', '')}")
            extra = " · ".join(x for x in (cust.get("phone", ""), cust.get("company", "")) if x)
            st.write(f"{cust.get('name', 'Unknown customer')}" + (f" · {extra}" if extra else ""))
            reason = job["reason_type"] + (f" — {job['description']}" if job["description"] else "")
            st.write(reason)
            st.caption(f"Logged {job['logged_at']} by {job['logged_by']}")
        with right:
            st.markdown(f"Status: **{status}**")
            pending = st.session_state.get(PENDING_UPDATE_KEY)
            if pending and pending.get("job_id") == jid:
                if pending["expected_old"] != status:
                    st.warning("This job changed in another session. Cancel this prompt and try again.")
                    if st.button("Dismiss", key=f"dismiss_update_{jid}"):
                        st.session_state.pop(PENDING_UPDATE_KEY, None)
                        st.rerun(scope="fragment")
                    return

                prompt = (
                    "Notify the customer that the instrument has been received by the workshop?"
                    if pending["notify_event"] == "collected"
                    else "Notify the customer that the job is complete and ready for collection?"
                )
                st.info(prompt)
                st.caption("The job status can be updated without sending a text.")
                yes, no, cancel = st.columns(3)
                if yes.button("Yes, send text", key=f"yes_notify_{jid}", type="primary"):
                    apply_change(jid, status, pending["new_status"])
                if no.button("Continue without text", key=f"no_notify_{jid}"):
                    pending.pop("notify_event", None)
                    apply_change(jid, status, pending["new_status"])
                if cancel.button("Cancel", key=f"cancel_update_{jid}"):
                    st.session_state.pop(PENDING_UPDATE_KEY, None)
                    st.rerun(scope="fragment")
                return

            if status in NEXT_STEP:
                new_status, label = NEXT_STEP[status]
                if st.button(label, key=f"next_{jid}", type="primary"):
                    if status == config.STATUS_AWAITING:
                        st.session_state[PENDING_UPDATE_KEY] = {
                            "job_id": jid,
                            "expected_old": status,
                            "new_status": new_status,
                            "notify_event": "collected",
                            "job": job,
                            "customer": cust,
                            "instrument": inst,
                        }
                        st.rerun(scope="fragment")
                    else:
                        apply_change(jid, status, new_status)
            elif status == config.STATUS_STARTED:
                if st.button("Work Done", key=f"done_{jid}", type="primary"):
                    st.session_state[PENDING_UPDATE_KEY] = {
                        "job_id": jid,
                        "expected_old": status,
                        "new_status": config.STATUS_FINISHED,
                        "notify_event": "ready",
                        "job": job,
                        "customer": cust,
                        "instrument": inst,
                    }
                    st.rerun(scope="fragment")


@st.fragment(run_every=REFRESH_SECONDS)
def board():
    try:
        jobs = storage.read_table("jobs")
        customers = storage.read_table("customers")
        instruments = storage.read_table("instruments")
    except storage.StorageError as e:
        st.error(str(e))
        return

    ui.show_flash()

    cust_map = customers.set_index("customer_id").to_dict("index")
    inst_map = instruments.set_index("instrument_id").to_dict("index")

    awaiting = jobs[jobs["status"] == config.STATUS_AWAITING].sort_values("logged_at")
    queue = jobs[jobs["status"] == config.STATUS_QUEUE].sort_values("logged_at")
    started = jobs[jobs["status"] == config.STATUS_STARTED].sort_values("logged_at")
    finished = jobs[jobs["status"] == config.STATUS_FINISHED].sort_values("finished_at", ascending=False)
    finished_today = int(finished["finished_at"].str.startswith(storage.today_str()).sum())

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("To collect", len(awaiting))
    m2.metric("In queue", len(queue))
    m3.metric("Work started", len(started))
    m4.metric("Finished today", finished_today)
    st.caption(
        f"Last updated {storage.now().strftime('%I:%M:%S %p')} · refreshes every {REFRESH_SECONDS} seconds"
    )

    st.subheader(f"To collect from Reception ({len(awaiting)})")
    if awaiting.empty:
        st.info("Nothing waiting at Reception.")
    for _, job in awaiting.iterrows():
        job_card(job.to_dict(), cust_map, inst_map)

    st.subheader(f"Waiting / In Queue ({len(queue)})")
    if queue.empty:
        st.info("The queue is empty.")
    for _, job in queue.iterrows():
        job_card(job.to_dict(), cust_map, inst_map)

    st.subheader(f"Work Started ({len(started)})")
    if started.empty:
        st.info("No work in progress.")
    for _, job in started.iterrows():
        job_card(job.to_dict(), cust_map, inst_map)

    st.subheader("Finished (returned to Reception)")
    if finished.empty:
        st.info("No finished jobs yet.")
    else:
        view = finished.head(15).copy()
        view["customer"] = view["customer_id"].map(lambda c: cust_map.get(c, {}).get("name", ""))
        st.dataframe(
            view[["job_id", "customer", "serial_number", "reason_type", "finished_at", "finished_by"]],
            hide_index=True,
        )
        st.caption("Finished jobs are locked and cannot be changed.")


if user["role"] == config.ROLE_NATIONAL_SERVICE:
    st.title("Workshop — read only")
    st.caption("Job and instrument information is view-only for this role.")
    jobs_tab, estimates_tab, services_tab = st.tabs(
        ["Job status", "Saved estimates", "Upcoming services"]
    )
    with jobs_tab:
        try:
            jobs = storage.read_table("jobs")
            customers = storage.read_table("customers")
            instruments = storage.read_table("instruments")
        except storage.StorageError as e:
            st.error(str(e))
        else:
            if jobs.empty:
                st.info("No jobs logged yet.")
            else:
                customer_details = customers[
                    ["customer_id", "name", "phone", "company"]
                ].rename(columns={"name": "customer"})
                instrument_details = instruments[
                    ["instrument_id", "instrument_type"]
                ]
                job_view = (
                    jobs.merge(customer_details, on="customer_id", how="left")
                    .merge(instrument_details, on="instrument_id", how="left")
                    .sort_values("logged_at", ascending=False)
                )
                st.dataframe(
                    job_view[
                        [
                            "job_id", "customer", "phone", "company", "serial_number",
                            "instrument_type", "reason_type", "description", "status",
                            "logged_at", "logged_by", "finished_at", "finished_by",
                        ]
                    ],
                    alt="Workshop jobs with customer contacts and current status",
                    hide_index=True,
                )
    with estimates_tab:
        render_estimate_history()
    with services_tab:
        render_due_overview()
else:
    st.title("Workshop")
    board_tab, estimate_tab, services_tab = st.tabs(
        ["Workshop board", "Repair estimate", "Upcoming services"]
    )

    with board_tab:
        board()

    with estimate_tab:
        render_estimate_page(
            prepared_by_default=user.get("full_name", ""),
            prepared_role_default=config.ROLE_WORKSHOP,
        )

    with services_tab:
        render_due_overview()
        st.divider()
        render_due_reminders_page(
            sent_by=user["full_name"],
            sender_role="Workshop",
            allow_sms=False,
        )
        st.divider()
        render_set_next_due()