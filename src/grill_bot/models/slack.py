"""Slack-language models — the messages and mentions the bot reads from a thread."""

from dataclasses import dataclass
from typing import NewType

# Opaque Slack identifiers. Distinct nominal types so one can't be passed where another is
# meant (a thread ts where a message ts is expected, say); at runtime each is just its string.
ChannelId = NewType("ChannelId", str)
ThreadTs = NewType("ThreadTs", str)
MessageTs = NewType("MessageTs", str)


@dataclass(frozen=True)
class SlackThread:
    """A Slack thread, located by its channel and the opener message's ts."""

    channel: ChannelId
    thread_ts: ThreadTs


@dataclass(frozen=True)
class Message:
    """One message in a grilling session's thread: its text, and whether the bot authored it."""

    text: str
    is_bot: bool


@dataclass(frozen=True)
class Mention:
    """The @mention the bot reacts to, read off a Slack event."""

    channel: ChannelId
    thread_ts: ThreadTs | None
    message_ts: MessageTs
    text: str
