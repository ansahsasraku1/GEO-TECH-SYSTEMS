import streamlit as st

import config
from mailer import render_compose_email_page
from utils import auth

# Reception, Manager and Workshop may send custom emails (see config.CUSTOM_EMAIL_ROLES).
user = auth.require_role(*sorted(config.CUSTOM_EMAIL_ROLES))

st.title("Send Email")
render_compose_email_page(user)
