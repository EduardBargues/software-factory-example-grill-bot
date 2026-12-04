"""Slack-language models — the messages and mentions the bot reads from a thread."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Message:
    """One message in a grilling session's thread: its text, and whether the bot authored it."""

    text: str
    is_bot: bool


@dataclass(frozen=True)
class Mention:
    """The @mention the bot reacts to, as plain primitives off the Slack event."""

    channel: str
    thread_ts: str | None
    message_ts: str
    text: str
