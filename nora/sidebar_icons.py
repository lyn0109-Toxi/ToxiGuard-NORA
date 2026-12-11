"""Local PNG artwork for the native, keyboard-accessible workspace radio menu."""
from __future__ import annotations

from base64 import b64encode
from functools import lru_cache
from pathlib import Path
from typing import Iterable


NAV_ICON_KEYS = ("overview", "consulting", "documents", "assertions", "assessment", "results", "rules")
ICON_ROOT = Path(__file__).resolve().parents[1] / "assets" / "navigation"
NAV_SCOPE = '[data-testid="stSidebar"] .st-key-nora_workspace_navigation'


@lru_cache(maxsize=7)
def nav_icon_uri(key: str) -> str:
    """Inline small, project-owned PNGs without a remote asset dependency."""
    if key not in NAV_ICON_KEYS:
        raise ValueError(f"Unknown workspace icon: {key}")
    raw = (ICON_ROOT / f"{key}.png").read_bytes()
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError(f"Invalid workspace PNG: {key}")
    return "data:image/png;base64," + b64encode(raw).decode("ascii")


def sidebar_navigation_css(page_ids: Iterable[str] = NAV_ICON_KEYS) -> str:
    """Decorate existing radio controls; labels and checked state stay native."""
    pages = tuple(page_ids)
    if len(pages) != len(set(pages)) or any(key not in NAV_ICON_KEYS for key in pages):
        raise ValueError("Workspace icon mapping must contain unique known page IDs.")
    scope = f'{NAV_SCOPE} [role="radiogroup"] label:has(input[type="radio"])'
    rules = [f"""
{NAV_SCOPE} {{ align-items:stretch; }}
{NAV_SCOPE} .st-key-nav_page,
{NAV_SCOPE} [data-testid="stRadio"],
{NAV_SCOPE} [role="radiogroup"] {{ width:100%!important; }}
{scope} {{
  position:relative; min-height:3.25rem; padding:.65rem 1.45rem .65rem 3.55rem;
  margin:0; width:100%; box-sizing:border-box; cursor:pointer; isolation:isolate;
}}
{NAV_SCOPE} [role="radiogroup"] > div {{ width:100%; }}
{scope}::before {{
  content:""; position:absolute; left:.65rem; top:50%; width:2.05rem; height:2.05rem;
  transform:translateY(-50%); background-size:contain; background-position:center;
  background-repeat:no-repeat; pointer-events:none;
  filter:drop-shadow(0 3px 5px rgba(0,12,23,.20));
  transition:transform 180ms ease, filter 180ms ease;
}}
{scope}:hover::before {{
  transform:translateY(-50%) scale(1.05);
  filter:drop-shadow(0 4px 7px rgba(0,12,23,.26));
}}
{scope}:focus-within {{ outline:2px solid #a7eee3; outline-offset:2px; }}
{scope} p {{ margin:0; font-size:.88rem!important; line-height:1.4!important; }}
{scope}:has(input:checked) p {{ color:#ffffff!important; font-weight:750; }}
/* Only the decorative BaseWeb circle is repositioned. The native input keeps
   its focus, labels, arrow-key behavior and checked semantics. */
{scope} > div:first-child {{
  position:absolute; right:.6rem; top:50%; margin:0;
  transform:translateY(-50%) scale(.55); opacity:0;
}}
{scope}:has(input:checked) > div:first-child {{ opacity:1; }}
/* React Aria radios (Streamlit 1.68+) wrap the decorative circle and text in
   one row. Hide only that circle; leave the visually-hidden native input. */
{scope}[data-testid="stRadioOption"] > div > div:first-child {{ display:none; }}
@media (prefers-reduced-motion: reduce) {{
  {scope}::before {{ transition:none!important; }}
  {scope}:hover::before {{ transform:translateY(-50%)!important; }}
}}
"""]
    for index, key in enumerate(pages, 1):
        try:
            uri = nav_icon_uri(key)
        except (OSError, ValueError):
            # A missing decorative asset must never prevent evidence review.
            continue
        rules.append(f'{scope}:has(input[value="{index - 1}"])::before {{ background-image:url("{uri}"); }}')
    return '<style data-nora="workspace-png-icons">\n' + "\n".join(rules) + "\n</style>"
