#!/usr/bin/env python3
"""
Generates custom dark- and light-mode SVG cards for Fayadh Kader's GitHub profile
using live telemetry from the GitHub GraphQL API.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from html import escape
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "fayadhkader-design")
ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"

# Exclude markup/generated-report languages from the primary coding stack breakdown
IGNORED_LANGUAGES = {"HTML", "CSS", "Mako", "Shell", "Makefile", "Dockerfile"}

LANGUAGE_SHORT_NAMES = {
    "TypeScript": "TS",
    "JavaScript": "JS",
    "Jupyter Notebook": "Jupyter",
}

LANGUAGE_COLORS = {
    "Python": ("#4b8bbe", "#3572A5"),
    "Swift": ("#ff6e54", "#F05138"),
    "TypeScript": ("#4d93e0", "#3178c6"),
    "JavaScript": ("#f1e05a", "#c9a700"),
    "Java": ("#d08c55", "#b07219"),
    "SQL": ("#38bdf8", "#0284c7"),
    "Other": ("#6e7681", "#8c959f"),
}

REPO_TAGLINES = {
    "ServeAI": "on-device iOS tennis serve analysis",
    "GradeKade": "scan-to-grade paper booklet app",
    "ouranos-prediction-model": "spacecraft telemetry anomaly ML",
    "content-trend-radar-virlo": "creator trend behavior detector",
}

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
          }
        }
      }
      totalCommitContributions
      restrictedContributionsCount
    }
    repositories(first: 50, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false, orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes {
        name
        isPrivate
        description
        pushedAt
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
  }
}
"""


def fetch_graphql(token: str | None) -> dict:
    payload = json.dumps(
        {"query": GRAPHQL_QUERY, "variables": {"login": USERNAME}}
    ).encode("utf-8")

    if token:
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": "fayadhkader-profile-updater",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if "errors" in data:
            raise RuntimeError(f"GraphQL errors: {data['errors']}")
        return data["data"]["user"]

    # Local fallback using authenticated gh CLI
    result = subprocess.run(
        [
            "gh",
            "api",
            "graphql",
            "-f",
            f"query={GRAPHQL_QUERY}",
            "-f",
            f"login={USERNAME}",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(result.stdout)
    if "errors" in data:
        raise RuntimeError(f"GraphQL errors: {data['errors']}")
    return data["data"]["user"]


def compute_stats(user: dict) -> dict:
    cal = user["contributionsCollection"]["contributionCalendar"]
    total_contributions = int(cal["totalContributions"])
    total_commits = int(user["contributionsCollection"]["totalCommitContributions"])

    active_days = sum(
        1
        for week in cal["weeks"]
        for day in week["contributionDays"]
        if day["contributionCount"] > 0
    )

    repos = user["repositories"]["nodes"]
    total_repos = int(user["repositories"]["totalCount"])

    # Pick latest active public project (excluding the profile README repo itself)
    active_repo_name = "ServeAI"
    active_repo_desc = REPO_TAGLINES["ServeAI"]
    active_repo_date = datetime.now(timezone.utc).strftime("%b %Y")

    for repo in repos:
        name = repo["name"]
        if repo.get("isPrivate") or name == USERNAME or name in {"testetstest", "To_Do_List"}:
            continue
        active_repo_name = name
        active_repo_desc = REPO_TAGLINES.get(name) or (repo.get("description") or "").strip()
        max_desc_len = max(18, 56 - len(active_repo_name))
        if len(active_repo_desc) > max_desc_len:
            active_repo_desc = active_repo_desc[: max_desc_len - 3].rstrip() + "..."
        if not active_repo_desc:
            active_repo_desc = "active engineering build"
        pushed = repo.get("pushedAt")
        if pushed:
            dt = datetime.fromisoformat(pushed.replace("Z", "+00:00"))
            active_repo_date = dt.strftime("%b %d")
        break

    # Aggregate core coding languages across non-fork owned public repos
    lang_bytes: dict[str, int] = {}
    for repo in repos:
        name = repo["name"]
        if repo.get("isPrivate") or name == USERNAME or name in {"testetstest", "To_Do_List"}:
            continue
        for edge in repo.get("languages", {}).get("edges", []):
            lang_name = edge["node"]["name"]
            if lang_name in IGNORED_LANGUAGES:
                continue
            lang_bytes[lang_name] = lang_bytes.get(lang_name, 0) + int(edge["size"])

    total_bytes = sum(lang_bytes.values()) or 1
    sorted_langs = sorted(lang_bytes.items(), key=lambda item: item[1], reverse=True)

    top_langs = []
    other_bytes = 0
    for idx, (lang_name, size) in enumerate(sorted_langs):
        if idx < 3:
            top_langs.append((lang_name, size))
        else:
            other_bytes += size
    if other_bytes > 0 and (other_bytes / total_bytes) >= 0.03:
        top_langs.append(("Other", other_bytes))
    else:
        total_bytes = sum(size for _, size in top_langs) or 1

    # Convert to clean percentages summing to 100
    lang_items = []
    if top_langs:
        raw_pcts = [size / total_bytes * 100 for _, size in top_langs]
        int_pcts = [int(round(p)) for p in raw_pcts]
        diff = 100 - sum(int_pcts)
        if int_pcts:
            int_pcts[0] += diff
        for (lang_name, _), pct in zip(top_langs, int_pcts):
            if pct <= 0:
                continue
            lang_items.append({"name": lang_name, "pct": pct})
    else:
        lang_items = [
            {"name": "Python", "pct": 56},
            {"name": "Swift", "pct": 28},
            {"name": "TypeScript", "pct": 16},
        ]

    return {
        "contributions": total_contributions,
        "commits": total_commits,
        "active_days": active_days,
        "repos": total_repos,
        "active_repo": active_repo_name,
        "active_desc": active_repo_desc,
        "active_date": active_repo_date,
        "languages": lang_items,
        "synced_at": datetime.now(timezone.utc).strftime("%b %d, %Y"),
    }


THEMES = {
    "dark": {
        "bg": "#0d1117",
        "bg_card": "#131922",
        "border": "#21262d",
        "border_inner": "#262e3a",
        "divider": "#21262d",
        "dot_grid": "#30363d",
        "dot_chrome": "#30363d",
        "glow": "#3fb950",
        "glow_opacity": "0.10",
        "accent": "#3fb950",
        "accent_soft": "rgba(63, 185, 80, 0.12)",
        "accent_border": "rgba(63, 185, 80, 0.30)",
        "text_primary": "#f0f6fc",
        "text_body": "#c9d1d9",
        "text_muted": "#8b949e",
        "text_faint": "#545d68",
        "pill_bg": "#161b22",
        "pill_border": "#29313d",
        "color_idx": 0,
    },
    "light": {
        "bg": "#ffffff",
        "bg_card": "#f6f8fa",
        "border": "#d0d7de",
        "border_inner": "#d8dee4",
        "divider": "#eaeef2",
        "dot_grid": "#c8d1da",
        "dot_chrome": "#d0d7de",
        "glow": "#1a7f37",
        "glow_opacity": "0.06",
        "accent": "#1a7f37",
        "accent_soft": "rgba(26, 127, 55, 0.08)",
        "accent_border": "rgba(26, 127, 55, 0.25)",
        "text_primary": "#1f2328",
        "text_body": "#24292f",
        "text_muted": "#57606a",
        "text_faint": "#8c959f",
        "pill_bg": "#f6f8fa",
        "pill_border": "#d0d7de",
        "color_idx": 1,
    },
}


def render_hero_svg(stats: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    c_idx = t["color_idx"]

    # Language segmented bar (width = 258px from x=572 to x=830)
    bar_x = 572.0
    bar_w = 258.0
    gap = 2.0
    langs = stats["languages"]
    usable_w = bar_w - gap * max(len(langs) - 1, 0)

    bar_rects = []
    cur_x = bar_x
    for i, item in enumerate(langs):
        seg_w = usable_w * (item["pct"] / 100.0)
        if i == len(langs) - 1:
            seg_w = max(0.0, (bar_x + bar_w) - cur_x)
        color = LANGUAGE_COLORS.get(item["name"], LANGUAGE_COLORS["Other"])[c_idx]
        bar_rects.append(
            f'<rect x="{cur_x:.1f}" y="218" width="{seg_w:.1f}" height="7" fill="{color}" />'
        )
        cur_x += seg_w + gap

    # Language legend (max 3 shown cleanly across x=572..830)
    legend_langs = [item for item in langs if item["name"] != "Other"][:3]
    legend_svg = []
    col_positions = [572, 670, 766]
    for idx, item in enumerate(legend_langs):
        lx = col_positions[idx]
        color = LANGUAGE_COLORS.get(item["name"], LANGUAGE_COLORS["Other"])[c_idx]
        short = LANGUAGE_SHORT_NAMES.get(item["name"], item["name"])
        legend_svg.append(
            f'<circle cx="{lx + 3.5}" cy="242" r="3.5" fill="{color}" />'
            f'<text x="{lx + 11}" y="245.5" class="mono-sm" fill="{t["text_body"]}">'
            f'{escape(short)} <tspan fill="{t["text_muted"]}">{item["pct"]}%</tspan></text>'
        )

    contributions_fmt = f"{stats['contributions']:,}"
    commits_fmt = f"{stats['commits']:,}"
    active_days_fmt = f"{stats['active_days']}"
    repos_fmt = f"{stats['repos']}"
    active_repo = escape(stats["active_repo"])
    active_desc = escape(stats["active_desc"])
    active_date = escape(stats["active_date"])
    synced_at = escape(stats["synced_at"])

    return f"""<svg width="880" height="304" viewBox="0 0 880 304" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Fayadh Kader GitHub Profile">
  <defs>
    <radialGradient id="aura-{theme_name}" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(150 38) rotate(18) scale(340 180)">
      <stop offset="0%" stop-color="{t['glow']}" stop-opacity="{t['glow_opacity']}" />
      <stop offset="100%" stop-color="{t['glow']}" stop-opacity="0" />
    </radialGradient>

    <radialGradient id="grid-fade-{theme_name}" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(260 152) scale(360 180)">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0.7" />
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0" />
    </radialGradient>

    <pattern id="dots-{theme_name}" width="20" height="20" patternUnits="userSpaceOnUse">
      <circle cx="1.5" cy="1.5" r="0.9" fill="{t['dot_grid']}" />
    </pattern>

    <mask id="dots-mask-{theme_name}">
      <rect width="880" height="304" fill="url(#grid-fade-{theme_name})" />
    </mask>

    <clipPath id="outer-clip-{theme_name}">
      <rect x="0.5" y="0.5" width="879" height="303" rx="14" />
    </clipPath>

    <clipPath id="lang-bar-clip-{theme_name}">
      <rect x="572" y="218" width="258" height="7" rx="3.5" />
    </clipPath>

    <clipPath id="shipping-clip-{theme_name}">
      <rect x="44" y="212" width="474" height="62" />
    </clipPath>
  </defs>

  <style>
    .sans-title {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Inter", Helvetica, Arial, sans-serif;
      font-size: 38px;
      font-weight: 700;
      letter-spacing: -1.1px;
    }}
    .sans-body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Inter", Helvetica, Arial, sans-serif;
      font-size: 14.5px;
      font-weight: 400;
    }}
    .sans-sub {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Inter", Helvetica, Arial, sans-serif;
      font-size: 12.5px;
      font-weight: 400;
    }}
    .metric-val {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Inter", Helvetica, Arial, sans-serif;
      font-size: 22px;
      font-weight: 700;
      letter-spacing: -0.5px;
    }}
    .metric-lbl {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Inter", Helvetica, Arial, sans-serif;
      font-size: 11px;
      font-weight: 500;
    }}
    .mono {{
      font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace;
      font-size: 11.5px;
      font-weight: 500;
    }}
    .mono-eyebrow {{
      font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace;
      font-size: 10.5px;
      font-weight: 600;
      letter-spacing: 1px;
    }}
    .mono-repo {{
      font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace;
      font-size: 13px;
      font-weight: 600;
    }}
    .mono-sm {{
      font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace;
      font-size: 10.5px;
      font-weight: 500;
    }}
    .mono-xs {{
      font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace;
      font-size: 9.5px;
      font-weight: 500;
      letter-spacing: 0.3px;
    }}
    @keyframes pulseRing {{
      0% {{ opacity: 0.65; transform: scale(1); }}
      70% {{ opacity: 0; transform: scale(2.15); }}
      100% {{ opacity: 0; transform: scale(2.15); }}
    }}
    @keyframes blinkCaret {{
      0%, 49% {{ opacity: 1; }}
      50%, 100% {{ opacity: 0; }}
    }}
    .pulse-ring {{
      transform-box: fill-box;
      transform-origin: center;
      animation: pulseRing 2.4s cubic-bezier(0.22, 1, 0.36, 1) infinite;
    }}
    .caret {{
      animation: blinkCaret 1.15s step-end infinite;
    }}
  </style>

  <!-- Outer Card -->
  <g clip-path="url(#outer-clip-{theme_name})">
    <rect x="0.5" y="0.5" width="879" height="303" rx="14" fill="{t['bg']}" />
    <rect width="880" height="304" fill="url(#dots-{theme_name})" mask="url(#dots-mask-{theme_name})" />
    <rect width="880" height="304" fill="url(#aura-{theme_name})" />

    <!-- Top Chrome Bar -->
    <circle cx="26" cy="22" r="4" fill="{t['dot_chrome']}" />
    <circle cx="40" cy="22" r="4" fill="{t['dot_chrome']}" />
    <circle cx="54" cy="22" r="4" fill="{t['dot_chrome']}" />
    <text x="72" y="25.5" class="mono" fill="{t['text_muted']}">fayadh@unc  ~  /projects</text>

    <!-- Active Status Pill -->
    <rect x="674" y="11" width="174" height="22" rx="11" fill="{t['accent_soft']}" stroke="{t['accent_border']}" stroke-width="1" />
    <circle cx="689" cy="22" r="3.5" fill="{t['accent']}" class="pulse-ring" />
    <circle cx="689" cy="22" r="3.2" fill="{t['accent']}" />
    <text x="701" y="25.5" class="mono-eyebrow" fill="{t['accent']}" style="font-size: 9.8px; letter-spacing: 0.75px;">ACTIVE · CHAPEL HILL</text>

    <line x1="0" y1="44" x2="880" y2="44" stroke="{t['divider']}" stroke-width="1" />

    <!-- Left Column: Identity -->
    <text x="34" y="86" class="mono-eyebrow" fill="{t['accent']}">UNC CHAPEL HILL · BUSINESS &amp; DATA SCIENCE</text>
    <text x="32" y="130" class="sans-title" fill="{t['text_primary']}">Fayadh Kader</text>

    <text x="34" y="162" class="sans-body" fill="{t['text_body']}">Building AI, iOS, and data products from scratch.</text>
    <text x="34" y="185" class="sans-body" fill="{t['text_muted']}">Computer vision, telemetry ML, and full-stack prototypes.</text>

    <!-- Currently Shipping Strip -->
    <rect x="34" y="212" width="494" height="62" rx="10" fill="{t['bg_card']}" stroke="{t['border_inner']}" stroke-width="1" />
    <text x="50" y="233" class="mono-eyebrow" fill="{t['text_muted']}" style="font-size: 9.8px;">&gt; CURRENTLY SHIPPING</text>
    <text x="512" y="233" text-anchor="end" class="mono-xs" fill="{t['text_faint']}">pushed {active_date}</text>

    <g clip-path="url(#shipping-clip-{theme_name})">
      <circle cx="54" cy="253" r="3.2" fill="{t['accent']}" />
      <text x="66" y="257" class="mono-repo" fill="{t['text_primary']}">{active_repo} <tspan class="sans-sub" fill="{t['text_muted']}">— {active_desc}</tspan><tspan class="caret" fill="{t['accent']}"> ▍</tspan></text>
    </g>

    <!-- Right Column: Live Telemetry Panel -->
    <rect x="554" y="66" width="294" height="208" rx="10" fill="{t['bg_card']}" stroke="{t['border_inner']}" stroke-width="1" />

    <text x="572" y="88" class="mono-eyebrow" fill="{t['text_muted']}" style="font-size: 10px;">TELEMETRY</text>
    <text x="830" y="88" text-anchor="end" class="mono-eyebrow" fill="{t['accent']}" style="font-size: 9.8px;">LAST 12M</text>
    <line x1="572" y1="98" x2="830" y2="98" stroke="{t['divider']}" stroke-width="1" />

    <!-- Row 1 Metrics -->
    <text x="572" y="127" class="metric-val" fill="{t['text_primary']}">{contributions_fmt}</text>
    <text x="572" y="143" class="metric-lbl" fill="{t['text_muted']}">contributions</text>

    <text x="708" y="127" class="metric-val" fill="{t['text_primary']}">{commits_fmt}</text>
    <text x="708" y="143" class="metric-lbl" fill="{t['text_muted']}">commits</text>

    <!-- Row 2 Metrics -->
    <text x="572" y="177" class="metric-val" fill="{t['text_primary']}">{active_days_fmt}</text>
    <text x="572" y="193" class="metric-lbl" fill="{t['text_muted']}">active days</text>

    <text x="708" y="177" class="metric-val" fill="{t['text_primary']}">{repos_fmt}</text>
    <text x="708" y="193" class="metric-lbl" fill="{t['text_muted']}">repositories</text>

    <line x1="572" y1="206" x2="830" y2="206" stroke="{t['divider']}" stroke-width="1" />

    <!-- Language Bar -->
    <g clip-path="url(#lang-bar-clip-{theme_name})">
      {"".join(bar_rects)}
    </g>

    <!-- Language Legend -->
    {"".join(legend_svg)}

    <text x="572" y="263" class="mono-xs" fill="{t['text_faint']}">auto-synced {synced_at}</text>
  </g>

  <!-- Crisp Outer Border -->
  <rect x="0.5" y="0.5" width="879" height="303" rx="14" stroke="{t['border']}" stroke-width="1" />
</svg>
"""


STACK_ITEMS = [
    ("Python", "#4b8bbe", "#3572A5", 80),
    ("Swift", "#ff6e54", "#F05138", 70),
    ("TypeScript", "#4d93e0", "#3178c6", 108),
    ("React", "#61dafb", "#0284c7", 74),
    ("Core ML", "#3fb950", "#1a7f37", 92),
    ("SQL", "#a371f7", "#8250df", 64),
    ("Figma", "#f778ba", "#bf3989", 76),
    ("Git", "#f0883e", "#bc4c00", 58),
]


def render_stack_svg(theme_name: str) -> str:
    t = THEMES[theme_name]
    c_idx = t["color_idx"]

    chips = []
    # Total width of pills = 622, 7 gaps * 16px = 112 -> 734px total; x=120..854
    cur_x = 120
    for label, dark_c, light_c, width in STACK_ITEMS:
        dot_color = dark_c if c_idx == 0 else light_c
        chips.append(
            f'<rect x="{cur_x}" y="13" width="{width}" height="30" rx="8" '
            f'fill="{t["pill_bg"]}" stroke="{t["pill_border"]}" stroke-width="1" />'
            f'<circle cx="{cur_x + 15}" cy="28" r="3.4" fill="{dot_color}" />'
            f'<text x="{cur_x + 25}" y="31.8" class="chip-txt" fill="{t["text_body"]}">{escape(label)}</text>'
        )
        cur_x += width + 16

    return f"""<svg width="880" height="56" viewBox="0 0 880 56" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Core Tech Stack">
  <style>
    .lbl {{
      font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace;
      font-size: 10.5px;
      font-weight: 600;
      letter-spacing: 1.1px;
    }}
    .chip-txt {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Inter", Helvetica, Arial, sans-serif;
      font-size: 12px;
      font-weight: 500;
    }}
  </style>
  <rect x="0.5" y="0.5" width="879" height="55" rx="12" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1" />
  <text x="26" y="31.5" class="lbl" fill="{t['text_muted']}">STACK</text>
  <line x1="94" y1="15" x2="94" y2="41" stroke="{t['divider']}" stroke-width="1" />
  {"".join(chips)}
</svg>
"""


def render_contact_svg(theme_name: str) -> str:
    t = THEMES[theme_name]
    return f"""<svg width="156" height="32" viewBox="0 0 156 32" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Email fayadhk@unc.edu">
  <style>
    .mail-txt {{
      font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace;
      font-size: 11.5px;
      font-weight: 500;
    }}
  </style>
  <rect x="0.5" y="0.5" width="155" height="31" rx="8" fill="{t['pill_bg']}" stroke="{t['pill_border']}" stroke-width="1" />
  <g stroke="{t['accent']}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">
    <rect x="13" y="10.5" width="14" height="11" rx="2" fill="none" />
    <path d="M14 11.8L20 16.5L26 11.8" />
  </g>
  <text x="35" y="19.8" class="mail-txt" fill="{t['text_body']}">fayadhk@unc.edu</text>
</svg>
"""


def main() -> int:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    user = fetch_graphql(token)
    stats = compute_stats(user)

    for theme_name in ("dark", "light"):
        (ASSETS_DIR / f"hero-{theme_name}.svg").write_text(
            render_hero_svg(stats, theme_name), encoding="utf-8"
        )
        (ASSETS_DIR / f"stack-{theme_name}.svg").write_text(
            render_stack_svg(theme_name), encoding="utf-8"
        )
        (ASSETS_DIR / f"contact-{theme_name}.svg").write_text(
            render_contact_svg(theme_name), encoding="utf-8"
        )

    print(json.dumps(stats, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
