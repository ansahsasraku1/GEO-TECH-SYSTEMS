import html
import io
import time
from pathlib import Path

import streamlit as st
from PIL import Image, ImageOps

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
HERO_ADVANCE_SECONDS = 5


@st.cache_data(show_spinner=False)
def _prepare_hero_image(path: str, modified: float) -> bytes:
    with Image.open(path) as image:
        image = ImageOps.fit(
            image.convert("RGB"),
            (1440, 810),
            method=Image.Resampling.LANCZOS,
        )
        output = io.BytesIO()
        image.save(output, format="JPEG", quality=82, optimize=True)
    return output.getvalue()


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


@st.fragment(run_every=HERO_ADVANCE_SECONDS)
def render_hero_banner(
    image_dir: str | Path,
    title: str = "Surveying equipment service and support",
    action_items: list | None = None,
) -> None:
    image_dir = Path(image_dir)
    images = _load_hero_images(image_dir)
    index_key = "hero_banner_index"
    tick_key = "hero_banner_last_tick"
    now = time.monotonic()

    if index_key not in st.session_state:
        st.session_state[index_key] = 0
        st.session_state[tick_key] = now
    elif now - st.session_state.get(tick_key, now) >= HERO_ADVANCE_SECONDS:
        st.session_state[index_key] = (
            st.session_state[index_key] + 1
        ) % max(len(images), 1)
        st.session_state[tick_key] = now

    with st.container(key="hero_banner"):
        if not images:
            with st.container(key="hero_image_area"):
                st.markdown(
                    '<div class="hero-placeholder">'
                    '<strong>Geo-Tech Systems Ltd.</strong>'
                    '<span>Surveying equipment service and support</span>'
                    "</div>",
                    unsafe_allow_html=True,
                )
        else:
            current = st.session_state[index_key] % len(images)
            with st.container(key="hero_image_area"):
                st.image(
                    images[current],
                    width="stretch",
                    alt=f"{title}, image {current + 1} of {len(images)}",
                )
        st.markdown(
            f'<div class="hero-caption">{html.escape(title)}</div>',
            unsafe_allow_html=True,
        )
        if images:
            with st.container(key="hero_dots"):
                dot_columns = st.columns(len(images), gap="small")
                for position, column in enumerate(dot_columns):
                    with column:
                        if st.button(
                            "●" if position == current else "○",
                            key=f"hero_dot_{position}",
                            type="primary" if position == current else "secondary",
                            help=f"Show image {position + 1}",
                            width="stretch",
                        ):
                            st.session_state[index_key] = position
                            st.session_state[tick_key] = time.monotonic()
        if action_items:
            render_tile_grid(
                action_items,
                state_key="landing_actions",
                columns=2,
            )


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
                        on_click = item.get("on_click")
                        if on_click is not None:
                            on_click()
                            continue
                        navigation_path = item.get("navigation_path")
                        if navigation_path is not None:
                            st.session_state["requested_page_path"] = navigation_path
                            st.rerun(scope="app")
                        page = item.get("page")
                        if page is not None:
                            st.switch_page(page)
                        st.rerun()

    return st.session_state[state_key]


def render_company_footer(company_name: str) -> None:
    year = time.localtime().tm_year
    st.markdown(
        f'<div class="company-footer">'
        f'&copy; {year} {html.escape(company_name)} All rights reserved.'
        "</div>",
        unsafe_allow_html=True,
    )
