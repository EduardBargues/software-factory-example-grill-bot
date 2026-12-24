"""GitHub adapter — reads issues via PyGithub. Only GitHub lives here; pure functions."""

import re

from github import Auth, Github

from grill_bot.models.github import (
    CodeRef,
    Issue,
    IssueNumber,
    IssueRef,
    Label,
    LineNumber,
    PullRequestRef,
    Reference,
    RepoName,
    RepoPath,
    WebUrl,
)

_REFERENCE_RE = re.compile(
    r"(?P<skip_block>```[\s\S]*?(?:```|\Z)|\[[^\]\n]*\]\([^)\n]*\))"
    r"|(?P<tick>`?)(?:"
    r"https://github\.com/(?P<url_repo>[\w-]+/[\w.-]+)/(?P<kind>issues|pull)/(?P<url_number>\d+)"
    r"(?![\w/#?])"
    r"|(?<![\w./-])(?P<repo>[\w-]+/[\w.-]+)#(?P<number>\d+)"
    r"|(?<![\w./-])(?P<path>[\w./-]+):(?P<line>\d+)(?:-\d+)?"
    r")(?P=tick)"
    r"|(?P<skip_inline>https?://[^\s`)>]+|`[^`\n]*`)"
)


def issue_url(repo: RepoName, number: IssueNumber) -> WebUrl:
    return WebUrl(f"https://github.com/{repo}/issues/{number}")


def pr_url(repo: RepoName, number: IssueNumber) -> WebUrl:
    return WebUrl(f"https://github.com/{repo}/pull/{number}")


def code_url(repo: RepoName, path: RepoPath, line: LineNumber) -> WebUrl:
    return WebUrl(f"https://github.com/{repo}/blob/HEAD/{path}#L{line}")


def find_references(text: str) -> list[Reference]:
    return [
        _reference(match)
        for match in _REFERENCE_RE.finditer(text)
        if not (match["skip_block"] or match["skip_inline"])
    ]


def _reference(match: re.Match[str]) -> Reference:
    if match["path"]:
        code = CodeRef(path=RepoPath(match["path"]), line=LineNumber(int(match["line"])))
        return Reference(match.start(), match.end(), match[0], code)
    repo = RepoName(match["url_repo"] or match["repo"])
    number = IssueNumber(int(match["url_number"] or match["number"]))
    kind = PullRequestRef if match["kind"] == "pull" else IssueRef
    target = kind(repo=repo, number=number)
    return Reference(match.start(), match.end(), f"{target.repo}#{target.number}", target)


def fetch_issue(token: str, repo: RepoName, number: IssueNumber) -> Issue:
    """Returns the issue's title and body. `repo` is 'owner/name'."""
    client = Github(auth=Auth.Token(token))
    try:
        issue = client.get_repo(repo).get_issue(number)
        return Issue(title=issue.title, body=issue.body or "")
    finally:
        client.close()


def list_issues_by_label(token: str, repo: RepoName, label: Label) -> list[IssueNumber]:
    """Returns the numbers of open issues in `repo` ('owner/name') that carry `label`."""
    client = Github(auth=Auth.Token(token))
    try:
        repository = client.get_repo(repo)
        return [
            IssueNumber(issue.number)
            for issue in repository.get_issues(state="open")
            if any(issue_label.name == label for issue_label in issue.labels)
        ]
    finally:
        client.close()


def swap_label(token: str, repo: RepoName, number: IssueNumber, remove: Label, add: Label) -> None:
    """Swaps one label for another on an issue — the grilling re-open guard."""
    client = Github(auth=Auth.Token(token))
    try:
        issue = client.get_repo(repo).get_issue(number)
        issue.remove_from_labels(remove)
        issue.add_to_labels(add)
    finally:
        client.close()
