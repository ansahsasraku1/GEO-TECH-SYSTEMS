import streamlit as st

BLUE = "#0b3d91"
BLUE_BORDER = "#174b92"
BLUE_HOVER = "#082f70"
RED = "#d62828"
WHITE = "#ffffff"
HEADER_TEXT = "#eef3fb"
PAGE_BACKGROUND = "#f4f6fa"
TEXT = "#1f2937"
MUTED_TEXT = "#1f2937"
PLACEHOLDER_TEXT = "#4b5563"
BORDER = "#d9dfec"
SOFT_BLUE = "#e9eef6"
SUCCESS = "#216e39"
WARNING = "#8a5b00"
FONT_STACK = 'Arial, Helvetica, "Segoe UI", sans-serif'


def apply_theme() -> None:
    css = f"""
    <style>
    :root {{
        --gt-blue: {BLUE};
        --gt-blue-border: {BLUE_BORDER};
        --gt-blue-hover: {BLUE_HOVER};
        --gt-red: {RED};
        --gt-white: {WHITE};
        --gt-header-text: {HEADER_TEXT};
        --gt-page: {PAGE_BACKGROUND};
        --gt-text: {TEXT};
        --gt-muted: {MUTED_TEXT};
        --gt-placeholder: {PLACEHOLDER_TEXT};
        --gt-border: {BORDER};
        --gt-soft-blue: {SOFT_BLUE};
        --gt-success: {SUCCESS};
        --gt-warning: {WARNING};
        --gt-font: {FONT_STACK};
    }}

    html, body, .stApp, button, input, textarea, select {{
        font-family: var(--gt-font) !important;
    }}

    html {{
        font-size: 16px;
        -webkit-text-size-adjust: 100%;
        text-size-adjust: 100%;
    }}

    .stApp {{
        color: var(--gt-text);
        font-size: 1rem;
        line-height: 1.5;
    }}

    h1, h2, h3, h4, h5, h6 {{
        color: var(--gt-blue);
        font-family: var(--gt-font) !important;
        line-height: 1.25;
        letter-spacing: -0.01em;
    }}

    h1 {{
        font-size: clamp(1.75rem, 4vw, 2rem);
        font-weight: 700;
    }}

    h2 {{
        font-size: clamp(1.45rem, 3.2vw, 1.65rem);
        font-weight: 650;
    }}

    h3 {{
        font-size: clamp(1.2rem, 2.8vw, 1.4rem);
        font-weight: 650;
    }}

    [data-testid="stMarkdownContainer"] p,
    [data-testid="stMarkdownContainer"] li {{
        color: var(--gt-text);
        font-size: 1rem;
        line-height: 1.55;
    }}

    [data-testid="stMarkdownContainer"] p {{
        margin-bottom: 0.7rem;
    }}

    header[data-testid="stHeader"] {{
        background-color: var(--gt-blue);
        border-bottom: 1px solid var(--gt-blue-border);
    }}

    header[data-testid="stHeader"] button,
    header[data-testid="stHeader"] svg {{
        color: var(--gt-white);
        fill: var(--gt-white);
    }}

    [data-testid="stMainBlockContainer"] {{
        max-width: 100%;
        padding: 1rem 1.5rem 2.5rem;
    }}

    .st-key-topbar {{
        position: relative;
        z-index: 1;
        margin-top: 1.75rem;
        padding: 0.7rem 1rem;
        background-color: var(--gt-blue);
        border-bottom: 1px solid var(--gt-blue-border);
        border-radius: 0 0 5px 5px;
        overflow: visible;
    }}

    .tb {{
        display: flex;
        align-items: center;
        gap: 0.85rem;
        flex-wrap: wrap;
        min-height: 52px;
    }}

    .tb-logo {{
        width: 52px;
        height: 52px;
        object-fit: contain;
        background-color: var(--gt-white);
        border: 1px solid var(--gt-border);
        border-radius: 4px;
    }}

    .tb-text {{
        flex: 1 1 200px;
        min-width: 0;
    }}

    .tb-title {{
        color: var(--gt-white);
        font-size: clamp(1.15rem, 2.8vw, 1.35rem);
        font-weight: 700;
        line-height: 1.3;
    }}

    .tb-sub,
    .tb-clock {{
        color: var(--gt-header-text);
        font-size: 0.95rem;
        line-height: 1.4;
    }}

    .tb-clock {{
        margin-left: auto;
        text-align: right;
        font-weight: 600;
    }}

    [data-testid="stVerticalBlockBorderWrapper"][data-border="true"],
    [data-testid="stForm"] {{
        background-color: var(--gt-white);
        border: 1px solid var(--gt-border);
        border-radius: 5px;
    }}

    [data-testid="stForm"] {{
        padding: 1rem;
    }}

    .st-key-login_form {{
        padding: 1.25rem;
    }}

    [data-testid="stMetric"] {{
        min-width: 0;
        padding: 0.85rem;
        background-color: var(--gt-white);
        border: 1px solid var(--gt-border);
        border-radius: 5px;
    }}

    [data-testid="stDataFrame"] {{
        max-width: 100%;
        overflow: hidden;
        background-color: var(--gt-white);
        border: 1px solid var(--gt-border);
        border-radius: 5px;
    }}

    [data-testid="stExpander"] {{
        background-color: var(--gt-white);
        border: 1px solid var(--gt-border);
        border-radius: 5px;
    }}

    [data-testid="stTabs"] button[role="tab"] {{
        color: var(--gt-muted);
        min-height: 2.75rem;
        padding: 0.55rem 0.75rem;
        font-size: 1rem;
        font-weight: 600;
        line-height: 1.3;
    }}

    [data-testid="stTabs"] button[role="tab"][aria-selected="true"] {{
        color: var(--gt-blue);
        border-bottom-color: var(--gt-blue);
    }}

    input, textarea, [data-baseweb="select"] > div {{
        color: var(--gt-text) !important;
        background-color: var(--gt-white) !important;
        border-color: var(--gt-border) !important;
        border-radius: 4px !important;
        font-size: 1rem !important;
        line-height: 1.4 !important;
    }}

    input, [data-baseweb="select"] > div {{
        min-height: 2.75rem;
    }}

    input::placeholder,
    textarea::placeholder {{
        color: var(--gt-placeholder) !important;
        opacity: 1 !important;
    }}

    [data-baseweb="select"] *,
    [role="option"],
    [role="listbox"] {{
        color: var(--gt-text);
        font-size: 1rem;
        line-height: 1.4;
    }}

    [data-testid="stWidgetLabel"] p,
    [data-testid="stWidgetLabel"] label {{
        color: var(--gt-text) !important;
        font-size: 1rem !important;
        font-weight: 600;
        line-height: 1.4;
    }}

    [data-testid="stTooltipIcon"] {{
        color: var(--gt-text);
    }}

    input:focus, textarea:focus, [data-baseweb="select"]:focus-within {{
        border-color: var(--gt-blue) !important;
        outline: 2px solid var(--gt-blue) !important;
        outline-offset: 1px;
    }}

    button:focus-visible, a:focus-visible {{
        outline: 3px solid var(--gt-blue) !important;
        outline-offset: 2px;
    }}

    .stButton button[kind="primary"],
    .stFormSubmitButton button[kind="primary"] {{
        color: var(--gt-white) !important;
        background-color: var(--gt-blue) !important;
        border: 1px solid var(--gt-blue) !important;
        border-radius: 4px !important;
    }}

    .stButton button[kind="primary"]:hover,
    .stFormSubmitButton button[kind="primary"]:hover {{
        background-color: var(--gt-blue-hover) !important;
        border-color: var(--gt-blue-hover) !important;
    }}

    .stButton button[kind="secondary"],
    .stFormSubmitButton button[kind="secondary"] {{
        color: var(--gt-blue) !important;
        background-color: var(--gt-white) !important;
        border: 1px solid var(--gt-blue) !important;
        border-radius: 4px !important;
    }}

    .stButton button[kind="secondary"]:hover,
    .stFormSubmitButton button[kind="secondary"]:hover {{
        color: var(--gt-white) !important;
        background-color: var(--gt-blue) !important;
    }}

    button[data-testid*="danger"] {{
        color: var(--gt-white) !important;
        background-color: var(--gt-red) !important;
        border: 1px solid var(--gt-red) !important;
        border-radius: 4px !important;
    }}

    a[data-testid="stPageLink-NavLink"] {{
        color: var(--gt-blue) !important;
        background-color: var(--gt-white);
        border: 1px solid var(--gt-border);
        border-radius: 4px;
    }}

    [data-testid="stSidebar"] {{
        color: var(--gt-white);
        background-color: var(--gt-blue);
        border-right: 1px solid var(--gt-blue-border);
    }}

    [data-testid="stSidebar"] *,
    [data-testid="stSidebar"] a {{
        color: var(--gt-white);
    }}

    [data-testid="stSidebar"] a[aria-current="page"] {{
        background-color: var(--gt-blue-border);
        border-radius: 4px;
    }}

    [data-testid="stAlert"] {{
        border-radius: 5px;
    }}

    [data-testid="stAlert"] p {{
        color: var(--gt-text);
        font-size: 1rem;
        line-height: 1.5;
    }}

    [data-testid="stBadge"] {{
        font-weight: 600;
        border-radius: 999px;
    }}

    [data-testid="stButton"] button {{
        min-height: 2.75rem;
        height: auto;
        padding: 0.6rem 0.8rem;
        white-space: normal;
        overflow-wrap: anywhere;
        font-size: 1rem;
        font-weight: 600;
        line-height: 1.3;
        text-align: center;
    }}

    [data-testid="stButton"] button p,
    [data-testid="stFormSubmitButton"] button p {{
        margin: 0 !important;
        font-size: 1rem !important;
        font-weight: 600 !important;
        line-height: 1.3 !important;
        text-align: center;
    }}

    [data-testid="stFormSubmitButton"] button {{
        min-height: 2.75rem;
        height: auto;
        padding: 0.6rem 0.8rem;
        white-space: normal;
        font-size: 1rem;
        line-height: 1.3;
    }}

    .st-key-active_page_grid [data-testid="stVerticalBlockBorderWrapper"][data-border="true"],
    .st-key-reception_section_grid [data-testid="stVerticalBlockBorderWrapper"][data-border="true"] {{
        height: 100%;
        min-height: 6.25rem;
        padding: 0.55rem;
    }}

    .st-key-active_page_grid [data-testid="stButton"] button,
    .st-key-reception_section_grid [data-testid="stButton"] button {{
        min-height: 2.9rem;
        padding: 0.55rem 0.65rem;
        text-align: center;
    }}

    .st-key-active_page_grid [data-testid="stCaptionContainer"],
    .st-key-reception_section_grid [data-testid="stCaptionContainer"] {{
        min-height: 2.35rem;
        font-size: 0.95rem;
        line-height: 1.4;
    }}

    .st-key-hero_banner [data-testid="stImage"] img {{
        display: block;
        width: 100%;
        height: 22rem;
        object-fit: cover;
        border: 1px solid var(--gt-border);
        border-radius: 5px;
    }}

    .st-key-hero_image_area {{
        position: relative;
    }}

    .st-key-landing_actions_grid [data-testid="stVerticalBlockBorderWrapper"][data-border="true"] {{
        min-height: 0;
        padding: 0.4rem;
    }}

    .hero-caption {{
        padding: 0.55rem 0.8rem;
        color: var(--gt-white);
        background-color: var(--gt-blue);
        border: 1px solid var(--gt-blue-border);
        border-radius: 0 0 5px 5px;
        font-size: 1rem;
        font-weight: 600;
        line-height: 1.4;
    }}

    .hero-placeholder {{
        display: flex;
        min-height: 18rem;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        gap: 0.5rem;
        padding: 1.5rem;
        color: var(--gt-white);
        background-color: var(--gt-blue);
        border: 1px solid var(--gt-blue-border);
        border-radius: 5px;
        text-align: center;
    }}

    .hero-placeholder strong {{
        font-size: 1.4rem;
        line-height: 1.3;
    }}

    .st-key-hero_dots [data-testid="stHorizontalBlock"] {{
        flex-wrap: nowrap;
    }}

    .st-key-hero_dots [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
        flex: 1 1 0%;
        min-width: 0;
    }}

    .st-key-hero_dots [data-testid="stButton"] button {{
        width: 2rem !important;
        min-width: 2rem !important;
        height: 2rem !important;
        min-height: 2rem !important;
        margin: 0 auto;
        padding: 0;
        border-radius: 50% !important;
        font-size: 0.8rem;
        line-height: 1;
    }}

    .company-footer {{
        margin-top: 1.25rem;
        padding: 0.75rem;
        color: var(--gt-muted);
        border-top: 1px solid var(--gt-border);
        text-align: center;
        font-size: 0.95rem;
        line-height: 1.45;
    }}

    [data-testid="stCaptionContainer"] {{
        color: var(--gt-text) !important;
        font-size: 0.95rem;
        font-weight: 500;
        line-height: 1.45;
    }}

    [data-testid="stCaptionContainer"] p {{
        color: var(--gt-text) !important;
        font-size: 0.95rem !important;
        line-height: 1.45 !important;
    }}

    [data-testid="stCode"] pre,
    [data-testid="stCode"] code {{
        font-size: 0.95rem;
        line-height: 1.5;
    }}

    [data-testid="stMetricLabel"] {{
        color: var(--gt-muted) !important;
        font-size: 0.95rem;
        font-weight: 600;
        line-height: 1.35;
    }}

    [data-testid="stMetricValue"] {{
        color: var(--gt-text);
        font-size: clamp(1.5rem, 3vw, 1.9rem);
        line-height: 1.2;
        font-weight: 650;
    }}

    [data-testid="stDialog"] h1,
    [data-testid="stDialog"] h2,
    [data-testid="stDialog"] h3 {{
        line-height: 1.25;
    }}

    [data-testid="stDialog"] [data-testid="stVerticalBlock"] {{
        gap: 0.75rem;
    }}

    [data-testid="stSidebar"] {{
        font-size: 1rem;
        line-height: 1.45;
    }}

    [data-testid="stSidebar"] button,
    [data-testid="stSidebar"] a {{
        font-size: 1rem;
        font-weight: 600;
        line-height: 1.35;
    }}

    @media (max-width: 640px) {{
        [data-testid="stMainBlockContainer"] {{
            padding: 0.75rem 0.7rem 1.25rem;
        }}

        .tb-title {{
            font-size: 1.15rem;
        }}

        .tb-logo {{
            width: 44px;
            height: 44px;
        }}

        .tb-sub,
        .tb-clock {{
            font-size: 0.9rem;
        }}

        .tb-clock {{
            width: 100%;
            margin-left: 0;
            text-align: left;
        }}

        .st-key-active_page_grid [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
        .st-key-reception_section_grid [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
        .st-key-landing_actions_grid [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
            flex: 1 1 calc(50% - 0.5rem) !important;
            width: calc(50% - 0.5rem) !important;
            min-width: 0 !important;
        }}

        .st-key-hero_banner [data-testid="stImage"] img {{
            height: 12rem;
        }}

        .hero-placeholder {{
            min-height: 12rem;
        }}

        .st-key-hero_dots [data-testid="stHorizontalBlock"] {{
            flex-wrap: nowrap !important;
            gap: 0.25rem;
        }}

        .st-key-hero_dots [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
            flex: 1 1 0% !important;
            width: auto !important;
            min-width: 0 !important;
        }}

        .st-key-hero_dots [data-testid="stButton"] button {{
            width: 1.9rem !important;
            min-width: 1.9rem !important;
            height: 1.9rem !important;
            min-height: 1.9rem !important;
            margin: 0 auto;
            padding: 0;
            border-radius: 50%;
            font-size: 0.75rem;
            line-height: 1;
        }}

        [data-testid="stHorizontalBlock"] {{
            flex-wrap: wrap;
            gap: 0.75rem;
        }}

        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
            flex: 1 1 100% !important;
            width: 100% !important;
            min-width: 0 !important;
        }}

        [data-testid="stDataFrame"] {{
            overflow-x: auto;
        }}

        [data-testid="stForm"] {{
            padding: 0.8rem;
        }}

        [data-testid="stTabs"] button[role="tab"] {{
            padding: 0.5rem 0.6rem;
            font-size: 0.95rem;
        }}

        [data-testid="stButton"] button,
        [data-testid="stFormSubmitButton"] button {{
            min-height: 2.75rem;
            padding: 0.55rem 0.65rem;
            font-size: 0.98rem;
        }}

        .st-key-active_page_grid [data-testid="stVerticalBlockBorderWrapper"][data-border="true"],
        .st-key-reception_section_grid [data-testid="stVerticalBlockBorderWrapper"][data-border="true"] {{
            min-height: 6rem;
            padding: 0.45rem;
        }}

        .st-key-active_page_grid [data-testid="stButton"] button,
        .st-key-reception_section_grid [data-testid="stButton"] button {{
            min-height: 2.75rem;
            padding: 0.5rem;
        }}

        .st-key-active_page_grid [data-testid="stCaptionContainer"],
        .st-key-reception_section_grid [data-testid="stCaptionContainer"] {{
            min-height: 2.2rem;
            font-size: 0.92rem;
        }}
    }}
    </style>
    """
    st.markdown(css, unsafe_allow_html=True)
