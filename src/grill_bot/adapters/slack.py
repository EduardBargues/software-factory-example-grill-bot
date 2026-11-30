"""Slack adapter — pure functions over the Slack Web API. Only Slack lives here.

No Bolt app and no event wiring: that is the entry point's job (it owns the websocket). These
functions take a `WebClient` plus primitives and return primitives — nothing to inject or call.
"""

import re
from typing import Any

from slack_sdk import WebClient
from slack_sdk.web import SlackResponse

_MENTION_RE = re.compile(r"<@[A-Z0-9]+>")


def strip_mentions(text: str) -> str:
    """Removes Slack mentions (`<@U…>`) and surrounding whitespace."""
    return _MENTION_RE.sub("", text).strip()


def bot_user_id(client: WebClient) -> str:
    """Returns the bot's own Slack user id (used to tell its messages from humans')."""
    return str(client.auth_test()["user_id"])


def post_message(client: WebClient, channel: str, text: str, thread_ts: str | None = None) -> str:
    """Posts a message (into a thread when `thread_ts` is given); returns its ts."""
    resp: SlackResponse = client.chat_postMessage(channel=channel, text=text, thread_ts=thread_ts)
    return str(resp["ts"])


def add_reaction(client: WebClient, channel: str, timestamp: str, name: str) -> None:
    """Adds an emoji reaction (e.g. 'eyes') to a message."""
    client.reactions_add(channel=channel, timestamp=timestamp, name=name)


def remove_reaction(client: WebClient, channel: str, timestamp: str, name: str) -> None:
    """Removes an emoji reaction from a message."""
    client.reactions_remove(channel=channel, timestamp=timestamp, name=name)


def fetch_thread(
    client: WebClient, channel: str, thread_ts: str, bot_id: str
) -> list[tuple[str, bool]]:
    """Reads a thread's replies as (text, is_bot) pairs, mentions stripped, in order."""
    resp: SlackResponse = client.conversations_replies(channel=channel, ts=thread_ts)
    raw: list[dict[str, Any]] = resp.get("messages") or []
    return [(strip_mentions(str(msg.get("text") or "")), msg.get("user") == bot_id) for msg in raw]
