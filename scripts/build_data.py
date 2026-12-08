"""Writes data.json (pull requests to other people's repos and contribution counts) for the site to render."""
import datetime as dt
import json
import os
import pathlib
import urllib.request

LOGIN = "CompleteGlory"
OUT = pathlib.Path(__file__).resolve().parent.parent / "data.json"
# Backend repos stay off the site, which is about mobile work.
EXCLUDE = {"Shawket4/MadarRust", "Shawket4/madar-shared"}

QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar { totalContributions }
      totalCommitContributions
    }
    pullRequests(first: 100, after: $cursor, orderBy: {field: CREATED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        title url state merged mergedAt createdAt
        repository { nameWithOwner url description isPrivate stargazerCount owner { login } }
      }
    }
  }
}
"""


def gql(variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        body = json.load(r)
    if "errors" in body:
        raise SystemExit(body["errors"])
    return body["data"]["user"]


def main():
    cursor, prs, user = None, [], None
    while True:
        user = gql({"login": LOGIN, "cursor": cursor})
        page = user["pullRequests"]
        prs += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]

    repos = {}
    for pr in prs:
        repo = pr["repository"]
        if repo["isPrivate"] or repo["owner"]["login"] == LOGIN or repo["nameWithOwner"] in EXCLUDE:
            continue
        status = "merged" if pr["merged"] else pr["state"].lower()
        if status == "closed":
            continue
        r = repos.setdefault(repo["nameWithOwner"], {
            "name": repo["nameWithOwner"],
            "url": repo["url"],
            "description": repo["description"] or "",
            "stars": repo["stargazerCount"],
            "merged": 0,
            "open": 0,
            "latest": "",
            "prs": [],
        })
        r[status] += 1
        r["latest"] = max(r["latest"], pr["createdAt"])
        r["prs"].append({
            "title": pr["title"],
            "url": pr["url"],
            "status": status,
            "date": (pr["mergedAt"] or pr["createdAt"])[:10],
        })

    repo_list = sorted(repos.values(), key=lambda r: r["latest"], reverse=True)
    data = {
        "updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "contributions_last_year": user["contributionsCollection"]["contributionCalendar"]["totalContributions"],
        "commits_last_year": user["contributionsCollection"]["totalCommitContributions"],
        "merged": sum(r["merged"] for r in repo_list),
        "open": sum(r["open"] for r in repo_list),
        "repos": repo_list,
    }
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(repo_list)} repos, {data['merged']} merged, {data['open']} open")


if __name__ == "__main__":
    main()
