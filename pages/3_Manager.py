# Placeholder: Manager page
from datetime import date

import pandas as pd
import streamlit as st

import config
from reminders import render_due_overview, render_due_reminders_page, render_send_sms_page
from utils import auth, storage

user = auth.require_role(
    config.ROLE_MANAGER,
    config.ROLE_ADMIN,
    config.ROLE_NATIONAL_SERVICE,
)

REFRESH_SECONDS = 15


def days_since(ts) -> object:
    try:
        return (storage.now().date() - date.fromisoformat(str(ts)[:10])).days
    except ValueError:
        return ""


def attendance_today(users: pd.DataFrame, att: pd.DataFrame, include_admin: bool) -> pd.DataFrame:
    """One row per active staff member: In, Left, Absent or Day off."""
    work_days = getattr(config, "WORK_DAYS", [0, 1, 2, 3, 4])
    is_workday = storage.now().weekday() in work_days
    people = users[users["active"].str.lower() == "yes"]
    if not include_admin:
        people = people[people["role"] != config.ROLE_ADMIN]
    today_rows = att[att["date"] == storage.today_str()].set_index("user_id").to_dict("index")

    rows = []
    for _, u in people.iterrows():
        rec = today_rows.get(u["user_id"])
        if rec is None:
            status = "Absent (not signed in)" if is_workday else "Day off"
            order, t_in, t_out, device = 2, "", "", ""
        elif rec["sign_out_time"]:
            status, order = "Left", 1
            t_in, t_out, device = rec["sign_in_time"], rec["sign_out_time"], rec["device"]
        else:
            status, order = "In", 0
            t_in, t_out, device = rec["sign_in_time"], "", rec["device"]
        rows.append({
            "_order": order, "Name": u["full_name"], "Role": u["role"],
            "Department": u["department"] or config.DEPARTMENT_UNASSIGNED, "Status": status,
            "Signed in": t_in, "Signed out": t_out, "Device": device,
        })
    cols = ["Name", "Role", "Department", "Status", "Signed in", "Signed out", "Device"]
    if not rows:
        return pd.DataFrame(columns=cols)
    df = pd.DataFrame(rows).sort_values(["_order", "Name"])
    return df[cols]


@st.fragment(run_every=REFRESH_SECONDS)
def dashboard():
    try:
        users = storage.read_table("users")
        att = storage.read_table("attendance")
        jobs = storage.read_table("jobs")
        customers = storage.read_table("customers")
        instruments = storage.read_table("instruments")
    except storage.StorageError as e:
        st.error(str(e))
        return

    cust_map = customers.set_index("customer_id").to_dict("index")
    inst_map = instruments.set_index("instrument_id").to_dict("index")

    def cname(cid):
        return cust_map.get(cid, {}).get("name", "")

    def itype(iid):
        return inst_map.get(iid, {}).get("instrument_type", "")

    # ---------- numbers ----------
    is_national_service = user["role"] == config.ROLE_NATIONAL_SERVICE
    include_admin = (
        False if is_national_service else st.session_state.get("mgr_incl_admin", False)
    )
    att_df = attendance_today(users, att, include_admin)
    n_in = int((att_df["Status"] == "In").sum())
    n_left = int((att_df["Status"] == "Left").sum())
    n_absent = int(att_df["Status"].str.startswith("Absent").sum())

    counts = jobs["status"].value_counts().reindex(config.JOB_STATUSES, fill_value=0)
    finished = jobs[jobs["status"] == config.STATUS_FINISHED].sort_values("finished_at", ascending=False)
    finished_today = int(finished["finished_at"].str.startswith(storage.today_str()).sum())
    not_emailed = int((finished["email_sent_at"] == "").sum())

    st.caption(
        f"Last updated {storage.now().strftime('%I:%M:%S %p')} · refreshes every {REFRESH_SECONDS} seconds"
    )

    st.subheader("Today's attendance")
    a1, a2, a3 = st.columns(3)
    a1.metric("In", n_in)
    a2.metric("Left", n_left)
    a3.metric("Absent", n_absent)

    st.subheader("Jobs")
    j1, j2, j3, j4, j5 = st.columns(5)
    j1.metric("To collect", int(counts[config.STATUS_AWAITING]))
    j2.metric("In queue", int(counts[config.STATUS_QUEUE]))
    j3.metric("Work started", int(counts[config.STATUS_STARTED]))
    j4.metric("Finished today", finished_today)
    j5.metric("Finished, email not sent", not_emailed)

    tab_att, tab_shop, tab_fin, tab_svc = st.tabs(
        ["Attendance", "Workshop", "Finished jobs", "Upcoming services"]
    )

    # ---------- attendance ----------
    with tab_att:
        if not is_national_service:
            st.checkbox("Include Administrator accounts", key="mgr_incl_admin")
        if att_df.empty:
            st.info("No active staff accounts to show.")
        else:
            st.dataframe(
                att_df,
                alt="Today's attendance by staff member",
                hide_index=True,
            )

    # ---------- workshop ----------
    with tab_shop:
        st.markdown("**Jobs by status**")
        st.bar_chart(
            counts,
            color=config.PRIMARY_COLOR,
            alt="Job counts by current status",
        )

        st.markdown("**Instruments in the workshop** (in queue or work started)")
        in_shop = jobs[jobs["status"].isin([config.STATUS_QUEUE, config.STATUS_STARTED])].sort_values("logged_at")
        if in_shop.empty:
            st.info("No instruments in the workshop right now.")
        else:
            view = pd.DataFrame({
                "Job": in_shop["job_id"],
                "Customer": in_shop["customer_id"].map(cname),
                "Serial": in_shop["serial_number"],
                "Instrument": in_shop["instrument_id"].map(itype),
                "Reason": in_shop["reason_type"],
                "Status": in_shop["status"],
                "Logged": in_shop["logged_at"],
                "Days open": in_shop["logged_at"].map(days_since),
            })
            st.dataframe(
                view,
                alt="Instruments currently in the workshop",
                hide_index=True,
            )

        waiting = jobs[jobs["status"] == config.STATUS_AWAITING]
        if not waiting.empty:
            st.warning(f"{len(waiting)} instrument(s) are logged at Reception and not yet collected by the workshop.")

    # ---------- finished ----------
    with tab_fin:
        if finished.empty:
            st.info("No finished jobs yet.")
        else:
            top = finished.head(20)
            view = pd.DataFrame({
                "Job": top["job_id"],
                "Customer": top["customer_id"].map(cname),
                "Serial": top["serial_number"],
                "Reason": top["reason_type"],
                "Finished at": top["finished_at"],
                "Finished by": top["finished_by"],
                "Email to customer": top["email_sent_at"].map(lambda v: v if v else "Not sent"),
            })
            st.dataframe(
                view,
                alt="Recently finished jobs and customer email status",
                hide_index=True,
            )

    # ---------- upcoming services ----------
    with tab_svc:
        render_due_overview()
        if not is_national_service:
            st.divider()
            render_due_reminders_page(
                sent_by=user["full_name"],
                sender_role="Manager",
                allow_sms=True,
            )
            st.divider()
            render_send_sms_page(sent_by=f"Manager - {user['full_name']}")


st.title(
    "Manager Dashboard — read only"
    if user["role"] == config.ROLE_NATIONAL_SERVICE
    else "Manager Dashboard"
)
dashboard()