"""Auto-update the 'Open source contributions' section of the profile README.

Finds every pull request the user opened in repositories they don't own,
looks up each repo's stars and each PR's size, and rewrites the README
between these two markers:

    <!--OSS:START-->
    <!--OSS:END-->

Runs inside GitHub Actions (see .github/workflows/profile-update.yml).
Standard library only.
"""
import json
import os
import re
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone

USER = os.environ.get("USERNAME", "Samy-in")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
README = os.environ.get("README_PATH", "README.md")
MAX_ROWS = 8          # repos shown in the table
MAX_PR_DETAILS = 60   # PRs we fetch +/- line counts for


def api(url):
    req = urllib.request.Request(url)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "oss-contributions")
    if TOKEN:
        req.add_header("Authorization", f"Bearer {TOKEN}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def search_prs():
    q = urllib.parse.quote(f"type:pr author:{USER} -user:{USER}")
    items, page = [], 1
    while page <= 5:
        data = api(f"https://api.github.com/search/issues?q={q}&sort=created&order=desc&per_page=100&page={page}")
        items += data.get("items", [])
        if len(data.get("items", [])) < 100:
            break
        page += 1
    return items


def analyse(items):
    repos = defaultdict(lambda: {"merged": 0, "open": 0, "closed": 0, "add": 0, "del": 0,
                                 "latest": None, "stars": 0, "lang": None, "url": ""})
    for n, it in enumerate(items):
        full = it["repository_url"].split("/repos/")[1]
        r = repos[full]
        pr = it.get("pull_request", {})
        if pr.get("merged_at"):
            r["merged"] += 1
        elif it["state"] == "open":
            r["open"] += 1
        else:
            r["closed"] += 1
        if n < MAX_PR_DETAILS:
            try:
                d = api(pr["url"])
                r["add"] += d.get("additions", 0)
                r["del"] += d.get("deletions", 0)
            except Exception:
                pass
        if r["latest"] is None:
            r["latest"] = {"title": it["title"], "url": it["html_url"], "date": it["created_at"][:10]}
    for full, r in repos.items():
        try:
            meta = api(f"https://api.github.com/repos/{full}")
            r["stars"], r["lang"], r["url"] = meta.get("stargazers_count", 0), meta.get("language"), meta["html_url"]
        except Exception:
            r["url"] = f"https://github.com/{full}"
    return repos


def render(repos, items):
    merged = sum(r["merged"] for r in repos.values())
    open_ = sum(r["open"] for r in repos.values())
    added = sum(r["add"] for r in repos.values())
    removed = sum(r["del"] for r in repos.values())
    langs = sorted({r["lang"] for r in repos.values() if r["lang"]})
    reach = sum(r["stars"] for r in repos.values())
    today = datetime.now(timezone.utc).strftime("%d %b %Y")

    if not items:
        return "<p align=\"center\"><sub>No open source pull requests yet. First one loading…</sub></p>"

    lines = [
        f"<p align=\"center\"><b>{merged}</b> merged · <b>{open_}</b> in review · "
        f"<b>{len(repos)}</b> projects · <b>+{added:,} / −{removed:,}</b> lines · "
        f"<b>{reach:,}★</b> combined reach</p>",
        "",
        "| Project | ★ | My PRs | Lines | Latest contribution |",
        "|---|---:|---|---:|---|",
    ]
    ranked = sorted(repos.items(), key=lambda kv: (-kv[1]["merged"], -kv[1]["stars"]))[:MAX_ROWS]
    for full, r in ranked:
        badges = []
        if r["merged"]:
            badges.append(f"✅ {r['merged']} merged")
        if r["open"]:
            badges.append(f"🟡 {r['open']} open")
        title = r["latest"]["title"].replace("|", "/")[:60]
        lines.append(
            f"| [{full}]({r['url']}) | {r['stars']:,} | {' · '.join(badges) or '—'} | "
            f"+{r['add']:,} / −{r['del']:,} | [{title}]({r['latest']['url']}) <sub>{r['latest']['date']}</sub> |"
        )
    extra = f" · languages touched: {', '.join(langs)}" if langs else ""
    lines += ["", f"<p align=\"center\"><sub>Auto-updated daily by a GitHub Action · last run {today}{extra}</sub></p>"]
    return "\n".join(lines)


def main():
    items = search_prs()
    block = render(analyse(items), items)
    text = open(README, encoding="utf-8").read()
    new = re.sub(r"(<!--OSS:START-->)(.*?)(<!--OSS:END-->)", lambda m: f"{m.group(1)}\n{block}\n{m.group(3)}",
                 text, flags=re.S)
    if new == text:
        print("README unchanged (markers missing or nothing new)")
    open(README, "w", encoding="utf-8").write(new)
    print(f"{len(items)} PRs processed")


if __name__ == "__main__":
    main()
