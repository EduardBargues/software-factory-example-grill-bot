"""Entry point — runs the Slack Socket Mode connection and the escalation poll loop.

On an @mention, it pulls the primitives off the event and calls `on_bot_mentioned`. Bolt acks
the Events-API envelope immediately and runs this listener on its background thread pool
(`process_before_response=False`, the default), so the multi-second turn never delays the ack or
blocks other events — Slack does not retry. (De-duping retried deliveries is #18.)

Alongside Socket Mode, a background daemon thread polls the child repos every
`POLL_INTERVAL_SECONDS` for escalations (via `find_escalations`) and opens a grilling session for
each (via `open_grilling_session`). The poll thread and the @mention listener both touch `sessions`
now that the opener writes it, so a per-thread lock is still owed (#18). In a container there is no
`.env`, so `load_dotenv` is a no-op and injected env vars win.
"""

import logging
import os
import threading
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler
from slack_sdk import WebClient

from grill_bot.config import GrillConfig
from grill_bot.models.domain import GrillingSession
from grill_bot.models.git import CloneUrl
from grill_bot.models.slack import ChannelId, Mention, MessageTs, TeamId, ThreadTs, UserId
from grill_bot.use_cases.on_bot_mentioned import on_bot_mentioned
from grill_bot.use_cases.open_grilling_session import open_grilling_session
from grill_bot.use_cases.poll_for_escalations import find_escalations

logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 60
# Default polled repos (comma-separated owner/name in GRILL_REPOS): the two factory child repos.
_DEFAULT_GRILL_REPOS = (
    "EduardBargues/software-factory-example-python,EduardBargues/software-factory-example-terraform"
)
# The hub repo whose .claude/skills the bot clones per session (default branch, no pin — ADR-0001).
_DEFAULT_HUB_REPO = "EduardBargues/software-factory-example-home-repo"


def _poll_for_escalations(
    client: WebClient,
    github_token: str,
    repos: list[str],
    sessions: list[GrillingSession],
    config: GrillConfig,
) -> None:
    """The poll loop (I/O wiring): every POLL_INTERVAL_SECONDS, detect escalations and open a
    grilling session for each. Runs on a daemon thread alongside Socket Mode."""
    while True:
        for issue in find_escalations(github_token, repos):
            logger.info("opening grilling session for %s#%s", issue.repo, issue.number)
            open_grilling_session(client, github_token, sessions, issue, config)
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
    hub_repo = os.environ.get("GRILL_HUB_REPO", _DEFAULT_HUB_REPO)
    config = GrillConfig(
        default_channel=ChannelId(os.environ["GRILL_DEFAULT_CHANNEL"]),
        workdir_base=Path(
            os.environ.get("GRILL_WORKDIR", str(Path.home() / ".grill-bot" / "sessions"))
        ),
        hub_url=CloneUrl(f"https://github.com/{hub_repo}.git"),
    )

    sessions: list[GrillingSession] = []  # populated per session by the opener
    app = App(token=bot_token)

    @app.event("app_mention")
    def handle_mention(event: dict[str, Any], context: dict[str, Any]) -> None:
        raw_thread_ts = event.get("thread_ts")
        mention = Mention(
            channel=ChannelId(str(event.get("channel") or "")),
            thread_ts=ThreadTs(str(raw_thread_ts)) if raw_thread_ts else None,
            message_ts=MessageTs(str(event.get("ts") or "")),
            text=str(event.get("text") or ""),
            user=UserId(str(event.get("user") or "")),
            team=TeamId(str(context.get("team_id") or event.get("team") or "")),
        )
        on_bot_mentioned(app.client, github_token, sessions, mention)

    threading.Thread(
        target=_poll_for_escalations,
        args=(app.client, github_token, repos, sessions, config),
        name="grill-poll",
        daemon=True,
    ).start()

    SocketModeHandler(app, app_token).start()  # type: ignore[no-untyped-call]


if __name__ == "__main__":
    main()
