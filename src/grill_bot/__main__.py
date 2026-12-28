"""Entry point — runs the Slack Socket Mode connection and the escalation poll loop.

On an @mention, it hands the raw event to `on_bot_mentioned`. Bolt acks the Events-API envelope
immediately and runs this listener on its background thread pool
(`process_before_response=False`, the default), so the multi-second turn never delays the ack or
blocks other events — Slack does not retry. (De-duping retried deliveries is #18.)

Alongside Socket Mode, a background daemon thread polls the child repos for escalations (via
`keep_polling_for_escalations`) and opens a grilling session for each (via
`open_grilling_session`). The poll thread and the @mention listener both touch
`sessions` now that the opener writes it, so a per-thread lock is still owed (#18). In a container
there is no `.env`, so `load_dotenv` is a no-op and injected env vars win.
"""

import os
import threading
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

from grill_bot.config import GrillConfig, parse_approvers, parse_grill_repos, parse_hub_repo
from grill_bot.models.domain import GrillingSession
from grill_bot.models.github import IssueRef
from grill_bot.models.slack import ChannelId
from grill_bot.use_cases.on_bot_mentioned import on_bot_mentioned
from grill_bot.use_cases.open_grilling_session import open_grilling_session
from grill_bot.use_cases.poll_for_escalations import keep_polling_for_escalations


def main() -> None:
    load_dotenv(override=False)  # no-op in a container; injected env vars take precedence
    bot_token = os.environ["SLACK_BOT_TOKEN"]
    app_token = os.environ["SLACK_APP_TOKEN"]
    github_token = os.environ["GITHUB_TOKEN"]
    repos = parse_grill_repos(os.environ.get("GRILL_REPOS"))
    config = GrillConfig(
        default_channel=ChannelId(os.environ["GRILL_DEFAULT_CHANNEL"]),
        workdir_base=Path(
            os.environ.get("GRILL_WORKDIR", str(Path.home() / ".grill-bot" / "sessions"))
        ),
        hub_url=parse_hub_repo(os.environ.get("GRILL_HUB_REPO")),
        approvers=parse_approvers(os.environ.get("GRILL_APPROVERS")),
    )

    sessions: list[GrillingSession] = []  # populated per session by the opener
    app = App(token=bot_token)

    @app.event("app_mention")
    def handle_mention(event: dict[str, Any], context: dict[str, Any]) -> None:
        on_bot_mentioned(app.client, github_token, sessions, event, context)

    def open_session(issue: IssueRef) -> None:
        open_grilling_session(app.client, github_token, sessions, issue, config)

    threading.Thread(
        target=keep_polling_for_escalations,
        args=(github_token, repos, open_session),
        name="grill-poll",
        daemon=True,
    ).start()

    SocketModeHandler(app, app_token).start()  # type: ignore[no-untyped-call]


if __name__ == "__main__":
    main()
