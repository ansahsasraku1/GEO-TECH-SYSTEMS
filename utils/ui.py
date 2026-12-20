"""Shared look-and-feel helpers: top bar, background carousel, styles, flash messages."""
import base64
import html
import io
import os

import streamlit as st

import config
from utils import storage

_IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp")


# ---------- Flash messages (shown once after a page reruns) ----------
def flash(message: str, kind: str = "success") -> None:
    st.session_state["_flash"] = (kind, message)


def show_flash() -> None:
    item = st.session_state.pop("_flash", None)
    if item:
        getattr(st, item[0])(item[1])


def inject_styles() -> None:
    """Compatibility wrapper for applying the shared theme."""
    from styles import apply_theme

    apply_theme()


# ---------- Floating top bar: logo, company name, welcome, live clock ----------
@st.cache_data(show_spinner=False)
def _logo_data_uri(path: str, modified: float) -> str:
    from PIL import Image

    with Image.open(path) as im:
        im = im.convert("RGB")
        im.thumbnail((160, 160))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _logo_uri() -> str:
    path = config.LOGO_PATH
    try:
        if os.path.exists(path) and os.path.getsize(path) > 0:
            return _logo_data_uri(path, os.path.getmtime(path))
    except Exception:
        pass
    return ""


def logo_uri() -> str:
    """Company logo as a data URI ("" if the file is missing)."""
    return _logo_uri()


_CLOCK_COMPONENT = st.components.v2.component(
    "geotech_live_clock",
    html='<div class="tb-clock"><span class="tb-date"></span><span class="tb-time"></span></div>',
    css="""
    .tb-clock {
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      padding-left: 1rem;
      border-left: 1px solid #e2e7f0;
      line-height: 1.25;
      white-space: nowrap;
      font-family: "Inter", "Source Sans", "Segoe UI", system-ui, sans-serif;
    }
    .tb-date { color: #5d6a82; font-size: 0.78rem; font-weight: 500; }
    .tb-time { color: #0b3d91; font-size: 1rem; font-weight: 700; font-variant-numeric: tabular-nums; }
    @media (max-width: 767px) {
      .tb-clock { padding-left: 0.6rem; }
      .tb-date { display: none; }
      .tb-time { font-size: 0.85rem; }
    }
    """,
    js="""
    export default function (component) {
      const { parentElement, data } = component
      const dateEl = parentElement.querySelector(".tb-date")
      const timeEl = parentElement.querySelector(".tb-time")
      if (!dateEl || !timeEl || !data) return

      // Start from the server's clock (storage.now(), company timezone) and tick locally.
      dateEl.textContent = data.date
      timeEl.textContent = data.time
      const serverStart = Number(data.epoch_ms)
      const offsetMs = Number(data.offset_min) * 60000
      const clientStart = Date.now()
      const days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
      const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
      const pad = (n) => String(n).padStart(2, "0")

      const tick = () => {
        const t = new Date(serverStart + (Date.now() - clientStart) + offsetMs)  // read with getUTC*
        const h = t.getUTCHours()
        dateEl.textContent = `${days[t.getUTCDay()]}, ${pad(t.getUTCDate())} ${months[t.getUTCMonth()]} ${t.getUTCFullYear()}`
        timeEl.textContent = `${pad(h % 12 || 12)}:${pad(t.getUTCMinutes())}:${pad(t.getUTCSeconds())} ${h < 12 ? "AM" : "PM"}`
      }

      if (parentElement.__gtClockTimer) clearInterval(parentElement.__gtClockTimer)
      parentElement.__gtClockTimer = setInterval(tick, 1000)
      return () => clearInterval(parentElement.__gtClockTimer)
    }
    """,
)


def _live_clock():
    """Live date and time.

    The clock starts from storage.now() (the company timezone) on every run and then
    ticks in the browser, so it needs no server reruns. (A once-per-second server
    fragment could interrupt the first page load after login.)
    """
    t = storage.now()
    offset = t.utcoffset()
    _CLOCK_COMPONENT(
        key="live_clock",
        data={
            "epoch_ms": t.timestamp() * 1000,
            "offset_min": offset.total_seconds() / 60 if offset else 0,
            "date": t.strftime("%a, %d %b %Y"),
            "time": t.strftime("%I:%M:%S %p"),
        },
        width="content",
    )


def top_bar(title: str, subtitle: str):
    """Company header: logo, name, welcome line and the live clock.

    The logo and name render once per run; the clock ticks in the browser.
    The surrounding container (key "topbar") is made sticky by styles.py.
    """
    logo = _logo_uri()
    img = f'<img class="tb-logo" src="{logo}" alt="">' if logo else ""
    st.markdown(
        '<div class="tb">'
        f"{img}"
        '<div class="tb-text">'
        f'<div class="tb-title">{html.escape(title)}</div>'
        f'<div class="tb-sub">{html.escape(subtitle)}</div>'
        "</div>"
        "</div>",
        unsafe_allow_html=True,
    )
    _live_clock()


# ---------- Background carousel ----------
def _carousel_folder() -> str:
    return getattr(config, "CAROUSEL_DIR", os.path.join(str(config.BASE_DIR), "assets", "carousel"))


def _image_files() -> list:
    folder = _carousel_folder()
    os.makedirs(folder, exist_ok=True)
    return sorted(
        os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(_IMAGE_EXT)
    )


@st.cache_data(show_spinner=False)
def _encode_image(path: str, modified: float) -> str:
    """Shrink the picture and return it as text the browser can show. Cached."""
    from PIL import Image

    with Image.open(path) as im:
        im = im.convert("RGB")
        im.thumbnail((1280, 1280))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=65)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def background_carousel() -> None:
    """Pictures fade in and out behind the whole page."""
    opacity = getattr(config, "CAROUSEL_OPACITY", 0.35)
    seconds = getattr(config, "CAROUSEL_SECONDS_PER_IMAGE", 6)

    slides = []
    for path in _image_files():
        try:
            slides.append(_encode_image(path, os.path.getmtime(path)))
        except Exception:
            continue                      # skip any broken picture
    n = len(slides)
    if n == 0:
        return

    total = n * seconds
    slice_pct = 100 / n
    fade = min(5.0, slice_pct / 2)
    keyframes = (
        "@keyframes bgFade {"
        f"0% {{opacity:0;}} {fade:.2f}% {{opacity:{opacity};}} "
        f"{slice_pct:.2f}% {{opacity:{opacity};}} {slice_pct + fade:.2f}% {{opacity:0;}} "
        "100% {opacity:0;}}"
    )
    css = (
        "<style>"
        '[data-testid="stMainBlockContainer"], .block-container {position:relative; z-index:1;}'
        ".bg-carousel {position:fixed; top:0; left:0; width:100vw; height:100vh; "
        "z-index:-1; pointer-events:none; overflow:hidden;}"
        ".bg-carousel .slide {position:absolute; top:0; left:0; width:100%; height:100%; "
        "background-size:cover; background-position:center; opacity:0; "
        f"animation:bgFade {total}s infinite;}}"
        f"{keyframes}"
        "</style>"
    )

    slide_html = ""
    for i, b64 in enumerate(slides):
        if n == 1:
            extra = f"opacity:{opacity}; animation:none;"
        else:
            extra = f"animation-delay:{i * seconds}s;"
        slide_html += (
            f'<div class="slide" style="background-image:url(data:image/jpeg;base64,{b64}); {extra}"></div>'
        )

    st.markdown(css + "\n" + f'<div class="bg-carousel">{slide_html}</div>', unsafe_allow_html=True)