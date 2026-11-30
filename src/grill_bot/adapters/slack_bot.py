"""Slack adapter — Socket Mode bot that responds to @mentions in owned threads.

Only Slack lives here. The handler recognises a mention in an owned thread and **delegates**
answering to an injected `on_answer` port; it never knows the answer comes from GitHub + Claude.
"""

import re
from collections.abc import Callable
from typing import Any

from slack_bolt import App
from slack_bolt.context.say.say import Say
from slack_sdk import WebClient
from slack_sdk.web import SlackResponse

from grill_bot.grilling import Message

_MENTION_RE = re.compile(r"<@[A-Z0-9]+>")

# The bot always responds to a mention (ADR-0005). These are its non-answer replies.
OUT_OF_SESSION_MESSAGE = (
    "Hi! I only help inside an active grilling session, and this thread isn't one yet. "
    "A session starts from a `needs-a-human` issue — mention me there once it's running."
)
NUDGE_MESSAGE = (
    "Looks like that message was just my name. Mention me again with your answer "
    "and I'll pick it up."
)

# Port: given (client, channel, thread_ts), produce and post the bot's answer for that thread.
OnAnswer = Callable[[WebClient, str, str], None]


def _strip_mentions(text: str) -> str:
    """Removes Slack mentions (`<@U…>`) and surrounding whitespace."""
    return _MENTION_RE.sub("", text).strip()


def bot_user_id(client: WebClient) -> str:
    """Returns the bot's own Slack user id (used to tell its messages from humans')."""
    return str(client.auth_test()["user_id"])


def post_root(client: WebClient, channel: str, text: str) -> str:
    """Posts the opener; returns its ts (the owned thread_ts)."""
    resp: SlackResponse = client.chat_postMessage(channel=channel, text=text)
    return str(resp["ts"])


def post_reply(client: WebClient, channel: str, thread_ts: str, text: str) -> None:
    """Posts a message into an existing thread."""
    client.chat_postMessage(channel=channel, text=text, thread_ts=thread_ts)


def fetch_thread(client: WebClient, channel: str, thread_ts: str, uid: str) -> list[Message]:
    """Reads a thread's replies into domain Messages (mentions stripped, bot messages flagged)."""
    response: SlackResponse = client.conversations_replies(channel=channel, ts=thread_ts)
    raw: list[dict[str, Any]] = response.get("messages") or []
    return [
        Message(text=_strip_mentions(str(msg.get("text") or "")), is_bot=msg.get("user") == uid)
        for msg in raw
    ]


def _make_mention_handler(
    is_owned: Callable[[str], bool], on_answer: OnAnswer
) -> Callable[..., None]:
    """Returns an app_mention handler: inside an owned thread, delegate to `on_answer`.

    Outside owned threads, or on an empty mention, it replies inline. It stays agnostic of how
    an answer is produced — that is the `on_answer` port's job.
    """

    def handle_mention(event: dict[str, Any], say: Say, client: WebClient) -> None:
        thread_ts: str | None = event.get("thread_ts")
        reply_ts = thread_ts or str(event.get("ts", ""))
        if thread_ts is None or not is_owned(thread_ts):
            say(text=OUT_OF_SESSION_MESSAGE, thread_ts=reply_ts)
            return
        answer = _strip_mentions(str(event.get("text") or ""))
        if not answer:
            say(text=NUDGE_MESSAGE, thread_ts=reply_ts)
            return
        on_answer(client, str(event.get("channel") or ""), thread_ts)

    return handle_mention


def build_app(bot_token: str, is_owned: Callable[[str], bool], on_answer: OnAnswer) -> App:
    """Creates a Bolt App that answers @mentions in owned threads via the `on_answer` port."""
    app = App(token=bot_token)
    app.event("app_mention")(_make_mention_handler(is_owned, on_answer))
    return app
