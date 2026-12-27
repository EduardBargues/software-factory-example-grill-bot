import logging
from collections.abc import Callable

from grill_bot.adapters import github
from grill_bot.models.github import IssueRef, Label, RepoName

logger = logging.getLogger(__name__)


def find_escalations(token: str, repos: list[RepoName]) -> list[IssueRef]:
    return [
        IssueRef(repo=repo, number=number)
        for repo in repos
        for number in github.list_issues_by_label(token, repo, Label.GRILL)
    ]


def poll_for_escalations(
    token: str, repos: list[RepoName], open_session: Callable[[IssueRef], None]
) -> None:
    for repo in repos:
        try:
            issues = find_escalations(token, [repo])
        except Exception:
            logger.exception("listing escalations in %s failed", repo)
            continue
        for issue in issues:
            logger.info("opening grilling session for %s", issue.label)
            try:
                open_session(issue)
            except Exception:
                logger.exception("opening the grilling session for %s failed", issue.label)
