import streamlit as st

import config
from reminders import normalize_gh_phone, send_sms
from utils import auth, otp, storage

user = auth.require_role()

st.title("My Account")

try:
    account = auth.account_details(user["user_id"], user["username"])
except storage.StorageError as exc:
    st.error(str(exc))
    st.stop()

if account is None:
    st.error("This account is unavailable. Contact an administrator.")
    st.stop()

st.write(f"**Name:** {account['full_name']}")
st.write(f"**Username:** {account['username']}")
st.write(f"**Role:** {account['role']}")
if account["department"]:
    st.write(f"**Department:** {account['department']}")

current_phone = normalize_gh_phone(account["phone"])
if current_phone:
    st.caption(f"Registered phone: ***-***-{current_phone[-4:]}")
else:
    st.warning(
        "No valid phone number is registered. Ask an administrator to add your "
        "initial number before using SMS verification."
    )

st.divider()
st.subheader("Change your PIN")
st.caption("A verification code will be sent to your registered phone.")

with st.form("request_pin_change_code"):
    send_pin_code = st.form_submit_button(
        "Send verification code", type="primary", disabled=not current_phone
    )
if send_pin_code:
    try:
        otp.request_code(
            account["username"], "change-pin", current_phone, send_sms
        )
        st.success("A verification code was sent to your registered phone.")
    except (otp.OTPError, storage.StorageError) as exc:
        st.error(str(exc))

with st.form("complete_pin_change"):
    pin_code = st.text_input("Verification code", max_chars=6)
    new_pin = st.text_input(
        "New PIN",
        type="password",
        max_chars=config.PIN_MAX_LENGTH,
    )
    confirm_pin = st.text_input(
        "Confirm new PIN",
        type="password",
        max_chars=config.PIN_MAX_LENGTH,
    )
    save_pin = st.form_submit_button("Change PIN", type="primary")

if save_pin:
    if not auth.validate_pin_format(new_pin):
        st.error(
            f"PIN must be {config.PIN_MIN_LENGTH} to {config.PIN_MAX_LENGTH} digits."
        )
    elif new_pin != confirm_pin:
        st.error("The PIN entries do not match.")
    elif not current_phone:
        st.error("Ask an administrator to add your phone number first.")
    else:
        try:
            otp.verify_code(
                account["username"], "change-pin", pin_code, consume=True
            )
            auth.set_pin(account["user_id"], account["username"], new_pin)
            st.success("Your PIN was changed.")
        except (otp.OTPError, storage.StorageError, ValueError) as exc:
            st.error(str(exc))

st.divider()
st.subheader("Change your phone number")
st.caption("To protect your account, verification codes go to both numbers.")

with st.form("request_phone_change_codes"):
    proposed_phone = st.text_input(
        "New phone number (Ghana)",
        placeholder="024 123 4567",
    )
    send_phone_codes = st.form_submit_button(
        "Send verification codes", disabled=not current_phone
    )

if send_phone_codes:
    new_phone = normalize_gh_phone(proposed_phone)
    if not new_phone:
        st.error("Enter a valid Ghanaian phone number.")
    elif new_phone == current_phone:
        st.error("The new number must be different from your current number.")
    else:
        try:
            context = {"new_phone": new_phone}
            otp.request_code(
                account["username"],
                "change-phone-current",
                current_phone,
                send_sms,
                context=context,
            )
            otp.request_code(
                account["username"],
                "change-phone-new",
                new_phone,
                send_sms,
                context=context,
            )
            st.success("Codes were sent to your current and new phone numbers.")
        except (otp.OTPError, storage.StorageError) as exc:
            st.error(str(exc))

with st.form("complete_phone_change"):
    current_code = st.text_input("Code sent to your current phone", max_chars=6)
    new_code = st.text_input("Code sent to your new phone", max_chars=6)
    save_phone = st.form_submit_button("Verify and change phone number")

if save_phone:
    if not current_phone:
        st.error("Ask an administrator to add your phone number first.")
    else:
        try:
            current_context = otp.verify_code(
                account["username"],
                "change-phone-current",
                current_code,
                consume=False,
            )
            new_context = otp.verify_code(
                account["username"],
                "change-phone-new",
                new_code,
                consume=False,
            )
            new_phone = current_context.get("new_phone", "")
            if not new_phone or new_phone != new_context.get("new_phone"):
                raise otp.OTPError("Phone verification details do not match. Request new codes.")
            otp.consume_code(
                account["username"], "change-phone-current", current_code
            )
            otp.consume_code(
                account["username"], "change-phone-new", new_code
            )
            auth.set_phone(account["user_id"], account["username"], new_phone)
            st.success("Your phone number was changed.")
            st.rerun()
        except (otp.OTPError, storage.StorageError, ValueError) as exc:
            st.error(str(exc))
