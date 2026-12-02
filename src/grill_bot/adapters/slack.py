"""Slack adapter — pure functions over the Slack Web API. Only Slack lives here.

No Bolt app and no event wiring: that is the entry point's job (it runs the websocket). These
functions take a `WebClient` plus primitives and return primitives — nothing to inject or call.
"""

import re

from slack_sdk import WebClient
from slack_sdk.web import SlackResponse

_MENTION_RE = re.compile(r"<@[A-Z0-9]+>")


def strip_mentions(text: str) -> str:
    """Removes Slack mentions (`<@U…>`) and surrounding whitespace."""
    return _MENTION_RE.sub("", text).strip()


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
