import logging
from collections.abc import Callable

from grill_bot.adapters import github
from grill_bot.models.github import IssueRef, Label, RepoName

logger = logging.getLogger(__name__)


def poll_for_escalations(
    token: str, repos: list[RepoName], open_session: Callable[[IssueRef], None]
) -> None:
    for repo in repos:
        try:
            numbers = github.list_issues_by_label(token, repo, Label.GRILL)
        except Exception:
            logger.exception("listing escalations in %s failed", repo)
            continue
        for number in numbers:
            issue = IssueRef(repo=repo, number=number)
            logger.info("opening a grilling session for %s", issue.label)
            try:
                open_session(issue)
            except Exception:
                logger.exception("opening the grilling session for %s failed", issue.label)
