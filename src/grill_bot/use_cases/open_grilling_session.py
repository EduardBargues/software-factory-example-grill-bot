"""Use case — open a grilling session from a detected escalation (the bot posts an invite).

Resolves the channel from the issue, prepares the on-disk workdir (hub skills + the repo clone),
swaps the label so the escalation is not re-opened (home-repo ADR-0005), posts the opener that
opens the thread (issue linked) and invites a human to start, then registers a *pending*
`GrillingSession` and writes its `session.json`. The grilling itself starts on the first mention
in the thread (`on_bot_mentioned`), so every Claude turn streams live to the human who asked (#46).
"""

import logging
import re
from pathlib import Path

from slack_sdk import WebClient

from grill_bot.adapters import file_system, git, github, slack
from grill_bot.config import GrillConfig
from grill_bot.models.domain import REPO_CLONE_DIR, GrillingSession
from grill_bot.models.git import CloneUrl
from grill_bot.models.github import IssueRef, Label
from grill_bot.models.slack import ChannelId, LinkUrl, SlackThread, ThreadTs

logger = logging.getLogger(__name__)

# An issue body may name the channel to grill in ("Grill in: #specs"); otherwise a default is used.
_GRILL_IN_RE = re.compile(r"grill in:\s*#?([\w.-]+)", re.IGNORECASE)


def _resolve_channel(body: str, default: ChannelId) -> ChannelId:
    """The channel named by a 'Grill in: #channel' line in the issue body, else `default`."""
    match = _GRILL_IN_RE.search(body)
    return ChannelId(match.group(1)) if match else default


def _session_metadata(session: GrillingSession) -> dict[str, object]:
    """The session's resumable state as a JSON-ready dict (groundwork for recovery, #22)."""
    claude_id = session.claude_session.id if session.claude_session else None  # pragma: no mutate
    return {
        "slack_thread": {
            "channel": session.slack_thread.channel,
            "thread_ts": session.slack_thread.thread_ts,
        },
        "issue": {"repo": session.issue.repo, "number": session.issue.number},
        "claude_session": {"id": claude_id},
    }


def _prepare_workdir(workdir: Path, hub_url: CloneUrl, issue: IssueRef) -> None:
    git.clone(hub_url, workdir / "hub")
    file_system.copy_tree(workdir / "hub" / ".claude" / "skills", workdir / ".claude" / "skills")
    file_system.remove(workdir / "hub")  # the hub clone was only a vehicle for its skills
    git.clone(CloneUrl(f"https://github.com/{issue.repo}.git"), workdir / REPO_CLONE_DIR)


def _post_opener_or_restore_label(
    client: WebClient, github_token: str, issue: IssueRef, channel: ChannelId, opener: str
) -> ThreadTs:
    try:
        return ThreadTs(slack.post_message(client, channel, opener))
    except Exception as post_error:
        try:
            github.swap_label(
                github_token, issue.repo, issue.number, remove=Label.ACTIVE, add=Label.GRILL
            )
        except Exception:
            logger.error("posting the opener for %s failed", issue.label, exc_info=post_error)
            logger.exception("restoring the %s label on %s failed", Label.GRILL, issue.label)
        raise


def open_grilling_session(
    client: WebClient,
    github_token: str,
    sessions: list[GrillingSession],
    issue: IssueRef,
    config: GrillConfig,
) -> None:
    """Opens a session for an escalation: prepare the workdir, post the invite, register pending."""
    details = github.fetch_issue(github_token, issue.repo, issue.number)
    channel = _resolve_channel(details.body, config.default_channel)
    url = LinkUrl(github.issue_url(issue.repo, issue.number))
    link = slack.mrkdwn_link(url, issue.label)
    opener = f"Thread to grill issue {link}: {details.title}. Mention me here to start."
    file_system.ensure_dir(config.workdir_base)
    prefix = f"{issue.repo.replace('/', '__')}-{issue.number}-"
    workdir = file_system.make_unique_dir(config.workdir_base, prefix)
    try:
        _prepare_workdir(workdir, config.hub_url, issue)
        github.swap_label(
            github_token, issue.repo, issue.number, remove=Label.GRILL, add=Label.ACTIVE
        )
        thread_ts = _post_opener_or_restore_label(client, github_token, issue, channel, opener)
    except Exception:
        file_system.remove(workdir)
        raise
    # Pending: no Claude session yet. The first mention in this thread starts it (on_bot_mentioned),
    # which streams the whole opening turn — questions included — live to the human who asked.
    session = GrillingSession(
        slack_thread=SlackThread(channel=channel, thread_ts=thread_ts),
        issue=issue,
        claude_session=None,
        workdir=workdir,
        approvers=config.approvers,
    )
    sessions.append(session)
    try:
        file_system.write_json(workdir / "session.json", _session_metadata(session))
    except OSError:
        logger.exception("writing session.json for %s failed", issue.label)
