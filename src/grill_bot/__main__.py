"""Entry point + composition root — wires the Slack adapter to GitHub, grilling, and Claude.

This is the one place that knows all the pieces fit together. The Slack adapter stays agnostic:
it calls the `on_answer` port defined here, which fetches the issue (GitHub) and the thread
(Slack), builds the transcript (grilling), runs the turn (Claude), and posts the reply (Slack).

The service runs constantly and posts nothing on startup. Sessions are registered by the polling
loop (ticket 07) into `owned`; until then the registry is empty. In a container there is no
`.env`, so `load_dotenv(override=False)` is a no-op and injected env vars win.
"""

import os

from dotenv import load_dotenv
from slack_bolt.adapter.socket_mode import SocketModeHandler
from slack_sdk import WebClient

from grill_bot.adapters import claude, github, slack_bot
from grill_bot.adapters.github import IssueRef
from grill_bot.grilling import build_transcript


def main() -> None:
    load_dotenv(override=False)  # no-op in a container; injected env vars take precedence
    bot_token = os.environ["SLACK_BOT_TOKEN"]
    app_token = os.environ["SLACK_APP_TOKEN"]

    owned: dict[str, IssueRef] = {}  # populated per session by the polling loop (ticket 07)

    def on_answer(client: WebClient, channel: str, thread_ts: str) -> None:
        issue = github.fetch_issue(owned[thread_ts])
        messages = slack_bot.fetch_thread(client, channel, thread_ts, slack_bot.bot_user_id(client))
        reply = claude.run_turn(build_transcript(issue, messages))
        slack_bot.post_reply(client, channel, thread_ts, reply)

    app = slack_bot.build_app(bot_token, lambda thread_ts: thread_ts in owned, on_answer)
    SocketModeHandler(app, app_token).start()  # type: ignore[no-untyped-call]


if __name__ == "__main__":
    main()
