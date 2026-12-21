"""Admin / Manager panels: work hours, overtime, attendance reports, corrections,
approvals and the activity log. Pages call the render_* functions."""
from __future__ import annotations

import html
from datetime import date, datetime, time, timedelta

import pandas as pd
import streamlit as st

import config
from utils import activity, attendance, corrections, pdf_reports, report_ui, storage, work_settings


# ---------- small helpers ----------
def _staff(include_admin: bool = True) -> pd.DataFrame:
    users = storage.read_table("users")
    users = users[users["active"].str.lower() == "yes"]
    if not include_admin:
        users = users[~users["role"].isin([config.ROLE_ADMIN, config.ROLE_SUPER_ADMIN])]
    return users.sort_values("full_name")


def _names() -> dict:
    users = storage.read_table("users")
    return users.set_index("user_id")["full_name"].to_dict()


def _label(u: dict) -> str:
    dept = u.get("department") or config.DEPARTMENT_UNASSIGNED
    return f"{u['full_name']} · {u['role']} · {dept}"


def _hm(t: str) -> str:
    return str(t or "")[:5]


def _card(title: str, lines: list, tone: str = "blue", badge: str = "") -> None:
    """A small styled card (pure HTML, escaped)."""
    badge_html = f'<span class="gt-badge gt-badge-{tone}">{html.escape(badge)}</span>' if badge else ""
    body = "".join(f"<div class='gt-card-line'>{html.escape(str(x))}</div>" for x in lines if x)
    st.markdown(
        f"<div class='gt-card gt-card-{tone}'><div class='gt-card-title'>{html.escape(title)}"
        f"{badge_html}</div>{body}</div>",
        unsafe_allow_html=True,
    )


def _fmt_date(d: str) -> str:
    try:
        return date.fromisoformat(str(d)[:10]).strftime("%a %d %b %Y")
    except ValueError:
        return str(d)


# =====================================================================
# 1. Working hours (admin)
# =====================================================================
def render_work_hours_settings(me: dict) -> None:
    current = work_settings.work_hours()
    st.subheader("Working hours")
    st.caption(
        "These rules apply to everyone. Staff who are still signed in at closing time are "
        "signed out automatically at exactly the closing time. Staff may sign out early."
    )
    _card("Current working hours", [
        work_settings.describe_hours(current),
        f"Late after {current['late_grace_minutes']} minute(s) past the start time.",
        f"Overtime sign-in opens {current['overtime_early_minutes']} minute(s) before it starts.",
    ], badge="In use")

    with st.form("work_hours_form"):
        days = st.multiselect(
            "Working days", list(range(7)), default=current["work_days"],
            format_func=lambda d: work_settings.DAY_NAMES[d],
        )
        c1, c2 = st.columns(2)
        start = c1.time_input("Work starts", work_settings.parse_hhmm(current["start_time"]), step=300)
        end = c2.time_input("Closing time (automatic sign-out)",
                            work_settings.parse_hhmm(current["end_time"]), step=300)
        c3, c4 = st.columns(2)
        grace = c3.number_input("Late after (minutes past start)", 0, 120,
                                current["late_grace_minutes"])
        early = c4.number_input("Overtime sign-in opens early by (minutes)", 0, 120,
                                current["overtime_early_minutes"])
        save = st.form_submit_button("Save working hours", type="primary", icon=":material/save:")
    if save:
        try:
            saved = work_settings.save_work_hours({
                "work_days": days, "start_time": start.strftime("%H:%M"),
                "end_time": end.strftime("%H:%M"), "late_grace_minutes": grace,
                "overtime_early_minutes": early,
            })
            activity.record("Settings", "Changed working hours", work_settings.describe_hours(saved))
            st.success(f"Saved: {work_settings.describe_hours(saved)}.")
        except (ValueError, storage.StorageError) as e:
            st.error(str(e))


# =====================================================================
# 2. Overtime (admin)
# =====================================================================
def _overtime_table():
    ot = storage.read_table("overtime")
    staff = storage.read_table("overtime_staff")
    att = storage.read_table("attendance")
    return ot, staff, att


def render_overtime_admin(me: dict) -> None:
    attendance.close_expired_sessions(force=True)
    st.subheader("Schedule overtime")
    st.caption(
        "Pick the date, the time window and the workers. Only the workers you tick can sign "
        "in for it. Overtime can be created ahead of time or on the day, even after it has "
        "started; it is counted from the moment you create it at the earliest. Nobody signs "
        "out of overtime: it ends automatically at the end time."
    )
    staff_df = _staff(include_admin=True)
    options = staff_df["user_id"].tolist()
    labels = {u["user_id"]: _label(u) for u in staff_df.to_dict("records")}
    now = storage.now()
    hours = work_settings.work_hours()
    default_start = work_settings.parse_hhmm(hours["end_time"])
    default_end = (datetime.combine(date.today(), default_start) + timedelta(hours=2)).time()

    k = st.session_state.get("ot_form_n", 0)
    with st.form(f"overtime_form_{k}"):
        c1, c2, c3 = st.columns(3)
        day = c1.date_input("Date", now.date(), min_value=now.date(), format="DD/MM/YYYY")
        start = c2.time_input("From", default_start, step=900)
        end = c3.time_input("To (automatic sign-out)", default_end, step=900)
        reason = st.text_input("Reason / work to be done *",
                               placeholder="e.g. Calibrate total stations for client delivery")
        chosen = st.multiselect("Workers approved for this overtime *", options,
                                format_func=lambda u: labels.get(u, u))
        create = st.form_submit_button("Create overtime", type="primary", icon=":material/more_time:")
    if create:
        try:
            ot_id = attendance.create_overtime(day, start, end, reason, chosen, me)
            st.session_state["ot_form_n"] = k + 1
            st.session_state["_flash"] = (
                "success", f"Overtime {ot_id} created for {len(chosen)} worker(s) on "
                           f"{day:%d %b} {start:%H:%M}–{end:%H:%M}.")
            st.rerun()
        except (ValueError, storage.StorageError) as e:
            st.error(str(e))

    st.divider()
    st.subheader("Overtime schedule")
    ot, staff, att = _overtime_table()
    if ot.empty:
        st.info("No overtime has been scheduled yet.")
        return
    names = _names()
    show_past = st.toggle("Show past and cancelled overtime", key="ot_show_past")
    today = now.date().isoformat()
    view = ot.sort_values(["date", "start_time"], ascending=[not show_past, not show_past])
    if not show_past:
        view = view[(view["date"] >= today) & (view["status"] == "Scheduled")]
    if view.empty:
        st.info("No upcoming overtime. Switch on 'Show past and cancelled overtime' to see the history.")
        return

    naive_now = now.replace(tzinfo=None)
    for row in view.to_dict("records"):
        start_dt, end_dt = attendance.overtime_window(row)
        workers = attendance.assigned_user_ids(row["ot_id"], staff)
        rec = att[att["overtime_id"] == row["ot_id"]]
        signed = {r["user_id"]: r for r in rec.to_dict("records")}
        if row["status"] != "Scheduled":
            tone, badge = "grey", "Cancelled"
        elif naive_now >= end_dt:
            tone, badge = "grey", "Finished"
        elif naive_now >= start_dt:
            tone, badge = "green", "Running now"
        else:
            tone, badge = "blue", "Scheduled"
        title = f"{row['ot_id']} · {_fmt_date(row['date'])} · {_hm(row['start_time'])}–{_hm(row['end_time'])}"
        with st.container(border=True, key=f"otcard_{row['ot_id']}"):
            _card(title, [
                row["reason"],
                f"Created by {row['created_by']} on {str(row['created_at'])[:16]}"
                f" · counted from {attendance.overtime_counts_from(row):%H:%M}",
            ], tone=tone, badge=badge)
            table = []
            for uid in workers:
                r = signed.get(uid)
                if r is None:
                    state = "Not signed in"
                elif r["sign_out_time"]:
                    state = f"Done · {attendance.overtime_hours(r):.2f} h"
                else:
                    state = "Working now"
                table.append({
                    "Worker": names.get(uid, uid),
                    "Signed in": _hm(r["sign_in_time"]) if r else "",
                    "Counted from": _hm(r.get("effective_start")) if r else "",
                    "Ended": _hm(r["sign_out_time"]) if r else "",
                    "Status": state,
                })
            if table:
                st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")
            if badge in ("Scheduled", "Running now"):
                with st.expander("Change workers or cancel"):
                    new_list = st.multiselect(
                        "Approved workers", options, default=[w for w in workers if w in options],
                        format_func=lambda u: labels.get(u, u), key=f"ot_edit_{row['ot_id']}",
                    )
                    b1, b2 = st.columns(2)
                    if b1.button("Save workers", key=f"ot_save_{row['ot_id']}", type="primary",
                                 icon=":material/group:", width="stretch"):
                        try:
                            added, removed = attendance.update_overtime_staff(row["ot_id"], new_list, me)
                            st.session_state["_flash"] = (
                                "success", f"{row['ot_id']}: {added} added, {removed} removed.")
                            st.rerun()
                        except (ValueError, storage.StorageError) as e:
                            st.error(str(e))
                    if b2.button("Cancel overtime", key=f"danger_ot_cancel_{row['ot_id']}",
                                 icon=":material/event_busy:", width="stretch"):
                        try:
                            attendance.cancel_overtime(row["ot_id"], me)
                            st.session_state["_flash"] = ("success", f"{row['ot_id']} cancelled.")
                            st.rerun()
                        except (ValueError, storage.StorageError) as e:
                            st.error(str(e))


# =====================================================================
# 3. Attendance report (admin + manager)
# =====================================================================
def _range_picker(key: str):
    months = attendance.month_ranges(12)
    choice = st.selectbox("Period", ["Custom dates", *[m[0] for m in months]], index=1,
                          key=f"{key}_period")
    if choice == "Custom dates":
        c1, c2 = st.columns(2)
        today = storage.now().date()
        start = c1.date_input("From", today.replace(day=1), key=f"{key}_from", format="DD/MM/YYYY")
        end = c2.date_input("To", today, key=f"{key}_to", format="DD/MM/YYYY")
        if end < start:
            st.error("'To' must be on or after 'From'.")
            st.stop()
        return start, end
    _, start, end = next(m for m in months if m[0] == choice)
    return start, end


def render_attendance_report(me: dict, key: str = "attrep") -> None:
    st.subheader("Attendance report")
    st.caption(f"Working hours: {work_settings.describe_hours()}.")
    c1, c2 = st.columns([2, 1], vertical_alignment="bottom")
    with c1:
        start, end = _range_picker(key)
    depts = c2.multiselect("Departments", config.DEPARTMENTS + [config.DEPARTMENT_UNASSIGNED],
                           key=f"{key}_dept", placeholder="All departments")
    include_admin = st.checkbox("Include Administrator accounts", key=f"{key}_admin")
    try:
        summary, detail = attendance.team_report(start, end, depts, include_admin)
    except storage.StorageError as e:
        st.error(str(e))
        return

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Staff", len(summary))
    k2.metric("Days present", int(summary["Present"].sum()) if not summary.empty else 0)
    k3.metric("Late arrivals", int(summary["Late"].sum()) if not summary.empty else 0)
    k4.metric("Hours worked", f"{summary['Hours'].sum():.1f}" if not summary.empty else "0.0")
    k5.metric("Overtime hours", f"{summary['Overtime (h)'].sum():.1f}" if not summary.empty else "0.0")

    st.dataframe(summary, hide_index=True, width="stretch")
    with st.expander("Day-by-day detail"):
        st.dataframe(attendance.for_display(detail), hide_index=True, width="stretch")

    period = f"{start:%d %b %Y} – {end:%d %b %Y}"
    dept_text = ", ".join(depts) if depts else "All departments"
    include_detail = st.checkbox("Include day-by-day detail in the PDF", value=False, key=f"{key}_pdf_detail")

    def build(opacity, printed_at):
        sections = [{
            "heading": "Summary by staff member",
            "columns": list(summary.columns),
            "rows": summary.astype(str).values.tolist(),
            "widths": [2.2, 1.5, 1.5, 0.8, 0.8, 0.7, 0.9, 0.9, 0.8, 1.0],
        }]
        if include_detail:
            d = attendance.for_display(detail[detail["Status"] != "Day off"])
            sections.append({
                "heading": "Day-by-day detail",
                "columns": ["Name", "Date", "Status", "Sign in", "Sign out", "Signed out by",
                            "Late (min)", "Hours", "Overtime (h)", "Note"],
                "rows": d[["Name", "Date", "Status", "Sign in", "Sign out", "Signed out by",
                           "Late (min)", "Hours", "Overtime (h)", "Note"]].astype(str).values.tolist(),
                "widths": [1.8, 1.1, 1.3, 0.8, 0.8, 1.3, 0.7, 0.6, 0.8, 2.2],
            })
        return pdf_reports.build_pdf(
            title="Attendance Report", period=f"{period} · {dept_text}",
            printed_by=report_ui.printed_by(), printed_at=printed_at, sections=sections,
            kpis=[("Staff", len(summary)),
                  ("Days present", int(summary["Present"].sum()) if not summary.empty else 0),
                  ("Late arrivals", int(summary["Late"].sum()) if not summary.empty else 0),
                  ("Hours worked", f"{summary['Hours'].sum():.1f}" if not summary.empty else "0.0"),
                  ("Overtime hours", f"{summary['Overtime (h)'].sum():.1f}" if not summary.empty else "0.0")],
            note=f"Working hours: {work_settings.describe_hours()}. Hours are counted from "
                 "sign-in to sign-out; overtime from its approved start.",
            opacity=opacity,
        )

    report_ui.render_pdf_panel(
        key, "Attendance report", build, file_stem="attendance_report",
        signature=f"{start}|{end}|{depts}|{include_admin}|{include_detail}|{len(detail)}",
    )


# =====================================================================
# 4. Corrections: request (admin) and approve (manager)
# =====================================================================
def render_correction_request(me: dict) -> None:
    st.subheader("Fix a wrong attendance record")
    st.caption(
        "Your change is sent to a manager for approval. Nothing changes in the staff "
        "member's record until a manager approves it, and the original times are kept."
    )
    staff_df = _staff(include_admin=True)
    labels = {u["user_id"]: _label(u) for u in staff_df.to_dict("records")}
    c1, c2 = st.columns(2)
    uid = c1.selectbox("Staff member", list(labels), format_func=lambda u: labels[u], key="corr_user")
    day = c2.date_input("Date", storage.now().date(), max_value=storage.now().date(),
                        key="corr_day", format="DD/MM/YYYY")
    if not uid:
        return
    rec = corrections.regular_record(uid, day.isoformat())
    if rec:
        _card("Current record", [
            f"Signed in {rec['sign_in_time'] or '—'} · signed out {rec['sign_out_time'] or '—'}",
            rec.get("note", ""),
        ], badge=rec.get("sign_out_method") or "Open")
    else:
        _card("Current record", ["No attendance record for this day. Approving will create one."],
              tone="grey", badge="None")

    def _as_time(v, fallback):
        try:
            return work_settings.parse_hhmm(v) if v else fallback
        except ValueError:
            return fallback

    hours = work_settings.work_hours()
    k = st.session_state.get("corr_form_n", 0)
    with st.form(f"correction_form_{k}"):
        c3, c4 = st.columns(2)
        new_in = c3.time_input("Correct sign-in time",
                               _as_time(rec["sign_in_time"] if rec else "", work_settings.parse_hhmm(hours["start_time"])),
                               step=60)
        new_out = c4.time_input("Correct sign-out time",
                                _as_time(rec["sign_out_time"] if rec else "", work_settings.parse_hhmm(hours["end_time"])),
                                step=60)
        reason = st.text_area("Reason for the correction *",
                              placeholder="e.g. Phone GPS failed; staff was at the office from 08:05 (confirmed by reception).")
        send = st.form_submit_button("Send to manager for approval", type="primary",
                                     icon=":material/send:")
    if send:
        try:
            corr_id = corrections.request(uid, day, new_in, new_out, reason, me)
            st.session_state["corr_form_n"] = k + 1
            st.session_state["_flash"] = ("success", f"Correction {corr_id} sent. It will appear on the Manager dashboard for approval.")
            st.rerun()
        except (ValueError, storage.StorageError) as e:
            st.error(str(e))

    st.divider()
    st.subheader("Correction requests")
    df = storage.read_table("attendance_corrections")
    if df.empty:
        st.info("No corrections have been requested yet.")
        return
    names = _names()
    view = df.sort_values("requested_at", ascending=False).copy()
    view.insert(1, "Staff", view["user_id"].map(lambda u: names.get(u, u)))
    st.dataframe(view[["corr_id", "Staff", "date", "original_sign_in", "original_sign_out",
                       "new_sign_in", "new_sign_out", "reason", "status", "requested_by",
                       "reviewed_by", "review_note"]].rename(columns={
                           "corr_id": "ID", "date": "Date", "original_sign_in": "Was in",
                           "original_sign_out": "Was out", "new_sign_in": "New in",
                           "new_sign_out": "New out", "reason": "Reason", "status": "Status",
                           "requested_by": "Requested by", "reviewed_by": "Reviewed by",
                           "review_note": "Review note"}),
                 hide_index=True, width="stretch")
    mine = view[(view["status"] == corrections.PENDING)]
    if not mine.empty:
        pick = st.selectbox("Cancel a pending request", ["—", *mine["corr_id"].tolist()], key="corr_cancel_pick")
        if pick != "—" and st.button("Cancel request", key="danger_corr_cancel", icon=":material/close:"):
            try:
                corrections.cancel(pick, me)
                st.session_state["_flash"] = ("success", f"{pick} cancelled.")
                st.rerun()
            except (ValueError, storage.StorageError) as e:
                st.error(str(e))


def pending_count() -> int:
    try:
        return len(corrections.pending())
    except storage.StorageError:
        return 0


def render_pending_approvals(me: dict, read_only: bool = False) -> None:
    try:
        df = corrections.pending()
    except storage.StorageError as e:
        st.error(str(e))
        return
    if df.empty:
        return
    names = _names()
    with st.container(border=True, key="approvals_box"):
        st.markdown(f"### :material/approval: Waiting for your approval ({len(df)})")
        st.caption("Attendance corrections requested by an administrator. "
                   "The change only reaches the staff member's record after you approve it.")
        for row in df.to_dict("records"):
            with st.container(border=True, key=f"appr_{row['corr_id']}"):
                _card(f"{row['corr_id']} · {names.get(row['user_id'], row['user_id'])} · {_fmt_date(row['date'])}", [
                    f"Sign-in: {row['original_sign_in'] or '—'}  →  {row['new_sign_in'] or '—'}",
                    f"Sign-out: {row['original_sign_out'] or '—'}  →  {row['new_sign_out'] or '—'}",
                    f"Reason: {row['reason']}",
                    f"Requested by {row['requested_by']} on {str(row['requested_at'])[:16]}",
                ], tone="amber", badge="Pending")
                ok, why = corrections.can_review(row, me)
                if read_only or not ok:
                    st.caption(why or "Read only.")
                    continue
                note = st.text_input("Note (required to reject)", key=f"appr_note_{row['corr_id']}")
                b1, b2 = st.columns(2)
                if b1.button("Approve", key=f"approve_{row['corr_id']}", icon=":material/check_circle:",
                             width="stretch"):
                    try:
                        corrections.approve(row["corr_id"], me, note)
                        st.toast(f"{row['corr_id']} approved and applied.", icon="✅")
                        st.rerun()
                    except (ValueError, storage.StorageError) as e:
                        st.error(str(e))
                if b2.button("Reject", key=f"danger_reject_{row['corr_id']}", icon=":material/cancel:",
                             width="stretch"):
                    try:
                        corrections.reject(row["corr_id"], me, note)
                        st.toast(f"{row['corr_id']} rejected.", icon="🛑")
                        st.rerun()
                    except (ValueError, storage.StorageError) as e:
                        st.error(str(e))


# =====================================================================
# 5. Activity log (admin)
# =====================================================================
def render_activity_log(me: dict) -> None:
    st.subheader("Activity log")
    st.caption("Everything anybody does in the app: logins, attendance, jobs, customers, "
               "staff accounts, overtime, corrections, settings, reports and exports.")
    now = storage.now()
    c1, c2, c3, c4 = st.columns(4)
    d_from = c1.date_input("From date", now.date() - timedelta(days=7), key="act_from_d", format="DD/MM/YYYY")
    t_from = c2.time_input("From time", time(0, 0), key="act_from_t", step=900)
    d_to = c3.date_input("To date", now.date(), key="act_to_d", format="DD/MM/YYYY")
    t_to = c4.time_input("To time", time(23, 59), key="act_to_t", step=900)
    start = f"{d_from.isoformat()} {t_from.strftime('%H:%M')}:00"
    end = f"{d_to.isoformat()} {t_to.strftime('%H:%M')}:59"
    if end < start:
        st.error("'To' must be after 'From'.")
        return

    users = storage.read_table("users").sort_values("full_name")
    user_labels = users.set_index("user_id")["full_name"].to_dict()
    f1, f2, f3 = st.columns([2, 2, 2])
    cats = f1.multiselect("Categories", activity.ALL_CATEGORIES, key="act_cats", placeholder="All categories")
    people = f2.multiselect("People", list(user_labels), format_func=lambda u: user_labels.get(u, u),
                            key="act_people", placeholder="Everyone")
    search = f3.text_input("Search", key="act_search", placeholder="e.g. J0012, Kwame, overtime")
    try:
        log = activity.read_log(start, end, cats or None, people or None)
    except storage.StorageError as e:
        st.error(str(e))
        return
    if search.strip() and not log.empty:
        needle = search.strip().lower()
        mask = log.apply(lambda col: col.astype(str).str.lower().str.contains(needle, regex=False)).any(axis=1)
        log = log[mask]

    k1, k2, k3 = st.columns(3)
    k1.metric("Entries", len(log))
    k2.metric("People", log["full_name"].nunique() if not log.empty else 0)
    k3.metric("Categories", log["category"].nunique() if not log.empty else 0)

    view = log.rename(columns={"timestamp": "Time", "full_name": "Person", "role": "Role",
                               "category": "Category", "action": "Action", "details": "Details"})
    cols = ["Time", "Person", "Role", "Category", "Action", "Details"]
    if view.empty:
        st.info("No activity in this period.")
    else:
        st.dataframe(view[cols].iloc[::-1], hide_index=True, width="stretch", height=380)

    period = f"{d_from:%d %b %Y} {t_from:%H:%M}  to  {d_to:%d %b %Y} {t_to:%H:%M}"
    filters = []
    if cats:
        filters.append("Categories: " + ", ".join(cats))
    if people:
        filters.append("People: " + ", ".join(user_labels.get(p, p) for p in people))
    if search.strip():
        filters.append(f"Search: '{search.strip()}'")

    def build(opacity, printed_at):
        return pdf_reports.build_pdf(
            title="Activity Log", period=period, printed_by=report_ui.printed_by(),
            printed_at=printed_at, opacity=opacity,
            kpis=[("Entries", len(view)),
                  ("People", view["Person"].nunique() if not view.empty else 0),
                  ("Categories", view["Category"].nunique() if not view.empty else 0)],
            note=" · ".join(filters) if filters else "All activity in the period, oldest first.",
            sections=[{"heading": "", "columns": cols,
                       "rows": view[cols].astype(str).values.tolist() if not view.empty else [],
                       "widths": [1.35, 1.4, 1.1, 1.1, 1.4, 4.0]}],
        )

    report_ui.render_pdf_panel(
        "actlog", "Activity log", build, file_stem="activity_log",
        signature=f"{start}|{end}|{cats}|{people}|{search}|{len(view)}",
    )


# =====================================================================
# 6. Today's overtime overview (manager dashboard)
# =====================================================================
def overtime_today_rows() -> pd.DataFrame:
    ot, staff, att = _overtime_table()
    today = storage.today_str()
    ot = ot[(ot["date"] == today) & (ot["status"] == "Scheduled")]
    names = _names()
    rows = []
    for row in ot.to_dict("records"):
        for uid in attendance.assigned_user_ids(row["ot_id"], staff):
            r = att[(att["overtime_id"] == row["ot_id"]) & (att["user_id"] == uid)]
            r = r.iloc[0].to_dict() if not r.empty else None
            rows.append({
                "Overtime": f"{row['ot_id']} {_hm(row['start_time'])}–{_hm(row['end_time'])}",
                "Worker": names.get(uid, uid),
                "Status": ("Not signed in" if r is None else
                           ("Done" if r["sign_out_time"] else "Working now")),
                "Signed in": _hm(r["sign_in_time"]) if r else "",
                "Hours": round(attendance.overtime_hours(r), 2) if r and r["sign_out_time"] else None,
                "Reason": row["reason"],
            })
    return pd.DataFrame(rows, columns=["Overtime", "Worker", "Status", "Signed in", "Hours", "Reason"])
