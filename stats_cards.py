"""Generate neon pixel-style GitHub stats cards as SVG files.

Runs inside GitHub Actions. Reads GITHUB_TOKEN and USERNAME from the
environment, writes stats/stats.svg and stats/languages.svg.
Uses only the Python standard library.
"""
import json
import os
import urllib.request

USER = os.environ.get("USERNAME", "Samy-in")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT = os.environ.get("OUT_DIR", "stats")
SKIP_LANGS = {"Jupyter Notebook"}  # notebooks are huge and swamp the chart

BG, PANEL, PINK, CYAN, PURPLE, YELLOW, WHITE, DIM = (
    "#0a0416", "#140a28", "#ff2bd6", "#00f0ff", "#9d4edd", "#f9f871", "#f0ebff", "#7a5aa8")
FONT = "'Courier New', ui-monospace, monospace"


def api(url, data=None):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data else None)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "stats-cards")
    if TOKEN:
        req.add_header("Authorization", f"Bearer {TOKEN}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def rest_get_all(url):
    items, page = [], 1
    while True:
        batch = api(f"{url}{'&' if '?' in url else '?'}per_page=100&page={page}")
        items += batch
        if len(batch) < 100:
            return items
        page += 1


def collect():
    user = api(f"https://api.github.com/users/{USER}")
    repos = [r for r in rest_get_all(f"https://api.github.com/users/{USER}/repos?type=owner") if not r["fork"]]
    stars = sum(r["stargazers_count"] for r in repos)
    langs = {}
    for r in repos:
        try:
            for name, size in api(r["languages_url"]).items():
                if name in SKIP_LANGS:
                    continue
                langs[name] = langs.get(name, 0) + size
        except Exception:
            pass
    contributions = commits = prs = None
    try:
        q = {"query": "query($l:String!){user(login:$l){contributionsCollection{totalCommitContributions "
                      "restrictedContributionsCount contributionCalendar{totalContributions}}"
                      "pullRequests{totalCount}}}", "variables": {"l": USER}}
        u = api("https://api.github.com/graphql", q)["data"]["user"]
        cc = u["contributionsCollection"]
        contributions = cc["contributionCalendar"]["totalContributions"]
        commits = cc["totalCommitContributions"] + cc["restrictedContributionsCount"]
        prs = u["pullRequests"]["totalCount"]
    except Exception as e:  # GraphQL can be unavailable to some tokens; keep going
        print("graphql skipped:", e)
    return {
        "repos": len(repos), "stars": stars, "followers": user.get("followers", 0),
        "contributions": contributions, "commits": commits, "prs": prs, "langs": langs,
    }


def frame(w, h, title, body):
    pixels = "".join(f'<rect x="{x}" y="{y}" width="4" height="4" fill="{c}"/>'
                     for x, y, c in [(8, 8, PINK), (w - 12, 8, CYAN), (8, h - 12, CYAN), (w - 12, h - 12, PINK)])
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
<style>
  text {{ font-family: {FONT}; }}
  .t {{ fill: {PINK}; font-size: 15px; font-weight: 700; letter-spacing: 2px; }}
  .k {{ fill: {DIM}; font-size: 13px; }}
  .v {{ fill: {WHITE}; font-size: 15px; font-weight: 700; }}
  .blink {{ animation: b 1.2s steps(2) infinite; }}
  @keyframes b {{ 50% {{ opacity: 0; }} }}
</style>
<rect width="{w}" height="{h}" rx="6" fill="{BG}"/>
<rect x="3" y="3" width="{w - 6}" height="{h - 6}" rx="4" fill="{PANEL}" stroke="{PURPLE}" stroke-width="2"/>
{pixels}
<text x="24" y="36" class="t">{title}</text><rect x="{24 + int(len(title) * 13.2) + 4}" y="24" width="9" height="14" fill="{CYAN}" class="blink"/>
<rect x="24" y="46" width="{w - 48}" height="2" fill="{PURPLE}"/>
{body}
</svg>'''


def stats_svg(s):
    rows = [("REPOS", s["repos"]), ("STARS EARNED", s["stars"]), ("FOLLOWERS", s["followers"])]
    if s["contributions"] is not None:
        rows = [("CONTRIBUTIONS (1Y)", s["contributions"]), ("COMMITS (1Y)", s["commits"]),
                ("PULL REQUESTS", s["prs"])] + rows
    body, y = "", 76
    for i, (k, v) in enumerate(rows):
        color = [PINK, CYAN, YELLOW][i % 3]
        body += (f'<rect x="24" y="{y - 10}" width="8" height="8" fill="{color}"/>'
                 f'<text x="42" y="{y}" class="k">{k}</text>'
                 f'<text x="376" y="{y}" class="v" text-anchor="end">{v}</text>')
        y += 26
    return frame(400, y + 6, "PLAYER STATS", body)


def lang_svg(langs):
    total = sum(langs.values()) or 1
    top = sorted(langs.items(), key=lambda kv: -kv[1])[:6]
    colors = [PINK, CYAN, YELLOW, PURPLE, "#00ffaa", "#ff6b9d"]
    body, y = "", 76
    for i, (name, size) in enumerate(top):
        pct = size / total
        blocks = max(1, round(pct * 16))
        bar = "".join(f'<rect x="{140 + b * 10}" y="{y - 11}" width="8" height="12" fill="{colors[i]}"/>' for b in range(blocks))
        bar += "".join(f'<rect x="{140 + b * 10}" y="{y - 11}" width="8" height="12" fill="#2d1446"/>' for b in range(blocks, 16))
        body += (f'<text x="24" y="{y}" class="k">{name[:14].upper()}</text>{bar}'
                 f'<text x="376" y="{y}" class="v" text-anchor="end">{pct * 100:.1f}%</text>')
        y += 26
    if not top:
        body = f'<text x="24" y="80" class="k">NO DATA YET</text>'; y = 100
    return frame(400, y + 6, "SKILL TREE", body)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    data = collect()
    print(json.dumps({k: v for k, v in data.items() if k != "langs"}))
    open(os.path.join(OUT, "stats.svg"), "w").write(stats_svg(data))
    open(os.path.join(OUT, "languages.svg"), "w").write(lang_svg(data["langs"]))
