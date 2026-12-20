"""GEO-TECH design system: one stylesheet applied to every page.

Brand: white is dominant, blue carries the identity, red is a controlled accent.
Only presentation lives here; no page logic depends on these rules.
"""
import streamlit as st

# ---------- Design tokens ----------
# Brand
BLUE = "#0b3d91"           # logo blue: navigation, headings, primary buttons
BLUE_700 = "#0a347c"
BLUE_800 = "#082d6b"       # hover / pressed
BLUE_50 = "#eef3fb"        # soft tint: hovers, info surfaces
BLUE_100 = "#dbe5f6"
RED = "#d62828"            # logo red: accents, alerts, destructive actions
RED_50 = "#fdeeee"
WHITE = "#ffffff"
# Neutrals
PAGE = "#f5f7fb"
BORDER = "#e2e7f0"
BORDER_STRONG = "#cdd5e3"
TEXT = "#16213a"           # charcoal navy, 15.6:1 on white
TEXT_2 = "#3b4660"         # labels, secondary headings
MUTED = "#5d6a82"          # supporting text, 5.4:1 on white
DISABLED_BG = "#eceff5"
DISABLED_TEXT = "#8a94a8"
# Status
SUCCESS = "#15803d"
WARNING = "#b45309"

FONT_STACK = '"Inter", "Source Sans", "Source Sans Pro", "Segoe UI", system-ui, -apple-system, Arial, sans-serif'


def apply_theme() -> None:
    css = f"""
    <style>
    :root {{
        --gt-blue: {BLUE};
        --gt-blue-700: {BLUE_700};
        --gt-blue-800: {BLUE_800};
        --gt-blue-50: {BLUE_50};
        --gt-blue-100: {BLUE_100};
        --gt-red: {RED};
        --gt-red-50: {RED_50};
        --gt-white: {WHITE};
        --gt-page: {PAGE};
        --gt-border: {BORDER};
        --gt-border-strong: {BORDER_STRONG};
        --gt-text: {TEXT};
        --gt-text-2: {TEXT_2};
        --gt-muted: {MUTED};
        --gt-disabled-bg: {DISABLED_BG};
        --gt-disabled-text: {DISABLED_TEXT};
        --gt-success: {SUCCESS};
        --gt-warning: {WARNING};
        --gt-font: {FONT_STACK};

        --gt-radius-lg: 16px;
        --gt-radius: 12px;
        --gt-radius-sm: 8px;
        --gt-shadow-sm: 0 1px 2px rgba(16, 24, 40, 0.05);
        --gt-shadow: 0 1px 2px rgba(16, 24, 40, 0.04), 0 4px 12px rgba(16, 24, 40, 0.05);
        --gt-shadow-lg: 0 12px 32px rgba(11, 45, 107, 0.14);
        --gt-focus: 0 0 0 3px rgba(11, 61, 145, 0.25);
        --gt-control-h: 2.5rem;
        --gt-ease: 160ms ease;
    }}

    /* =========================================================
       Base
       ========================================================= */
    html, body, .stApp, button, input, textarea, select,
    .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5, .stApp h6 {{
        font-family: var(--gt-font) !important;
    }}

    html {{
        -webkit-text-size-adjust: 100%;
        text-size-adjust: 100%;
    }}

    .stApp {{
        color: var(--gt-text);
        background-color: var(--gt-page);
        line-height: 1.5;
        -webkit-font-smoothing: antialiased;
    }}

    /* Streamlit's own toolbar duplicates the company header. */
    header[data-testid="stHeader"] {{
        display: none;
    }}

    [data-testid="stMainBlockContainer"] {{
        max-width: 1320px;
        margin: 0 auto;
        padding: 0 1.5rem 3rem;
    }}

    /* The element that carries this stylesheet has no visible content: don't let it
       add a row of spacing above the header. (<style> still applies when hidden.) */
    [data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] style) {{
        display: none !important;
    }}

    /* Thin, quiet scrollbars */
    * {{
        scrollbar-width: thin;
        scrollbar-color: var(--gt-border-strong) transparent;
    }}

    ::selection {{
        background-color: var(--gt-blue-100);
    }}

    /* =========================================================
       Typography
       ========================================================= */
    .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5 {{
        color: var(--gt-text);
        letter-spacing: -0.015em;
        line-height: 1.25;
    }}

    .stApp h1 {{
        color: var(--gt-blue);
        font-size: clamp(1.5rem, 3vw, 1.75rem) !important;
        font-weight: 700 !important;
        padding: 0.25rem 0 0.4rem !important;
    }}

    /* Short red accent under each page title */
    .stApp [data-testid="stHeading"] h1::after {{
        content: "";
        display: block;
        width: 40px;
        height: 3px;
        margin-top: 0.55rem;
        background-color: var(--gt-red);
        border-radius: 2px;
    }}

    .stApp h2 {{
        font-size: clamp(1.25rem, 2.6vw, 1.375rem) !important;
        font-weight: 700 !important;
    }}

    .stApp h3 {{
        font-size: clamp(1.05rem, 2.2vw, 1.125rem) !important;
        font-weight: 650 !important;
        padding-top: 0.75rem !important;
    }}

    .stApp h4, .stApp h5 {{
        color: var(--gt-text-2);
        font-size: 1rem !important;
        font-weight: 600 !important;
    }}

    /* Hide the anchor-link icon next to headings: it is noise for staff. */
    [data-testid="stHeaderActionElements"] {{
        display: none !important;
    }}

    [data-testid="stMarkdownContainer"] p,
    [data-testid="stMarkdownContainer"] li {{
        color: var(--gt-text);
        font-size: 0.95rem;
        line-height: 1.6;
    }}

    [data-testid="stMarkdownContainer"] strong {{
        font-weight: 600;
    }}

    [data-testid="stCaptionContainer"],
    [data-testid="stCaptionContainer"] p {{
        color: var(--gt-muted) !important;
        font-size: 0.85rem !important;
        line-height: 1.5 !important;
    }}

    hr {{
        margin: 1.25rem 0 !important;
        border: none !important;
        border-top: 1px solid var(--gt-border) !important;
    }}

    code {{
        color: var(--gt-blue-800);
        background-color: var(--gt-blue-50);
        border-radius: 4px;
    }}

    /* =========================================================
       Header: white, sticky, logo + company + date/clock + nav
       ========================================================= */
    /* Sticky must sit on the wrapper that is a direct child of the (tall) main block;
       the header's own box is only as tall as itself, so sticky there has no effect. */
    [data-testid="stLayoutWrapper"]:has(> .st-key-topbar) {{
        position: sticky;
        top: 0;
        z-index: 99;
    }}

    .st-key-topbar {{
        gap: 0 !important;
        margin-bottom: 0.5rem;
        background-color: var(--gt-white);
        border: 1px solid var(--gt-border);
        border-top: 3px solid var(--gt-blue);
        border-radius: 0 0 var(--gt-radius-lg) var(--gt-radius-lg);
        box-shadow: var(--gt-shadow);
    }}

    .st-key-topbar_row {{
        padding: 0.6rem 1.25rem;
        gap: 1rem !important;
        flex-wrap: nowrap !important;
    }}

    /* Streamlit gives markdown blocks margin-bottom: -1rem, which would clip the header. */
    .st-key-topbar [data-testid="stMarkdownContainer"] {{
        margin-bottom: 0 !important;
    }}

    .st-key-topbar_row > div {{
        flex: 0 0 auto !important;
        width: auto !important;
    }}

    .st-key-topbar_row > div:first-child {{
        flex: 1 1 auto !important;
        min-width: 0;
    }}

    .tb {{
        display: flex;
        align-items: center;
        gap: 0.8rem;
        min-width: 0;
    }}

    .tb-logo {{
        flex: 0 0 auto;
        width: 44px;
        height: 44px;
        padding: 2px;
        object-fit: contain;
        background-color: var(--gt-white);
        border: 1px solid var(--gt-border);
        border-radius: 10px;
    }}

    .tb-text {{
        min-width: 0;
    }}

    .tb-title {{
        overflow: hidden;
        color: var(--gt-blue);
        font-size: 1.05rem;
        font-weight: 700;
        letter-spacing: 0.01em;
        line-height: 1.25;
        text-overflow: ellipsis;
        white-space: nowrap;
    }}

    .tb-sub {{
        overflow: hidden;
        color: var(--gt-muted);
        font-size: 0.82rem;
        line-height: 1.35;
        text-overflow: ellipsis;
        white-space: nowrap;
    }}

    .tb-clock {{
        display: flex;
        flex-direction: column;
        align-items: flex-end;
        padding-left: 1rem;
        border-left: 1px solid var(--gt-border);
        line-height: 1.25;
        white-space: nowrap;
    }}

    .tb-date {{
        color: var(--gt-muted);
        font-size: 0.78rem;
        font-weight: 500;
    }}

    .tb-time {{
        color: var(--gt-blue);
        font-size: 1rem;
        font-weight: 700;
        font-variant-numeric: tabular-nums;
    }}

    /* ---------- Desktop / tablet navigation row ---------- */
    .st-key-main_nav {{
        gap: 0.25rem !important;
        padding: 0.4rem 0.75rem;
        flex-wrap: nowrap !important;
        overflow-x: auto;
        border-top: 1px solid var(--gt-border);
    }}

    .st-key-main_nav > div {{
        flex: 0 0 auto !important;
    }}

    .st-key-main_nav [data-testid="stButton"] button {{
        min-height: 2.25rem;
        padding: 0.35rem 0.8rem;
        font-size: 0.875rem;
        white-space: nowrap;
    }}

    .st-key-main_nav [data-testid="stButton"] button p {{
        font-size: 0.875rem !important;
        white-space: nowrap;
    }}

    .stApp .st-key-main_nav [data-testid="stButton"] button[kind="secondary"] {{
        color: var(--gt-text-2) !important;
        background-color: transparent !important;
        border-color: transparent !important;
        box-shadow: none !important;
    }}

    .stApp .st-key-main_nav [data-testid="stButton"] button[kind="secondary"]:hover {{
        color: var(--gt-blue) !important;
        background-color: var(--gt-blue-50) !important;
    }}

    .st-key-main_nav .st-key-header_log_out,
    .st-key-main_nav .st-key-main_nav_staff_login {{
        margin-left: auto;
    }}

    .stApp .st-key-header_log_out [data-testid="stButton"] button,
    .st-key-header_log_out_mobile [data-testid="stButton"] button {{
        color: var(--gt-red) !important;
        background-color: transparent !important;
        border: 1px solid transparent !important;
    }}

    .stApp .st-key-header_log_out [data-testid="stButton"] button:hover,
    .st-key-header_log_out_mobile [data-testid="stButton"] button:hover {{
        color: var(--gt-red) !important;
        background-color: var(--gt-red-50) !important;
        border-color: #f6c9c9 !important;
    }}

    /* ---------- Mobile menu (popover), shown below 768px ---------- */
    .st-key-mobile_nav {{
        display: none !important;
        flex: 0 0 auto !important;
    }}

    .st-key-mobile_nav [data-testid="stPopover"] button {{
        min-height: 2.5rem;
        padding: 0.4rem 0.7rem;
    }}

    [data-testid="stPopoverBody"] {{
        padding: 0.5rem !important;
        border: 1px solid var(--gt-border) !important;
        border-radius: var(--gt-radius) !important;
        box-shadow: var(--gt-shadow-lg) !important;
    }}

    [data-testid="stPopoverBody"] .st-key-mobile_nav_list {{
        gap: 0.2rem !important;
        min-width: 15rem;
    }}

    [data-testid="stPopoverBody"] .st-key-mobile_nav_list [data-testid="stButton"],
    [data-testid="stPopoverBody"] .st-key-mobile_nav_list [data-testid="stButton"] button {{
        width: 100%;
    }}

    [data-testid="stPopoverBody"] .st-key-mobile_nav_list [data-testid="stButton"] button {{
        justify-content: flex-start !important;
        min-height: 2.75rem;
    }}

    [data-testid="stPopoverBody"] .st-key-mobile_nav_list [data-testid="stButton"] button > div {{
        justify-content: flex-start !important;
        width: 100%;
    }}

    [data-testid="stPopoverBody"] .st-key-mobile_nav_list [data-testid="stButton"] button[kind="secondary"] {{
        color: var(--gt-text) !important;
        background-color: transparent !important;
        border-color: transparent !important;
        box-shadow: none !important;
    }}

    [data-testid="stPopoverBody"] .st-key-mobile_nav_list [data-testid="stButton"] button[kind="primary"] {{
        color: var(--gt-blue) !important;
        background-color: var(--gt-blue-50) !important;
        border-color: var(--gt-blue-100) !important;
        box-shadow: inset 3px 0 0 var(--gt-blue) !important;
    }}

    /* =========================================================
       Buttons
       ========================================================= */
    [data-testid="stButton"] button,
    [data-testid="stFormSubmitButton"] button,
    [data-testid="stDownloadButton"] button,
    [data-testid="stPopover"] > div > button,
    [data-testid="stLinkButton"] a {{
        min-height: var(--gt-control-h);
        height: auto;
        padding: 0.5rem 1rem;
        gap: 0.4rem;
        border-radius: var(--gt-radius-sm) !important;
        font-weight: 600;
        line-height: 1.3;
        white-space: normal;
        transition: background-color var(--gt-ease), color var(--gt-ease),
            border-color var(--gt-ease), box-shadow var(--gt-ease), transform 80ms ease;
    }}

    /* Labels take the button's colour. (Previously forced dark and unreadable on blue.) */
    [data-testid="stButton"] button p,
    [data-testid="stFormSubmitButton"] button p,
    [data-testid="stDownloadButton"] button p,
    [data-testid="stPopover"] button p,
    [data-testid="stPageLink"] p {{
        margin: 0 !important;
        color: inherit !important;
        font-size: 0.9rem !important;
        font-weight: 600 !important;
        line-height: 1.3 !important;
    }}

    [data-testid="stButton"] button:active:not(:disabled),
    [data-testid="stFormSubmitButton"] button:active:not(:disabled),
    [data-testid="stDownloadButton"] button:active:not(:disabled) {{
        transform: translateY(1px);
    }}

    /* 1. Primary */
    .stButton button[kind="primary"],
    .stFormSubmitButton button[kind="primary"],
    .stDownloadButton button[kind="primary"] {{
        color: var(--gt-white) !important;
        background-color: var(--gt-blue) !important;
        border: 1px solid var(--gt-blue) !important;
        box-shadow: 0 1px 2px rgba(11, 61, 145, 0.25);
    }}

    .stButton button[kind="primary"]:hover,
    .stFormSubmitButton button[kind="primary"]:hover,
    .stDownloadButton button[kind="primary"]:hover {{
        background-color: var(--gt-blue-800) !important;
        border-color: var(--gt-blue-800) !important;
    }}

    /* 2./3. Secondary (outline) */
    .stButton button[kind="secondary"],
    .stFormSubmitButton button[kind="secondary"],
    .stDownloadButton button[kind="secondary"],
    [data-testid="stPopover"] > div > button {{
        color: var(--gt-blue) !important;
        background-color: var(--gt-white) !important;
        border: 1px solid var(--gt-border-strong) !important;
        box-shadow: var(--gt-shadow-sm);
    }}

    .stButton button[kind="secondary"]:hover,
    .stFormSubmitButton button[kind="secondary"]:hover,
    .stDownloadButton button[kind="secondary"]:hover,
    [data-testid="stPopover"] > div > button:hover {{
        color: var(--gt-blue-800) !important;
        background-color: var(--gt-blue-50) !important;
        border-color: var(--gt-blue) !important;
    }}

    /* Text / link-style buttons */
    .stButton button[kind="tertiary"] {{
        min-height: 2.25rem;
        padding: 0.35rem 0.6rem;
        color: var(--gt-blue) !important;
        background: transparent !important;
    }}

    .stButton button[kind="tertiary"]:hover {{
        background-color: var(--gt-blue-50) !important;
    }}

    /* 4. Destructive: any button whose key starts with "danger_" */
    button[data-testid*="danger"],
    .stApp [class*="st-key-danger_"] button {{
        color: var(--gt-red) !important;
        background-color: var(--gt-white) !important;
        border: 1px solid #f1b5b5 !important;
    }}
    .stApp [class*="st-key-danger_"] button:hover:not(:disabled) {{
        color: var(--gt-white) !important;
        background-color: var(--gt-red) !important;
        border-color: var(--gt-red) !important;
        box-shadow: 0 4px 12px rgba(214, 40, 40, 0.25) !important;
    }}

    /* 5. Approve / confirm: any button whose key starts with "approve_" */
    .stApp [class*="st-key-approve_"] button {{
        color: var(--gt-white) !important;
        background: linear-gradient(180deg, #189447 0%, {SUCCESS} 100%) !important;
        border: 1px solid {SUCCESS} !important;
        box-shadow: 0 1px 2px rgba(21, 128, 61, 0.3) !important;
    }}
    .stApp [class*="st-key-approve_"] button:hover:not(:disabled) {{
        background: #116b33 !important;
        box-shadow: 0 6px 16px rgba(21, 128, 61, 0.28) !important;
    }}

    /* Lift on hover for every action button */
    .stButton button:hover:not(:disabled),
    .stFormSubmitButton button:hover:not(:disabled),
    .stDownloadButton button:hover:not(:disabled) {{
        transform: translateY(-1px);
    }}
    .stButton button[kind="primary"],
    .stFormSubmitButton button[kind="primary"],
    .stDownloadButton button[kind="primary"] {{
        background-image: linear-gradient(180deg, #1650b5 0%, var(--gt-blue) 100%) !important;
    }}
    .stButton button[kind="primary"]:hover:not(:disabled),
    .stFormSubmitButton button[kind="primary"]:hover:not(:disabled),
    .stDownloadButton button[kind="primary"]:hover:not(:disabled) {{
        background-image: none !important;
        box-shadow: 0 6px 16px rgba(11, 61, 145, 0.28) !important;
    }}

    /* =========================================================
       Cards and badges (overtime, approvals, current record)
       ========================================================= */
    .gt-card {{
        background: var(--gt-white);
        border: 1px solid var(--gt-border);
        border-left: 4px solid var(--gt-blue);
        border-radius: var(--gt-radius);
        padding: 0.75rem 1rem;
        margin: 0.25rem 0 0.6rem;
        box-shadow: var(--gt-shadow-sm);
    }}
    .gt-card-green {{ border-left-color: {SUCCESS}; }}
    .gt-card-amber {{ border-left-color: {WARNING}; background: #fffbf2; }}
    .gt-card-grey  {{ border-left-color: var(--gt-border-strong); background: #fafbfd; }}
    .gt-card-title {{
        display: flex; align-items: center; justify-content: space-between; gap: 0.75rem;
        color: var(--gt-text); font-weight: 700; font-size: 0.98rem; margin-bottom: 0.25rem;
    }}
    .gt-card-line {{ color: var(--gt-text-2); font-size: 0.88rem; line-height: 1.5; }}
    .gt-badge {{
        flex: none; font-size: 0.72rem; font-weight: 700; letter-spacing: 0.02em;
        padding: 0.15rem 0.55rem; border-radius: 999px; text-transform: uppercase;
    }}
    .gt-badge-blue  {{ color: var(--gt-blue); background: var(--gt-blue-50); }}
    .gt-badge-green {{ color: {SUCCESS}; background: #e7f6ec; }}
    .gt-badge-amber {{ color: {WARNING}; background: #fdf0dc; }}
    .gt-badge-grey  {{ color: var(--gt-muted); background: #eef0f4; }}

    /* Approval box on the manager dashboard */
    .st-key-approvals_box {{
        border-color: #f3d19c !important;
        background: linear-gradient(180deg, #fffaf0 0%, #ffffff 60%) !important;
    }}
    /* PDF panel */
    [class*="st-key-pdfpanel_"] {{
        background: linear-gradient(180deg, var(--gt-blue-50) 0%, #ffffff 55%) !important;
        border-color: var(--gt-blue-100) !important;
    }}
    [class*="st-key-pdfpreview_"] img {{
        box-shadow: var(--gt-shadow-lg);
        border-radius: 6px;
    }}

    /* Disabled: clearly inactive, never mistaken for an action */
    [data-testid="stButton"] button:disabled,
    [data-testid="stFormSubmitButton"] button:disabled,
    [data-testid="stDownloadButton"] button:disabled {{
        color: var(--gt-disabled-text) !important;
        background-color: var(--gt-disabled-bg) !important;
        border-color: var(--gt-disabled-bg) !important;
        box-shadow: none !important;
        cursor: not-allowed;
    }}

    button:focus-visible,
    a:focus-visible {{
        outline: none !important;
        box-shadow: var(--gt-focus) !important;
    }}

    a[data-testid="stPageLink-NavLink"] {{
        color: var(--gt-blue) !important;
        background-color: var(--gt-white);
        border: 1px solid var(--gt-border);
        border-radius: var(--gt-radius-sm);
    }}

    /* Reminder toggle shown under the header on staff pages */
    .stApp .st-key-global_reminder_status_toggle [data-testid="stButton"] button {{
        min-height: 2.25rem !important;
        padding: 0.35rem 0.9rem !important;
        color: var(--gt-blue) !important;
        background-color: var(--gt-blue-50) !important;
        border: 1px solid var(--gt-blue-100) !important;
        border-radius: 999px !important;
        box-shadow: none !important;
    }}

    .stApp .st-key-global_reminder_status_toggle [data-testid="stButton"] button:hover {{
        border-color: var(--gt-blue) !important;
    }}

    .st-key-global_reminder_status_toggle button p {{
        font-size: 0.85rem !important;
    }}

    /* =========================================================
       Surfaces: cards, forms, expanders, metrics, tables
       ========================================================= */
    [data-testid="stVerticalBlockBorderWrapper"][data-border="true"],
    [data-testid="stForm"] {{
        background-color: var(--gt-white);
        border: 1px solid var(--gt-border) !important;
        border-radius: var(--gt-radius) !important;
        box-shadow: var(--gt-shadow);
    }}

    [data-testid="stForm"] {{
        padding: 1.25rem 1.35rem;
    }}

    [data-testid="stExpander"] details {{
        background-color: var(--gt-white);
        border: 1px solid var(--gt-border) !important;
        border-radius: var(--gt-radius) !important;
        box-shadow: var(--gt-shadow-sm);
    }}

    [data-testid="stExpander"] summary {{
        padding: 0.8rem 1rem;
        border-radius: var(--gt-radius);
        transition: background-color var(--gt-ease);
    }}

    [data-testid="stExpander"] summary:hover {{
        background-color: var(--gt-blue-50);
    }}

    [data-testid="stExpander"] summary p {{
        color: var(--gt-text) !important;
        font-weight: 600;
    }}

    [data-testid="stMetric"] {{
        min-width: 0;
        padding: 1rem 1.1rem;
        background-color: var(--gt-white);
        border: 1px solid var(--gt-border);
        border-radius: var(--gt-radius);
        box-shadow: var(--gt-shadow);
        position: relative;
        overflow: hidden;
    }}

    [data-testid="stMetric"]::before {{
        content: "";
        position: absolute;
        inset: 0 auto 0 0;
        width: 3px;
        background-color: var(--gt-blue);
    }}

    [data-testid="stMetricLabel"] p {{
        color: var(--gt-muted) !important;
        font-size: 0.75rem !important;
        font-weight: 600 !important;
        letter-spacing: 0.06em;
        text-transform: uppercase;
    }}

    [data-testid="stMetricValue"],
    [data-testid="stMetricValue"] p {{
        color: var(--gt-text) !important;
        font-size: clamp(1.5rem, 2.6vw, 1.85rem) !important;
        font-weight: 700 !important;
        line-height: 1.2 !important;
        font-variant-numeric: tabular-nums;
    }}

    [data-testid="stDataFrame"],
    [data-testid="stTable"] {{
        max-width: 100%;
        overflow: hidden;
        background-color: var(--gt-white);
        border: 1px solid var(--gt-border);
        border-radius: var(--gt-radius);
        box-shadow: var(--gt-shadow-sm);
    }}

    [data-testid="stTable"] table {{
        font-size: 0.875rem;
    }}

    [data-testid="stTable"] th {{
        color: var(--gt-text-2) !important;
        background-color: #f1f4fa !important;
        font-weight: 600;
    }}

    [data-testid="stImage"] img {{
        border-radius: var(--gt-radius-sm);
    }}

    /* =========================================================
       Alerts (info, success, warning, error) and empty states
       ========================================================= */
    [data-testid="stAlertContainer"] {{
        border-radius: 10px !important;
        border: 1px solid transparent;
        border-left-width: 4px !important;
        border-left-style: solid !important;
    }}

    [data-testid="stAlertContainer"]:has([data-testid="stAlertContentInfo"]) {{
        color: var(--gt-text);
        background-color: var(--gt-blue-50) !important;
        border-color: var(--gt-blue-100);
        border-left-color: var(--gt-blue) !important;
    }}

    [data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]) {{
        background-color: #edf7f0 !important;
        border-color: #cfe8d7;
        border-left-color: var(--gt-success) !important;
    }}

    [data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]) {{
        background-color: #fdf5e9 !important;
        border-color: #f4dfbd;
        border-left-color: var(--gt-warning) !important;
    }}

    [data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) {{
        background-color: var(--gt-red-50) !important;
        border-color: #f6c9c9;
        border-left-color: var(--gt-red) !important;
    }}

    [data-testid="stAlertContainer"] p {{
        color: var(--gt-text) !important;
        font-size: 0.9rem;
        line-height: 1.55;
    }}

    [data-testid="stBadge"] {{
        font-weight: 600;
        border-radius: 999px;
    }}

    /* =========================================================
       Tabs
       ========================================================= */
    [data-testid="stTabs"] [role="tablist"] {{
        gap: 0.25rem;
        overflow-x: auto;
        border-bottom: 1px solid var(--gt-border);
    }}

    [data-testid="stTabs"] [data-testid="stTab"] {{
        min-height: 2.6rem;
        padding: 0.5rem 0.9rem;
        color: var(--gt-muted);
        white-space: nowrap;
        border-radius: var(--gt-radius-sm) var(--gt-radius-sm) 0 0;
        transition: background-color var(--gt-ease), color var(--gt-ease);
    }}

    [data-testid="stTabs"] [data-testid="stTab"] p {{
        color: inherit !important;
        font-size: 0.9rem !important;
        font-weight: 600;
    }}

    [data-testid="stTabs"] [data-testid="stTab"]:hover {{
        color: var(--gt-blue);
        background-color: var(--gt-blue-50);
    }}

    [data-testid="stTabs"] [data-testid="stTab"][aria-selected="true"] {{
        color: var(--gt-blue);
        box-shadow: inset 0 -2px 0 var(--gt-blue);
    }}

    /* =========================================================
       Form controls
       ========================================================= */
    [data-testid="stWidgetLabel"] p,
    [data-testid="stWidgetLabel"] label {{
        color: var(--gt-text-2) !important;
        font-size: 0.85rem !important;
        font-weight: 600 !important;
        line-height: 1.4;
    }}

    [data-baseweb="input"],
    [data-baseweb="textarea"],
    [data-baseweb="select"] > div,
    [data-testid="stFileUploaderDropzone"],
    [data-testid="stDateInputField"],
    [data-testid="stNumberInputContainer"] {{
        background-color: var(--gt-white) !important;
        border: 1px solid var(--gt-border-strong) !important;
        border-radius: var(--gt-radius-sm) !important;
        transition: border-color var(--gt-ease), box-shadow var(--gt-ease);
    }}

    [data-baseweb="input"] input,
    [data-baseweb="textarea"] textarea,
    [data-baseweb="base-input"] {{
        color: var(--gt-text) !important;
        background-color: transparent !important;
        font-size: 0.95rem !important;
    }}

    [data-baseweb="input"],
    [data-baseweb="select"] > div {{
        min-height: var(--gt-control-h);
    }}

    [data-baseweb="input"]:hover,
    [data-baseweb="textarea"]:hover,
    [data-baseweb="select"] > div:hover {{
        border-color: #aeb9cd !important;
    }}

    [data-baseweb="input"]:focus-within,
    [data-baseweb="textarea"]:focus-within,
    [data-baseweb="select"] > div:focus-within {{
        border-color: var(--gt-blue) !important;
        box-shadow: var(--gt-focus) !important;
    }}

    [data-testid="stFileUploaderDropzone"] {{
        border-style: dashed !important;
        background-color: #fafbfd !important;
    }}

    input::placeholder,
    textarea::placeholder {{
        color: #8590a6 !important;
        opacity: 1 !important;
    }}

    /* Dropdown menus */
    [data-baseweb="popover"] [role="listbox"],
    [data-baseweb="popover"] ul {{
        border-radius: var(--gt-radius-sm) !important;
        box-shadow: var(--gt-shadow-lg) !important;
    }}

    [role="option"] {{
        font-size: 0.9rem;
    }}

    /* =========================================================
       Section tiles (e.g. Reception sections)
       ========================================================= */
    .st-key-reception_section_grid [data-testid="stVerticalBlockBorderWrapper"][data-border="true"],
    .st-key-active_page_grid [data-testid="stVerticalBlockBorderWrapper"][data-border="true"] {{
        height: 100%;
        padding: 0.75rem;
        transition: border-color var(--gt-ease), box-shadow var(--gt-ease), transform var(--gt-ease);
    }}

    .st-key-reception_section_grid [data-testid="stVerticalBlockBorderWrapper"][data-border="true"]:hover,
    .st-key-active_page_grid [data-testid="stVerticalBlockBorderWrapper"][data-border="true"]:hover {{
        border-color: var(--gt-blue-100) !important;
        box-shadow: var(--gt-shadow-lg);
        transform: translateY(-1px);
    }}

    .st-key-reception_section_grid [data-testid="stVerticalBlockBorderWrapper"][data-border="true"]:has(button[kind="primary"]) {{
        border-color: var(--gt-blue) !important;
        box-shadow: 0 0 0 1px var(--gt-blue), var(--gt-shadow);
    }}

    .st-key-reception_section_grid [data-testid="stButton"] button {{
        width: 100%;
    }}

    /* =========================================================
       Login landing page
       ========================================================= */
    .st-key-landing {{
        margin-top: 0.75rem;
        gap: 1.5rem !important;
    }}

    .gt-hero {{
        position: relative;
        height: 34rem;
        overflow: hidden;
        background-color: var(--gt-blue-800);
        border-radius: var(--gt-radius-lg);
        box-shadow: var(--gt-shadow);
    }}

    /* Slides are stacked; the per-slide crossfade timing is generated in ui_components. */
    .gt-hero .gt-slide {{
        position: absolute;
        inset: 0;
        display: block;
        width: 100%;
        height: 100%;
        object-fit: cover;
        opacity: 0;
    }}

    .gt-hero-overlay {{
        position: absolute;
        inset: 0;
        display: flex;
        flex-direction: column;
        justify-content: flex-end;
        gap: 0.4rem;
        padding: 2rem;
        background: linear-gradient(0deg, rgba(6, 24, 60, 0.86) 0%, rgba(6, 24, 60, 0.45) 40%, rgba(6, 24, 60, 0) 70%);
    }}

    .gt-hero-eyebrow {{
        display: inline-flex;
        align-self: flex-start;
        padding: 0.2rem 0.6rem;
        color: var(--gt-white);
        background-color: var(--gt-red);
        border-radius: 999px;
        font-size: 0.7rem;
        font-weight: 700;
        letter-spacing: 0.12em;
        text-transform: uppercase;
    }}

    .gt-hero-title {{
        max-width: 32rem;
        color: var(--gt-white);
        font-size: clamp(1.4rem, 2.8vw, 2rem);
        font-weight: 700;
        letter-spacing: -0.02em;
        line-height: 1.2;
    }}

    .gt-hero-text {{
        max-width: 30rem;
        color: rgba(255, 255, 255, 0.86);
        font-size: 0.95rem;
        line-height: 1.5;
    }}

    .hero-placeholder {{
        height: 100%;
        background: linear-gradient(135deg, var(--gt-blue-800), var(--gt-blue));
    }}

    /* Carousel dots */
    .st-key-hero_dots {{
        justify-content: center;
        gap: 0.4rem !important;
        margin-top: 0.75rem;
    }}

    .st-key-hero_dots [data-testid="stButton"] button {{
        width: 0.6rem;
        min-width: 0.6rem !important;
        height: 0.6rem !important;
        min-height: 0.6rem !important;
        padding: 0 !important;
        background-color: var(--gt-border-strong) !important;
        border: none !important;
        border-radius: 999px !important;
        box-shadow: none !important;
        transition: width 200ms ease, background-color 200ms ease;
    }}

    .st-key-hero_dots [data-testid="stButton"] button:hover {{
        background-color: #9aa8c2 !important;
    }}

    .st-key-hero_dots [data-testid="stButton"] button p {{
        font-size: 0 !important;
    }}

    /* Login card */
    .st-key-landing_card {{
        gap: 0.75rem !important;
        padding: 2rem 1.75rem;
        background-color: var(--gt-white);
        border: 1px solid var(--gt-border);
        border-top: 4px solid var(--gt-blue);
        border-radius: var(--gt-radius-lg);
        box-shadow: var(--gt-shadow-lg);
    }}

    .st-key-landing_card [data-testid="stMarkdownContainer"] {{
        margin-bottom: 0 !important;
    }}

    .gt-card-brand {{
        display: flex;
        align-items: center;
        gap: 0.75rem;
        margin-bottom: 0.5rem;
    }}

    .gt-card-brand img {{
        width: 52px;
        height: 52px;
        padding: 3px;
        object-fit: contain;
        border: 1px solid var(--gt-border);
        border-radius: 12px;
    }}

    .gt-card-brand span {{
        color: var(--gt-blue);
        font-size: 0.95rem;
        font-weight: 700;
        letter-spacing: 0.02em;
    }}

    .stApp p.gt-card-title {{
        margin: 0.25rem 0 0;
        color: var(--gt-text);
        font-size: 1.5rem;
        font-weight: 700;
        letter-spacing: -0.02em;
    }}

    .stApp p.gt-card-text {{
        margin: 0 0 0.5rem;
        color: var(--gt-muted);
        font-size: 0.92rem;
        line-height: 1.55;
    }}

    .st-key-landing_card [data-testid="stButton"],
    .st-key-landing_card [data-testid="stButton"] button {{
        width: 100%;
    }}

    .st-key-landing_card .st-key-landing_login button {{
        min-height: 2.9rem;
    }}

    .st-key-landing_card .st-key-landing_login button p {{
        font-size: 1rem !important;
    }}

    .stApp .gt-card-note {{
        display: flex;
        gap: 0.5rem;
        align-items: flex-start;
        margin-top: 0.25rem;
        padding: 0.7rem 0.8rem;
        color: var(--gt-text-2);
        background-color: var(--gt-blue-50);
        border-radius: var(--gt-radius-sm);
        font-size: 0.82rem;
        line-height: 1.45;
    }}

    /* =========================================================
       Dialogs
       ========================================================= */
    [data-testid="stDialog"] [role="dialog"] {{
        border-top: 4px solid var(--gt-blue);
        border-radius: var(--gt-radius-lg);
        box-shadow: 0 24px 64px rgba(6, 24, 60, 0.28);
    }}

    [data-testid="stDialog"] [role="dialog"] > div:first-child {{
        font-weight: 700;
    }}

    [data-testid="stDialog"] [data-testid="stVerticalBlock"] {{
        gap: 0.8rem;
    }}

    [data-testid="stDialog"] [data-testid="stForm"] {{
        padding: 0;
        border: none !important;
        box-shadow: none;
    }}

    /* Sidebar (not shown by default, kept consistent) */
    [data-testid="stSidebar"] {{
        background-color: var(--gt-white);
        border-right: 1px solid var(--gt-border);
    }}

    /* Footer */
    .company-footer {{
        margin-top: 2.5rem;
        padding: 1.25rem 0.75rem 0.5rem;
        color: var(--gt-muted);
        border-top: 1px solid var(--gt-border);
        text-align: center;
        font-size: 0.8rem;
    }}

    /* =========================================================
       Tablet (<= 1024px)
       ========================================================= */
    @media (max-width: 1024px) {{
        [data-testid="stMainBlockContainer"] {{
            padding: 0 1rem 2.5rem;
        }}

        /* Let wide column rows (e.g. 5 metrics) wrap instead of squeezing. */
        [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]) {{
            flex-wrap: wrap;
        }}

        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
            min-width: min(100%, 14rem);
        }}

        .gt-hero {{
            height: 26rem;
        }}
    }}

    /* Below 1024px the full nav row no longer fits: switch to the Menu button. */
    @media (max-width: 1023px) {{
        .st-key-main_nav {{
            display: none !important;
        }}

        .st-key-mobile_nav {{
            display: flex !important;
        }}
    }}

    /* Landing: stack photo and sign-in card when side by side would be cramped. */
    @media (max-width: 900px) {{
        .st-key-landing [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
            flex: 1 1 100% !important;
            width: 100% !important;
            min-width: 0 !important;
        }}

        .st-key-landing [data-testid="stHorizontalBlock"] {{
            flex-wrap: wrap !important;
        }}

        .gt-hero {{
            height: 20rem;
        }}
    }}

    /* Touch devices: comfortable tap targets */
    @media (pointer: coarse) {{
        :root {{
            --gt-control-h: 2.75rem;
        }}
    }}

    /* =========================================================
       Phones (<= 767px)
       ========================================================= */
    @media (max-width: 767px) {{
        [data-testid="stMainBlockContainer"] {{
            padding: 0 0.75rem 2rem;
        }}

        .st-key-topbar {{
            margin-left: -0.75rem;
            margin-right: -0.75rem;
            border-left: none;
            border-right: none;
            border-radius: 0 0 var(--gt-radius) var(--gt-radius);
        }}

        .st-key-topbar_row {{
            padding: 0.5rem 0.75rem;
            gap: 0.6rem !important;
        }}

        .st-key-mobile_nav [data-testid="stPopover"] > div > button p {{
            display: none;
        }}

        .tb {{
            gap: 0.6rem;
        }}

        .tb-logo {{
            width: 38px;
            height: 38px;
            border-radius: 8px;
        }}

        .tb-title {{
            font-size: 0.95rem;
        }}

        .tb-sub,
        .tb-date {{
            display: none;
        }}

        .tb-clock {{
            padding-left: 0.6rem;
        }}

        .tb-time {{
            font-size: 0.85rem;
        }}

        [data-testid="stHorizontalBlock"] {{
            gap: 0.75rem;
        }}

        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
            flex: 1 1 100% !important;
            width: 100% !important;
            min-width: 0 !important;
        }}

        /* Metric rows stay two-up on phones: quicker to scan than one long column. */
        [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [data-testid="stMetric"]) > [data-testid="stColumn"] {{
            flex: 1 1 calc(50% - 0.5rem) !important;
            width: calc(50% - 0.5rem) !important;
        }}

        .st-key-reception_section_grid [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
            flex: 1 1 calc(50% - 0.5rem) !important;
            width: calc(50% - 0.5rem) !important;
        }}

        [data-testid="stForm"] {{
            padding: 1rem;
        }}

        [data-testid="stDataFrame"] {{
            overflow-x: auto;
        }}

        [data-testid="stMetric"] {{
            padding: 0.8rem 0.9rem;
        }}

        .st-key-landing {{
            margin-top: 0.5rem;
            gap: 1rem !important;
        }}

        .gt-hero {{
            height: 13rem;
            border-radius: var(--gt-radius);
        }}

        .gt-hero-overlay {{
            padding: 1rem 1.1rem;
        }}

        .gt-hero-text {{
            display: none;
        }}

        .st-key-landing_card {{
            padding: 1.35rem 1.1rem;
        }}

        .gt-card-brand {{
            display: none;
        }}
    }}
    </style>
    """
    st.markdown(css, unsafe_allow_html=True)
    _install_display_helpers()


def _install_display_helpers() -> None:
    from ui_components import install_table_labels

    install_table_labels()
