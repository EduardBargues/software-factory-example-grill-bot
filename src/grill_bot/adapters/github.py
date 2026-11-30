"""GitHub adapter — fetches an issue via PyGithub. Only GitHub lives here; a pure function."""

from github import Auth, Github


def fetch_issue(token: str, repo: str, number: int) -> tuple[str, str]:
    """Returns an issue's (title, body). `repo` is 'owner/name'."""
    client = Github(auth=Auth.Token(token))
    try:
        issue = client.get_repo(repo).get_issue(number)
        return issue.title, issue.body or ""
    finally:
        client.close()
