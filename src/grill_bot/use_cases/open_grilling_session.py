"""Use case — open a grilling session from a detected escalation (the bot grills first).

Resolves the channel from the issue, posts the opener (the thread opens first, issue linked),
starts a Claude session seeded with the issue, posts the opening questions as a reply, registers
the `GrillingSession` and writes its `session.json`, and swaps the label so the escalation is not
re-opened (home-repo ADR-0005).
"""

import re

from slack_sdk import WebClient

from grill_bot.adapters import claude, file_system, git, github, slack
from grill_bot.config import GrillConfig
from grill_bot.models.domain import GrillingSession
from grill_bot.models.git import CloneUrl
from grill_bot.models.github import IssueRef, Label
from grill_bot.models.slack import ChannelId, SlackThread, ThreadTs

# An issue body may name the channel to grill in ("Grill in: #specs"); otherwise a default is used.
_GRILL_IN_RE = re.compile(r"grill in:\s*#?([\w.-]+)", re.IGNORECASE)


def _resolve_channel(body: str, default: ChannelId) -> ChannelId:
    """The channel named by a 'Grill in: #channel' line in the issue body, else `default`."""
    match = _GRILL_IN_RE.search(body)
    return ChannelId(match.group(1)) if match else default


def _session_metadata(session: GrillingSession) -> dict[str, object]:
    """The session's resumable state as a JSON-ready dict (groundwork for recovery, #22)."""
    return {
        "slack_thread": {
            "channel": session.slack_thread.channel,
            "thread_ts": session.slack_thread.thread_ts,
        },
        "issue": {"repo": session.issue.repo, "number": session.issue.number},
        "claude_session": {"id": session.claude_session.id},
    }


def open_grilling_session(
    client: WebClient,
    github_token: str,
    sessions: list[GrillingSession],
    issue: IssueRef,
    config: GrillConfig,
) -> None:
    """Opens a grilling session for an escalation: the bot posts the opener and grills first."""
    details = github.fetch_issue(github_token, issue.repo, issue.number)
    channel = _resolve_channel(details.body, config.default_channel)
    link = f"<{issue.url}|{issue.repo}#{issue.number}>"
    opener = f"Grilling {link}: {details.title} — mention me here to answer."
    thread_ts = ThreadTs(slack.post_message(client, channel, opener))
    workdir = config.workdir_base / thread_ts
    file_system.ensure_dir(workdir)
    git.clone(config.hub_url, workdir / "hub")
    file_system.copy_tree(workdir / "hub" / ".claude" / "skills", workdir / ".claude" / "skills")
    file_system.remove(workdir / "hub")  # the hub clone was only a vehicle for its skills
    git.clone(CloneUrl(f"https://github.com/{issue.repo}.git"), workdir / "repo")
    context = (
        "You are a Slack grilling bot talking to a human in a thread. Use the /grilling skill to "
        "grill this GitHub issue into a spec. For this medium: produce exactly ONE message per "
        "turn — your numbered round of questions — then STOP; the human answers in the next turn. "
        "Do any research inline and fold it into that message; never leave a sub-agent running or "
        f"send a follow-up after your questions.\n\n# {details.title}\n\n{details.body}"
    )
    turn = claude.start_session(context, workdir)
    slack.post_message(client, channel, turn.reply, thread_ts)
    session = GrillingSession(
        slack_thread=SlackThread(channel=channel, thread_ts=thread_ts),
        issue=issue,
        claude_session=turn.session,
        workdir=workdir,
    )
    file_system.write_json(workdir / "session.json", _session_metadata(session))
    sessions.append(session)
    github.swap_label(github_token, issue.repo, issue.number, remove=Label.GRILL, add=Label.ACTIVE)
