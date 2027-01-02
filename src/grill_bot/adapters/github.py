"""GitHub adapter — reads issues via PyGithub. Only GitHub lives here; pure functions."""

import re
from urllib.parse import quote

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
    ReferenceTarget,
    ReferenceText,
    RepoName,
    RepoPath,
    WebUrl,
    WrittenPath,
)

_REFERENCE_RE = re.compile(
    r"https://github\.com/(?P<url_repo>[\w-]+/[\w.-]+)/(?P<kind>issues|pull)/(?P<url_number>\d+)"
    r"(?![A-Za-z0-9/#?])"
    r"|(?<![A-Za-z0-9./-])(?<![A-Za-z0-9]_)(?P<repo>[A-Za-z0-9-]+/[\w.-]+)#(?P<number>\d+)"
    r"|(?<![\w./@+-])(?P<path>(?:[\w./@+-]|\[(?:\.\.\.)?\w+\])+):(?P<line>\d+)(?:-\d+)?"
    r"|(?P<other_url>https?://[^\s`)>]+)"
)


def issue_url(repo: RepoName, number: IssueNumber) -> WebUrl:
    return WebUrl(f"https://github.com/{repo}/issues/{number}")


def pr_url(repo: RepoName, number: IssueNumber) -> WebUrl:
    return WebUrl(f"https://github.com/{repo}/pull/{number}")


def code_url(repo: RepoName, path: RepoPath, line: LineNumber) -> WebUrl:
    return WebUrl(f"https://github.com/{repo}/blob/HEAD/{quote(path)}#L{line}")


def parse_references(text: str) -> list[ReferenceText | Reference]:
    tokens: list[ReferenceText | Reference] = []
    end = 0  # pragma: no mutate
    for match in _REFERENCE_RE.finditer(text):
        if match["other_url"]:
            continue
        tokens.append(ReferenceText(text[end : match.start()]))
        tokens.append(Reference(written=ReferenceText(match[0]), target=_target(match)))
        end = match.end()
    tokens.append(ReferenceText(text[end:]))
    return [token for token in tokens if token]


def _target(match: re.Match[str]) -> ReferenceTarget:
    if match["path"]:
        return CodeRef(path=WrittenPath(match["path"]), line=LineNumber(int(match["line"])))
    repo = RepoName(match["url_repo"] or match["repo"])
    number = IssueNumber(int(match["url_number"] or match["number"]))
    kind = PullRequestRef if match["kind"] == "pull" else IssueRef
    return kind(repo=repo, number=number)


def fetch_issue(token: str, repo: RepoName, number: IssueNumber) -> Issue:
    """Returns the issue's title and body. `repo` is 'owner/name'."""
    client = Github(auth=Auth.Token(token))
    try:
        issue = client.get_repo(repo).get_issue(number)
        return Issue(title=issue.title, body=issue.body or "")
    finally:
        client.close()


def update_issue_body(token: str, repo: RepoName, number: IssueNumber, body: str) -> None:
    client = Github(auth=Auth.Token(token))
    try:
        client.get_repo(repo).get_issue(number).edit(body=body)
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
        issue.add_to_labels(add)
        issue.remove_from_labels(remove)
    finally:
        client.close()
