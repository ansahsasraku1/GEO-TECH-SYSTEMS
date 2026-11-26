"""Attendance page link and printable QR code."""
from io import BytesIO
from urllib.parse import urlsplit

import qrcode
import streamlit as st

import config


def attendance_page_url() -> str:
    configured_url = config.ATTENDANCE_APP_URL.strip()
    if configured_url:
        return configured_url

    current_url = st.context.url or ""
    try:
        parts = urlsplit(current_url)
    except ValueError:
        return ""
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        return ""
    return f"{parts.scheme}://{parts.netloc}/Sign_Attendance"


def render_attendance_qr() -> None:
    target = attendance_page_url()
    try:
        parts = urlsplit(target)
    except ValueError:
        st.error("ATTENDANCE_APP_URL must be a valid absolute URL.")
        return
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        st.info(
            "Set ATTENDANCE_APP_URL in config.py or open the app from its shareable "
            "URL to create the attendance QR code."
        )
        return

    qr_image = qrcode.make(target)
    buffer = BytesIO()
    qr_image.save(buffer, format="PNG")
    st.image(buffer.getvalue(), width=210, caption="Scan to open Sign Attendance")
    st.code(target, language=None)

    local_hosts = {"localhost", "127.0.0.1", "::1"}
    if parts.scheme != "https" and parts.hostname not in local_hosts:
        st.warning("Phone location access requires the app to be served over HTTPS.")
    elif parts.hostname in local_hosts:
        st.warning(
            "A localhost QR code works only on this computer. Set ATTENDANCE_APP_URL "
            "to the app's reachable HTTPS address for staff phones."
        )
