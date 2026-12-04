"""GitHub adapter — reads issues via PyGithub. Only GitHub lives here; pure functions."""

from github import Auth, Github

from grill_bot.models.github import Issue, IssueNumber, Label, RepoName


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
