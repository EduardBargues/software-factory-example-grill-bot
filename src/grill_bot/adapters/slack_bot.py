"""Slack adapter — Socket Mode bot that responds to @mentions, driving owned threads."""

import re
import shutil
import subprocess  # nosec B404
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from slack_bolt import App
from slack_bolt.context.say.say import Say
from slack_sdk import WebClient
from slack_sdk.web import SlackResponse

from grill_bot.adapters.claude import run_turn

_MENTION_RE = re.compile(r"<@[A-Z0-9]+>")

# The bot always responds to a mention (ADR-0005). These are its non-answer replies.
OUT_OF_SESSION_MESSAGE = (
    "Hi! I only help inside an active grilling session, and this thread isn't one yet. "
    "A session starts from a `needs-a-human` issue — mention me there once it's running."
)
EMPTY_MENTION_MESSAGE = (
    "Looks like that message was just my name. Mention me again with your answer "
    "and I'll pick it up."
)


@dataclass(frozen=True)
class IssueRef:
    """Reference to a GitHub issue: repo as 'owner/name', plus the issue number."""

    repo: str
    number: int


def _strip_mentions(text: str) -> str:
    """Removes Slack mentions (`<@U…>`) and surrounding whitespace."""
    return _MENTION_RE.sub("", text).strip()


def post_root(client: WebClient, channel: str, text: str) -> str:
    """Posts the opener; returns its ts (the owned thread_ts)."""
    resp: SlackResponse = client.chat_postMessage(channel=channel, text=text)
    return str(resp["ts"])


def _fetch_issue_body(issue_ref: IssueRef) -> str:
    """Fetches the GitHub issue body text via the gh CLI."""
    gh = shutil.which("gh")
    if gh is None:
        raise RuntimeError("gh CLI not found on PATH; install GitHub CLI to fetch issues")
    result = subprocess.run(  # nosec B603
        [
            gh,
            "issue",
            "view",
            str(issue_ref.number),
            "--repo",
            issue_ref.repo,
            "--json",
            "body",
            "--jq",
            ".body",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def _fetch_transcript(client: WebClient, channel: str, thread_ts: str, bot_user_id: str) -> str:
    """Re-fetches thread replies and returns bot messages + answers filtered as a transcript."""
    mention_marker = f"<@{bot_user_id}>"
    response: SlackResponse = client.conversations_replies(channel=channel, ts=thread_ts)
    messages: list[dict[str, Any]] = response.get("messages") or []
    lines: list[str] = []
    for msg in messages:
        text = str(msg.get("text") or "")
        if msg.get("user") == bot_user_id:
            lines.append(f"[bot] {text}")
        elif mention_marker in text:
            lines.append(f"[user] {_strip_mentions(text)}")
    return "\n".join(lines)


def _do_turn(
    client: WebClient,
    channel: str,
    thread_ts: str,
    issue_ref: IssueRef,
    bot_user_id: str,
) -> None:
    """Fetches the mapped issue + filtered transcript, runs a Sonnet turn, posts the reply."""
    issue_body = _fetch_issue_body(issue_ref)
    transcript = _fetch_transcript(client, channel, thread_ts, bot_user_id)
    context = (
        f"Issue #{issue_ref.number} in {issue_ref.repo}:\n{issue_body}"
        f"\n\nThread transcript:\n{transcript}"
    )
    reply = run_turn(context)
    client.chat_postMessage(channel=channel, text=reply, thread_ts=thread_ts)


def _make_mention_handler(
    owned: dict[str, IssueRef],
    client: WebClient,
    bot_user_id: str,
) -> Callable[..., None]:
    """Returns an app_mention handler for owned threads.

    Inside an owned thread, assembles the mapped issue + filtered thread transcript, runs a
    Sonnet turn, and posts the reply. Outside owned threads, or on empty mentions, replies
    inline. The turn runs synchronously (one grilling at a time; concurrency is a later ticket).
    """

    def handle_mention(event: dict[str, Any], say: Say) -> None:
        thread_ts: str | None = event.get("thread_ts")
        reply_ts = thread_ts or str(event.get("ts", ""))
        if thread_ts is None or thread_ts not in owned:
            say(text=OUT_OF_SESSION_MESSAGE, thread_ts=reply_ts)
            return
        answer = _strip_mentions(str(event.get("text") or ""))
        if not answer:
            say(text=EMPTY_MENTION_MESSAGE, thread_ts=reply_ts)
            return
        channel = str(event.get("channel") or "")
        _do_turn(client, channel, thread_ts, owned[thread_ts], bot_user_id)

    return handle_mention


def build_app(bot_token: str, owned: dict[str, IssueRef]) -> App:
    """Creates a Bolt App that responds to @mentions, driving owned (active-session) threads."""
    app = App(token=bot_token)
    bot_user_id = str(app.client.auth_test()["user_id"])
    app.event("app_mention")(_make_mention_handler(owned, app.client, bot_user_id))
    return app
