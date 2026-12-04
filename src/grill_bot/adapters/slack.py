"""Slack adapter — pure functions over the Slack Web API. Only Slack lives here.

No Bolt app and no event wiring: that is the entry point's job (it runs the websocket). These
functions take a `WebClient` plus Slack-language identifiers and return them — nothing to inject.
"""

import re

from slack_sdk import WebClient
from slack_sdk.web import SlackResponse

from grill_bot.models.slack import ChannelId, MessageTs, Reaction, ThreadTs

_MENTION_RE = re.compile(r"<@[A-Z0-9]+>")


def strip_mentions(text: str) -> str:
    """Removes Slack mentions (`<@U…>`) and surrounding whitespace."""
    return _MENTION_RE.sub("", text).strip()


def post_message(
    client: WebClient, channel: ChannelId, text: str, thread_ts: ThreadTs | None = None
) -> MessageTs:
    """Posts a message (into a thread when `thread_ts` is given); returns its ts."""
    resp: SlackResponse = client.chat_postMessage(channel=channel, text=text, thread_ts=thread_ts)
    return MessageTs(str(resp["ts"]))


def add_reaction(
    client: WebClient, channel: ChannelId, timestamp: MessageTs, name: Reaction
) -> None:
    """Adds an emoji reaction to a message."""
    client.reactions_add(channel=channel, timestamp=timestamp, name=name)


def remove_reaction(
    client: WebClient, channel: ChannelId, timestamp: MessageTs, name: Reaction
) -> None:
    """Removes an emoji reaction from a message."""
    client.reactions_remove(channel=channel, timestamp=timestamp, name=name)
