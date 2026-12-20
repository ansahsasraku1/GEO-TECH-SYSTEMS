import streamlit as st

from utils import attendance, auth, pdf_reports, report_ui, storage, work_settings

user = auth.require_role()          # any logged-in staff member; shows ONLY their own records

st.title("My Attendance")
st.caption(f"Working hours: {work_settings.describe_hours()}. "
           "If you do not sign out, the system signs you out at closing time.")

today = attendance.today_record(user["user_id"])
if today is None:
    st.info("You have not signed in today yet. Use the 'Sign Attendance' button above.",
            icon=":material/info:")
elif not today["sign_out_time"]:
    late = attendance.late_minutes(today["sign_in_time"])
    st.success(f"You signed in today at {today['sign_in_time']}"
               f"{f' ({late} minutes late)' if late else ''}.", icon=":material/how_to_reg:")
else:
    how = " automatically at closing time" if today.get("sign_out_method") == attendance.METHOD_AUTO else ""
    st.success(f"Today: signed in {today['sign_in_time']} · signed out {today['sign_out_time']}{how}.",
               icon=":material/task_alt:")

upcoming = attendance.overtime_for_user(user["user_id"], from_date=storage.today_str())
if upcoming:
    st.subheader("Your approved overtime")
    for ot in upcoming:
        rec = attendance.overtime_record(user["user_id"], ot["ot_id"])
        if rec and rec["sign_out_time"]:
            state = f"done · {attendance.overtime_hours(rec):.2f} h"
        elif rec:
            state = f"signed in at {rec['sign_in_time'][:5]} · ends automatically"
        else:
            state = "sign in on the Sign Attendance page when it starts"
        st.markdown(
            f"- **{ot['date']} · {ot['start_time'][:5]}–{ot['end_time'][:5]}** — {ot['reason']} "
            f"(_{state}_)"
        )

months = attendance.month_ranges(6)
label = st.selectbox("Month", [m[0] for m in months])
_, start, end = next(m for m in months if m[0] == label)

df = attendance.history(user["user_id"], start, end)
s = attendance.summarize(df)

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Days present", s["present"])
m2.metric("Days absent", s["absent"])
m3.metric("Late arrivals", s["late"])
m4.metric("Hours worked", f"{s['hours']:.1f}")
m5.metric("Overtime hours", f"{s['overtime']:.1f}")

if df.empty:
    st.info("No records for this month yet.")
else:
    st.dataframe(attendance.for_display(df), hide_index=True, width="stretch")

    def build(opacity, printed_at):
        rows = attendance.for_display(df[df["Status"] != "Day off"]).astype(str).values.tolist()
        return pdf_reports.build_pdf(
            title="My Attendance", period=f"{user['full_name']} · {label}",
            printed_by=report_ui.printed_by(), printed_at=printed_at, opacity=opacity,
            kpis=[("Days present", s["present"]), ("Days absent", s["absent"]),
                  ("Late arrivals", s["late"]), ("Hours worked", f"{s['hours']:.1f}"),
                  ("Overtime hours", f"{s['overtime']:.1f}")],
            sections=[{"heading": "", "columns": list(df.columns), "rows": rows,
                       "widths": [1.1, 1.0, 1.4, 0.8, 0.8, 1.4, 0.7, 0.6, 0.8, 2.4]}],
        )

    report_ui.render_pdf_panel("myatt", "My attendance", build, file_stem="my_attendance",
                               signature=f"{label}|{len(df)}")
