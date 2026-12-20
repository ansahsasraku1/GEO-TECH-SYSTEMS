import base64
import html
import io
import time
from pathlib import Path

import streamlit as st
from PIL import Image, ImageOps

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
HERO_ADVANCE_SECONDS = 6          # time each photo stays on screen
HERO_FADE_SECONDS = 1.0           # crossfade duration
HERO_MAX_SIZE = (1000, 750)       # 4:3, enough for the hero column at 2x pixel density


@st.cache_data(show_spinner=False)
def _prepare_hero_image(path: str, modified: float) -> str:
    """Crop a carousel picture to 4:3 (never upscaled) and return it as a small JPEG data URI."""
    with Image.open(path) as image:
        image = image.convert("RGB")
        width = min(HERO_MAX_SIZE[0], image.width, int(image.height * 4 / 3))
        size = (max(width, 1), max(int(width * 3 / 4), 1))
        image = ImageOps.fit(image, size, method=Image.Resampling.LANCZOS)
        output = io.BytesIO()
        image.save(output, format="JPEG", quality=72, optimize=True, progressive=True)
    return "data:image/jpeg;base64," + base64.b64encode(output.getvalue()).decode("ascii")


def _load_hero_images(image_dir: Path) -> list:
    if not image_dir.is_dir():
        return []

    images = []
    try:
        paths = sorted(
            path for path in image_dir.iterdir()
            if path.suffix.lower() in IMAGE_EXTENSIONS
        )
    except OSError:
        return []

    for path in paths:
        try:
            images.append(_prepare_hero_image(str(path), path.stat().st_mtime))
        except (OSError, ValueError):
            continue
    return images


def _carousel_css(count: int, start: int) -> str:
    """Keyframes that crossfade `count` slides in the browser, plus matching dot highlights.

    The rotation runs entirely in CSS: no timed server reruns. (A timed fragment that
    outlives the landing page interrupts the first page load after login.) The keyframe
    names include `start`, so choosing a dot restarts the cycle from that photo.
    """
    total = count * HERO_ADVANCE_SECONDS
    show = 100 / count
    fade = min(HERO_FADE_SECONDS / total * 100, show / 2)
    name = f"gtSlide{count}x{start}"
    dot = f"gtDot{count}x{start}"
    rules = [
        f"@keyframes {name} {{ 0% {{opacity:0}} {fade:.3f}% {{opacity:1}} {show:.3f}% {{opacity:1}} "
        f"{show + fade:.3f}% {{opacity:0}} 100% {{opacity:0}} }}",
        # Dots animate width + background-image: the button system pins background-color
        # with !important, which an animation cannot override.
        f"@keyframes {dot} {{ 0%, {show:.3f}% {{width:1.6rem; background-image:linear-gradient(#0b3d91,#0b3d91)}} "
        f"{show + 0.001:.3f}%, 100% {{width:0.6rem; background-image:none}} }}",
        f".gt-hero .gt-slide {{ animation: {name} {total}s linear infinite both; }}",
    ]
    for position in range(count):
        delay = ((position - start) % count) * HERO_ADVANCE_SECONDS
        rules.append(f".gt-hero .gt-slide-{position} {{ animation-delay: {delay}s; }}")
        rules.append(
            f".st-key-hero_dots .st-key-hero_dot_{position} button "
            f"{{ animation: {dot} {total}s step-end infinite; animation-delay: {delay}s; }}"
        )
    rules.append(
        "@media (prefers-reduced-motion: reduce) { .gt-hero .gt-slide { animation: none; opacity: 0; } "
        f".gt-hero .gt-slide-{start} {{ opacity: 1; }} .st-key-hero_dots button {{ animation: none !important; }} }}"
    )
    return "<style>" + "\n".join(rules) + "</style>"


def render_hero_banner(
    image_dir: str | Path,
    title: str = "Surveying equipment service and support",
    eyebrow: str = "",
    text: str = "",
) -> None:
    """Photo carousel with the title laid over the pictures and small dots below.

    Photos crossfade automatically in the browser; clicking a dot restarts the
    rotation from that photo.
    """
    images = _load_hero_images(Path(image_dir))
    index_key = "hero_banner_index"
    start = st.session_state.get(index_key, 0) % max(len(images), 1)

    overlay = '<div class="gt-hero-overlay">'
    if eyebrow:
        overlay += f'<div class="gt-hero-eyebrow">{html.escape(eyebrow)}</div>'
    overlay += f'<div class="gt-hero-title">{html.escape(title)}</div>'
    if text:
        overlay += f'<div class="gt-hero-text">{html.escape(text)}</div>'
    overlay += "</div>"

    if not images:
        st.markdown(
            f'<div class="gt-hero"><div class="hero-placeholder">{overlay}</div></div>',
            unsafe_allow_html=True,
        )
        return

    # Animation rules go in their own (hidden) block; the slides follow.
    st.markdown(_carousel_css(len(images), start), unsafe_allow_html=True)
    slides = "".join(
        f'<img class="gt-slide gt-slide-{position}" src="{uri}" '
        f'alt="{html.escape(f"{title}, image {position + 1} of {len(images)}")}" '
        f'loading="{"eager" if position == start else "lazy"}">'
        for position, uri in enumerate(images)
    )
    st.markdown(f'<div class="gt-hero">{slides}{overlay}</div>', unsafe_allow_html=True)

    if len(images) > 1:
        with st.container(key="hero_dots", horizontal=True, gap="small"):
            for position in range(len(images)):
                if st.button(
                    f"Image {position + 1}",
                    key=f"hero_dot_{position}",
                    type="secondary",
                    help=f"Show image {position + 1}",
                ):
                    st.session_state[index_key] = position
                    st.rerun()


def _open_item(item: dict) -> None:
    """Run an item's action: a callback, a page path, or a page object."""
    on_click = item.get("on_click")
    if on_click is not None:
        on_click()
        return
    navigation_path = item.get("navigation_path")
    if navigation_path is not None:
        st.session_state["requested_page_path"] = navigation_path
        st.rerun(scope="app")
    page = item.get("page")
    if page is not None:
        st.switch_page(page)
    st.rerun()


def open_item(item: dict) -> None:
    """Public wrapper so pages/layouts can trigger a navigation item's action."""
    _open_item(item)


def render_nav_bar(
    items: list,
    *,
    key: str,
    active_label: str | None = None,
    trailing=None,
    horizontal: bool = True,
    show_help: bool = True,
) -> None:
    """A row (or column) of navigation buttons; the item matching active_label is highlighted.

    Item fields used: key, label, optional icon (":material/...:"), description,
    type ("primary" / "secondary" / "tertiary") to force a style, and the action
    fields handled by _open_item. `trailing` is an optional callable rendered last.
    """
    with st.container(
        key=key,
        horizontal=horizontal,
        gap="small",
        vertical_alignment="center" if horizontal else "top",
    ):
        for item in items:
            button_type = item.get("type") or (
                "primary" if item["label"] == active_label else "secondary"
            )
            if st.button(
                item["label"],
                key=f"{key}_{item['key']}",
                type=button_type,
                icon=item.get("icon"),
                help=(item.get("description") or None) if show_help else None,
                width="content" if horizontal else "stretch",
            ):
                _open_item(item)
        if trailing is not None:
            trailing()


def render_tile_grid(
    items: list,
    *,
    state_key: str,
    columns: int = 3,
) -> str:
    if not items:
        return ""

    keys = [item["key"] for item in items]
    if st.session_state.get(state_key) not in keys:
        st.session_state[state_key] = keys[0]

    with st.container(key=f"{state_key}_grid"):
        for start in range(0, len(items), max(columns, 1)):
            row_items = items[start:start + max(columns, 1)]
            row_columns = st.columns(len(row_items), gap="small")
            for item, column in zip(row_items, row_columns):
                with column:
                    with st.container(border=True):
                        active = st.session_state[state_key] == item["key"]
                        clicked = st.button(
                            item["label"],
                            key=f"{state_key}_tile_{item['key']}",
                            type="primary" if active else "secondary",
                            width="stretch",
                        )
                        if item.get("description"):
                            st.caption(item["description"])

                    if clicked:
                        st.session_state[state_key] = item["key"]
                        _open_item(item)

    return st.session_state[state_key]


def render_company_footer(company_name: str) -> None:
    year = time.localtime().tm_year
    st.markdown(
        f'<div class="company-footer">'
        f'&copy; {year} {html.escape(company_name)} All rights reserved.'
        "</div>",
        unsafe_allow_html=True,
    )


# ---------- Readable table headings (display only) ----------
_ACRONYMS = {"id": "ID", "sms": "SMS", "pin": "PIN", "otp": "OTP", "gps": "GPS", "qr": "QR", "url": "URL"}


def pretty_column_label(name: str) -> str:
    """customer_id -> Customer ID. Names that are already readable are returned unchanged."""
    if not isinstance(name, str) or ("_" not in name and not name.islower()):
        return name
    words = [w for w in name.replace("_", " ").split(" ") if w]
    if not words:
        return name
    out = [_ACRONYMS.get(w.lower(), w) for w in words]
    if out[0] == words[0]:
        out[0] = out[0][:1].upper() + out[0][1:]
    return " ".join(out)


def install_table_labels() -> None:
    """Show snake_case DataFrame columns with readable headings in st.dataframe.

    Only the on-screen header label changes (via column_config); the data, the
    column names used by the code and any exports are untouched. Columns the
    caller already configured are left alone.
    """
    if getattr(st.dataframe, "_gt_labels", False):
        return
    original = st.dataframe

    def dataframe(data=None, *args, column_config=None, **kwargs):
        try:
            raw_columns = getattr(data, "columns", None)
            columns = list(raw_columns) if raw_columns is not None else []
            if columns and (column_config is None or isinstance(column_config, dict)):
                config = dict(column_config or {})
                for column in columns:
                    if isinstance(column, str) and column not in config:
                        label = pretty_column_label(column)
                        if label != column:
                            config[column] = label
                column_config = config or column_config
        except Exception:
            pass
        return original(data, *args, column_config=column_config, **kwargs)

    dataframe._gt_labels = True
    dataframe.__doc__ = original.__doc__
    st.dataframe = dataframe
