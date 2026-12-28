import logging
import time
from collections.abc import Callable

from grill_bot.adapters import github
from grill_bot.models.github import IssueRef, Label, RepoName

logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 60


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
            logger.info("opening grilling session for %s", issue.label)
            try:
                open_session(issue)
            except Exception:
                logger.exception("opening the grilling session for %s failed", issue.label)


def keep_polling_for_escalations(
    token: str, repos: list[RepoName], open_session: Callable[[IssueRef], None]
) -> None:
    while True:
        poll_for_escalations(token, repos, open_session)
        time.sleep(POLL_INTERVAL_SECONDS)
