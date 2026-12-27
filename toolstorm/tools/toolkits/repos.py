"""Code hosting: repos, issues, branches, pull requests."""

from __future__ import annotations

from typing import Annotated, Any

from toolstorm.tools.spec import FreeText, ToolClass, operation
from toolstorm.world import Row, Tables, ToolError, require

Repo = Annotated[str, "Repository as owner/name, e.g. acme/api."]
Number = Annotated[int, "Issue number."]
PullNumber = Annotated[int, "Pull request number."]
READ, CHECK, IDEM = ToolClass.READ_ONLY, ToolClass.CHECKABLE, ToolClass.IDEMPOTENT


def _issue(s: Tables, repo: str, number: int) -> Row:
    require(s["repos"], repo, "Repository")
    return require(s["issues"], f"{repo}#{number}", "Issue")


def _branch(s: Tables, repo: str, branch: str) -> Row:
    require(s["repos"], repo, "Repository")
    return require(s["branches"], f"{repo}@{branch}", "Branch")


def _pull(s: Tables, repo: str, number: int) -> Row:
    require(s["repos"], repo, "Repository")
    return require(s["pulls"], f"{repo}!{number}", "Pull request")


def _next_number(s: Tables, repo: str) -> int:
    rows = [*s["issues"].values(), *s["pulls"].values()]
    return max((r["number"] for r in rows if r["repo"] == repo), default=0) + 1


@operation("repos", READ)
def search_issues(
    s: Tables,
    repo: Repo,
    state: Annotated[str | None, "Filter by state: open or closed."] = None,
    label: Annotated[str | None, "Only issues carrying this label."] = None,
    text: Annotated[str | None, "Words to look for in the title."] = None,
) -> dict[str, Any]:
    """Search the issues of a repository by state, label or title text."""
    require(s["repos"], repo, "Repository")
    found = [
        {k: i[k] for k in ("number", "title", "state", "labels", "assignee")}
        for i in s["issues"].values()
        if i["repo"] == repo
        and (state is None or i["state"] == state)
        and (label is None or label in i["labels"])
        and (text is None or text.lower() in i["title"].lower())
    ]
    return {"issues": found}


@operation("repos", READ)
def get_issue(s: Tables, repo: Repo, number: Number) -> dict[str, Any]:
    """Get one issue with its body, labels, assignee and comments."""
    return dict(_issue(s, repo, number))


@operation("repos", CHECK)
def create_issue(
    s: Tables,
    repo: Repo,
    title: Annotated[str, "Issue title.", FreeText()],
    body: Annotated[str | None, "Issue description.", FreeText()] = None,
    labels: Annotated[list[str] | None, "Labels to apply."] = None,
) -> dict[str, Any]:
    """Open a new issue in a repository."""
    require(s["repos"], repo, "Repository")
    number = _next_number(s, repo)
    s["issues"][f"{repo}#{number}"] = {
        "repo": repo,
        "number": number,
        "title": title,
        "body": body or "",
        "state": "open",
        "labels": sorted(set(labels or [])),
        "assignee": None,
        "comments": [],
    }
    return {"number": number, "url": f"https://git.test/{repo}/issues/{number}"}


@operation("repos", IDEM)
def update_issue(
    s: Tables,
    repo: Repo,
    number: Number,
    title: Annotated[str | None, "New title.", FreeText()] = None,
    body: Annotated[str | None, "New description.", FreeText()] = None,
) -> dict[str, Any]:
    """Edit the title or description of an existing issue."""
    issue = _issue(s, repo, number)
    issue.update({k: v for k, v in (("title", title), ("body", body)) if v is not None})
    return {"number": number, "updated": True}


@operation("repos", IDEM)
def close_issue(s: Tables, repo: Repo, number: Number) -> dict[str, Any]:
    """Close an issue."""
    _issue(s, repo, number)["state"] = "closed"
    return {"number": number, "state": "closed"}


@operation("repos", IDEM)
def add_label(
    s: Tables, repo: Repo, number: Number, label: Annotated[str, "Label to add."]
) -> dict[str, Any]:
    """Add one label to an issue, keeping the labels it already has."""
    issue = _issue(s, repo, number)
    issue["labels"] = sorted({*issue["labels"], label})
    return {"number": number, "labels": issue["labels"]}


@operation("repos", IDEM)
def assign_issue(
    s: Tables, repo: Repo, number: Number, assignee: Annotated[str, "Username to assign."]
) -> dict[str, Any]:
    """Set the assignee of an issue, replacing any current one."""
    _issue(s, repo, number)["assignee"] = assignee
    return {"number": number, "assignee": assignee}


@operation("repos", CHECK)
def comment_on_issue(
    s: Tables, repo: Repo, number: Number, body: Annotated[str, "Comment text.", FreeText()]
) -> dict[str, Any]:
    """Add a comment to an issue."""
    issue = _issue(s, repo, number)
    issue["comments"].append(body)
    return {"number": number, "comment_count": len(issue["comments"])}


@operation("repos", CHECK)
def create_branch(
    s: Tables,
    repo: Repo,
    branch: Annotated[str, "Name of the new branch."],
    from_branch: Annotated[str, "Branch to start from."] = "main",
) -> dict[str, Any]:
    """Create a branch from an existing one."""
    source = _branch(s, repo, from_branch)
    key = f"{repo}@{branch}"
    if key in s["branches"]:
        raise ToolError(f"Branch already exists: {branch}")
    s["branches"][key] = {
        "repo": repo,
        "name": branch,
        "files": dict(source["files"]),
        "commits": list(source["commits"]),
    }
    return {"branch": branch, "from": from_branch}


@operation("repos", CHECK)
def commit_file(
    s: Tables,
    repo: Repo,
    branch: Annotated[str, "Branch to commit to."],
    path: Annotated[str, "File path inside the repository."],
    content: Annotated[str, "Full new content of the file."],
    message: Annotated[str, "Commit message.", FreeText()],
) -> dict[str, Any]:
    """Commit one file to a branch, creating it or replacing its whole content."""
    target = _branch(s, repo, branch)
    target["files"][path] = content
    target["commits"].append(message)
    return {"branch": branch, "path": path, "commit_count": len(target["commits"])}


@operation("repos", READ)
def read_repo_file(
    s: Tables,
    repo: Repo,
    path: Annotated[str, "File path inside the repository."],
    branch: Annotated[str, "Branch to read from."] = "main",
) -> dict[str, Any]:
    """Read a file from a repository branch."""
    files = _branch(s, repo, branch)["files"]
    if path not in files:
        raise ToolError(f"File not found on {branch}: {path}. Files: {sorted(files)}")
    return {"path": path, "content": files[path]}


@operation("repos", CHECK)
def open_pull_request(
    s: Tables,
    repo: Repo,
    head: Annotated[str, "Branch holding the changes."],
    title: Annotated[str, "Pull request title.", FreeText()],
    base: Annotated[str, "Branch to merge into."] = "main",
    body: Annotated[str | None, "Pull request description.", FreeText()] = None,
) -> dict[str, Any]:
    """Open a pull request from one branch into another."""
    _branch(s, repo, head)
    _branch(s, repo, base)
    if any(
        (p["repo"], p["head"], p["base"], p["state"]) == (repo, head, base, "open")
        for p in s["pulls"].values()
    ):
        raise ToolError(f"An open pull request already exists for {head}")
    number = _next_number(s, repo)
    s["pulls"][f"{repo}!{number}"] = {
        "repo": repo,
        "number": number,
        "title": title,
        "body": body or "",
        "head": head,
        "base": base,
        "state": "open",
    }
    return {"number": number, "url": f"https://git.test/{repo}/pull/{number}"}


@operation("repos", READ)
def get_pull_request(s: Tables, repo: Repo, number: PullNumber) -> dict[str, Any]:
    """Get one pull request with its branches and state."""
    return dict(_pull(s, repo, number))


@operation("repos", READ)
def list_pull_requests(
    s: Tables, repo: Repo, state: Annotated[str | None, "Filter: open or merged."] = None
) -> dict[str, Any]:
    """List the pull requests of a repository."""
    require(s["repos"], repo, "Repository")
    rows = [p for p in s["pulls"].values() if p["repo"] == repo]
    return {"pull_requests": [dict(p) for p in rows if state is None or p["state"] == state]}


@operation("repos", CHECK)
def merge_pull_request(s: Tables, repo: Repo, number: PullNumber) -> dict[str, Any]:
    """Merge an open pull request into its base branch."""
    pull = _pull(s, repo, number)
    if pull["state"] != "open":
        raise ToolError(f"Pull request {number} is already {pull['state']}")
    head, base = _branch(s, repo, pull["head"]), _branch(s, repo, pull["base"])
    base["files"].update(head["files"])
    base["commits"].append(f"Merge #{number}")
    pull["state"] = "merged"
    return {"number": number, "state": "merged"}
