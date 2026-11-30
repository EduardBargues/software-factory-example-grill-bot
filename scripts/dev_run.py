"""Dev runner — seed ONE grilling session and listen, so you can test a real turn locally.

Stands in for the not-yet-built polling loop (#7): it posts an opener to a channel, owns that
thread against a GitHub issue, and starts the bot. Mention @grill-bot in the opened thread and it
runs a real Sonnet turn over the issue + the thread. Throwaway local helper — not part of the PR.

Env (.env): SLACK_BOT_TOKEN, SLACK_APP_TOKEN, GITHUB_TOKEN, GRILL_DEV_CHANNEL (channel id/name the
bot was invited to). Optional: GRILL_DEV_REPO (owner/name), GRILL_DEV_ISSUE (number).
"""

import os
from typing import Any

from dotenv import load_dotenv
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

from grill_bot.adapters import slack
from grill_bot.use_case_on_bot_mentioned import IssueRef, Mention, on_bot_mentioned


def main() -> None:
    load_dotenv(override=False)
    bot_token = os.environ["SLACK_BOT_TOKEN"]
    app_token = os.environ["SLACK_APP_TOKEN"]
    github_token = os.environ["GITHUB_TOKEN"]
    channel = os.environ["GRILL_DEV_CHANNEL"]
    repo = os.environ.get("GRILL_DEV_REPO", "EduardBargues/software-factory-example-grill-bot")
    number = int(os.environ.get("GRILL_DEV_ISSUE", "6"))

    app = App(token=bot_token)
    bot_id = slack.bot_user_id(app.client)

    opener = f"Grilling session open for {repo}#{number} — mention me (@grill-bot) in this thread."
    thread_ts = slack.post_message(app.client, channel, opener)
    owned = {thread_ts: IssueRef(repo=repo, number=number)}
    print(f"Opened a session in {channel} (thread {thread_ts}) for {repo}#{number}.")
    print("Mention the bot in that thread to run a turn.")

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
