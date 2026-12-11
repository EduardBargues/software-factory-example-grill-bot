"""Use case — detect grilling escalations across the child repos.

Finds the issues a grilling session should open for: those carrying `agent:grill-with-docs`
(home-repo ADR-0005) across the configured repos. Pure detection over the GitHub adapter — one
poll pass, no threading and no side effects. The entry point runs this on a background thread and
hands each result to the session-opener; opening the session (and the label swap that stops an
already-active issue being re-opened) is the opener's job.
"""

from grill_bot.adapters import github
from grill_bot.models.github import IssueRef, Label, RepoName


def find_escalations(token: str, repos: list[str]) -> list[IssueRef]:
    """One poll pass: every issue across `repos` carrying `GRILL_LABEL`, as an `IssueRef` — the
    issues to open a grilling session for. A repo listed more than once is polled once, keeping the
    order in which repos are first listed, so every escalation is detected exactly once."""
    return [
        IssueRef(repo=RepoName(repo), number=number)
        for repo in dict.fromkeys(repos)
        for number in github.list_issues_by_label(token, RepoName(repo), Label.GRILL)
    ]
