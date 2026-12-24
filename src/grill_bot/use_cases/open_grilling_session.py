"""Use case — open a grilling session from a detected escalation (the bot posts an invite).

Resolves the channel from the issue, posts the opener that opens the thread (issue linked) and
invites a human to start, prepares the on-disk workdir (hub skills + the repo clone), registers a
*pending* `GrillingSession` and writes its `session.json`, and swaps the label so the escalation is
not re-opened (home-repo ADR-0005). The grilling itself starts on the first mention in the thread
(`on_bot_mentioned`), so every Claude turn streams live to the human who asked (#46).
"""

import re

from slack_sdk import WebClient

from grill_bot.adapters import file_system, git, github, slack
from grill_bot.config import GrillConfig
from grill_bot.models.domain import REPO_CLONE_DIR, GrillingSession
from grill_bot.models.git import CloneUrl
from grill_bot.models.github import IssueRef, Label
from grill_bot.models.slack import ChannelId, LinkUrl, SlackThread, ThreadTs

# An issue body may name the channel to grill in ("Grill in: #specs"); otherwise a default is used.
_GRILL_IN_RE = re.compile(r"grill in:\s*#?([\w.-]+)", re.IGNORECASE)


def _resolve_channel(body: str, default: ChannelId) -> ChannelId:
    """The channel named by a 'Grill in: #channel' line in the issue body, else `default`."""
    match = _GRILL_IN_RE.search(body)
    return ChannelId(match.group(1)) if match else default


def _session_metadata(session: GrillingSession) -> dict[str, object]:
    """The session's resumable state as a JSON-ready dict (groundwork for recovery, #22)."""
    claude_session = session.claude_session
    return {
        "slack_thread": {
            "channel": session.slack_thread.channel,
            "thread_ts": session.slack_thread.thread_ts,
        },
        "issue": {"repo": session.issue.repo, "number": session.issue.number},
        "claude_session": {"id": claude_session.id if claude_session else None},
    }


def open_grilling_session(
    client: WebClient,
    github_token: str,
    sessions: list[GrillingSession],
    issue: IssueRef,
    config: GrillConfig,
) -> None:
    """Opens a session for an escalation: post the invite, prepare the workdir, register pending."""
    details = github.fetch_issue(github_token, issue.repo, issue.number)
    channel = _resolve_channel(details.body, config.default_channel)
    url = LinkUrl(github.issue_url(issue.repo, issue.number))
    link = slack.mrkdwn_link(url, issue.label)
    opener = f"Thread to grill issue {link}: {details.title}. Mention me here to start."
    thread_ts = ThreadTs(slack.post_message(client, channel, opener))
    workdir = config.workdir_base / thread_ts
    file_system.ensure_dir(workdir)
    git.clone(config.hub_url, workdir / "hub")
    file_system.copy_tree(workdir / "hub" / ".claude" / "skills", workdir / ".claude" / "skills")
    file_system.remove(workdir / "hub")  # the hub clone was only a vehicle for its skills
    git.clone(CloneUrl(f"https://github.com/{issue.repo}.git"), workdir / REPO_CLONE_DIR)
    # Pending: no Claude session yet. The first mention in this thread starts it (on_bot_mentioned),
    # which streams the whole opening turn — questions included — live to the human who asked.
    session = GrillingSession(
        slack_thread=SlackThread(channel=channel, thread_ts=thread_ts),
        issue=issue,
        claude_session=None,
        workdir=workdir,
    )
    file_system.write_json(workdir / "session.json", _session_metadata(session))
    sessions.append(session)
    github.swap_label(github_token, issue.repo, issue.number, remove=Label.GRILL, add=Label.ACTIVE)
