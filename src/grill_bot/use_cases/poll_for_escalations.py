"""Use case — detect grilling escalations across the child repos.

Finds the issues a grilling session should open for: those carrying `agent:grill-with-docs`
(home-repo ADR-0005) across the configured repos. Pure detection over the GitHub adapter — one
poll pass, no threading and no side effects. The entry point runs this on a background thread and
hands each result to the session-opener; opening the session (and the label swap that stops an
already-active issue being re-opened) is the opener's job.
"""

from grill_bot.adapters import github
from grill_bot.models.github import IssueNumber, IssueRef, RepoName

#: The label a child-repo issue carries to request a grilling session (home-repo ADR-0005).
GRILL_LABEL = "agent:grill-with-docs"


def find_escalations(token: str, repos: list[str]) -> list[IssueRef]:
    """One poll pass: every issue across `repos` carrying `GRILL_LABEL`, as an `IssueRef` — the
    issues to open a grilling session for."""
    return [
        IssueRef(repo=RepoName(repo), number=IssueNumber(number))
        for repo in repos
        for number in github.list_issues_by_label(token, repo, GRILL_LABEL)
    ]
