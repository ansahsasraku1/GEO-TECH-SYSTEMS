import streamlit as st
import psycopg2

st.title("Geo-Tech Systems - Supabase Connection")

try:
    conn = psycopg2.connect(
        st.secrets["DATABASE_URL"],
        connect_timeout=15
    )

    cur = conn.cursor()
    cur.execute("SELECT current_database(), current_user;")
    result = cur.fetchone()

    st.success("Connected to Supabase successfully!")

    st.write("Database:", result[0])
    st.write("Connected user:", result[1])

    cur.close()
    conn.close()

except Exception as e:
    st.error("Database connection failed")
    st.exception(e)