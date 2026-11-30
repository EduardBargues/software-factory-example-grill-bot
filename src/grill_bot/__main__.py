"""Entry point — owns the Slack Socket Mode connection and dispatches to the use case.

On an @mention, it pulls the primitives off the event and calls `on_bot_mentioned`. Bolt acks
the Events-API envelope immediately and runs this listener on its background thread pool
(`process_before_response=False`, the default), so the multi-second turn never delays the ack or
blocks other events — Slack does not retry. (De-duping retried deliveries is #18.)

The service runs constantly and posts nothing on startup. Sessions are registered by the polling
loop (ticket 07) into `owned`; until then the registry is empty. In a container there is no
`.env`, so `load_dotenv(override=False)` is a no-op and injected env vars win.
"""

import os
from typing import Any

from dotenv import load_dotenv
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

from grill_bot.adapters import slack
from grill_bot.use_case_on_bot_mentioned import IssueRef, Mention, on_bot_mentioned


def main() -> None:
    load_dotenv(override=False)  # no-op in a container; injected env vars take precedence
    bot_token = os.environ["SLACK_BOT_TOKEN"]
    app_token = os.environ["SLACK_APP_TOKEN"]
    github_token = os.environ["GITHUB_TOKEN"]

    owned: dict[str, IssueRef] = {}  # populated per session by the polling loop (ticket 07)
    app = App(token=bot_token)
    bot_id = slack.bot_user_id(app.client)

    @app.event("app_mention")
    def handle_mention(event: dict[str, Any]) -> None:
        mention = Mention(
            channel=str(event.get("channel") or ""),
            thread_ts=event.get("thread_ts"),
            message_ts=str(event.get("ts") or ""),
            text=str(event.get("text") or ""),
        )
        on_bot_mentioned(app.client, github_token, owned, bot_id, mention)

    SocketModeHandler(app, app_token).start()  # type: ignore[no-untyped-call]


if __name__ == "__main__":
    main()
