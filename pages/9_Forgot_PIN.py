import streamlit as st

import config
from reminders import normalize_gh_phone, send_sms
from utils import auth, otp, storage

st.title("Forgot PIN")
st.write(
    "Enter your username to receive a verification code at the phone number "
    "registered to your active account."
)

with st.form("forgot_pin_request"):
    requested_username = st.text_input("Username")
    request_code = st.form_submit_button("Send verification code", type="primary")

if request_code:
    try:
        account = auth.find_active_account(requested_username)
        if account:
            phone = normalize_gh_phone(account["phone"])
            if phone:
                try:
                    otp.request_code(
                        account["username"], "forgot-pin", phone, send_sms
                    )
                except otp.OTPError:
                    pass
        st.session_state["forgot_pin_request_attempted"] = True
    except storage.StorageError:
        st.error("Unable to process the request. Please contact an administrator.")

if st.session_state.get("forgot_pin_request_attempted"):
    st.info(
        "If an active account has a registered phone number and SMS delivery is "
        "available, a code may have been sent. If it does not arrive, ask an "
        "administrator to check the saved number and SMS settings."
    )

with st.form("forgot_pin_complete"):
    recovery_username = st.text_input("Username for PIN recovery")
    recovery_code = st.text_input("Verification code", max_chars=6)
    new_pin = st.text_input(
        "New PIN", type="password", max_chars=config.PIN_MAX_LENGTH
    )
    confirm_pin = st.text_input(
        "Confirm new PIN", type="password", max_chars=config.PIN_MAX_LENGTH
    )
    reset_pin = st.form_submit_button("Reset PIN", type="primary")

if reset_pin:
    if not auth.validate_pin_format(new_pin):
        st.error(
            f"PIN must be {config.PIN_MIN_LENGTH} to {config.PIN_MAX_LENGTH} digits."
        )
    elif new_pin != confirm_pin:
        st.error("The PIN entries do not match.")
    else:
        try:
            account = auth.find_active_account(recovery_username)
            if not account:
                raise otp.OTPError("The username or verification code is invalid or expired.")
            otp.verify_code(
                account["username"], "forgot-pin", recovery_code, consume=True
            )
            auth.set_pin(account["user_id"], account["username"], new_pin)
            st.success("Your PIN was reset. You can now sign in.")
        except (otp.OTPError, storage.StorageError, ValueError):
            st.error(
                "We could not verify the request. Check the username and code, "
                "or request a new code."
            )
