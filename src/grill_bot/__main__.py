"""Entry point — runs the Slack Socket Mode connection and the escalation poll loop.

On an @mention, it pulls the primitives off the event and calls `on_bot_mentioned`. Bolt acks
the Events-API envelope immediately and runs this listener on its background thread pool
(`process_before_response=False`, the default), so the multi-second turn never delays the ack or
blocks other events — Slack does not retry. (De-duping retried deliveries is #18.)

Alongside Socket Mode, a background daemon thread polls the child repos every
`POLL_INTERVAL_SECONDS` for `agent:grill-with-docs` issues (via `find_escalations`) and hands each
to the session-opener. Opening the session is #36; `_open_session` is the seam, stubbed to log for
now. The poll and the @mention listener both touch `sessions`, but the stub does not write it yet,
so there is no race until #36 — the per-thread lock is #18. In a container there is no `.env`, so
`load_dotenv` is a no-op and injected env vars win.
"""

import logging
import os
import threading
import time
from typing import Any

from dotenv import load_dotenv
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

from grill_bot.models.domain import GrillingSession
from grill_bot.models.github import IssueRef
from grill_bot.models.slack import ChannelId, Mention, MessageTs, ThreadTs
from grill_bot.use_cases.on_bot_mentioned import on_bot_mentioned
from grill_bot.use_cases.poll_for_escalations import find_escalations

logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 60
# Default polled repos (comma-separated owner/name in GRILL_REPOS): the two factory child repos.
_DEFAULT_GRILL_REPOS = (
    "EduardBargues/software-factory-example-python,EduardBargues/software-factory-example-terraform"
)


def _open_session(ref: IssueRef) -> None:
    """Session-opener seam — filled by #36 (resolve channel, grill first, register, swap label).
    Stubbed here so detection is wired end-to-end without opening anything yet."""
    logger.info("detected grilling escalation: %s#%s", ref.repo, ref.number)


def _poll_for_escalations(token: str, repos: list[str]) -> None:
    """The poll loop (I/O wiring): every POLL_INTERVAL_SECONDS, detect escalations and hand each to
    the opener. Runs on a daemon thread alongside Socket Mode."""
    while True:
        for ref in find_escalations(token, repos):
            _open_session(ref)
        time.sleep(POLL_INTERVAL_SECONDS)


def main() -> None:
    load_dotenv(override=False)  # no-op in a container; injected env vars take precedence
    bot_token = os.environ["SLACK_BOT_TOKEN"]
    app_token = os.environ["SLACK_APP_TOKEN"]
    github_token = os.environ["GITHUB_TOKEN"]
    repos = [
        r.strip()
        for r in os.environ.get("GRILL_REPOS", _DEFAULT_GRILL_REPOS).split(",")
        if r.strip()
    ]

    sessions: list[GrillingSession] = []  # populated per session by the opener (#36)
    app = App(token=bot_token)

    @app.event("app_mention")
    def handle_mention(event: dict[str, Any]) -> None:
        raw_thread_ts = event.get("thread_ts")
        mention = Mention(
            channel=ChannelId(str(event.get("channel") or "")),
            thread_ts=ThreadTs(str(raw_thread_ts)) if raw_thread_ts else None,
            message_ts=MessageTs(str(event.get("ts") or "")),
            text=str(event.get("text") or ""),
        )
        on_bot_mentioned(app.client, sessions, mention)

    threading.Thread(
        target=_poll_for_escalations,
        args=(github_token, repos),
        name="grill-poll",
        daemon=True,
    ).start()

    SocketModeHandler(app, app_token).start()  # type: ignore[no-untyped-call]


if __name__ == "__main__":
    main()
