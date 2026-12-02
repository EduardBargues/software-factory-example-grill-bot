"""GitHub adapter — fetches an issue via PyGithub. Only GitHub lives here; a pure function."""

from github import Auth, Github

_GITHUB_BASE = "https://github.com"


def fetch_issue(token: str, repo: str, number: int) -> tuple[str, str]:
    """Returns an issue's (title, body). `repo` is 'owner/name'."""
    client = Github(auth=Auth.Token(token))
    try:
        issue = client.get_repo(repo).get_issue(number)
        return issue.title, issue.body or ""
    finally:
        client.close()


def issue_url(repo: str, number: int) -> str:
    """Returns the GitHub URL for an issue: https://github.com/owner/repo/issues/N."""
    return f"{_GITHUB_BASE}/{repo}/issues/{number}"


def pr_url(repo: str, number: int) -> str:
    """Returns the GitHub URL for a pull request: https://github.com/owner/repo/pull/N."""
    return f"{_GITHUB_BASE}/{repo}/pull/{number}"
