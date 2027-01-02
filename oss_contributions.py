"""Auto-update the 'Open source contributions' section of the profile README.

Finds every open or merged pull request the user opened in repositories they
don't own, looks up each repo's stars, and rewrites the README between:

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
from datetime import datetime, timezone

USER = os.environ.get("USERNAME", "Samy-in")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
README = os.environ.get("README_PATH", "README.md")
MAX_PR_DETAILS = 100
BLOCKED_REPOS = {"ed-donner/llm_engineering"}  # excluded from the showcase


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
        data = api(
            f"https://api.github.com/search/issues?q={q}&sort=created&order=desc&per_page=100&page={page}"
        )
        batch = data.get("items", [])
        items += batch
        if len(batch) < 100:
            break
        page += 1
    return items


def collect(items):
    prs, repo_meta = [], {}
    for it in items[:MAX_PR_DETAILS]:
        full = it["repository_url"].split("/repos/")[1]
        if full.lower() in BLOCKED_REPOS or full.lower().startswith(USER.lower() + "/"):
            continue
        pr = it.get("pull_request", {})
        if pr.get("merged_at"):
            status = "merged"
        elif it["state"] == "open" and not it.get("draft"):
            status = "open"
        else:
            continue  # closed unmerged / drafts stay out of the showcase
        if full not in repo_meta:
            try:
                meta = api(f"https://api.github.com/repos/{full}")
                repo_meta[full] = {
                    "stars": meta.get("stargazers_count", 0),
                    "url": meta.get("html_url", f"https://github.com/{full}"),
                }
            except Exception:
                repo_meta[full] = {"stars": 0, "url": f"https://github.com/{full}"}
        prs.append(
            {
                "repo": full,
                "title": it["title"],
                "url": it["html_url"],
                "date": it["created_at"][:10],
                "status": status,
            }
        )
    return prs, repo_meta


def render(prs, repo_meta):
    today = datetime.now(timezone.utc).strftime("%d %b %Y")
    if not prs:
        return '<p align="center"><sub>No open source pull requests yet. First one loading…</sub></p>'

    merged = sum(1 for p in prs if p["status"] == "merged")
    open_ = sum(1 for p in prs if p["status"] == "open")
    projects = len({p["repo"] for p in prs})
    reach = sum(m["stars"] for m in repo_meta.values())
    reach_s = f"{reach / 1000:.0f}k" if reach >= 10000 else f"{reach:,}"
    prs.sort(key=lambda p: (p["status"] != "merged", -repo_meta[p["repo"]]["stars"], p["date"]))

    lines = [
        f'<p align="center"><b>{merged}</b> merged · <b>{open_}</b> open · '
        f'<b>{projects}</b> projects · <b>{reach_s}★</b> reach</p>',
        "",
        "| Project | Pull request | Status | Opened |",
        "|---|---|:---:|---|",
    ]
    for p in prs:
        meta = repo_meta[p["repo"]]
        title = " ".join(p["title"].replace("|", "/").split())
        badge = "✅ Merged" if p["status"] == "merged" else "🟡 Open"
        lines.append(
            f"| [{p['repo']}]({meta['url']}) ★ {meta['stars']:,} | "
            f"[{title}]({p['url']}) | {badge} | {p['date']} |"
        )
    lines += [
        "",
        f'<p align="center"><sub>Auto-updated daily by a GitHub Action · last run {today}</sub></p>',
    ]
    return "\n".join(lines)


def main():
    items = search_prs()
    block = render(*collect(items))
    text = open(README, encoding="utf-8").read()
    new = re.sub(
        r"(<!--OSS:START-->)(.*?)(<!--OSS:END-->)",
        lambda m: f"{m.group(1)}\n{block}\n{m.group(3)}",
        text,
        flags=re.S,
    )
    if new == text:
        print("README unchanged (markers missing or nothing new)")
    else:
        open(README, "w", encoding="utf-8", newline="\n").write(new)
    print(f"{len(items)} PRs searched")


if __name__ == "__main__":
    main()
