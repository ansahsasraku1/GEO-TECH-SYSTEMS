import streamlit as st

import config
from mailer import render_compose_email_page
from utils import auth

user = auth.require_role(
    config.ROLE_ADMIN,
    config.ROLE_RECEPTIONIST,
    config.ROLE_MANAGER,
)

st.title("Send Email")
render_compose_email_page(user)
