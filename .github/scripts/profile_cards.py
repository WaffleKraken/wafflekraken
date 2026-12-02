"""Render themed GitHub stats and top-language SVG cards for the profile README.

Runs inside GitHub Actions with GITHUB_TOKEN. Pass --sample to render with
made-up numbers for a local preview.
"""

import json
import os
import sys
import urllib.request
from html import escape
from pathlib import Path

BG = "#0B1E3F"
GOLD = "#F5B83D"
TEAL = "#1FB6C1"
TEXT = "#E6EDF3"
MUTED = "#8B98A9"
FONT = "'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"

QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    followers { totalCount }
    pullRequests { totalCount }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      totalPullRequestContributions
      contributionCalendar { totalContributions }
    }
    repositories(ownerAffiliations: OWNER, isFork: false, first: 100, after: $after) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""


def graphql(token, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.load(resp)
    if body.get("errors"):
        raise SystemExit(f"GraphQL error: {body['errors']}")
    return body["data"]["user"]


def fetch(login, token):
    after, repos, user = None, [], None
    while True:
        user = graphql(token, {"login": login, "after": after})
        page = user["repositories"]
        repos.extend(page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            break
        after = page["pageInfo"]["endCursor"]

    langs = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            entry = langs.setdefault(name, {"size": 0, "color": edge["node"]["color"] or TEAL})
            entry["size"] += edge["size"]

    cc = user["contributionsCollection"]
    return {
        "stats": [
            ("Contributions this year", cc["contributionCalendar"]["totalContributions"]),
            ("Commits this year", cc["totalCommitContributions"] + cc["restrictedContributionsCount"]),
            ("Pull requests", user["pullRequests"]["totalCount"]),
            ("Repositories", user["repositories"]["totalCount"]),
            ("Stars earned", sum(r["stargazerCount"] for r in repos)),
        ],
        "langs": langs,
    }


def sample():
    return {
        "stats": [
            ("Contributions this year", 1284),
            ("Commits this year", 967),
            ("Pull requests", 58),
            ("Repositories", 23),
            ("Stars earned", 12),
        ],
        "langs": {
            "TypeScript": {"size": 420000, "color": "#3178c6"},
            "Python": {"size": 260000, "color": "#3572A5"},
            "Java": {"size": 140000, "color": "#b07219"},
            "HTML": {"size": 90000, "color": "#e34c26"},
            "CSS": {"size": 60000, "color": "#563d7c"},
            "JavaScript": {"size": 40000, "color": "#f1e05a"},
            "Shell": {"size": 8000, "color": "#89e051"},
        },
    }


def fmt(n):
    return f"{n / 1000:.1f}k" if n >= 10000 else f"{n:,}"


def card(width, height, title, body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">
<style>
  .t {{ font: 600 18px {FONT}; fill: {GOLD}; }}
  .l {{ font: 400 14px {FONT}; fill: {TEXT}; }}
  .v {{ font: 700 14px {FONT}; fill: {TEXT}; }}
  .m {{ font: 400 12px {FONT}; fill: {MUTED}; }}
  .row {{ opacity: 0; animation: in .5s ease-out forwards; }}
  @keyframes in {{ from {{ opacity: 0; transform: translateX(-8px); }} to {{ opacity: 1; transform: none; }} }}
  @media (prefers-reduced-motion: reduce) {{ .row {{ animation: none; opacity: 1; }} }}
</style>
<rect width="{width}" height="{height}" rx="10" fill="{BG}"/>
<text x="25" y="36" class="t">{escape(title)}</text>
{body}
</svg>
"""


def stats_svg(stats):
    icons = ["✦", "⌁", "⇄", "▣", "★"]
    rows = []
    for i, (label, value) in enumerate(stats):
        y = 72 + i * 26
        rows.append(
            f'<g class="row" style="animation-delay:{i * 120}ms">'
            f'<text x="25" y="{y}" class="l" fill="{TEAL}" style="fill:{TEAL}">{icons[i]}</text>'
            f'<text x="48" y="{y}" class="l">{escape(label)}</text>'
            f'<text x="330" y="{y}" class="v" text-anchor="end">{fmt(value)}</text></g>'
        )
    ring_cx, ring_cy, r = 405, 112, 42
    total = stats[0][1]
    ring = (
        f'<circle cx="{ring_cx}" cy="{ring_cy}" r="{r}" fill="none" stroke="{GOLD}" stroke-opacity=".2" stroke-width="7"/>'
        f'<circle cx="{ring_cx}" cy="{ring_cy}" r="{r}" fill="none" stroke="{GOLD}" stroke-width="7" stroke-linecap="round" '
        f'stroke-dasharray="{2 * 3.1416 * r:.1f}" stroke-dashoffset="{2 * 3.1416 * r:.1f}" transform="rotate(-90 {ring_cx} {ring_cy})">'
        f'<animate attributeName="stroke-dashoffset" to="0" dur="1.2s" fill="freeze"/></circle>'
        f'<text x="{ring_cx}" y="{ring_cy + 6}" class="v" text-anchor="middle" style="font-size:20px">{fmt(total)}</text>'
        f'<text x="{ring_cx}" y="{ring_cy + 66}" class="m" text-anchor="middle">this year</text>'
    )
    return card(470, 210, "WaffleKraken's GitHub stats", "\n".join(rows) + ring)


def langs_svg(langs, limit=6):
    top = sorted(langs.items(), key=lambda kv: kv[1]["size"], reverse=True)[:limit]
    total = sum(v["size"] for _, v in top) or 1
    width, bar_w = 350, 300
    parts, x = [], 25.0
    for name, v in top:
        w = bar_w * v["size"] / total
        parts.append(f'<rect x="{x:.2f}" y="54" width="{w:.2f}" height="10" fill="{v["color"]}"/>')
        x += w
    bar = (
        f'<clipPath id="c"><rect x="25" y="54" width="{bar_w}" height="10" rx="5"/></clipPath>'
        f'<g clip-path="url(#c)">{"".join(parts)}</g>'
    )
    legend = []
    for i, (name, v) in enumerate(top):
        col, row = i % 2, i // 2
        lx, ly = 25 + col * 160, 94 + row * 28
        legend.append(
            f'<g class="row" style="animation-delay:{i * 100}ms">'
            f'<circle cx="{lx + 5}" cy="{ly - 4}" r="5" fill="{v["color"]}"/>'
            f'<text x="{lx + 16}" y="{ly}" class="l">{escape(name)}</text>'
            f'<text x="{lx + 145}" y="{ly}" class="m" text-anchor="end">{100 * v["size"] / total:.1f}%</text></g>'
        )
    height = 94 + ((len(top) + 1) // 2) * 28
    return card(width, max(height, 210), "Most used languages", bar + "\n".join(legend))


def main():
    out = Path(sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "dist")
    out.mkdir(parents=True, exist_ok=True)
    if "--sample" in sys.argv:
        data = sample()
    else:
        data = fetch(os.environ["GITHUB_USER"], os.environ["GITHUB_TOKEN"])
    (out / "stats.svg").write_text(stats_svg(data["stats"]), encoding="utf-8")
    (out / "langs.svg").write_text(langs_svg(data["langs"]), encoding="utf-8")
    print(f"Wrote cards to {out}/")


if __name__ == "__main__":
    main()
