#!/usr/bin/env python3
"""Wrap wall-free Pac-Man contribution SVGs into Linear Bento frames with Gemini & Claude pixel pets."""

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
        "muted": "#8b949e",
        "faint": "#656d76",
        "accent": "#3fb950",
        "eye": "#141418",
        "gemini": "#947fd6",
        "gemini_shade": "#7564a6",
        "claude": "#d97757",
    },
    "light": {
        "card_bg": "#ffffff",
        "border": "#d8dee4",
        "sheen": "#ffffff",
        "sheen_opacity": "0.0",
        "divider": "#eaeef2",
        "text_strong": "#111827",
        "muted": "#57606a",
        "faint": "#8c959f",
        "accent": "#1a7f37",
        "eye": "#1f2328",
        "gemini": "#8872cf",
        "gemini_shade": "#6d59ad",
        "claude": "#d46f4e",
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


def strip_pacman_walls(inner_body: str) -> str:
    """Remove thin 2px maze obstacle wall rects while preserving 20x20 contribution cells."""
    def _filter_rect(match: re.Match[str]) -> str:
        tag = match.group(0)
        if re.search(r'\bwidth="2"(?=\s|/|>)', tag) or re.search(r'\bheight="2"(?=\s|/|>)', tag):
            return ""
        return tag

    # Match both self-closing <rect .../> and paired <rect ...></rect>
    return re.sub(r"<rect\b[^>]*(?:/>|>\s*</rect>)", _filter_rect, inner_body)


def preserve_contributions(inner_body: str) -> str:
    """Keep every contribution cell permanently at its original green fill so Pac-Man never erases them."""
    def _freeze_cell(match: re.Match[str]) -> str:
        open_tag = match.group(1)
        inner = match.group(2)
        val_m = re.search(r'values="([^";]+)', inner)
        if not val_m:
            return match.group(0)
        orig_color = val_m.group(1).strip()
        if re.search(r'\bfill="[^"]*"', open_tag):
            new_open = re.sub(r'\bfill="[^"]*"', f'fill="{orig_color}"', open_tag, count=1)
        else:
            new_open = open_tag[:-1] + f' fill="{orig_color}">'
        return new_open[:-1] + "/>"

    return re.sub(
        r'(<rect\b[^>]*\bid="c-[^"]*"[^>]*>)(.*?)</rect>',
        _freeze_cell,
        inner_body,
        flags=re.DOTALL,
    )


def render_pixel_pets(floor_y: float, t: dict[str, str]) -> str:
    """Render pixel-exact Gemini (purple cat) & Claude (terracotta Clawd) standing on floor_y."""
    u = 2.4  # crisp pixel unit

    # Gemini Purple Pixel Cat (13 x 11 units -> 31.2 x 26.4 px)
    gx = 696.0
    gy = floor_y - 11 * u
    gemini_svg = f"""
  <g transform="translate({gx:.1f}, {gy:.1f})" shape-rendering="crispEdges">
    <g class="pet-gemini-body">
      <!-- Stepped cat ears -->
      <rect x="0" y="0" width="{u:.1f}" height="{u:.1f}" fill="{t['gemini']}"/>
      <rect x="0" y="{u:.1f}" width="{2 * u:.1f}" height="{u:.1f}" fill="{t['gemini']}"/>
      <rect x="{10 * u:.1f}" y="0" width="{u:.1f}" height="{u:.1f}" fill="{t['gemini']}"/>
      <rect x="{9 * u:.1f}" y="{u:.1f}" width="{2 * u:.1f}" height="{u:.1f}" fill="{t['gemini']}"/>
      <!-- Main body -->
      <rect x="0" y="{2 * u:.1f}" width="{11 * u:.1f}" height="{7 * u:.1f}" fill="{t['gemini']}"/>
      <!-- Raised tail -->
      <rect x="{12 * u:.1f}" y="{4 * u:.1f}" width="{u:.1f}" height="{3 * u:.1f}" fill="{t['gemini']}"/>
      <rect x="{11 * u:.1f}" y="{6 * u:.1f}" width="{u:.1f}" height="{u:.1f}" fill="{t['gemini_shade']}"/>
      <rect x="{11 * u:.1f}" y="{7 * u:.1f}" width="{u:.1f}" height="{u:.1f}" fill="{t['gemini']}"/>
      <!-- Eyes -->
      <g class="pet-eye">
        <rect x="{2 * u:.1f}" y="{3.3 * u:.1f}" width="{u:.1f}" height="{2.4 * u:.1f}" fill="{t['eye']}"/>
        <rect x="{8 * u:.1f}" y="{3.3 * u:.1f}" width="{u:.1f}" height="{2.4 * u:.1f}" fill="{t['eye']}"/>
      </g>
    </g>
    <!-- 4 legs grounded on floor_y -->
    <rect x="{1 * u:.1f}" y="{9 * u:.1f}" width="{u:.1f}" height="{2 * u:.1f}" fill="{t['gemini']}"/>
    <rect x="{3 * u:.1f}" y="{9 * u:.1f}" width="{u:.1f}" height="{2 * u:.1f}" fill="{t['gemini']}"/>
    <rect x="{7 * u:.1f}" y="{9 * u:.1f}" width="{u:.1f}" height="{2 * u:.1f}" fill="{t['gemini']}"/>
    <rect x="{9 * u:.1f}" y="{9 * u:.1f}" width="{u:.1f}" height="{2 * u:.1f}" fill="{t['gemini']}"/>
  </g>"""

    # Claude Terracotta Pixel Clawd (14 x 10 units -> 33.6 x 24.0 px)
    cx = 754.0
    cy = floor_y - 10 * u
    claude_svg = f"""
  <g transform="translate({cx:.1f}, {cy:.1f})" shape-rendering="crispEdges">
    <g class="pet-claude-body">
      <!-- Main blocky body -->
      <rect x="{2 * u:.1f}" y="0" width="{10 * u:.1f}" height="{8 * u:.1f}" fill="{t['claude']}"/>
      <!-- Stubby side arms -->
      <rect x="0" y="{4.5 * u:.1f}" width="{2 * u:.1f}" height="{2 * u:.1f}" fill="{t['claude']}"/>
      <rect x="{12 * u:.1f}" y="{4.5 * u:.1f}" width="{2 * u:.1f}" height="{2 * u:.1f}" fill="{t['claude']}"/>
      <!-- Eyes -->
      <g class="pet-eye-alt">
        <rect x="{3.8 * u:.1f}" y="{1.8 * u:.1f}" width="{u:.1f}" height="{2.4 * u:.1f}" fill="{t['eye']}"/>
        <rect x="{9.2 * u:.1f}" y="{1.8 * u:.1f}" width="{u:.1f}" height="{2.4 * u:.1f}" fill="{t['eye']}"/>
      </g>
    </g>
    <!-- 4 legs grounded on floor_y -->
    <rect x="{3 * u:.1f}" y="{8 * u:.1f}" width="{u:.1f}" height="{2 * u:.1f}" fill="{t['claude']}"/>
    <rect x="{5 * u:.1f}" y="{8 * u:.1f}" width="{u:.1f}" height="{2 * u:.1f}" fill="{t['claude']}"/>
    <rect x="{8 * u:.1f}" y="{8 * u:.1f}" width="{u:.1f}" height="{2 * u:.1f}" fill="{t['claude']}"/>
    <rect x="{10 * u:.1f}" y="{8 * u:.1f}" width="{u:.1f}" height="{2 * u:.1f}" fill="{t['claude']}"/>
  </g>"""

    # Minimal labels flanking the two pets
    labels_svg = f"""
  <circle cx="639" cy="30.5" r="3" fill="{t['gemini']}"/>
  <text x="687" y="34" text-anchor="end" font-family="{FONT_MONO}" font-size="11" fill="{t['muted']}">Gemini</text>
  <text x="797" y="34" font-family="{FONT_MONO}" font-size="11" fill="{t['muted']}">Claude</text>
  <circle cx="847" cy="30.5" r="3" fill="{t['claude']}"/>"""

    return labels_svg + gemini_svg + claude_svg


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

    # Remove opaque full-canvas background rect
    inner_body = re.sub(
        r'<rect\b[^>]*width="100%"[^>]*height="100%"[^>]*/>',
        "",
        inner_body,
        count=1,
    )
    # Remove Pac-Man maze wall obstacles and keep contribution cells permanently intact
    inner_body = strip_pacman_walls(inner_body)
    inner_body = preserve_contributions(inner_body)

    outer_w = 880
    pad_x = 20
    inner_w = outer_w - pad_x * 2  # 840
    scaled_h = round(inner_w * (orig_h / orig_w), 1)
    floor_y = 46.0
    top_y = 58 if orig_h < 170 else 52
    bottom_pad = 18 if orig_h < 170 else 14
    outer_h = round(top_y + scaled_h + bottom_pad)

    sheen = ""
    if float(t["sheen_opacity"]) > 0:
        sheen = (
            f'<line x1="12.5" y1="1.3" x2="{outer_w - 12.5:.1f}" y2="1.3" '
            f'stroke="{t["sheen"]}" stroke-opacity="{t["sheen_opacity"]}" stroke-width="1"/>'
        )

    pets_svg = render_pixel_pets(floor_y, t)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{outer_w}" height="{outer_h}" viewBox="0 0 {outer_w} {outer_h}" fill="none">
  <style>
    @keyframes petBob {{
      0%, 100% {{ transform: translateY(0px); }}
      50% {{ transform: translateY(-1.2px); }}
    }}
    @keyframes petBlink {{
      0%, 92%, 100% {{ opacity: 1; }}
      95%, 97% {{ opacity: 0.1; }}
    }}
    .pet-gemini-body {{ animation: petBob 2.6s ease-in-out infinite; }}
    .pet-claude-body {{ animation: petBob 2.6s ease-in-out -1.3s infinite; }}
    .pet-eye {{ animation: petBlink 4.6s ease-in-out infinite; }}
    .pet-eye-alt {{ animation: petBlink 5.4s ease-in-out -2.1s infinite; }}
  </style>

  <rect x="0.5" y="0.5" width="{outer_w - 1}" height="{outer_h - 1}" rx="12" fill="{t['card_bg']}" stroke="{t['border']}" stroke-width="1"/>
  {sheen}

  <rect x="22" y="18" width="3" height="14" rx="1.5" fill="{t['accent']}"/>
  <text x="33" y="29.5" font-family="{FONT_SANS}" font-size="13.5" font-weight="700" fill="{t['text_strong']}">贡献热力图</text>
  <text x="112" y="29" font-family="{FONT_MONO}" font-size="11" fill="{t['faint']}">52W</text>

  {pets_svg}

  <line x1="22" y1="{floor_y:.1f}" x2="{outer_w - 22}" y2="{floor_y:.1f}" stroke="{t['divider']}" stroke-width="1"/>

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
        print(f"[ok] Wrapped {src.name} -> {dst.name} (walls removed + pixel pets added)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
