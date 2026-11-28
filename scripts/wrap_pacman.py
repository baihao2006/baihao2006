#!/usr/bin/env python3
"""Wrap pacman-contribution-graph SVGs into Linear minimalist Bento card frames."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

FONT_SANS = (
    "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans SC', "
    "'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif"
)
FONT_MONO = (
    "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, "
    "'Liberation Mono', monospace"
)

THEMES = {
    "dark": {
        "card_bg": "#0f131a",
        "border": "#262c36",
        "sheen": "#ffffff",
        "sheen_opacity": "0.05",
        "divider": "#21262d",
        "text_strong": "#f0f6fc",
        "faint": "#656d76",
        "accent": "#3fb950",
    },
    "light": {
        "card_bg": "#ffffff",
        "border": "#d8dee4",
        "sheen": "#ffffff",
        "sheen_opacity": "0.0",
        "divider": "#eaeef2",
        "text_strong": "#111827",
        "faint": "#8c959f",
        "accent": "#1a7f37",
    },
}


def extract_dimensions(svg_tag: str) -> tuple[float, float, str]:
    vb_m = re.search(r'viewBox="([^"]+)"', svg_tag)
    w_m = re.search(r'\bwidth="([0-9.]+)"', svg_tag)
    h_m = re.search(r'\bheight="([0-9.]+)"', svg_tag)

    if vb_m:
        parts = vb_m.group(1).replace(",", " ").split()
        if len(parts) == 4:
            vw, vh = float(parts[2]), float(parts[3])
            return vw, vh, vb_m.group(1)

    w = float(w_m.group(1)) if w_m else 1166.0
    h = float(h_m.group(1)) if h_m else 160.0
    return w, h, f"0 0 {w:g} {h:g}"


def wrap_svg(raw_svg: str, theme_name: str) -> str:
    t = THEMES[theme_name]
    cleaned = re.sub(r"^\s*<\?xml[^>]*\?>\s*", "", raw_svg.strip())

    open_match = re.match(r"<svg\b[^>]*>", cleaned, flags=re.DOTALL)
    if not open_match:
        raise ValueError("Input file does not start with a valid <svg> tag.")

    orig_open = open_match.group(0)
    orig_w, orig_h, viewbox = extract_dimensions(orig_open)
    inner_body = cleaned[open_match.end():]
    inner_body = re.sub(r"</svg>\s*$", "", inner_body, flags=re.DOTALL)

    # Remove the opaque full-canvas background rect so the maze blends cleanly onto our card surface
    inner_body = re.sub(
        r'<rect\b[^>]*width="100%"[^>]*height="100%"[^>]*/>',
        "",
        inner_body,
        count=1,
    )

    outer_w = 880
    pad_x = 20
    inner_w = outer_w - pad_x * 2  # 840
    scaled_h = round(inner_w * (orig_h / orig_w), 1)
    top_y = 54 if orig_h < 170 else 48
    bottom_pad = 18 if orig_h < 170 else 14
    outer_h = round(top_y + scaled_h + bottom_pad)

    sheen = ""
    if float(t["sheen_opacity"]) > 0:
        sheen = (
            f'<line x1="12.5" y1="1.3" x2="{outer_w - 12.5:.1f}" y2="1.3" '
            f'stroke="{t["sheen"]}" stroke-opacity="{t["sheen_opacity"]}" stroke-width="1"/>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{outer_w}" height="{outer_h}" viewBox="0 0 {outer_w} {outer_h}" fill="none">
  <rect x="0.5" y="0.5" width="{outer_w - 1}" height="{outer_h - 1}" rx="12" fill="{t['card_bg']}" stroke="{t['border']}" stroke-width="1"/>
  {sheen}

  <rect x="22" y="15" width="3" height="14" rx="1.5" fill="{t['accent']}"/>
  <text x="33" y="26.5" font-family="{FONT_SANS}" font-size="13.5" font-weight="700" fill="{t['text_strong']}">贡献热力图</text>
  <text x="{outer_w - 22}" y="26" text-anchor="end" font-family="{FONT_MONO}" font-size="11" fill="{t['faint']}">Pac-Man · 52W</text>
  <line x1="22" y1="40" x2="{outer_w - 22}" y2="40" stroke="{t['divider']}" stroke-width="1"/>

  <svg x="{pad_x}" y="{top_y}" width="{inner_w}" height="{scaled_h:.1f}" viewBox="{viewbox}" preserveAspectRatio="xMidYMid meet">
    {inner_body}
  </svg>
</svg>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Wrap Pac-Man contribution SVGs into Bento frames.")
    parser.add_argument("--dist", default="dist", help="Directory containing pacman SVGs and output target")
    args = parser.parse_args()

    dist = Path(args.dist)
    pairs = [
        ("dark", dist / "pacman-contribution-graph-dark.svg", dist / "row2-arcade-dark.svg"),
        ("light", dist / "pacman-contribution-graph.svg", dist / "row2-arcade-light.svg"),
    ]
    for theme, src, dst in pairs:
        if not src.exists():
            raise FileNotFoundError(f"Expected Pac-Man SVG not found: {src}")
        wrapped = wrap_svg(src.read_text(encoding="utf-8"), theme)
        dst.write_text(wrapped, encoding="utf-8")
        print(f"[ok] Wrapped {src.name} -> {dst.name}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
