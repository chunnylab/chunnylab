#!/usr/bin/env python3
"""Generate dark and light Terminal / Telemetry HUD SVGs for @chunnylab."""

from __future__ import annotations

import datetime
import html
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

USERNAME = "chunnylab"
ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"

EXCLUDED_LANGUAGES = {"HTML", "CSS", "SCSS", "Makefile", "Dockerfile"}

FALLBACK_STATS = {
    "public_repos": 21,
    "total_contributions": 221,
    "commit_contributions": 198,
    "languages": [
        {"name": "Python", "color": "#3572A5", "pct": 58.6},
        {"name": "Shell", "color": "#89e051", "pct": 24.0},
        {"name": "Go", "color": "#00ADD8", "pct": 7.7},
        {"name": "JavaScript", "color": "#f1e05a", "pct": 7.7},
        {"name": "Swift", "color": "#F05138", "pct": 2.0},
    ],
}

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100) {
      totalCount
      nodes {
        name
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
    contributionsCollection {
      totalCommitContributions
      contributionCalendar {
        totalContributions
      }
    }
  }
}
"""


def fetch_github_stats(token: str) -> dict:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "chunnylab-profile-hud",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL error: {data['errors']}")

    user = data["data"]["user"]
    repos = user["repositories"]
    contrib = user["contributionsCollection"]

    lang_totals: dict[str, dict] = {}
    for repo in repos["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name in EXCLUDED_LANGUAGES:
                continue
            color = edge["node"]["color"] or "#38bdf8"
            if name not in lang_totals:
                lang_totals[name] = {"name": name, "color": color, "bytes": 0}
            lang_totals[name]["bytes"] += edge["size"]

    sorted_langs = sorted(lang_totals.values(), key=lambda x: x["bytes"], reverse=True)[:5]
    total_bytes = sum(x["bytes"] for x in sorted_langs) or 1
    languages = [
        {
            "name": item["name"],
            "color": item["color"],
            "pct": round(item["bytes"] * 100.0 / total_bytes, 1),
        }
        for item in sorted_langs
    ]

    return {
        "public_repos": repos["totalCount"],
        "total_contributions": contrib["contributionCalendar"]["totalContributions"],
        "commit_contributions": contrib["totalCommitContributions"],
        "languages": languages or FALLBACK_STATS["languages"],
    }


def now_bkk_str() -> str:
    tz = datetime.timezone(datetime.timedelta(hours=7))
    return datetime.datetime.now(tz).strftime("%Y-%m-%d %H:%M ICT")


def render_hero_svg(stats: dict, theme: str, sync_time: str) -> str:
    if theme == "dark":
        c = {
            "bg": "#060a10",
            "bg2": "#0b1220",
            "panel": "#0c1422",
            "term": "#080d16",
            "border": "#1e2d44",
            "border_hi": "#22d3ee",
            "grid": "#132033",
            "text": "#e6edf3",
            "muted": "#8b9eb5",
            "dim": "#52657d",
            "cyan": "#22d3ee",
            "emerald": "#10b981",
            "amber": "#f59e0b",
            "scan": "#22d3ee",
            "scan_op": "0.09",
            "chip_bg": "#101b2d",
            "chip_border": "#213654",
            "kpi_bg": "#09101b",
            "bar_bg": "#152236",
        }
    else:
        c = {
            "bg": "#f6f8fb",
            "bg2": "#edf2f8",
            "panel": "#ffffff",
            "term": "#f1f5f9",
            "border": "#cbd5e1",
            "border_hi": "#0284c7",
            "grid": "#e2e8f0",
            "text": "#0f172a",
            "muted": "#475569",
            "dim": "#64748b",
            "cyan": "#0284c7",
            "emerald": "#059669",
            "amber": "#d97706",
            "scan": "#0284c7",
            "scan_op": "0.07",
            "chip_bg": "#e0f2fe",
            "chip_border": "#bae6fd",
            "kpi_bg": "#f8fafc",
            "bar_bg": "#e2e8f0",
        }

    # Build stacked language bar (width = 414px, x = 736)
    bar_x = 736.0
    bar_y = 228
    bar_w = 414.0
    bar_h = 10
    langs = stats["languages"]
    total_pct = sum(item["pct"] for item in langs) or 100.0

    bar_segments = []
    legend_items = []
    cur_x = bar_x
    for idx, item in enumerate(langs):
        seg_w = (item["pct"] / total_pct) * bar_w
        if idx == len(langs) - 1:
            seg_w = max(2.0, bar_x + bar_w - cur_x)
        color = html.escape(item["color"])
        bar_segments.append(
            f'<rect x="{cur_x:.1f}" y="{bar_y}" width="{max(2.0, seg_w - 2):.1f}" height="{bar_h}" rx="2" fill="{color}"/>'
        )
        cur_x += seg_w

        # 2-row legend: 3 on row 1, 2 on row 2
        row = idx // 3
        col = idx % 3
        lx = 736 + col * 140
        ly = 256 + row * 20
        name = html.escape(item["name"])
        pct = f"{item['pct']:.1f}%"
        legend_items.append(
            f'<circle cx="{lx + 4}" cy="{ly - 4}" r="3.5" fill="{color}"/>'
            f'<text x="{lx + 13}" y="{ly}" class="legend-name">{name}</text>'
            f'<text x="{lx + 126}" y="{ly}" text-anchor="end" class="legend-pct">{pct}</text>'
        )

    repos_val = html.escape(str(stats["public_repos"]))
    contrib_val = html.escape(str(stats["total_contributions"]))
    commits_val = html.escape(str(stats["commit_contributions"]))
    sync_esc = html.escape(sync_time)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 330" width="1200" height="330" role="img" aria-label="chunnylab Terminal Telemetry HUD">
  <defs>
    <pattern id="grid-{theme}" width="24" height="24" patternUnits="userSpaceOnUse">
      <path d="M 24 0 L 0 0 0 24" fill="none" stroke="{c['grid']}" stroke-width="1"/>
    </pattern>
    <linearGradient id="bg-grad-{theme}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{c['bg']}"/>
      <stop offset="100%" stop-color="{c['bg2']}"/>
    </linearGradient>
    <linearGradient id="scan-grad-{theme}" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{c['scan']}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{c['scan']}" stop-opacity="{c['scan_op']}"/>
      <stop offset="100%" stop-color="{c['scan']}" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="outer-clip-{theme}">
      <rect x="2" y="2" width="1196" height="326" rx="14"/>
    </clipPath>
  </defs>

  <style>
    .mono {{ font-family: ui-monospace, 'SFMono-Regular', 'JetBrains Mono', Menlo, Consolas, monospace; }}
    .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, Helvetica, Arial, sans-serif; }}
    .title {{ font-family: ui-monospace, 'SFMono-Regular', 'JetBrains Mono', Menlo, Consolas, monospace; font-size: 38px; font-weight: 800; fill: {c['text']}; letter-spacing: -0.5px; }}
    .subtitle {{ font-family: ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace; font-size: 13px; font-weight: 700; fill: {c['cyan']}; letter-spacing: 1.4px; }}
    .eyebrow {{ font-family: ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace; font-size: 11px; font-weight: 600; fill: {c['muted']}; letter-spacing: 1.1px; }}
    .term-cmd {{ font-family: ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace; font-size: 12.5px; fill: {c['cyan']}; font-weight: 600; }}
    .term-out {{ font-family: ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace; font-size: 12.5px; fill: {c['text']}; }}
    .term-dim {{ font-family: ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace; font-size: 12px; fill: {c['muted']}; }}
    .kpi-label {{ font-family: ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace; font-size: 10px; font-weight: 700; fill: {c['muted']}; letter-spacing: 0.8px; }}
    .kpi-val {{ font-family: ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace; font-size: 26px; font-weight: 800; fill: {c['text']}; }}
    .section-tag {{ font-family: ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace; font-size: 10.5px; font-weight: 700; fill: {c['muted']}; letter-spacing: 1.2px; }}
    .legend-name {{ font-family: ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace; font-size: 11px; fill: {c['text']}; }}
    .legend-pct {{ font-family: ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace; font-size: 11px; fill: {c['muted']}; }}
    .footer {{ font-family: ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace; font-size: 10px; fill: {c['dim']}; letter-spacing: 0.7px; }}
    .pulse {{ animation: pulse 2.2s ease-in-out infinite; transform-origin: center; }}
    .blink {{ animation: blink 1.1s steps(2, start) infinite; }}
    .scanline {{ animation: scan 6.5s linear infinite; }}
    .wave {{ stroke-dasharray: 280; stroke-dashoffset: 280; animation: wave 3.6s linear infinite; }}
    @keyframes pulse {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.35; }}
    }}
    @keyframes blink {{
      0%, 49% {{ opacity: 1; }}
      50%, 100% {{ opacity: 0; }}
    }}
    @keyframes scan {{
      0% {{ transform: translateY(-70px); }}
      100% {{ transform: translateY(360px); }}
    }}
    @keyframes wave {{
      0% {{ stroke-dashoffset: 280; }}
      100% {{ stroke-dashoffset: -280; }}
    }}
  </style>

  <!-- Outer Frame -->
  <g clip-path="url(#outer-clip-{theme})">
    <rect x="0" y="0" width="1200" height="330" fill="url(#bg-grad-{theme})"/>
    <rect x="0" y="0" width="1200" height="330" fill="url(#grid-{theme})" opacity="0.65"/>
    <!-- Animated HUD Scan Beam -->
    <rect class="scanline" x="0" y="0" width="1200" height="64" fill="url(#scan-grad-{theme})"/>
  </g>
  <rect x="2" y="2" width="1196" height="326" rx="14" fill="none" stroke="{c['border']}" stroke-width="1.5"/>

  <!-- Tactical Corner Brackets -->
  <path d="M 16 28 L 16 14 L 30 14" fill="none" stroke="{c['cyan']}" stroke-width="2"/>
  <path d="M 1170 14 L 1184 14 L 1184 28" fill="none" stroke="{c['cyan']}" stroke-width="2"/>
  <path d="M 16 302 L 16 316 L 30 316" fill="none" stroke="{c['cyan']}" stroke-width="2"/>
  <path d="M 1170 316 L 1184 316 L 1184 302" fill="none" stroke="{c['cyan']}" stroke-width="2"/>

  <!-- LEFT PANEL: IDENTITY + TERMINAL -->
  <rect x="28" y="26" width="664" height="278" rx="10" fill="{c['panel']}" stroke="{c['border']}" stroke-width="1.2"/>

  <!-- Status Strip -->
  <circle class="pulse" cx="48" cy="48" r="4.5" fill="{c['emerald']}"/>
  <text x="61" y="52" class="eyebrow">SYS.ONLINE  //  CHUNNYLAB.COM  //  BKK UTC+7</text>
  <text x="672" y="52" text-anchor="end" class="eyebrow">NODE: HOME-K3S-01</text>
  <line x1="28" y1="64" x2="692" y2="64" stroke="{c['border']}" stroke-width="1"/>

  <!-- Title & Tagline -->
  <text x="48" y="112" class="title">@chunnylab</text>
  <text x="48" y="136" class="subtitle">OVERENGINEERING KING  |  INFRA &amp;&amp; AI TOOLS</text>

  <!-- Embedded Terminal Window -->
  <rect x="44" y="152" width="632" height="136" rx="8" fill="{c['term']}" stroke="{c['border']}" stroke-width="1"/>
  <circle cx="60" cy="166" r="3.5" fill="#ef4444"/>
  <circle cx="72" cy="166" r="3.5" fill="#f59e0b"/>
  <circle cx="84" cy="166" r="3.5" fill="#10b981"/>
  <text x="100" y="170" class="footer">zsh  /home/chunnylab/telemetry</text>
  <line x1="44" y1="178" x2="676" y2="178" stroke="{c['border']}" stroke-width="1"/>

  <text x="58" y="201" class="term-cmd">$ whoami</text>
  <text x="148" y="201" class="term-out">chunny  //  homelab, cloud infra &amp; AI agent harnesses</text>

  <text x="58" y="225" class="term-cmd">$ stack</text>
  <text x="148" y="225" class="term-out">Go · Python · Shell · Swift · TypeScript · Terraform · k3s</text>

  <text x="58" y="249" class="term-cmd">$ cloud</text>
  <text x="148" y="249" class="term-out">Cloudflare Workers · AWS · Tailscale · Linux · NVIDIA NVENC</text>

  <text x="58" y="273" class="term-cmd">$ focus</text>
  <text x="148" y="273" class="term-dim">fail-closed ops tooling &amp; zero-friction CLI agent control</text>
  <rect class="blink" x="562" y="261" width="8" height="14" rx="1.5" fill="{c['cyan']}"/>

  <!-- RIGHT PANEL: LIVE TELEMETRY -->
  <rect x="712" y="26" width="460" height="278" rx="10" fill="{c['panel']}" stroke="{c['border']}" stroke-width="1.2"/>

  <!-- Telemetry Header + Oscilloscope -->
  <text x="736" y="52" class="section-tag">LIVE TELEMETRY</text>
  <path d="M 862 48 L 892 48 L 900 38 L 908 56 L 916 42 L 922 48 L 958 48 L 966 40 L 972 54 L 979 48 L 1018 48"
        fill="none" stroke="{c['border']}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
  <path class="wave" d="M 862 48 L 892 48 L 900 38 L 908 56 L 916 42 L 922 48 L 958 48 L 966 40 L 972 54 L 979 48 L 1018 48"
        fill="none" stroke="{c['cyan']}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="1150" y="52" text-anchor="end" class="eyebrow" fill="{c['emerald']}">API OK</text>
  <line x1="712" y1="64" x2="1172" y2="64" stroke="{c['border']}" stroke-width="1"/>

  <!-- 3 KPI Cards -->
  <rect x="736" y="82" width="130" height="82" rx="8" fill="{c['kpi_bg']}" stroke="{c['border']}" stroke-width="1"/>
  <text x="750" y="104" class="kpi-label">CONTRIB (1Y)</text>
  <text x="750" y="140" class="kpi-val">{contrib_val}</text>
  <rect x="750" y="150" width="36" height="3" rx="1.5" fill="{c['cyan']}"/>

  <rect x="878" y="82" width="130" height="82" rx="8" fill="{c['kpi_bg']}" stroke="{c['border']}" stroke-width="1"/>
  <text x="892" y="104" class="kpi-label">PUBLIC REPOS</text>
  <text x="892" y="140" class="kpi-val">{repos_val}</text>
  <rect x="892" y="150" width="36" height="3" rx="1.5" fill="{c['emerald']}"/>

  <rect x="1020" y="82" width="130" height="82" rx="8" fill="{c['kpi_bg']}" stroke="{c['border']}" stroke-width="1"/>
  <text x="1034" y="104" class="kpi-label">COMMITS (1Y)</text>
  <text x="1034" y="140" class="kpi-val">{commits_val}</text>
  <rect x="1034" y="150" width="36" height="3" rx="1.5" fill="{c['amber']}"/>

  <!-- Language Mix -->
  <text x="736" y="214" class="section-tag">PUBLIC CODE MIX</text>
  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="3" fill="{c['bar_bg']}"/>
  {''.join(bar_segments)}
  {''.join(legend_items)}

  <!-- Telemetry Footer -->
  <line x1="736" y1="286" x2="1150" y2="286" stroke="{c['border']}" stroke-width="1"/>
  <text x="736" y="298" class="footer">SYNC {sync_esc}</text>
  <text x="1150" y="298" text-anchor="end" class="footer">AUTO-BUILD: GITHUB ACTIONS</text>
</svg>
"""


def render_systems_svg(theme: str) -> str:
    if theme == "dark":
        c = {
            "bg": "#060a10",
            "panel": "#0c1422",
            "card": "#09101b",
            "border": "#1e2d44",
            "grid": "#132033",
            "text": "#e6edf3",
            "muted": "#8b9eb5",
            "dim": "#5a6f88",
            "cyan": "#22d3ee",
            "emerald": "#10b981",
            "amber": "#f59e0b",
            "bus": "#1e3a5f",
        }
    else:
        c = {
            "bg": "#f6f8fb",
            "panel": "#ffffff",
            "card": "#f8fafc",
            "border": "#cbd5e1",
            "grid": "#e2e8f0",
            "text": "#0f172a",
            "muted": "#475569",
            "dim": "#64748b",
            "cyan": "#0284c7",
            "emerald": "#059669",
            "amber": "#d97706",
            "bus": "#bae6fd",
        }

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 268" width="1200" height="268" role="img" aria-label="chunnylab System Topology">
  <defs>
    <pattern id="sgrid-{theme}" width="24" height="24" patternUnits="userSpaceOnUse">
      <path d="M 24 0 L 0 0 0 24" fill="none" stroke="{c['grid']}" stroke-width="1"/>
    </pattern>
  </defs>

  <style>
    .hdr {{ font-family: ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace; font-size: 11px; font-weight: 700; fill: {c['muted']}; letter-spacing: 1.4px; }}
    .node-id {{ font-family: ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace; font-size: 10px; font-weight: 700; letter-spacing: 1px; }}
    .node-title {{ font-family: ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace; font-size: 15px; font-weight: 800; fill: {c['text']}; }}
    .item-name {{ font-family: ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace; font-size: 12px; font-weight: 700; fill: {c['text']}; }}
    .item-desc {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, Helvetica, Arial, sans-serif; font-size: 11.5px; fill: {c['muted']}; }}
    .tag {{ font-family: ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace; font-size: 10px; fill: {c['dim']}; }}
    .bus-flow {{ stroke-dasharray: 8 10; animation: flow 1.8s linear infinite; }}
    @keyframes flow {{
      0% {{ stroke-dashoffset: 36; }}
      100% {{ stroke-dashoffset: 0; }}
    }}
  </style>

  <rect x="2" y="2" width="1196" height="264" rx="14" fill="{c['bg']}" stroke="{c['border']}" stroke-width="1.5"/>
  <rect x="2" y="2" width="1196" height="264" rx="14" fill="url(#sgrid-{theme})" opacity="0.5"/>

  <!-- Top Bus Bar -->
  <text x="30" y="30" class="hdr">SYSTEM TOPOLOGY  //  ACTIVE DOMAINS</text>
  <text x="1170" y="30" text-anchor="end" class="hdr">3 NODES  //  PRODUCTION + HOMELAB</text>

  <!-- Animated Bus Lines -->
  <line x1="205" y1="44" x2="995" y2="44" stroke="{c['bus']}" stroke-width="2"/>
  <line class="bus-flow" x1="205" y1="44" x2="995" y2="44" stroke="{c['cyan']}" stroke-width="2"/>
  <line x1="205" y1="44" x2="205" y2="62" stroke="{c['cyan']}" stroke-width="2"/>
  <line x1="600" y1="44" x2="600" y2="62" stroke="{c['emerald']}" stroke-width="2"/>
  <line x1="995" y1="44" x2="995" y2="62" stroke="{c['amber']}" stroke-width="2"/>
  <circle cx="205" cy="44" r="4" fill="{c['cyan']}"/>
  <circle cx="600" cy="44" r="4" fill="{c['emerald']}"/>
  <circle cx="995" cy="44" r="4" fill="{c['amber']}"/>

  <!-- NODE 01: AI AGENT HARNESSES -->
  <rect x="28" y="62" width="354" height="184" rx="10" fill="{c['panel']}" stroke="{c['border']}" stroke-width="1.2"/>
  <rect x="28" y="62" width="354" height="4" rx="2" fill="{c['cyan']}"/>
  <text x="46" y="88" class="node-id" fill="{c['cyan']}">NODE 01 // AGENT TOOLING</text>
  <text x="46" y="109" class="node-title">AI Agent Harnesses</text>
  <line x1="46" y1="120" x2="364" y2="120" stroke="{c['border']}" stroke-width="1"/>

  <text x="46" y="142" class="item-name">remote-cli-harness</text>
  <text x="364" y="142" text-anchor="end" class="tag">Go / tmux / TOTP</text>
  <text x="46" y="158" class="item-desc">Control local CLI coding agents over Telegram</text>

  <text x="46" y="182" class="item-name">agent-usage-bar</text>
  <text x="364" y="182" text-anchor="end" class="tag">Swift / macOS</text>
  <text x="46" y="198" class="item-desc">Native menu bar monitor for Claude &amp; Z.AI quotas</text>

  <text x="46" y="222" class="item-name">zeroskim · claude-swap · no-ai-coauthor</text>
  <text x="46" y="236" class="tag">Python / Shell / Git hooks</text>

  <!-- NODE 02: INFRA & HOMELAB -->
  <rect x="423" y="62" width="354" height="184" rx="10" fill="{c['panel']}" stroke="{c['border']}" stroke-width="1.2"/>
  <rect x="423" y="62" width="354" height="4" rx="2" fill="{c['emerald']}"/>
  <text x="441" y="88" class="node-id" fill="{c['emerald']}">NODE 02 // INFRASTRUCTURE</text>
  <text x="441" y="109" class="node-title">Homelab &amp; Cloud Ops</text>
  <line x1="441" y1="120" x2="759" y2="120" stroke="{c['border']}" stroke-width="1"/>

  <text x="441" y="142" class="item-name">home-k3s-first</text>
  <text x="759" y="142" text-anchor="end" class="tag">k3s / Hybrid</text>
  <text x="441" y="158" class="item-desc">Home k3s primary runner with checked cloud fallback</text>

  <text x="441" y="182" class="item-name">aws-lab-terraform</text>
  <text x="759" y="182" text-anchor="end" class="tag">HCL / AWS</text>
  <text x="441" y="198" class="item-desc">Modular Terraform lab environments for AWS SAA</text>

  <text x="441" y="222" class="item-name">sunshine-headless-vram · toss · ResSwap</text>
  <text x="441" y="236" class="tag">NVIDIA NVENC / Linux / SSH</text>

  <!-- NODE 03: REAL-WORLD AUTOMATION -->
  <rect x="818" y="62" width="354" height="184" rx="10" fill="{c['panel']}" stroke="{c['border']}" stroke-width="1.2"/>
  <rect x="818" y="62" width="354" height="4" rx="2" fill="{c['amber']}"/>
  <text x="836" y="88" class="node-id" fill="{c['amber']}">NODE 03 // SYSTEMS &amp; WEB</text>
  <text x="836" y="109" class="node-title">Automation &amp; Edge Web</text>
  <line x1="836" y1="120" x2="1154" y2="120" stroke="{c['border']}" stroke-width="1"/>

  <text x="836" y="142" class="item-name">plam</text>
  <text x="1154" y="142" text-anchor="end" class="tag">Python / Hybrid LLM</text>
  <text x="836" y="158" class="item-desc">Voice-to-ops assistant: Calendar, Notion, LINE, YT</text>

  <text x="836" y="182" class="item-name">notion-task · weather</text>
  <text x="1154" y="182" text-anchor="end" class="tag">PARA / Telemetry</text>
  <text x="836" y="198" class="item-desc">Second Brain planner &amp; Sai Mai flood forecast board</text>

  <text x="836" y="222" class="item-name">chunnylab.com</text>
  <text x="836" y="236" class="tag">Astro / Cloudflare Workers / D1 / R2</text>
</svg>
"""


def main() -> int:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    stats = FALLBACK_STATS

    if token:
        try:
            stats = fetch_github_stats(token)
        except Exception as exc:
            print(f"Warning: falling back to cached stats ({exc})", file=sys.stderr)
    else:
        print("Info: GITHUB_TOKEN not set; using fallback stats.", file=sys.stderr)

    sync_time = now_bkk_str()

    (ASSETS_DIR / "hud-banner-dark.svg").write_text(
        render_hero_svg(stats, "dark", sync_time), encoding="utf-8"
    )
    (ASSETS_DIR / "hud-banner-light.svg").write_text(
        render_hero_svg(stats, "light", sync_time), encoding="utf-8"
    )
    (ASSETS_DIR / "systems-dark.svg").write_text(
        render_systems_svg("dark"), encoding="utf-8"
    )
    (ASSETS_DIR / "systems-light.svg").write_text(
        render_systems_svg("light"), encoding="utf-8"
    )

    print(
        f"Generated 4 HUD SVGs at {ASSETS_DIR} "
        f"(repos={stats['public_repos']}, contrib={stats['total_contributions']}, sync={sync_time})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
