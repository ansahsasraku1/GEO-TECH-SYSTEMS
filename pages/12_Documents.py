import streamlit as st

import config
import docs_ui
from utils import auth

user = auth.require_role(
    config.ROLE_RECEPTIONIST, config.ROLE_WORKSHOP, config.ROLE_MANAGER,
    config.ROLE_ADMIN, config.ROLE_NATIONAL_SERVICE,
)

st.title("Job cards & waybills")
st.caption("Every job card and waybill printed at Reception is kept here. Search by customer, "
           "filter by month, year or instrument type, and print again.")
docs_ui.render_archive(user)
