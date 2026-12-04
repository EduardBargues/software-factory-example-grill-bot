"""Use case — open a grilling session from a detected escalation (the bot grills first).

Resolves the channel from the issue, posts the opener (the thread opens first, issue linked),
starts a Claude session seeded with the issue, posts the opening questions as a reply, registers
the `GrillingSession`, and swaps the label so the escalation is not re-opened (home-repo ADR-0005).
"""

import re

from slack_sdk import WebClient

from grill_bot.adapters import claude, github, slack
from grill_bot.models.claude import ClaudeSession, SessionId
from grill_bot.models.domain import GrillingSession
from grill_bot.models.github import ACTIVE_LABEL, GRILL_LABEL, Issue, IssueRef
from grill_bot.models.slack import ChannelId, SlackThread, ThreadTs

# An issue body may name the channel to grill in ("Grill in: #specs"); otherwise a default is used.
_GRILL_IN_RE = re.compile(r"grill in:\s*#?([\w.-]+)", re.IGNORECASE)


def build_transcript(issue: Issue) -> str:
    """Builds the context that seeds a grilling session: the originating issue (title + body).

    The opener posts first, so the thread is new and empty — the seed is the issue alone.
    """
    return f"# {issue.title}\n\n{issue.body}"


def _resolve_channel(body: str, default: ChannelId) -> ChannelId:
    """The channel named by a 'Grill in: #channel' line in the issue body, else `default`."""
    match = _GRILL_IN_RE.search(body)
    return ChannelId(match.group(1)) if match else default


def open_grilling_session(
    client: WebClient,
    github_token: str,
    sessions: list[GrillingSession],
    issue: IssueRef,
    default_channel: ChannelId,
) -> None:
    """Opens a grilling session for an escalation: the bot posts the opener and grills first."""
    title, body = github.fetch_issue(github_token, issue.repo, issue.number)
    channel = _resolve_channel(body, default_channel)
    url = f"https://github.com/{issue.repo}/issues/{issue.number}"
    opener = f"Grilling <{url}|{issue.repo}#{issue.number}>: {title} — mention me here to answer."
    thread_ts = ThreadTs(slack.post_message(client, channel, opener))
    context = build_transcript(Issue(title=title, body=body))
    session_id, first_questions = claude.start_session(context)
    slack.post_message(client, channel, first_questions, thread_ts)
    sessions.append(
        GrillingSession(
            slack_thread=SlackThread(channel=channel, thread_ts=thread_ts),
            issue=issue,
            claude_session=ClaudeSession(id=SessionId(session_id)),
        )
    )
    github.swap_label(github_token, issue.repo, issue.number, remove=GRILL_LABEL, add=ACTIVE_LABEL)
