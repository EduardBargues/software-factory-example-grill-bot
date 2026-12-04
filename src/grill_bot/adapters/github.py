"""GitHub adapter — reads issues via PyGithub. Only GitHub lives here; pure functions."""

from github import Auth, Github


def fetch_issue(token: str, repo: str, number: int) -> tuple[str, str]:
    """Returns an issue's (title, body). `repo` is 'owner/name'."""
    client = Github(auth=Auth.Token(token))
    try:
        issue = client.get_repo(repo).get_issue(number)
        return issue.title, issue.body or ""
    finally:
        client.close()


def list_issues_by_label(token: str, repo: str, label: str) -> list[int]:
    """Returns the numbers of open issues in `repo` ('owner/name') that carry `label`."""
    client = Github(auth=Auth.Token(token))
    try:
        repository = client.get_repo(repo)
        return [
            issue.number
            for issue in repository.get_issues(state="open")
            if any(issue_label.name == label for issue_label in issue.labels)
        ]
    finally:
        client.close()
