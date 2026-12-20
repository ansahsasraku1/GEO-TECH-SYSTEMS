"""
mailer.py - Branded company email (HTML template) + Gmail sender + compose page

(Named mailer.py on purpose: a file called email.py would clash with Python's
built-in 'email' package and break smtplib / Streamlit.)

Use in your app:
    from mailer import render_compose_email_page, send_company_email
    render_compose_email_page(user)

    # or from code (e.g. the service reminders):
    ok, msg = send_company_email("customer@x.com", "Subject", "Plain text body...",
                                 sender_name="Esi", sender_role="Reception")

Needs: streamlit  (uses the same [email] block in .streamlit/secrets.toml as reminders.py)
"""

import base64
import hashlib
import html
import json
import re
import smtplib
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

import streamlit as st

from utils import storage

# ==========================================================================
# CONFIG - edit freely
# ==========================================================================
PROJECT_ROOT = Path(__file__).resolve().parent      # use .parent.parent if in a sub-folder
ASSETS_DIR = PROJECT_ROOT / "assets"
COMPANY_NAME = "Geo-Tech Systems Limited"
COMPANY_ADDRESS = "27 Samora Machel Road, Asylum Down, Accra, Ghana"
COMPANY_POBOX = "P. O. Box 14727, Accra"
COMPANY_TEL = "+233-302-245945 / +233-302-226049"
COMPANY_MOB = "+233-244-314606"
COMPANY_EMAIL = "stephen@ghana.com"
COMPANY_WEBSITE = ""                                # e.g. "www.geotech.com.gh" (leave blank to hide)

BRAND_BLUE = "#0b3d91"                              # tweak to match the logo exactly
BRAND_RED = "#d62828"
LOGO_HEIGHT_PX = 64
LOGO_CID = "companylogo"
LOGO_FALLBACKS = ["logo.png", "logo.jpg", "logo.jpeg", "company_logo.png"]   # in assets/


# ==========================================================================
# LOGO
# ==========================================================================
def find_logo_path():
    """Logo uploaded in the Estimate settings, else assets/logo.png etc."""
    settings = storage.read_app_setting("estimate_settings", {})
    names = [settings.get("logo_file", "")] if isinstance(settings, dict) else []
    names += LOGO_FALLBACKS
    for n in names:
        if n and (ASSETS_DIR / n).exists():
            return ASSETS_DIR / n
    return None


def load_logo():
    """Returns (bytes, subtype) or (None, None). subtype is e.g. 'png' / 'jpeg'."""
    p = find_logo_path()
    if not p:
        return None, None
    ext = p.suffix.lower().lstrip(".")
    subtype = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "gif": "gif", "webp": "webp"}.get(ext)
    if not subtype:            # svg is not supported by most email apps
        return None, None
    return p.read_bytes(), subtype


# ==========================================================================
# HTML TEMPLATE  (table layout + inline CSS = works in Gmail / Outlook / phones)
# ==========================================================================
def body_to_html(body: str) -> str:
    """Plain text typed by the receptionist -> safe HTML paragraphs."""
    paragraphs = [p for p in re.split(r"\n\s*\n", body.strip()) if p.strip()]
    out = []
    for p in paragraphs:
        safe = html.escape(p).replace("\n", "<br>")
        safe = re.sub(r"(https?://[^\s<]+)", rf'<a href="\1" style="color:{BRAND_BLUE};">\1</a>', safe)
        out.append(f'<p style="margin:0 0 14px 0;">{safe}</p>')
    return "".join(out)


def build_html(body: str, sender_name: str = "", sender_role: str = "", logo_src: str = "") -> str:
    e = html.escape
    logo_cell = (
        f'<td width="{LOGO_HEIGHT_PX + 20}" valign="middle" style="padding:14px 14px 14px 20px;">'
        f'<img src="{logo_src}" alt="{e(COMPANY_NAME)}" height="{LOGO_HEIGHT_PX}" '
        f'style="display:block;height:{LOGO_HEIGHT_PX}px;width:auto;border:0;"></td>'
        if logo_src else '<td width="20"></td>'
    )
    website = (f' &nbsp;|&nbsp; <a href="https://{e(COMPANY_WEBSITE)}" style="color:{BRAND_BLUE};'
               f'text-decoration:none;">{e(COMPANY_WEBSITE)}</a>') if COMPANY_WEBSITE else ""
    signature = ""
    if sender_name:
        signature = (
            f'<p style="margin:22px 0 0 0;">Kind regards,<br>'
            f'<b style="color:{BRAND_BLUE};">{e(sender_name)}</b>'
            + (f'<br>{e(sender_role)}' if sender_role else "")
            + f'<br>{e(COMPANY_NAME)}</p>'
        )
    year = datetime.now().year
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(COMPANY_NAME)}</title></head>
<body style="margin:0;padding:0;background:#eef1f7;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#eef1f7;">
<tr><td align="center" style="padding:20px 10px;">
  <table role="presentation" width="640" cellpadding="0" cellspacing="0"
         style="width:100%;max-width:640px;background:#ffffff;border:1px solid #d9dfec;">

    <!-- HEADER -->
    <tr><td style="background:#ffffff;">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
        {logo_cell}
        <td valign="middle" style="padding:14px 20px 14px 0;font-family:Arial,Helvetica,sans-serif;">
          <div style="font-size:22px;font-weight:bold;color:{BRAND_BLUE};line-height:1.2;">{e(COMPANY_NAME)}</div>
          <div style="font-size:12px;color:#444444;line-height:1.55;margin-top:4px;">
            {e(COMPANY_ADDRESS)}<br>{e(COMPANY_POBOX)}<br>
            Tel: {e(COMPANY_TEL)} &nbsp;|&nbsp; Mob: {e(COMPANY_MOB)}<br>
            Email: <a href="mailto:{e(COMPANY_EMAIL)}" style="color:{BRAND_BLUE};text-decoration:none;">{e(COMPANY_EMAIL)}</a>{website}
          </div>
        </td>
      </tr></table>
    </td></tr>
    <tr><td height="5" style="background:{BRAND_RED};font-size:0;line-height:0;">&nbsp;</td></tr>
    <tr><td height="3" style="background:{BRAND_BLUE};font-size:0;line-height:0;">&nbsp;</td></tr>

    <!-- BODY -->
    <tr><td style="padding:28px 26px 26px 26px;font-family:Arial,Helvetica,sans-serif;
                   font-size:14.5px;line-height:1.6;color:#222222;">
      {body_to_html(body)}
      {signature}
    </td></tr>

    <!-- FOOTER -->
    <tr><td height="3" style="background:{BRAND_RED};font-size:0;line-height:0;">&nbsp;</td></tr>
    <tr><td align="center" style="background:{BRAND_BLUE};padding:14px 16px;
        font-family:Arial,Helvetica,sans-serif;font-size:12px;line-height:1.6;color:#ffffff;">
      &copy; {year} {e(COMPANY_NAME)}. All rights reserved.<br>
      {e(COMPANY_ADDRESS)} &nbsp;|&nbsp; Tel: {e(COMPANY_MOB)}
    </td></tr>
  </table>
</td></tr></table>
</body></html>"""


def build_plain(body: str, sender_name: str = "", sender_role: str = "") -> str:
    sig = ""
    if sender_name:
        sig = f"\n\nKind regards,\n{sender_name}\n" + (f"{sender_role}\n" if sender_role else "") + COMPANY_NAME
    return (f"{body.strip()}{sig}\n\n--\n{COMPANY_NAME}\n{COMPANY_ADDRESS}\n"
            f"Tel: {COMPANY_TEL} | Mob: {COMPANY_MOB}\n(c) {datetime.now().year} {COMPANY_NAME}. All rights reserved.")


# ==========================================================================
# BUILD + SEND
# ==========================================================================
def _split_addresses(text: str) -> list:
    return [a.strip() for a in re.split(r"[,;\s]+", text or "") if a.strip()]


def validate_email_fields(to: str, subject: str, body: str, cc: str = "") -> list[str]:
    to_list, cc_list = _split_addresses(to), _split_addresses(cc)
    bad = [
        address for address in to_list + cc_list
        if not re.fullmatch(r"[\w.+-]+@[\w-]+\.[\w.-]+", address)
    ]
    errors = []
    if not to_list:
        errors.append("Enter at least one recipient.")
    if bad:
        errors.append(f"Invalid email address: {', '.join(bad)}")
    if not subject.strip():
        errors.append("Enter a subject.")
    elif "\r" in subject or "\n" in subject:
        errors.append("The subject must be a single line.")
    if not body.strip():
        errors.append("The message is empty.")
    return errors


def build_message(from_addr, from_name, to_list, subject, body, sender_name="", sender_role="",
                  cc_list=None, attachments=None) -> EmailMessage:
    """attachments: list of (filename, bytes, mime 'type/subtype')"""
    msg = EmailMessage()
    msg["From"] = f"{from_name} <{from_addr}>"
    msg["To"] = ", ".join(to_list)
    if cc_list:
        msg["Cc"] = ", ".join(cc_list)
    msg["Subject"] = subject
    msg.set_content(build_plain(body, sender_name, sender_role))

    logo_bytes, subtype = load_logo()
    msg.add_alternative(build_html(body, sender_name, sender_role,
                                   logo_src=f"cid:{LOGO_CID}" if logo_bytes else ""), subtype="html")
    if logo_bytes:   # embed the logo inside the HTML part (shows even when images are blocked remotely)
        msg.get_payload()[1].add_related(logo_bytes, maintype="image", subtype=subtype,
                                         cid=f"<{LOGO_CID}>", filename=f"logo.{subtype}",
                                         disposition="inline")
    for fname, data, mime in (attachments or []):
        maintype, _, sub = (mime or "application/octet-stream").partition("/")
        msg.add_attachment(data, maintype=maintype, subtype=sub or "octet-stream", filename=fname)
    return msg


def send_company_email(to, subject, body, sender_name="", sender_role="", cc="", attachments=None):
    """Send a branded email. `to` / `cc` can be 'a@x.com, b@y.com'. Returns (ok, message)."""
    errors = validate_email_fields(to, subject, body, cc)
    if errors:
        return False, "; ".join(errors)
    to_list, cc_list = _split_addresses(to), _split_addresses(cc)
    try:
        cfg = st.secrets["email"]
    except Exception:
        return False, "Email is not configured: add [email] to .streamlit/secrets.toml"
    try:
        msg = build_message(cfg["username"], cfg.get("from_name", COMPANY_NAME), to_list, subject,
                            body, sender_name, sender_role, cc_list, attachments)
        with smtplib.SMTP_SSL(cfg.get("host", "smtp.gmail.com"), int(cfg.get("port", 465)), timeout=30) as s:
            s.login(cfg["username"], cfg["app_password"])
            s.send_message(msg, to_addrs=to_list + cc_list)
        return True, "Email sent."
    except Exception as ex:
        return False, f"Email failed: {ex}"


def preview_html(body, sender_name="", sender_role="") -> str:
    """HTML for on-screen preview (logo as a data URI instead of cid)."""
    logo_bytes, subtype = load_logo()
    src = f"data:image/{subtype};base64," + base64.b64encode(logo_bytes).decode() if logo_bytes else ""
    return build_html(body or "Your message will appear here...", sender_name, sender_role, src)


# ==========================================================================
# STREAMLIT PAGE
# ==========================================================================
def _draft_fingerprint(draft: dict) -> str:
    attachments = [
        {
            "filename": filename,
            "mime": mime,
            "sha256": hashlib.sha256(data).hexdigest(),
        }
        for filename, data, mime in draft["attachments"]
    ]
    values = {
        key: draft[key]
        for key in ("user_id", "sender_name", "sender_role", "to", "cc", "subject", "body")
    }
    values["attachments"] = attachments
    encoded = json.dumps(values, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def render_compose_email_page(user: dict):
    import config as _config

    if not _config.can_send_custom_email(user.get("role", "")):
        st.info("Custom emails are sent by Reception, the Manager and the Workshop.")
        return
    st.subheader("Compose custom email")
    st.caption(
        "Sent through the company Gmail account. Your account name and role "
        "are added to the signature and cannot be changed here."
    )
    if not find_logo_path():
        st.warning("No logo found. Upload one in the Estimate settings, or save it as assets/logo.png.")

    preview_key = "custom_email_preview"
    saved_draft = st.session_state.get(preview_key)
    if saved_draft and saved_draft.get("user_id") != str(user["user_id"]):
        st.session_state.pop(preview_key, None)
        saved_draft = None

    with st.form("compose_custom_email"):
        c1, c2 = st.columns(2)
        to = c1.text_input("To (separate addresses with commas)", key="mail_to")
        cc = c2.text_input("Cc (optional)", key="mail_cc")
        subject = st.text_input("Subject", key="mail_subject")
        body = st.text_area(
            "Message",
            height=240,
            help="The company header, your signature, and footer are added automatically.",
            key="mail_body",
        )
        files = st.file_uploader(
            "Attachments (optional)", accept_multiple_files=True, key="mail_files"
        )
        preview_clicked = st.form_submit_button("Preview email")
        send_clicked = st.form_submit_button(
            "Send previewed email",
            type="primary",
            disabled=not bool(saved_draft),
        )

    attachments = [
        (file.name, file.getvalue(), file.type or "application/octet-stream")
        for file in (files or [])
    ]
    current_draft = {
        "user_id": str(user["user_id"]),
        "sender_name": user["full_name"],
        "sender_role": user["role"],
        "to": to,
        "cc": cc,
        "subject": subject,
        "body": body,
        "attachments": attachments,
    }

    if preview_clicked:
        st.session_state.pop(preview_key, None)
        errors = validate_email_fields(to, subject, body, cc)
        if errors:
            for error in errors:
                st.error(error)
        else:
            current_draft["fingerprint"] = _draft_fingerprint(current_draft)
            st.session_state[preview_key] = current_draft
            st.rerun()
    elif send_clicked:
        saved_draft = st.session_state.get(preview_key)
        if (
            not saved_draft
            or saved_draft.get("user_id") != str(user["user_id"])
            or saved_draft.get("fingerprint") != _draft_fingerprint(current_draft)
        ):
            st.session_state.pop(preview_key, None)
            st.warning("The email changed since preview. Preview it again before sending.")
        else:
            ok, message = send_company_email(
                saved_draft["to"],
                saved_draft["subject"],
                saved_draft["body"],
                saved_draft["sender_name"],
                saved_draft["sender_role"],
                saved_draft["cc"],
                saved_draft["attachments"],
            )
            from reminders import log_send

            log_send(
                "email",
                None,
                saved_draft["to"],
                f"{saved_draft['subject']}\n\n{saved_draft['body']}",
                f"{saved_draft['sender_role']} - {saved_draft['sender_name']}",
                "sent" if ok else "failed",
            )
            (st.success if ok else st.error)(message)
            if ok:
                st.session_state.pop(preview_key, None)

    saved_draft = st.session_state.get(preview_key)
    if saved_draft and saved_draft.get("user_id") == str(user["user_id"]):
        st.divider()
        st.subheader("Email preview")
        st.write(f"**To:** {saved_draft['to']}")
        if saved_draft["cc"]:
            st.write(f"**Cc:** {saved_draft['cc']}")
        st.write(f"**Subject:** {saved_draft['subject']}")
        if saved_draft["attachments"]:
            names = ", ".join(item[0] for item in saved_draft["attachments"])
            st.caption(f"Attachments: {names}")
        st.html(
            preview_html(
                saved_draft["body"],
                saved_draft["sender_name"],
                saved_draft["sender_role"],
            )
        )
        st.caption("Send previewed email sends exactly the message shown above.")


if __name__ == "__main__":      # test:  streamlit run mailer.py
    st.set_page_config(page_title="Send Email", layout="centered")
    render_compose_email_page({
        "user_id": "standalone",
        "full_name": "Test User",
        "role": "Test",
    })
