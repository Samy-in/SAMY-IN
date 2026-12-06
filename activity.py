"""Auto-update the 'Latest activity' section of the profile README.

Reads the user's public GitHub events (last 90 days), keeps the meaningful
ones (merged/opened PRs, new repos, releases, pushes with their commit
message) and writes the newest few between:

    <!--ACTIVITY:START-->
    <!--ACTIVITY:END-->

Standard library only. Runs in .github/workflows/profile-update.yml.
"""
import json
import os
import re
import urllib.request
from datetime import datetime, timezone

USER = os.environ.get("USERNAME", "Samy-in")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
README = os.environ.get("README_PATH", "README.md")
MAX_ITEMS = 6
SKIP_REPOS = {f"{USER}/{USER}".lower()}  # ignore the profile repo's own auto-commits


def api(url):
    req = urllib.request.Request(url)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "profile-activity")
    if TOKEN:
        req.add_header("Authorization", f"Bearer {TOKEN}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def ago(iso):
    then = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    days = (datetime.now(timezone.utc) - then).days
    if days == 0:
        return "today"
    if days == 1:
        return "yesterday"
    if days < 30:
        return f"{days} days ago"
    return then.strftime("%d %b %Y")


def link(repo):
    return f"[{repo}](https://github.com/{repo})"


def describe(e):
    repo, p, t = e["repo"]["name"], e.get("payload", {}), e["type"]
    if repo.lower() in SKIP_REPOS:
        return None
    if t == "PullRequestEvent":
        pr = p.get("pull_request", {})
        title = pr.get("title", "pull request").replace("|", "/")[:70]
        url = pr.get("html_url", f"https://github.com/{repo}")
        if p.get("action") == "closed" and pr.get("merged"):
            return f"✅ Merged [{title}]({url}) into {link(repo)}"
        if p.get("action") == "opened":
            return f"🔀 Opened [{title}]({url}) in {link(repo)}"
        return None
    if t == "PushEvent":
        commits = p.get("commits") or []
        n = p.get("size") or len(commits)
        if not n:  # GitHub may omit commit details from push events
            return f"⚡ Pushed new work to {link(repo)}"
        msg = commits[-1]["message"].splitlines()[0][:70] if commits else "new commits"
        plural = "commit" if n == 1 else "commits"
        return f"⚡ Pushed {n} {plural} to {link(repo)}: <i>{msg}</i>"
    if t == "CreateEvent" and p.get("ref_type") == "repository":
        return f"🆕 Created {link(repo)}"
    if t == "ReleaseEvent" and p.get("action") == "published":
        rel = p.get("release", {})
        return f"🚀 Released [{rel.get('tag_name', 'a new version')}]({rel.get('html_url', '')}) of {link(repo)}"
    if t == "IssuesEvent" and p.get("action") == "opened":
        iss = p.get("issue", {})
        return f"🐛 Opened issue [{iss.get('title', '')[:70]}]({iss.get('html_url', '')}) in {link(repo)}"
    if t == "PublicEvent":
        return f"🌍 Open-sourced {link(repo)}"
    return None


def main():
    events = []
    for page in (1, 2, 3):
        batch = api(f"https://api.github.com/users/{USER}/events/public?per_page=100&page={page}")
        events += batch
        if len(batch) < 100:
            break
    rows, seen = [], set()
    for e in events:
        text = describe(e)
        if not text:
            continue
        key = (e["type"], e["repo"]["name"]) if e["type"] == "PushEvent" else text
        if key in seen:  # one push line per repo keeps the list varied
            continue
        seen.add(key)
        rows.append(f"- {text} <sub>· {ago(e['created_at'])}</sub>")
        if len(rows) >= MAX_ITEMS:
            break
    block = "\n".join(rows) if rows else "<sub>No public activity in the last 90 days.</sub>"
    text = open(README, encoding="utf-8").read()
    new = re.sub(r"(<!--ACTIVITY:START-->)(.*?)(<!--ACTIVITY:END-->)",
                 lambda m: f"{m.group(1)}\n{block}\n{m.group(3)}", text, flags=re.S)
    open(README, "w", encoding="utf-8").write(new)
    print(f"{len(events)} events, {len(rows)} shown")


if __name__ == "__main__":
    main()
