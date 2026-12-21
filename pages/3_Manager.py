# Placeholder: Manager page
from datetime import date

import pandas as pd
import streamlit as st

import admin_panels
import config
from reminders import render_due_overview
from utils import attendance, auth, storage, ui, work_settings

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
    """One row per active staff member: In, Left, Absent or Day off (regular workday)."""
    is_workday = work_settings.is_work_day(storage.now().date())
    closing = work_settings.end_time().strftime("%H:%M:%S")
    people = users[users["active"].str.lower() == "yes"]
    if not include_admin:
        people = people[~people["role"].isin([config.ROLE_ADMIN, config.ROLE_SUPER_ADMIN])]
    today = att[att["date"] == storage.today_str()]
    today = today[today.apply(attendance.is_regular, axis=1)] if not today.empty else today
    today_rows = today.set_index("user_id").to_dict("index")

    rows = []
    for _, u in people.iterrows():
        rec = today_rows.get(u["user_id"])
        late = ""
        if rec is None:
            status = "Absent (not signed in)" if is_workday else "Day off"
            order, t_in, t_out, device = 2, "", "", ""
        elif rec["sign_out_time"]:
            method = rec.get("sign_out_method", "")
            if method == attendance.METHOD_AUTO:
                status = "Left (auto sign-out)"
            elif method == attendance.METHOD_MANUAL and rec["sign_out_time"] < closing:
                status = "Left early"
            else:
                status = "Left"
            order = 1
            t_in, t_out, device = rec["sign_in_time"], rec["sign_out_time"], rec["device"]
        else:
            status, order = "In", 0
            t_in, t_out, device = rec["sign_in_time"], "", rec["device"]
        if rec is not None:
            minutes = attendance.late_minutes(rec["sign_in_time"])
            late = f"{minutes} min" if minutes else ""
        rows.append({
            "_order": order, "Name": u["full_name"], "Role": u["role"],
            "Department": u["department"] or config.DEPARTMENT_UNASSIGNED, "Status": status,
            "Signed in": t_in, "Late": late, "Signed out": t_out, "Device": device,
        })
    cols = ["Name", "Role", "Department", "Status", "Signed in", "Late", "Signed out", "Device"]
    if not rows:
        return pd.DataFrame(columns=cols)
    df = pd.DataFrame(rows).sort_values(["_order", "Name"])
    return df[cols]


@st.fragment(run_every=REFRESH_SECONDS)
def dashboard():
    try:
        attendance.close_expired_sessions()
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
    n_left = int(att_df["Status"].str.startswith("Left").sum())
    n_absent = int(att_df["Status"].str.startswith("Absent").sum())
    n_late = int((att_df["Late"] != "").sum())
    ot_today = admin_panels.overtime_today_rows()
    n_ot_now = int((ot_today["Status"] == "Working now").sum())

    counts = jobs["status"].value_counts().reindex(config.JOB_STATUSES, fill_value=0)
    finished = jobs[jobs["status"] == config.STATUS_FINISHED].sort_values("finished_at", ascending=False)
    finished_today = int(finished["finished_at"].str.startswith(storage.today_str()).sum())
    not_emailed = int((finished["email_sent_at"] == "").sum())

    st.caption(
        f"Last updated {storage.now().strftime('%I:%M:%S %p')} · refreshes every {REFRESH_SECONDS} seconds"
    )

    st.subheader("Today's attendance")
    st.caption(f"Working hours: {work_settings.describe_hours()}")
    a1, a2, a3, a4, a5 = st.columns(5)
    a1.metric("In", n_in)
    a2.metric("Late today", n_late)
    a3.metric("Left", n_left)
    a4.metric("Absent", n_absent)
    a5.metric("On overtime now", n_ot_now)

    st.subheader("Jobs")
    j1, j2, j3, j4, j5 = st.columns(5)
    j1.metric("To collect", int(counts[config.STATUS_AWAITING]))
    j2.metric("In queue", int(counts[config.STATUS_QUEUE]))
    j3.metric("Work started", int(counts[config.STATUS_STARTED]))
    j4.metric("Finished today", finished_today)
    j5.metric("Finished, customer not told", not_emailed)

    tab_att, tab_ot, tab_shop, tab_fin, tab_svc = st.tabs([
        ":material/how_to_reg: Attendance", ":material/more_time: Overtime today",
        ":material/build: Workshop", ":material/task_alt: Finished jobs",
        ":material/event_upcoming: Upcoming services",
    ])

    with tab_ot:
        if ot_today.empty:
            st.info("No overtime scheduled for today.")
        else:
            st.dataframe(ot_today, hide_index=True, width="stretch")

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
                "Customer notified": top["email_sent_at"].map(lambda v: v if v else "Not yet"),
            })
            st.dataframe(
                view,
                alt="Recently finished jobs and customer email status",
                hide_index=True,
            )

    # ---------- upcoming services ----------
    with tab_svc:
        render_due_overview()
        st.caption("Reception sends service reminders and texts to customers. "
                   "To write your own email, use Send Email in the menu.")


st.title(
    "Manager Dashboard — read only"
    if user["role"] == config.ROLE_NATIONAL_SERVICE
    else "Manager Dashboard"
)
ui.show_flash()
if user["role"] != config.ROLE_NATIONAL_SERVICE:
    admin_panels.render_pending_approvals(user)
dashboard()

if user["role"] != config.ROLE_NATIONAL_SERVICE:
    st.divider()
    with st.expander(":material/fact_check: Attendance report & printing", expanded=False):
        admin_panels.render_attendance_report(user, key="mgr_attrep")