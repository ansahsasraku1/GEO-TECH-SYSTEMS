import pandas as pd
import streamlit as st

import config
from reminders import render_due_overview, render_set_next_due
import docs_ui
from utils import auth, documents, notify, storage, ui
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


def change_status(job_id: str, expected_old: str, new_status: str, extra: dict | None = None):
    """Change a job's status and write it to the status log. Returns (ok, message)."""
    stamp = storage.now_str()
    updates = {"status": new_status, **(extra or {})}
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


def apply_change(job_id: str, expected_old: str, new_status: str, extra: dict | None = None) -> None:
    """Move a job on. Customers are contacted by Reception, never from the workshop."""
    try:
        ok, msg = change_status(job_id, expected_old, new_status, extra)
    except storage.StorageError as e:
        ok, msg = False, str(e)
    if ok and new_status == config.STATUS_FINISHED:
        notify.work_done(job_id)
        msg = (f"{msg} The customer is being told it is ready, and will be reminded before "
               f"the next service.")
    ui.flash(msg, "success" if ok else "warning")
    st.session_state.pop(PENDING_UPDATE_KEY, None)
    st.session_state.pop(DONE_KEY, None)
    st.rerun(scope="fragment")


DONE_KEY = "workshop_done_pending"
NEXT_SERVICE_CHOICES = {"3 months": 3, "6 months": 6, "12 months": 12, "Pick a date": 0, "No next service": -1}


def _add_months(d, months: int):
    import calendar
    y, m = divmod(d.month - 1 + months, 12)
    y, m = d.year + y, m + 1
    return d.replace(year=y, month=m, day=min(d.day, calendar.monthrange(y, m)[1]))


def work_done_form(jid: str, status: str) -> None:
    """Workshop chooses the next service date when finishing the job."""
    today = storage.now().date()
    with st.container(border=True, key=f"doneform_{jid}"):
        st.markdown("**Next service date**")
        choice = st.pills("When is the next service due?", list(NEXT_SERVICE_CHOICES),
                          default="12 months", key=f"done_choice_{jid}", label_visibility="collapsed")
        months = NEXT_SERVICE_CHOICES.get(choice or "12 months", 12)
        if months == 0:
            due = st.date_input("Next service on", value=_add_months(today, 12), min_value=today,
                                format="DD/MM/YYYY", key=f"done_date_{jid}")
        elif months > 0:
            due = _add_months(today, months)
            st.caption(f"Next service: **{due:%d %b %Y}**")
        else:
            due = None
            st.caption("No service reminder will be sent for this instrument.")
        a, b = st.columns(2)
        if a.button("Confirm work done", key=f"done_ok_{jid}", type="primary", width="stretch"):
            extra = {"next_service_date": due.isoformat() if due else "",
                     "service_interval_months": str(months) if months > 0 else ""}
            apply_change(jid, status, config.STATUS_FINISHED, extra)
        if b.button("Cancel", key=f"done_cancel_{jid}", width="stretch"):
            st.session_state.pop(DONE_KEY, None)
            st.rerun(scope="fragment")


def job_card(job: dict, cust_map: dict, inst_map: dict) -> None:
    jid = job["job_id"]
    status = job["status"]
    cust = cust_map.get(job["customer_id"], {})
    inst = inst_map.get(job["instrument_id"], {})

    with st.container(border=True):
        left, right = st.columns([3, 1.4])
        with left:
            what = " ".join(x for x in (inst.get("brand", ""), inst.get("model", ""),
                                        inst.get("instrument_type", "")) if x)
            st.markdown(f"**{jid} · {job['serial_number']}** — {what}")
            extra = " · ".join(x for x in (cust.get("phone", ""), cust.get("company", "")) if x)
            st.write(f"{cust.get('name', 'Unknown customer')}" + (f" · {extra}" if extra else ""))
            reason = job["reason_type"] + (f" — {job['description']}" if job["description"] else "")
            st.write(reason)
            details = " · ".join(x for x in (documents.faults_text(job), documents.accessories_text(job)) if x)
            if details:
                st.caption(details)
            st.caption(f"Logged {job['logged_at']} by {job['logged_by']}")
        with right:
            st.markdown(f"Status: **{status}**")
            if status in NEXT_STEP:
                new_status, label = NEXT_STEP[status]
                if st.button(label, key=f"next_{jid}", type="primary"):
                    apply_change(jid, status, new_status)
            elif status == config.STATUS_STARTED and st.session_state.get(DONE_KEY) != jid:
                if st.button("Work Done", key=f"done_{jid}", type="primary",
                             help="Choose the next service date, then the job returns to Reception, "
                                  "who will tell the customer."):
                    st.session_state[DONE_KEY] = jid
                    st.rerun(scope="fragment")
        if status == config.STATUS_STARTED and st.session_state.get(DONE_KEY) == jid:
            work_done_form(jid, status)


def _open_cards():
    """Job cards that still have instruments waiting at Reception for the Workshop."""
    cards = storage.read_table("job_cards")
    jobs = storage.read_table("jobs")
    if cards.empty or jobs.empty:
        return cards.iloc[0:0] if not cards.empty else cards, jobs
    waiting = jobs[(jobs["card_id"] != "") & (jobs["status"] == config.STATUS_AWAITING)]
    open_ids = set(waiting["card_id"])
    return cards[cards["card_id"].isin(open_ids)].sort_values("created_at", ascending=False), jobs


@st.fragment(run_every=REFRESH_SECONDS)
def new_cards_panel():
    """New job cards from Reception, with their instruments, to read, print and collect."""
    try:
        cards, jobs = _open_cards()
    except storage.StorageError as e:
        st.error(str(e))
        return
    ui.show_flash()
    seen = st.session_state.setdefault("ws_seen_cards", None)
    ids = set(cards["card_id"]) if not cards.empty else set()
    if seen is not None:
        for _, c in cards[cards["card_id"].isin(ids - seen)].iterrows():
            st.toast(f"New job card No. {documents.card_number(c['card_no'])} from Reception — "
                     f"{c['customer_name']}", icon="📋", duration="long")
    st.session_state["ws_seen_cards"] = ids

    st.caption(f"Job cards with instruments waiting at Reception · refreshes every {REFRESH_SECONDS} seconds")
    if cards.empty:
        st.info("No new job cards. When Reception saves one it appears here.")
        return
    for _, c in cards.iterrows():
        card = c.to_dict()
        items = documents.card_jobs(card["card_id"])
        waiting = [j for j in items if j["status"] == config.STATUS_AWAITING]
        with st.container(border=True, key=f"newcard_{card['card_id']}"):
            a, b = st.columns([3, 1.3], vertical_alignment="top")
            with a:
                st.markdown(f"#### Job card No. {documents.card_number(card['card_no'])}")
                who = " · ".join(x for x in (card["customer_name"], card.get("phone", ""),
                                             card.get("contact_person", "")) if x)
                st.write(who)
                st.caption(f"{card['date']} · prepared by {card.get('prepared_by') or card.get('created_by')}"
                           + (f" · order {card['order_no']}" if card.get("order_no") else ""))
            with b:
                if st.button(f"Collect {len(waiting)} instrument" + ("s" if len(waiting) != 1 else ""),
                             key=f"collect_card_{card['card_id']}", type="primary", width="stretch",
                             help="Moves every waiting instrument on this card into the workshop queue."):
                    done, problems = 0, []
                    for j in waiting:
                        try:
                            ok, msg = change_status(j["job_id"], config.STATUS_AWAITING, config.STATUS_QUEUE)
                        except storage.StorageError as e:
                            ok, msg = False, str(e)
                        done += ok
                        if not ok:
                            problems.append(msg)
                    ui.flash(f"Collected {done} instrument(s) from job card "
                             f"{documents.card_number(card['card_no'])}." + (" " + " ".join(problems) if problems else ""),
                             "success" if not problems else "warning")
                    st.rerun(scope="fragment")
            st.dataframe(pd.DataFrame([{
                "Job": j["job_id"], "Instrument": documents.instrument_label(j), "Serial": j["serial_number"],
                "Work requested": j["reason_type"], "Fault": documents.faults_text(j),
                "Accessories": documents.accessories_text(j), "Status": j["status"],
            } for j in items]), hide_index=True, width="stretch")
            with st.expander("Print this job card"):
                docs_ui.print_panel("card", card, user, f"ws_{card['card_id']}")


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
    try:
        _n_new = len(_open_cards()[0])
    except storage.StorageError:
        _n_new = 0
    cards_tab, board_tab, estimate_tab, services_tab = st.tabs(
        [f"New job cards ({_n_new})" if _n_new else "New job cards",
         "Workshop board", "Repair estimate", "Upcoming services"]
    )

    with cards_tab:
        new_cards_panel()

    with board_tab:
        board()

    with estimate_tab:
        render_estimate_page(
            prepared_by_default=user.get("full_name", ""),
            prepared_role_default=config.ROLE_WORKSHOP,
        )

    with services_tab:
        render_due_overview()
        st.caption("Service reminders are sent to customers by Reception.")
        st.divider()
        render_set_next_due()