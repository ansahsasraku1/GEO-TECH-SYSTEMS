"""Typography for the whole app, loaded last so it has the final word.

Two typefaces, each with one job:
  * Archivo (a sturdy engineering grotesque): page titles, headings, big numbers.
  * Inter (built for screens): everything people read and click.

Both are stored in static/fonts and served by the app itself, so they load fast and
look the same on every computer and phone, with or without Google Fonts.
Licences: static/fonts/OFL-*.txt (SIL Open Font License 1.1).

Type scale: 15 px base, major third (x1.25):
  12 caption · 13.5 small/label · 15 body · 18.75 h3 · 23.4 h2 · 29-36 h1 · 46+ display
"""

FONT_URL = "app/static/fonts"

LATIN = ("U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,"
         "U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD")
# Latin Extended covers Ghanaian letters such as Ɛ ɛ Ɔ ɔ and the cedi sign ₵.
LATIN_EXT = ("U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,"
             "U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C4,"
             "U+2113,U+2C60-2C7F,U+A720-A7FF")

TEXT = '"Inter", "Segoe UI", system-ui, -apple-system, Arial, sans-serif'
DISPLAY = '"Archivo", "Inter", "Segoe UI", system-ui, sans-serif'

NAVY = "#0a2a66"
INK = "#16213a"
INK_2 = "#3b4660"
MUTED = "#5d6a82"


def _face(family, file, weight, unicode_range, stretch="100%", style="normal"):
    return (f"@font-face {{ font-family: '{family}'; font-style: {style}; font-display: swap; "
            f"font-weight: {weight}; font-stretch: {stretch}; "
            f"src: url('{FONT_URL}/{file}') format('woff2'); unicode-range: {unicode_range}; }}")


def type_css() -> str:
    faces = "\n".join([
        _face("Inter", "inter-latin-opsz-normal.woff2", "100 900", LATIN),
        _face("Inter", "inter-latin-ext-opsz-normal.woff2", "100 900", LATIN_EXT),
        _face("Inter", "inter-latin-opsz-italic.woff2", "100 900", LATIN, style="italic"),
        _face("Archivo", "archivo-latin-standard-normal.woff2", "100 900", LATIN, "62% 125%"),
        _face("Archivo", "archivo-latin-ext-standard-normal.woff2", "100 900", LATIN_EXT, "62% 125%"),
    ])
    return faces + f"""

    /* ---------- base ---------- */
    :root {{ --gt-font: {TEXT}; --gt-font-display: {DISPLAY}; }}
    html, body, .stApp, .stApp button, .stApp input, .stApp textarea, .stApp select,
    .stApp p, .stApp li, .stApp label {{
        font-family: {TEXT} !important;
    }}
    .stApp {{
        font-size: 15px;
        line-height: 1.55;
        color: {INK};
        font-optical-sizing: auto;
        text-rendering: optimizeLegibility;
        -webkit-font-smoothing: antialiased;
        -moz-osx-font-smoothing: grayscale;
    }}
    .stApp [data-testid="stMarkdownContainer"] p,
    .stApp [data-testid="stMarkdownContainer"] li {{
        font-size: 0.97rem; line-height: 1.6;
    }}
    .stApp strong, .stApp b {{ font-weight: 650; }}

    /* ---------- headings: Archivo ---------- */
    .stApp h1, .stApp h2, .stApp h3,
    .stApp h1 span, .stApp h2 span, .stApp h3 span {{
        font-family: {DISPLAY} !important;
        color: {NAVY};
        text-wrap: balance;
    }}
    .stApp [data-testid="stHeading"] h1, .stApp h1 {{
        font-size: clamp(1.75rem, 3vw, 2.25rem) !important;
        font-weight: 800 !important;
        font-stretch: 108%;
        letter-spacing: -0.02em;
        line-height: 1.1 !important;
    }}
    .stApp h2 {{
        font-size: clamp(1.3rem, 2.4vw, 1.46rem) !important;
        font-weight: 750 !important;
        font-stretch: 104%;
        letter-spacing: -0.012em;
        line-height: 1.2 !important;
    }}
    .stApp h3 {{
        font-size: 1.17rem !important;
        font-weight: 700 !important;
        letter-spacing: -0.005em;
        line-height: 1.3 !important;
        color: {INK};
    }}
    .stApp h4, .stApp h5, .stApp h6 {{
        font-family: {TEXT} !important;
        font-size: 1rem !important;
        font-weight: 600 !important;
        letter-spacing: 0;
        color: {INK_2};
    }}

    /* ---------- small text ---------- */
    .stApp [data-testid="stCaptionContainer"],
    .stApp [data-testid="stCaptionContainer"] p,
    .stApp small {{
        font-size: 0.8rem !important; line-height: 1.5; color: {MUTED} !important; letter-spacing: 0;
    }}
    .stApp [data-testid="stWidgetLabel"] p,
    .stApp [data-testid="stWidgetLabel"] label {{
        font-size: 0.875rem !important; font-weight: 550 !important; color: {INK_2} !important;
        letter-spacing: 0; text-transform: none;
    }}
    .stApp input, .stApp textarea {{ font-size: 0.95rem !important; }}
    .stApp input::placeholder, .stApp textarea::placeholder {{ color: #8a94a8; opacity: 1; }}

    /* ---------- controls ---------- */
    .stApp [data-testid="stButton"] button p,
    .stApp [data-testid="stFormSubmitButton"] button p,
    .stApp [data-testid="stDownloadButton"] button p,
    .stApp [data-testid="stPopover"] button p {{
        font-size: 0.9rem !important; font-weight: 600 !important; letter-spacing: 0.005em;
    }}
    .stApp [data-baseweb="tab"] p {{ font-size: 0.92rem !important; font-weight: 600 !important; }}
    .stApp [data-testid="stExpander"] summary p {{ font-size: 0.95rem !important; font-weight: 600 !important; }}

    /* ---------- numbers ---------- */
    .stApp [data-testid="stMetricLabel"] p {{
        font-size: 0.82rem !important; font-weight: 550 !important; color: {MUTED} !important;
        letter-spacing: 0 !important; text-transform: none !important;
    }}
    .stApp [data-testid="stMetricValue"],
    .stApp [data-testid="stMetricValue"] div,
    .stApp [data-testid="stMetricValue"] p {{
        font-family: {DISPLAY} !important;
        font-size: clamp(1.55rem, 2.4vw, 1.95rem) !important;
        font-weight: 800 !important;
        letter-spacing: -0.015em;
        color: {NAVY} !important;
        font-variant-numeric: tabular-nums lining-nums;
    }}
    .stApp table, .tb-time, .gt-chip, .gt-bubble-time, .gt-tile-badge, .gt-badge {{
        font-variant-numeric: tabular-nums lining-nums;
    }}

    /* ---------- labels and badges: sentence case, never shouting ---------- */
    .gt-badge, .gt-hero-eyebrow {{
        text-transform: none !important; letter-spacing: 0.01em !important;
        font-size: 0.75rem !important; font-weight: 650 !important;
    }}

    /* ---------- header ---------- */
    .tb-title {{
        font-family: {DISPLAY} !important; font-weight: 800 !important; font-stretch: 106%;
        letter-spacing: -0.005em; font-size: 1.06rem !important; color: {NAVY} !important;
    }}
    .tb-sub {{ font-size: 0.8rem !important; color: {MUTED} !important; }}
    .tb-time {{ font-family: {DISPLAY} !important; font-weight: 750 !important; }}

    /* ---------- brand pieces (refine sizes set in styles_brand.py) ---------- */
    .gt-flyer-brand, .gt-flyer-brand span {{
        font-family: {DISPLAY} !important; font-weight: 750 !important; font-stretch: 106%;
        font-size: 0.98rem !important; letter-spacing: 0.005em;
    }}
    .gt-bp-title, .gt-flyer-title {{
        font-family: {DISPLAY} !important; font-weight: 850 !important; font-stretch: 112%;
        letter-spacing: -0.025em; line-height: 1.02 !important; text-wrap: balance;
    }}
    .gt-bp-title span:not(.rule), .gt-flyer-title span:not(.rule) {{ font-family: inherit !important; }}
    .gt-flyer-title {{ max-width: 20ch !important; font-size: clamp(2.1rem, 4.2vw, 3.4rem) !important; }}
    .gt-bp-text, .gt-flyer-text {{ font-size: 1rem !important; line-height: 1.6 !important; }}
    .gt-si-title {{ font-family: {DISPLAY} !important; font-weight: 800 !important; font-size: 1.6rem !important; }}
    .gt-tile-title, .gt-thread-name {{ font-family: {DISPLAY} !important; font-weight: 750 !important; }}
    .gt-tile-title {{ font-size: 1.15rem !important; letter-spacing: -0.005em; }}
    .gt-tile-text, .gt-card-line {{ font-size: 0.9rem !important; line-height: 1.5; }}
    .gt-card-title {{ font-family: {DISPLAY} !important; font-weight: 750 !important; font-size: 1rem !important; }}
    .gt-bubble {{ font-size: 0.95rem !important; line-height: 1.5 !important; }}
    .gt-bubble-who {{ font-size: 0.78rem !important; font-weight: 650 !important; }}
    .gt-bubble-time {{ font-size: 0.72rem !important; }}
    .company-footer {{ font-size: 0.8rem; color: {MUTED}; }}
    """
