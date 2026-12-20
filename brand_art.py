"""GEO-TECH brand artwork: topographic contour lines and the flyer-style hero.

Everything is drawn in code (SVG/CSS), so there are no extra image files to manage.
The photos come from assets/carousel, cropped into circles.
"""
from __future__ import annotations

import base64
import hashlib
import html
import io
import math
import random
from functools import lru_cache
from pathlib import Path

import streamlit as st
from PIL import Image, ImageOps

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
SECONDS_PER_PHOTO = 5


# ---------- topographic contours ----------
def _hill(cx, cy, levels, step, seed, w, h):
    rnd = random.Random(seed)
    ph = [rnd.uniform(0, math.tau) for _ in range(4)]
    amp = [rnd.uniform(0.05, 0.11), rnd.uniform(0.03, 0.07), rnd.uniform(0.02, 0.04)]
    paths = []
    for i in range(1, levels + 1):
        r0 = i * step
        pts = []
        for k in range(0, 49):
            t = k / 48 * math.tau
            wobble = (1 + amp[0] * math.sin(2 * t + ph[0] + i * 0.15)
                      + amp[1] * math.sin(3 * t + ph[1] - i * 0.1)
                      + amp[2] * math.sin(5 * t + ph[2]))
            x = cx + r0 * 1.25 * wobble * math.cos(t)
            y = cy + r0 * wobble * math.sin(t)
            pts.append(f"{x:.0f},{y:.0f}")
        paths.append(f'M{pts[0]}L{" ".join(pts[1:])}Z')
    return paths


@lru_cache(maxsize=8)
def contour_svg(color: str = "#0b3d91", opacity: float = 0.07, w: int = 1600, h: int = 1000,
                seed: int = 7) -> str:
    """A data URI of a topographic-map pattern (no fill, thin lines)."""
    paths = []
    paths += _hill(w * 0.18, h * 0.28, 11, 42, seed, w, h)
    paths += _hill(w * 0.82, h * 0.78, 12, 44, seed + 1, w, h)
    paths += _hill(w * 0.62, h * 0.12, 5, 38, seed + 2, w, h)
    body = "".join(
        f'<path d="{d}" fill="none" stroke="{color}" stroke-opacity="{opacity}" '
        f'stroke-width="{1.6 if n % 5 == 4 else 0.9}"/>'
        for n, d in enumerate(paths)
    )
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
           f'viewBox="0 0 {w} {h}" preserveAspectRatio="xMidYMid slice">{body}</svg>')
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


# ---------- photos ----------
STATIC_DIR = Path(__file__).resolve().parent / "static" / "brand"


def _static_serving() -> bool:
    try:
        return bool(st.get_option("server.enableStaticServing"))
    except Exception:
        return False


@st.cache_data(show_spinner=False)
def _circle_photo(path: str, modified: float, size: int = 440, as_file: bool = True) -> str:
    """A square crop of a carousel photo: a cached file URL, or a data URI fallback."""
    with Image.open(path) as im:
        im = ImageOps.fit(im.convert("RGB"), (size, size), method=Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=76, optimize=True, progressive=True)
    data = buf.getvalue()
    if as_file:
        name = f"circle_{hashlib.sha1(data).hexdigest()[:12]}.jpg"
        try:
            STATIC_DIR.mkdir(parents=True, exist_ok=True)
            target = STATIC_DIR / name
            if not target.exists():
                target.write_bytes(data)
            # Served by Streamlit; the browser downloads it once and keeps it.
            return f"app/static/brand/{name}"
        except OSError:
            pass
    return "data:image/jpeg;base64," + base64.b64encode(data).decode()


def _photos(folder: Path) -> list:
    if not folder.is_dir():
        return []
    out = []
    for p in sorted(folder.iterdir()):
        if p.suffix.lower() in IMAGE_EXTENSIONS:
            try:
                out.append(_circle_photo(str(p), p.stat().st_mtime, as_file=_static_serving()))
            except (OSError, ValueError):
                continue
    return out


def _rotating(images: list, cls: str, alt: str) -> str:
    """Stacked images that crossfade in CSS (each circle cycles its own set)."""
    if not images:
        return ""
    n = len(images)
    total = n * SECONDS_PER_PHOTO
    show = 100 / n
    fade = min(12 / total, show / 3)
    name = f"gtFade_{cls}_{n}"
    css = (f"@keyframes {name}{{0%{{opacity:0}}{fade:.2f}%{{opacity:1}}{show:.2f}%{{opacity:1}}"
           f"{show + fade:.2f}%{{opacity:0}}100%{{opacity:0}}}}"
           f".{cls} img{{animation:{name} {total}s linear infinite both}}")
    css += "".join(f".{cls} img:nth-child({i + 1}){{animation-delay:{i * SECONDS_PER_PHOTO}s}}"
                   for i in range(n))
    if n == 1:
        css = f".{cls} img{{opacity:1}}"
    imgs = "".join(f'<img src="{u}" alt="{html.escape(alt)}" decoding="async">' for u in images)
    _PENDING_CSS.append(css)
    return f"<div class='gt-circle {cls}'>{imgs}</div>"


_PENDING_CSS: list = []


def render_flyer_art(folder: Path, compact: bool = False) -> None:
    """Draw the flyer artwork. Its animation rules go in their own (hidden) block,
    because the theme hides any block that carries a <style> tag."""
    _PENDING_CSS.clear()
    art = flyer_art(folder, compact)
    st.markdown("<style>" + "".join(_PENDING_CSS) + "</style>", unsafe_allow_html=True)
    st.markdown(art, unsafe_allow_html=True)


def flyer_art(folder: Path, compact: bool = False) -> str:
    """The right-hand side of the flyer: photo circles, crosshair ring and accents."""
    photos = _photos(folder)
    big = photos[0::3] or photos
    mid = photos[1::3] or photos
    small = photos[2::3] or photos
    reticle = (
        "<svg class='gt-reticle' viewBox='0 0 200 200' aria-hidden='true'>"
        "<circle cx='100' cy='100' r='96' fill='none' stroke='currentColor' stroke-width='1.5'/>"
        "<circle cx='100' cy='100' r='70' fill='none' stroke='currentColor' stroke-width='0.8' stroke-dasharray='3 5'/>"
        "<line x1='100' y1='0' x2='100' y2='78' stroke='currentColor' stroke-width='1.2'/>"
        "<line x1='100' y1='122' x2='100' y2='200' stroke='currentColor' stroke-width='1.2'/>"
        "<line x1='0' y1='100' x2='78' y2='100' stroke='currentColor' stroke-width='1.2'/>"
        "<line x1='122' y1='100' x2='200' y2='100' stroke='currentColor' stroke-width='1.2'/>"
        "<circle cx='100' cy='100' r='3' fill='currentColor'/></svg>"
    )
    arc = ("<svg class='gt-arc' viewBox='0 0 200 200' aria-hidden='true'>"
           "<path d='M20 100 A80 80 0 0 1 180 100' fill='none' stroke='#d62828' "
           "stroke-width='10' stroke-linecap='round'/></svg>")
    return (
        f"<div class='gt-flyer-art{' compact' if compact else ''}'>"
        f"{arc}{reticle}"
        f"{_rotating(big, 'gt-c-big', 'GEO-TECH surveying equipment')}"
        f"{_rotating(mid, 'gt-c-mid', 'GEO-TECH in the field')}"
        f"{_rotating(small, 'gt-c-small', 'GEO-TECH instruments')}"
        "<span class='gt-dot gt-dot-yellow'></span><span class='gt-dot gt-dot-red'></span>"
        "</div>"
    )
