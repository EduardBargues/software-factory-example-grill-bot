"""Slack adapter — pure functions over the Slack Web API. Only Slack lives here.

No Bolt app and no event wiring: that is the entry point's job (it runs the websocket). These
functions take a `WebClient` plus Slack-language identifiers and return them — nothing to inject.
"""

import re
from collections.abc import Mapping

from slack_sdk import WebClient
from slack_sdk.web import SlackResponse

from grill_bot.models.slack import (
    ChannelId,
    LinkUrl,
    MarkdownKind,
    MarkdownPart,
    MarkdownText,
    Mention,
    MessageTs,
    Reaction,
    StreamHandle,
    TeamId,
    ThreadTs,
    UserId,
)

_MENTION_RE = re.compile(r"<@[A-Z0-9]+>")
_MARKDOWN_RE = re.compile(
    r"(?P<verbatim>(?P<fence>`{3,}|~{3,})[\s\S]*?(?:(?P=fence)|\Z)"
    r"|\[(?:[^\[\]]|\[[^\[\]]*\])*\]\([^)\n]*\)"
    r"|<https?://[^>\n]*>)"
    r"|(?P<span>(?<!`)(?P<tick>`+)(?!`)(?P<code>[^\n]*?)(?<!`)(?P=tick)(?!`))"
)


def parse_mention(event: Mapping[str, object], context: Mapping[str, object]) -> Mention:
    raw_thread_ts = event.get("thread_ts")
    return Mention(
        channel=ChannelId(str(event.get("channel") or "")),
        thread_ts=ThreadTs(str(raw_thread_ts)) if raw_thread_ts else None,
        message_ts=MessageTs(str(event.get("ts") or "")),
        text=str(event.get("text") or ""),
        user=UserId(str(event.get("user") or "")),
        team=TeamId(str(context.get("team_id") or event.get("team") or "")),
    )


def strip_mentions(text: str) -> str:
    """Removes Slack mentions (`<@U…>`) and surrounding whitespace."""
    return _MENTION_RE.sub("", text).strip()


def mrkdwn_link(url: LinkUrl, text: str) -> str:
    return f"<{url}|{text}>"


def markdown_link(url: LinkUrl, text: str) -> str:
    return f"[{text}]({url})"


def split_markdown(markdown_text: MarkdownText) -> list[MarkdownPart]:
    parts: list[MarkdownPart] = []
    end = 0  # pragma: no mutate
    for match in _MARKDOWN_RE.finditer(markdown_text):
        prose = MarkdownText(markdown_text[end : match.start()])
        parts.append(MarkdownPart(MarkdownKind.PROSE, prose))
        whole = MarkdownText(match[0])
        if match["span"]:
            code = MarkdownText(match["code"])
            parts.append(MarkdownPart(MarkdownKind.CODE_SPAN, whole, code))
        else:
            parts.append(MarkdownPart(MarkdownKind.VERBATIM, whole))
        end = match.end()
    parts.append(MarkdownPart(MarkdownKind.PROSE, MarkdownText(markdown_text[end:])))
    return parts


def post_message(
    client: WebClient, channel: ChannelId, text: str, thread_ts: ThreadTs | None = None
) -> MessageTs:
    """Posts a message (into a thread when `thread_ts` is given); returns its ts."""
    resp: SlackResponse = client.chat_postMessage(channel=channel, text=text, thread_ts=thread_ts)
    return MessageTs(str(resp["ts"]))


def start_stream(
    client: WebClient,
    channel: ChannelId,
    thread_ts: ThreadTs,
    recipient_user: UserId,
    recipient_team: TeamId,
) -> StreamHandle:
    """Opens a live streaming message in a thread; returns the handle append/stop act on.

    Streaming lets the human watch a turn unfold — the grilling questions land as Claude asks
    them, not only at the end (#46). chat.startStream requires the recipient user and their team
    when streaming into a channel; those come from the mention that triggered the turn.
    """
    resp: SlackResponse = client.chat_startStream(
        channel=channel,
        thread_ts=thread_ts,
        recipient_user_id=recipient_user,
        recipient_team_id=recipient_team,
    )
    return StreamHandle(channel=channel, ts=MessageTs(str(resp["ts"])))


def append_stream(client: WebClient, handle: StreamHandle, markdown_text: str) -> None:
    """Appends a chunk of text to a live streaming message."""
    client.chat_appendStream(channel=handle.channel, ts=handle.ts, markdown_text=markdown_text)


def stop_stream(client: WebClient, handle: StreamHandle) -> None:
    """Finalizes a live streaming message; no more chunks can be appended after this."""
    client.chat_stopStream(channel=handle.channel, ts=handle.ts)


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
