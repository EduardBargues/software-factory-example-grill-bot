"""Entry point — runs the Slack Socket Mode connection and dispatches to the use case.

On an @mention, it pulls the primitives off the event and calls `on_bot_mentioned`. Bolt acks
the Events-API envelope immediately and runs this listener on its background thread pool
(`process_before_response=False`, the default), so the multi-second turn never delays the ack or
blocks other events — Slack does not retry. (De-duping retried deliveries is #18.)

The service runs constantly and posts nothing on startup. Sessions are registered by the polling
loop (ticket 07) into `sessions`; until then the registry is empty. A resume-only turn touches
neither GitHub nor the bot's user id here — #07 re-adds `GITHUB_TOKEN` + the bot user id when it
fetches issues to *start* sessions. In a container there is no `.env`, so `load_dotenv` is a no-op
and injected env vars win.
"""

import os
from typing import Any

from dotenv import load_dotenv
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

from grill_bot.use_case_on_bot_mentioned import GrillingSession, Mention, on_bot_mentioned


def main() -> None:
    load_dotenv(override=False)  # no-op in a container; injected env vars take precedence
    bot_token = os.environ["SLACK_BOT_TOKEN"]
    app_token = os.environ["SLACK_APP_TOKEN"]

    sessions: list[GrillingSession] = []  # populated per session by the polling loop (ticket 07)
    app = App(token=bot_token)

    @app.event("app_mention")
    def handle_mention(event: dict[str, Any]) -> None:
        mention = Mention(
            channel=str(event.get("channel") or ""),
            thread_ts=event.get("thread_ts"),
            message_ts=str(event.get("ts") or ""),
            text=str(event.get("text") or ""),
        )
        on_bot_mentioned(app.client, sessions, mention)

    SocketModeHandler(app, app_token).start()  # type: ignore[no-untyped-call]


if __name__ == "__main__":
    main()
