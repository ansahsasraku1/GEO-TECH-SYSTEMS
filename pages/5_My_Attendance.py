import streamlit as st

from utils import attendance, auth

user = auth.require_role()          # any logged-in staff member; shows ONLY their own records

st.title("My Attendance")

today = attendance.today_record(user["user_id"])
if today is None:
    st.info("You have not signed in today yet. Use the 'Sign Attendance' button above.")
elif not today["sign_out_time"]:
    st.success(f"You signed in today at {today['sign_in_time']}.")
else:
    st.success(f"Today: signed in {today['sign_in_time']} · signed out {today['sign_out_time']}.")

months = attendance.month_ranges(6)
label = st.selectbox("Month", [m[0] for m in months])
_, start, end = next(m for m in months if m[0] == label)

df = attendance.history(user["user_id"], start, end)

present = int(df["Status"].isin(["Present", "No sign-out", "Signed in"]).sum()) if not df.empty else 0
absent = int((df["Status"] == "Absent").sum()) if not df.empty else 0
hours = float(df["Hours"].fillna(0).sum()) if not df.empty else 0.0

m1, m2, m3 = st.columns(3)
m1.metric("Days present", present)
m2.metric("Days absent", absent)
m3.metric("Hours worked", f"{hours:.1f}")

if df.empty:
    st.info("No records for this month yet.")
else:
    st.dataframe(df, hide_index=True)