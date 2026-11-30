"""Use case — what the bot does when it is mentioned in a Slack thread.

The orchestration layer: it owns the grilling domain (the issue/thread types and the transcript)
and calls the pure adapter functions. The entry point hands it primitives from a Slack event; it
decides whether to run a turn and posts the result. It knows GitHub, Slack, and Claude only as
plain function calls.
"""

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


def on_bot_mentioned(
    client: WebClient,
    github_token: str,
    owned: dict[str, IssueRef],
    bot_id: str,
    mention: Mention,
) -> None:
    """Runs a grilling turn for a mention in an owned thread; replies inline otherwise."""
    thread_ts = mention.thread_ts
    reply_ts = thread_ts or mention.message_ts
    if thread_ts is None or thread_ts not in owned:
        slack.post_message(client, mention.channel, OUT_OF_SESSION_MESSAGE, reply_ts)
        return
    answer = slack.strip_mentions(mention.text)
    if not answer:
        slack.post_message(client, mention.channel, NUDGE_MESSAGE, reply_ts)
        return
    issue_ref = owned[thread_ts]
    title, body = github.fetch_issue(github_token, issue_ref.repo, issue_ref.number)
    thread = slack.fetch_thread(client, mention.channel, thread_ts, bot_id)
    messages = [Message(text=line, is_bot=is_bot) for line, is_bot in thread]
    reply = claude.run_turn(build_transcript(Issue(title=title, body=body), messages))
    slack.post_message(client, mention.channel, reply, thread_ts)
