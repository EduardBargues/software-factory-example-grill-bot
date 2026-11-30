"""Use case — what the bot does when it is mentioned in a Slack thread.

The orchestration layer: it owns the grilling domain (the issue/thread types and the transcript)
and calls the pure adapter functions. The entry point hands it primitives from a Slack event; it
decides whether to run a turn and posts the result. It knows GitHub, Slack, and Claude only as
plain function calls.
"""

import logging
from contextlib import suppress
from dataclasses import dataclass

from slack_sdk import WebClient

from grill_bot.adapters import claude, github, slack

OUT_OF_SESSION_MESSAGE = (
    "Hi! I only help inside an active grilling session, and this thread isn't one yet. "
    "A session starts from a `needs-a-human` issue — mention me there once it's running."
)
NUDGE_MESSAGE = (
    "Looks like that message was just my name. Mention me again with your answer "
    "and I'll pick it up."
)
TURN_FAILED_MESSAGE = "Sorry — I hit an error running that turn. Mention me again to retry."

# Reaction feedback on the human's message: working while the turn runs, then the outcome.
WORKING_REACTION = "eyes"
DONE_REACTION = "white_check_mark"
FAILED_REACTION = "warning"


@dataclass(frozen=True)
class IssueRef:
    """Locates the GitHub issue a thread is grilling: repo as 'owner/name', plus the number."""

    repo: str
    number: int


@dataclass(frozen=True)
class Issue:
    """The grilling's originating issue: its title and body."""

    title: str
    body: str


@dataclass(frozen=True)
class Message:
    """One message in an owned thread: its text, and whether the bot authored it."""

    text: str
    is_bot: bool


@dataclass(frozen=True)
class Mention:
    """The @mention the bot reacts to, as plain primitives off the Slack event."""

    channel: str
    thread_ts: str | None
    message_ts: str
    text: str


def build_transcript(issue: Issue, messages: list[Message]) -> str:
    """Builds the transcript fed to a turn: the issue (title + body) + the whole thread."""
    lines = [f"# {issue.title}", issue.body, "", "## Thread"]
    for message in messages:
        speaker = "bot" if message.is_bot else "user"
        lines.append(f"[{speaker}] {message.text}")
    return "\n".join(lines)


def _swap_reaction(client: WebClient, channel: str, timestamp: str, old: str, new: str) -> None:
    """Replaces one reaction with another; removing the old one is best-effort."""
    with suppress(Exception):
        slack.remove_reaction(client, channel, timestamp, old)
    slack.add_reaction(client, channel, timestamp, new)


def on_bot_mentioned(
    client: WebClient,
    github_token: str,
    owned: dict[str, IssueRef],
    bot_id: str,
    mention: Mention,
) -> None:
    """Runs a grilling turn for a mention in an owned thread; replies inline otherwise.

    Inside an owned thread the human's message gets a `working` reaction while the turn runs,
    then `done` on success or `failed` on error — so a slow or broken turn is never silent.
    """
    thread_ts = mention.thread_ts
    reply_ts = thread_ts or mention.message_ts
    if thread_ts is None or thread_ts not in owned:
        slack.post_message(client, mention.channel, OUT_OF_SESSION_MESSAGE, reply_ts)
        return
    answer = slack.strip_mentions(mention.text)
    if not answer:
        slack.post_message(client, mention.channel, NUDGE_MESSAGE, reply_ts)
        return

    slack.add_reaction(client, mention.channel, mention.message_ts, WORKING_REACTION)
    try:
        issue_ref = owned[thread_ts]
        title, body = github.fetch_issue(github_token, issue_ref.repo, issue_ref.number)
        thread = slack.fetch_thread(client, mention.channel, thread_ts, bot_id)
        messages = [Message(text=line, is_bot=is_bot) for line, is_bot in thread]
        reply = claude.run_turn(build_transcript(Issue(title=title, body=body), messages))
    except Exception:
        logging.exception("grilling turn failed for %s", thread_ts)
        slack.post_message(client, mention.channel, TURN_FAILED_MESSAGE, thread_ts)
        _swap_reaction(
            client, mention.channel, mention.message_ts, WORKING_REACTION, FAILED_REACTION
        )
        return
    slack.post_message(client, mention.channel, reply, thread_ts)
    _swap_reaction(client, mention.channel, mention.message_ts, WORKING_REACTION, DONE_REACTION)
