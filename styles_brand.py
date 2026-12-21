"""Brand layer on top of styles.py: contour background, display type, flyer hero,
home tiles and message bubbles."""
from brand_art import contour_svg

NAVY = "#0a2a66"
BLUE = "#0b3d91"
RED = "#d62828"
YELLOW = "#f2b705"      # instrument yellow from the product photos: accents only
INK = "#16213a"
PAPER = "#f3f6fb"

DISPLAY = '"Archivo", "Inter", "Segoe UI", system-ui, sans-serif'


def brand_css() -> str:
    page_lines = contour_svg("#0b3d91", 0.075)
    flyer_lines = contour_svg("#ffffff", 0.11, seed=11)
    return f"""
    

    /* ---------- every page: paper with faint survey contours ---------- */
    .stApp {{
        background-color: {PAPER} !important;
        background-image: url("{page_lines}") !important;
        background-size: 1600px auto !important;
        background-attachment: fixed !important;
        background-position: center top !important;
    }}

    .stApp [data-testid="stHeading"] h1 {{
        font-family: {DISPLAY} !important;
        font-stretch: 112%;
        font-weight: 850 !important;
        font-size: clamp(1.9rem, 3.6vw, 2.5rem) !important;
        letter-spacing: -0.02em;
        color: {NAVY} !important;
    }}
    .stApp [data-testid="stHeading"] h1::after {{
        width: 56px !important; height: 4px !important;
        background: linear-gradient(90deg, {RED} 0 70%, {YELLOW} 70% 100%) !important;
    }}

    /* Bordered boxes read as paper cards over the contours */
    .stApp [data-testid="stVerticalBlockBorderWrapper"] {{
        background-color: rgba(255, 255, 255, 0.92);
    }}

    /* ---------- flyer hero ---------- */
    .st-key-flyer {{
        position: relative;
        overflow: hidden;
        border-radius: 28px;
        padding: clamp(1.5rem, 4vw, 3.25rem) clamp(1.25rem, 4vw, 3.5rem) !important;
        background-color: {NAVY};
        background-image:
            url("{flyer_lines}"),
            radial-gradient(120% 90% at 85% 40%, #1450b8 0%, {BLUE} 38%, {NAVY} 78%);
        background-size: 1400px auto, cover;
        background-position: center, center;
        box-shadow: 0 30px 60px -28px rgba(10, 42, 102, 0.6);
        color: #fff;
        margin-top: 0.5rem;
    }}
    .st-key-flyer.compact, .st-key-flyer_home {{ }}
    .st-key-flyer [data-testid="stMarkdownContainer"] p,
    .st-key-flyer [data-testid="stCaptionContainer"] {{ color: rgba(255,255,255,0.86) !important; }}

    .gt-flyer-brand {{
        display: flex; align-items: center; gap: 0.7rem; margin-bottom: 1.6rem;
        font-family: {DISPLAY}; font-stretch: 110%; font-weight: 800; letter-spacing: 0.01em;
        font-size: 1rem; color: #fff;
    }}
    .gt-flyer-brand img {{
        height: 42px; width: auto; background: #fff; border-radius: 10px; padding: 5px 8px;
    }}
    .gt-flyer-title {{
        font-family: {DISPLAY}; font-stretch: 115%; font-weight: 900;
        font-size: clamp(2.3rem, 5vw, 4.1rem); line-height: 0.98; letter-spacing: -0.025em;
        color: #fff; margin: 0 0 1.1rem; max-width: 12ch;
    }}
    .gt-flyer-title .rule {{
        display: block; width: 4.5rem; height: 6px; border-radius: 3px; margin-top: 1.1rem;
        background: linear-gradient(90deg, {RED} 0 66%, {YELLOW} 66% 100%);
    }}
    .gt-flyer-text {{
        font-size: 1.06rem; line-height: 1.6; color: rgba(255,255,255,0.86);
        max-width: 42ch; margin-bottom: 1.6rem;
    }}
    .gt-flyer-note {{
        font-size: 0.83rem; color: rgba(255,255,255,0.7); max-width: 46ch; margin-top: 0.4rem;
    }}

    /* buttons on the navy band */
    .stApp .st-key-flyer .stButton button[kind="primary"] {{
        background: {YELLOW} !important; background-image: none !important;
        color: {NAVY} !important; border: 1px solid {YELLOW} !important;
        min-height: 3.1rem; padding: 0.7rem 1.6rem; border-radius: 999px !important;
        box-shadow: 0 10px 24px -10px rgba(242, 183, 5, 0.8) !important;
    }}
    .stApp .st-key-flyer .stButton button[kind="primary"]:hover:not(:disabled) {{
        background: #ffc928 !important;
    }}
    .stApp .st-key-flyer .stButton button[kind="primary"] p,
    .stApp .st-key-flyer .stButton button[kind="primary"] span {{
        color: {NAVY} !important; font-weight: 800 !important;
    }}
    .stApp .st-key-flyer .stButton button[kind="secondary"] p,
    .stApp .st-key-flyer .stButton button[kind="secondary"] span,
    .stApp .st-key-flyer .stButton button[kind="tertiary"] p {{
        color: #fff !important;
    }}
    .stApp .st-key-flyer .stButton button[kind="secondary"] {{
        background: rgba(255,255,255,0.08) !important; color: #fff !important;
        border: 1.5px solid rgba(255,255,255,0.55) !important;
        min-height: 3.1rem; padding: 0.7rem 1.5rem; border-radius: 999px !important;
        box-shadow: none !important;
    }}
    .stApp .st-key-flyer .stButton button[kind="secondary"]:hover:not(:disabled) {{
        background: rgba(255,255,255,0.18) !important; border-color: #fff !important;
    }}
    .stApp .st-key-flyer .stButton button[kind="tertiary"] {{
        color: #fff !important; text-decoration: underline; text-underline-offset: 3px;
    }}
    .stApp .st-key-flyer .stButton button[kind="tertiary"]:hover {{
        background: rgba(255,255,255,0.1) !important;
    }}
    .st-key-flyer [data-testid="stExpander"] details {{
        background: rgba(255,255,255,0.96); border-radius: 14px;
    }}

    /* photo circles */
    .gt-flyer-art {{ position: relative; height: 470px; max-width: 560px; margin-left: auto; }}
    .gt-flyer-art.compact {{ height: 300px; max-width: 420px; }}
    .gt-circle {{
        position: absolute; border-radius: 50%; overflow: hidden;
        border: 8px solid #fff; background: #dfe7f5;
        box-shadow: 0 24px 50px -18px rgba(0, 0, 0, 0.55);
    }}
    .gt-circle img {{
        position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; opacity: 0;
    }}
    .gt-c-big   {{ width: 320px; height: 320px; left: 4%;  top: 70px; }}
    .gt-c-mid   {{ width: 190px; height: 190px; right: 2%; top: 0; border-color: {YELLOW}; }}
    .gt-c-small {{ width: 140px; height: 140px; right: 12%; bottom: 0; }}
    .compact .gt-c-big   {{ width: 210px; height: 210px; left: 6%; top: 46px; }}
    .compact .gt-c-mid   {{ width: 130px; height: 130px; }}
    .compact .gt-c-small {{ width: 96px;  height: 96px; }}
    .gt-reticle {{
        position: absolute; width: 400px; height: 400px; left: calc(4% - 40px); top: 30px;
        color: rgba(255,255,255,0.5); pointer-events: none;
    }}
    .compact .gt-reticle {{ width: 270px; height: 270px; left: calc(6% - 30px); top: 16px; }}
    .gt-arc {{
        position: absolute; width: 250px; height: 250px; right: -40px; top: 150px;
        transform: rotate(35deg); opacity: 0.95;
    }}
    .compact .gt-arc {{ width: 170px; height: 170px; top: 90px; }}
    .gt-dot {{ position: absolute; border-radius: 50%; }}
    .gt-dot-yellow {{ width: 22px; height: 22px; background: {YELLOW}; left: 58%; top: 40px; }}
    .gt-dot-red {{ width: 14px; height: 14px; background: {RED}; left: 2%; bottom: 38px; }}

    /* ---------- landing: one card that fits a laptop screen ---------- */
    .st-key-landing2 {{
        margin-top: 0.75rem;
        background: #fff;
        border-radius: 28px;
        overflow: hidden;
        box-shadow: 0 40px 80px -40px rgba(10, 42, 102, 0.55), 0 0 0 1px #e3e8f2;
    }}
    .st-key-landing2 > [data-testid="stHorizontalBlock"] {{ gap: 0 !important; align-items: stretch; }}
    .st-key-landing2 [data-testid="stColumn"] {{ padding: 0 !important; }}
    /* The columns themselves carry the panels, so both always reach the bottom. */
    .st-key-landing2 [data-testid="stColumn"] {{
        position: relative;
        min-height: clamp(430px, calc(100vh - 140px), 560px);
    }}
    .st-key-landing2 [data-testid="stColumn"]:has(.st-key-brandpanel) {{
        overflow: hidden;
        background-color: {NAVY};
        background-image:
            url("{flyer_lines}"),
            radial-gradient(110% 100% at 90% 90%, #1655c2 0%, {BLUE} 40%, {NAVY} 80%);
        background-size: 1200px auto, cover;
    }}
    .st-key-landing2 [data-testid="stColumn"]:has(.st-key-signin) {{
        display: flex; flex-direction: column; justify-content: center; background: #fff;
    }}
    .st-key-brandpanel {{
        position: static;
        padding: clamp(1.4rem, 2.6vw, 2.25rem) !important;
        color: #fff;
        background: transparent;
    }}
    .gt-bp-title {{
        font-family: {DISPLAY}; font-stretch: 112%; font-weight: 900;
        font-size: clamp(1.9rem, 3.2vw, 2.9rem); line-height: 1.02; letter-spacing: -0.02em;
        color: #fff; max-width: 13ch; margin: 0 0 0.9rem;
    }}
    .gt-bp-title .rule {{
        display: block; width: 4rem; height: 5px; border-radius: 3px; margin-top: 0.9rem;
        background: linear-gradient(90deg, {RED} 0 66%, {YELLOW} 66% 100%);
    }}
    .gt-bp-text {{
        font-size: 0.98rem; line-height: 1.55; color: rgba(255,255,255,0.84); max-width: 30ch;
    }}
    /* the photo cluster sits in the lower-right corner of the brand panel */
    .st-key-brandpanel .gt-flyer-art {{
        position: absolute; right: 1.25rem; bottom: 1rem;
        width: 360px; height: 300px; max-width: none; margin: 0; z-index: 0;
    }}
    .st-key-brandpanel .gt-c-big   {{ width: 210px; height: 210px; left: 40px; top: 60px; }}
    .st-key-brandpanel .gt-c-mid   {{ width: 128px; height: 128px; right: 0; left: auto; top: 10px; }}
    .st-key-brandpanel .gt-c-small {{ width: 92px;  height: 92px;  right: 34px; left: auto; bottom: 0; top: auto; }}
    .st-key-brandpanel .gt-reticle {{ width: 290px; height: 290px; left: -1px; top: 20px; }}
    .st-key-brandpanel .gt-arc {{ width: 170px; height: 170px; right: -36px; top: 96px; }}
    .st-key-brandpanel .gt-dot-yellow {{ left: 20px; top: 30px; }}
    .st-key-brandpanel .gt-dot-red {{ left: 6px; bottom: 30px; }}
    .st-key-brandpanel [data-testid="stElementContainer"] {{ position: relative; z-index: 1; }}
    .st-key-brandpanel [data-testid="stElementContainer"]:has(.gt-flyer-art) {{ position: static; }}

    .st-key-signin {{
        padding: clamp(1.25rem, 2.4vw, 2rem) clamp(1.25rem, 3vw, 2.5rem) !important;
        gap: 0.6rem !important;
    }}
    .st-key-signin [data-testid="stForm"] {{ border: none !important; padding: 0 !important; background: transparent; }}
    .st-key-signin [data-testid="stForm"] [data-testid="stVerticalBlock"] {{ gap: 0.55rem; }}
    .gt-nowrap {{ white-space: nowrap; }}
    .gt-si-title {{
        font-family: {DISPLAY}; font-stretch: 108%; font-weight: 850; font-size: 1.7rem;
        color: {NAVY}; letter-spacing: -0.01em;
    }}
    .gt-si-text {{ color: #5d6a82; font-size: 0.95rem; margin: 0.15rem 0 0.4rem; }}
    .st-key-signin .stFormSubmitButton button[kind="primary"] {{
        min-height: 3rem; font-size: 1rem; border-radius: 12px !important;
    }}
    .st-key-signin [data-testid="stTextInputRootElement"] {{ min-height: 2.9rem; border-radius: 10px; }}
    .st-key-signin_links {{ justify-content: space-between; align-items: center; }}
    .gt-loc {{
        font-size: 0.85rem; line-height: 1.45; color: #3b4660;
        background: #eef3fb; border-radius: 10px; padding: 0.55rem 0.75rem; margin: 0.25rem 0;
    }}
    .gt-loc.ok {{ background: #e7f6ec; color: #135c30; }}
    .gt-loc.warn {{ background: #fdf3e3; color: #8a4b08; }}

    @media (max-width: 1100px) {{
        .st-key-brandpanel .gt-flyer-art {{ transform: scale(0.82); transform-origin: right bottom; }}
    }}
    @media (max-width: 900px) {{
        .st-key-landing2 [data-testid="stColumn"] {{ min-height: 0; }}
        .st-key-brandpanel {{ padding-bottom: 1.5rem !important; }}
        .st-key-brandpanel .gt-flyer-art {{ display: none; }}
        .gt-bp-title {{ font-size: 1.9rem; }}
    }}

    /* status chips on the home flyer */
    .gt-chips {{ display: flex; flex-wrap: wrap; gap: 0.6rem; margin: 0.2rem 0 0.4rem; }}
    .gt-chip {{
        display: inline-flex; align-items: center; gap: 0.5rem;
        padding: 0.5rem 0.9rem; border-radius: 999px; font-size: 0.9rem; font-weight: 600;
        background: rgba(255,255,255,0.12); color: #fff; border: 1px solid rgba(255,255,255,0.28);
    }}
    .gt-chip b {{ color: {YELLOW}; font-weight: 800; }}
    .gt-chip.alert {{ background: {RED}; border-color: {RED}; }}
    .gt-chip.alert b {{ color: #fff; }}

    /* ---------- home tiles: the whole card is the button ---------- */
    [class*="st-key-tile_"] {{
        position: relative;
        background: #fff;
        border: 1px solid #dfe5f0;
        border-radius: 20px;
        padding: 1.25rem 1.25rem 1.1rem !important;
        min-height: 170px;
        transition: transform 140ms ease, box-shadow 140ms ease, border-color 140ms ease;
        box-shadow: 0 1px 2px rgba(16,24,40,0.04);
        overflow: hidden;
    }}
    [class*="st-key-tile_"]:hover {{
        transform: translateY(-3px);
        border-color: {BLUE};
        box-shadow: 0 18px 36px -18px rgba(11, 61, 145, 0.45);
    }}
    [class*="st-key-tile_"]::after {{
        content: ""; position: absolute; right: -40px; bottom: -40px; width: 130px; height: 130px;
        border-radius: 50%; border: 14px solid rgba(11, 61, 145, 0.05); pointer-events: none;
    }}
    .gt-tile-icon {{
        width: 52px; height: 52px; border-radius: 50%; display: grid; place-items: center;
        background: {NAVY}; color: #fff; margin-bottom: 0.9rem;
        box-shadow: inset 0 0 0 3px rgba(255,255,255,0.15);
    }}
    .gt-tile-icon span {{ font-family: "Material Symbols Rounded" !important; font-size: 26px; line-height: 1;
        font-weight: normal; font-style: normal; letter-spacing: normal; text-transform: none;
        white-space: nowrap; direction: ltr; -webkit-font-feature-settings: "liga"; font-feature-settings: "liga"; }}
    .gt-tile-title {{
        font-family: {DISPLAY}; font-stretch: 108%; font-weight: 800; font-size: 1.18rem;
        color: {INK}; margin-bottom: 0.25rem; display: flex; align-items: center; gap: 0.5rem;
    }}
    .gt-tile-badge {{
        font-family: "Inter", sans-serif; font-size: 0.75rem; font-weight: 800; color: #fff;
        background: {RED}; border-radius: 999px; padding: 0.1rem 0.5rem;
    }}
    .gt-tile-text {{ color: #5d6a82; font-size: 0.9rem; line-height: 1.45; }}
    /* invisible full-size button over the tile */
    .stApp [class*="st-key-tile_"] [data-testid="stElementContainer"]:has(.stButton) {{
        position: absolute !important; inset: 0; margin: 0 !important; z-index: 2;
    }}
    .stApp [class*="st-key-tile_"] [data-testid="stElementContainer"]:has(.stButton) > *,
    .stApp [class*="st-key-tile_"] .stButton,
    .stApp [class*="st-key-tile_"] .stButton button {{
        width: 100% !important; height: 100% !important; min-height: 100% !important;
    }}
    .stApp [class*="st-key-tile_"] .stButton button {{
        opacity: 0 !important; cursor: pointer;
    }}
    .stApp [class*="st-key-tile_"] .stButton button:focus-visible {{
        opacity: 1 !important; background: transparent !important;
        box-shadow: inset 0 0 0 3px {BLUE} !important; border-radius: 20px !important;
    }}

    /* ---------- service reminder cards ---------- */
    [class*="st-key-rem_overdue_"], [class*="st-key-rem_soon_"], [class*="st-key-rem_later_"] {{
        background: #fff !important;
        border-radius: 16px !important;
        border-left-width: 5px !important;
        padding: 0.85rem 1rem 0.85rem 1.15rem !important;
        transition: box-shadow 140ms ease;
    }}
    [class*="st-key-rem_overdue_"] {{ border-left-color: {RED} !important; }}
    [class*="st-key-rem_soon_"]    {{ border-left-color: {YELLOW} !important; }}
    [class*="st-key-rem_later_"]   {{ border-left-color: {BLUE} !important; }}
    [class*="st-key-rem_overdue_"]:hover, [class*="st-key-rem_soon_"]:hover,
    [class*="st-key-rem_later_"]:hover {{ box-shadow: 0 12px 28px -18px rgba(11, 61, 145, 0.45); }}
    .gt-rem-top {{ display: flex; align-items: center; gap: 0.6rem; margin-bottom: 0.35rem; flex-wrap: wrap; }}
    .gt-rem-badge {{
        font-size: 0.76rem; font-weight: 700; padding: 0.18rem 0.6rem; border-radius: 999px;
        font-variant-numeric: tabular-nums;
    }}
    .gt-rem-badge.overdue {{ background: #fde8e8; color: #a61b1b; }}
    .gt-rem-badge.soon    {{ background: #fdf1d2; color: #7a5300; }}
    .gt-rem-badge.later   {{ background: #e8effb; color: {BLUE}; }}
    .gt-rem-due {{ font-size: 0.82rem; color: #5d6a82; font-variant-numeric: tabular-nums; }}
    .gt-rem-name {{
        font-family: {DISPLAY}; font-weight: 750; font-size: 1.08rem; color: {INK}; line-height: 1.25;
    }}
    .gt-rem-company {{ font-family: "Inter", sans-serif; font-weight: 500; font-size: 0.92rem; color: #5d6a82; }}
    .gt-rem-item {{ font-size: 0.9rem; color: #3b4660; margin: 0.15rem 0 0.45rem; }}
    .gt-rem-contacts {{ display: flex; flex-wrap: wrap; gap: 0.4rem; margin-bottom: 0.35rem; }}
    .gt-rem-contact {{
        font-size: 0.8rem; background: #f1f4f9; color: #3b4660; border-radius: 8px; padding: 0.15rem 0.5rem;
    }}
    .gt-rem-contact.none {{ background: transparent; color: #98a2b3; border: 1px dashed #d5dcea; }}
    .gt-rem-last {{ font-size: 0.78rem; color: #15803d; }}
    .gt-rem-last.never {{ color: #98a2b3; }}

    /* ---------- messages ---------- */
    .gt-thread-head {{ display: flex; align-items: center; gap: 0.8rem; margin: 0.2rem 0 0.7rem; }}
    .gt-avatar {{
        width: 44px; height: 44px; border-radius: 50%; display: grid; place-items: center;
        background: {NAVY}; color: #fff; font-weight: 800; font-size: 0.85rem;
        border: 3px solid {YELLOW};
    }}
    .gt-thread-name {{ font-family: {DISPLAY}; font-weight: 800; font-size: 1.15rem; color: {INK}; }}
    .gt-thread-sub {{ color: #5d6a82; font-size: 0.85rem; }}
    .gt-bubble-row {{ display: flex; margin: 0.35rem 0; }}
    .gt-bubble-row.mine {{ justify-content: flex-end; }}
    .gt-bubble {{
        max-width: 78%; padding: 0.6rem 0.85rem 0.45rem; border-radius: 18px;
        font-size: 0.95rem; line-height: 1.45; word-wrap: break-word;
    }}
    .theirs .gt-bubble {{ background: #eef2f9; color: {INK}; border-bottom-left-radius: 6px; }}
    .mine .gt-bubble {{ background: {BLUE}; color: #fff; border-bottom-right-radius: 6px; }}
    .gt-bubble-who {{ font-weight: 700; font-size: 0.8rem; color: {BLUE}; margin-bottom: 0.15rem; }}
    .gt-bubble-time {{ font-size: 0.7rem; opacity: 0.7; text-align: right; margin-top: 0.2rem; }}
    .st-key-msg_thread {{ background: #fff !important; }}

    @media (max-width: 900px) {{
        .gt-flyer-art {{ height: 330px; margin: 1.5rem auto 0; }}
        .gt-c-big {{ width: 220px; height: 220px; top: 50px; }}
        .gt-reticle {{ width: 280px; height: 280px; top: 20px; }}
        .gt-c-mid {{ width: 130px; height: 130px; }}
        .gt-c-small {{ width: 96px; height: 96px; }}
        .gt-arc {{ width: 170px; height: 170px; top: 110px; }}
    }}
    @media (prefers-reduced-motion: reduce) {{
        .gt-circle img {{ animation: none !important; }}
        .gt-circle img:first-child {{ opacity: 1; }}
        [class*="st-key-tile_"] {{ transition: none; }}
    }}
    """
