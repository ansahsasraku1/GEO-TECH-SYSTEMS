"""Streamlit panel for branded PDFs: logo opacity, preview with page count, download."""
from __future__ import annotations

import hashlib
import re

import streamlit as st

import config
from utils import activity, pdf_reports, storage, work_settings


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_") or "report"


def printed_by() -> dict:
    return st.session_state.get("user") or {"full_name": "Unknown", "role": ""}


def render_pdf_panel(key: str, title: str, build, *, file_stem: str, signature: str = "",
                     allow_save_default: bool | None = None) -> None:
    """Show logo-opacity control, 'Preview PDF', page previews and a download button.

    build(opacity: float, printed_at: str) -> bytes
    signature: text that changes whenever the report's filters change, so an old
               preview is never shown for new filters.
    """
    user = printed_by()
    if allow_save_default is None:
        allow_save_default = user.get("role") in (config.ROLE_ADMIN, config.ROLE_SUPER_ADMIN)
    defaults = work_settings.branding()

    with st.container(border=True, key=f"pdfpanel_{key}"):
        st.markdown(f"**Print / PDF — {title}**")
        c1, c2 = st.columns([3, 2], vertical_alignment="bottom")
        opacity_pct = c1.slider(
            "Logo watermark transparency (0% = hidden, 100% = solid)",
            0, 60, int(round(defaults["watermark_opacity"] * 100)), step=1,
            key=f"{key}_opacity", format="%d%%",
        )
        if allow_save_default and c2.button(
            "Save as default", key=f"{key}_save_opacity", icon=":material/bookmark:",
            help="Use this transparency for every printed report.", width="stretch",
        ):
            try:
                work_settings.save_branding(opacity_pct / 100)
                st.toast("Default logo transparency saved.", icon="✅")
            except storage.StorageError as e:
                st.error(str(e))

        sig = hashlib.sha1(f"{signature}|{opacity_pct}".encode()).hexdigest()
        state_key = f"{key}_pdf"
        if st.button("Preview PDF", key=f"{key}_build", type="primary",
                     icon=":material/preview:", width="stretch"):
            with st.spinner("Preparing the PDF..."):
                printed_at = storage.now().strftime("%d %b %Y, %I:%M %p")
                try:
                    pdf = build(opacity_pct / 100, printed_at)
                except (storage.StorageError, ValueError) as e:
                    st.error(str(e))
                    return
                except Exception as e:          # never crash the page over a report
                    st.error(f"The PDF could not be prepared ({type(e).__name__}). "
                             "Please try again, or narrow the filters.")
                    return
                st.session_state[state_key] = (sig, pdf, pdf_reports.page_count(pdf))

        ready = st.session_state.get(state_key)
        if not ready:
            st.caption("Press **Preview PDF** to see the pages before printing or downloading.")
            return
        if ready[0] != sig:
            st.info("The filters or transparency changed. Press **Preview PDF** again to refresh.")
            return

        _, pdf, pages = ready
        m1, m2 = st.columns([1, 2], vertical_alignment="center")
        m1.metric("Pages", pages)
        filename = f"{_slug(config.COMPANY_NAME)}_{file_stem}_{storage.today_str()}.pdf"
        if m2.download_button(
            "Download PDF", pdf, file_name=filename, mime="application/pdf",
            key=f"{key}_download", type="primary", icon=":material/download:", width="stretch",
            on_click="ignore",
        ):
            pass
        st.caption("Open the downloaded PDF and press Ctrl + P to print.")

        page = 1
        if pages > 1:
            page = st.number_input(f"Preview page (1–{pages})", 1, pages, 1, key=f"{key}_page")
        image = pdf_reports.preview_images(pdf, [page - 1], scale=1.4)
        if image:
            with st.container(border=True, key=f"pdfpreview_{key}"):
                st.image(image[0], width="stretch", caption=f"Page {page} of {pages}")

        logged = st.session_state.setdefault("_pdf_logged", set())
        if ready[0] not in logged:
            logged.add(ready[0])
            activity.record("Reports & exports", "Prepared PDF", f"{title} ({pages} page(s)).")
